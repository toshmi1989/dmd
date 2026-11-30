"""Контракт модуля «Заказы и результаты», версия 1.

Слушает: visits.orders_issued {visit_id, patient_id, orders: [{kind, code, reason}]} — создаёт назначения к исполнению.
События: orders.created, orders.collected, orders.resulted, orders.confirmed, orders.reviewed.
"""
CONTRACT_VERSION = 1

CONTRACT_VERSION = 2


def visible_to_patient(db, patient_id: str) -> list[dict]:
    """Результаты, которые видит пациент: только просмотренные врачом (3-й этап, критерий приёмки)."""
    from . import service
    return [service.detail(db, o) for o in service.of_patient(db, patient_id, only_reviewed=True)]
