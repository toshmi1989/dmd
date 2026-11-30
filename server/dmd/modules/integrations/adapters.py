"""Адаптеры внешних систем. Здесь — имитации (внешних доступов нет): они отвечают, пока доступны, и ведут журнал принятых сообщений.
Боевой адаптер подменяет deliver за тем же контрактом; очередь и повторы остаются прежними."""
from dataclasses import dataclass


class Unavailable(Exception):
    pass


@dataclass
class Adapter:
    code: str
    title: str


ADAPTERS = {"dmed": Adapter("dmed", "Государственная система (DMED), FHIR"), "sms": Adapter("sms", "СМС-шлюз")}
ACCEPTED: list[tuple[str, str, str]] = []        # (адаптер, вид, объект) — принятые имитацией, для проверки в тестах


def deliver(adapter: str, kind: str, obj: str, payload: dict, online: bool) -> None:
    if not online:
        raise Unavailable("внешняя система не отвечает")
    ACCEPTED.append((adapter, kind, obj))
