"""Контракт модуля «Пациенты», версия 1. Событие: patients.created."""
from sqlalchemy.orm import Session

from . import service

CONTRACT_VERSION = 1


def info(db: Session, patient_id: str) -> dict:
    """Шапка пациента и то, что нужно условиям форм: пол, возраст, состояния."""
    p = service.get(db, patient_id)
    return {"id": p.id, "full_name": p.full_name, "sex": p.sex, "birth_date": p.birth_date.isoformat(), "node_id": p.node_id,
            "allergies": list(p.allergies), "risk_group": p.risk_group, **service.context(p)}


def set_risk_group(db: Session, patient_id: str, group: int | None) -> None:
    service.get(db, patient_id).risk_group = group


def create_sandbox(db: Session, actor, *, full_name: str, sex: str, birth_date, node_id: str, pinfl: str) -> dict:
    """Пациент, который сам завёл кабинет (испытательный контур: вымышленные данные)."""
    p = service.create(db, actor, full_name=full_name, sex=sex, birth_date=birth_date, node_id=node_id, pinfl=pinfl, sandbox=True)
    return info(db, p.id)


def by_pinfl(db: Session, pinfl: str) -> str | None:
    from sqlalchemy import select

    from .models import Patient
    return db.scalar(select(Patient.id).where(Patient.pinfl == pinfl))
