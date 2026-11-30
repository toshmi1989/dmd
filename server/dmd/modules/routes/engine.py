"""Исполнитель маршрутов (формат перехода — Приложение А ТЗ). Решает, можно ли перейти с этапа на этап и куда на самом деле."""
from typing import Any

from dmd.modules.forms.contract import evaluate


def check(route: dict, *, frm: str, to: str, role: str, data: dict[str, Any]) -> dict:
    """allowed — можно ли; missing — каких полей не хватает (и где их заполнить); to — фактический этап с учётом ветвления."""
    tr = next((t for t in route["transitions"] if t["from"] == frm and t["to"] == to), None)
    if not tr:
        return {"allowed": False, "reason": "no_transition", "missing": [], "to": None}
    if role not in tr["who"]:
        return {"allowed": False, "reason": "wrong_role", "missing": [], "to": None, "who": tr["who"]}
    missing = [code for code in tr.get("require", []) if data.get(code) in (None, "")]
    if missing:
        return {"allowed": False, "reason": "missing_fields", "missing": missing, "to": None}
    # Ветвление: красные флаги на любом этапе открывают экстренный путь (ТЗ, раздел 7).
    hit = next((b for b in tr.get("branch", []) if evaluate(b["when"], data)), None)
    target = hit["to"] if hit else to
    # urgent — пациент идёт вне очереди: красный флаг, экстренный и неотложный маршрут медсестры.
    return {"allowed": True, "reason": None, "missing": [], "to": target, "branched": target != to, "urgent": bool(hit and hit.get("urgent")) or target == "emergency",
            "notify": tr.get("notify", []), "sla_minutes": tr.get("sla_minutes")}
