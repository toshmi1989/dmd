from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from dmd.core.db import get_db
from dmd.modules.identity.contract import Principal, actor, auth, require, scope_nodes
from dmd.modules.staff import contract as staff

from . import service

router = APIRouter(prefix="/api/org", tags=["org"])
_out = lambda n: {"id": n.id, "parent_id": n.parent_id, "type": n.type, "name": n.name, "status": n.status, "params": n.params}


@router.get("/types")
def types(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.node_types(db)


@router.get("/tree")
def tree(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Дерево в пределах области пользователя: руководитель видит свой район, а не чужой."""
    return [_out(n) for n in service.tree(db, scope_nodes(db, p, "org.view"))]


class NodeIn(BaseModel):
    parent_id: str | None = None
    type: str
    name: str
    params: dict = {}


@router.post("/nodes", status_code=201)
def create(body: NodeIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, "org.manage", body.parent_id)
    return _out(service.create(db, actor(request, p), parent_id=body.parent_id, type=body.type, name=body.name, params=body.params))


class NodePatch(BaseModel):
    name: str | None = None
    params: dict | None = None
    parent_id: str | None = None


@router.patch("/nodes/{node_id}")
def update(node_id: str, body: NodePatch, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, "org.manage", node_id)
    if body.parent_id:
        require(db, p, "org.manage", body.parent_id)
    node, warnings = service.update(db, actor(request, p), node_id, name=body.name, params=body.params, parent_id=body.parent_id)
    return {**_out(node), "warnings": warnings}


def _dependents(db: Session, node_id: str) -> dict:
    return {**staff.dependents(db, node_id), "children": service.children_active(db, node_id)}


@router.get("/nodes/{node_id}/dependents")
def dependents(node_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, "org.view", node_id)
    return _dependents(db, node_id)


class StatusIn(BaseModel):
    status: str   # active / suspended / archived


@router.post("/nodes/{node_id}/status")
def set_status(node_id: str, body: StatusIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, "org.manage", node_id)
    if body.status not in ("active", "suspended", "archived"):
        from dmd.core.errors import DomainError
        raise DomainError("org.node.bad_status", "Состояние узла: active, suspended или archived.")
    return _out(service.set_status(db, actor(request, p), node_id, body.status, _dependents(db, node_id)))
