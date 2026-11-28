from sqlalchemy import select
from sqlalchemy.orm import Session

from dmd.core import clock, events
from dmd.core.db import new_id

from .models import AuditEvent


@events.sink
def record(db: Session, event: events.Event, actor: events.Actor) -> None:
    db.add(AuditEvent(id=new_id(), ts=clock.now(), type=event.type, actor_account_id=actor.account_id, actor_ip=actor.ip,
                      node_id=event.node_id, obj=event.obj, payload=event.payload))
    db.flush()


def find(db: Session, *, type_prefix: str | None = None, obj: str | None = None, account_id: str | None = None,
         node_ids: list[str] | None = None, limit: int = 100) -> list[AuditEvent]:
    q = select(AuditEvent).order_by(AuditEvent.ts.desc(), AuditEvent.id).limit(min(limit, 500))
    if type_prefix:
        q = q.where(AuditEvent.type.startswith(type_prefix))
    if obj:
        q = q.where(AuditEvent.obj == obj)
    if account_id:
        q = q.where(AuditEvent.actor_account_id == account_id)
    if node_ids is not None:
        q = q.where(AuditEvent.node_id.in_(node_ids))
    return list(db.scalars(q))
