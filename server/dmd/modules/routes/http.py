from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from dmd.core.db import get_db
from dmd.modules.identity.contract import Principal, auth
from dmd.modules.registry import contract as registry

from . import engine

router = APIRouter(prefix="/api/routes", tags=["routes"])


class CheckIn(BaseModel):
    frm: str
    to: str
    role: str
    data: dict[str, Any] = {}


@router.post("/{code}/check")
def check(code: str, body: CheckIn, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return engine.check(registry.published(db, code), frm=body.frm, to=body.to, role=body.role, data=body.data)
