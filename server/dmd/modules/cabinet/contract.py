"""Контракт модуля «Кабинет пациента», версия 1.

Слушает: bookings.created / cancelled / no_show, visits.stage_changed, orders.reviewed / rejected, pharmacy.rx_dispensed (в событиях есть patient_id) —
создаёт уведомления пациентам, у которых есть кабинет. События: cabinet.registered, cabinet.telegram_linked.
"""
CONTRACT_VERSION = 1


def channels(db, patient_ids: list[str]) -> dict[str, dict]:
    """Каналы связи с пациентом для дистанционного скрининга (ТЗ 7.3): есть ли кабинет, привязан ли Telegram, телефон из кабинета.
    Пациенты без кабинета в ответ не попадают."""
    from sqlalchemy import select

    from .models import PatientAccount
    if not patient_ids:
        return {}
    return {a.patient_id: {"cabinet": True, "telegram": bool(a.tg_chat_id), "phone": a.phone or ""}
            for a in db.scalars(select(PatientAccount).where(PatientAccount.patient_id.in_(patient_ids)))}


def open_demo(db, *, patient_id: str, full_name: str, node_id: str, pinfl: str, birth_date, phone: str = "") -> str:
    """Демо-набор: кабинет у уже заведённого вымышленного пациента участка (ПИНФЛ начинается с 9) — чтобы был виден канал «приложение»."""
    from dmd.core import clock, events
    from dmd.modules.identity import contract as identity

    from .models import PatientAccount
    account_id = identity.create_patient_account(db, events.Actor.system(), patient_id=patient_id, display_name=full_name, node_id=node_id, login_hint=f"p{pinfl[-8:]}")
    db.add(PatientAccount(account_id=account_id, patient_id=patient_id, pinfl=pinfl, birth_date=birth_date, phone=phone, lang="uz", created_at=clock.now()))
    db.flush()
    return account_id


def chat_of(db, patient_id: str) -> str | None:
    """Чат Telegram пациента (после привязки) — для бота-опросника."""
    from sqlalchemy import select

    from .models import PatientAccount
    return db.scalar(select(PatientAccount.tg_chat_id).where(PatientAccount.patient_id == patient_id))


def patient_of(db, account_id: str) -> str:
    """Пациент учётной записи кабинета; не пациент — Forbidden «cabinet.not_patient»."""
    from .service import account_of
    return account_of(db, account_id).patient_id


def notify(db, patient_id: str, kind: str, ru: str, uz: str, channels: tuple[str, ...] = ("cabinet", "telegram")) -> None:
    """Уведомление пациенту: лента кабинета и/или Telegram (нет кабинета — ничего)."""
    from .service import notify as _n
    _n(db, patient_id, kind, ru, uz, channels)


def lang_of(db, patient_id: str) -> str:
    from sqlalchemy import select

    from .models import PatientAccount
    return db.scalar(select(PatientAccount.lang).where(PatientAccount.patient_id == patient_id)) or "uz"


def link_chat(db, patient: dict, chat_id: str) -> bool:
    """Привязка чата по одноразовому коду (пилот дистанционного опроса). Нет кабинета: у вымышленного пациента песочницы
    он заводится; у настоящего — нет (кабинет настоящий пациент открывает сам). Чат, привязанный к другому пациенту, отвязывается."""
    from sqlalchemy import select

    from .models import PatientAccount
    for other in db.scalars(select(PatientAccount).where(PatientAccount.tg_chat_id == str(chat_id), PatientAccount.patient_id != patient["id"])):
        other.tg_chat_id = None
    a = db.scalar(select(PatientAccount).where(PatientAccount.patient_id == patient["id"]))
    if not a:
        from datetime import date

        from dmd.modules.patients import contract as patients
        pinfl = patients.pinfl_of(db, patient["id"])
        if not patient.get("sandbox") or not pinfl:
            return False
        open_demo(db, patient_id=patient["id"], full_name=patient["full_name"], node_id=patient["node_id"], pinfl=pinfl,
                  birth_date=date.fromisoformat(patient["birth_date"]), phone=patient.get("phone") or "")
        a = db.scalar(select(PatientAccount).where(PatientAccount.patient_id == patient["id"]))
    a.tg_chat_id = str(chat_id)
    db.flush()
    return True


# Бот Telegram для других модулей (опрос скрининга в care): отправка, приём обновлений, токен.
from .telegram import HANDLERS as bot_handlers, Bot, dispatch as bot_dispatch, token as bot_token, set_token_source as set_bot_token_source, poll_forever as bot_poll, check as bot_check, set_menu as bot_set_menu  # noqa: E402,F401
