"""Контракт модуля «Визит», версия 2.

События: visits.created; visits.stage_changed {from, to, branched, notify, patient_id}; visits.form_done, visits.form_refused {form, version};
visits.history_seen {cards}; bookings.created/cancelled/no_show {patient_id, day, time}. Подписание публикует documents.signed модуля «Документы».
Функции для кабинета пациента: свободное время, запись, мои записи, отмена.
"""
from datetime import date

from sqlalchemy.orm import Session

CONTRACT_VERSION = 2


def booking_slots(db: Session, node_id: str, day: date) -> list[dict]:
    from . import bookings
    return bookings.slots(db, node_id, day)


def book_online(db: Session, actor, patient_id: str, day: date, time: str, application: dict | None) -> dict:
    """Онлайн-запись самим пациентом: проблема обязательна, красные флаги дают «вызовите скорую — 103»."""
    from . import bookings
    return bookings.out(db, bookings.create(db, actor, patient_id=patient_id, day=day, time=time, source="online", application=application))


def bookings_of(db: Session, patient_id: str, limit: int = 30) -> list[dict]:
    from sqlalchemy import select

    from . import bookings
    from .models import Booking
    return [bookings.out(db, b) for b in db.scalars(select(Booking).where(Booking.patient_id == patient_id).order_by(Booking.day.desc(), Booking.time.desc()).limit(limit))]


def cancel_booking(db: Session, actor, patient_id: str, booking_id: str) -> dict:
    from dmd.core.errors import Forbidden

    from . import bookings
    b = bookings.get(db, booking_id)
    if b.patient_id != patient_id:
        raise Forbidden("bookings.not_yours", "Эта запись принадлежит другому пациенту.")
    return bookings.out(db, bookings.cancel(db, actor, b, "patient"))


def stats(db: Session, node_ids: list[str] | None, since) -> dict:
    """Показатели визитов для отчёта пилота: сколько начато, сколько подписано, доля полей, заполненных автоматически."""
    from sqlalchemy import func, select

    from .models import Visit, VisitForm
    q = select(func.count(), func.count(Visit.document_id)).where(Visit.created_at >= since)
    if node_ids is not None:
        q = q.where(Visit.node_id.in_(node_ids))
    total, signed = db.execute(q).one()
    f = select(VisitForm.state, func.count()).join(Visit, Visit.id == VisitForm.visit_id).where(Visit.created_at >= since, VisitForm.state.in_(("done", "carried", "prefilled"))).group_by(VisitForm.state)
    if node_ids is not None:
        f = f.where(Visit.node_id.in_(node_ids))
    by = dict(db.execute(f).all())
    return {"total": total, "signed": signed, "forms": sum(by.values()), "auto_forms": by.get("carried", 0) + by.get("prefilled", 0)}
