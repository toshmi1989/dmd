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
