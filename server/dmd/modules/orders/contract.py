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


def fresh_lab(db, patient_id: str, exclude_visit: str | None = None) -> dict:
    """Чтобы не назначать анализ повторно: по коду назначения — {"state": "valid", "date", "until"}, если подтверждённый результат
    ещё действителен (valid_days из каталога анализов), или {"state": "pending", "date"}, если анализ уже назначен и не готов."""
    from datetime import timedelta

    from dmd.core import clock

    from . import service
    out: dict = {}
    now = clock.now()
    for o in service.of_patient(db, patient_id):         # от новых к старым
        if o.kind != "lab" or o.code in out or o.visit_id == exclude_visit:
            continue
        if o.state in ("confirmed", "reviewed") and o.confirmed_at:
            days = max([t.get("valid_days", 0) for t in service._tests(db, o.code)] or [0])
            if days and o.confirmed_at + timedelta(days=days) >= now:
                out[o.code] = {"state": "valid", "date": o.confirmed_at.date().isoformat(), "until": (o.confirmed_at + timedelta(days=days)).date().isoformat()}
        elif o.state in ("ordered", "collected", "sent", "received", "resulted"):
            out[o.code] = {"state": "pending", "date": o.ordered_at.date().isoformat()}
    return out


def lab_series(db, patient_id: str, keys: list[str], n: int = 3) -> list[dict]:
    """Паспорт пациента: динамика ключевых анализов. По каждому ключу «<исследование>.<показатель>» — последние n результатов
    (от новых к старым) с отметкой выхода за референс и датой; название и единица — из каталога анализов."""
    from . import service
    by = {i["code"]: i for i in service._catalog(db)["items"]}
    out: dict[str, list] = {k: [] for k in keys}
    for o in service.of_patient(db, patient_id):         # от новых к старым
        res, at = o.result or {}, o.resulted_at
        if not at or o.state not in ("resulted", "confirmed", "reviewed"):
            continue
        for key in keys:
            test, _, code = key.partition(".")
            val = (res.get("calc") or {}).get(test, {}).get(code)
            if val is None:
                val = (res.get("values") or {}).get(test, {}).get(code)
            if isinstance(val, (int, float)) and not isinstance(val, bool) and len(out[key]) < n:
                out[key].append({"value": val, "flag": (res.get("flags") or {}).get(test, {}).get(code), "date": at.date().isoformat()})
    rows = []
    for key in keys:
        test, _, code = key.partition(".")
        param = next((p for p in by.get(test, {}).get("params", []) if p["code"] == code), None)
        if out[key] and param:
            rows.append({"key": key, "title": param["title"], "unit": param.get("unit") or "", "values": out[key]})
    return rows
