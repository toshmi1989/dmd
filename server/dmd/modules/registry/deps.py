"""Реестр зависимостей (ТЗ 6.4): кто на что ссылается. Строится по самим описаниям — ничего не заводится вручную.

Ссылка — (вид, цель): form, field («form.nurse.risk.fdm»), role, dict, card, workplace. По реестру считается влияние правки
(«используется в 3 правилах…») и проверяется, что у каждой ссылки есть цель.
"""
from . import service

Edge = tuple[str, str]
FIELD_REF = ("form.", "scr.")


def _fields_in(node) -> list[str]:
    """Все поля, на которые ссылается условие, как бы глубоко оно ни было вложено."""
    out: list[str] = []
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "field" and isinstance(v, str):
                out.append(v)
            else:
                out += _fields_in(v)
    elif isinstance(node, list):
        for v in node:
            out += _fields_in(v)
    return out


def _field(ref: str) -> list[Edge]:
    """Ссылка вида «form.nurse.risk.fdm» — поле другой формы: цель и поле, и сама форма."""
    if ref.startswith(FIELD_REF) and ref.count(".") >= 2:
        return [("field", ref), ("form", ref.rsplit(".", 1)[0])]
    return []


def edges_of(content: dict) -> list[Edge]:
    code, kind, out = content["code"], service.kind_of(content["code"]), []
    if kind == "form":
        for f in content.get("fields", []):
            src = f.get("from")
            if src and "form" in src:
                out += [("form", src["form"]), ("field", f"{src['form']}.{src['field']}")]
            for k in ("show_if", "require_if"):
                for ref in _fields_in(f.get(k, {})):
                    out += _field(ref)
        for r in content.get("result", []):
            for ref in _fields_in(r.get("when", {})):
                out += _field(ref)
    elif kind == "rule":
        for ref in _fields_in(content.get("when", {})):
            out += _field(ref)
    elif kind == "route":
        out += [("card", c) for c in content.get("cards", {}).values()]
        for t in content.get("transitions", []):
            out += [("role", r) for r in t.get("who", [])]
            for ref in [*t.get("require", []), *[r for b in t.get("branch", []) for r in _fields_in(b.get("when", {}))]]:
                out += _field(ref)
    elif kind == "card":
        out += [("role", content["role"])]
        for s in content.get("steps", []):
            out += [("form", f) for f in s.get("forms", [])]
            if s.get("as_role"):
                out.append(("role", s["as_role"]))
            if s.get("period_dict"):
                out.append(("dict", s["period_dict"]))
    elif kind == "scenario":
        out += [("rule", c) for k in ("fires", "silent") for c in content["expect"].get(k, [])]
        out += [("route", r["route"]) for r in content["expect"].get("route", [])]
    elif kind == "role":
        if content.get("workplace"):
            out.append(("workplace", content["workplace"]))
    return [e for e in dict.fromkeys(out) if e[1] != code]


def exists(overlay: dict[str, dict], edge: Edge) -> bool:
    kind, target = edge
    if kind == "field":
        form, _, field = target.rpartition(".")
        return form in overlay and any(f["code"] == field for f in overlay[form].get("fields", []))
    return target in overlay


def problems(overlay: dict[str, dict], codes: list[str]) -> list[dict]:
    """Ссылки изменяемых описаний, у которых нет цели: публикацию они блокируют."""
    out = []
    for code in codes:
        for edge in edges_of(overlay[code]):
            if not exists(overlay, edge):
                out.append({"code": code, "kind": edge[0], "target": edge[1]})
    return out


def dependents(overlay: dict[str, dict], target: str) -> list[dict]:
    """Кто ссылается на описание (по коду) или на его поле (по «форма.поле»)."""
    out = []
    for code, content in overlay.items():
        for kind, t in edges_of(content):
            if t == target or (kind == "field" and t.startswith(target + ".")):
                out.append({"code": code, "kind": service.kind_of(code), "via": t})
    return sorted(out, key=lambda x: (x["kind"], x["code"], x["via"]))
