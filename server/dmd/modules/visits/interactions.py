"""Взаимодействия препаратов: какие из выписываемых (и уже принимаемых) нельзя или опасно сочетать. Чистые функции.

Правила — в справочнике dict.inn (поле interactions), по префиксу ATC:
  {"code", "a": [...], "b": [...], "level", "text", "basis"} — препарат из a вместе с препаратом из b;
  {"code", "same": [...], "level", "text", "basis"}        — любые два разных препарата из перечисленных групп (дублирование);
  {"code", "same_atc": true, ...}                            — одно и то же вещество под двумя позициями справочника.
level: danger — не назначать вместе, warn — можно, но с мерами (текст говорит, какими).

Полнота не гарантирована: правило написано только для пар, известных по инструкциям и спискам регуляторов; отсутствие
предупреждения не значит, что взаимодействия нет.
"""


def _hit(atc: str, prefixes: list[str]) -> bool:
    return bool(atc) and any(atc.startswith(p) for p in prefixes)


def pairs(rules: list[dict], drugs: list[dict]) -> list[dict]:
    """drugs: [{"code", "atc", "current": bool}] — выписываемые в визите и уже принимаемые. Только пары, где хотя бы один выписывается сейчас.
    Ответ: [{"rule", "level", "text", "basis", "a", "b"}] — a, b — коды препаратов (b — выписываемый позже или уже принимаемый)."""
    out, seen = [], set()
    for i, x in enumerate(drugs):
        for y in drugs[i + 1:]:
            if x["code"] == y["code"] or (x.get("current") and y.get("current")):
                continue
            for r in rules:
                if r.get("same_atc"):
                    hit = bool(x["atc"]) and x["atc"] == y["atc"]
                elif "same" in r:
                    hit = _hit(x["atc"], r["same"]) and _hit(y["atc"], r["same"])
                else:
                    hit = (_hit(x["atc"], r["a"]) and _hit(y["atc"], r["b"])) or (_hit(x["atc"], r["b"]) and _hit(y["atc"], r["a"]))
                key = (r["code"], *sorted((x["code"], y["code"])))
                if hit and key not in seen:
                    seen.add(key)
                    out.append({"rule": r["code"], "level": r["level"], "text": r["text"], "basis": r.get("basis", ""), "a": x["code"], "b": y["code"]})
    return out
