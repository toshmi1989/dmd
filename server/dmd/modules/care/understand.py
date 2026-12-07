"""Понимание ответа пациента в дистанционном опросе (ТЗ 7.3, шаг 4): текст (набранный или распознанный из голоса) → код ответа поля.

Жёсткий сценарий без свободного диалога: да / нет / не знаю, число, вариант из списка. Чистые функции, без сети.
Возвращает (значение, уверенность 0–1). Значение None при уверенности ниже порога — вопрос повторяется, затем остаётся медсестре.
Узбекский — латиница и кириллица, русский; апострофы приводятся к одному виду (oʻ, o', o’, ў).
"""
import re

THRESHOLD = 0.6
UNKNOWN = "__unknown__"         # «не знаю»: ответ не подставляется, вопрос уходит медсестре без повтора

CYR = {"а": "a", "б": "b", "в": "v", "г": "g", "ғ": "gʻ", "д": "d", "е": "e", "ё": "yo", "ж": "j", "з": "z", "и": "i", "й": "y", "к": "k", "қ": "q", "л": "l",
       "м": "m", "н": "n", "о": "o", "ў": "oʻ", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "x", "ҳ": "h", "ц": "ts", "ч": "ch", "ш": "sh",
       "щ": "sh", "ъ": "ʼ", "ы": "i", "ь": "", "э": "e", "ю": "yu", "я": "ya"}

YES = {"ha", "xa", "haa", "xaa", "ha-ha", "albatta", "bor", "boʻlgan", "boʻldi", "toʻgʻri", "chekaman", "ichaman", "yeyman", "qilaman",
       "da", "est", "byl", "bylo", "byla", "konechno", "aga", "ugu", "yes"}
NO = {"yoʻq", "yoq", "yuq", "yok", "yoʻgʻ", "boʻlmagan", "boʻlmadi", "chekmayman", "ichmayman", "yemayman", "qilmayman", "hech",
      "net", "ne", "nikogda", "no"}
DONT_KNOW = ("bilmayman", "bilmadim", "eslay olmayman", "esimda yoʻq", "ne znayu", "ne pomnyu", "zatrudnyayus")

UZ_NUM = {"nol": 0, "bir": 1, "ikki": 2, "uch": 3, "toʻrt": 4, "besh": 5, "olti": 6, "yetti": 7, "sakkiz": 8, "toʻqqiz": 9, "oʻn": 10, "yigirma": 20,
          "oʻttiz": 30, "qirq": 40, "ellik": 50, "oltmish": 60, "yetmish": 70, "sakson": 80, "toʻqson": 90}
RU_NUM = {"nol": 0, "odin": 1, "odna": 1, "dva": 2, "dve": 2, "tri": 3, "chetyre": 4, "pyat": 5, "shest": 6, "sem": 7, "vosem": 8, "devyat": 9, "desyat": 10,
          "odinnadtsat": 11, "dvenadtsat": 12, "dvadtsat": 20, "tridtsat": 30, "sorok": 40, "pyatdesyat": 50, "shestdesyat": 60, "semdesyat": 70,
          "vosemdesyat": 80, "devyanosto": 90, "sto": 100}
RU_LAT = {"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n",
          "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sch", "ъ": "", "ы": "y", "ь": "",
          "э": "e", "ю": "yu", "я": "ya"}


def norm(text: str) -> str:
    """Нижний регистр, один вид апострофа (ʻ), кириллица → латиница (узбекская для ў қ ғ ҳ, иначе русская транслитерация)."""
    t = (text or "").lower().strip()
    t = re.sub(r"[’'`ʼ‘]", "ʻ", t)
    uz_cyr = any(ch in t for ch in "ўқғҳ")
    t = "".join((CYR if uz_cyr else RU_LAT).get(ch, ch) for ch in t)
    t = t.replace("gʻ", "gʻ").replace("oʻ", "oʻ")
    return re.sub(r"[^\wʻ\s-]", " ", t).strip()


def words(text: str) -> list[str]:
    return [w for w in re.split(r"[\s,.;!?]+", norm(text)) if w]


def dont_know(text: str) -> bool:
    n = norm(text)
    return any(k in n for k in DONT_KNOW)


# ── Ответ глаголом из вопроса: «Ichdingizmi?» — «ichdim» / «ichmadim», «Ogʻriydimi?» — «ogʻrimaydi» ──
# По-узбекски на вопрос «да/нет» чаще отвечают тем же глаголом, а не «ha/yoʻq». Корень берём из сказуемого вопроса (слово с частицей -mi),
# отрицание — «-ma-» сразу после корня или «emas» (для именного сказуемого: «Homiladormisiz?» — «homilador emasman»).
_Q = re.compile(r"mi(siz|san|z)?$")
_NEG = re.compile(r"ma(y|d|g|s|ng|$)")      # ichmayman, ichmadim, ichmagan, ichmasdan; но «homiladorman» — не отрицание
_TENSE = ("yapsiz", "yapti", "dingiz", "ingiz", "asiz", "ysiz", "aydi", "adi", "ydi", "gan", "kan", "qan", "di")


def roots(question: str) -> list[str]:
    """Корни сказуемых вопроса: «Qachondir abort qildirganmisiz?» → ["qildir"]."""
    out = []
    for w in words(question):
        if len(w) < 4 or not _Q.search(w) or w in ("nimi",):
            continue
        r = _Q.sub("", w)
        for suf in _TENSE:
            if r.endswith(suf) and len(r) - len(suf) >= 2:
                r = r[: -len(suf)]
                break
        if len(r) >= 2:
            out.append(r)
    return out


def verb_answer(text: str, question: str) -> str | None:
    """yes / no по глаголу вопроса; None — глагола вопроса в ответе нет."""
    rs, ws = [r.replace("ʻ", "") for r in roots(question)], [w.replace("ʻ", "") for w in words(text)]     # «ogriydi» = «ogʻriydi»
    if not rs or not ws:
        return None
    if any(w.startswith("emas") for w in ws):
        return "no"
    got = set()
    for w in ws:
        for r in rs:
            if w.startswith(r) and len(w) > len(r):
                got.add("no" if _NEG.match(w[len(r):]) else "yes")
            elif w == r:
                got.add("yes")
    return got.pop() if len(got) == 1 else None


def forms(question: str) -> list[str]:
    """Как обычно отвечают глаголом вопроса — подсказки распознаванию речи (утвердительно и с отрицанием)."""
    out = []
    for r in roots(question):
        v = r[-1] in "aeiouʻ"
        out += [r + ("ydi" if v else "adi"), r + "maydi", r + ("yman" if v else "aman"), r + "mayman", r + "dim", r + "madim", r + "ganman", r + "maganman", r + "gan", r + "magan"]
    return out


def yesno(text: str, question: str = "") -> tuple[str | None, float]:
    if dont_know(text):
        return UNKNOWN, 1.0
    ws = words(text)
    y, n = any(w in YES for w in ws), any(w in NO for w in ws)
    verb = verb_answer(text, question) if question else None
    if verb == "yes" and not n:
        y = True
    elif verb == "no":
        n, y = True, y and any(w in YES for w in ws if w not in ("bor",))
    if y == n:              # ни того ни другого, или «да нет …» — не угадываем
        return None, 0.0
    conf = 1.0 if len(ws) <= 3 else 0.75     # длинный ответ — меньше уверенности, но направление однозначно
    return ("yes" if y else "no"), conf


def number(text: str) -> tuple[float | None, float]:
    if dont_know(text):
        return UNKNOWN, 1.0
    digits = re.findall(r"\d+(?:[.,]\d+)?", text or "")
    if len(digits) == 1:
        return float(digits[0].replace(",", ".")), 1.0
    if len(digits) > 1:
        return None, 0.0         # «150, нет, 160» — переспросить
    total, seen = 0, False
    for w in words(text):
        w2 = w.rstrip("ta")  if w.endswith("ta") and w[:-2] in UZ_NUM else w      # «beshta» → «besh»
        if w2 in UZ_NUM or w in RU_NUM:
            total += UZ_NUM.get(w2, RU_NUM.get(w, 0))
            seen = True
        elif w in ("yuz",):
            total = (total or 1) * 100
            seen = True
    return (float(total), 0.8) if seen else (None, 0.0)


def choice(text: str, options: list[dict], lang: str = "uz") -> tuple[str | None, float]:
    """Вариант по словам его подписи (обе локали). Варианты «нет»/«да» узнаются и по словам да/нет."""
    if dont_know(text):
        return UNKNOWN, 1.0
    ws = set(words(text))
    if not ws:
        return None, 0.0
    best, score, second = None, 0.0, 0.0
    for o in options:
        label = " ".join(str(v) for v in list(o["label"].values()) + list((o.get("say") or {}).values()))   # и подпись, и как вариант звучит по телефону
        lw = {w for w in words(label) if len(w) > 2 or w.isdigit()}
        hit = len(ws & lw) / max(1, min(len(ws), len(lw)))
        if o["code"] in ("no", "never") and ws & NO:
            hit = max(hit, 0.9)
        if o["code"] in ("yes", "daily", "always") and ws & YES and not ws & NO:
            hit = max(hit, 0.7)
        if hit > score:
            best, score, second = o["code"], hit, score
        elif hit > second:
            second = hit
    if score - second < 0.2:            # два варианта одинаково похожи — переспросить
        return None, 0.0
    return best, min(1.0, score)


def understand(field: dict, text: str, lang: str = "uz", threshold: float = THRESHOLD) -> tuple[object | None, float]:
    """Ответ на поле формы. None — не понято (переспросить); UNKNOWN — «не знаю» (оставить медсестре). Порог задаёт администратор."""
    t = field["type"]
    if t == "yesno":
        q = " ".join(str(x) for x in list((field.get("say") or {}).values()) + list((field.get("label") or {}).values()))
        v, c = yesno(text, q)
    elif t == "number":
        v, c = number(text)
        if isinstance(v, float):
            v = int(v) if v.is_integer() else v
            if v < field.get("min", v) or v > field.get("max", v):
                return None, 0.0
    elif t == "choice":
        v, c = choice(text, field["options"], lang)
    else:
        v, c = (text.strip() or None), (1.0 if text.strip() else 0.0)
    return (v, c) if c >= threshold else (None, c)
