"""Аптека поликлиники (этап 3): остатки по партиям (первым отпускается то, что раньше истекает), сроки годности, списание, приход, журнал движения,
электронные рецепты к отпуску (полный и частичный отпуск), реимбурсация, заявки кабинетов (медсестра → главная медсестра → аптека).

Каталог, цены, минимальный запас и перечень реимбурсации — описание `dict.pharmacy.catalog`.
"""
import math
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dmd.core import clock, events
from dmd.core.db import new_id
from dmd.core.errors import Conflict, DomainError, NotFound
from dmd.modules.patients import contract as patients
from dmd.modules.registry import contract as registry

from .models import Batch, Move, Requisition, Rx

CATALOG = "dict.pharmacy.catalog"
SOON_DAYS = 90


def _items(db: Session) -> dict[str, dict]:
    return {i["code"]: i for i in registry.published(db, CATALOG)["items"]}


def item(db: Session, drug: str) -> dict:
    it = _items(db).get(drug)
    if not it:
        raise DomainError("pharmacy.unknown_drug", "Такого лекарства нет в каталоге аптеки.", drug=drug)
    return it


def today() -> date:
    return clock.now().date()


# ── Рецепты: создаются при подписании визита ──

@events.subscribe("visits.rx_issued")
def on_rx_issued(db: Session, event: events.Event, actor: events.Actor) -> None:
    cat = _items(db) if registry.exists(db, CATALOG) else {}
    for r in event.payload["rx"]:
        it = cat.get(r["code"])
        units = (r.get("freq") or 1) * (r.get("days") or 30)          # по требованию — одна упаковка; длительно — на 30 дней
        packs = r.get("packs") or (max(1, math.ceil(units / it["pack_units"])) if it else 1)   # жидкая форма — флаконы из рецепта
        db.add(Rx(id=new_id(), visit_id=event.payload["visit_id"], patient_id=event.payload["patient_id"], node_id=event.node_id, drug=r["code"], line=r["line"], dose=r.get("dose") or "",
                  packs_needed=packs, packs_given=0, state="issued", reimb=(reimbursed(db, r["code"], clock.now().date(), it) if it else False), issued_at=clock.now()))
    db.flush()


def get_rx(db: Session, rx_id: str) -> Rx:
    r = db.get(Rx, rx_id)
    if not r:
        raise NotFound("pharmacy.rx_not_found", "Рецепт не найден.")
    return r


def reimbursed(db: Session, drug: str, on, it: dict | None = None) -> bool:
    """Входит ли препарат в перечень реимбурсации на дату назначения (проект ед. стандарта, прил. 29 п. 19): действует перечень с последней
    датой начала не позже даты назначения, текст которого загружен; перечень без текста не применяется — действует предыдущий."""
    cat = registry.published(db, CATALOG)
    lists = sorted((x for x in cat.get("reimbursement_lists", []) if x.get("items") is not None and x["effective_from"] <= on.isoformat()), key=lambda x: x["effective_from"])
    if lists:
        return drug in lists[-1]["items"]
    return bool(it and it.get("reimbursed"))


def rx_out(db: Session, r: Rx) -> dict:
    cat = _items(db) if registry.exists(db, CATALOG) else {}
    it = cat.get(r.drug)
    pat = patients.info(db, r.patient_id)
    return {"id": r.id, "visit_id": r.visit_id, "drug": r.drug, "title": it["title"] if it else None, "line": r.line, "dose": r.dose, "packs_needed": r.packs_needed, "packs_given": r.packs_given,
            "state": r.state, "reimb": r.reimb, "in_catalog": it is not None, "issued_at": r.issued_at.isoformat(), "dispensed_at": r.dispensed_at.isoformat() if r.dispensed_at else None,
            "available": available(db, r.node_id, r.drug) if it else 0, "patient": {k: pat[k] for k in ("id", "full_name", "sex", "age")},
            "allergy": patients.allergy_hit(pat["allergies"], next((i for i in registry.published(db, "dict.inn")["items"] if i["code"] == r.drug), {}))}


def rx_list(db: Session, node_ids: list[str] | None, states: tuple[str, ...] = ("issued", "partial")) -> list[Rx]:
    q = select(Rx).where(Rx.state.in_(states)).order_by(Rx.issued_at)
    if node_ids is not None:
        q = q.where(Rx.node_id.in_(node_ids))
    return list(db.scalars(q))


def rx_of(db: Session, node_ids: list[str] | None, visit_id: str | None = None, limit: int = 100) -> list[Rx]:
    """Врачу: что с рецептами его пациентов — «отпущен», «отпущен частично», «ждёт отпуска»."""
    q = select(Rx).order_by(Rx.issued_at.desc()).limit(limit)
    if visit_id:
        q = q.where(Rx.visit_id == visit_id)
    if node_ids is not None:
        q = q.where(Rx.node_id.in_(node_ids))
    return list(db.scalars(q))


# ── Остатки ──

def available(db: Session, node_id: str, drug: str) -> int:
    return db.scalar(select(func.coalesce(func.sum(Batch.qty), 0)).where(Batch.node_id == node_id, Batch.drug == drug, Batch.expiry >= today())) or 0


def _move(db: Session, actor: events.Actor, node_id: str, kind: str, drug: str, batch: str, qty: int, ref: str = "", reimb: bool = False, amount: int = 0, note: str = "") -> None:
    db.add(Move(node_id=node_id, at=clock.now(), kind=kind, drug=drug, batch=batch, qty=qty, ref=ref, by=actor.account_id, reimb=reimb, amount=amount, note=note))


def take(db: Session, actor: events.Actor, node_id: str, drug: str, qty: int, kind: str, ref: str = "", reimb: bool = False, note: str = "") -> int:
    """Списывает с остатка по партиям, первой — с ближайшим сроком (FEFO); просроченное не отпускается. Возвращает, сколько упаковок взято."""
    price = item(db, drug)["price"]
    left = qty
    for b in db.scalars(select(Batch).where(Batch.node_id == node_id, Batch.drug == drug, Batch.qty > 0, Batch.expiry >= today()).order_by(Batch.expiry, Batch.received_at)):
        n = min(b.qty, left)
        b.qty -= n
        left -= n
        _move(db, actor, node_id, kind, drug, b.batch, -n, ref, reimb, n * price, note)
        if not left:
            break
    db.flush()
    return qty - left


def stock(db: Session, node_ids: list[str] | None) -> list[dict]:
    """Остатки по лекарствам: годный, просроченный, истекающий в ближайшие 90 дней; ниже минимума."""
    cat = _items(db)
    q = select(Batch).where(Batch.qty > 0)
    if node_ids is not None:
        q = q.where(Batch.node_id.in_(node_ids))
    by: dict[str, dict] = {}
    t = today()
    for b in db.scalars(q.order_by(Batch.expiry)):
        d = by.setdefault(b.drug, {"ok": 0, "expired": 0, "soon": 0, "batches": []})
        expired = b.expiry < t
        d["expired" if expired else "ok"] += b.qty
        if not expired and b.expiry <= t + timedelta(days=SOON_DAYS):
            d["soon"] += b.qty
        d["batches"].append({"id": b.id, "batch": b.batch, "qty": b.qty, "expiry": b.expiry.isoformat(), "expired": expired, "node_id": b.node_id})
    out = []
    for code, it in cat.items():
        d = by.get(code, {"ok": 0, "expired": 0, "soon": 0, "batches": []})
        out.append({"drug": code, "title": it["title"], "pack": it["pack"], "price": it["price"], "reimbursed": it["reimbursed"], "supply": it["supply"], "min": it["min_packs"],
                    "qty": d["ok"], "expired": d["expired"], "soon": d["soon"], "below_min": it["min_packs"] > 0 and d["ok"] < it["min_packs"], "batches": d["batches"]})
    return out


def receive(db: Session, actor: events.Actor, node_id: str, drug: str, qty: int, expiry: date, batch: str | None = None) -> Batch:
    item(db, drug)
    if qty <= 0:
        raise DomainError("pharmacy.bad_qty", "Количество — положительное число упаковок.")
    if expiry <= today():
        raise DomainError("pharmacy.expired_receipt", "Срок годности партии уже истёк — принять её нельзя.")
    b = Batch(id=new_id(), node_id=node_id, drug=drug, batch=batch or f"P{clock.now().strftime('%y%m%d')}-{new_id()[:4]}", qty=qty, expiry=expiry, received_at=clock.now())
    db.add(b)
    db.flush()
    _move(db, actor, node_id, "receipt", drug, b.batch, qty, note="приход")
    events.publish(db, events.Event("pharmacy.received", {"drug": drug, "qty": qty}, node_id, f"batch:{b.id}"), actor)
    return b


def write_off_expired(db: Session, actor: events.Actor, node_id: str) -> int:
    """Списывает партии с истёкшим сроком; возвращает, сколько партий списано."""
    n = 0
    for b in db.scalars(select(Batch).where(Batch.node_id == node_id, Batch.qty > 0, Batch.expiry < today())):
        _move(db, actor, node_id, "writeoff", b.drug, b.batch, -b.qty, note="истёк срок годности")
        b.qty = 0
        n += 1
    db.flush()
    if n:
        events.publish(db, events.Event("pharmacy.written_off", {"batches": n}, node_id, f"pharmacy:{node_id}"), actor)
    return n


def moves(db: Session, node_ids: list[str] | None, limit: int = 100) -> list[dict]:
    q = select(Move).order_by(Move.id.desc()).limit(limit)
    if node_ids is not None:
        q = q.where(Move.node_id.in_(node_ids))
    return [{"id": m.id, "at": m.at.isoformat(), "kind": m.kind, "drug": m.drug, "batch": m.batch, "qty": m.qty, "ref": m.ref, "reimb": m.reimb, "amount": m.amount, "note": m.note} for m in db.scalars(q)]


# ── Отпуск ──

def dispense(db: Session, actor: events.Actor, r: Rx, packs: int | None = None, allergy_reason: str = "") -> Rx:
    """Полный или частичный отпуск по рецепту. Нет на остатке — 409; отпущено меньше нужного — «отпущен частично»."""
    if r.state == "dispensed":
        raise Conflict("pharmacy.already_dispensed", "Рецепт уже отпущен полностью.")
    item(db, r.drug)
    inn = next((i for i in registry.published(db, "dict.inn")["items"] if i["code"] == r.drug), {})
    hit = patients.allergy_hit(patients.info(db, r.patient_id)["allergies"], inn)
    if hit and len(allergy_reason.strip()) < 5:
        raise Conflict("pharmacy.allergy", f"У пациента аллергия «{hit}»: препарат может быть опасен. Отпуск только после согласования с врачом — запишите причину.", allergy=hit)
    if hit:
        events.publish(db, events.Event("pharmacy.allergy_overridden", {"drug": r.drug, "allergy": hit, "reason": allergy_reason.strip()[:300], "patient_id": r.patient_id}, r.node_id, f"rx:{r.id}"), actor)
    want = min(packs or r.packs_needed - r.packs_given, r.packs_needed - r.packs_given)
    got = take(db, actor, r.node_id, r.drug, want, "rx", r.id, r.reimb, r.line)
    if not got:
        raise Conflict("pharmacy.no_stock", "На остатке нет годных упаковок этого лекарства.")
    r.packs_given += got
    r.state = "dispensed" if r.packs_given >= r.packs_needed else "partial"
    r.dispensed_at, r.dispensed_by = clock.now(), actor.account_id
    db.flush()
    events.publish(db, events.Event("pharmacy.rx_dispensed", {"drug": r.drug, "packs": got, "state": r.state, "reimb": r.reimb, "patient_id": r.patient_id}, r.node_id, f"rx:{r.id}"), actor)
    return r


def reimbursement(db: Session, node_ids: list[str] | None, month: str) -> dict:
    """Реимбурсация месяца: сколько упаковок и на какую сумму отпущено бесплатно по гарантированному перечню."""
    y, m = map(int, month.split("-"))
    cat = _items(db)
    q = select(Move).where(Move.kind == "rx", Move.reimb.is_(True))
    if node_ids is not None:
        q = q.where(Move.node_id.in_(node_ids))
    by: dict[str, dict] = {}
    rx_ids = set()
    for mv in db.scalars(q):
        if (mv.at.year, mv.at.month) != (y, m):
            continue
        d = by.setdefault(mv.drug, {"drug": mv.drug, "title": cat.get(mv.drug, {}).get("title"), "packs": 0, "sum": 0})
        d["packs"] += -mv.qty
        d["sum"] += mv.amount
        rx_ids.add(mv.ref)
    rows = sorted(by.values(), key=lambda x: -x["sum"])
    return {"month": month, "prescriptions": len(rx_ids), "packs": sum(r["packs"] for r in rows), "sum": sum(r["sum"] for r in rows), "by_drug": rows}


# ── Заявки кабинетов ──

def _req_out(db: Session, r: Requisition) -> dict:
    cat = _items(db)
    return {"id": r.id, "node_id": r.node_id, "cabinet": r.cabinet, "state": r.state, "note": r.note, "created_at": r.created_at.isoformat(), "created_by": r.created_by,
            "items": [{"drug": i["drug"], "qty": i["qty"], "title": cat.get(i["drug"], {}).get("title"), "available": available(db, r.node_id, i["drug"])} for i in r.items]}


def req_create(db: Session, actor: events.Actor, node_id: str, cabinet: str, items: list[dict], note: str) -> Requisition:
    clean = []
    for i in items:
        item(db, i["drug"])
        if int(i["qty"]) <= 0:
            raise DomainError("pharmacy.bad_qty", "Количество — положительное число упаковок.")
        clean.append({"drug": i["drug"], "qty": int(i["qty"])})
    if not clean:
        raise DomainError("pharmacy.req_empty", "Добавьте в заявку хотя бы одну позицию.")
    r = Requisition(id=new_id(), node_id=node_id, cabinet=cabinet.strip()[:80], items=clean, state="sent", note=note.strip()[:300], created_at=clock.now(), created_by=actor.account_id)
    db.add(r)
    db.flush()
    events.publish(db, events.Event("pharmacy.requisition.created", {"cabinet": r.cabinet, "n": len(clean)}, node_id, f"requisition:{r.id}"), actor)
    return r


def get_req(db: Session, req_id: str) -> Requisition:
    r = db.get(Requisition, req_id)
    if not r:
        raise NotFound("pharmacy.req_not_found", "Заявка не найдена.")
    return r


def req_decide(db: Session, actor: events.Actor, r: Requisition, approve: bool) -> Requisition:
    if r.state != "sent":
        raise Conflict("pharmacy.req_state", "Заявка уже рассмотрена.")
    r.state, r.decided_at, r.decided_by = ("approved" if approve else "rejected"), clock.now(), actor.account_id
    db.flush()
    events.publish(db, events.Event("pharmacy.requisition." + r.state, {"cabinet": r.cabinet}, r.node_id, f"requisition:{r.id}"), actor)
    return r


def req_issue(db: Session, actor: events.Actor, r: Requisition) -> Requisition:
    """Аптека выдаёт утверждённую заявку целиком: хватает всех позиций или выдача не начинается."""
    if r.state != "approved":
        raise Conflict("pharmacy.req_state", "Выдать можно только утверждённую заявку.")
    short = [{"drug": i["drug"], "need": i["qty"], "have": available(db, r.node_id, i["drug"])} for i in r.items if available(db, r.node_id, i["drug"]) < i["qty"]]
    if short:
        raise Conflict("pharmacy.req_short", "На остатке не хватает позиций заявки.", short=short)
    for i in r.items:
        take(db, actor, r.node_id, i["drug"], i["qty"], "issue", r.id, False, r.cabinet)
    r.state, r.issued_at, r.issued_by = "issued", clock.now(), actor.account_id
    db.flush()
    events.publish(db, events.Event("pharmacy.requisition.issued", {"cabinet": r.cabinet}, r.node_id, f"requisition:{r.id}"), actor)
    return r


def req_list(db: Session, node_ids: list[str] | None, states: tuple[str, ...] | None = None, limit: int = 100) -> list[dict]:
    q = select(Requisition).order_by(Requisition.created_at.desc()).limit(limit)
    if node_ids is not None:
        q = q.where(Requisition.node_id.in_(node_ids))
    if states:
        q = q.where(Requisition.state.in_(states))
    return [_req_out(db, r) for r in db.scalars(q)]
