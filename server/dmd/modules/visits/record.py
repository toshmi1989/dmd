"""Запись визита так, как её пишет врач: фразы вместо «Поле: значение».

Чистые функции над снимком формы (описание + ответы), поэтому текст подписанной карты не зависит от последующих правок форм.
Для известных форм — свои правила (жалобы, ЖВП, объективный статус, эпиданамнез, тревожные признаки); любая другая форма —
общим правилом: строка на раздел формы, «признак — значение» через точку с запятой.
"""
import re

YESNO = {"yes": {"ru": "да", "uz": "ha"}, "no": {"ru": "нет", "uz": "yoʻq"}}

W = {
    "ru": {"none": "Жалоб нет.", "epid_ok": "Эпидемиологический анамнез не отягощён.", "denies": "остальное отрицает",
           "flags_ok": "Тревожных признаков нет.", "flags": "Тревожные признаки", "not_rated": "не оценено", "bp": "АД",
           "until": "до {}", "above": "выше", "rest_no": "на остальные вопросы — нет", "all_no": "на все вопросы — нет"},
    "uz": {"none": "Shikoyat yoʻq.", "epid_ok": "Epidemiologik anamnez ogʻirlashmagan.", "denies": "qolganini inkor etadi",
           "flags_ok": "Xavfli belgilar yoʻq.", "flags": "Xavfli belgilar", "not_rated": "baholanmagan", "bp": "AB",
           "until": "{} gacha", "above": "yuqori", "rest_no": "qolgan savollarga — yoʻq", "all_no": "barcha savollarga — yoʻq"},
}

# Описатели жалобы: одинаковые коды у всех жалоб, поэтому формулировки — здесь, а не в подписях вариантов.
DESCR = {
    "int": {"mild": {"ru": "слабой интенсивности", "uz": "kuchsiz"}, "moderate": {"ru": "умеренной интенсивности", "uz": "oʻrtacha kuchli"},
            "severe": {"ru": "выраженной интенсивности", "uz": "kuchli"}},
    "dur": {"d1_3": {"ru": "в течение 1–3 дней", "uz": "1–3 kundan beri"}, "d4_7": {"ru": "в течение 4–7 дней", "uz": "4–7 kundan beri"},
            "w1_4": {"ru": "в течение 1–4 недель", "uz": "1–4 haftadan beri"}, "m1_6": {"ru": "в течение 1–6 месяцев", "uz": "1–6 oydan beri"},
            "m6plus": {"ru": "более 6 месяцев", "uz": "6 oydan ortiq"}},
    "onset": {"sudden": {"ru": "началось внезапно", "uz": "toʻsatdan boshlangan"}, "gradual": {"ru": "началось постепенно", "uz": "asta-sekin boshlangan"}},
    "dyn": {"worse": {"ru": "с нарастанием", "uz": "kuchayib bormoqda"}, "same": {"ru": "без динамики", "uz": "oʻzgarishsiz"},
            "better": {"ru": "с положительной динамикой", "uz": "kamayib bormoqda"}},
}
SKIP = ("none", "unrelated", "no")

# Почему не назначен второй препарат рекомендованной комбинации — выбор одной кнопкой, в записи карты одной фразой.
SKIP_WHY = {
    "step": {"ru": "поэтапный старт — сначала один препарат", "uz": "bosqichma-bosqich boshlash — avval bitta dori"},
    "frail": {"ru": "пожилой или ослабленный пациент, риск гипотонии", "uz": "keksa yoki holsiz bemor, gipotoniya xavfi"},
    "intol": {"ru": "ранее не переносил", "uz": "ilgari koʻtara olmagan"},
    "stock": {"ru": "нет в аптеке", "uz": "dorixonada yoʻq"},
    "refuse": {"ru": "пациент отказался", "uz": "bemor rozi emas"},
}


def skip_text(skip: dict, lang: str) -> str:
    who = ", ".join(skip.get("names") or skip.get("codes", []))
    head = {"ru": "не назначен(ы) {}", "uz": "{} tayinlanmadi"}[lang].format(who)
    return f"{head}: {_pick(SKIP_WHY.get(skip.get('why'), {}), lang)}"          # «иррадиации нет», «не связана» — в тексте не пишут


def _pick(t, lang: str) -> str:
    return (t or {}).get(lang) or (t or {}).get("ru") or (t or {}).get("uz") or ""


def lc(s: str) -> str:
    """Первая буква строчная, кроме аббревиатур (АД, ЛОР, SpO₂)."""
    word = s.split(" ")[0] if s else ""
    return s[:1].lower() + s[1:] if s and not any(ch.isupper() or ch.isdigit() for ch in word[1:]) else s


def cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def _label(fd: dict, lang: str) -> str:
    return re.sub(r"\s*\([^)]*\)\s*$", "", _pick(fd.get("label"), lang))   # «Комментарий (необязательно)» → «Комментарий»


def _num(v) -> str:
    return (f"{v:g}" if isinstance(v, float) else str(v)).replace(".", ",")


# Единицы-слова в описаниях форм записаны латиницей; в тексте карты — на языке записи. Символы (mm Hg, cm, %) не переводятся.
UNIT_WORDS = {"years": {"ru": "лет", "uz": "yil"}, "min/week": {"ru": "мин/нед.", "uz": "daq/hafta"}, "ud/min": {"ru": "уд/мин", "uz": "zarba/daq"}}


def unit(fd: dict, lang: str) -> str:
    u = fd.get("unit") or ""
    return _pick(UNIT_WORDS[u], lang) if u in UNIT_WORDS else u


def value(fd: dict, val, lang: str) -> str:
    opts = {o["code"]: o["label"] for o in fd.get("options", [])}
    if fd["type"] == "yesno":
        return _pick(YESNO.get(val, {"ru": str(val)}), lang)
    if isinstance(val, list):
        return ", ".join(lc(_pick(opts[x], lang)) if x in opts else str(x) for x in val)
    if val in opts:
        return lc(_pick(opts[val], lang))
    if fd["type"] == "date" and isinstance(val, str) and re.match(r"\d{4}-\d{2}-\d{2}$", val):
        return ".".join(reversed(val.split("-")))
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return f"{_num(val)} {unit(fd, lang)}" if fd.get("unit") else _num(val)
    return str(val)


def _sentence(parts: list[str]) -> str:
    s = "; ".join(p for p in parts if p)
    return cap(s).rstrip(".") + "." if s else ""


# ───────────── общее правило ─────────────
TAIL = ("_side", "_zone", "_pt")            # «где», «отделы», «точка выслушивания» дописываются к предыдущему признаку


def generic(form: dict, answers: dict, calc: dict, lang: str) -> list[str]:
    """Строка на раздел формы: «Раздел: признак — значение; …». Пустые разделы не пишутся.
    Опросники: при трёх и более ответах «нет» они не перечисляются — «на остальные вопросы — нет»."""
    groups: list[tuple[str, list]] = [("", [])]
    NO = "\x00"
    last_code = None
    for fd in form["fields"]:
        if fd["type"] == "section":
            groups.append((_label(fd, lang), []))
            continue
        v = calc.get(fd["code"]) if fd["type"] == "calc" else answers.get(fd["code"])
        if v in (None, "", []):
            continue
        items = groups[-1][1]
        if fd["code"].endswith(TAIL) and items and last_code and answers.get(last_code) not in ("no", ["no"]):
            t = value(fd, v, lang)
            items[-1] = items[-1][:-1] + f", {t})" if items[-1].endswith(")") else items[-1] + f" ({t})"
            continue
        if fd["code"].endswith(TAIL):
            continue
        last_code = fd["code"]
        items.append((NO if v in ("no", ["no"]) else "") + f"{lc(_label(fd, lang))} — {value(fd, v, lang)}")
    out = []
    for title, items in groups:
        nos = [x for x in items if x.startswith(NO)]
        if len(nos) >= 3:
            items = [x for x in items if not x.startswith(NO)]
            items.append(W[lang]["rest_no"] if items else W[lang]["all_no"])
        items = [x.lstrip(NO) for x in items]
        if items:
            body = "; ".join(items)
            out.append(f"{title}: {body}." if title else cap(body) + ".")
    return out


# ───────────── жалобы ─────────────
def complaints(form: dict, answers: dict, lang: str) -> list[str]:
    if answers.get("none") == "yes":
        return [W[lang]["none"]]
    out = []
    for fd in form["fields"]:
        c = fd["code"]
        if fd["type"] != "yesno" or c == "none" or answers.get(c) != "yes":
            continue
        head, extra, descr = _pick(fd["label"], lang), [], {}
        for sub in [x for x in form["fields"] if x["code"].startswith(c + "_") and x["code"] in answers]:
            suf, v = sub["code"][len(c) + 1:], answers[sub["code"]]
            if suf in DESCR:
                descr[suf] = _pick(DESCR[suf].get(v), lang)
            elif suf == "temp":
                t = value(sub, v, lang)
                head += " " + (t if W[lang]["above"] in t else W[lang]["until"].format(t))
            elif suf == "cough_t":
                head += " " + value(sub, v, lang)
            elif suf == "sput":
                head += f" ({value(sub, v, lang)})"
            elif v not in SKIP:
                t = value(sub, v, lang)
                extra.append(f"{lc(_label(sub, lang))} — {t}" if suf.endswith(("loc", "len")) else t)
        head += (f" ({', '.join(extra)})" if extra else "") + (f" {descr['int']}" if descr.get("int") else "")
        parts = [head] + [descr[k] for k in ("dur", "onset", "dyn") if descr.get(k)]
        out.append(", ".join(parts))
    return [_sentence([out[0]] + [lc(x) for x in out[1:]])] if out else []


# ───────────── измерения ─────────────
def measures(form: dict, answers: dict, calc: dict, lang: str) -> list[str]:
    """ЖВП и антропометрия одной строкой: «АД 140/90 mm Hg, пульс 78 /min, t 36,6 °C (подмышечно), …»."""
    parts, by = [], {fd["code"]: fd for fd in form["fields"]}
    for fd in form["fields"]:
        c = fd["code"]
        v = calc.get(c) if fd["type"] == "calc" else answers.get(c)
        if v in (None, "") or c in ("dia", "tmeth"):
            continue
        if c == "sys":
            dia = answers.get("dia")
            parts.append(f"{W[lang]['bp']} {_num(v)}/{_num(dia)} {unit(fd, lang)}".rstrip() if dia is not None else f"{_label(fd, lang)} {value(fd, v, lang)}")
            continue
        t = f"{lc(_label(fd, lang))} {value(fd, v, lang)}"
        if c == "temp" and answers.get("tmeth") and "tmeth" in by:
            t += f" ({value(by['tmeth'], answers['tmeth'], lang)})"
        parts.append(t)
    if not parts:
        return []
    return [cap(", ".join(parts)) + "."]


# ───────────── объективный статус ─────────────
def objective(form: dict, answers: dict, lang: str) -> list[str]:
    """Общий осмотр — фразой; системы без патологии — одним перечнем; изменённые — каждая своей строкой с находками."""
    by = {fd["code"]: fd for fd in form["fields"]}
    general = [f"{lc(_label(by[c], lang))} {value(by[c], answers[c], lang)}" for c in ("state", "cons", "body") if c in by and c in answers]
    out = [cap(", ".join(general)) + "."] if general else []
    status: dict[str, list[str]] = {}
    for fd in form["fields"]:
        c = fd["code"]
        if fd["type"] != "choice" or c in ("state", "cons", "body") or c not in answers:
            continue
        v = answers[c]
        if v == "path":
            found = [value(by[c + "_f"], answers[c + "_f"], lang)] if c + "_f" in by and answers.get(c + "_f") else []
            if answers.get(c + "_note"):
                found.append(str(answers[c + "_note"]))
            out.append(f"{_label(fd, lang)}: {', '.join(found) or value(fd, v, lang)}.")
        else:
            status.setdefault(value(fd, v, lang), []).append(lc(_label(fd, lang)))
    for st, systems in status.items():
        out.append(f"{cap(st)}: {', '.join(systems)}.")
    return out


# ───────────── эпиданамнез и тревожные признаки ─────────────
def epid(form: dict, answers: dict, lang: str) -> list[str]:
    pos = [fd for fd in form["fields"] if fd["code"] in answers and answers[fd["code"]] not in ("no", "") and fd["type"] != "section"]
    if not pos:
        return [W[lang]["epid_ok"]] if answers else []
    items = [f"{lc(_label(fd, lang))} — {value(fd, answers[fd['code']], lang)}" for fd in pos]
    if any(answers.get(fd["code"]) == "no" for fd in form["fields"]):
        items.append(W[lang]["denies"])
    return [_sentence(items)]


def triage(form: dict, answers: dict, calc: dict, lang: str) -> list[str]:
    flags = [fd for fd in form["fields"] if fd["code"].startswith("rf_") and fd["code"] in answers]
    yes = [lc(_label(fd, lang)) for fd in flags if answers[fd["code"]] == "yes"]
    na = [lc(_label(fd, lang)) for fd in flags if answers[fd["code"]] == "na"]
    out = []
    if yes:
        out.append(f"{W[lang]['flags']}: {', '.join(yes)}.")
    elif flags:
        out.append(W[lang]["flags_ok"])
    if na:
        out.append(f"{cap(W[lang]['not_rated'])}: {', '.join(na)}.")
    rest = {**form, "fields": [fd for fd in form["fields"] if not fd["code"].startswith("rf_") and fd["code"] != "sec_flags"]}
    return out + generic(rest, answers, calc, lang)


# ───────────── физикальное обследование ─────────────
NEG = {"resp_ra": {"ru": "хрипов нет", "uz": "xirillash yoʻq"}, "cv_mu": {"ru": "шумов нет", "uz": "shovqin yoʻq"},
       "cv_ac": {"ru": "акцента II тона нет", "uz": "II ton aksenti yoʻq"}, "gi_pain": {"ru": "безболезненный", "uz": "ogʻriqsiz"},
       "gi_sym": {"ru": "симптомы раздражения брюшины отрицательные", "uz": "qorin parda taʼsirlanish belgilari manfiy"}}
ONE = {"cv_mu": {"ru": "шум", "uz": "shovqin"}}


def _zones(fd: dict, v: list, lang: str) -> str:
    z = [value(fd, [x], lang) for x in v]
    if lang == "ru":
        return "в " + ", ".join(re.sub(r"ие$", "их", x) for x in z) + " отделах"
    return ", ".join(z) + " boʻlimlarda"


def physical(form: dict, answers: dict, lang: str) -> list[str]:
    """Строка на раздел: «Лёгкие: дыхание везикулярное, хрипы влажные мелкопузырчатые справа в нижних отделах.»"""
    out, title, items, last = [], "", [], None
    flush = lambda: out.append(f"{title}: {', '.join(items)}." if title else cap(", ".join(items)) + ".") if items else None
    for fd in form["fields"]:
        c, v = fd["code"], answers.get(fd["code"])
        if fd["type"] == "section":
            flush()
            title, items, last = _label(fd, lang), [], None
            continue
        if v in (None, "", []):
            continue
        neg = v in ("no", ["no"])
        if c.endswith(TAIL):
            if items and last and not last[1]:
                items[-1] += " " + (_zones(fd, v, lang) if c.endswith("_zone") else value(fd, v, lang))
            continue
        last = (c, neg)
        if neg and c in NEG:
            items.append(_pick(NEG[c], lang))
            continue
        label = _pick(ONE[c], lang) if c in ONE and isinstance(v, list) and len(v) == 1 else lc(_label(fd, lang))
        items.append(f"{label} {value(fd, v, lang)}")
    flush()
    return out


# Порядок разделов записи — как пишет врач: жалобы → анамнезы → объективно (ЖВП, осмотр, физикально) → скрининги → итог.
# Порядок карточек визита (сначала медсестра) для записи не годится: жалобы оказывались в середине листа.
DOCTOR_ORDER = ["form.patient.application", "form.nurse.purpose", "form.doctor.complaints", "form.doctor.morbi", "form.doctor.vitae", "form.nurse.risk",
                "form.doctor.epid", "form.nurse.triage", "form.nurse.emergency", "form.nurse.vitals", "form.nurse.anthropometry", "form.nurse.glucose",
                "form.doctor.objective", "form.doctor.physical", "scr.", "form.specialist.visit", "form.fd.", "form.nurse.routing", "form.doctor.outcome"]


def doctor_rank(code: str) -> int:
    """Место формы в записи; неизвестная форма — перед итогом приёма (её место в карточках сохраняется сортировкой)."""
    for i, c in enumerate(DOCTOR_ORDER):
        if code == c or (c.endswith(".") and code.startswith(c)):
            return i
    return len(DOCTOR_ORDER) - 2


RECHECKED = {"ru": "Перемерено и подтверждено", "uz": "Qayta oʻlchandi va tasdiqlandi"}


def rechecked(form: dict, answers: dict, calc: dict, lang: str) -> list[str]:
    """Необычные значения, которые медсестра/врач перемерили и подтвердили (проверки правдоподобия формы)."""
    ok = answers.get("_ok") if isinstance(answers.get("_ok"), dict) else {}
    by, seen, parts = {fd["code"]: fd for fd in form["fields"]}, set(), []
    for c in form.get("checks", []):
        if c["code"] not in ok:
            continue
        for f in c["fields"]:
            v = calc.get(f) if f in calc else answers.get(f)
            if f in seen or f not in by or v in (None, ""):
                continue
            seen.add(f)
            parts.append(f"{lc(_label(by[f], lang))} {value(by[f], v, lang)}")
    return [f"{RECHECKED[lang]}: {', '.join(parts)}."] if parts else []


def form_lines(code: str, form: dict, answers: dict, calc: dict, lang: str) -> list[str]:
    calc = calc or {}
    return _form_lines(code, form, answers, calc, lang) + rechecked(form, answers, calc, lang)


def _form_lines(code: str, form: dict, answers: dict, calc: dict, lang: str) -> list[str]:
    if code == "form.doctor.complaints":
        return complaints(form, answers, lang)
    if code in ("form.nurse.vitals", "form.nurse.anthropometry"):
        return measures(form, answers, calc, lang)
    if code == "form.doctor.physical":
        return physical(form, answers, lang)
    if code == "form.doctor.objective":
        return objective(form, answers, lang)
    if code == "form.doctor.vitae" and answers.get("mode") == "same":
        return [cap(value(next(fd for fd in form["fields"] if fd["code"] == "mode"), "same", lang)) + "."]
    if code == "form.doctor.vitae":
        return generic({**form, "fields": [fd for fd in form["fields"] if fd["code"] != "mode"]}, answers, calc, lang)
    if code == "form.doctor.epid":
        return epid(form, answers, lang)
    if code == "form.nurse.triage":
        return triage(form, answers, calc, lang)
    return generic(form, answers, calc, lang)


# Тип обращения в записи визита: острое / хроническое (диспансерное наблюдение, контроль) / профилактика.
TRACK_TITLE = {"ru": "Тип обращения", "uz": "Murojaat turi"}
TRACK_NAME = {"acute": {"ru": "острое заболевание", "uz": "oʻtkir kasallik"},
              "chronic": {"ru": "хроническое заболевание — наблюдение", "uz": "surunkali kasallik — kuzatuv"},
              "prevent": {"ru": "профилактика", "uz": "profilaktika"}}


def repeat_text(carried_from: str, lang: str) -> str:
    """Строка записи: ответы взяты из прошлой карты и подтверждены врачом на этом приёме."""
    d = carried_from[:10]
    d = f"{d[8:10]}.{d[5:7]}.{d[0:4]}"
    return {"ru": f"по данным визита от {d}, сверено и подтверждено на приёме", "uz": f"{d} dagi tashrif maʼlumotlari asosida, qabulda tekshirildi va tasdiqlandi"}[lang]
