"""Исполнитель условий и форм (ТЗ, принцип 1; формат — Приложение А). Чистые функции: без базы, без сети.

Тот же набор проверочных векторов (descriptions/vectors/conditions.json) обязан проходить исполнитель на клиенте —
так два исполнителя не расходятся (docs/01-stack.md, 2.1).
"""
from typing import Any

OPS = {
    "eq": lambda a, b: a == b, "ne": lambda a, b: a != b,
    "gt": lambda a, b: a is not None and a > b, "gte": lambda a, b: a is not None and a >= b,
    "lt": lambda a, b: a is not None and a < b, "lte": lambda a, b: a is not None and a <= b,
    "in": lambda a, b: a in b,
    "contains": lambda a, b: isinstance(a, list) and b in a,      # «среди выбранных» — для полей с несколькими ответами
    "filled": lambda a, b: (a not in (None, "", [])) == b,         # «поле заполнено» (true) / «не заполнено» (false)
    # «код начинается с»: для списков кодов МКБ (I1 — любая I10–I15) и для одного кода; b — префикс или список префиксов
    "prefix": lambda a, b: any(str(x).startswith(tuple(b) if isinstance(b, list) else str(b)) for x in (a if isinstance(a, list) else [a])),
}


def _bmi(v: dict) -> float | None:
    h, w = v.get("height"), v.get("weight")
    return round(w / (h / 100) ** 2, 1) if h and w else None


CALCS = {"bmi": _bmi}


def formula(src: str, values: dict[str, Any]) -> float | None:
    """Формула расчётного поля: числа, коды полей, + − × ÷, степень ^, скобки. Нет значения или деление на ноль — результата нет.

    Тот же разбор — в клиенте (web/src/lib/forms.ts): расчёт на экране и на сервере обязан совпадать.
    """
    import re
    tokens = re.findall(r"\d+(?:\.\d+)?|[A-Za-z_]\w*|[-+*/^()]", src)
    if "".join(tokens) != re.sub(r"\s+", "", src):
        return None
    pos, bad = [0], [False]

    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def atom() -> float:
        tk = peek()
        pos[0] += 1
        if tk is None:
            bad[0] = True
            return 0.0
        if tk == "(":
            v = total()
            if peek() != ")":
                bad[0] = True
            pos[0] += 1
            return v
        if tk == "-":
            return -atom()
        if tk[0].isdigit():
            return float(tk)
        if tk[0].isalpha() or tk[0] == "_":
            v = values.get(tk)
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                bad[0] = True
                return 0.0
            return float(v)
        bad[0] = True
        return 0.0

    def power() -> float:
        b = atom()
        if peek() == "^":
            pos[0] += 1
            try:
                return b ** power()
            except (OverflowError, ZeroDivisionError):
                bad[0] = True
                return 0.0
        return b

    def product() -> float:
        v = power()
        while peek() in ("*", "/"):
            op = peek()
            pos[0] += 1
            d = power()
            if op == "*":
                v *= d
            elif d == 0:
                bad[0] = True
            else:
                v /= d
        return v

    def total() -> float:
        v = product()
        while peek() in ("+", "-"):
            op = peek()
            pos[0] += 1
            v = v + product() if op == "+" else v - product()
        return v

    out = total()
    return None if bad[0] or pos[0] != len(tokens) else out


def points(field: dict, value: Any) -> float | None:
    """Баллы ответа балльной анкеты (FINDRISC, анкета молочной железы): у выбора — {код: балл}, у числа — полосы [{lt|lte: порог, p: балл}, …, {p: балл}].
    Вариант без балла (например, «не знаю») даёт 0: итог тогда — нижняя граница."""
    pts = field.get("points")
    if pts is None or value is None:
        return None
    if isinstance(pts, dict):
        return sum(pts.get(str(x), 0) for x in value) if isinstance(value, list) else pts.get(str(value), 0)
    for band in pts:
        op = next((k for k in ("lt", "lte") if k in band), None)
        if op is None or OPS[op](value, band[op]):
            return band["p"]
    return None


def calc_fields(form: dict, values: dict[str, Any], patient: dict[str, Any] | None = None) -> dict[str, float]:
    """Значения расчётных полей формы (ИМТ, талия/бёдра, пачка-лет). Округление — как на экране: до сотых, ИМТ — до десятых.
    Поле с «score» — сумма баллов ответов (после остальных расчётных: ИМТ тоже даёт баллы) и баллов по пациенту (возраст)."""
    import math
    out: dict[str, float] = {}
    for f in form["fields"]:
        if f["type"] != "calc" or "score" in f:
            continue
        if f["code"] in CALCS:
            v = CALCS[f["code"]](values)
        else:
            raw = formula(f["formula"], values) if f.get("formula") else None
            v = None if raw is None else math.floor(raw * 100 + 0.5) / 100
        if v is not None:
            out[f["code"]] = v
    for f in form["fields"]:
        if f["type"] != "calc" or "score" not in f:
            continue
        both = {**values, **out}
        total = sum(p for g in form["fields"] if "points" in g and g["code"] in both for p in [points(g, both[g["code"]])] if p is not None)
        for key, bands in (f["score"].get("patient") or {}).items():
            p = points({"points": bands}, (patient or {}).get(key))
            if p is None:
                total = None
                break
            total += p
        if total is not None:
            out[f["code"]] = total
    return out


def evaluate(cond: dict, values: dict[str, Any], patient: dict[str, Any] | None = None) -> bool:
    """Условие: all / any / not / {field|calc|patient: …, <оператор>: значение}. Неотвеченное поле не равно ничему."""
    if "all" in cond:
        return all(evaluate(c, values, patient) for c in cond["all"])
    if "any" in cond:
        return any(evaluate(c, values, patient) for c in cond["any"])
    if "not" in cond:
        return not evaluate(cond["not"], values, patient)
    if "count" in cond:      # «не менее N из»: сколько условий выполнено
        n = sum(1 for c in cond["count"] if evaluate(c, values, patient))
        op = next(k for k in cond if k in OPS)
        return OPS[op](n, cond[op])
    if "field" in cond:
        left = values.get(cond["field"])
    elif "calc" in cond:
        name = cond["calc"]      # уже посчитанное значение берётся как есть; иначе считается по формуле
        left = values[name] if name in values else CALCS[name](values) if name in CALCS else None
    else:
        left = (patient or {}).get(cond["patient"])
    op = next(k for k in cond if k in OPS)
    if left is None and op not in ("ne", "filled"):
        return False
    try:
        return OPS[op](left, cond[op])
    except TypeError:
        return False


def applies(form: dict, patient: dict) -> bool:
    """Положена ли форма пациенту по полу и возрасту (ТЗ 7.1 Б)."""
    a = form.get("applies") or {}
    if "sex" in a and patient.get("sex") != a["sex"]:
        return False
    if "pregnant" in a and bool(patient.get("pregnant")) != a["pregnant"]:
        return False
    age = patient.get("age")
    if "ages" in a:
        return age in a["ages"]
    if age is None:
        return "age_min" not in a and "age_max" not in a
    return a.get("age_min", age) <= age <= a.get("age_max", age)


TEXT_MAX = 4000


def _r2(x: float) -> float:
    import math
    return math.floor(x * 100 + 0.5) / 100


def _date_ok(f: dict, v: Any, today: str, patient: dict) -> bool:
    """Дата: настоящая календарная дата ГГГГ-ММ-ДД, не раньше рождения пациента и в окне past_days/future_days от сегодня."""
    import datetime as dt
    import re
    if not isinstance(v, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        return False
    try:
        d, t = dt.date.fromisoformat(v), dt.date.fromisoformat(today)
    except ValueError:
        return False
    born = patient.get("birth_date")
    if isinstance(born, str) and len(born) >= 10 and v < born[:10]:
        return False
    if "past_days" in f and d < t - dt.timedelta(days=f["past_days"]):
        return False
    return not ("future_days" in f and d > t + dt.timedelta(days=f["future_days"]))


def checks(form: dict, values: dict[str, Any], patient: dict, ok: dict) -> list[dict]:
    """Проверки ввода формы: что сработало. confirm подтверждён, если «перемерил, верно» дан для того же значения формулы."""
    out = []
    for c in form.get("checks", []):
        if "when" in c and not evaluate(c["when"], values, patient):
            continue
        x = formula(c["expr"], values)
        if x is None or not (("min" in c and x < c["min"]) or ("max" in c and x > c["max"])):
            continue
        x = _r2(x)
        item = {"code": c["code"], "level": c["level"], "fields": c["fields"], "text": c["text"], "value": x}
        if c["level"] == "confirm":
            got = ok.get(c["code"])
            item["confirmed"] = isinstance(got, (int, float)) and not isinstance(got, bool) and got == x
        if "fix" in c:
            fv = formula(c["fix"]["expr"], values)
            if fv is not None:
                item["fix"] = {"field": c["fix"]["field"], "value": _r2(fv)}
        out.append(item)
    return out


def run(form: dict, answers: dict[str, Any], patient: dict[str, Any] | None = None, role: str | None = None, context: dict[str, Any] | None = None) -> dict:
    """Состояние формы для ответов: какие поля видны, чего не хватает, какой результат и что предложить в план.

    Ответ скрытого поля отбрасывается: зависимый вопрос, который перестал показываться, не влияет на результат.
    role — если задана, незаполненными считаются только поля, которые эта роль задаёт («asks»).
    context — ответы других форм этого визита по ключам «<код формы>.<поле>»: на них могут ссылаться условия показа и обязательности.
    """
    import datetime as dt
    patient = patient or {}
    visible, values = [], dict(context or {})
    today = values.get("ctx.today") or dt.date.today().isoformat()
    ok = answers.get("_ok") if isinstance(answers.get("_ok"), dict) else {}
    for f in form["fields"]:
        if f.get("retired"):
            continue
        if "show_if" in f and not evaluate(f["show_if"], values, patient):
            continue
        visible.append(f["code"])
        if f["code"] in answers and answers[f["code"]] not in (None, ""):
            values[f["code"]] = answers[f["code"]]
    missing, invalid, pending = [], [], []
    for f in form["fields"]:
        code = f["code"]
        if code not in visible or f["type"] in ("section", "note", "calc"):
            continue
        mine = role is None or not f.get("asks") or role in f["asks"]
        needed = f.get("required", f["type"] in ("yesno", "choice")) or ("require_if" in f and evaluate(f["require_if"], values, patient))
        if code not in values:
            if needed and mine:
                missing.append(code)
            elif needed:
                pending.append(code)      # вопрос другой роли: результат опросника подождёт её ответа
            continue
        v = values[code]
        if f["type"] == "yesno" and v not in ("yes", "no"):
            invalid.append(code)
        elif f["type"] == "choice" and v not in [o["code"] for o in f["options"]]:
            invalid.append(code)
        elif f["type"] == "multi" and (not isinstance(v, list) or any(x not in [o["code"] for o in f["options"]] for x in v)):
            invalid.append(code)
        elif f["type"] == "number" and (not isinstance(v, (int, float)) or isinstance(v, bool) or v < f.get("min", v) or v > f.get("max", v)):
            invalid.append(code)
        elif f["type"] == "date" and not _date_ok(f, v, today, patient):
            invalid.append(code)
        elif f["type"] == "text" and (not isinstance(v, str) or len(v) > f.get("maxlen", TEXT_MAX)):
            invalid.append(code)
    abnormal = [f["code"] for f in form["fields"] if f["code"] in values and "normal" in f and values[f["code"]] != f["normal"]]
    calc = calc_fields(form, values, patient)
    values.update(calc)          # итог балльной анкеты и ИМТ доступны правилам результата как {"calc": код}
    found = checks(form, values, patient, ok)
    for c in found:
        if c["level"] == "block":
            invalid += [x for x in c["fields"] if x not in invalid]
    # Невозможное значение не переспрашивают «перемерили?»: сначала его исправляют.
    found = [c for c in found if c["level"] == "block" or not set(c["fields"]) & set(invalid)]
    unconfirmed = [c["code"] for c in found if c["level"] == "confirm" and not c["confirmed"]]
    # Правила результата идут по порядку, срабатывает первое подходящее (так считает Прототип: «положительный», иначе «частично», иначе «отрицательный»).
    results = [r for r in form.get("result", []) if evaluate(r["when"], values, patient)][:1] if not missing and not invalid and not pending else []
    return {"form": form["code"], "version": form["version"], "visible": visible, "missing": missing, "invalid": invalid, "abnormal": abnormal,
            "calc": calc, "waiting": bool(pending), "checks": found, "unconfirmed": unconfirmed,
            "complete": not missing and not invalid and not unconfirmed,
            "results": [{"level": r["level"], "text": r["text"]} for r in results] or ([{"level": "wait", "text": form["waiting_text"]}] if pending and not missing and not invalid and form.get("waiting_text") else []),
            "suggest": [s for r in results for s in r.get("suggest", [])]}
