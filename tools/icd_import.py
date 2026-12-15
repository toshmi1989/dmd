"""Импорт МКБ-10 (XKT-10) из реестра DMED (выгрузка листов в CSV) в описание dict.icd10.

Источник: книга «DMED_MKB10_v8_review_2026-12-15» (лист «DMED_MKB10…» — коды DMED, листы «Синф I…XXII» — коды с
клиническими формулировками и маршрутизацией). Берутся только коды и названия: формулировки (3,9 млн строк — перебор
свойств) и маршрутизация подключаются отдельно (docs/22-icd-registry.md).

Названия в источнике — узбекская кириллица; интерфейс — латиница: переводится по правилам алфавита 1995 г.
Кириллица сохраняется в поле cyr — по ней тоже ищем (врачи пишут и так, и так).
Код со знаком +/* (двойное кодирование ВОЗ: причина/проявление) хранится без знака, знак — в поле dual.

Запуск: python3 tools/icd_import.py <папка csv_export> [descriptions/dict/dict.icd10.json]
"""
import csv
import glob
import json
import os
import re
import sys

csv.field_size_limit(10**9)

LAT_LOOK = dict(zip("ABCEHKMOPTXaceopxy", "АВСЕНКМОРТХасеорху"))     # латинская буква, похожая на кириллическую
CYR_LOOK = {v: k for k, v in LAT_LOOK.items()}
CYR = re.compile(r"[А-Яа-яЁёЎўҚқҒғҲҳ]")
LAT = re.compile(r"[A-Za-z]")
ROMAN = re.compile(r"^[IVXІХ]+$")


def fix_mixed(text: str) -> str:
    """Слово из двух алфавитов («Tерлама», «Оrthopoxvirus», «IХ») — похожие буквы меньшинства заменяются на буквы большинства."""
    def one(m: re.Match) -> str:
        w = m.group(0)
        if not (CYR.search(w) and LAT.search(w)):
            return w
        if ROMAN.match(w):
            return "".join(CYR_LOOK.get(ch, ch) for ch in w)
        cyr, lat = len(CYR.findall(w)), len(LAT.findall(w))
        if cyr >= lat:
            return "".join(LAT_LOOK.get(ch, ch) for ch in w)
        return "".join(CYR_LOOK.get(ch, ch) for ch in w)
    return re.sub(r"[^\W\d_]+", one, text)


MAP = {"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "ё": "yo", "ж": "j", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
       "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "x", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "ʼ",
       "ы": "i", "ь": "", "э": "e", "ю": "yu", "я": "ya", "ў": "oʻ", "қ": "q", "ғ": "gʻ", "ҳ": "h"}
VOWELS = set("аеёиоуэюяўАЕЁИОУЭЮЯЎ")


def latin(text: str) -> str:
    """Узбекская кириллица → латиница (алфавит 1995 г.): е в начале слова и после гласной — ye, ц после гласной — ts, иначе s."""
    out = []
    for i, ch in enumerate(text):
        low = ch.lower()
        prev = text[i - 1] if i else ""
        start = not prev.isalpha()
        if low == "е":
            r = "ye" if start or prev in VOWELS or prev.lower() in "ъь" else "e"
        elif low == "ц":
            r = "ts" if prev in VOWELS else "s"
        elif low in MAP:
            r = MAP[low]
        else:
            out.append(ch)
            continue
        if ch != low and r:                                      # заглавная: всё слово заглавными — SH, иначе Sh
            nxt = text[i + 1] if i + 1 < len(text) else ""
            word_upper = (nxt.isalpha() and nxt.isupper()) or (prev.isalpha() and prev.isupper() and not nxt.isalpha())
            r = r.upper() if word_upper else r[0].upper() + r[1:]
            r = r.replace("ʻ".upper(), "ʻ")
        out.append(r)
    return "".join(out)


def clean(s: str) -> str:
    return re.sub(r"\s+", " ", fix_mixed(s.replace(" ", " "))).strip()


def fragment(cyr: str) -> bool:
    """Название подрубрики — продолжение названия рубрики (как в МКБ: «C15 Қизилўнгач ўсмаси» → «C15.1 …кўкрак қисмининг»)."""
    words = re.findall(r"\w+", cyr)
    return bool(words) and (cyr[:1].islower() or words[-1].lower().endswith(("нинг", "билан")))


def rows(path: str):
    with open(path, encoding="utf-8-sig") as f:
        for r in csv.reader(f):
            if len(r) > 3 and r[1].strip() in ("Синф", "Блок", "Категория", "Субкатегория"):
                yield r[1].strip(), r[2].strip(), clean(r[3])


def parse_code(raw: str) -> tuple[str, str | None]:
    m = re.fullmatch(r"([A-Z]\d\d(?:\.\d{1,2})?)([+*†])?(?:\s*\(\d\))?", raw.strip())
    if not m:
        raise ValueError(f"код не распознан: {raw!r}")
    return m.group(1), m.group(2)


def build(src: str, old: dict) -> dict:
    main = next(p for p in glob.glob(os.path.join(src, "01_*.csv")))
    dmed = set()
    for t, c, _ in rows(main):
        if t in ("Категория", "Субкатегория"):                     # «K35.0 (2)» — код DMED K35.0 с пометкой о переносе в K35.2 (ВОЗ 2010)
            dmed.add(parse_code(c)[0])
    items: dict[str, dict] = {}
    classes, blocks = [], []
    sheets = sorted(glob.glob(os.path.join(src, "*_Синф *.csv")))
    for path in sheets + [main]:                                   # листы классов — новее (обновления ВОЗ до 2019), главный — запасной
        m = re.search(r"Синф ([IVXLC]+)", os.path.basename(path))   # «Синф II (давоми)» без строки класса — класс по имени листа
        cls, blk, cat = (m.group(1) if m else None), None, None
        if cls == "XXII" and not any(x["no"] == "XXII" for x in classes):   # у листа XXII нет строки класса; название — по ВОЗ
            classes.append({"no": "XXII", "range": "U00-U85", "title": {"uz": "XXII SINF - MAXSUS MAQSADLAR UCHUN KODLAR"}, "cyr": "XXII СИНФ - МАХСУС МАҚСАДЛАР УЧУН КОДЛАР"})
        for t, c, title in rows(path):
            if t == "Синф":
                cls = re.search(r"\b([IVXLC]+)\b", latin(fix_mixed(title))).group(1)
                if not any(x["no"] == cls for x in classes):
                    classes.append({"no": cls, "range": c.strip("()"), "title": {"uz": latin(title)}, "cyr": title})
            elif t == "Блок":
                blk = c.strip("()").replace("–", "-")
                if not any(x["range"] == blk for x in blocks):
                    blocks.append({"range": blk, "cls": cls, "title": {"uz": latin(title)}, "cyr": title})
            else:
                if "(" in c:
                    continue
                code, dual = parse_code(c)
                if t == "Категория":
                    cat = code
                if code in items:
                    continue
                it = {"code": code, "title": {"uz": latin(title)}, "cyr": title, "block": blk, "cls": cls}
                if t == "Субкатегория":
                    it["parent"] = cat if cat and code.startswith(cat) else code[:3]
                if dual:
                    it["dual"] = "+" if dual in "+†" else "*"
                if code not in dmed:
                    it["dmed"] = False                               # нет в перечне DMED (обновления ВОЗ после издания DMED)
                items[code] = it
    for it in items.values():
        if it.get("parent") and it["parent"] in items:
            par = items[it["parent"]]
            par["group"] = True                                   # у рубрики есть подрубрики — DMED ждёт уточнённый код
            if fragment(it["cyr"]):                               # «Қизилўнгач кўкрак қисмининг» — без рубрики не читается
                it["full"] = {"uz": f'{par["title"]["uz"]}: {it["title"]["uz"][:1].lower()}{it["title"]["uz"][1:]}'}
    prev = {it["code"]: it for it in old.get("items", [])}
    for code, p in prev.items():                                   # русские названия и отметки прежнего справочника сохраняются
        if code in items:
            if p["title"].get("ru"):
                items[code]["title"]["ru"] = p["title"]["ru"]
            if p.get("amb"):
                items[code]["amb"] = True
        else:
            raise SystemExit(f"код {code} прежнего справочника пропал бы — на него ссылаются визиты и правила")
    order = lambda c: (c[0], int(c[1:3]), float("0." + c[4:]) if "." in c else -1)
    return {
        "code": "dict.icd10",
        "version": old.get("version", 0) + 1,
        "title": {"ru": "МКБ-10 (XKT-10): реестр DMED", "uz": "XKT-10: DMED reyestri"},
        "basis": {"state": "undetermined", "note": (
            "Источник: реестр DMED «DMED_MKB10_v8_review_2026-12-15» (листы «Синф I–XXII» и перечень DMED). Статус источника по его же справке: "
            "рабочая версия, экспертного утверждения нет. Названия — узбекская кириллица источника, переведены в латиницу автоматически "
            "(алфавит 1995 г.; правило е/ye, ц/s/ts) — нужна выборочная вычитка врачом. dmed=false — кода нет в перечне DMED "
            "(обновления ВОЗ после его издания). Русские названия — только у кодов прежнего рабочего подмножества.")},
        "classes": classes,
        "blocks": blocks,
        "items": sorted(items.values(), key=lambda it: order(it["code"])),
    }


if __name__ == "__main__":
    src = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(__file__), "..", "descriptions", "dict", "dict.icd10.json")
    old = json.load(open(out, encoding="utf-8")) if os.path.exists(out) else {}
    d = build(src, old)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=0, separators=(",", ":"))
        f.write("\n")
    print(f"{len(d['items'])} кодов, {len(d['blocks'])} блоков, {len(d['classes'])} классов → {out}")
