"""Государственный реестр лекарственных средств РУз → справочник МНН для рецепта (dict.inn).

Источник — выгрузка «Dori vositalari reyestri» (uzpharm-control.uz, API drug-registration-certificates, status=active):
список свидетельств с полями trade_name, inn (русское МНН), atc_code, medicine_form, dose, certificate_expiry_date,
certificate_indefinitely, spread_kind_name. Выписывают по МНН, поэтому реестр не добавляет препараты сам:
- к МНН справочника (по коду ATC и названию) — число действующих регистраций, торговые названия (для поиска) и срок;
- registry — откуда и на какую дату;
- unlisted — МНН из реестра, которых нет в справочнике (чтобы врач видел «есть в реестре, но не в справочнике»).
Латинского названия и дозировок в реестре нет — новые МНН в справочник вносит клиницист.
"""
import re
from collections import defaultdict
from difflib import SequenceMatcher

NO_INN = "отсутствует утвержденное мнн"
ATC = re.compile(r"[A-Z]\d{2}(?:[A-Z](?:[A-Z](?:\d{2})?)?)?")
TRADE_MAX = 20


def _norm(s: str | None) -> str:
    return re.sub(r"\s+", " ", (s or "").lower().replace("ё", "е")).strip()


def _same(a: str, b: str) -> bool:
    """То же МНН: совпадение или почти совпадение написания (албендазол/альбендазол), состав — с тем же числом компонентов."""
    return a.count("+") == b.count("+") and (a == b or SequenceMatcher(None, a, b).ratio() >= 0.85)


def _until(rows: list[dict]) -> str | None:
    """Последняя дата действия среди регистраций; None — есть бессрочная."""
    if any(r.get("certificate_indefinitely") for r in rows):
        return None
    return max((r.get("certificate_expiry_date") or "") for r in rows) or None


def _trade(rows: list[dict], n: int) -> list[str]:
    seen, out = set(), []
    for r in sorted(rows, key=lambda r: _norm(r.get("trade_name"))):
        name = re.sub(r"[®™*\"«»]", "", r.get("trade_name") or "").strip()
        k = _norm(name)
        if k and k not in seen:
            seen.add(k)
            out.append(name)
    return out[:n]


def enrich(inn: dict, records: list[dict], source: dict) -> tuple[dict, dict]:
    """Новая версия справочника с данными реестра и отчёт о сопоставлении."""
    active = [r for r in records if r.get("is_active", True)]
    by_atc: dict[str, list[dict]] = defaultdict(list)
    for r in active:
        for code in set(ATC.findall(r.get("atc_code") or "")):
            by_atc[code].append(r)
    items, report = [], {"records": len(records), "active": len(active), "no_atc": sum(1 for r in active if not ATC.search(r.get("atc_code") or "")),
                         "no_inn": sum(1 for r in active if _norm(r.get("inn")) in ("", NO_INN)), "matched": [], "not_registered": []}
    covered: set[tuple[str, str]] = set()
    for it in inn["items"]:
        it = {k: v for k, v in it.items() if k != "reg"}
        name = _norm(it["title"].get("ru"))
        rows = [r for r in by_atc.get(it.get("atc", ""), []) if _norm(r.get("inn")) == NO_INN or _same(_norm(r.get("inn")), name)]
        for r in rows:
            covered.add((it.get("atc", ""), _norm(r.get("inn"))))
        if rows:
            it["reg"] = {"n": len(rows), "until": _until(rows), "trade": _trade(rows, TRADE_MAX)}
            report["matched"].append({"code": it["code"], "n": len(rows)})
        else:
            it["reg"] = {"n": 0, "until": None, "trade": []}
            report["not_registered"].append({"code": it["code"], "atc": it.get("atc"), "ru": it["title"].get("ru")})
        items.append(it)
    # МНН реестра вне справочника: однокомпонентные и составы, с кодом ATC и названием МНН.
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for code, rows in by_atc.items():
        for r in rows:
            k = (code, _norm(r.get("inn")))
            if k[1] not in ("", NO_INN) and k not in covered and len(code) == 7:
                groups[k].append(r)
    unlisted = sorted(({"ru": rows[0]["inn"].strip(), "atc": code, "n": len(rows), "trade": _trade(rows, 3)} for (code, _), rows in groups.items()),
                      key=lambda x: (-x["n"], x["ru"].lower()))
    report["unlisted"] = len(unlisted)
    note = re.sub(r" reg — .*?(?= interactions —|$)", "", inn["basis"]["note"]) + (
        f" reg — сверка с Государственным реестром ЛС РУз ({source['title']}, {source['url']}, на {source['date']}): число действующих свидетельств с тем же ATC и МНН,"
        " срок последнего (until; null — бессрочное), торговые названия — только для поиска (выписывают по МНН). unlisted — МНН реестра, которых нет в справочнике:"
        " латыни и дозировок в реестре нет, вносит клиницист. Обновление — команда import-drug-registry.")
    out = {**inn, "version": inn["version"] + 1, "basis": {**inn["basis"], "note": note}, "items": items, "registry": source, "unlisted": unlisted}
    return out, report


def check(drug: dict, today: str) -> list[dict]:
    """Регистрация в РУз по данным реестра (поле reg у МНН): нет действующих свидетельств или все истекли — предупреждение.
    Без поля reg (реестр не загружали) — проверки нет."""
    reg = drug.get("reg")
    if reg is None:
        return []
    if not reg.get("n"):
        return [{"kind": "registry", "level": "warn", "text": {"ru": "Нет действующей регистрации в Государственном реестре ЛС РУз — в аптеке может не быть",
                                                              "uz": "Davlat dori vositalari reyestrida amaldagi roʻyxatdan oʻtish yoʻq — dorixonada boʻlmasligi mumkin"}}]
    if reg.get("until") and reg["until"] < today:
        return [{"kind": "registry", "level": "warn", "text": {"ru": f"Регистрация в РУз истекла {reg['until']}", "uz": f"Roʻyxatdan oʻtish muddati tugagan: {reg['until']}"}}]
    return []
