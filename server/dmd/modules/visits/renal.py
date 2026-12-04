"""Коррекция доз по функции почек (СКФ): чистые функции, данные — в справочнике dict.inn (поле renal у препарата).

Полоса renal: {lt, gte?, action, text, max_daily_mg?, doses?, max_freq?}
- avoid — не назначать (уровень «опасно»);
- adjust — назначать в пределах: суточный максимум в мг, допустимые дозировки, кратность. Предложение системы сразу
  получает подходящую дозу и кратность; ручное назначение сверх предела — «опасно»;
- caution — назначать с контролем (уровень «внимание»).

СКФ — последний результат lab.egfr.gfr (CKD-EPI, только взрослые) не старше года. Нет СКФ у пациента группы риска (65+, СД, АГ, ХБП) —
врач видит, что проверить нельзя; у остальных напоминание не показывается.
"""
import re

MAX_AGE_DAYS = 365


def mg(dose: str) -> float | None:
    """«500 mg» → 500; «875/125 mg» → 875 (основное вещество); «2,5 mg» → 2.5; «25 mcg» → 0.025."""
    m = re.match(r"\s*(\d+(?:[.,]\d+)?)", dose or "")
    if not m:
        return None
    v = float(m.group(1).replace(",", "."))
    return v / 1000 if "mcg" in dose else v if "mg" in dose else None


def kidney(vals: dict, pat: dict) -> tuple[float | None, int | None]:
    """СКФ для коррекции: (значение, давность в днях) или (None, None), если нет за год или пациент — ребёнок."""
    if (pat.get("age") or 0) < 18:
        return None, None
    g, days = vals.get("lab.egfr.gfr"), vals.get("lab.egfr.gfr.days")
    if not isinstance(g, (int, float)) or isinstance(g, bool) or (days is not None and days > MAX_AGE_DAYS):
        return None, None
    return float(g), days


RISK_DX = ("E10", "E11", "E12", "E13", "E14", "I10", "I11", "I12", "I13", "I15", "N18")


def at_risk(vals: dict, pat: dict) -> bool:
    """Когда незнание СКФ опасно: 65+, диабет, гипертония, ХБП (KDIGO: группы для проверки функции почек). Иначе напоминание — шум."""
    dx = list(vals.get("ctx.dx") or []) + list(pat.get("chronic") or [])
    return (pat.get("age") or 0) >= 65 or any(str(c).startswith(RISK_DX) for c in dx)


def band(drug: dict, gfr: float) -> dict | None:
    """Самая строгая подходящая полоса (с наименьшей верхней границей)."""
    fit = [b for b in drug.get("renal", []) if gfr < b["lt"] and gfr >= b.get("gte", 0)]
    return min(fit, key=lambda b: b["lt"]) if fit else None


def within(drug: dict, b: dict, dose: str, freq: int) -> bool:
    if b.get("doses") and dose not in b["doses"]:
        return False
    if b.get("max_freq") and freq > b["max_freq"]:
        return False
    if b.get("max_daily_mg") is not None:
        m = mg(dose)
        if m is not None and m * max(freq, 1) > b["max_daily_mg"] + 1e-9:
            return False
    return True


def fit(drug: dict, b: dict, dose: str, freq: int) -> tuple[str, int] | None:
    """Ближайшая допустимая схема: сначала та же кратность с меньшей дозировкой, затем реже; из подходящих — наибольшая суточная доза."""
    if within(drug, b, dose, freq):
        return dose, freq
    cap = min(freq, b["max_freq"]) if b.get("max_freq") and freq else freq
    options = [(d, f) for f in range(max(cap, 1), 0, -1) for d in drug["doses"] if within(drug, b, d, f)]
    if not options:
        return None
    best_f = max(f for _, f in options)
    return max(((d, f) for d, f in options if f == best_f), key=lambda x: (mg(x[0]) or 0))


def _fmt(g: float, days: int | None) -> tuple[str, str]:
    when = (f", анализ {days} дн. назад", f", tahlil {days} kun oldin") if days else ("", "")
    return f"СКФ {g:g} мл/мин{when[0]}", f"KFT {g:g} ml/min{when[1]}"


def checks(drug: dict, vals: dict, pat: dict, dose: str, freq: int, adjusted_from: tuple[str, int] | None = None) -> list[dict]:
    """Что сказать врачу о почках для этой схемы. adjusted_from — схема до автоматической коррекции (для предложений)."""
    if not drug.get("renal"):
        return []
    g, days = kidney(vals, pat)
    if g is None:
        if not at_risk(vals, pat):
            return []
        return [{"kind": "egfr", "level": "info", "text": {"ru": "Нет СКФ за последний год: дозу по функции почек проверить нельзя",
                                                          "uz": "Oxirgi bir yilda KFT yoʻq: dozani buyrak faoliyati boʻyicha tekshirib boʻlmaydi"}}]
    b = band(drug, g)
    if not b:
        return []
    ru, uz = _fmt(g, days)
    t = b["text"]
    if b["action"] == "avoid":
        return [{"kind": "egfr", "level": "danger", "text": {"ru": f"{ru}: не назначать. {t['ru']}", "uz": f"{uz}: tayinlanmaydi. {t['uz']}"}}]
    if b["action"] == "caution":
        return [{"kind": "egfr", "level": "warn", "text": {"ru": f"{ru}: {t['ru']}", "uz": f"{uz}: {t['uz']}"}}]
    if adjusted_from and adjusted_from != (dose, freq):
        was = f"{adjusted_from[0]} × {adjusted_from[1]}"
        return [{"kind": "egfr", "level": "warn", "adjusted": True,
                 "text": {"ru": f"{ru}: доза скорректирована ({was} → {dose} × {freq}). {t['ru']}", "uz": f"{uz}: doza tuzatildi ({was} → {dose} × {freq}). {t['uz']}"}}]
    if within(drug, b, dose, freq):
        return [{"kind": "egfr", "level": "warn", "text": {"ru": f"{ru}: схема в пределах. {t['ru']}", "uz": f"{uz}: sxema chegarada. {t['uz']}"}}]
    better = fit(drug, b, dose, freq)
    hint = ({"ru": f" Допустимо: {better[0]} × {better[1]}.", "uz": f" Mumkin: {better[0]} × {better[1]}."} if better else
            {"ru": " Подходящей дозировки в справочнике нет.", "uz": " Maʼlumotnomada mos dozalash yoʻq."})
    return [{"kind": "egfr", "level": "danger", "text": {"ru": f"{ru}: доза превышает допустимую. {t['ru']}.{hint['ru']}".replace("..", "."),
                                                          "uz": f"{uz}: doza ruxsat etilganidan oshadi. {t['uz']}.{hint['uz']}".replace("..", ".")}}]


def adjust(drug: dict, vals: dict, pat: dict, dose: str, freq: int) -> tuple[str, int]:
    """Схема для предложения системы: при полосе adjust — ближайшая допустимая; иначе без изменений."""
    g, _ = kidney(vals, pat)
    b = band(drug, g) if g is not None else None
    if not b or b["action"] != "adjust":
        return dose, freq
    return fit(drug, b, dose, freq) or (dose, freq)
