"""Запись к специалисту по направлению: свободные времена из расписания (описание dict.specialist.schedule) и запись (ТЗ, Б.2, строка 31)."""
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from dmd.core import clock, events
from dmd.core.db import new_id
from dmd.core.errors import Conflict, DomainError

from dmd.modules.registry import contract as registry

from . import bookings
from .models import ReferralBooking, Visit, VisitForm, VisitOrder

SCHEDULE = "dict.specialist.schedule"
OUTCOME = "form.doctor.outcome"


def _referral(db: Session, v: Visit, code: str) -> None:
    if not db.scalar(select(VisitOrder.id).where(VisitOrder.visit_id == v.id, VisitOrder.kind == "referral", VisitOrder.code == code)):
        raise Conflict("visits.no_referral", "Сначала назначьте направление к этому специалисту.")


def slots(db: Session, v: Visit, code: str) -> list[dict]:
    """Свободные времена специалистов этого профиля на ближайшие дни; прошедшее время не предлагается."""
    _referral(db, v, code)
    cfg = registry.published(db, SCHEDULE)
    taken = {(b.doctor_id, b.day, b.time) for b in db.scalars(select(ReferralBooking).where(ReferralBooking.code == code))}
    now, out = bookings.local_now(), []
    h, m = map(int, cfg["start"].split(":"))
    eh, em = map(int, cfg["end"].split(":"))
    for n in range(cfg["days_ahead"] + 1):
        day = now.date() + timedelta(days=n)
        if day.isoweekday() not in cfg["weekdays"]:
            continue
        t = h * 60 + m
        while t < eh * 60 + em:
            hm = f"{t // 60:02d}:{t % 60:02d}"
            t += cfg["step_minutes"]
            if day == now.date() and hm <= f"{now.hour:02d}:{now.minute:02d}":
                continue
            for d in cfg["specialists"].get(code, []):
                if (d["id"], day, hm) not in taken:
                    out.append({"id": f"{d['id']}|{day.isoformat()}|{hm}", "doctor": {"id": d["id"], "name": d["name"]}, "room": d["room"], "date": day.isoformat(), "time": hm})
    return out


def book(db: Session, actor: events.Actor, v: Visit, code: str, slot_id: str) -> dict:
    """Записывает пациента к специалисту; дата записи подставляется в «следующий приём» исхода визита."""
    from . import service
    service._editable(v)
    free = {s["id"]: s for s in slots(db, v, code)}
    if slot_id not in free:
        raise Conflict("visits.slot_unavailable", "Это время уже занято или прошло. Выберите другое.")
    s = free[slot_id]
    old = db.scalar(select(ReferralBooking).where(ReferralBooking.visit_id == v.id, ReferralBooking.code == code))
    if old:
        db.delete(old)
        db.flush()
    from datetime import date
    db.add(ReferralBooking(id=new_id(), visit_id=v.id, patient_id=v.patient_id, code=code, doctor_id=s["doctor"]["id"], doctor_name=s["doctor"]["name"], room=s["room"],
                           day=date.fromisoformat(s["date"]), time=s["time"], created_at=clock.now()))
    row = db.scalar(select(VisitForm).where(VisitForm.visit_id == v.id, VisitForm.form_code == OUTCOME))
    if row is None and registry.exists(db, OUTCOME):
        form = registry.published(db, OUTCOME)
        row = VisitForm(id=new_id(), visit_id=v.id, patient_id=v.patient_id, form_code=OUTCOME, form_version=form["version"], answers={}, state="draft", role_code="role.family_doctor", updated_at=clock.now())
        db.add(row)
    if row is not None:
        row.answers = {**row.answers, "next": s["date"]}
    db.flush()
    events.publish(db, events.Event("visits.referral_booked", {"visit_id": v.id, "code": code, "booking": {"doctor": s["doctor"], "room": s["room"], "date": s["date"], "time": s["time"]}}, v.node_id, f"visit:{v.id}"), actor)
    return {"doctor": s["doctor"], "room": s["room"], "date": s["date"], "time": s["time"], "code": code}


def of_visit(db: Session, visit_id: str) -> dict[str, dict]:
    return {b.code: {"doctor": {"id": b.doctor_id, "name": b.doctor_name}, "room": b.room, "date": b.day.isoformat(), "time": b.time} for b in db.scalars(select(ReferralBooking).where(ReferralBooking.visit_id == visit_id))}
