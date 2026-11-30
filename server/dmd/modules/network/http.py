from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from dmd.core.db import get_db
from dmd.modules.identity.contract import Principal, actor, auth, can, require
from dmd.modules.org import contract as org

from . import service

router = APIRouter(prefix="/api/network", tags=["network"])


class SendIn(BaseModel):
    kind: str
    patient_id: str
    to_node_id: str
    reason: str
    urgent: bool = False


@router.post("/referrals", status_code=201)
def send(body: SendIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.out(db, service.send(db, actor(request, p), p, **body.model_dump()), True)


@router.get("/referrals")
def listing(box: str = "out", state: str | None = None, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return [service.out(db, r) for r in service.listing(db, p, "in" if box == "in" else "out", state)]


@router.get("/targets")
def targets(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Куда можно направить: действующие больницы и консультативные подразделения сети."""
    return [{"id": n["id"], "name": n["name"], "type": n["type"]} for n in org.nodes_of_type(db, ["hospital", "clinic2", "clinic1"]) if n.get("status", "active") == "active"]


@router.get("/referrals/{referral_id}")
def get(referral_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    r = service.get(db, referral_id)
    side = service.access(db, p, r)
    return {**service.out(db, r, True), "side": side}


class MoveIn(BaseModel):
    to: str
    data: dict[str, Any] = {}


@router.post("/referrals/{referral_id}/move")
def move(referral_id: str, body: MoveIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    r = service.get(db, referral_id)
    service.access(db, p, r)
    return service.out(db, service.move(db, actor(request, p), p, r, body.to, body.data), True)


@router.post("/referrals/{referral_id}/card")
def card(referral_id: str, request: Request, lang: str = "uz", p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.request_card(db, actor(request, p), p, service.get(db, referral_id), lang if lang in ("uz", "ru") else "uz")


@router.get("/referrals/{referral_id}/print/{code}")
def print_form(referral_id: str, code: str, lang: str = "uz", p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Печатная форма заключения или выписного эпикриза по подписанному документу направления."""
    return service.print_form(db, p, service.get(db, referral_id), code, lang if lang in ("uz", "ru") else "uz")


@router.get("/me")
def me(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return {"send": can(db, p, "network.send", None) or _any(db, p, "network.send"), "receive": _any(db, p, "network.receive")}


def _any(db: Session, p: Principal, perm: str) -> bool:
    from dmd.modules.identity.contract import scope_nodes
    from dmd.core.errors import Forbidden
    try:
        scope_nodes(db, p, perm)
        return True
    except Forbidden:
        return False
