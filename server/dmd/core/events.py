"""События между модулями (ТЗ 3.2, п. 3): отправитель не знает, кто слушает; получатель — кто отправил.

Событие записывается в журнал аудита и доставляется подписчикам в той же транзакции, что и изменение данных:
либо изменилось всё, либо ничего. Асинхронная доставка (уведомления, отчёты) добавится очередью задач на этапе 3.
"""
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session


@dataclass(frozen=True)
class Actor:
    """Кто действует: учётная запись и откуда. system — действия самой Платформы (загрузка описаний, первый администратор)."""
    account_id: str | None = None
    ip: str | None = None

    @staticmethod
    def system() -> "Actor":
        return Actor(None, None)


@dataclass(frozen=True)
class Event:
    type: str                      # «staff.assignment.approved»
    payload: dict[str, Any] = field(default_factory=dict)
    node_id: str | None = None     # узел структуры, к которому относится событие
    obj: str | None = None         # объект: «assignment:<id>»


Handler = Callable[[Session, Event, Actor], None]
_handlers: dict[str, list[Handler]] = defaultdict(list)
_sinks: list[Handler] = []


def subscribe(event_type: str) -> Callable[[Handler], Handler]:
    def deco(fn: Handler) -> Handler:
        _handlers[event_type].append(fn)
        return fn
    return deco


def sink(fn: Handler) -> Handler:
    """Получает все события (журнал аудита)."""
    _sinks.append(fn)
    return fn


def publish(db: Session, event: Event, actor: Actor) -> None:
    for fn in _sinks:
        fn(db, event, actor)
    for fn in _handlers[event.type]:
        fn(db, event, actor)
