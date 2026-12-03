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


def lab_facts(db, patient_id: str) -> dict:
    """Последние результаты анализов пациента для правил рекомендаций: «lab.<исследование>.<показатель>» — значение,
    «….days» — сколько дней назад получено. Берутся только числа; расчётные показатели (СКФ, ЛПНП) — тоже."""
    from dmd.core import clock

    from . import service
    out: dict = {}
    now = clock.now()
    for o in service.of_patient(db, patient_id):         # от новых к старым: первое найденное — последнее
        res, at = o.result or {}, o.resulted_at
        if not at or o.state not in ("resulted", "confirmed", "reviewed"):
            continue
        for part in ("values", "calc"):
            for test, params in (res.get(part) or {}).items():
                for code, val in params.items():
                    key = f"lab.{test}.{code}"
                    if key not in out and isinstance(val, (int, float)) and not isinstance(val, bool):
                        out[key], out[f"{key}.days"] = val, (now - at).days
    return out


def fd_facts(db, patient_id: str) -> dict:
    """Давность подписанных исследований ФД для правил: «fd.<код назначения>.days» — сколько дней назад подписан последний протокол
    (например, fd.fluoro.days, fd.xray.days — правило флюорографии групп риска, приказ № 175, п. 34)."""
    from dmd.core import clock

    from . import service
    out: dict = {}
    now = clock.now()
    for o in service.of_patient(db, patient_id):
        if o.kind == "fd" and o.state in ("confirmed", "reviewed") and o.confirmed_at:
            key = f"fd.{o.code}.days"
            out[key] = min(out.get(key, 10**6), (now - o.confirmed_at).days)
    return out
