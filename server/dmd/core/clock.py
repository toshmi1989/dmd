"""Часы. Тесты подменяют время через set_now — код не зовёт datetime.now напрямую."""
from datetime import datetime, timezone

_fixed: datetime | None = None


def now() -> datetime:
    return _fixed or datetime.now(timezone.utc)


def set_now(value: datetime | None) -> None:
    global _fixed
    _fixed = value
