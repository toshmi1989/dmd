"""Клинические формулировки реестра DMED: загрузка из descriptions/data/icd10.variants.jsonl.gz и сборщик диагноза.

Врач не листает 3,9 млн строк: выбирает основу («Ўпка сили»), затем признаки. Предлагаются только признаки, которые
встречаются вместе с уже выбранными в реальных строках реестра, — несовместимое (лёгкое и тяжёлое течение сразу)
исчезает само. Сохранить можно только сочетание, которое есть в реестре: итоговый текст — строка реестра (для DMED).
"""
import gzip
import hashlib
import json
import re
from pathlib import Path

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from dmd.core.errors import DomainError

from .models import IcdText, IcdVariant, IcdVariantMeta

FILE = Path("data") / "icd10.variants.jsonl.gz"
PH_LATIN = {"[№]": "[№]", "[ҳафта]": "[hafta]", "[кун]": "[kun]", "[ой]": "[oy]", "[ёш]": "[yosh]", "[ўлчам]": "[oʻlcham]"}
PH = re.compile(r"\[(?:№|ҳафта|кун|ой|ёш|ўлчам)\]")


def load(db: Session, root: Path) -> str | None:
    """Загружает формулировки, если файл изменился (по хэшу). Потоком: строка файла — запись кода, без всего файла в памяти."""
    path = root / FILE
    if not path.exists():
        return None
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    cur = db.get(IcdVariantMeta, "file")
    if cur and cur.value.get("sha256") == digest:
        return None
    db.execute(delete(IcdVariant))
    db.execute(delete(IcdText))
    db.execute(delete(IcdVariantMeta))
    n = 0
    with gzip.open(path, "rt", encoding="utf-8") as f:
        meta = json.loads(f.readline())["meta"]
        strings = json.loads(f.readline())["strings"]
        for i in range(0, len(strings), 5000):
            db.execute(IcdText.__table__.insert(), [{"id": i + k, "cyr": c, "uz": u} for k, (c, u) in enumerate(strings[i:i + 5000])])
        del strings
        batch = []
        for line in f:
            code = re.search(r'"code":\s*"([^"]+)"', line[:60]).group(1)
            batch.append({"code": code, "data": line})
            if len(batch) >= 200:
                db.execute(text("insert into visits.icd_variant (code, data) values (:code, cast(:data as jsonb))"), batch)
                n, batch = n + len(batch), []
        if batch:
            db.execute(text("insert into visits.icd_variant (code, data) values (:code, cast(:data as jsonb))"), batch)
            n += len(batch)
    db.add(IcdVariantMeta(key="file", value={"sha256": digest, **meta}))
    db.flush()
    return f"формулировки МКБ: {meta['rows']} строк, {n} кодов"


def meta(db: Session) -> dict:
    m = db.get(IcdVariantMeta, "file")
    return m.value if m else {}


def _data(db: Session, code: str) -> dict | None:
    return db.scalar(select(IcdVariant.data).where(IcdVariant.code == code))


def _texts(db: Session, ids: set[int]) -> dict[int, IcdText]:
    return {t.id: t for t in db.scalars(select(IcdText).where(IcdText.id.in_(ids)))} if ids else {}


def bases(db: Session, code: str) -> dict:
    """Основы формулировок кода и число строк у каждой; оси — названия групп признаков."""
    d = _data(db, code)
    if not d:
        return {"bases": [], "axes": []}
    count: dict[int, int] = {}
    for b, *_ in d["rows"]:
        count[b] = count.get(b, 0) + 1
    tx = _texts(db, set(count))
    return {"bases": [{"id": b, "uz": tx[b].uz, "cyr": tx[b].cyr, "n": n} for b, n in sorted(count.items(), key=lambda x: -x[1])],
            "axes": [a["uz"] for a in meta(db).get("axes", [])]}


def rows(db: Session, code: str, base: int) -> dict:
    """Строки одной основы: [[признаки…], «?»] + тексты признаков и их оси. Отбор сочетаний — на клиенте (до 40 тыс. строк)."""
    d = _data(db, code) or {"rows": [], "axes": {}}
    out = [[s, q] for b, s, _, q in d["rows"] if b == base]
    ids = {x for s, _ in out for x in s}
    tx = _texts(db, ids | {base})                       # поля ([№], [ҳафта]…) бывают и в основе: «Ҳомиладорлик [№]»
    return {"rows": out, "texts": {i: {"uz": t.uz, "cyr": t.cyr} for i, t in tx.items()},
            "axis": {i: d["axes"].get(str(i)) for i in ids}, "fields": sorted({m for t in tx.values() for m in PH.findall(t.cyr)})}


def _field(ph: str, raw: str) -> str:
    rule = meta_rules().get(ph, "text:20")
    v = (raw or "").strip()
    if rule.startswith("int:"):
        lo, _, hi = rule[4:].partition("-")
        if not v.isdigit() or int(v) < int(lo) or (hi and int(v) > int(hi)):
            raise DomainError("visits.dx_field_bad", "Значение поля формулировки вне допустимого.", field=ph, rule=rule)
    elif not v or len(v) > 20:
        raise DomainError("visits.dx_field_bad", "Значение поля формулировки вне допустимого.", field=ph, rule=rule)
    return v


def meta_rules() -> dict:
    return {"[№]": "int:1-", "[ҳафта]": "int:1-43", "[кун]": "int:0-", "[ой]": "int:0-36", "[ёш]": "int:0-", "[ўлчам]": "text:20"}


def choose(db: Session, code: str, base: int, segs: list[int], values: dict[str, str], suspected: bool) -> dict:
    """Выбранное сочетание → строка реестра (порядок признаков — как в реестре), с подставленными полями и маршрутом строки."""
    d = _data(db, code)
    want = set(segs)
    found = [r for r in (d or {}).get("rows", []) if r[0] == base and set(r[1]) == want and len(r[1]) == len(segs)]
    if not found:
        raise DomainError("visits.dx_variant_unknown", "Такого сочетания нет в реестре формулировок: выберите из предложенных.")
    row = next((r for r in found if bool(r[3]) == suspected), found[0])
    tx = _texts(db, {row[0], *row[1]})
    parts = [tx[row[0]], *[tx[i] for i in row[1]]]
    cyr, uz = ", ".join(t.cyr for t in parts), ", ".join(t.uz for t in parts)
    used = {}
    for ph in sorted(set(PH.findall(cyr))):
        v = _field(ph, values.get(ph, ""))
        used[ph] = v
        cyr, uz = cyr.replace(ph, v), uz.replace(PH_LATIN[ph], v)
    return {"uz": uz, "cyr": cyr, "base": row[0], "segs": row[1], "values": used, "route": row[2]}


def route_hint(db: Session, code: str, suspected: bool, clinical: dict | None) -> dict | None:
    """Подсказка маршрута по реестру DMED — ПРОЕКТ, не утверждён МЗ («эксперт тасдиғи берилмаган»).

    С формулировкой — маршрут её строки. Без неё — по всем строкам кода с тем же «?»: что отмечено во всех строках
    (always) и что лишь в части (sometimes — зависит от формулировки). None — у кода нет строк в реестре."""
    cols = meta(db).get("route_cols", [])
    names = lambda m: [c for i, c in enumerate(cols) if m >> i & 1]      # noqa: E731
    if clinical and "route" in clinical:
        return {"basis": "formulation", "always": names(clinical["route"]), "sometimes": [], "variants": 1, "rows": 1,
                "by_suspicion": False, "approved": False}
    routes = db.scalar(select(IcdVariant.data["routes"]).where(IcdVariant.code == code))
    if not routes:
        return None
    mine = [r for r in routes if bool(r[1]) == suspected] or routes
    every = any_ = mine[0][0]
    for m, _, _ in mine:
        every, any_ = every & m, any_ | m
    return {"basis": "code", "always": names(every), "sometimes": names(any_ & ~every), "variants": len({m for m, _, _ in mine}),
            "rows": sum(n for *_, n in mine), "by_suspicion": {m for m, q, _ in routes if q} != {m for m, q, _ in routes if not q}
            and any(q for _, q, _ in routes), "approved": False}
