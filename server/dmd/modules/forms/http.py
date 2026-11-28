from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from dmd.core.db import get_db
from dmd.modules.identity.contract import Principal, auth
from dmd.modules.registry import contract as registry

from . import engine

router = APIRouter(prefix="/api/forms", tags=["forms"])


class RunIn(BaseModel):
    answers: dict[str, Any] = {}
    patient: dict[str, Any] = {}
    role: str | None = None
    version: int | None = None    # начатый визит дорабатывается по своей версии формы (ТЗ 6.3)


@router.post("/{code}/run")
def run(code: str, body: RunIn, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    form = registry.version(db, code, body.version) if body.version else registry.published(db, code)
    return {"applies": engine.applies(form, body.patient), **engine.run(form, body.answers, body.patient, body.role)}
