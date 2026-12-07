from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from dmd.core import clock, events
from dmd.core.db import new_id
from dmd.core.errors import Conflict, DomainError, NotFound

from .models import Patient


def age_months(birth: date, today: date | None = None) -> int:
    today = today or clock.now().date()
    return max(0, (today.year - birth.year) * 12 + today.month - birth.month - (1 if today.day < birth.day else 0))


def context(p: Patient) -> dict:
    """Что о пациенте видят условия форм и правил: пол, возраст, состояния (ТЗ 7.1 Б)."""
    m = age_months(p.birth_date)
    return {"sex": p.sex, "age": m // 12, "age_months": m, "pregnant": p.pregnant, "chronic": list(p.chronic), "chronic_count": len(p.chronic)}


def get(db: Session, patient_id: str) -> Patient:
    p = db.get(Patient, patient_id)
    if not p:
        raise NotFound("patients.not_found", "Пациент не найден.")
    return p


def create(db: Session, actor: events.Actor, *, full_name: str, sex: str, birth_date: date, node_id: str, pinfl: str | None = None,
           allergies: list | None = None, chronic: list | None = None, pregnant: bool = False, sandbox: bool = False, phone: str = "") -> Patient:
    if sex not in ("f", "m"):
        raise DomainError("patients.bad_sex", "Укажите пол: женский или мужской.")
    if birth_date > clock.now().date():
        raise DomainError("patients.bad_birth_date", "Дата рождения не может быть в будущем.")
    if pinfl is not None:
        pinfl = pinfl.strip()
        if not (pinfl.isdigit() and len(pinfl) == 14):
            raise DomainError("patients.bad_pinfl", "ПИНФЛ — ровно 14 цифр. Проверьте ввод.")
        if db.scalar(select(Patient.id).where(Patient.pinfl == pinfl)):
            raise Conflict("patients.exists", "Пациент с таким ПИНФЛ уже есть. Найдите его поиском.")
    if pregnant and sex != "f":
        raise DomainError("patients.bad_pregnant", "Беременность отмечается только у пациентки.")
    p = Patient(id=new_id(), pinfl=pinfl, full_name=full_name.strip(), sex=sex, birth_date=birth_date, node_id=node_id, allergies=allergies or [],
                chronic=chronic or [], pregnant=pregnant, sandbox=sandbox, phone=clean_phone(phone), created_at=clock.now())
    db.add(p)
    db.flush()
    events.publish(db, events.Event("patients.created", {"sandbox": sandbox}, node_id, f"patient:{p.id}"), actor)   # без персональных данных в журнале
    return p


def clean_phone(raw: str | None) -> str:
    """Телефон: цифры и «+», 9–15 цифр (узбекский номер — 12 с кодом 998). Пусто — телефона нет."""
    raw = (raw or "").strip()
    if not raw:
        return ""
    digits = "".join(ch for ch in raw if ch.isdigit())
    if not 9 <= len(digits) <= 15:
        raise DomainError("patients.bad_phone", "Телефон: от 9 до 15 цифр, например +998 90 123 45 67.")
    return ("+" if raw.startswith("+") or len(digits) == 12 else "") + digits


def set_phone(db: Session, actor: events.Actor, patient_id: str, phone: str) -> Patient:
    p = get(db, patient_id)
    p.phone = clean_phone(phone)
    db.flush()
    events.publish(db, events.Event("patients.phone_set", {"known": bool(p.phone)}, p.node_id, f"patient:{p.id}"), actor)   # сам номер в журнал не пишем
    return p


def search(db: Session, node_ids: list[str] | None, q: str) -> list[Patient]:
    query = select(Patient).order_by(Patient.full_name).limit(51)
    if q.strip().isdigit():
        query = query.where(Patient.pinfl.startswith(q.strip()))
    else:
        query = query.where(Patient.full_name.ilike(f"%{q.strip()}%"))
    if node_ids is not None:
        query = query.where(Patient.node_id.in_(node_ids))
    return list(db.scalars(query))


def set_priority(db: Session, actor: events.Actor, patient_id: str, codes: list[str], allowed: set[str]) -> Patient:
    """Приоритет в очереди ставит регистратура или менеджер по подтверждающим данным; беременность и возраст берутся из карты сами."""
    bad = [c for c in codes if c not in allowed]
    if bad:
        raise DomainError("patients.bad_priority", f"Неизвестный приоритет: {', '.join(bad)}.")
    p = get(db, patient_id)
    p.priority = sorted(set(codes))
    db.flush()
    events.publish(db, events.Event("patients.priority_set", {"codes": p.priority}, p.node_id, f"patient:{p.id}"), actor)
    return p
