"""Контракт модуля «Аптека», версия 1.

Слушает: visits.rx_issued {visit_id, patient_id, rx: [{code, dose, line, freq, days}]} — создаёт электронные рецепты к отпуску.
События: pharmacy.rx_dispensed, pharmacy.received, pharmacy.written_off, pharmacy.requisition.created / approved / rejected / issued.
"""
CONTRACT_VERSION = 1

CONTRACT_VERSION = 2


def prescriptions_of(db, patient_id: str) -> list[dict]:
    """Рецепты пациента и их состояние: ждёт отпуска / отпущен частично / отпущен."""
    from sqlalchemy import select

    from . import service
    from .models import Rx
    return [service.rx_out(db, r) for r in db.scalars(select(Rx).where(Rx.patient_id == patient_id).order_by(Rx.issued_at.desc()).limit(50))]
