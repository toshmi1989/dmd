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


def validate(content: dict) -> list[str]:
    return service.validate(content)


def publish(db: Session, actor, content: dict, source: str) -> int:
    """Публикует новую версию описания; возвращает её номер."""
    return service.publish(db, actor, content, source)[0].version


def history(db: Session, code: str) -> list[dict]:
    return [{"version": r.version, "status": r.status, "published_at": r.published_at, "published_by": r.published_by, "source": r.source} for r in service.history(db, code)]


def published_by_prefix(db: Session, prefix: str) -> list[dict]:
    """Все действующие описания, код которых начинается с prefix (например, опросники «scr.»)."""
    return [r.content for r in service.listing_prefix(db, prefix)]


def published_of_kind(db: Session, kind: str) -> list[dict]:
    """Все действующие описания одного вида («notice», «document»…)."""
    return [r.content for r in service.listing(db, kind)]


def fill(text: str, values: dict) -> str:
    """Подстановка значений в шаблон текста: «{day}», «{bmi:.1}»."""
    from . import templating
    return templating.fill(text, values)


def render_document(template: dict, content: dict, meta: dict, lang: str) -> dict:
    """Печатная форма по подписанному документу: блоки с подставленными значениями."""
    from . import doc_render
    return doc_render.render(template, content, meta, lang)


def exists(db: Session, code: str) -> bool:
    return service.current_version(db, code) is not None


def published_version(db: Session, code: str) -> int | None:
    """Номер действующей версии без чтения содержимого: большой справочник можно держать разобранным, пока номер тот же."""
    return service.current_version(db, code)


def resolved(db: Session, code: str, node_id: str | None) -> dict:
    """Описание для учреждения: сетевая версия с переопределениями типа и учреждения (ТЗ 6.6)."""
    from . import inherit
    return inherit.resolved(db, code, node_id)
