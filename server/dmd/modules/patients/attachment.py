"""Смена прикрепления (ТЗ, Д.1 п. 4–6): заявление → решение принимающей поликлиники в течение 3 рабочих дней; отказ только мотивированный;
смена не чаще раза в квартал и двух раз в год; несовершеннолетние этим порядком не переводятся. Карта (подписанные записи) принадлежит пациенту и остаётся с ним."""
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from dmd.core import clock, events
from dmd.core.db import new_id
from dmd.core.errors import Conflict, DomainError, NotFound
from dmd.modules.org import contract as org

from . import service
from .models import Attachment

TYPES = ("clinic1", "clinic2", "branch")
WORKING_DAYS = 3


def add_working_days(start: datetime, n: int) -> datetime:
    d = start
    while n > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def _limits(db: Session, patient_id: str) -> None:
    now = clock.now()
    done = [a.decided_at for a in db.scalars(select(Attachment).where(Attachment.patient_id == patient_id, Attachment.state == "approved")) if a.decided_at]
    if any(d >= now - timedelta(days=91) for d in done):
        raise Conflict("patients.attach_quarter", "Прикрепление меняется не чаще одного раза в квартал.")
    if sum(1 for d in done if d.year == now.year) >= 2:
        raise Conflict("patients.attach_year", "Прикрепление меняется не чаще двух раз в год.")


def request(db: Session, actor: events.Actor, patient_id: str, to_node_id: str, reason: str) -> Attachment:
    p = service.get(db, patient_id)
    ctx = service.context(p)
    if ctx.get("age", 99) < 18:
        raise DomainError("patients.attach_minor", "Несовершеннолетних этим порядком не переводят.")
    to = org.node_info(db, to_node_id)
    if to["type"] not in TYPES or to["status"] != "active" or to_node_id == p.node_id:
        raise DomainError("patients.attach_target", "Выберите другую действующую поликлинику или филиал.")
    if db.scalar(select(Attachment.id).where(Attachment.patient_id == patient_id, Attachment.state == "pending")):
        raise Conflict("patients.attach_pending", "Заявление уже подано и ждёт решения.")
    _limits(db, patient_id)
    a = Attachment(id=new_id(), patient_id=patient_id, from_node_id=p.node_id, to_node_id=to_node_id, state="pending", reason=reason.strip()[:500], created_at=clock.now(), created_by=actor.account_id,
                   due_at=add_working_days(clock.now(), WORKING_DAYS))
    db.add(a)
    db.flush()
    events.publish(db, events.Event("patients.attachment_requested", {"patient_id": patient_id, "to": to_node_id}, to_node_id, f"attachment:{a.id}"), actor)
    return a


def decide(db: Session, actor: events.Actor, attachment_id: str, approve: bool, reason: str) -> Attachment:
    a = db.get(Attachment, attachment_id)
    if not a:
        raise NotFound("patients.attach_not_found", "Заявление не найдено.")
    if a.state != "pending":
        raise Conflict("patients.attach_decided", "По заявлению решение уже принято.")
    if not approve and len(reason.strip()) < 5:
        raise DomainError("patients.attach_reason", "Отказ должен быть мотивированным: напишите причину.")
    if approve:
        _limits(db, a.patient_id)
        p = service.get(db, a.patient_id)
        p.node_id = a.to_node_id
    a.state, a.decision, a.decided_at, a.decided_by = "approved" if approve else "rejected", reason.strip()[:500], clock.now(), actor.account_id
    db.flush()
    events.publish(db, events.Event("patients.attachment_decided", {"patient_id": a.patient_id, "approved": approve, "to": a.to_node_id, "from": a.from_node_id}, a.to_node_id, f"attachment:{a.id}"), actor)
    return a


def out(db: Session, a: Attachment) -> dict:
    p = service.get(db, a.patient_id)
    now = clock.now()
    return {"id": a.id, "patient": {"id": p.id, "full_name": p.full_name, "age": service.context(p).get("age")}, "from": org.node_info(db, a.from_node_id)["name"], "to": org.node_info(db, a.to_node_id)["name"],
            "to_node_id": a.to_node_id, "state": a.state, "reason": a.reason, "decision": a.decision, "due_at": a.due_at.isoformat(), "overdue": a.state == "pending" and a.due_at < now, "created_at": a.created_at.isoformat()}


def listing(db: Session, node_ids: list[str] | None, state: str | None) -> list[Attachment]:
    q = select(Attachment).order_by(Attachment.created_at.desc()).limit(200)
    if node_ids is not None:
        q = q.where(Attachment.to_node_id.in_(node_ids))
    if state:
        q = q.where(Attachment.state == state)
    return list(db.scalars(q))
