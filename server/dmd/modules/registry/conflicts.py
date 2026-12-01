"""Конфликты правил (ТЗ 6.2.4): одно правило предлагает назначение, другое его не рекомендует («avoid»), и условия могут выполниться одновременно.
Условия раскрываются в дизъюнкции конъюнкций листьев; совместность проверяется по каждому полю отдельно (равно/не равно/границы/набор). Это осторожная проверка:
«нельзя доказать несовместность» считается возможным конфликтом — его подтверждают явно (allow_conflict_with)."""
import itertools

LIMIT = 256
INV = {"eq": "ne", "ne": "eq", "gt": "lte", "gte": "lt", "lt": "gte", "lte": "gt"}


def dnf(cond: dict, neg: bool = False) -> list[list[tuple]]:
    if "all" in cond or "any" in cond:
        kind = "all" if "all" in cond else "any"
        kids = cond[kind]
        conj = (kind == "all") != neg
        parts = [dnf(k, neg) for k in kids]
        if conj:
            out = [sum(c, []) for c in itertools.islice(itertools.product(*parts), LIMIT)]
            return out or [[]]
        return [t for p in parts for t in p][:LIMIT]
    if "not" in cond:
        return dnf(cond["not"], not neg)
    if "count" in cond:
        return [[]]                          # «не менее N из» не раскрываем: считаем, что выполнимо
    src = next(k for k in ("field", "calc", "patient") if k in cond)
    op = next(k for k in cond if k not in (src,))
    key, val = (src, cond[src]), cond[op]
    if neg:
        if op in INV:
            return [[(key, INV[op], val)]]
        return [[]]                          # отрицание in/contains/filled — не раскрываем
    return [[(key, op, val)]]


def _num(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def consistent(leaves: list[tuple]) -> bool:
    by: dict = {}
    for key, op, val in leaves:
        by.setdefault(key, []).append((op, val))
    for cs in by.values():
        eqs = [v for o, v in cs if o == "eq"]
        if len({str(v) for v in eqs}) > 1:
            return False
        nes = {str(v) for o, v in cs if o == "ne"}
        if eqs and str(eqs[0]) in nes:
            return False
        lo = max([n for o, v in cs if o in ("gt", "gte") and (n := _num(v)) is not None], default=None)
        hi = min([n for o, v in cs if o in ("lt", "lte") and (n := _num(v)) is not None], default=None)
        if lo is not None and hi is not None and lo >= hi and not (lo == hi and all(o in ("gte", "lte") for o, v in cs if o in ("gt", "gte", "lt", "lte"))):
            return False
        if eqs and _num(eqs[0]) is not None:
            n = _num(eqs[0])
            if (lo is not None and n < lo) or (hi is not None and n > hi):
                return False
        for o, v in cs:
            if o == "in" and eqs and eqs[0] not in v:
                return False
    return True


def both_possible(a: dict, b: dict) -> bool:
    return any(consistent(x + y) for x in dnf(a) for y in dnf(b))


def _items(rule: dict, action: str) -> set[tuple[str, str]]:
    # у препарата значение — объект {code, dose, …}: в сравнении участвует только МНН
    return {(k, v["code"] if isinstance(v, dict) else v) for act in rule.get("then", []) for s in act.get(action, []) if isinstance(s, dict) for k, v in s.items()}


def find(rules: dict[str, dict], only: set[str] | None = None) -> list[dict]:
    """Все пары «предлагает × не рекомендует» с совместимыми условиями; only — пары, где участвует одно из этих правил."""
    sug = {c: _items(r, "suggest") for c, r in rules.items()}
    avo = {c: _items(r, "avoid") for c, r in rules.items()}
    out = []
    for a, sa in sug.items():
        for b, vb in avo.items():
            common = sa & vb
            if a == b or not common or (only is not None and a not in only and b not in only):
                continue
            if both_possible(rules[a]["when"], rules[b]["when"]):
                ack = b in rules[a].get("allow_conflict_with", []) or a in rules[b].get("allow_conflict_with", [])
                out.append({"suggests": a, "avoids": b, "items": sorted(f"{k}:{v}" for k, v in common), "acknowledged": ack})
    return out
