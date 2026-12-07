from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from dmd.core.config import settings
from dmd.core.db import get_db
from dmd.core.errors import DomainError
from dmd.modules.identity.contract import COOKIE, Principal, actor, auth
from dmd.modules.orders import contract as orders
from dmd.modules.pharmacy import contract as pharmacy
from dmd.modules.visits import contract as visits

from . import service
from .models import PatientAccount

router = APIRouter(prefix="/api/m", tags=["cabinet"])


def _cookie(response: Response, token: str) -> None:
    response.set_cookie(COOKIE, token, httponly=True, secure=settings.cookie_secure, samesite="strict", path="/", max_age=settings.session_remember_days * 86400)


def mine(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")) -> PatientAccount:
    return service.account_of(db, p.account.id)


@router.get("/config")
def config(db: Session = Depends(get_db, scope="function")):
    """Открытый: включён ли кабинет и в какие поликлиники можно прикрепиться."""
    return service.config(db)


class RegisterIn(BaseModel):
    pinfl: str
    fam: str
    ism: str
    sharif: str = ""
    birth: str
    sex: str
    phone: str = ""
    node_id: str


@router.post("/register", status_code=201)
def register(body: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db, scope="function")):
    _cookie(response, service.register(db, request.client.host if request.client else None, body.model_dump()))
    return {"status": "ok"}


class LoginIn(BaseModel):
    pinfl: str
    birth: str


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db, scope="function")):
    _cookie(response, service.login(db, request.client.host if request.client else None, body.pinfl, body.birth))
    return {"status": "ok"}


class TgLoginIn(BaseModel):
    init_data: str


@router.post("/tg-login")
def tg_login(body: TgLoginIn, request: Request, response: Response, db: Session = Depends(get_db, scope="function")):
    _cookie(response, service.telegram_login(db, request.client.host if request.client else None, body.init_data))
    return {"status": "ok"}


@router.get("/me")
def me(a: PatientAccount = Depends(mine), db: Session = Depends(get_db, scope="function")):
    return service.me(db, a)


class LangIn(BaseModel):
    lang: str


@router.put("/lang")
def lang(body: LangIn, a: PatientAccount = Depends(mine), db: Session = Depends(get_db, scope="function")):
    service.set_lang(db, a, body.lang)
    return {"lang": a.lang}


class TgIn(BaseModel):
    init_data: str


@router.post("/telegram")
def telegram_link(body: TgIn, a: PatientAccount = Depends(mine), db: Session = Depends(get_db, scope="function")):
    service.link_telegram(db, a, body.init_data)
    return {"telegram": True}


def _day(value: str | None) -> date:
    try:
        return date.fromisoformat(value or "")
    except ValueError:
        raise DomainError("bookings.bad_date", "Дата указана неверно. Нужен вид 2026-11-28.")


@router.get("/slots")
def slots(date: str, a: PatientAccount = Depends(mine), db: Session = Depends(get_db, scope="function")):
    from dmd.modules.patients import contract as patients
    return visits.booking_slots(db, patients.info(db, a.patient_id)["node_id"], _day(date))


class BookingIn(BaseModel):
    date: str
    time: str
    application: dict[str, Any] | None = None


@router.post("/bookings", status_code=201)
def book(body: BookingIn, request: Request, a: PatientAccount = Depends(mine), p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return visits.book_online(db, actor(request, p), a.patient_id, _day(body.date), body.time, body.application)


@router.get("/bookings")
def my_bookings(a: PatientAccount = Depends(mine), db: Session = Depends(get_db, scope="function")):
    return visits.bookings_of(db, a.patient_id)


@router.post("/bookings/{booking_id}/cancel")
def cancel(booking_id: str, request: Request, a: PatientAccount = Depends(mine), p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return visits.cancel_booking(db, actor(request, p), a.patient_id, booking_id)


@router.get("/results")
def results(a: PatientAccount = Depends(mine), db: Session = Depends(get_db, scope="function")):
    """Только то, что врач уже просмотрел."""
    return orders.visible_to_patient(db, a.patient_id)


@router.get("/prescriptions")
def prescriptions(a: PatientAccount = Depends(mine), db: Session = Depends(get_db, scope="function")):
    return pharmacy.prescriptions_of(db, a.patient_id)


@router.get("/notices")
def notices(a: PatientAccount = Depends(mine), db: Session = Depends(get_db, scope="function")):
    return service.notices(db, a)


@router.post("/notices/read")
def read(a: PatientAccount = Depends(mine), db: Session = Depends(get_db, scope="function")):
    service.mark_read(db, a)
    return {"status": "ok"}
