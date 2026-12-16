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


REPORT_FIELDS = ["day", "month", "node_id", "stage", "urgent", "kind", "signed", "risk_group", "sex", "age", "age_group", "dx", "dx_group", "purpose",
                 "review_asked", "review_fixed", "review_item"]


def report_rows(db: Session, node_ids: list[str] | None, since, until) -> list[dict]:
    """Плоские строки визитов для отчётов (ТЗ 6.2.8): по строке на визит; значения — то, по чему считают и разрезают."""
    from datetime import timedelta

    from sqlalchemy import select

    from dmd.modules.patients import contract as patients

    from .models import Visit, VisitDx
    q = select(Visit).where(Visit.created_at >= since, Visit.created_at < until + timedelta(days=1)).order_by(Visit.created_at).limit(20000)
    if node_ids is not None:
        q = q.where(Visit.node_id.in_(node_ids))
    visits = list(db.scalars(q))
    main = {}
    if visits:
        for d in db.scalars(select(VisitDx).where(VisitDx.visit_id.in_([v.id for v in visits])).order_by(VisitDx.position)):
            if d.kind == "main":
                main.setdefault(d.visit_id, d.code)
    people: dict[str, dict] = {}
    out = []
    for v in visits:
        pat = people.setdefault(v.patient_id, patients.info(db, v.patient_id))
        age = pat.get("age")
        group = None if age is None else "0–17" if age < 18 else "18–39" if age < 40 else "40–64" if age < 65 else "65+"
        dx = main.get(v.id)
        ok = v.review_ok or {}
        seen, final = set(ok.get("_seen") or []), set(ok.get("_final") or [])
        asked = sorted(seen | final)       # проверка карты: спрашивала ли, и исправил ли врач хоть один пункт (а не подтвердил)
        out.append({"id": v.id, "patient_id": v.patient_id, "day": v.created_at.date().isoformat(), "month": v.created_at.strftime("%Y-%m"), "node_id": v.node_id, "stage": v.stage, "urgent": bool(v.urgent),
                    "kind": v.kind, "signed": v.document_id is not None, "risk_group": v.risk_group, "sex": pat.get("sex"), "age": age, "age_group": group, "dx": dx, "dx_group": dx[0] if dx else None, "purpose": v.purpose,
                    "review_asked": bool(asked), "review_fixed": bool(seen - final) if v.document_id else None, "review_item": asked[0].split(":")[0] if asked else None})
    return out


def panel_facts(db: Session, patient_ids: list[str]) -> dict[str, dict]:
    """Для дашборда участка: дата последнего подписанного визита, последние даты закрытых форм и назначенных исследований,
    число подписанных визитов за год. {patient_id: {"last": date|None, "forms": {code: date}, "orders": {code: date}, "year": int}}."""
    from datetime import timedelta

    from sqlalchemy import func, select

    from dmd.core import clock

    from .models import Visit, VisitForm, VisitOrder
    out: dict[str, dict] = {pid: {"last": None, "forms": {}, "orders": {}, "year": 0} for pid in patient_ids}
    if not patient_ids:
        return out
    year_ago = clock.now() - timedelta(days=365)
    for pid, last in db.execute(select(Visit.patient_id, func.max(Visit.created_at)).where(Visit.patient_id.in_(patient_ids), Visit.document_id.is_not(None)).group_by(Visit.patient_id)):
        out[pid]["last"] = last.date()
    for pid, n in db.execute(select(Visit.patient_id, func.count()).where(Visit.patient_id.in_(patient_ids), Visit.document_id.is_not(None), Visit.created_at >= year_ago).group_by(Visit.patient_id)):
        out[pid]["year"] = n
    signed = select(Visit.id).where(Visit.patient_id.in_(patient_ids), Visit.document_id.is_not(None))
    for pid, code, at in db.execute(select(VisitForm.patient_id, VisitForm.form_code, func.max(VisitForm.updated_at)).where(VisitForm.visit_id.in_(signed), VisitForm.state == "done")
                                    .group_by(VisitForm.patient_id, VisitForm.form_code)):
        out[pid]["forms"][code] = at.date()
    for pid, code, at in db.execute(select(VisitOrder.patient_id, VisitOrder.code, func.max(VisitOrder.created_at)).where(VisitOrder.visit_id.in_(signed))
                                    .group_by(VisitOrder.patient_id, VisitOrder.code)):
        out[pid]["orders"][code] = at.date()
    return out


def program_applies(prog: dict, pat: dict) -> bool:
    """Подпадает ли пациент под программу скрининга (пол, возраст, «только в эти годы»)."""
    from .service import _program_applies
    return _program_applies(prog, pat)
