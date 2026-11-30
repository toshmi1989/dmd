"""Расчёт штата по нормативам (ТЗ 5.4, Приложение Е). Нормативы — данные справочника dict.staff.norms; здесь только исполнитель видов правил.

Виды правил:
  per_institution   {n}                                   — на учреждение
  per_population    {per, with_attached?, min?, max?, if_population_gt?} — на N человек населения
  fixed             {n, if_population_gt?, if_building?}  — фиксированное число при условии
  per_equipped_room {equipment, max?, per_population?}    — на исправное оборудование (кабинет)
  per_beds          {per, profile?} | {more_than, n, profile?} — на койки
  per_area          {per_m2}                              — на площадь
  per_10000         {rate, min?}                          — доля ставки на 10 000 населения района
  by_doctor_rate    {of: [post…]}                         — по занятой ставке врача (зависимая должность)
  round_the_clock   {rates}                               — круглосуточный пост, уже пересчитанный в ставки
  manual            {}                                    — норматив не числовой («по условиям здания»): вводит руководитель
"""
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal

D = Decimal


def _round(x: Decimal, mode: dict) -> Decimal:
    if mode["mode"] == "threshold":      # поликлиника: меньше 0,33 отбрасывается, от 0,33 — единица
        whole = x.to_integral_value(ROUND_FLOOR)
        return whole + (1 if x - whole >= D(str(mode["threshold"])) else 0)
    step = D(str(mode["step"]))          # больница: шаг 0,25 — к ближайшему
    return (x / step).quantize(D(1), ROUND_HALF_UP) * step


def _raw(rule: dict, p: dict, occupied: dict) -> Decimal | None:
    t = rule["type"]
    pop = D(str(p.get("population", 0)))
    if rule.get("with_attached"):
        pop += D(str(p.get("attached_population", 0)))
    if "if_population_gt" in rule and not pop > rule["if_population_gt"]:
        return D(0)
    if rule.get("if_building") and p.get("rented"):
        return D(0)
    if t == "per_institution" or t == "fixed":
        return D(str(rule["n"]))
    if t == "per_population":
        return pop / D(str(rule["per"]))
    if t == "per_10000":
        return pop / D(10000) * D(str(rule["rate"]))
    if t == "per_equipped_room":
        n = D(str(p.get("equipment", {}).get(rule["equipment"], 0)))
        if n and "per_population" in rule:
            n = min(n, max(D(1), pop / D(str(rule["per_population"]))))
        return n
    if t == "per_beds":
        beds = D(str(p.get("beds", {}).get(rule.get("profile", "total"), 0)))
        if "more_than" in rule:
            return D(str(rule["n"])) if beds > rule["more_than"] else D(0)
        return beds / D(str(rule["per"]))
    if t == "per_area":
        return D(str(p.get("area_m2", 0))) / D(str(rule["per_m2"]))
    if t == "by_doctor_rate":
        return sum((D(str(occupied.get(post, 0))) for post in rule["of"]), D(0))
    if t == "round_the_clock":
        return D(str(rule["rates"]))
    if t == "manual":
        return None
    raise ValueError(f"неизвестный вид правила норматива: {t}")


def calculate(norms: dict, node_type: str, params: dict, occupied: dict | None = None, model: str = "new") -> dict:
    """Предложение штата для узла. occupied — занятые ставки по должностям (для зависимых должностей)."""
    cfg = norms["sets"].get(node_type)
    if not cfg:
        return {"supported": False, "rows": [], "teams": None}
    mode, rows = norms["rounding"][cfg["rounding"]], []
    over = norms.get("model_overrides", {}).get(model, {}).get("posts", {})
    for post in cfg["posts"]:
        post = {**post, **over.get(post["post"], {})}      # переопределения модели: другая норма или «решает руководитель»
        rule = post["rule"]
        raw = _raw(rule, params, occupied or {})
        if raw is None:
            rates = None
        else:
            rates = raw if rule["type"] in ("by_doctor_rate", "round_the_clock") else _round(raw, mode)
            if "min" in rule and (rule["type"] != "per_population" or raw > 0):
                rates = max(rates, D(str(rule["min"])))
            if "max" in rule:
                rates = min(rates, D(str(rule["max"])))
        rows.append({"post": post["post"], "title": post["title"], "role_code": post.get("role"), "rule": rule, "basis": post.get("basis"),
                     "combined_with": post.get("combined_with"), "note": post.get("note"),
                     "raw": None if raw is None else float(round(raw, 3)), "rates": None if rates is None else float(rates)})
    team, teams = norms.get("team"), None
    if team and cfg.get("teams") and model == "new":
        pop = D(str(params.get("population", 0)))
        teams = {"count": int(_round(pop / D(str(team["population"])), mode)), "per_team": team["population"], "tolerance": team["tolerance"]}
    return {"supported": True, "rows": rows, "teams": teams}
