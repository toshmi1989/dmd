"""Запись на приём (ТЗ, раздел 7): дата и время, заявка пациента, онлайн-запись, неявка и отмена.

Онлайн-запись регистратура только видит: пациента принимает медсестра, регистратура его не «открывает».
Заявка пациента попадает в карточку медсестры со словами пациента — медсестра подтверждает их или исправляет.
"""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dmd.core import clock, events
from dmd.core.config import settings
from dmd.core.db import new_id
from dmd.core.errors import Conflict, DomainError, Forbidden, NotFound
from dmd.modules.patients import contract as patients
from dmd.modules.registry import contract as registry

from .models import Booking, Visit, VisitForm

SOURCES = ("online", "registry")
ACTIVE = ("waiting", "taken")
PROBLEM_FORM = "form.nurse.purpose"


def local_now() -> datetime:
    return clock.now().astimezone(ZoneInfo(settings.timezone))


def today() -> date:
    return local_now().date()


def local_day(moment: datetime) -> date:
    return moment.astimezone(ZoneInfo(settings.timezone)).date()


def get(db: Session, booking_id: str) -> Booking:
    b = db.get(Booking, booking_id)
    if not b:
        raise NotFound("bookings.not_found", "Запись не найдена.")
    return b


def normalize(app: dict | None) -> dict:
    """Заявка в одном виде: красные флаги — словарём flags, пустые ответы отброшены."""
    app = dict(app or {})
    flags = dict(app.pop("flags", None) or {})
    for k in [k for k in app if k.startswith("rf_")]:
        flags[k[3:]] = app.pop(k)
    out = {k: v for k, v in app.items() if v not in (None, "", [])}
    if "problem" in out:
        out["problem"] = str(out["problem"]).strip()
    if flags:
        out["flags"] = {k: v for k, v in flags.items() if v in ("yes", "no", "na")}
    return out


def is_urgent(app: dict) -> bool:
    return any(v == "yes" for v in (app.get("flags") or {}).values())


def info_of(app: dict | None) -> dict:
    """Данные «для сведения»: домашнее давление и лекарства. В измерения не попадают — медсестра измеряет сама."""
    app = app or {}
    out = {}
    if app.get("sys") and app.get("dia"):
        out["home_bp"] = f"{app['sys']}/{app['dia']}"
    for k in ("meds", "allergy"):
        if app.get(k):
            out[k] = app[k]
    return out


# ── Сетка времени ──

def grid(db: Session) -> list[str]:
    cfg = registry.published(db, "dict.booking")
    h, m = map(int, cfg["start"].split(":"))
    eh, em = map(int, cfg["end"].split(":"))
    t, end, out = h * 60 + m, eh * 60 + em, []
    while t < end:
        out.append(f"{t // 60:02d}:{t % 60:02d}")
        t += cfg["step_minutes"]
    return out


def slots(db: Session, node_id: str, day: date) -> list[dict]:
    """Свободные и занятые времена дня. Сегодня прошедшее время не предлагается."""
    cap = registry.published(db, "dict.booking")["per_slot"]
    taken = {t: n for t, n in db.execute(select(Booking.time, func.count()).where(Booking.node_id == node_id, Booking.day == day, Booking.state.in_(ACTIVE)).group_by(Booking.time))}
    now = local_now()
    now_hm = f"{now.hour:02d}:{now.minute:02d}"
    return [{"time": t, "free": taken.get(t, 0) < cap} for t in grid(db) if day > now.date() or (day == now.date() and t > now_hm)]


# ── Запись ──

def create(db: Session, actor: events.Actor, *, patient_id: str, day: date, time: str, source: str, application: dict | None) -> Booking:
    pat = patients.info(db, patient_id)
    if source not in SOURCES:
        raise DomainError("bookings.bad_source", "Неизвестный способ записи.")
    app = normalize(application)
    if source == "online" and not app.get("problem"):
        raise DomainError("bookings.problem_required", "Опишите, с какой проблемой вы обращаетесь, — без этого запись не создаётся.", fields=["problem"])
    free = {s["time"]: s["free"] for s in slots(db, pat["node_id"], day)}
    if time not in free:
        raise DomainError("bookings.bad_time", "Это время недоступно: выберите время из предложенных.")
    if not free[time]:
        raise Conflict("bookings.slot_taken", "Это время уже занято. Выберите другое.")
    if db.scalar(select(Booking.id).where(Booking.patient_id == patient_id, Booking.day == day, Booking.state == "waiting")):
        raise Conflict("bookings.already", "У пациента уже есть запись на этот день. Отмените её или выберите другой день.")
    b = Booking(id=new_id(), patient_id=patient_id, node_id=pat["node_id"], day=day, time=time, source=source, state="waiting", application=app, urgent=is_urgent(app),
                created_at=clock.now(), created_by=actor.account_id)
    db.add(b)
    db.flush()
    events.publish(db, events.Event("bookings.created", {"source": source, "day": day.isoformat(), "time": time, "urgent": b.urgent, "patient_id": patient_id}, b.node_id, f"booking:{b.id}"), actor)
    return b


def out(db: Session, b: Booking) -> dict:
    pat = patients.info(db, b.patient_id)
    return {"id": b.id, "patient": {k: pat[k] for k in ("id", "full_name", "sex", "age")}, "date": b.day.isoformat(), "time": b.time, "source": b.source, "state": b.state,
            "urgent": b.urgent, "application": b.application or {}, "info": info_of(b.application), "via_registry": b.source == "registry",
            "can_send": b.source == "registry" and b.state == "waiting" and b.day == today(), "visit_id": b.visit_id}


def listing(db: Session, node_ids: list[str] | None, day: date, *, everything: bool = False) -> list[Booking]:
    q = select(Booking).where(Booking.day == day).order_by(Booking.time)
    if node_ids is not None:
        q = q.where(Booking.node_id.in_(node_ids))
    if not everything:
        q = q.where(Booking.state.in_(ACTIVE))
    return list(db.scalars(q))


def later(db: Session, node_ids: list[str] | None, day: date) -> int:
    q = select(func.count()).select_from(Booking).where(Booking.day > day, Booking.state == "waiting")
    if node_ids is not None:
        q = q.where(Booking.node_id.in_(node_ids))
    return db.scalar(q) or 0


def _waiting(b: Booking) -> None:
    if b.state != "waiting":
        raise Conflict("bookings.not_waiting", "Запись уже обработана: приём начат, отменён или пациент не явился.")


def cancel(db: Session, actor: events.Actor, b: Booking, by: str) -> Booking:
    _waiting(b)
    b.state = "cancelled"
    db.flush()
    events.publish(db, events.Event("bookings.cancelled", {"by": by, "patient_id": b.patient_id, "day": b.day.isoformat(), "time": b.time}, b.node_id, f"booking:{b.id}"), actor)
    return b


def no_show(db: Session, actor: events.Actor, b: Booking) -> Booking:
    _waiting(b)
    if b.day > today():
        raise Conflict("bookings.not_yet", "Время записи ещё не наступило: неявку отметить нельзя.")
    b.state = "no_show"
    db.flush()
    events.publish(db, events.Event("bookings.no_show", {"patient_id": b.patient_id, "day": b.day.isoformat(), "time": b.time}, b.node_id, f"booking:{b.id}"), actor)
    return b


def waiting_online_today(db: Session, patient_id: str) -> Booking | None:
    return db.scalar(select(Booking).where(Booking.patient_id == patient_id, Booking.day == today(), Booking.state == "waiting", Booking.source == "online"))


def of_visit(db: Session, v: Visit) -> dict | None:
    b = db.get(Booking, v.booking_id) if v.booking_id else None
    return {"time": b.time, "source": b.source} if b else None


def queue_items(db: Session, node_ids: list[str] | None) -> list[dict]:
    """Онлайн-записи на сегодня, пациент ещё не принят: их видят медсестра и врач."""
    q = select(Booking).where(Booking.day == today(), Booking.state == "waiting", Booking.source == "online")
    if node_ids is not None:
        q = q.where(Booking.node_id.in_(node_ids))
    items = []
    for b in db.scalars(q):
        pat = patients.info(db, b.patient_id)
        items.append({"id": b.id, "booking_id": b.id, "stage": "booked", "urgent": b.urgent, "purpose": (b.application or {}).get("problem", ""), "wait_minutes": 0,
                      "booked": b.source, "time": b.time, "patient": {k: pat[k] for k in ("id", "full_name", "sex", "age", "allergies", "risk_group")}})
    return items


# ── Начало приёма и заявка в карточке ──

PREFILL = {
    "form.nurse.purpose": lambda a: {k: a[k] for k in ("problem", "complaints", "duration") if k in a},
    "form.nurse.anthropometry": lambda a: {k: a[k] for k in ("height", "weight") if k in a},      # рост и вес — да; давление и пульс медсестра измеряет сама
    "form.nurse.triage": lambda a: {f"rf_{k}": v for k, v in (a.get("flags") or {}).items()},
    "form.nurse.risk": lambda a: {k: a[k] for k in ("smoke",) if k in a},
}


def prefill(db: Session, v: Visit, app: dict) -> None:
    now = clock.now()
    for code, pick in PREFILL.items():
        answers = pick(app)
        if answers:
            form = registry.published(db, code)
            db.add(VisitForm(id=new_id(), visit_id=v.id, patient_id=v.patient_id, form_code=code, form_version=form["version"], answers=answers, state="prefilled", source="patient",
                             role_code="role.nurse", updated_at=now))
    db.flush()


def start(db: Session, actor: events.Actor, b: Booking, role: str) -> Visit:
    """Медсестра принимает пациента по записи: визит сразу на её этапе, заявка пациента — в карточке для подтверждения."""
    from . import service
    _waiting(b)
    if b.day != today():
        raise Conflict("bookings.not_today", "Приём по записи начинается в день записи.")
    v = service.create(db, actor, role, patient_id=b.patient_id, purpose=(b.application or {}).get("problem", ""), booking=b)
    b.state, b.visit_id = "taken", v.id
    db.flush()
    return v


def send(db: Session, actor: events.Actor, b: Booking, role: str) -> Visit:
    """Регистратура направляет к медсестре пациента, записанного через неё. Онлайн-запись так не проходит."""
    from . import service
    if b.source == "online":
        raise Forbidden("bookings.online_not_via_registry", "Онлайн-запись через регистратуру не проходит: пациента принимает медсестра.")
    _waiting(b)
    if b.day != today():
        raise Conflict("bookings.not_today", "Направить к медсестре можно в день записи.")
    v = service.create(db, actor, role, patient_id=b.patient_id, purpose=(b.application or {}).get("problem", ""), booking=b)
    b.state, b.visit_id = "taken", v.id
    db.flush()
    return v
