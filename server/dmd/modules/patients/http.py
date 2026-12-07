from datetime import date

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from dmd.core.db import get_db
from dmd.modules.identity.contract import Principal, actor, auth, require, scope_nodes

from . import attachment, service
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
    phone: str = ""


@router.post("", status_code=201)
def create(body: PatientIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, "patients.manage", body.node_id)
    return info(db, service.create(db, actor(request, p), **body.model_dump()).id)


@router.get("")
def search(q: str = "", p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    rows = service.search(db, scope_nodes(db, p, "patients.view"), q)
    return {"items": [info(db, x.id) for x in rows[:50]], "more": len(rows) > 50}


class AttachIn(BaseModel):
    to_node_id: str
    reason: str = ""


@router.post("/{patient_id}/attachment", status_code=201)
def attach_request(patient_id: str, body: AttachIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Заявление на смену прикрепления: подаёт регистратура учреждения пациента (от имени пациента)."""
    require(db, p, "patients.manage", info(db, patient_id)["node_id"])
    return attachment.out(db, attachment.request(db, actor(request, p), patient_id, body.to_node_id, body.reason))


class PriorityIn(BaseModel):
    codes: list[str] = []


@router.put("/{patient_id}/priority")
def set_priority(patient_id: str, body: PriorityIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    from dmd.modules.registry import contract as registry
    require(db, p, "patients.manage", info(db, patient_id)["node_id"])
    allowed = {i["code"] for i in registry.published(db, "dict.queue.priority")["items"]} - {"pregnant", "elderly"}      # эти два берутся из карты
    service.set_priority(db, actor(request, p), patient_id, body.codes, allowed)
    return info(db, patient_id)


class PhoneIn(BaseModel):
    phone: str = ""


@router.put("/{patient_id}/phone")
def set_phone(patient_id: str, body: PhoneIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Телефон для плановых звонков скрининга (ТЗ 7.3): вносит и правит регистратура."""
    require(db, p, "patients.manage", info(db, patient_id)["node_id"])
    service.set_phone(db, actor(request, p), patient_id, body.phone)
    return info(db, patient_id)


class PanelIn(BaseModel):
    doctor_id: str | None = None
    nurse_id: str | None = None


PANEL_ROLES = {"doctor_id": "role.family_doctor", "nurse_id": "role.patronage_nurse"}


@router.get("/{patient_id}/panel")
def panel_options(patient_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Кого можно выбрать участковыми: семейные врачи и семейные медсёстры учреждения пациента."""
    from dmd.modules.identity.contract import holders
    pat = info(db, patient_id)
    node = pat["node_id"]
    require(db, p, "patients.attach", node)          # выбирает тот, кто прикрепляет
    return {**{k: holders(db, role, node) for k, role in PANEL_ROLES.items()}, "current": {k: pat[k] for k in PANEL_ROLES}}


@router.put("/{patient_id}/panel")
def set_panel(patient_id: str, body: PanelIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Прикрепление к участку внутри учреждения (бригада врача и участок медсестры) — администратор учреждения или заведующий (ТЗ 4: «прикрепление населения к бригадам и участкам»)."""
    from dmd.core.errors import DomainError
    from dmd.modules.identity.contract import holders

    from . import contract
    node = info(db, patient_id)["node_id"]
    require(db, p, "patients.attach", node)
    for k, role in PANEL_ROLES.items():
        v = getattr(body, k)
        if v and v not in {h["account_id"] for h in holders(db, role, node)}:
            raise DomainError("patients.panel_bad", "Этот сотрудник не работает в учреждении пациента в нужной роли.", field=k)
    return contract.set_panel(db, actor(request, p), patient_id, doctor_id=body.doctor_id, nurse_id=body.nurse_id)


@router.get("/attachments/queue")
def attach_queue(state: str | None = "pending", p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Заявления в мою поликлинику: решает принимающая сторона."""
    return [attachment.out(db, a) for a in attachment.listing(db, scope_nodes(db, p, "patients.attach"), state)]


class DecideIn(BaseModel):
    approve: bool
    reason: str = ""


@router.post("/attachments/{attachment_id}/decide")
def attach_decide(attachment_id: str, body: DecideIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    from .models import Attachment
    row = db.get(Attachment, attachment_id)
    if row:
        require(db, p, "patients.attach", row.to_node_id)
    return attachment.out(db, attachment.decide(db, actor(request, p), attachment_id, body.approve, body.reason))


@router.get("/{patient_id}")
def get(patient_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    out = info(db, patient_id)
    require(db, p, "patients.view", out["node_id"])
    return out
