"""Кабинет пациента (этап 3): вход и регистрация вымышленного пациента в испытательном контуре, запись, результаты, рецепты, уведомления.

Кабинет — «окно» пациента: он сам ничего не хранит о визитах, а собирает данные модулей через их контракты.
"""
import re
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from dmd.core import clock, events
from dmd.core.db import new_id
from dmd.core.errors import Conflict, DomainError, Forbidden, Unauthorized
from dmd.modules.identity import contract as identity
from dmd.modules.org import contract as org
from dmd.modules.patients import contract as patients

from . import telegram
from .models import Notice, PatientAccount

CLINIC_TYPES = ["clinic1", "clinic2", "branch"]


def config(db: Session) -> dict:
    on = identity.patient_cabinet_enabled(db)
    return {"enabled": on, "orgs": org.nodes_of_type(db, CLINIC_TYPES) if on else []}


def _require_on(db: Session) -> None:
    if not identity.patient_cabinet_enabled(db):
        raise Forbidden("cabinet.off", "Кабинет пациента не включён: его включает администратор Платформы в разделе «Kirish sozlamalari».")


def _birth(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise DomainError("cabinet.bad_birth", "Дата рождения указана неверно. Нужен вид 1990-05-17.")


def register(db: Session, ip: str | None, data: dict) -> str:
    """Регистрация вымышленного пациента. Настоящие данные в испытательный контур не допускаются: ПИНФЛ начинается с 9."""
    _require_on(db)
    pinfl = (data.get("pinfl") or "").strip()
    if not (pinfl.isdigit() and len(pinfl) == 14 and pinfl[0] == "9"):
        raise DomainError("cabinet.bad_pinfl", "ПИНФЛ вымышленного пациента — 14 цифр, начинается с 9. Настоящий ПИНФЛ вводить нельзя.")
    fam, ism = (data.get("fam") or "").strip(), (data.get("ism") or "").strip()
    if not fam or not ism:
        raise DomainError("cabinet.name_required", "Укажите фамилию и имя.")
    birth = _birth(data.get("birth") or "")
    if birth > clock.now().date():
        raise DomainError("cabinet.bad_birth", "Дата рождения не может быть в будущем.")
    if data.get("sex") not in ("f", "m"):
        raise DomainError("cabinet.bad_sex", "Укажите пол.")
    node = next((o for o in org.nodes_of_type(db, CLINIC_TYPES) if o["id"] == data.get("node_id")), None)
    if not node:
        raise DomainError("cabinet.bad_node", "Выберите поликлинику прикрепления.")
    if patients.by_pinfl(db, pinfl) or db.scalar(select(PatientAccount.account_id).where(PatientAccount.pinfl == pinfl)):
        raise Conflict("cabinet.exists", "Пациент с таким ПИНФЛ уже есть. Войдите.")
    system = events.Actor.system()
    full = " ".join(x for x in (fam, ism, (data.get("sharif") or "").strip()) if x)
    p = patients.create_sandbox(db, system, full_name=full, sex=data["sex"], birth_date=birth, node_id=node["id"], pinfl=pinfl)
    account_id = identity.create_patient_account(db, system, patient_id=p["id"], display_name=full, node_id=node["id"], login_hint=f"p{pinfl[-8:]}")
    db.add(PatientAccount(account_id=account_id, patient_id=p["id"], pinfl=pinfl, birth_date=birth, phone=(data.get("phone") or "").strip()[:30], lang="uz", created_at=clock.now()))
    db.flush()
    events.publish(db, events.Event("cabinet.registered", {}, node["id"], f"patient:{p['id']}"), events.Actor(account_id, ip))
    return identity.open_session(db, account_id=account_id, ip=ip)


def login(db: Session, ip: str | None, pinfl: str, birth: str) -> str:
    """Вход: ПИНФЛ и дата рождения (в испытательном контуре — имитация подтверждения личности через MyID)."""
    _require_on(db)
    a = db.scalar(select(PatientAccount).where(PatientAccount.pinfl == (pinfl or "").strip()))
    if not a or a.birth_date != _birth(birth or ""):
        raise Unauthorized("cabinet.bad_credentials", "ПИНФЛ или дата рождения не совпали. Проверьте ввод или зарегистрируйтесь.")
    return identity.open_session(db, account_id=a.account_id, ip=ip)


def account_of(db: Session, account_id: str) -> PatientAccount:
    a = db.get(PatientAccount, account_id)
    if not a:
        raise Forbidden("cabinet.not_patient", "Это кабинет пациента: войдите как пациент.")
    return a


def me(db: Session, a: PatientAccount) -> dict:
    p = patients.info(db, a.patient_id)
    unread = len(list(db.scalars(select(Notice.id).where(Notice.patient_id == a.patient_id, Notice.read.is_(False)))))
    return {"patient": {k: p[k] for k in ("id", "full_name", "sex", "age", "birth_date", "node_id", "allergies")}, "pinfl": a.pinfl, "lang": a.lang, "unread": unread,
            "telegram": bool(a.tg_chat_id), "telegram_available": bool(telegram.token()), "node": org.node_info(db, p["node_id"])["name"]}


def set_lang(db: Session, a: PatientAccount, lang: str) -> None:
    if lang not in ("uz", "ru"):
        raise DomainError("cabinet.bad_lang", "Язык: uz или ru.")
    a.lang = lang
    db.flush()


def link_telegram(db: Session, a: PatientAccount, init_data: str) -> None:
    """Привязка чата Telegram: подпись WebApp проверяется токеном бота."""
    data = telegram.verify_init_data(init_data, telegram.token())
    if not data or "user" not in data:
        raise DomainError("cabinet.tg_bad_signature", "Telegram не подтвердил запрос. Откройте кабинет из бота.")
    a.tg_chat_id = str(data["user"]["id"])
    db.flush()
    events.publish(db, events.Event("cabinet.telegram_linked", {}, None, f"patient:{a.patient_id}"), events.Actor(a.account_id, None))


# ── Уведомления ──

def notices(db: Session, a: PatientAccount, limit: int = 50) -> list[dict]:
    return [{"id": n.id, "at": n.at.isoformat(), "kind": n.kind, "text": n.text, "read": n.read}
            for n in db.scalars(select(Notice).where(Notice.patient_id == a.patient_id).order_by(Notice.at.desc(), Notice.id).limit(limit))]


def mark_read(db: Session, a: PatientAccount) -> None:
    for n in db.scalars(select(Notice).where(Notice.patient_id == a.patient_id, Notice.read.is_(False))):
        n.read = True
    db.flush()


def notify(db: Session, patient_id: str, kind: str, ru: str, uz: str) -> None:
    a = db.scalar(select(PatientAccount).where(PatientAccount.patient_id == patient_id))
    if not a:
        return
    db.add(Notice(id=new_id(), patient_id=patient_id, at=clock.now(), kind=kind, text={"ru": ru, "uz": uz}, read=False))
    db.flush()
    if a.tg_chat_id:
        telegram.send(a.tg_chat_id, uz if a.lang == "uz" else ru)


STAGE = {"nurse": ("Вас принимает медсестра.", "Sizni hamshira qabul qilyapti."), "doctor": ("Вас ждёт врач.", "Sizni shifokor kutmoqda."),
         "emergency": ("Вызвана экстренная помощь (103).", "Tez yordam (103) chaqirildi."), "done": ("Приём завершён.", "Qabul tugadi."),
         "no_show": ("Приём закрыт: вы не явились.", "Qabul yopildi: siz kelmadingiz.")}


@events.subscribe("bookings.created")
def _booked(db: Session, e: events.Event, actor: events.Actor) -> None:
    p = e.payload
    notify(db, p["patient_id"], "booking", f"Вы записаны на {p['day']} в {p['time']}.", f"Siz {p['day']} kuni soat {p['time']} ga yozildingiz.")


@events.subscribe("bookings.cancelled")
def _cancelled(db: Session, e: events.Event, actor: events.Actor) -> None:
    p = e.payload
    notify(db, p["patient_id"], "booking", f"Запись на {p['day']} {p['time']} отменена.", f"{p['day']} {p['time']} dagi yozuv bekor qilindi.")


@events.subscribe("bookings.no_show")
def _no_show(db: Session, e: events.Event, actor: events.Actor) -> None:
    p = e.payload
    notify(db, p["patient_id"], "booking", f"Вы не явились на приём {p['day']} в {p['time']}.", f"Siz {p['day']} kuni soat {p['time']} dagi qabulga kelmadingiz.")


@events.subscribe("visits.stage_changed")
def _stage(db: Session, e: events.Event, actor: events.Actor) -> None:
    p, text = e.payload, STAGE.get(e.payload["to"])
    if text and p.get("patient_id"):
        notify(db, p["patient_id"], "visit", *text)


@events.subscribe("visits.created")
def _created(db: Session, e: events.Event, actor: events.Actor) -> None:
    text = STAGE.get(e.payload["stage"]) if e.payload["stage"] in ("nurse", "doctor") else None     # сразу на этапе медсестры (онлайн-запись) или врача
    if text and e.payload.get("patient_id"):
        notify(db, e.payload["patient_id"], "visit", *text)


@events.subscribe("orders.reviewed")
def _result(db: Session, e: events.Event, actor: events.Actor) -> None:
    notify(db, e.payload["patient_id"], "result", "Результат готов: врач его просмотрел. Откройте раздел «Результаты».", "Natija tayyor: shifokor koʻrib chiqdi. «Natijalar» boʻlimini oching.")


@events.subscribe("orders.rejected")
def _rejected(db: Session, e: events.Event, actor: events.Actor) -> None:
    notify(db, e.payload["patient_id"], "result", "Анализ не принят лабораторией. Сдайте его повторно.", "Tahlil laboratoriya tomonidan qabul qilinmadi. Uni qayta topshiring.")


@events.subscribe("pharmacy.rx_dispensed")
def _rx(db: Session, e: events.Event, actor: events.Actor) -> None:
    part = e.payload["state"] == "partial"
    notify(db, e.payload["patient_id"], "rx", "Лекарство выдано в аптеке" + (" частично." if part else "."), "Dori dorixonada " + ("qisman berildi." if part else "berildi."))
