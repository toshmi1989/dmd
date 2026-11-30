"""Часы. Тесты подменяют время через set_now — код не зовёт datetime.now напрямую.

override() подменяет время только в текущем потоке и только внутри блока: так загрузка демонстрационных данных
записывает прошлые даты, не сбивая время других запросов, идущих в это же время.
"""
import threading
from contextlib import contextmanager
from datetime import datetime, timezone

_fixed: datetime | None = None
_local = threading.local()


def now() -> datetime:
    return getattr(_local, "value", None) or _fixed or datetime.now(timezone.utc)


def set_now(value: datetime | None) -> None:
    global _fixed
    _fixed = value


@contextmanager
def override(value: datetime):
    previous = getattr(_local, "value", None)
    _local.value = value
    try:
        yield
    finally:
        _local.value = previous
