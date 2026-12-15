"""Клинические формулировки реестра DMED (листы «Синф I…XXII», 3,9 млн строк) → descriptions/data/icd10.variants.jsonl.gz.

Формулировка = основа + признаки через запятую: «Ўпка сили, чап ўпка юқори бўлаги, МБТ(+), …». Разложение проверяется:
собранная обратно строка обязана совпасть с исходной (иначе сценарий останавливается). Список 3,9 млн строк врачу не
показывается: сборщик предлагает признаки, которые встречаются вместе в реальных строках, — несовместимые сочетания
исчезают сами, а итоговый текст всегда — строка реестра. Маршрут строки (колонки F–X) хранится битами для фазы 3.

Формат (по строке JSON на запись, чтобы загрузка на сервере шла потоком, без 130 МБ в памяти):
  {"meta": {...}}
  {"strings": [[кириллица, латиница], …]}        — общий словарь текстов (основы и признаки)
  {"code": "A15.0", "axes": {id: № оси}, "rows": [[основа, [признаки…], маршрут, 1 если «?»], …]}

Запуск: python3 tools/icd_variants.py <папка csv_export>
"""
import csv
import glob
import gzip
import hashlib
import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(__file__))
from icd_import import clean, latin  # noqa: E402

csv.field_size_limit(10**9)
AXES = [  # оси листа «Ўқлар луғати» — названия по-узбекски латиницей (вручную, не транслитом)
    ("Шакл / тур", "Shakl / tur"), ("Томон", "Tomon"), ("Локализация / бошқа белги", "Joylashuv / boshqa belgi"),
    ("Давр / фаза / босқич", "Davr / faza / bosqich"), ("Оғирлик / даража", "Ogʻirlik / daraja"), ("Кечиши", "Kechishi"),
    ("Ҳолат (статус)", "Holat (status)"), ("Тарқалганлик / сони", "Tarqalganlik / soni"), ("Этиология", "Etiologiya"),
    ("TNM", "TNM"), ("Генетика / гистология / қўзғатувчи", "Genetika / gistologiya / qoʻzgʻatuvchi"),
    ("Асорат (код таркибига кирувчи)", "Asorat (kod tarkibiga kiruvchi)")]
AXIS_NO = {cyr: i for i, (cyr, _) in enumerate(AXES)}
ROUTE_COLS = [  # колонки F–X листов классов, по порядку битов
    "103", "dx_family", "dx_district", "dx_region", "tx_family", "tx_district", "tx_region", "er_therapy", "er_surgery",
    "plan_therapy", "plan_surgery", "inst_district", "inst_region", "inst_university", "inst_center",
    "follow_family", "follow_district", "follow_region", "follow_center"]


def split(t: str) -> list[str]:
    """По «, » вне скобок: «(1,0-1,5 sm2)» и «[ривожланиш нуқсонлари], …» не режутся."""
    out, depth, cur, i = [], 0, "", 0
    while i < len(t):
        ch = t[i]
        depth += ch in "([" and 1 or 0
        depth -= (ch in ")]" and depth > 0) and 1 or 0
        if depth == 0 and t.startswith(", ", i):
            out.append(cur.strip())
            cur, i = "", i + 2
            continue
        cur, i = cur + ch, i + 1
    return out + [cur.strip()]


def main(src: str, out: str) -> None:
    bases, axis_of, glob_axis = defaultdict(set), {}, defaultdict(Counter)
    with open(os.path.join(src, "28_Ўқлар луғати.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            c, v, a = r["ХКТ-10 коди"].strip(), clean(r["Ўқ қиймати"]), r["Ўқ"].strip()
            bases[c].add(clean(r["База ташхис"]))
            if a in AXIS_NO:
                axis_of[(c, v)] = AXIS_NO[a]
                glob_axis[v][AXIS_NO[a]] += 1
    ids: dict[str, int] = {}
    strings: list[str] = []

    def sid(s: str) -> int:
        if s not in ids:
            ids[s] = len(strings)
            strings.append(s)
        return ids[s]

    codes: dict[str, dict] = {}
    rows_total = 0
    for path in sorted(glob.glob(os.path.join(src, "*_Синф *.csv"))):
        code = None
        with open(path, encoding="utf-8-sig") as f:
            for r in csv.reader(f):
                if len(r) < 5:
                    continue
                kind = r[1].strip()
                if kind in ("Категория", "Субкатегория"):
                    code = re.sub(r"[+*†]|\s.*", "", r[2].strip())
                    continue
                if kind or not r[4].strip():
                    continue
                raw = clean(r[4])
                sus = raw.endswith("?")
                body = raw.rstrip(".?").strip()
                b = next((x for x in sorted(bases.get(code, ()), key=len, reverse=True) if body == x or body.startswith(x + ", ")), None)
                segs = ([b] + (split(body[len(b):].lstrip(", ")) if body != b else [])) if b else split(body)
                if ", ".join(segs) + ("?" if sus else ".") != raw.rstrip(".") + ("" if sus else "."):
                    raise SystemExit(f"{code}: разложение не сходится: {raw!r}")
                route = sum(1 << (i - 5) for i in range(5, 24) if i < len(r) and r[i].strip())
                rec = codes.setdefault(code, {"code": code, "axes": {}, "rows": []})
                for s in segs[1:]:
                    no = axis_of.get((code, s))
                    if no is None and glob_axis.get(s):
                        no = glob_axis[s].most_common(1)[0][0]
                    if no is not None:
                        rec["axes"][sid(s)] = no
                rec["rows"].append([sid(segs[0]), [sid(s) for s in segs[1:]], route, int(sus)])
                rows_total += 1
    for rec in codes.values():                       # сводка маршрутов кода: [биты, «?», строк] — подсказка без чтения всех строк
        rec["routes"] = [[m, q, n] for (m, q), n in Counter((r[2], r[3]) for r in rec["rows"]).most_common()]
    meta = {"source": "DMED_MKB10_v8_review_2026-12-15", "rows": rows_total, "codes": len(codes), "strings": len(strings),
            "axes": [{"cyr": c, "uz": u} for c, u in AXES], "route_cols": ROUTE_COLS,
            "placeholders": {"[№]": "int:1-", "[ҳафта]": "int:1-43", "[кун]": "int:0-", "[ой]": "int:0-36", "[ёш]": "int:0-", "[ўлчам]": "text:20"}}
    with gzip.open(out, "wt", encoding="utf-8", compresslevel=9) as f:
        f.write(json.dumps({"meta": meta}, ensure_ascii=False) + "\n")
        f.write(json.dumps({"strings": [[s, latin(s)] for s in strings]}, ensure_ascii=False, separators=(",", ":")) + "\n")
        for code in sorted(codes):
            f.write(json.dumps(codes[code], ensure_ascii=False, separators=(",", ":")) + "\n")
    h = hashlib.sha256(open(out, "rb").read()).hexdigest()[:12]
    print(f"{rows_total} формулировок, {len(codes)} кодов, {len(strings)} текстов → {out} ({os.path.getsize(out) / 1e6:.1f} МБ, {h})")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(__file__), "..", "descriptions", "data", "icd10.variants.jsonl.gz"))
