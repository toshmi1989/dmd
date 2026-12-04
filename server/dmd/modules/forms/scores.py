"""Валидированные шкалы риска для врача: FINDRISC (СД 2 типа) и SCORE2 / SCORE2-OP (сердечно-сосудистый риск).

Заменяют самодельные «прогнозы» Прототипа (rule.progn.cvd, rule.progn.dm2 — «NOT a validated scale»).
Чистые функции: на входе — факты визита (visits.service.facts) и пациент, на выходе — балл, категория и разбор,
из каких данных он получен. Ничего не додумывается: нет данных — пункт помечается «нет данных», и шкала даёт диапазон
(FINDRISC) или не считается (SCORE2), с подсказкой, чего не хватает.

Источники:
- FINDRISC: Lindström J., Tuomilehto J. Diabetes Care 2003;26(3):725–731 — баллы пунктов и ориентиры 10-летнего риска.
  Действия по баллам — приказ МЗ РУз № 175, п. 31 «б» (9–11 / 12–14 / > 14).
- SCORE2: SCORE2 working group, Eur Heart J 2021;42(25):2439–2454; SCORE2-OP: Eur Heart J 2021;42(25):2455–2467.
  Категории риска по возрасту — Рекомендации ESC по профилактике ССЗ 2021 (Eur Heart J 2021;42:3227–3337), табл. 4–5.
  Регион риска — из справочника dict.risk.scores (Узбекистан в перечне ESC 2021 — регион очень высокого риска).
- Полосы «5, 10, 20, 30, 40 % и выше» — приказ № 175, п. 30 «б»: так же выдаётся процент SCORE2.
- CRB-65: Lim W.S. et al. Thorax 2003;58:377–382; British Thoracic Society, CAP guideline 2009; NICE CG191 / NG138 —
  0 — низкий риск, лечение дома; 1–2 — промежуточный, оценка в стационаре; 3–4 — высокий, срочная госпитализация.
- Centor / McIsaac: Centor R.M. et al. Med Decis Making 1981;1:239; McIsaac W.J. et al. CMAJ 1998;158:75 и JAMA 2004;291:1587 —
  поправка на возраст (3–14: +1, ≥ 45: −1); ≤ 1 — без теста и антибиотика, 2–3 — тест на стрептококк, антибиотик только при
  положительном, ≥ 4 — тест, при недоступности — эмпирический антибиотик.
"""
import math
from typing import Any

DX_ASCVD = ("I20", "I21", "I22", "I23", "I24", "I25", "I63", "I64", "I65", "I66", "I69.3", "I70", "I73.9", "G45")
DX_DM = ("E10", "E11", "E12", "E13", "E14")


def _num(x: Any) -> float | None:
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def _t(ru: str, uz: str) -> dict:
    return {"ru": ru, "uz": uz}


def _has_dx(vals: dict, prefixes: tuple) -> bool:
    return any(str(c).startswith(prefixes) for c in vals.get("ctx.dx") or [])


def _latest(vals: dict, keys: list[str], max_days: int | None = None) -> tuple[float | None, int | None]:
    """Самый свежий из нескольких анализов (например, общий холестерин — из липидного спектра или отдельного теста)."""
    best = None
    for k in keys:
        v, d = _num(vals.get(k)), vals.get(f"{k}.days")
        if v is not None and (max_days is None or d is None or d <= max_days) and (best is None or (d or 0) < (best[1] or 0)):
            best = (v, d)
    return best or (None, None)


YES, NO = _t("да", "ha"), _t("нет", "yoʻq")


def has_diabetes(vals: dict) -> bool:
    return _has_dx(vals, DX_DM) or vals.get("scr.cvd.c2") == "dm" or vals.get("form.nurse.risk.ghl") == "yes"


# ───────────────────────── FINDRISC ─────────────────────────

FINDRISC_BANDS = [  # ориентир 10-летнего риска СД 2 типа (Lindström 2003)
    (0, 6, _t("низкий", "past"), "≈1 %"), (7, 11, _t("слегка повышен", "biroz oshgan"), "≈4 %"),
    (12, 14, _t("умеренный", "oʻrtacha"), "≈17 %"), (15, 20, _t("высокий", "yuqori"), "≈33 %"), (21, 26, _t("очень высокий", "juda yuqori"), "≈50 %"),
]


def _band175_dm(points: int) -> dict:
    """Действие по приказу № 175, п. 31 «б». Значения < 9 в приказе не описаны."""
    if points > 14:
        return _t("> 14 баллов: индивидуальный план с семейным врачом, осмотр 2 раза в год (приказ № 175, п. 31)",
                  "> 14 ball: oilaviy shifokor bilan individual reja, yiliga 2 marta koʻrik (175-son buyruq, 31-band)")
    if points >= 12:
        return _t("12–14 баллов: беседа о здоровом образе жизни и патронажное наблюдение (приказ № 175, п. 31)",
                  "12–14 ball: sogʻlom turmush tarzi suhbati va patronaj kuzatuvi (175-son buyruq, 31-band)")
    if points >= 9:
        return _t("9–11 баллов: беседа о здоровом образе жизни (приказ № 175, п. 31)", "9–11 ball: sogʻlom turmush tarzi suhbati (175-son buyruq, 31-band)")
    return _t("< 9 баллов: действие приказом № 175 не установлено", "< 9 ball: 175-son buyruqda harakat belgilanmagan")


def findrisc(vals: dict, pat: dict) -> dict:
    """FINDRISC 0–26. Неизвестный пункт даёт вилку «от–до»; категория выдаётся, только если вся вилка в одной категории."""
    out = {"code": "findrisc", "title": _t("FINDRISC — риск сахарного диабета 2 типа за 10 лет", "FINDRISC — 10 yilda 2-tur qandli diabet xavfi")}
    if pat.get("age") is None or pat["age"] < 18:
        return {**out, "applicable": False, "reason": _t("Шкала для взрослых", "Shkala kattalar uchun")}
    if has_diabetes(vals):
        return {**out, "applicable": False, "reason": _t("Сахарный диабет уже установлен — шкала скрининга не применяется",
                                                           "Qandli diabet allaqachon aniqlangan — skrining shkalasi qoʻllanmaydi")}
    items: list[dict] = []

    def item(label: dict, lo: int, hi: int, value: str | None, note: dict | None = None) -> None:
        items.append({"label": label, "min": lo, "max": hi, "value": value, "note": note})

    age = pat["age"]
    item(_t("Возраст", "Yosh"), *(((0, 0) if age < 45 else (2, 2) if age < 55 else (3, 3) if age <= 64 else (4, 4))), _t(f"{age} лет", f"{age} yosh"))
    bmi = _num(vals.get("bmi")) or _num(vals.get("form.nurse.anthropometry.bmi"))
    if bmi is None:
        item(_t("ИМТ", "TVI"), 0, 3, None)
    else:
        p = 0 if bmi < 25 else 1 if bmi <= 30 else 3
        item(_t("ИМТ", "TVI"), p, p, _t(f"{bmi:g} кг/м²", f"{bmi:g} kg/m²"))
    waist, sex = _num(vals.get("form.nurse.anthropometry.waist")) or _num(vals.get("waist")), pat.get("sex")
    if waist is None or sex not in ("m", "f"):
        item(_t("Окружность талии", "Bel aylanasi"), 0, 4, None)
    else:
        a, b = (94, 102) if sex == "m" else (80, 88)
        p = 0 if waist < a else 3 if waist <= b else 4
        item(_t("Окружность талии", "Bel aylanasi"), p, p, _t(f"{waist:g} см", f"{waist:g} sm"))
    act = _num(vals.get("form.nurse.risk.act"))
    if act is None:
        item(_t("Физическая активность ≥ 30 мин в день", "Kuniga ≥ 30 daqiqa jismoniy faollik"), 0, 2, None)
    else:
        p = 0 if act >= 210 else 2
        item(_t("Физическая активность ≥ 30 мин в день", "Kuniga ≥ 30 daqiqa jismoniy faollik"), p, p, _t(f"{act:g} мин/нед", f"{act:g} daq/hafta"),
             _t("по анкете медсестры: ≥ 210 мин в неделю считается «ежедневно по 30 мин»", "hamshira soʻrovnomasidan: haftasiga ≥ 210 daqiqa «har kuni 30 daqiqa» deb olinadi"))
    veg = vals.get("form.nurse.risk.veg")
    if veg == "yes":
        item(_t("Овощи и фрукты каждый день", "Har kuni sabzavot va meva"), 0, 0, YES)
    elif veg == "no":
        item(_t("Овощи и фрукты каждый день", "Har kuni sabzavot va meva"), 0, 1, _t("меньше 5 порций в день", "kuniga 5 porsiyadan kam"),
             _t("в анкете спрошено «≥ 5 порций», а не «каждый день» — уточните у пациента", "soʻrovnomada «≥ 5 porsiya» soʻralgan, «har kuni» emas — bemordan aniqlang"))
    else:
        item(_t("Овощи и фрукты каждый день", "Har kuni sabzavot va meva"), 0, 1, None)
    aht = vals.get("form.nurse.risk.aht")
    on_aht = aht == "yes" or (_num(vals.get("ctx.rx_group.aht")) or 0) > 0
    if on_aht:
        item(_t("Приём антигипертензивных препаратов", "Antigipertenziv dorilar qabul qilish"), 2, 2, YES)
    elif aht == "no":
        item(_t("Приём антигипертензивных препаратов", "Antigipertenziv dorilar qabul qilish"), 0, 0, NO)
    else:
        item(_t("Приём антигипертензивных препаратов", "Antigipertenziv dorilar qabul qilish"), 0, 2, None)
    glu, gc = _num(vals.get("form.nurse.glucose.glu")), vals.get("form.nurse.glucose.gc")
    high = vals.get("scr.cvd.c2") == "pre" or (glu is not None and (glu >= 7.8 or (gc == "fast" and glu >= 6.1))) \
        or (_num(vals.get("lab.glu.glu")) or 0) >= 6.1 or (_num(vals.get("lab.hba1c.a1c")) or 0) >= 6.0
    if high:
        item(_t("Повышенная глюкоза когда-либо", "Qachondir glyukoza oshgan"), 5, 5, YES)
    elif vals.get("scr.cvd.c2") == "no" or glu is not None:
        item(_t("Повышенная глюкоза когда-либо", "Qachondir glyukoza oshgan"), 0, 0, NO)
    else:
        item(_t("Повышенная глюкоза когда-либо", "Qachondir glyukoza oshgan"), 0, 5, None)
    fdm = vals.get("form.nurse.risk.fdm")
    if fdm == "yes":
        item(_t("Диабет у родственников", "Qarindoshlarda diabet"), 3, 5, YES,
             _t("степень родства не указана: родители, братья, сёстры, дети — 5; бабушки, дедушки, дяди, тёти, двоюродные — 3",
                "qarindoshlik darajasi koʻrsatilmagan: ota-ona, aka-uka, opa-singil, farzand — 5; buvi, bobo, amaki, xola, amakivachcha — 3"))
    elif fdm == "no":
        item(_t("Диабет у родственников", "Qarindoshlarda diabet"), 0, 0, NO)
    else:
        item(_t("Диабет у родственников", "Qarindoshlarda diabet"), 0, 5, None)
    lo, hi = sum(i["min"] for i in items), sum(i["max"] for i in items)
    band = lambda p: next(b for b in FINDRISC_BANDS if b[0] <= p <= b[1])
    same = band(lo) == band(hi)
    b = band(lo)
    return {**out, "applicable": True, "min": lo, "max": hi, "value": lo if lo == hi else None,
            "category": b[2] if same else None, "risk10": b[3] if same else None,
            "action": _band175_dm(lo) if _band175_dm(lo) == _band175_dm(hi) else None,
            "category_min": None if same else b[2], "action_min": None if _band175_dm(lo) == _band175_dm(hi) else _band175_dm(lo),
            "items": items, "missing": [i["label"] for i in items if i["value"] is None]}


# ───────────────────────── SCORE2 / SCORE2-OP ─────────────────────────

# Коэффициенты: SCORE2 (40–69 лет) — Eur Heart J 2021;42:2439, доп. табл.; SCORE2-OP (70–89) — Eur Heart J 2021;42:2455, доп. табл.
SCORE2 = {
    "m": {"age": 0.3742, "smoke": 0.6012, "sbp": 0.2777, "tc": 0.1458, "hdl": -0.2698,
          "age_smoke": -0.0755, "age_sbp": -0.0255, "age_tc": -0.0281, "age_hdl": 0.0426, "s0": 0.9605},
    "f": {"age": 0.4648, "smoke": 0.7744, "sbp": 0.3131, "tc": 0.1002, "hdl": -0.2606,
          "age_smoke": -0.1088, "age_sbp": -0.0277, "age_tc": -0.0226, "age_hdl": 0.0613, "s0": 0.9776},
}
SCORE2_OP = {
    "m": {"age": 0.0634, "dm": 0.4245, "smoke": 0.3524, "sbp": 0.0094, "tc": 0.0850, "hdl": -0.3564,
          "age_dm": -0.0174, "age_smoke": -0.0247, "age_sbp": -0.0005, "age_tc": 0.0073, "age_hdl": 0.0091, "s0": 0.7576, "mean": 0.0929},
    "f": {"age": 0.0789, "dm": 0.6010, "smoke": 0.4921, "sbp": 0.0102, "tc": 0.0605, "hdl": -0.3040,
          "age_dm": -0.0107, "age_smoke": -0.0255, "age_sbp": -0.0004, "age_tc": -0.0009, "age_hdl": 0.0154, "s0": 0.8082, "mean": 0.2290},
}
# Перекалибровка по региону: риск = 1 − exp(−exp(a + b·ln(−ln(1 − r)))).
CALIB = {
    "score2": {"low": {"m": (-0.5699, 0.7476), "f": (-0.7380, 0.7019)}, "moderate": {"m": (-0.1565, 0.8009), "f": (-0.3143, 0.7701)},
               "high": {"m": (0.3207, 0.9360), "f": (0.5710, 0.9369)}, "very_high": {"m": (0.5836, 0.8294), "f": (0.9412, 0.8329)}},
    "op": {"low": {"m": (-0.34, 1.19), "f": (-0.52, 1.01)}, "moderate": {"m": (0.01, 1.25), "f": (-0.10, 1.10)},
           "high": {"m": (0.08, 1.15), "f": (0.38, 1.09)}, "very_high": {"m": (0.05, 0.70), "f": (0.38, 0.69)}},
}
REGIONS = {"low": _t("низкого риска", "past xavfli"), "moderate": _t("умеренного риска", "oʻrtacha xavfli"),
           "high": _t("высокого риска", "yuqori xavfli"), "very_high": _t("очень высокого риска", "juda yuqori xavfli")}


def score2_risk(age: float, sex: str, smoker: bool, sbp: float, tc: float, hdl: float, region: str, diabetes: bool = False) -> float:
    """10-летний риск фатальных и нефатальных ССЗ, %, с перекалибровкой по региону. 40–69 — SCORE2, 70–89 — SCORE2-OP."""
    s = 1.0 if smoker else 0.0
    if age < 70:
        c = SCORE2[sex]
        ca, cs, ct, ch = (age - 60) / 5, (sbp - 120) / 20, tc - 6, (hdl - 1.3) / 0.5
        lp = (c["age"] * ca + c["smoke"] * s + c["sbp"] * cs + c["tc"] * ct + c["hdl"] * ch
              + c["age_smoke"] * ca * s + c["age_sbp"] * ca * cs + c["age_tc"] * ca * ct + c["age_hdl"] * ca * ch)
        raw, (a, b) = 1 - c["s0"] ** math.exp(lp), CALIB["score2"][region][sex]
    else:
        c, d = SCORE2_OP[sex], 1.0 if diabetes else 0.0
        ca, cs, ct, ch = age - 73, sbp - 150, tc - 6, hdl - 1.4
        lp = (c["age"] * ca + c["dm"] * d + c["smoke"] * s + c["sbp"] * cs + c["tc"] * ct + c["hdl"] * ch
              + c["age_dm"] * ca * d + c["age_smoke"] * ca * s + c["age_sbp"] * ca * cs + c["age_tc"] * ca * ct + c["age_hdl"] * ca * ch)
        raw, (a, b) = 1 - c["s0"] ** math.exp(lp - c["mean"]), CALIB["op"][region][sex]
    return 100 * (1 - math.exp(-math.exp(a + b * math.log(-math.log(1 - raw)))))


def esc_category(age: float, risk: float) -> str:
    """ESC 2021, табл. 4: пороги зависят от возраста."""
    lo, hi = (2.5, 7.5) if age < 50 else (5, 10) if age < 70 else (7.5, 15)
    return "low" if risk < lo else "high" if risk < hi else "very_high"


CATS = {"low": _t("низкий–умеренный", "past–oʻrtacha"), "high": _t("высокий", "yuqori"), "very_high": _t("очень высокий", "juda yuqori")}
CAT_ACTION = {
    "low": _t("Изменение образа жизни; лекарственная профилактика обычно не нужна.", "Turmush tarzini oʻzgartirish; dori bilan profilaktika odatda kerak emas."),
    "high": _t("Изменение образа жизни; рассмотреть статин и контроль АД (ESC 2021).", "Turmush tarzini oʻzgartirish; statin va AB nazoratini koʻrib chiqish (ESC 2021)."),
    "very_high": _t("Статин рекомендуется, контроль АД до цели; цель ЛПНП < 1,8 ммоль/л (ESC 2021).", "Statin tavsiya etiladi, AB maqsadgacha; LPNP maqsadi < 1,8 mmol/l (ESC 2021)."),
}


def band175(risk: float) -> str:
    edges = [5, 10, 20, 30, 40]
    lo = max([0] + [e for e in edges if risk >= e])
    hi = next((e for e in edges if risk < e), None)
    return f"≥ {lo} %" if hi is None else f"{lo}–{hi} %" if lo else f"< {hi} %"


def score2(vals: dict, pat: dict, region: str = "very_high") -> dict:
    out = {"code": "score2", "title": _t("SCORE2 — риск сердечно-сосудистых событий за 10 лет", "SCORE2 — 10 yilda yurak-qon tomir hodisalari xavfi"), "region": REGIONS[region]}
    age, sex = pat.get("age"), pat.get("sex")
    if age is None or age < 40 or age > 89 or sex not in ("m", "f"):
        return {**out, "applicable": False, "reason": _t("Шкала для 40–89 лет", "Shkala 40–89 yosh uchun")}
    vt = lambda k: vals.get(f"form.nurse.risk.{k}") == "yes"
    if _has_dx(vals, DX_ASCVD) or vt("mi") or vt("stroke") or vt("tia"):
        return {**out, "applicable": False, "category": "very_high", "category_title": CATS["very_high"], "action": CAT_ACTION["very_high"],
                "reason": _t("Перенесённое сердечно-сосудистое заболевание: риск очень высокий без расчёта (ESC 2021)",
                             "Oʻtkazilgan yurak-qon tomir kasalligi: xavf hisobsiz juda yuqori (ESC 2021)")}
    dm = has_diabetes(vals)
    if dm and age < 70:
        return {**out, "applicable": False, "reason": _t("Сахарный диабет: нужна шкала SCORE2-Diabetes (в системе пока нет); риск не ниже высокого",
                                                         "Qandli diabet: SCORE2-Diabetes shkalasi kerak (tizimda hali yoʻq); xavf yuqoridan past emas")}
    gfr = _num(vals.get("lab.egfr.gfr"))
    if gfr is not None and gfr < 60:
        cat = "very_high" if gfr < 30 else "high"
        return {**out, "applicable": False, "category": cat, "category_title": CATS[cat], "action": CAT_ACTION[cat],
                "reason": _t(f"СКФ {gfr:g} мл/мин: хроническая болезнь почек сама определяет риск (ESC 2021)", f"KFT {gfr:g} ml/min: surunkali buyrak kasalligi xavfni oʻzi belgilaydi (ESC 2021)")}
    smoke = vals.get("form.nurse.risk.smoke")
    sbp = _num(vals.get("form.nurse.vitals.sys"))
    tc, tc_d = _latest(vals, ["lab.lipid.tc", "lab.chol.tc"], 365)
    hdl, hdl_d = _latest(vals, ["lab.lipid.hdl"], 365)
    items = [
        {"label": _t("Возраст, пол", "Yosh, jins"), "value": _t(f"{age} лет, {'муж.' if sex == 'm' else 'жен.'}", f"{age} yosh, {'erkak' if sex == 'm' else 'ayol'}")},
        {"label": _t("Курение", "Chekish"), "value": None if smoke in (None, "unknown") else (YES if smoke == "current" else NO)},
        {"label": _t("Систолическое АД", "Sistolik AB"), "value": _t(f"{sbp:g} мм рт. ст.", f"{sbp:g} mm sim. ust.") if sbp is not None else None},
        {"label": _t("Общий холестерин (за год)", "Umumiy xolesterin (bir yil ichida)"), "value": _t(f"{tc:g} ммоль/л", f"{tc:g} mmol/l") if tc is not None else None},
        {"label": _t("ЛПВП (за год)", "LPYuZ (bir yil ichida)"), "value": _t(f"{hdl:g} ммоль/л", f"{hdl:g} mmol/l") if hdl is not None else None},
    ]
    if age >= 70:
        items.append({"label": _t("Сахарный диабет", "Qandli diabet"), "value": YES if dm else NO})
    missing = [i["label"] for i in items if i["value"] is None]
    if missing:
        return {**out, "applicable": True, "value": None, "items": items, "missing": missing,
                "suggest": ["lipid"] if tc is None or hdl is None else []}
    r = score2_risk(age, sex, smoke == "current", sbp, tc, hdl, region, dm)
    cat = esc_category(age, r)
    return {**out, "applicable": True, "value": round(r, 1), "model": "SCORE2-OP" if age >= 70 else "SCORE2", "items": items, "missing": [],
            "category": cat, "category_title": CATS[cat], "action": CAT_ACTION[cat], "band175": band175(r)}


# ───────────────────────── CRB-65 ─────────────────────────

PNEUMONIA = ("J12", "J13", "J14", "J15", "J16", "J17", "J18")


def _pneumonia(vals: dict) -> bool:
    """Пневмония в этом визите: диагноз J12–J18 или находки, по которым система её предлагает (кашель + влажные хрипы/крепитация/притупление)."""
    if any(str(c).startswith(PNEUMONIA) for c in vals.get("ctx.dx_visit") or []):
        return True
    found = vals.get("form.doctor.objective.resp_f") or []
    return vals.get("form.doctor.complaints.cough") == "yes" and any(f in found for f in ("wet_rales", "crepitation", "dullness"))


def _ranged(out: dict, items: list[dict], bands: list[tuple]) -> dict:
    """Итог по пунктам: точное число или вилка; категория и действие — если вся вилка в одной полосе, иначе «не ниже»."""
    lo, hi = sum(i["min"] for i in items), sum(i["max"] for i in items)
    band = lambda p: next(b for b in bands if b[0] <= p <= b[1])
    same, b = band(lo) == band(hi), band(lo)
    return {**out, "applicable": True, "min": lo, "max": hi, "value": lo if lo == hi else None,
            "category": b[2] if same else None, "category_min": None if same else b[2],
            "action": b[3] if same else None, "action_min": None if same else b[3], "level": b[4] if same else band(hi)[4] if band(hi)[4] == "danger" else b[4],
            "items": items, "missing": [i["label"] for i in items if i["value"] is None]}


CRB65_BANDS = [
    (0, 0, _t("низкий (смертность < 1 %)", "past (oʻlim < 1 %)"), _t("Лечение на дому возможно; повторный осмотр через 48 часов или раньше при ухудшении.", "Uyda davolash mumkin; 48 soatda yoki yomonlashsa oldinroq qayta koʻrik."), "ok"),
    (1, 2, _t("промежуточный (смертность 1–10 %)", "oraliq (oʻlim 1–10 %)"), _t("Рассмотреть госпитализацию или оценку в стационаре, особенно при 2 баллах.", "Kasalxonaga yotqizish yoki statsionarda baholashni koʻrib chiqing, ayniqsa 2 ballda."), "warn"),
    (3, 4, _t("высокий (смертность > 10 %)", "yuqori (oʻlim > 10 %)"), _t("Срочная госпитализация.", "Shoshilinch kasalxonaga yotqizish."), "danger"),
]


def crb65(vals: dict, pat: dict) -> dict:
    out = {"code": "crb65", "title": _t("CRB-65 — тяжесть внебольничной пневмонии", "CRB-65 — shifoxonadan tashqari pnevmoniya ogʻirligi")}
    if pat.get("age") is None or pat["age"] < 18:
        return {**out, "applicable": False, "reason": _t("Шкала для взрослых", "Shkala kattalar uchun")}
    if not _pneumonia(vals):
        return {**out, "applicable": False, "reason": _t("Пневмония не установлена и не предполагается", "Pnevmoniya aniqlanmagan va taxmin qilinmaydi")}
    items: list[dict] = []

    def item(label: dict, pts: int | None, value, note: dict | None = None) -> None:
        items.append({"label": label, "min": 0 if pts is None else pts, "max": 1 if pts is None else pts, "value": value, "note": note})

    cons = [vals.get("form.doctor.objective.cons"), vals.get("form.nurse.triage.cons")]
    if any(c in ("confused", "depressed", "unconscious") for c in cons):
        item(_t("C — спутанность сознания", "C — ong chalkashligi"), 1, YES)
    elif "clear" in cons:
        item(_t("C — спутанность сознания", "C — ong chalkashligi"), 0, NO)
    else:
        item(_t("C — спутанность сознания", "C — ong chalkashligi"), None, None)
    rr = _num(vals.get("form.nurse.vitals.rr"))
    item(_t("R — ЧДД ≥ 30 в минуту", "R — nafas soni ≥ 30 / daq"), None if rr is None else int(rr >= 30), None if rr is None else _t(f"{rr:g} в мин", f"{rr:g} / daq"))
    sbp, dbp = _num(vals.get("form.nurse.vitals.sys")), _num(vals.get("form.nurse.vitals.dia"))
    if sbp is None and dbp is None:
        item(_t("B — САД < 90 или ДАД ≤ 60", "B — SAB < 90 yoki DAB ≤ 60"), None, None)
    else:
        low = (sbp is not None and sbp < 90) or (dbp is not None and dbp <= 60)
        whole = sbp is not None and dbp is not None
        bp = "/".join(f"{x:g}" if x is not None else "?" for x in (sbp, dbp))
        item(_t("B — САД < 90 или ДАД ≤ 60", "B — SAB < 90 yoki DAB ≤ 60"), int(low) if (low or whole) else None, _t(f"{bp} мм рт. ст.", f"{bp} mm sim. ust."))
    item(_t("65 — возраст ≥ 65 лет", "65 — yosh ≥ 65"), int(pat["age"] >= 65), _t(f"{pat['age']} лет", f"{pat['age']} yosh"))
    r = _ranged(out, items, CRB65_BANDS)
    spo2 = _num(vals.get("form.nurse.vitals.spo2"))
    if spo2 is not None and spo2 < 92:
        r["extra"] = _t(f"SpO₂ {spo2:g} % (< 92 %): показание к госпитализации независимо от балла (NICE)", f"SpO₂ {spo2:g} % (< 92 %): balldan qatʼi nazar kasalxonaga yotqizish koʻrsatmasi (NICE)")
        r["level"] = "danger"
    return r


# ───────────────────────── Centor / McIsaac ─────────────────────────

CENTOR_BANDS = [
    (-1, 1, _t("стрептококк маловероятен (≈ 1–10 %)", "streptokokk ehtimoli past (≈ 1–10 %)"), _t("Тест и антибиотик не нужны; симптоматическое лечение.", "Test va antibiotik kerak emas; simptomatik davolash."), "ok"),
    (2, 3, _t("промежуточная вероятность (≈ 11–35 %)", "oraliq ehtimol (≈ 11–35 %)"), _t("Мазок из зева на стрептококк; антибиотик только при положительном результате.", "Tomoqdan streptokokkka surtma; antibiotik faqat natija musbat boʻlsa."), "warn"),
    (4, 5, _t("высокая вероятность (≈ 50 %)", "yuqori ehtimol (≈ 50 %)"), _t("Мазок на стрептококк; если тест недоступен — рассмотреть антибиотик (амоксициллин).", "Streptokokkka surtma; test boʻlmasa — antibiotikni koʻrib chiqing (amoksitsillin)."), "warn"),
]


def centor(vals: dict, pat: dict) -> dict:
    out = {"code": "centor", "title": _t("Шкала Centor / McIsaac — стрептококковый фарингит", "Centor / McIsaac shkalasi — streptokokkli faringit")}
    age = pat.get("age")
    if age is None or age < 3:
        return {**out, "applicable": False, "reason": _t("Шкала с 3 лет", "Shkala 3 yoshdan")}
    sore = vals.get("form.doctor.complaints.throat") == "yes" or any(str(c).startswith(("J02", "J03")) for c in vals.get("ctx.dx_visit") or [])
    if not sore:
        return {**out, "applicable": False, "reason": _t("Нет боли в горле и диагноза фарингита/тонзиллита", "Tomoq ogʻrigʻi va faringit/tonzillit tashxisi yoʻq")}
    items: list[dict] = []

    def item(label: dict, pts: int | None, value, note: dict | None = None, hi: int = 1) -> None:
        items.append({"label": label, "min": 0 if pts is None else pts, "max": hi if pts is None else pts, "value": value, "note": note})

    t = _num(vals.get("form.nurse.vitals.temp"))
    ft, fever = vals.get("form.doctor.complaints.fever_temp"), vals.get("form.doctor.complaints.fever")
    label = _t("Температура > 38 °C", "Harorat > 38 °C")
    if (t is not None and t > 38) or ft in ("t38_39", "t39plus"):
        item(label, 1, _t(f"{t:g} °C" if t is not None and t > 38 else "по жалобам > 38 °C", f"{t:g} °C" if t is not None and t > 38 else "shikoyatga koʻra > 38 °C"))
    elif t is not None or fever == "no" or ft == "t37_38":
        item(label, 0, _t(f"{t:g} °C" if t is not None else "≤ 38 °C", f"{t:g} °C" if t is not None else "≤ 38 °C"))
    else:
        item(label, None, None)
    cough = vals.get("form.doctor.complaints.cough")
    item(_t("Нет кашля", "Yoʻtal yoʻq"), None if cough not in ("yes", "no") else int(cough == "no"), None if cough not in ("yes", "no") else (NO if cough == "yes" else YES))
    lymph, lf = vals.get("form.doctor.objective.lymph"), vals.get("form.doctor.objective.lymph_f") or []
    label = _t("Увеличены передние шейные лимфоузлы", "Oldingi boʻyin limfa tugunlari kattalashgan")
    if lymph == "path" and any(x in lf for x in ("cervical", "submandibular")):
        item(label, 1, YES, None if "tender" in lf else _t("болезненность не отмечена — критерий Centor требует болезненных узлов", "ogʻriq belgilanmagan — Centor mezoni ogʻriqli tugunlarni talab qiladi"))
    elif lymph in ("norm", "path"):
        item(label, 0, NO)
    else:
        item(label, None, None)
    ent, ef = vals.get("form.doctor.objective.ent"), vals.get("form.doctor.objective.ent_f") or []
    label = _t("Отёк или налёт на миндалинах", "Bodomsimon bezlar shishi yoki karashi")
    if ent == "path" and any(x in ef for x in ("tonsils_enlarged", "tonsil_plaque")):
        item(label, 1, YES)
    elif ent in ("norm", "path"):
        item(label, 0, NO)
    else:
        item(label, None, None)
    item(_t("Возраст (поправка McIsaac)", "Yosh (McIsaac tuzatmasi)"), 1 if age <= 14 else 0 if age <= 44 else -1, _t(f"{age} лет", f"{age} yosh"))
    return _ranged(out, items, CENTOR_BANDS)


def _span(sc: dict) -> str:
    """Балл для текста правила: «2» или вилка «1–3» (минус — типографский)."""
    f = lambda n: str(n).replace("-", "−")
    return f(sc["min"]) if sc["min"] == sc["max"] else f"{f(sc['min'])}–{f(sc['max'])}"


def facts(vals: dict, pat: dict, region: str = "very_high") -> dict:
    """Результаты шкал как факты для правил: score.findrisc|crb65|centor.min/max (и само значение, если без вилки), score.score2, score.score2.cat, score.score2.need_lipid; score.<шкала>.text — «2» или «1–3» для текста правил."""
    f, s, out = findrisc(vals, pat), score2(vals, pat, region), {}
    if f.get("applicable"):
        out.update({"score.findrisc.min": f["min"], "score.findrisc.max": f["max"], "score.findrisc.text": _span(f)})
        if f["value"] is not None:
            out["score.findrisc"] = f["value"]
    if s.get("value") is not None:
        out["score.score2"] = s["value"]
    if s.get("category"):
        out["score.score2.cat"] = s["category"]
    if "lipid" in (s.get("suggest") or []):
        out["score.score2.need_lipid"] = "yes"
    for sc in (crb65(vals, pat), centor(vals, pat)):
        if sc.get("applicable"):
            out[f"score.{sc['code']}.min"], out[f"score.{sc['code']}.max"], out[f"score.{sc['code']}.text"] = sc["min"], sc["max"], _span(sc)
            if sc["value"] is not None:
                out[f"score.{sc['code']}"] = sc["value"]
    return out
