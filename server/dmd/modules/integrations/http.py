from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from dmd.core.db import get_db
from dmd.modules.identity.contract import Principal, actor, auth, require

from . import service

router = APIRouter(prefix="/api/integrations", tags=["integrations"])
MANAGE = "integrations.manage"


@router.get("")
def status(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, MANAGE, None)
    return service.status(db)


@router.get("/queue")
def queue(state: str | None = None, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, MANAGE, None)
    return service.recent(db, state)


class OnlineIn(BaseModel):
    online: bool


@router.put("/{adapter}/online")
def online(adapter: str, body: OnlineIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, MANAGE, None)
    service.set_online(db, actor(request, p), adapter, body.online)
    return service.status(db)


@router.post("/queue/{message_id}/retry")
def retry(message_id: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, MANAGE, None)
    service.retry(db, actor(request, p), message_id)
    return {"status": "ok"}


@router.post("/drain")
def drain(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Доставить сейчас всё, что ждёт (по расписанию это делает фоновая задача порциями). Порциями по 50 — до пустой очереди или до первой неудачи."""
    require(db, p, MANAGE, None)
    return service.drain_all(db)


@router.get("/fhir/document/{document_id}")
def fhir_document(document_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, MANAGE, None)
    return service.fhir_of(db, document_id)
