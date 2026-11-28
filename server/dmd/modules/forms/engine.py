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
}


def _bmi(v: dict) -> float | None:
    h, w = v.get("height"), v.get("weight")
    return round(w / (h / 100) ** 2, 1) if h and w else None


CALCS = {"bmi": _bmi}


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
    if left is None and op != "ne":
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


def run(form: dict, answers: dict[str, Any], patient: dict[str, Any] | None = None, role: str | None = None) -> dict:
    """Состояние формы для ответов: какие поля видны, чего не хватает, какой результат и что предложить в план.

    Ответ скрытого поля отбрасывается: зависимый вопрос, который перестал показываться, не влияет на результат.
    role — если задана, незаполненными считаются только поля, которые эта роль задаёт («asks»).
    """
    patient = patient or {}
    visible, values = [], {}
    for f in form["fields"]:
        if "show_if" in f and not evaluate(f["show_if"], values, patient):
            continue
        visible.append(f["code"])
        if f["code"] in answers and answers[f["code"]] not in (None, ""):
            values[f["code"]] = answers[f["code"]]
    missing, invalid = [], []
    for f in form["fields"]:
        code = f["code"]
        if code not in visible or f["type"] in ("section", "note", "calc"):
            continue
        mine = role is None or not f.get("asks") or role in f["asks"]
        needed = f.get("required", f["type"] in ("yesno", "choice")) or ("require_if" in f and evaluate(f["require_if"], values, patient))
        if code not in values:
            if needed and mine:
                missing.append(code)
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
    abnormal = [f["code"] for f in form["fields"] if f["code"] in values and "normal" in f and values[f["code"]] != f["normal"]]
    # Правила результата идут по порядку, срабатывает первое подходящее (так считает Прототип: «положительный», иначе «частично», иначе «отрицательный»).
    results = [r for r in form.get("result", []) if evaluate(r["when"], values, patient)][:1] if not missing and not invalid else []
    return {"form": form["code"], "version": form["version"], "visible": visible, "missing": missing, "invalid": invalid, "abnormal": abnormal,
            "complete": not missing and not invalid,
            "results": [{"level": r["level"], "text": r["text"]} for r in results],
            "suggest": [s for r in results for s in r.get("suggest", [])]}
