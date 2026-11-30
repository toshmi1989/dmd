"""Подстановки в шаблонах текстов (ТЗ 6.2.6, 6.2.7): «{day}», «{bmi:.1}»; неизвестное значение — «?». Общая для уведомлений и печатных форм."""
import re

_PH = re.compile(r"\{([\w.]+)(?::\.(\d))?\}")


def placeholders(text: str) -> list[str]:
    return [m.group(1) for m in _PH.finditer(text)]


def fill(text: str, values: dict) -> str:
    def one(m: re.Match) -> str:
        val = values.get(m.group(1))
        if val is None:
            return "?"
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            digits = int(m.group(2)) if m.group(2) else None
            return (f"{val:.{digits}f}" if digits is not None else f"{val:g}").replace(".", ",")
        return str(val)
    return _PH.sub(one, text)
