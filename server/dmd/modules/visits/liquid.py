"""Жидкие формы для детей (суспензия, сироп, капли): доза на приём — объём, проверка — по весу и возрасту. Чистые функции.

Данные — в справочнике dict.inn у препарата с формой из LIQUID:
- doses — концентрации: «250 mg/5 ml», «250/62,5 mg/5 ml» (основное вещество — первое число), «30 mg/5 ml», «500 IU/gtt»;
- amount — объём на приём по умолчанию (мл или капли), volume_ml — объём флакона для числа флаконов в рецепте;
- kg — расчёт на вес: mg_day [мин, макс] (мг/кг/сут), mg_dose [мин, макс] (мг/кг на приём), target — мг/кг/сут для предложения
  (по умолчанию середина диапазона), max_mg_day — абсолютный суточный максимум (взрослая доза);
- age — min_months (младше — не назначается), bands: [{lt_months, max_day, day?, level?}] — суточный предел по возрасту в единицах
  концентрации (мг или МЕ), day — обычная суточная доза для предложения (по умолчанию max_day); level по умолчанию danger.
- prn_freq — сколько приёмов в сутки считать при «по требованию» (по умолчанию 4).

Проверка по весу допускает 10 % сверх максимума — округление объёма до 0,5 мл; ниже минимума больше чем на 20 % — «внимание».
"""
import math
import re

LIQUID = {"Susp.": "ml", "Sir.": "ml", "Gtt.": "gtt"}
UNIT_NAME = {"ml": {"ru": "мл", "uz": "ml"}, "gtt": {"ru": "кап.", "uz": "tomchi"}}
CONC = re.compile(r"^\s*(\d+(?:[.,]\d+)?)(?:/(\d+(?:[.,]\d+)?))?\s*(mg|mcg|IU)\s*/\s*(\d+(?:[.,]\d+)?)?\s*(ml|gtt)\s*$")
OVER, UNDER = 1.10, 0.80


def is_liquid(item: dict) -> bool:
    return item.get("form") in LIQUID


def unit(item: dict) -> str:
    return LIQUID.get(item.get("form", ""), "ml")


def _num(s: str) -> float:
    return float(s.replace(",", "."))


def conc(dose: str) -> tuple[float, str, float, str] | None:
    """«250 mg/5 ml» → (250, 'mg', 5, 'ml'): количество основного вещества на объём. mcg пересчитываются в мг."""
    m = CONC.match(dose or "")
    if not m:
        return None
    q, u = _num(m.group(1)), m.group(3)
    if u == "mcg":
        q, u = q / 1000, "mg"
    return q, u, _num(m.group(4)) if m.group(4) else 1.0, m.group(5)


def per_intake(dose: str, amount: float) -> tuple[float, str] | None:
    """Сколько вещества в одном приёме: (количество, mg|IU)."""
    c = conc(dose)
    if not c:
        return None
    return c[0] / c[2] * amount, c[1]


def _eff_freq(item: dict, freq: int) -> int:
    return freq or item.get("prn_freq", 4)


def _g(x: float) -> str:
    """Число по-русски: 6,5; 45; 0,25."""
    return f"{round(x, 2):g}".replace(".", ",")


def round_amount(item: dict, x: float) -> float:
    return max(1.0, float(round(x))) if unit(item) == "gtt" else max(0.5, math.floor(x * 2 + 0.5) / 2)


def suggest(item: dict, dose: str, freq: int, weight: float | None, age_months: int | None = None) -> float | None:
    """Объём на приём по весу: цель — target (или середина mg_dose / mg_day), не выше максимумов.
    Без расчёта на вес (антигистаминные сиропы, витамин D) — по возрастному пределу: суточный предел своей возрастной полосы."""
    kg, c = item.get("kg"), conc(dose)
    f = _eff_freq(item, freq)
    if c and not kg and age_months is not None:
        band = next((b for b in sorted((item.get("age") or {}).get("bands", []), key=lambda b: b["lt_months"]) if age_months < b["lt_months"]), None)
        if not band:
            return None
        a = band.get("day", band["max_day"]) / f / (c[0] / c[2])
        step = 1 if unit(item) == "gtt" else 0.5
        return max(step, math.floor(a / step + 1e-9) * step)
    if not kg or not c or not weight or weight <= 0:
        return None
    if kg.get("mg_dose"):
        lo, hi = kg["mg_dose"]
        dose_mg = (kg.get("target_dose") or (lo + hi) / 2) * weight
    elif kg.get("mg_day"):
        lo, hi = kg["mg_day"]
        dose_mg = (kg.get("target") or (lo + hi) / 2) * weight / f
    else:
        return None
    if kg.get("max_mg_day"):
        dose_mg = min(dose_mg, kg["max_mg_day"] / f)
    per_unit = c[0] / c[2]
    a = round_amount(item, dose_mg / per_unit)
    while a > (1 if unit(item) == "gtt" else 0.5) and kg.get("max_mg_day") and a * per_unit * f > kg["max_mg_day"] + 1e-9:
        a -= 1 if unit(item) == "gtt" else 0.5
    return a


def default_amount(item: dict, dose: str, freq: int, weight: float | None, age_months: int | None = None) -> float:
    return suggest(item, dose, freq, weight, age_months) or float(item.get("amount", 5))


def checks(item: dict, dose: str, amount: float, freq: int, weight: float | None, age_months: int | None, weighed: str | None = None) -> list[dict]:
    """Что сказать врачу о дозе жидкой формы для этого ребёнка: возраст, вес, мг/кг на приём и в сутки, абсолютный максимум."""
    out: list[dict] = []
    kg, age = item.get("kg") or {}, item.get("age") or {}
    got = per_intake(dose, amount)
    if not got:
        return out
    q, u = got
    f = _eff_freq(item, freq)
    day = q * f
    un = {"mg": ("мг", "mg"), "IU": ("МЕ", "XB")}[u]
    if age_months is not None and age.get("min_months") and age_months < age["min_months"]:
        out.append({"kind": "age", "level": "danger", "text": {"ru": f"Не назначается детям младше {age['min_months']} мес.", "uz": f"{age['min_months']} oydan kichik bolalarga tayinlanmaydi"}})
    for b in sorted(age.get("bands", []), key=lambda b: b["lt_months"]):
        if age_months is not None and age_months < b["lt_months"]:
            if day > b["max_day"] * OVER:
                out.append({"kind": "age", "level": b.get("level", "danger"),
                            "text": {"ru": f"Суточная доза {_g(day)} {un[0]} больше возрастного предела {_g(b['max_day'])} {un[0]}",
                                     "uz": f"Sutkalik doza {_g(day)} {un[1]} yosh chegarasidan {_g(b['max_day'])} {un[1]} katta"}})
            break
    if kg.get("max_mg_day") and day > kg["max_mg_day"] * OVER:
        out.append({"kind": "kg", "level": "danger", "text": {"ru": f"Суточная доза {_g(day)} мг больше максимальной {_g(kg['max_mg_day'])} мг",
                                                              "uz": f"Sutkalik doza {_g(day)} mg eng kattasidan {_g(kg['max_mg_day'])} mg ortiq"}})
    if not (kg.get("mg_day") or kg.get("mg_dose")):
        return out
    if not weight or weight <= 0:
        if age_months is not None and age_months < 18 * 12:
            out.append({"kind": "kg", "level": "warn", "text": {"ru": "Нет свежего веса (в этом визите и по графику антропометрии): дозу на килограмм проверить нельзя",
                                                               "uz": "Yangi vazn yoʻq (bu tashrifda ham, antropometriya jadvali boʻyicha ham): dozani kilogrammga tekshirib boʻlmaydi"}})
        return out
    per_dose, per_day = q / weight, day / weight
    rng = kg.get("mg_day") or [kg["mg_dose"][0] * f, kg["mg_dose"][1] * f]
    w = _g(weight)
    wr, wu = (f"{w} кг", f"{w} kg") if not weighed else (f"{w} кг ({weighed[8:10]}.{weighed[5:7]}.{weighed[:4]})", f"{w} kg ({weighed[8:10]}.{weighed[5:7]}.{weighed[:4]})")
    info = {"kind": "kg", "level": "info",
            "text": {"ru": f"{wr}: {_g(per_dose)} мг/кг на приём, {_g(per_day)} мг/кг/сут (рекомендуется {_g(rng[0])}–{_g(rng[1])})",
                     "uz": f"{wu}: bir qabulda {_g(per_dose)} mg/kg, sutkada {_g(per_day)} mg/kg (tavsiya {_g(rng[0])}–{_g(rng[1])})"}}
    over = (kg.get("mg_dose") and per_dose > kg["mg_dose"][1] * OVER) or (kg.get("mg_day") and per_day > kg["mg_day"][1] * OVER)
    under = (kg.get("mg_dose") and per_dose < kg["mg_dose"][0] * UNDER) or (kg.get("mg_day") and per_day < kg["mg_day"][0] * UNDER)
    if over:
        info = {**info, "level": "danger", "text": {"ru": f"Доза выше рекомендуемой. {info['text']['ru']}", "uz": f"Doza tavsiya etilganidan yuqori. {info['text']['uz']}"}}
    elif under:
        info = {**info, "level": "warn", "text": {"ru": f"Доза ниже рекомендуемой. {info['text']['ru']}", "uz": f"Doza tavsiya etilganidan past. {info['text']['uz']}"}}
    out.append(info)
    return out


def _conc_latin(dose: str) -> str:
    """«250 mg/5 ml» → «0,25/5 ml»; «250/62,5 mg/5 ml» → «0,25/0,0625/5 ml»; «500 IU/gtt» → «500 IU/gtt»."""
    m = CONC.match(dose)
    if not m or m.group(3) == "IU":
        return dose
    from decimal import Decimal
    scale = Decimal("0.000001") if m.group(3) == "mcg" else Decimal("0.001")
    g = lambda x: format((Decimal(x.replace(",", ".")) * scale).normalize(), "f").replace(".", ",")
    vol = f"{m.group(4)} {m.group(5)}" if m.group(4) else m.group(5)
    return g(m.group(1)) + (f"/{g(m.group(2))}" if m.group(2) else "") + f"/{vol}"


def bottles(item: dict, amount: float, freq: int, days: int) -> int:
    """Флаконов на курс: «длительно» — на 30 дней, капля ≈ 0,05 мл."""
    need = amount * _eff_freq(item, freq) * (days or 30) * (0.05 if unit(item) == "gtt" else 1)
    return max(1, math.ceil(need / (item.get("volume_ml") or 100) - 1e-9))


def line(item: dict, latin_gen: str, dose: str, amount: float, freq: int, days: int) -> tuple[str, dict]:
    """Рецепт жидкой формы: концентрация, флакон и число флаконов на курс; способ применения — объёмом на приём."""
    u = unit(item)
    vol = item.get("volume_ml") or 100
    n = bottles(item, amount, freq, days)
    text = f"Rp.: {item['form']} {latin_gen} {_conc_latin(dose)} — {_g(vol)} ml" + (f" N. {n}" if n > 1 else "") + " D.S."
    a = _g(amount)
    signa = {"ru": f"По {a} {UNIT_NAME[u]['ru']} " + (f"{freq} раз в день" if freq else "по требованию") + ", " + (f"{days} дн." if days else "длительно"),
             "uz": f"{a} {UNIT_NAME[u]['uz']} dan " + (f"kuniga {freq} marta" if freq else "talab boʻyicha") + ", " + (f"{days} kun" if days else "uzoq muddat")}
    return text, signa
