"""Контракт модуля «Пилот», версия 1. Соседям ничего не отдаёт: замечания, опрос, замер переноса и отчёт пилота (ТЗ раздел 14)."""
CONTRACT_VERSION = 1


def frozen_until(db):
    """До какой даты (включительно) идёт заморозка изменений пилота (ТЗ 14.2) или None."""
    from dmd.core import clock

    from . import service
    d = service.config(db).freeze_until
    return d if d and d >= clock.now().date() else None
