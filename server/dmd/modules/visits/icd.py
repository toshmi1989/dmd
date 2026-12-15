"""МКБ-10 (dict.icd10): 14,5 тыс. кодов. Описание большое (≈4 МБ) — разбирается один раз на процесс и версию, а не на каждый
запрос: поиск диагноза идёт при каждом нажатии клавиши. Ищем по коду, латинице, кириллице источника и русскому названию."""
import re
import threading

from sqlalchemy.orm import Session

from dmd.modules.registry import contract as registry

CODE = "dict.icd10"
_lock = threading.Lock()
_cache: dict = {}
APOS = re.compile(r"[ʻʼ‘’`´']")


def norm(s: str) -> str:
    """Для сравнения: регистр, все апострофы (oʻ, o', o‘) — один знак, ё=е, лишние пробелы."""
    return re.sub(r"\s+", " ", APOS.sub("'", s.lower()).replace("ё", "е")).strip()


def display(it: dict) -> dict:
    """Название для врача и документа: подрубрика-продолжение («…koʻkrak qismining») — вместе с рубрикой."""
    t = dict(it["title"])
    if it.get("full"):
        t.update(it["full"])
    return t


class Index:
    def __init__(self, content: dict):
        self.items = content["items"]
        self.by_code = {it["code"]: it for it in self.items}
        self.keys = [norm(" ".join([it["code"], *display(it).values(), it.get("cyr", ""), *it["title"].values()])) for it in self.items]
        self.heads = [norm(display(it).get("uz", "")) for it in self.items]

    def title(self, code: str) -> dict | None:
        it = self.by_code.get(code)
        return display(it) if it else None

    def search(self, q: str, skip: set[str] = frozenset(), limit: int = 30) -> list[dict]:
        q = norm(q)
        if not q:
            return []
        m = re.fullmatch(r"([a-z])(\d\d)\.?(\d{0,2})", q)                     # «j069», «j06.9», «J06»
        code_q = (f"{m.group(1)}{m.group(2)}" + (f".{m.group(3)}" if m.group(3) else "")).upper() if m else None
        words = q.split()
        hits = []
        if code_q:                                                            # похоже на код — только по коду: быстро и без шума
            hits = [(0 if it["code"] == code_q else 1, i) for i, it in enumerate(self.items) if it["code"].startswith(code_q) and it["code"] not in skip]
        if not hits:
            for i, key in enumerate(self.keys):
                if all(w in key for w in words) and self.items[i]["code"] not in skip:
                    # уточнённый код выше рубрики с подрубриками; начало названия — выше вхождения в середине
                    hits.append(((4 if self.items[i].get("group") else 2) + (0 if self.heads[i].startswith(q) else 1), i))
        hits.sort()
        return [self.items[i] for _, i in hits[:limit]]


def index(db: Session) -> Index | None:
    ver = registry.published_version(db, CODE)
    if ver is None:
        return None
    with _lock:
        if _cache.get("ver") != ver:
            _cache.clear()
            _cache.update(ver=ver, index=Index(registry.published(db, CODE)))
        return _cache["index"]
