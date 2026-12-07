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
