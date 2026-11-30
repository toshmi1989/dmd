from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from dmd.core.db import get_db
from dmd.modules.identity.contract import Principal, actor, auth, require, scope_nodes

from . import inherit

router = APIRouter(prefix="/api/overrides", tags=["registry"])


@router.get("/overridable")
def overridable(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    scope_nodes(db, p, "registry.override")
    return inherit.overridable_list(db)


@router.get("/node/{node_id}")
def of_node(node_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, "registry.override", node_id)
    return inherit.overrides_of(db, node_id)


@router.get("/conflicts")
def conflicts(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    nodes = scope_nodes(db, p, "registry.override")       # None — вся платформа; иначе только переопределения своих учреждений
    return [c for c in inherit.conflicts(db) if nodes is None or c["level"] == "node" and c["target"] in nodes]


class PatchIn(BaseModel):
    code: str
    level: str = "node"
    target: str
    patch: dict[str, Any]


def _scope(db: Session, p: Principal, level: str, target: str) -> None:
    """Учреждение переопределяет у себя; на уровне типа — только администратор сети (право registry.manage)."""
    require(db, p, "registry.override" if level == "node" else "registry.manage", target if level == "node" else None)


@router.put("")
def put(body: PatchIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    _scope(db, p, body.level, body.target)
    o = inherit.set_override(db, actor(request, p), body.code, body.level, body.target, body.patch)
    return {"code": o.code, "level": o.level, "target": o.target, "patch": o.patch}


class KeyIn(BaseModel):
    code: str
    level: str = "node"
    target: str


@router.post("/delete")
def delete(body: KeyIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    _scope(db, p, body.level, body.target)
    inherit.remove(db, actor(request, p), body.code, body.level, body.target)
    return {"status": "ok"}


@router.post("/acknowledge")
def acknowledge(body: KeyIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    _scope(db, p, body.level, body.target)
    inherit.acknowledge(db, actor(request, p), body.code, body.level, body.target)
    return {"status": "ok"}


@router.get("/effective")
def effective(code: str, node_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, "registry.override", node_id)
    return inherit.resolved(db, code, node_id)
