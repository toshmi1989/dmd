"""Контракт модуля «Реестр описаний», версия 1.

Событие: registry.description.published {code, kind, version, sha256, content}.
"""
from sqlalchemy.orm import Session

from . import service

CONTRACT_VERSION = 1


def published(db: Session, code: str) -> dict:
    """Действующая версия описания."""
    return service.published(db, code)


def version(db: Session, code: str, ver: int) -> dict:
    """Конкретная версия: по ней дорабатывается начатый визит и читается подписанный документ (ТЗ, принцип 4)."""
    return service.version(db, code, ver)


def exists(db: Session, code: str) -> bool:
    return service.current(db, code) is not None
