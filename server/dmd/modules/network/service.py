"""Сеть: направления между учреждениями. Маршрут — данные («route.net.consult», «route.net.hosp»): состояния, кто действует, какие поля обязательны, сроки."""
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from dmd.core import clock, events
from dmd.core.db import new_id
from dmd.core.errors import Conflict, DomainError, Forbidden, NotFound
from dmd.modules.documents import contract as documents
from dmd.modules.identity import contract as identity
from dmd.modules.org import contract as org
from dmd.modules.patients import contract as patients
from dmd.modules.registry import contract as registry
from dmd.modules.routes import contract as routes

from .models import CardAccess, Referral, Step

ROUTES = {"consult": "route.net.consult", "hosp": "route.net.hosp", "day": "route.net.day"}
FINAL = "closed"


def _route(db: Session, r: Referral) -> dict:
    return registry.version(db, r.route_code, r.route_version)


def _side(tr_to: str) -> str:
    """Закрывает направление отправитель, остальные шаги делает принимающая сторона."""
    return "from" if tr_to == FINAL else "to"


def package_of(db: Session, patient_id: str, limit: int = 3) -> dict:
    """Пакет из карты (ТЗ: консультация в центре): шапка пациента и сводка последних подписанных визитов — не вся карта."""
    pat = patients.info(db, patient_id)
    docs = documents.of_patient(db, patient_id)[-limit:]
    return {"patient": {k: pat[k] for k in ("id", "full_name", "sex", "birth_date", "age", "allergies")},
            "visits": [{"date": d["signed_at"][:10], "purpose": d["content"]["visit"].get("purpose"), "dx": d["content"].get("dx", []), "attention": d["content"].get("attention", []),
                        "risk_group": d["content"].get("risk_group")} for d in docs]}


def send(db: Session, actor: events.Actor, p, *, kind: str, patient_id: str, to_node_id: str, reason: str, urgent: bool) -> Referral:
    if kind not in ROUTES:
        raise DomainError("network.bad_kind", "Вид направления — консультация или госпитализация.")
    pat = patients.info(db, patient_id)
    from_node = pat["node_id"]
    identity.require(db, p, "network.send", from_node)
    to = org.node_info(db, to_node_id)
    if to["id"] == from_node or to["status"] != "active":
        raise DomainError("network.bad_target", "Направить можно в другое действующее учреждение.")
    if not reason.strip():
        raise DomainError("network.reason_required", "Напишите причину направления.")
    route = registry.published(db, ROUTES[kind])
    first = route["stages"][0]
    r = Referral(id=new_id(), kind=kind, route_code=route["code"], route_version=route["version"], patient_id=patient_id, from_node_id=from_node, to_node_id=to_node_id, state=first,
                 urgent=urgent, reason=reason.strip()[:1000], package=package_of(db, patient_id), created_at=clock.now(), created_by=actor.account_id, updated_at=clock.now())
    r.due_at = _due(route, first, r.created_at)
    db.add(r)
    db.add(Step(id=new_id(), referral_id=r.id, frm=None, to=first, by=actor.account_id, role_code=None, at=clock.now()))
    db.flush()
    events.publish(db, events.Event("network.referral_sent", {"referral": r.id, "kind": kind, "from_node": from_node, "to_node": to_node_id, "patient_id": patient_id}, from_node, f"referral:{r.id}"), actor)
    return r


def _due(route: dict, state: str, now):
    sla = [t["sla_minutes"] for t in route["transitions"] if t["from"] == state and t.get("sla_minutes")]
    return now + timedelta(minutes=min(sla)) if sla else None


def get(db: Session, referral_id: str) -> Referral:
    r = db.get(Referral, referral_id)
    if not r:
        raise NotFound("network.not_found", "Направление не найдено.")
    return r


def access(db: Session, p, r: Referral) -> str:
    """С какой стороны смотрит пользователь: from — отправитель, to — принимающая; иначе отказ."""
    if identity.can(db, p, "network.view", r.from_node_id) or identity.can(db, p, "network.send", r.from_node_id):
        return "from"
    if identity.can(db, p, "network.receive", r.to_node_id) or identity.can(db, p, "network.view", r.to_node_id):
        return "to"
    raise Forbidden("access.denied", "Это направление вам недоступно.")


def move(db: Session, actor: events.Actor, p, r: Referral, to: str, data: dict) -> Referral:
    route = _route(db, r)
    tr = next((t for t in route["transitions"] if t["from"] == r.state and t["to"] == to), None)
    if not tr:
        raise Conflict("network.no_transition", "С этого состояния такой переход невозможен.", state=r.state)
    node = r.from_node_id if _side(to) == "from" else r.to_node_id
    mine = identity.roles_at(db, p, node)
    role = next((x for x in tr["who"] if x in mine), None)
    if not role:
        raise Forbidden("network.wrong_side", "Этот шаг делает другая сторона или другая должность.", who=tr["who"])
    got = routes.check(route, frm=r.state, to=to, role=role, data={k: v for k, v in data.items() if v not in (None, "")})
    if not got["allowed"]:
        raise DomainError("network.missing_fields", "Заполните обязательное для этого шага.", missing=got["missing"])
    old = r.state
    r.state, r.updated_at = to, clock.now()
    if to == "accepted":
        pass
    if "conclusion.text" in tr.get("require", []):
        r.conclusion = {"text": data["conclusion.text"], "recommendations": data.get("conclusion.recommendations", ""), "by": actor.account_id, "at": clock.now().isoformat()}
        doc = documents.sign(db, actor, kind="net_conclusion", patient_id=r.patient_id, visit_id=None, node_id=r.to_node_id,
                             content={"referral": r.id, "kind": r.kind, "patient": r.package["patient"], "from_node": org.node_info(db, r.from_node_id)["name"], "to_node": org.node_info(db, r.to_node_id)["name"], "conclusion": r.conclusion}, signer_name=p.account.display_name)
        r.conclusion = {**r.conclusion, "document_id": doc["id"]}            # заключение попадает в карту пациента подписанным документом (новый словарь: JSONB не видит правки на месте)
    plan = {k.split(".", 1)[1]: v for k, v in data.items() if k.startswith(("plan.", "interrupt.", "consent.")) and v not in (None, "")}
    if plan:
        r.plan = {**(r.plan or {}), **plan}                 # план курса (цель, длительность, критерии, условия прекращения), согласие, причина прерывания
    if "decline.reason" in tr.get("require", []):
        r.decline = {"reason": data["decline.reason"], "by": actor.account_id, "at": clock.now().isoformat()}
    if "epicrisis.diagnosis" in tr.get("require", []):
        r.epicrisis = {"diagnosis": data["epicrisis.diagnosis"], "outcome": data["epicrisis.outcome"], "treatment": data.get("epicrisis.treatment", ""), "recommendations": data.get("epicrisis.recommendations", ""),
                       "by": actor.account_id, "at": clock.now().isoformat()}
        doc = documents.sign(db, actor, kind="net_epicrisis", patient_id=r.patient_id, visit_id=None, node_id=r.to_node_id,
                             content={"referral": r.id, "patient": r.package["patient"], "from_node": org.node_info(db, r.from_node_id)["name"], "to_node": org.node_info(db, r.to_node_id)["name"], "epicrisis": r.epicrisis}, signer_name=p.account.display_name)
        r.epicrisis = {**r.epicrisis, "document_id": doc["id"]}
    r.due_at = _due(route, to, r.updated_at)
    db.add(Step(id=new_id(), referral_id=r.id, frm=old, to=to, by=actor.account_id, role_code=role, at=clock.now()))
    db.flush()
    events.publish(db, events.Event("network.referral_moved", {"referral": r.id, "kind": r.kind, "from": old, "to": to, "patient_id": r.patient_id, "urgent": r.urgent}, node, f"referral:{r.id}"), actor)
    return r


def request_card(db: Session, actor: events.Actor, p, r: Referral, lang: str) -> dict:
    """Карта по журналируемому запросу: только принимающая сторона и только после принятия направления."""
    if access(db, p, r) != "to" or not identity.can(db, p, "network.receive", r.to_node_id):
        raise Forbidden("network.card_denied", "Карту запрашивает принимающая сторона.")
    if r.state in ("sent", "declined", FINAL):
        raise Conflict("network.card_state", "Карта доступна после принятия направления и до его закрытия.", state=r.state)
    docs = documents.of_patient(db, r.patient_id)
    db.add(CardAccess(id=new_id(), referral_id=r.id, patient_id=r.patient_id, account_id=actor.account_id, node_id=r.to_node_id, documents=len(docs), at=clock.now()))
    db.flush()
    events.publish(db, events.Event("network.card_requested", {"referral": r.id, "patient_id": r.patient_id, "documents": len(docs)}, r.to_node_id, f"referral:{r.id}"), actor)
    return {"patient": r.package["patient"], "documents": [{"id": d["id"], "signed_at": d["signed_at"], "text": (d["content"].get("text") or {}).get(lang) or (d["content"].get("text") or {}).get("ru") or [],
                                                         "dx": d["content"].get("dx", [])} for d in docs]}


def listing(db: Session, p, box: str, state: str | None, limit: int = 200) -> list[Referral]:
    perm = "network.send" if box == "out" else "network.receive"
    nodes = identity.scope_nodes(db, p, perm)
    col = Referral.from_node_id if box == "out" else Referral.to_node_id
    q = select(Referral).order_by(Referral.urgent.desc(), Referral.created_at.desc()).limit(limit)
    if nodes is not None:
        q = q.where(col.in_(nodes))
    if state:
        q = q.where(Referral.state == state)
    return list(db.scalars(q))


def out(db: Session, r: Referral, full: bool = False) -> dict:
    nodes = {n: org.node_info(db, n)["name"] for n in (r.from_node_id, r.to_node_id)}
    now = clock.now()
    base = {"id": r.id, "kind": r.kind, "state": r.state, "urgent": r.urgent, "reason": r.reason, "patient": r.package["patient"], "from": {"id": r.from_node_id, "name": nodes[r.from_node_id]},
            "to": {"id": r.to_node_id, "name": nodes[r.to_node_id]}, "created_at": r.created_at.isoformat(), "updated_at": r.updated_at.isoformat(), "due_at": r.due_at.isoformat() if r.due_at else None,
            "overdue": bool(r.due_at and r.due_at < now and r.state != FINAL)}
    if full:
        route = _route(db, r)
        steps = [{"from": s.frm, "to": s.to, "at": s.at.isoformat(), "role": s.role_code} for s in db.scalars(select(Step).where(Step.referral_id == r.id).order_by(Step.seq))]
        base |= {"package": r.package, "conclusion": r.conclusion, "decline": r.decline, "epicrisis": r.epicrisis, "plan": r.plan, "steps": steps, "route": r.route_code,
                 "moves": [{"to": t["to"], "who": t["who"], "require": t.get("require", [])} for t in route["transitions"] if t["from"] == r.state]}
    return base


def print_form(db: Session, p, r: Referral, code: str, lang: str) -> dict:
    access(db, p, r)
    tpl = registry.published(db, code) if code.startswith("doc.") else None
    doc_id = {"net_conclusion": (r.conclusion or {}).get("document_id"), "net_epicrisis": (r.epicrisis or {}).get("document_id")}.get(tpl["source"]) if tpl else None
    if not tpl or not doc_id:
        raise NotFound("network.print_not_found", "Такой печатной формы для этого направления нет или документ ещё не подписан.")
    doc = documents.get(db, doc_id)
    return registry.render_document(tpl, doc["content"], doc, lang)
