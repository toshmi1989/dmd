"""Исполнитель отчётов: показатель = источник + фильтр + разрезы + мера (число или доля). Каждая ячейка раскрывается до списка записей."""
from datetime import date

from dmd.core.errors import DomainError
from dmd.modules.forms import contract as forms
from dmd.modules.visits import contract as visits

SOURCES = {"visits": visits.REPORT_FIELDS}


def _rows(db, source: str, node_ids, since: date, until: date) -> list[dict]:
    if source != "visits":
        raise DomainError("reports.unknown_source", "Источник отчёта неизвестен.")
    return visits.report_rows(db, node_ids, since, until)


def _keep(defn: dict, rows: list[dict]) -> list[dict]:
    f = defn.get("filter")
    return [r for r in rows if not f or forms.evaluate(f, r, None)]


def _key(defn: dict, r: dict) -> list:
    return [r.get(d) if r.get(d) is not None else "—" for d in defn.get("group_by", [])]


def run(db, defn: dict, node_ids, since: date, until: date) -> dict:
    rows = _keep(defn, _rows(db, defn["source"], node_ids, since, until))
    groups: dict[tuple, list[dict]] = {}
    for r in rows:
        groups.setdefault(tuple(_key(defn, r)), []).append(r)
    m = defn["measure"]
    out = []
    for k, g in sorted(groups.items(), key=lambda kv: tuple(str(x) for x in kv[0])):
        n = len(g)
        if m["type"] == "count":
            out.append({"key": list(k), "n": n, "value": n})
        else:
            hit = sum(1 for r in g if forms.evaluate(m["where"], r, None))
            out.append({"key": list(k), "n": n, "hit": hit, "value": round(hit / n, 4) if n else None})
    total = len(rows)
    whole = None if m["type"] == "count" else (round(sum(1 for r in rows if forms.evaluate(m["where"], r, None)) / total, 4) if total else None)
    return {"code": defn["code"], "columns": defn.get("group_by", []), "measure": m["type"], "rows": out, "total": total, "overall": total if m["type"] == "count" else whole}


def drill(db, defn: dict, node_ids, since: date, until: date, key: list) -> list[dict]:
    """Записи, из которых сложена ячейка: проверяемость показателя."""
    rows = _keep(defn, _rows(db, defn["source"], node_ids, since, until))
    want = [str(x) for x in key]
    return [{k: r[k] for k in ("id", "patient_id", "day", "stage", "kind", "signed", "dx", "sex", "age")} for r in rows if [str(x) for x in _key(defn, r)] == want][:500]


def csv_of(result: dict) -> str:
    import csv
    import io
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([*result["columns"], "n", result["measure"]])
    for r in result["rows"]:
        w.writerow([*r["key"], r["n"], r["value"]])
    return buf.getvalue()
