"""Контракт модуля «Журнал аудита», версия 2. Получает все события через core.events.sink. Соседям отдаёт только чтение для отчётов (пилот)."""
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

CONTRACT_VERSION = 2


def events_since(db: Session, type_prefix: str, since: datetime, node_ids: list[str] | None = None, limit: int = 50000) -> list[dict]:
    """События типа (по началу названия) после момента since, от старых к новым: ts, type, obj, actor, node_id, payload."""
    from .models import AuditEvent
    q = select(AuditEvent).where(AuditEvent.type.startswith(type_prefix), AuditEvent.ts >= since).order_by(AuditEvent.seq).limit(limit)
    if node_ids is not None:
        q = q.where(AuditEvent.node_id.in_(node_ids))
    return [{"ts": e.ts, "type": e.type, "obj": e.obj, "actor": e.actor_account_id, "node_id": e.node_id, "payload": e.payload} for e in db.scalars(q)]
