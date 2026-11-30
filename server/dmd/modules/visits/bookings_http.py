from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from dmd.core.db import get_db
from dmd.core.errors import DomainError
from dmd.modules.identity.contract import Principal, actor, auth, require, roles_at, scope_nodes
from dmd.modules.patients import contract as patients

from . import bookings, service

router = APIRouter(prefix="/api/bookings", tags=["bookings"])
MANAGE, TAKE = "bookings.manage", "bookings.take"


def _day(value: str | None) -> date:
    try:
        return date.fromisoformat(value) if value else bookings.today()
    except ValueError:
        raise DomainError("bookings.bad_date", "Дата указана неверно. Нужен вид 2026-11-28.")


def _booking(db: Session, p: Principal, booking_id: str, permission: str = MANAGE):
    b = bookings.get(db, booking_id)
    require(db, p, permission, b.node_id)
    return b


class BookingIn(BaseModel):
    patient_id: str
    date: str
    time: str
    source: str = "registry"
    application: dict[str, Any] | None = None


@router.post("", status_code=201)
def create(body: BookingIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, MANAGE, patients.info(db, body.patient_id)["node_id"])
    b = bookings.create(db, actor(request, p), patient_id=body.patient_id, day=_day(body.date), time=body.time, source=body.source, application=body.application)
    return bookings.out(db, b)


@router.get("")
def listing(date: str | None = None, all: int = 0, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Записи дня (по умолчанию — сегодня). Отменённые и неявки — только с all=1."""
    return [bookings.out(db, b) for b in bookings.listing(db, scope_nodes(db, p, MANAGE), _day(date), everything=bool(all))]


@router.get("/day")
def day(date: str | None = None, all: int = 0, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Записи дня и сколько записей ждёт в следующие дни — регистратура знает, что придут."""
    nodes, d = scope_nodes(db, p, MANAGE), _day(date)
    return {"date": d.isoformat(), "items": [bookings.out(db, b) for b in bookings.listing(db, nodes, d, everything=bool(all))], "later": bookings.later(db, nodes, d)}


@router.get("/slots")
def slots(date: str | None = None, node_id: str | None = None, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    nodes = scope_nodes(db, p, MANAGE)
    node = node_id or (nodes[0] if nodes else None)
    if not node:
        raise DomainError("bookings.node_required", "Укажите учреждение, для которого нужны времена записи.")
    require(db, p, MANAGE, node)
    return bookings.slots(db, node, _day(date))


@router.get("/{booking_id}")
def get(booking_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return bookings.out(db, _booking(db, p, booking_id))


class CancelIn(BaseModel):
    by: str = "registry"


@router.post("/{booking_id}/cancel")
def cancel(booking_id: str, request: Request, body: CancelIn | None = None, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return bookings.out(db, bookings.cancel(db, actor(request, p), _booking(db, p, booking_id), (body.by if body else "registry")))


@router.post("/{booking_id}/no-show")
def no_show(booking_id: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return bookings.out(db, bookings.no_show(db, actor(request, p), _booking(db, p, booking_id)))


@router.post("/{booking_id}/send", status_code=201)
def send(booking_id: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    b = _booking(db, p, booking_id)
    role = next((r for r in roles_at(db, p, b.node_id) if r == "role.registry"), "")
    v = bookings.send(db, actor(request, p), b, role)
    from .http import _summary
    return _summary(db, v)


@router.post("/{booking_id}/start", status_code=201)
def start(booking_id: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Медсестра принимает пациента по записи: визит начат на её этапе."""
    b = _booking(db, p, booking_id, TAKE)
    role = next((r for r in roles_at(db, p, b.node_id) if r in service.CARD_ROLES(db)), "")
    v = bookings.start(db, actor(request, p), b, role)
    from .http import _summary
    return _summary(db, v)
