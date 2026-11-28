from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from dmd.core.db import get_db
from dmd.modules.identity.contract import Principal, account_labels, auth, scope_nodes

from . import service

router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("")
def list_events(type: str | None = None, obj: str | None = None, account_id: str | None = None, limit: int = 100,
                p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Журнал действий. Видны события узлов, на которые у пользователя есть право audit.read."""
    nodes = scope_nodes(db, p, "audit.read")   # None — вся платформа
    rows = service.find(db, type_prefix=type, obj=obj, account_id=account_id, node_ids=nodes, limit=limit)
    who = account_labels(db, list({r.actor_account_id for r in rows if r.actor_account_id}))
    return [{"id": r.id, "ts": r.ts, "type": r.type, "actor_account_id": r.actor_account_id, "actor": who.get(r.actor_account_id), "actor_ip": r.actor_ip,
             "node_id": r.node_id, "obj": r.obj, "payload": r.payload} for r in rows]
