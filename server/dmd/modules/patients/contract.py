"""Контракт модуля «Пациенты», версия 1. Событие: patients.created."""
from sqlalchemy.orm import Session

from . import service

CONTRACT_VERSION = 1


def info(db: Session, patient_id: str) -> dict:
    """Шапка пациента и то, что нужно условиям форм: пол, возраст, состояния."""
    p = service.get(db, patient_id)
    return {"id": p.id, "full_name": p.full_name, "sex": p.sex, "birth_date": p.birth_date.isoformat(), "node_id": p.node_id,
            "allergies": list(p.allergies), "risk_group": p.risk_group, "priority": list(p.priority or []), "doctor_id": p.doctor_id, "nurse_id": p.nurse_id,
            "sandbox": p.sandbox, "phone": p.phone or "", **service.context(p)}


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


def allergy_hit(allergies: list[str], drug: dict) -> str | None:
    """Совпадает ли аллергия пациента с препаратом: по названию (рус., лат., узб.), по группе (allergens из справочника МНН). Возвращает совпавшую запись аллергии."""
    keys = [str(k).lower() for k in drug.get("allergens", [])]
    for part in (drug.get("latin"), (drug.get("title") or {}).get("ru"), (drug.get("title") or {}).get("uz")):
        if part and len(str(part)) >= 5:
            keys.append(str(part).lower()[:6])
    for a in allergies:
        low = str(a).lower()
        if any(k and (k in low or low[:6] in k) for k in keys if len(low) >= 4):
            return a
    return None


def set_pregnant(db: Session, actor, patient_id: str, value: bool) -> None:
    """Признак беременности ведёт модуль «Сопровождение»: он ставит и снимает его вместе с учётом беременности."""
    from dmd.core import events
    p = service.get(db, patient_id)
    if value and p.sex != "f":
        from dmd.core.errors import DomainError
        raise DomainError("patients.bad_pregnant", "Беременность отмечается только у пациентки.")
    if p.pregnant != value:
        p.pregnant = value
        db.flush()
        events.publish(db, events.Event("patients.pregnancy_flag", {"value": value}, p.node_id, f"patient:{p.id}"), actor)


def create_newborn(db: Session, actor, mother_id: str, *, full_name: str, sex: str, birth_date) -> dict:
    """Карта новорождённого в учреждении матери (без ПИНФЛ: его выдают позже)."""
    mother = service.get(db, mother_id)
    child = service.create(db, actor, full_name=full_name, sex=sex, birth_date=birth_date, node_id=mother.node_id)
    return info(db, child.id)


def panel(db: Session, *, doctor_id: str | None = None, nurse_id: str | None = None) -> list[dict]:
    """Контингент участка: пациенты семейного врача (doctor_id) или семейной медсестры (nurse_id)."""
    from sqlalchemy import select

    from .models import Patient
    q = select(Patient)
    if doctor_id:
        q = q.where(Patient.doctor_id == doctor_id)
    elif nurse_id:
        q = q.where(Patient.nurse_id == nurse_id)
    else:
        return []
    return [{"id": p.id, "full_name": p.full_name, "sex": p.sex, "birth_date": p.birth_date.isoformat(), "node_id": p.node_id, "risk_group": p.risk_group,
             "doctor_id": p.doctor_id, "nurse_id": p.nurse_id, "phone": p.phone or "", **service.context(p)} for p in db.scalars(q.order_by(Patient.full_name))]


def set_panel(db: Session, actor, patient_id: str, *, doctor_id: str | None, nurse_id: str | None) -> dict:
    """Прикрепить к участку: семейный врач и семейная медсестра (учётные записи). None — снять."""
    from dmd.core import events
    p = service.get(db, patient_id)
    p.doctor_id, p.nurse_id = doctor_id, nurse_id
    db.flush()
    events.publish(db, events.Event("patients.panel_set", {"doctor_id": doctor_id, "nurse_id": nurse_id}, p.node_id, f"patient:{p.id}"), actor)
    return info(db, p.id)


def pinfl_of(db: Session, patient_id: str) -> str | None:
    return service.get(db, patient_id).pinfl


def panel_row(db: Session, patient_id: str) -> dict:
    """Строка контингента участка (как в panel) для одного пациента."""
    p = service.get(db, patient_id)
    return {"id": p.id, "full_name": p.full_name, "sex": p.sex, "birth_date": p.birth_date.isoformat(), "node_id": p.node_id, "risk_group": p.risk_group,
            "doctor_id": p.doctor_id, "nurse_id": p.nurse_id, "phone": p.phone or "", **service.context(p)}


def attach_nodes(db: Session) -> list[str]:
    """Учреждения, к которым прикреплён хоть один пациент."""
    from sqlalchemy import select

    from .models import Patient
    return list(db.scalars(select(Patient.node_id).distinct()))
