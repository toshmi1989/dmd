from datetime import date

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from dmd.core.db import get_db
from dmd.modules.identity.contract import Principal, actor, auth, require, scope_nodes

from . import service
from .contract import info

router = APIRouter(prefix="/api/patients", tags=["patients"])


class PatientIn(BaseModel):
    full_name: str
    sex: str
    birth_date: date
    node_id: str
    pinfl: str | None = None
    allergies: list[str] = []
    chronic: list[str] = []
    pregnant: bool = False


@router.post("", status_code=201)
def create(body: PatientIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, "patients.manage", body.node_id)
    return info(db, service.create(db, actor(request, p), **body.model_dump()).id)


@router.get("")
def search(q: str = "", p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    rows = service.search(db, scope_nodes(db, p, "patients.view"), q)
    return {"items": [info(db, x.id) for x in rows[:50]], "more": len(rows) > 50}


@router.get("/{patient_id}")
def get(patient_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    out = info(db, patient_id)
    require(db, p, "patients.view", out["node_id"])
    return out
