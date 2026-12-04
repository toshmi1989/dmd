from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dmd.core import clock, events
from dmd.core.db import new_id
from dmd.core.errors import NotFound
from dmd.modules.documents import contract as documents

from . import adapters, fhir
from .models import Outbox, Setting

MAX_ATTEMPTS = 8


def online(db: Session, adapter: str) -> bool:
    s = db.get(Setting, adapter)
    return True if not s else s.online


def set_online(db: Session, actor: events.Actor, adapter: str, value: bool) -> None:
    if adapter not in adapters.ADAPTERS:
        raise NotFound("integrations.unknown_adapter", "Такого адаптера нет.")
    s = db.get(Setting, adapter) or Setting(adapter=adapter)
    s.online = value
    db.add(s)
    db.flush()
    events.publish(db, events.Event("integrations.availability", {"adapter": adapter, "online": value}, None, f"adapter:{adapter}"), actor)


def enqueue(db: Session, adapter: str, kind: str, obj: str, node_id: str | None, payload: dict) -> Outbox:
    m = Outbox(id=new_id(), adapter=adapter, kind=kind, obj=obj, node_id=node_id, payload=payload, state="queued", next_at=clock.now(), created_at=clock.now())
    db.add(m)
    db.flush()
    return m


@events.subscribe("documents.signed")
def _signed(db: Session, e: events.Event, actor: events.Actor) -> None:
    """Подписанная запись визита уходит в государственную систему как FHIR-пакет; приём от этого не зависит."""
    if e.payload.get("kind") != "visit_record" or not e.obj:
        return
    doc = documents.get(db, e.obj.split(":", 1)[1])
    if doc:
        enqueue(db, "dmed", "fhir.visit", e.obj, e.node_id, fhir.bundle_of_visit(doc))


def drain(db: Session, limit: int = 50, force: bool = False) -> dict:
    """Доставляет готовое к отправке. Неудача — повтор позже (1, 2, 4, … минут, до часа); после MAX_ATTEMPTS — «dead», дальше только вручную."""
    sent = failed = 0
    for m in list(db.scalars(select(Outbox).where(Outbox.state == "queued", *([] if force else [Outbox.next_at <= clock.now()])).order_by(Outbox.created_at).limit(limit))):
        try:
            adapters.deliver(m.adapter, m.kind, m.obj, m.payload, online(db, m.adapter))
            m.state, m.sent_at, m.last_error = "sent", clock.now(), ""
            sent += 1
        except adapters.Unavailable as ex:
            m.attempts += 1
            m.last_error = str(ex)[:300]
            m.state = "dead" if m.attempts >= MAX_ATTEMPTS else "queued"
            m.next_at = clock.now() + timedelta(minutes=min(2 ** (m.attempts - 1), 60))
            failed += 1
    db.flush()
    return {"sent": sent, "failed": failed}


def drain_all(db: Session, batch: int = 50, cap: int = 5000) -> dict:
    """Ручная доставка: очередь опустошается целиком, а не только 50 старейших (иначе свежие сообщения так и остаются в очереди,
    хотя администратор нажал «отправить»). Останавливается, когда порция не дала ни одной отправки (система недоступна) или достигнут предел."""
    total = {"sent": 0, "failed": 0}
    while total["sent"] + total["failed"] < cap:
        r = drain(db, limit=batch, force=True)
        total["sent"] += r["sent"]
        total["failed"] += r["failed"]
        if r["sent"] == 0:
            break
    return total


def retry(db: Session, actor: events.Actor, message_id: str) -> Outbox:
    m = db.get(Outbox, message_id)
    if not m:
        raise NotFound("integrations.not_found", "Сообщения нет в очереди.")
    m.state, m.attempts, m.next_at = "queued", 0, clock.now()
    db.flush()
    events.publish(db, events.Event("integrations.retry", {"adapter": m.adapter, "kind": m.kind}, m.node_id, f"outbox:{m.id}"), actor)
    return m


def status(db: Session) -> dict:
    counts = {(a, s): n for a, s, n in db.execute(select(Outbox.adapter, Outbox.state, func.count()).group_by(Outbox.adapter, Outbox.state)).all()}
    return {"adapters": [{"code": a.code, "title": a.title, "online": online(db, a.code), **{s: counts.get((a.code, s), 0) for s in ("queued", "sent", "dead")}} for a in adapters.ADAPTERS.values()]}


def recent(db: Session, state: str | None, limit: int = 50) -> list[dict]:
    q = select(Outbox).order_by(Outbox.created_at.desc()).limit(limit)
    if state:
        q = q.where(Outbox.state == state)
    return [{"id": m.id, "adapter": m.adapter, "kind": m.kind, "obj": m.obj, "state": m.state, "attempts": m.attempts, "last_error": m.last_error, "created_at": m.created_at.isoformat(),
             "sent_at": m.sent_at.isoformat() if m.sent_at else None, "next_at": m.next_at.isoformat()} for m in db.scalars(q)]


def fhir_of(db: Session, document_id: str) -> dict:
    doc = documents.get(db, document_id)
    if not doc or doc["kind"] != "visit_record":
        raise NotFound("integrations.not_found", "Подписанной записи визита нет.")
    return fhir.bundle_of_visit(doc)
