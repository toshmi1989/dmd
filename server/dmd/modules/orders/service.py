"""Назначения к исполнению: лаборатория (этап 3). Каталог исследований, референсы по полу, флаги, расчётные ЛПНП и СКФ, подтверждение, просмотр врачом.

Что считается и как показывается — по каталогу `dict.lab.catalog`; здесь только исполнение: состояния, расчёты, права.
"""
import json
import math
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dmd.core import clock, events
from dmd.core.db import new_id
from dmd.core.errors import Conflict, DomainError, Forbidden, NotFound
from dmd.modules.documents import contract as documents
from dmd.modules.forms import contract as forms
from dmd.modules.org import contract as org
from dmd.modules.patients import contract as patients
from dmd.modules.registry import contract as registry

from .models import Order, QcRecord, SampleEvent, Transfer

CATALOG = "dict.lab.catalog"
STATES = ("ordered", "collected", "sent", "received", "rejected", "draft", "resulted", "confirmed", "reviewed")      # draft — протокол функциональной диагностики начат, не подписан
FD = "dict.fd.modules"
FD_OPEN = ("ordered", "draft")
OPEN = ("ordered", "collected", "sent", "received", "resulted")
FREE_TEXT = {"code": "text", "title": {"ru": "Результат (текст)", "uz": "Natija (matn)"}, "unit": "", "ref": {"text_only": True}}


def get(db: Session, order_id: str) -> Order:
    o = db.get(Order, order_id)
    if not o:
        raise NotFound("orders.not_found", "Назначение не найдено.")
    return o


# ── Создание: при подписании визита ──

@events.subscribe("visits.orders_issued")
def on_issued(db: Session, event: events.Event, actor: events.Actor) -> None:
    p = event.payload
    for it in p["orders"]:
        if it["kind"] not in ("lab", "fd", "referral"):
            continue
        if db.scalar(select(Order.id).where(Order.visit_id == p["visit_id"], Order.kind == it["kind"], Order.code == it["code"])):
            continue
        o = Order(id=new_id(), visit_id=p["visit_id"], patient_id=p["patient_id"], node_id=event.node_id, perform_node_id=_perform_node(db, it["kind"], it["code"], event.node_id), kind=it["kind"], code=it["code"], state="ordered", reason=it.get("reason"),
                  urgent=bool(p.get("urgent")), context={**{k: v for k, v in (p.get("context") or {}).items() if k != "bookings"}, "reason": it.get("reason"), "booking": (p.get("context") or {}).get("bookings", {}).get(it["code"])}, ordered_at=clock.now(), ordered_by=actor.account_id)
        db.add(o)
        db.flush()
        events.publish(db, events.Event("orders.created", {"kind": o.kind, "code": o.code, **for_patient(db, o)}, o.node_id, f"order:{o.id}"), actor)


def for_patient(db: Session, o: Order) -> dict:
    """Что сказать пациенту о новом направлении (уведомление кабинета, как в прототипе DMED): что, где, как подготовиться, к кому записан.
    Тексты — подстановки в описания «ntf.order.*»; пустые строки там, где сказать нечего."""
    item = next((i for i in (registry.published(db, "dict.orders")["items"] if registry.exists(db, "dict.orders") else []) if i["code"] == o.code), {})
    title, prep = item.get("title") or {}, item.get("prep") or {}
    bk = (o.context or {}).get("booking") or {}
    out = {"patient_id": o.patient_id, "place": org.node_info(db, o.perform_node_id or o.node_id)["name"], "elsewhere": elsewhere(o), "booked": bool(bk)}
    for lang in ("ru", "uz"):
        out[f"title_{lang}"] = title.get(lang) or title.get("ru") or o.code
        p = prep.get(lang) or prep.get("ru") or ""
        out[f"prep_{lang}"] = ("\nПодготовка: " if lang == "ru" else "\nTayyorgarlik: ") + p if p else ""
        out[f"booking_{lang}"] = "" if not bk else (f"\nВы записаны: {bk['doctor']['name']}, {bk['date']} в {bk['time']}, кабинет {bk['room']}." if lang == "ru"
                                                    else f"\nSiz yozildingiz: {bk['doctor']['name']}, {bk['date']} soat {bk['time']}, {bk['room']}-xona.")
    return out


# ── Где делается анализ: на месте или в центральной лаборатории ──

PROCESS = "dict.lab.process"


def central_lab(db: Session, node_id: str) -> str | None:
    """Центральная лаборатория района — больница в том же районе, что и поликлиника (приказ № 197: поликлиника берёт пробы, анализ — в центральной лаборатории)."""
    chain = org.ancestors(db, node_id)
    district = next((n for n in chain if org.node_info(db, n)["type"] == "district"), None)
    if not district:
        return None
    return next((n for n in org.subtree(db, district) if org.node_info(db, n)["type"] == "hospital"), None)


def _perform_node(db: Session, kind: str, code: str, node_id: str) -> str:
    """Исследование, которое по уровню помощи учреждения здесь не делается, уходит в центральную лабораторию (если она есть в районе)."""
    if kind != "lab" or not registry.exists(db, CATALOG):      # нет каталога — исполнять на месте
        return node_id
    tests = _tests(db, code)
    level = level_of(db, node_id)
    if tests and level and all(level in t.get("levels", []) for t in tests):
        return node_id
    return central_lab(db, node_id) or node_id


def elsewhere(o: Order) -> bool:
    return bool(o.perform_node_id) and o.perform_node_id != o.node_id


def log(db: Session, o: Order, step: str, actor: events.Actor, node_id: str | None = None, **data) -> None:
    db.add(SampleEvent(id=new_id(), order_id=o.id, step=step, at=clock.now(), by=actor.account_id, node_id=node_id or o.node_id, data=data or None))
    db.flush()


def trace(db: Session, o: Order) -> list[dict]:
    return [{"step": e.step, "at": e.at.isoformat(), "by": e.by, "node_id": e.node_id, "data": e.data}
            for e in db.scalars(select(SampleEvent).where(SampleEvent.order_id == o.id).order_by(SampleEvent.seq))]


def process(db: Session) -> dict:
    return registry.published(db, PROCESS)


# ── Каталог ──

def _catalog(db: Session) -> dict:
    return registry.published(db, CATALOG)


def test_ids(db: Session, code: str) -> list[str]:
    cat = _catalog(db)
    if code in cat.get("order_map", {}):
        return cat["order_map"][code]
    return [code[3:]] if code.startswith("lc_") and any(i["code"] == code[3:] for i in cat["items"]) else []


def _tests(db: Session, code: str) -> list[dict]:
    by = {i["code"]: i for i in _catalog(db)["items"]}
    return [by[t] for t in test_ids(db, code) if t in by]


def _num(v):
    if v is None or v == "":
        return None
    try:
        return float(str(v).replace(",", "."))
    except ValueError:
        return None


def _ref_for(param: dict, sex: str) -> dict:
    r = param["ref"]
    return {**{k: r[k] for k in ("lo", "hi") if k in r}, **r.get(sex, {})} if ("m" in r or "f" in r) else {k: r[k] for k in ("lo", "hi") if k in r}


def _flag(param: dict, value, sex: str) -> str | None:
    """N — в норме, L — ниже, H — выше, A — отклонение (выбор); None — флаг не ставится."""
    if value is None or param.get("noflag") or param["ref"].get("text_only"):
        return None
    if "sel" in param["ref"]:
        opt = next((s for s in param["ref"]["sel"] if s["code"] == value), None)
        return None if opt is None else "N" if opt["normal"] else "A"
    x, ref = _num(value), _ref_for(param, sex)
    if x is None:
        return None
    if "lo" in ref and x < ref["lo"]:
        return "L"
    if "hi" in ref and x > ref["hi"]:
        return "H"
    return "N"


def _calc(param: dict, vals: dict, age: int | None, sex: str):
    """ЛПНП по Фридвальду (ТГ ≥ 4,5 — формула неприменима) и СКФ по CKD-EPI 2021 без расовой поправки."""
    if param.get("calc") == "ldl":
        l = vals.get("lipid", {})
        tc, hdl, tg = _num(l.get("tc")), _num(l.get("hdl")), _num(l.get("tg"))
        if tc is None or hdl is None or tg is None:
            return None
        return "TG" if tg >= 4.5 else tc - hdl - tg / 2.2
    if param.get("calc") == "gfr":
        cr = _num(vals.get("egfr", {}).get("cr"))
        if cr is None or age is None or sex not in ("f", "m"):
            return None
        scr, k, a = cr / 88.4, 0.7 if sex == "f" else 0.9, -0.241 if sex == "f" else -0.302
        return 142 * min(scr / k, 1) ** a * max(scr / k, 1) ** -1.2 * 0.9938 ** age * (1.012 if sex == "f" else 1)
    return None


def _round(x, digits: int | None):
    if not isinstance(x, (int, float)):
        return x
    d = 0 if digits is None else digits
    return round(x, d) if d else float(round(x))


# ── Форма результата ──

def level_of(db: Session, node_id: str) -> str | None:
    return _catalog(db).get("node_levels", {}).get(org.node_info(db, node_id)["type"])


def form(db: Session, o: Order) -> dict:
    """Что показывать лаборанту и врачу: исследования заказа, параметры с референсом для этого пациента, значения, флаги, расчёты."""
    pat = patients.info(db, o.patient_id)
    cat = _catalog(db)
    tests = _tests(db, o.code)
    res = o.result or {}
    vals, calc, flags = res.get("values", {}), res.get("calc", {}), res.get("flags", {})
    out = []
    for t in tests or [{"code": o.code, "title": {"ru": o.code, "uz": o.code}, "params": [FREE_TEXT], "tube": None, "prep": [], "levels": [], "material": None, "tat": None}]:
        out.append({"code": t["code"], "title": t["title"], "material": t.get("material"), "tube": cat["tubes"].get(t.get("tube")), "tube_code": t.get("tube"), "tat": t.get("tat"),
                    "prep": [cat["preps"][p] for p in t.get("prep", []) if p in cat["preps"]], "levels": t.get("levels", []),
                    "params": [{"code": p["code"], "title": p["title"], "unit": p.get("unit", ""), "ref": _ref_for(p, pat["sex"]) | ({"sel": p["ref"]["sel"]} if "sel" in p["ref"] else {}) | ({"text_only": True} if p["ref"].get("text_only") else {}),
                                "ref_text": p.get("ref_text"), "loinc": p.get("loinc"), "calc": p.get("calc"), "decimals": p.get("decimals"),
                                "value": calc.get(t["code"], {}).get(p["code"]) if p.get("calc") else vals.get(t["code"], {}).get(p["code"]),
                                "flag": flags.get(t["code"], {}).get(p["code"])} for p in t["params"]]})
    far = elsewhere(o)
    valid_days = max([t.get("valid_days", 0) for t in tests] or [0])
    return {"tests": out, "elsewhere": far, "levels": cat["levels"] if far else [],
            "valid_until": (o.confirmed_at + timedelta(days=valid_days)).isoformat() if o.confirmed_at and valid_days else None}


def _order_title(db: Session, o: Order) -> dict | None:
    if o.kind == "referral":
        items = registry.published(db, "dict.specialists")["items"] if registry.exists(db, "dict.specialists") else []
        return next((i["title"] for i in items if i["code"] == o.code), None)
    items = registry.published(db, "dict.orders")["items"] if registry.exists(db, "dict.orders") else []
    return next((i["title"] for i in items if i["group"] == o.kind and i["code"] == o.code), None)


def _prior(db: Session, o: Order) -> list[dict]:
    """Прежние исследования того же назначения у этого пациента: дата и сколько показателей было вне нормы."""
    rows = db.scalars(select(Order).where(Order.patient_id == o.patient_id, Order.kind == o.kind, Order.code == o.code, Order.id != o.id,
                                          Order.state.in_(("confirmed", "reviewed"))).order_by(Order.confirmed_at.desc()).limit(3))
    return [{"id": x.id, "date": x.confirmed_at.date().isoformat(), "abnormal": (x.result or {}).get("abnormal"), "conclusion": (x.result or {}).get("conclusion")} for x in rows]


def _brief(db: Session, o: Order) -> dict:
    pat = patients.info(db, o.patient_id)
    titles = [t["title"] for t in _tests(db, o.code)] if o.kind == "lab" else [x for x in [_order_title(db, o)] if x]
    return {"id": o.id, "visit_id": o.visit_id, "kind": o.kind, "code": o.code, "state": o.state, "urgent": o.urgent, "reason": o.reason, "titles": titles,
            "patient": {k: pat[k] for k in ("id", "full_name", "sex", "age")}, "context": o.context, "prior_orders": _prior(db, o), "ordered_at": o.ordered_at.isoformat(), "reviewed": o.reviewed_at is not None,
            "confirmed_at": o.confirmed_at.isoformat() if o.confirmed_at else None}


def detail(db: Session, o: Order, *, hide_inputs: bool = False) -> dict:
    if o.kind in ("fd", "referral"):
        return {**_brief(db, o), **fd_detail(db, o), "confirmed": o.confirmed_at is not None, "reviewed_at": o.reviewed_at.isoformat() if o.reviewed_at else None,
                "valid_until": None, "tests": []}
    if o.kind != "lab":     # прочие виды пока без исполнения
        return {**_brief(db, o), "tests": [], "confirmed": False, "reviewed_at": None, "valid_until": None}
    return {**_brief(db, o), **form(db, o), "barcode": o.barcode, "trace": trace(db, o), "perform_node_id": o.perform_node_id, "rejection": o.rejection,
            "age_hours": round((clock.now() - o.collected_at).total_seconds() / 3600, 1) if o.collected_at and o.state in ("collected", "sent", "received") else None,
            "needs_centrifuge": _needs_centrifuge(db, o), "collected_at": o.collected_at.isoformat() if o.collected_at else None,
            "resulted_at": o.resulted_at.isoformat() if o.resulted_at else None, "reviewed_at": o.reviewed_at.isoformat() if o.reviewed_at else None,
            "confirmed": o.confirmed_at is not None}


# ── Исполнение ──

def _lab(o: Order) -> None:
    if o.kind != "lab":
        raise DomainError("orders.not_lab", "Это назначение не лабораторное.")


def _barcode(db: Session) -> str:
    """Штрих-код пробы: дата и порядковый номер за день (уникален)."""
    day = clock.now().strftime("%y%m%d")
    n = db.scalar(select(func.count()).select_from(Order).where(Order.barcode.like(f"{day}%"))) or 0
    return f"{day}{n + 1:05d}"


def _has_blood_tube(db: Session, o: Order) -> bool:
    cat = _catalog(db)
    return any(cat["tubes"].get(t.get("tube"), {}).get("blood") for t in _tests(db, o.code))


def _needs_centrifuge(db: Session, o: Order) -> bool:
    """Если до передачи курьеру пройдёт больше 45 минут, кровь центрифугируют (приказ № 197)."""
    if o.state != "collected" or not elsewhere(o) or not _has_blood_tube(db, o):
        return False
    if db.scalar(select(SampleEvent.id).where(SampleEvent.order_id == o.id, SampleEvent.step == "centrifuged")):
        return False
    return (clock.now() - o.collected_at).total_seconds() / 60 > process(db)["centrifuge_after_minutes"]


def collect(db: Session, actor: events.Actor, o: Order) -> Order:
    _lab(o)
    if o.state != "ordered":
        raise Conflict("orders.bad_state", "Проба уже взята или результат внесён.")
    o.state, o.collected_at, o.collected_by = "collected", clock.now(), actor.account_id
    o.barcode = _barcode(db)
    db.flush()
    log(db, o, "collected", actor, barcode=o.barcode)
    events.publish(db, events.Event("orders.collected", {"code": o.code}, o.node_id, f"order:{o.id}"), actor)
    return o


def enter(db: Session, actor: events.Actor, o: Order, values: dict) -> Order:
    """Внесение результатов: значения по исследованиям и параметрам; флаги и расчётные значения считаются здесь. Подтверждённый результат не правится."""
    _lab(o)
    if o.state in ("confirmed", "reviewed"):
        raise Conflict("orders.locked", "Результат подтверждён — изменить его нельзя.")
    if o.state == "rejected":
        raise Conflict("orders.rejected", "В анализе отказано: результат не вносится.")
    if elsewhere(o) and o.state not in ("received", "resulted"):
        raise Conflict("orders.not_received", "Пробу ещё не приняла центральная лаборатория: результат вносится после приёма.")
    pat = patients.info(db, o.patient_id)
    tests = {t["code"]: t for t in _tests(db, o.code)} or {o.code: {"code": o.code, "params": [FREE_TEXT]}}
    clean: dict = {}
    for tcode, params in values.items():
        if tcode not in tests:
            raise DomainError("orders.unknown_test", "Такого исследования нет в этом назначении.", test=tcode)
        known = {p["code"]: p for p in tests[tcode]["params"]}
        for pcode, v in params.items():
            if pcode not in known:
                raise DomainError("orders.unknown_param", "Такого показателя нет в этом исследовании.", test=tcode, param=pcode)
            p = known[pcode]
            if v in (None, ""):
                continue
            if "sel" in p["ref"] and v not in {s["code"] for s in p["ref"]["sel"]}:
                raise DomainError("orders.bad_value", "Недопустимый вариант ответа.", test=tcode, param=pcode)
            if "sel" not in p["ref"] and not p["ref"].get("text_only") and _num(v) is None:
                raise DomainError("orders.bad_value", "Значение должно быть числом.", test=tcode, param=pcode)
            clean.setdefault(tcode, {})[pcode] = v if ("sel" in p["ref"] or p["ref"].get("text_only")) else _num(v)
    calc, flags = {}, {}
    for tcode, t in tests.items():
        for p in t["params"]:
            val = _calc(p, clean, pat["age"], pat["sex"]) if p.get("calc") else clean.get(tcode, {}).get(p["code"])
            if p.get("calc"):
                if val is not None:
                    calc.setdefault(tcode, {})[p["code"]] = val if val == "TG" else _round(val, p.get("decimals", 1 if p["calc"] == "ldl" else 0))
            f = _flag(p, calc.get(tcode, {}).get(p["code"]) if p.get("calc") else val, pat["sex"]) if val != "TG" else None
            if f:
                flags.setdefault(tcode, {})[p["code"]] = f
    o.result = {"values": clean, "calc": calc, "flags": flags, "abnormal": sum(1 for t in flags.values() for f in t.values() if f != "N")}
    o.state = "resulted" if clean else ("collected" if o.collected_at else "ordered")
    if clean:
        o.resulted_at, o.resulted_by = clock.now(), actor.account_id
        if not o.collected_at:
            o.collected_at, o.collected_by = clock.now(), actor.account_id
    db.flush()
    log(db, o, "resulted", actor, node_id=o.perform_node_id)
    events.publish(db, events.Event("orders.resulted", {"code": o.code, "abnormal": o.result["abnormal"]}, o.node_id, f"order:{o.id}"), actor)
    return o


def confirm(db: Session, actor: events.Actor, o: Order) -> Order:
    _lab(o)
    if o.state != "resulted":
        raise Conflict("orders.bad_state", "Подтверждать можно внесённый результат.")
    if elsewhere(o) and not qc_done_today(db, o.perform_node_id):
        raise Conflict("orders.qc_missing", "Сегодня нет записи внутреннего контроля качества: результат утверждается после неё.")
    o.state, o.confirmed_at, o.confirmed_by = "confirmed", clock.now(), actor.account_id
    db.flush()
    log(db, o, "confirmed", actor, node_id=o.perform_node_id)
    events.publish(db, events.Event("orders.confirmed", {"code": o.code}, o.node_id, f"order:{o.id}"), actor)
    return o


def review(db: Session, actor: events.Actor, o: Order) -> Order:
    """Врач просмотрел пришедший результат: с этого момента его видит пациент."""
    if o.state != "confirmed":
        raise Conflict("orders.not_ready", "Просмотреть можно подтверждённый лабораторией результат.")
    o.state, o.reviewed_at, o.reviewed_by = "reviewed", clock.now(), actor.account_id
    db.flush()
    events.publish(db, events.Event("orders.reviewed", {"code": o.code, "patient_id": o.patient_id, "kind": o.kind}, o.node_id, f"order:{o.id}"), actor)
    return o


# ── Выборки ──

def worklist(db: Session, node_ids: list[str] | None, states: tuple[str, ...] = OPEN) -> list[dict]:
    q = select(Order).where(Order.kind == "lab", Order.state.in_(states)).order_by(Order.urgent.desc(), Order.ordered_at)
    if node_ids is not None:        # пункт сбора видит свои назначения, центральная лаборатория — те, что делаются у неё
        q = q.where(Order.node_id.in_(node_ids) | Order.perform_node_id.in_(node_ids))
    return [{**_brief(db, o), "barcode": o.barcode, "elsewhere": elsewhere(o), "perform_node_id": o.perform_node_id, "node_id": o.node_id} for o in db.scalars(q)]


def inbox(db: Session, node_ids: list[str] | None) -> list[Order]:
    """Врачу: пришедшие результаты — сначала ждущие просмотра, затем недавно просмотренные."""
    q = select(Order).where(Order.kind.in_(("lab", "fd", "referral")), Order.state.in_(("confirmed", "reviewed"))).order_by(Order.state, Order.urgent.desc(), Order.confirmed_at.desc()).limit(100)
    if node_ids is not None:
        q = q.where(Order.node_id.in_(node_ids))
    return list(db.scalars(q))


def of_visit(db: Session, visit_id: str) -> list[Order]:
    return list(db.scalars(select(Order).where(Order.visit_id == visit_id).order_by(Order.ordered_at, Order.code)))


def of_patient(db: Session, patient_id: str, *, only_reviewed: bool = False) -> list[Order]:
    q = select(Order).where(Order.patient_id == patient_id).order_by(Order.ordered_at.desc(), Order.code)
    if only_reviewed:
        q = q.where(Order.state == "reviewed")
    return list(db.scalars(q))


@events.subscribe("visits.referral_booked")
def on_booked(db: Session, event: events.Event, actor: events.Actor) -> None:
    """Запись к специалисту видна и специалисту: время приёма — в контексте направления."""
    p = event.payload
    o = db.scalar(select(Order).where(Order.visit_id == p["visit_id"], Order.kind == "referral", Order.code == p["code"]))
    if o:
        o.context = {**(o.context or {}), "booking": p["booking"]}
        db.flush()


# ── Функциональная диагностика: протокол → подпись → «выполнено» ──

SPECIALIST_FORM = "form.specialist.visit"


def fd_module(db: Session, code: str, kind: str = "fd") -> tuple[str, dict]:
    """Какой протокол у назначения. Направление к специалисту — одна простая форма заключения для всех профилей (решение заказчика 30.11.2026)."""
    if kind == "referral":
        titles = {i["code"]: i["title"] for i in registry.published(db, "dict.specialists")["items"]} if registry.exists(db, "dict.specialists") else {}
        return f"spec:{code}", {"form": SPECIALIST_FORM, "code": f"SP-{code.upper()}-01", "title": titles.get(code, {"ru": "Специалист", "uz": "Mutaxassis"})}
    cat = registry.published(db, FD)
    key = cat["order_map"].get(code, "other")
    return key, cat["modules"][key]


def _protocol_form(db: Session, o: Order) -> dict:
    return registry.published(db, fd_module(db, o.code, o.kind)[1]["form"])


def fd_detail(db: Session, o: Order) -> dict:
    """Протокол исследования: форма, ответы, чего не хватает; прежние исследования того же вида."""
    key, mod = fd_module(db, o.code, o.kind)
    f = _protocol_form(db, o)
    if o.result and o.result.get("form_version"):
        f = registry.version(db, f["code"], o.result["form_version"])       # начатый протокол дорабатывается по своей версии формы
    answers = (o.result or {}).get("answers", {})
    run = forms.run(f, answers, patients.info(db, o.patient_id))
    prior = [{"id": x.id, "date": (x.confirmed_at or x.ordered_at).date().isoformat(), "conclusion": (x.result or {}).get("conclusion", "")}
             for x in db.scalars(select(Order).where(Order.patient_id == o.patient_id, Order.kind == o.kind, Order.id != o.id, Order.state.in_(("confirmed", "reviewed"))).order_by(Order.confirmed_at.desc()))
             if fd_module(db, x.code, x.kind)[0] == key][:5]
    r = o.result or {}
    pat = patients.info(db, o.patient_id)
    # Tuzilmali bayonnoma vositasi (UTT, ExoKG, EKG, rentgen): qaysi modul va bayonnoma, saqlangan qoralama, bemor kartochkasi.
    proto_def = mod["tool"].get("def") if mod.get("tool") else None
    tool = {**mod["tool"], "def": registry.published(db, proto_def) if proto_def and registry.exists(db, proto_def) else None, "state": r.get("tool"), "text": r.get("text"), "signed_at": o.confirmed_at.isoformat() if o.confirmed_at else None,
            "patient": {"name": pat["full_name"], "dob": pat["birth_date"], "sex": pat["sex"], "org": org.node_info(db, o.node_id).get("name", "")}} if mod.get("tool") else None
    return {"protocol": {"module": key, "code": mod["code"], "title": mod["title"], "form": f, "answers": answers, "run": run, "conclusion": r.get("conclusion"), "rec": r.get("rec"),
                         "urgent": bool(r.get("urgent")), "doctor": r.get("doctor"), "document_id": r.get("document_id"), "next": (r.get("answers") or {}).get("next"), "tool": tool},
            "prior": prior, "collected_at": None, "resulted_at": None}


def _fd(o: Order) -> None:
    if o.kind not in ("fd", "referral"):
        raise DomainError("orders.not_fd", "Это назначение не функциональной диагностики и не направление к специалисту.")
    if o.state in ("confirmed", "reviewed"):
        raise Conflict("orders.locked", "Протокол подписан — изменить его нельзя. Дополнение вносится отдельно.")


def fd_save(db: Session, actor: events.Actor, o: Order, answers: dict) -> Order:
    _fd(o)
    f = _protocol_form(db, o)
    known = {x["code"] for x in f["fields"]}
    clean = {k: v for k, v in answers.items() if k in known and v not in (None, "")}
    run = forms.run(f, clean, patients.info(db, o.patient_id))
    if run["invalid"]:
        raise DomainError("orders.bad_value", "Недопустимое значение. Исправьте отмеченные поля.", fields=run["invalid"])
    o.result = {**(o.result or {}), "answers": {k: clean[k] for k in run["visible"] if k in clean}, "form_version": f["version"]}
    o.state = "draft" if clean else "ordered"
    db.flush()
    return o


def fd_sign(db: Session, actor: events.Actor, o: Order, signer_name: str) -> Order:
    """Подпись протокола: только полный; после неё исследование «выполнено» и уходит врачу на просмотр."""
    _fd(o)
    f = registry.version(db, _protocol_form(db, o)["code"], (o.result or {}).get("form_version", _protocol_form(db, o)["version"]))
    answers = (o.result or {}).get("answers", {})
    pat = patients.info(db, o.patient_id)
    run = forms.run(f, answers, pat)
    if not run["complete"]:
        raise DomainError("orders.protocol_incomplete", "Заполните обязательные поля протокола — они перечислены.", fields=run["missing"])
    key, mod = fd_module(db, o.code, o.kind)
    content = {"order": {"id": o.id, "code": o.code, "kind": o.kind}, "module": key, "protocol_code": mod["code"], "patient": {k: pat[k] for k in ("id", "full_name", "sex", "birth_date")},
               "form": f, "answers": answers, "conclusion": answers["conclusion"], "rec": answers.get("rec", ""), "urgent": answers.get("urgent") == "yes"}
    doc = documents.sign(db, actor, kind="fd_protocol", patient_id=o.patient_id, visit_id=o.visit_id, node_id=o.node_id, content=content, signer_name=signer_name)
    o.result = {**o.result, "conclusion": content["conclusion"], "rec": content["rec"], "urgent": content["urgent"], "doctor": signer_name, "document_id": doc["id"], "protocol_code": mod["code"]}
    o.state, o.confirmed_at, o.confirmed_by, o.urgent = "confirmed", clock.now(), actor.account_id, content["urgent"]
    db.flush()
    events.publish(db, events.Event("orders.confirmed", {"code": o.code, "urgent": o.urgent}, o.node_id, f"order:{o.id}"), actor)
    return o


TOOL_STATE_MAX = 300_000


def _tool(db: Session, o: Order) -> tuple[str, dict]:
    _fd(o)
    key, mod = fd_module(db, o.code, o.kind)
    if not mod.get("tool"):
        raise DomainError("orders.no_tool", "Для этого исследования структурированного протокола нет — заполните обычную форму.")
    return key, mod


def _tool_state(state: dict) -> dict:
    if len(json.dumps(state, ensure_ascii=False)) > TOOL_STATE_MAX:
        raise DomainError("orders.tool_too_big", "Протокол слишком большой для сохранения.")
    return state


def fd_tool_save(db: Session, actor: events.Actor, o: Order, state: dict) -> Order:
    """Черновик структурированного протокола (UTT, ExoKG, EKG, rentgen): состояние инструмента целиком, как есть."""
    _tool(db, o)
    o.result = {**(o.result or {}), "tool": _tool_state(state)}
    o.state = "draft"
    db.flush()
    return o


def fd_tool_sign(db: Session, actor: events.Actor, o: Order, state: dict, conclusion: str, rec: str, urgent: bool, text: str, signer_name: str) -> Order:
    """Подпись структурированного протокола. Полноту и противоречия проверяет инструмент (кнопка подписи там доступна только
    для полного протокола без противоречий); сервер требует заключение и сохраняет протокол целиком: состояние, текст, заключение."""
    key, mod = _tool(db, o)
    if not conclusion.strip():
        raise DomainError("orders.protocol_incomplete", "Нет заключения — протокол не подписывается.", fields=["conclusion"])
    pat = patients.info(db, o.patient_id)
    content = {"order": {"id": o.id, "code": o.code, "kind": o.kind}, "module": key, "protocol_code": mod["code"], "patient": {k: pat[k] for k in ("id", "full_name", "sex", "birth_date")},
               "tool": {**mod["tool"], "state": _tool_state(state)}, "text": text, "conclusion": conclusion.strip(), "rec": rec.strip(), "urgent": urgent}
    doc = documents.sign(db, actor, kind="fd_protocol", patient_id=o.patient_id, visit_id=o.visit_id, node_id=o.node_id, content=content, signer_name=signer_name)
    o.result = {**(o.result or {}), "tool": state, "text": text, "conclusion": content["conclusion"], "rec": content["rec"], "urgent": urgent, "doctor": signer_name,
                "document_id": doc["id"], "protocol_code": mod["code"]}
    o.state, o.confirmed_at, o.confirmed_by, o.urgent = "confirmed", clock.now(), actor.account_id, urgent
    db.flush()
    events.publish(db, events.Event("orders.confirmed", {"code": o.code, "urgent": o.urgent}, o.node_id, f"order:{o.id}"), actor)
    return o


def fd_cabinet(db: Session, o: Order) -> str:
    """Какой кабинет исполняет назначение ФД: fd — ЭКГ, ЭхоКГ и прочие; us — УЗИ; xray — рентген, флюорография, маммография."""
    return fd_module(db, o.code, o.kind)[1].get("cabinet", "fd") if o.kind == "fd" else "fd"


def fd_worklist(db: Session, node_ids: list[str] | None, kind: str = "fd", cabinets: dict[str, list[str] | None] | None = None) -> list[dict]:
    """Очередь исполнителя. cabinets — {кабинет: узлы | None (везде)}: врач УЗИ видит только УЗИ, рентгенолог — рентген и т. д."""
    q = select(Order).where(Order.kind == kind, Order.state.in_(FD_OPEN)).order_by(Order.urgent.desc(), Order.ordered_at)
    if node_ids is not None:
        q = q.where(Order.node_id.in_(node_ids))
    rows = list(db.scalars(q))
    if cabinets is not None:
        rows = [o for o in rows if (c := fd_cabinet(db, o)) in cabinets and (cabinets[c] is None or o.node_id in cabinets[c])]
    return [_brief(db, o) for o in rows]


# ── Прослеживаемость пробы: центрифугирование, перевозка, приём, отказ, контроль качества (приказ № 197) ──

def centrifuge(db: Session, actor: events.Actor, o: Order) -> Order:
    _lab(o)
    if o.state != "collected" or not elsewhere(o):
        raise Conflict("orders.bad_state", "Центрифугируют взятую пробу, которая уйдёт в центральную лабораторию.")
    log(db, o, "centrifuged", actor)
    return o


def pending_for_courier(db: Session, node_ids: list[str] | None) -> list[dict]:
    """Что ждёт курьера: пробы, взятые в пунктах сбора, которые делаются в другом месте."""
    q = select(Order).where(Order.kind == "lab", Order.state == "collected", Order.perform_node_id != Order.node_id).order_by(Order.urgent.desc(), Order.collected_at)
    if node_ids is not None:
        q = q.where(Order.node_id.in_(node_ids))
    return [{**_brief(db, o), "barcode": o.barcode, "node_id": o.node_id, "perform_node_id": o.perform_node_id, "needs_centrifuge": _needs_centrifuge(db, o),
             "age_minutes": int((clock.now() - o.collected_at).total_seconds() // 60)} for o in db.scalars(q)]


def _temp_ok(db: Session, t: float) -> bool:
    r = process(db)["temp_range"]
    return r["min"] <= t <= r["max"]


def create_transfer(db: Session, actor: events.Actor, order_ids: list[str], temp_c: float, urgent: bool) -> Transfer:
    """Курьер забирает пробы по листу сопровождения: температура при отправке, срочность, время. Кровь, ждавшая дольше 45 минут, сначала центрифугируется."""
    orders = [get(db, i) for i in order_ids]
    if not orders:
        raise DomainError("orders.transfer_empty", "Выберите пробы для передачи.")
    if len({(o.node_id, o.perform_node_id) for o in orders}) != 1:
        raise DomainError("orders.transfer_mixed", "В одном листе — пробы одного пункта сбора и одной лаборатории.")
    for o in orders:
        if o.state != "collected" or not elsewhere(o):
            raise Conflict("orders.bad_state", "Передать можно взятую пробу, которая делается в центральной лаборатории.", order=o.id)
        if _needs_centrifuge(db, o):
            raise Conflict("orders.centrifuge_required", "До передачи прошло больше 45 минут: сначала центрифугируйте пробу.", barcode=o.barcode)
    t = Transfer(id=new_id(), from_node_id=orders[0].node_id, to_node_id=orders[0].perform_node_id, courier_id=actor.account_id, order_ids=[o.id for o in orders],
                 urgent=urgent or any(o.urgent for o in orders), temp_sent=temp_c, created_at=clock.now())
    db.add(t)
    for o in orders:
        o.state = "sent"
        log(db, o, "handed_over", actor, transfer=t.id, temp=temp_c, urgent=t.urgent)
    db.flush()
    events.publish(db, events.Event("orders.transfer_sent", {"n": len(orders), "temp": temp_c, "urgent": t.urgent}, t.from_node_id, f"transfer:{t.id}"), actor)
    return t


def get_transfer(db: Session, transfer_id: str) -> Transfer:
    t = db.get(Transfer, transfer_id)
    if not t:
        raise NotFound("orders.transfer_not_found", "Лист сопровождения не найден.")
    return t


def transfer_out(db: Session, t: Transfer) -> dict:
    orders = [get(db, i) for i in t.order_ids]
    return {"id": t.id, "from_node_id": t.from_node_id, "to_node_id": t.to_node_id, "urgent": t.urgent, "temp_sent": t.temp_sent, "temp_sent_ok": _temp_ok(db, t.temp_sent),
            "created_at": t.created_at.isoformat(), "received_at": t.received_at.isoformat() if t.received_at else None, "temp_received": t.temp_received,
            "temp_received_ok": _temp_ok(db, t.temp_received) if t.temp_received is not None else None,
            "orders": [{"id": o.id, "barcode": o.barcode, "state": o.state, "code": o.code, "age_hours": round((clock.now() - o.collected_at).total_seconds() / 3600, 1),
                        "too_old": (clock.now() - o.collected_at).total_seconds() / 3600 > process(db)["reject_after_hours"], "titles": [x["title"] for x in _tests(db, o.code)]} for o in orders]}


def incoming(db: Session, node_ids: list[str] | None) -> list[Transfer]:
    q = select(Transfer).where(Transfer.received_at.is_(None)).order_by(Transfer.urgent.desc(), Transfer.created_at)
    if node_ids is not None:
        q = q.where(Transfer.to_node_id.in_(node_ids))
    return list(db.scalars(q))


def transfers_of(db: Session, node_ids: list[str] | None, limit: int = 30) -> list[Transfer]:
    q = select(Transfer).order_by(Transfer.created_at.desc()).limit(limit)
    if node_ids is not None:
        q = q.where(Transfer.from_node_id.in_(node_ids))
    return list(db.scalars(q))


def receive_transfer(db: Session, actor: events.Actor, t: Transfer, temp_c: float) -> Transfer:
    """Центральная лаборатория принимает пробы: температура при приёме, время; пробы старше 10 часов помечены — по ним отказ."""
    if t.received_at:
        raise Conflict("orders.bad_state", "Лист сопровождения уже принят.")
    t.received_at, t.received_by, t.temp_received = clock.now(), actor.account_id, temp_c
    for oid in t.order_ids:
        o = get(db, oid)
        o.state = "received"
        log(db, o, "received", actor, node_id=t.to_node_id, transfer=t.id, temp=temp_c, temp_ok=_temp_ok(db, temp_c))
    db.flush()
    events.publish(db, events.Event("orders.transfer_received", {"n": len(t.order_ids), "temp": temp_c}, t.to_node_id, f"transfer:{t.id}"), actor)
    return t


def reject(db: Session, actor: events.Actor, o: Order, criterion: str, note: str) -> Order:
    """Отказ в анализе по критерию; пациенту оформляется повторное направление (новая попытка того же назначения)."""
    _lab(o)
    if o.state not in ("received", "resulted", "collected") :
        raise Conflict("orders.bad_state", "Отказать можно в пробе, которая принята лабораторией и ещё не утверждена.")
    crit = next((c for c in process(db)["rejection"] if c["code"] == criterion), None)
    if not crit:
        raise DomainError("orders.unknown_criterion", "Такого критерия отказа нет в перечне.")
    o.state, o.rejection = "rejected", {"criterion": criterion, "title": crit["title"], "note": note.strip(), "at": clock.now().isoformat(), "by": actor.account_id}
    db.flush()
    log(db, o, "rejected", actor, node_id=o.perform_node_id, criterion=criterion, note=note.strip())
    again = Order(id=new_id(), visit_id=o.visit_id, patient_id=o.patient_id, node_id=o.node_id, perform_node_id=o.perform_node_id, kind=o.kind, code=o.code, state="ordered", attempt=o.attempt + 1,
                  redirect_of=o.id, reason=o.reason, urgent=o.urgent, context=o.context, ordered_at=clock.now(), ordered_by=actor.account_id)
    db.add(again)
    db.flush()
    events.publish(db, events.Event("orders.rejected", {"code": o.code, "criterion": criterion, "patient_id": o.patient_id}, o.node_id, f"order:{o.id}"), actor)
    events.publish(db, events.Event("orders.created", {"kind": again.kind, "code": again.code, "attempt": again.attempt}, again.node_id, f"order:{again.id}"), actor)
    return o


def rejections_report(db: Session, node_ids: list[str] | None, month: str) -> list[dict]:
    """Ежемесячный отчёт по отказам: сколько и по каким критериям."""
    y, m = map(int, month.split("-"))
    q = select(Order).where(Order.state == "rejected", Order.rejection.is_not(None))
    if node_ids is not None:
        q = q.where(Order.node_id.in_(node_ids) | Order.perform_node_id.in_(node_ids))
    counts: dict[str, dict] = {}
    for o in db.scalars(q):
        at = datetime.fromisoformat(o.rejection["at"])
        if (at.year, at.month) != (y, m):
            continue
        c = counts.setdefault(o.rejection["criterion"], {"criterion": o.rejection["criterion"], "title": o.rejection["title"], "n": 0})
        c["n"] += 1
    return sorted(counts.values(), key=lambda c: -c["n"])


def qc_done_today(db: Session, node_id: str) -> bool:
    return bool(db.scalar(select(QcRecord.id).where(QcRecord.node_id == node_id, QcRecord.kind == "daily", QcRecord.ok.is_(True), QcRecord.day == clock.now().date())))


def record_qc(db: Session, actor: events.Actor, node_id: str, kind: str, ok: bool, note: str) -> QcRecord:
    if kind not in ("daily", "calibration"):
        raise DomainError("orders.bad_qc_kind", "Вид записи: ежедневный контроль или калибровка.")
    r = QcRecord(id=new_id(), node_id=node_id, day=clock.now().date(), kind=kind, ok=ok, note=note.strip()[:300], by=actor.account_id, at=clock.now())
    db.add(r)
    db.flush()
    events.publish(db, events.Event("orders.qc_recorded", {"kind": kind, "ok": ok}, node_id, f"qc:{r.id}"), actor)
    return r


def qc_list(db: Session, node_ids: list[str] | None, limit: int = 30) -> list[dict]:
    q = select(QcRecord).order_by(QcRecord.at.desc()).limit(limit)
    if node_ids is not None:
        q = q.where(QcRecord.node_id.in_(node_ids))
    return [{"id": r.id, "node_id": r.node_id, "day": r.day.isoformat(), "kind": r.kind, "ok": r.ok, "note": r.note, "at": r.at.isoformat()} for r in db.scalars(q)]



# ── Намуна-исследование для диагноста (только в песочнице: включён вход выбором роли) ──

_DEMO = {   # код назначения: (пол, возраст, цель, причина, диагноз, название диагноза, жалобы, измерения, срочно)
    "echo": ("m", 61, "Dispanser kuzatuvi", "Yurak yetishmovchiligini istisno qilish, chap qorincha gipertrofiyasi?", "I11.9", "Гипертоническая болезнь с поражением сердца", ["Hansirash", "Koʻkrakda ogʻirlik"], {"sys": 152, "dia": 94, "hr": 78, "bmi": 29.4}, False),
    "ecg": ("f", 54, "Shikoyat bilan", "Yurak urishi tezlashishi, ritm buzilishi?", "I10", "Эссенциальная гипертензия", ["Yurak urishi tezlashadi"], {"sys": 146, "dia": 90, "hr": 96}, False),
    "usabd": ("f", 47, "Shikoyat bilan", "Oʻng qovurgʻa ostida ogʻriq, oʻt tosh kasalligi?", "K80.2", "Камни желчного пузыря без холецистита", ["Oʻng qovurgʻa ostida ogʻriq", "Ogʻizda achchiq taʼm"], {"sys": 128, "dia": 82, "hr": 74, "bmi": 31.2}, False),
    "usliv": ("m", 52, "Dispanser kuzatuvi", "Jigar yogʻ bosishi darajasini baholash", "K76.0", "Жировая дегенерация печени", ["Holsizlik"], {"sys": 134, "dia": 86, "hr": 70, "bmi": 33.1}, False),
    "usthy": ("f", 39, "Shikoyat bilan", "Qalqonsimon bezda tugun (paypaslab topilgan)", "E04.1", "Нетоксический одноузловой зоб", ["Boʻyinda noqulaylik"], {"sys": 118, "dia": 76, "hr": 88}, False),
    "uskid": ("m", 44, "Shikoyat bilan", "Bel sohasida sanchiqli ogʻriq, buyrak toshi?", "N20.0", "Камни почки", ["Belda sanchiqli ogʻriq"], {"sys": 138, "dia": 88, "hr": 84}, False),
    "xray": ("m", 58, "Shikoyat bilan", "Yoʻtal, isitma — zotiljamni istisno qilish", "J18.9", "Пневмония неуточнённая", ["Yoʻtal", "Isitma"], {"sys": 124, "dia": 78, "hr": 98, "temp": 38.4}, False),
    "xrbone": ("f", 63, "Shikoyat bilan", "Tizza boʻgʻimida ogʻriq, osteoartrit?", "M17.1", "Первичный гонартроз", ["Tizzada ogʻriq"], {"sys": 136, "dia": 84, "hr": 72, "bmi": 30.5}, False),
    "fluoro": ("m", 49, "Profilaktik koʻrik", "Sil boʻyicha xavf guruhi (qandli diabet) — 2 yilda bir", "E11.9", "Сахарный диабет 2 типа", [], {"sys": 132, "dia": 84, "hr": 76}, False),
    "mammo": ("f", 52, "Skrining", "Sut bezi saratoni skriningi (45–64 yosh)", "Z12.3", "Скрининг рака молочной железы", [], {"sys": 126, "dia": 80, "hr": 72}, False),
    "xrsinus": ("f", 34, "Shikoyat bilan", "Burun bitishi, peshonada ogʻriq — sinusit?", "J01.0", "Острый верхнечелюстной синусит", ["Burun bitishi", "Bosh ogʻrigʻi"], {"sys": 118, "dia": 74, "hr": 82, "temp": 37.6}, False),
    "xrabd": ("m", 67, "Shoshilinch", "Qorinda kuchli ogʻriq, ich kelmayapti — ichak tutilishi?", "K56.6", "Кишечная непроходимость неуточнённая", ["Qorinda ogʻriq", "Qusish"], {"sys": 104, "dia": 66, "hr": 112}, True),
}
_DEMO_NAMES = {"f": ["Namuna Gulnora", "Namuna Dilfuza", "Namuna Malika"], "m": ["Namuna Anvar", "Namuna Bahrom", "Namuna Sherzod"]}


def fd_demo_options(db: Session, cabinets: dict[str, list[str] | None]) -> list[dict]:
    """Какие намуна-исследования может создать этот диагност: только своего кабинета."""
    if not registry.exists(db, FD):
        return []
    cat = registry.published(db, FD)
    titles = {i["code"]: i["title"] for i in registry.published(db, "dict.orders")["items"]} if registry.exists(db, "dict.orders") else {}
    out = []
    for code in _DEMO:
        key = cat["order_map"].get(code)
        if key and cat["modules"][key].get("cabinet", "fd") in cabinets:
            out.append({"code": code, "title": titles.get(code, {"ru": code, "uz": code}), "cabinet": cat["modules"][key].get("cabinet", "fd")})
    return out


def fd_demo(db: Session, actor: events.Actor, node_id: str, code: str) -> Order:
    """Намуна-исследование: вымышленный пациент (sandbox) и направление с контекстом — диагност видит свой кабинет в работе.
    Без визита: направление не связано с приёмом врача (visit_id — свой идентификатор)."""
    import random
    from datetime import date
    if code not in _DEMO:
        raise DomainError("orders.demo_unknown", "Для этого исследования примера нет.", code=code)
    sex, age, purpose, reason, dx, dx_title, compl, vit, urgent = _DEMO[code]
    rnd = random.Random()
    today = clock.now().date()
    pat = patients.create_sandbox(db, actor, full_name=rnd.choice(_DEMO_NAMES[sex]), sex=sex, birth_date=date(today.year - age, rnd.randint(1, 12), rnd.randint(1, 28)),
                                  node_id=node_id, pinfl="89" + "".join(str(rnd.randint(0, 9)) for _ in range(12)))
    o = Order(id=new_id(), visit_id=new_id(), patient_id=pat["id"], node_id=node_id, perform_node_id=node_id, kind="fd", code=code, state="ordered", urgent=urgent,
              reason={"text": {"uz": reason}},
              context={"purpose": purpose, "reason": {"text": {"uz": reason}}, "diagnosis": [{"code": dx, "title": {"ru": dx_title}}], "complaints": [{"uz": c} for c in compl], "vitals": vit, "demo": True},
              ordered_at=clock.now(), ordered_by=actor.account_id)
    db.add(o)
    db.flush()
    events.publish(db, events.Event("orders.created", {"kind": o.kind, "code": o.code, "demo": True}, o.node_id, f"order:{o.id}"), actor)
    return o
