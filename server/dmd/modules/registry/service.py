"""Реестр описаний с версиями (ТЗ, принцип 1 и раздел 13, этап 1: «описания исполняются из файлов»).

До этапа 4 описания правит разработчик в файлах каталога descriptions/, а загрузка публикует их как новую версию.
Версия неизменяема: то же содержимое не создаёт версию, изменённое содержимое обязано нести больший номер.
"""
import hashlib
import json
from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from sqlalchemy import select
from sqlalchemy.orm import Session

from dmd.core import clock, events
from dmd.core.db import new_id
from dmd.core.errors import Conflict, DomainError, NotFound

from .models import Description
from .schemas import CONDITION, DICT_SCHEMAS, PREFIX_KIND, SCHEMAS

_refs = Registry().with_resource("condition", Resource.from_contents({"$schema": "https://json-schema.org/draft/2020-12/schema", **CONDITION}))


def kind_of(code: str) -> str:
    kind = PREFIX_KIND.get(code.split(".")[0])
    if not kind:
        raise DomainError("registry.unknown_kind", f"Код «{code}» не начинается с известного префикса: {', '.join(PREFIX_KIND)}.")
    return kind


def validate(content: dict) -> list[str]:
    """Возвращает список ошибок; пустой — описание годно."""
    kind = kind_of(content.get("code", ""))
    schema = DICT_SCHEMAS.get(content.get("code"), SCHEMAS[kind])
    errs = [f"{'/'.join(map(str, e.path)) or '(корень)'}: {e.message}" for e in Draft202012Validator(schema, registry=_refs).iter_errors(content)]
    if kind == "form" and not errs:
        errs += _check_form(content)
    if kind == "route" and not errs:
        stages = set(content["stages"])
        errs += [f"переход {t['from']}→{t['to']}: этапа «{s}» нет в stages" for t in content["transitions"] for s in (t["from"], t["to"], *[b["to"] for b in t.get("branch", [])]) if s not in stages]
        errs += route_graph_errors(content)
    return errs


def route_graph_errors(route: dict) -> list[str]:
    """Проверки графа маршрута (ТЗ 6.2.2): каждый этап достижим из начального, нет тупиков (кроме завершающего), из любого этапа можно дойти до завершения,
    у перехода есть исполнитель, срок (sla) не у завершающего этапа."""
    stages, trs = route["stages"], route["transitions"]
    start, end = stages[0], stages[-1]
    out: dict[str, set[str]] = {s: set() for s in stages}
    for t in trs:
        out.setdefault(t["from"], set()).update({t["to"], *[b["to"] for b in t.get("branch", [])]})
    errs, seen, todo = [], {start}, [start]
    while todo:
        for n in out.get(todo.pop(), ()):
            if n not in seen:
                seen.add(n)
                todo.append(n)
    errs += [f"этап «{s}» недостижим: в него нет перехода от начального «{start}»" for s in stages if s not in seen]
    errs += [f"этап «{s}» — тупик: из него нет перехода (завершающий этап — последний в списке, «{end}»)" for s in stages if s != end and not out[s]]
    back: dict[str, set[str]] = {s: set() for s in stages}
    for a, bs in out.items():
        for b in bs:
            back.setdefault(b, set()).add(a)
    reach, todo = {end}, [end]
    while todo:
        for n in back.get(todo.pop(), ()):
            if n not in reach:
                reach.add(n)
                todo.append(n)
    errs += [f"с этапа «{s}» нельзя дойти до завершения «{end}»" for s in stages if s in seen and s not in reach and out[s]]
    errs += [f"переход {t['from']}→{t['to']}: срок (sla) задан на завершающем этапе" for t in trs if t["from"] == end and t.get("sla_minutes")]
    return errs


def _refs_in(cond: dict) -> list[str]:
    if "all" in cond or "any" in cond:
        return [r for c in cond.get("all", cond.get("any")) for r in _refs_in(c)]
    if "not" in cond:
        return _refs_in(cond["not"])
    if "count" in cond:
        return [r for c in cond["count"] for r in _refs_in(c)]
    return [cond["field"]] if "field" in cond else []


def _other_form(ref: str) -> bool:
    """Ссылка на поле другой формы визита: «form.doctor.complaints.cough» (форма — всё до последней точки),
    или на сведения, которые сервер вычисляет по визиту: «ctx.vitals» — уровень измерений."""
    return "." in ref and ref.split(".", 1)[0] in ("form", "scr", "ctx")


def _check_form(form: dict) -> list[str]:
    """Проверка связок внутри формы (зачаток валидатора ТЗ 6.4): условие не ссылается на несуществующее поле или вариант."""
    errs, fields = [], {f["code"]: f for f in form["fields"]}
    if len(fields) != len(form["fields"]):
        errs.append("коды полей повторяются")
    conds = [(f"поле {f['code']}", f[k]) for f in form["fields"] for k in ("show_if", "require_if") if k in f]
    conds += [(f"результат {i + 1}", r["when"]) for i, r in enumerate(form.get("result", []))]
    for where, cond in conds:
        for ref in _refs_in(cond):
            if ref not in fields and not _other_form(ref):
                errs.append(f"{where}: условие ссылается на поле «{ref}», которого нет в форме")
    # Условие показа ссылается только на поля выше: исполнитель идёт сверху вниз, и скрытый вопрос не должен влиять на следующие.
    seen: set[str] = set()
    for f in form["fields"]:
        for k in ("show_if",):      # обязательность считается после всех ответов формы, ей порядок полей не мешает
            for ref in _refs_in(f.get(k, {})) if k in f else []:
                if ref in fields and ref not in seen and ref != f["code"] and not _other_form(ref):
                    errs.append(f"поле {f['code']}: условие ссылается на поле «{ref}», которое стоит ниже — переставьте его выше")
        seen.add(f["code"])
    for f in form["fields"]:
        if f["type"] in ("choice", "multi") and not f.get("options"):
            errs.append(f"поле {f['code']}: у поля выбора нет вариантов")
        codes = [o["code"] for o in f.get("options", [])]
        if len(codes) != len(set(codes)):
            errs.append(f"поле {f['code']}: коды вариантов повторяются")
        if "normal" in f and f["type"] in ("choice", "multi") and f["normal"] not in codes:
            errs.append(f"поле {f['code']}: норма «{f['normal']}» не входит в варианты")
    return errs


def current(db: Session, code: str) -> Description | None:
    return db.scalar(select(Description).where(Description.code == code, Description.status == "published"))


def current_version(db: Session, code: str) -> int | None:
    return db.scalar(select(Description.version).where(Description.code == code, Description.status == "published"))


def _cache(db: Session) -> dict:
    """Кэш описаний на время одной сессии базы (одного запроса): карта визита читает одни и те же формы тысячи раз.
    Версия описания неизменна; «действующая» сбрасывается при публикации в этой же сессии."""
    return db.info.setdefault("registry_cache", {})


def published(db: Session, code: str) -> dict:
    c = _cache(db)
    if ("pub", code) not in c:
        row = current(db, code)
        if not row:
            raise NotFound("registry.not_found", f"Описание «{code}» не опубликовано.")
        c[("pub", code)] = row.content
    return c[("pub", code)]


def version(db: Session, code: str, ver: int) -> dict:
    c = _cache(db)
    if ("ver", code, ver) not in c:
        row = db.scalar(select(Description).where(Description.code == code, Description.version == ver))
        if not row:
            raise NotFound("registry.version_not_found", f"У описания «{code}» нет версии {ver}.")
        c[("ver", code, ver)] = row.content
    return c[("ver", code, ver)]


def publish(db: Session, actor: events.Actor, content: dict, source: str, package_id: str | None = None, comment: str = "") -> tuple[Description, bool]:
    """Публикует версию. Возвращает (строка, создана_ли)."""
    errs = validate(content)
    if errs:
        raise DomainError("registry.invalid", f"Описание «{content.get('code')}» не прошло проверку: " + "; ".join(errs), errors=errs)
    code, ver = content["code"], content["version"]
    digest = hashlib.sha256(json.dumps(content, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    cur = current(db, code)
    if cur and cur.sha256 == digest:
        return cur, False
    if cur and ver <= cur.version:
        raise Conflict("registry.version_not_raised", f"Описание «{code}» изменено, но версия не повышена (опубликована {cur.version}, в файле {ver}). Повысьте version.")
    if cur:
        cur.status = "superseded"
    _cache(db).pop(("pub", code), None)
    row = Description(id=new_id(), code=code, kind=kind_of(code), version=ver, status="published", content=content, sha256=digest,
                      source=source, published_at=clock.now(), published_by=actor.account_id, package_id=package_id, comment=comment)
    db.add(row)
    db.flush()
    events.publish(db, events.Event("registry.description.published", {"code": code, "kind": row.kind, "version": ver, "sha256": digest, "content": content}, None, f"description:{code}"), actor)
    return row, True


def load_dir(db: Session, actor: events.Actor, root: Path) -> dict:
    """Загружает все *.json каталога описаний. Роли и справочники — первыми: от них зависят остальные."""
    order = {"dict": 0, "role": 1, "workplace": 2}
    files = [p for p in sorted(root.rglob("*.json")) if "vectors" not in p.parts]
    items = [(p, json.loads(p.read_text(encoding="utf-8"))) for p in files]
    items.sort(key=lambda x: order.get(kind_of(x[1]["code"]), 9))
    created, kept, stale = [], [], []
    for p, c in items:
        cur = current(db, c["code"])
        if cur and cur.package_id and cur.sha256 != hashlib.sha256(json.dumps(c, ensure_ascii=False, sort_keys=True).encode()).hexdigest():
            # Описание правили в конструкторе на этом сервере: выкладка его не затирает (иначе правки методиста пропадут молча).
            # Новую версию из репозитория переносят вручную: открыть в конструкторе, сравнить, опубликовать.
            kept.append({"code": c["code"], "server": cur.version, "file": c["version"]})
            continue
        if cur and c["version"] <= cur.version and cur.sha256 != hashlib.sha256(json.dumps(c, ensure_ascii=False, sort_keys=True).encode()).hexdigest():
            stale.append({"code": c["code"], "server": cur.version, "file": c["version"]})     # файл изменён без повышения версии — не публикуется, запуск не падает
            continue
        if publish(db, actor, c, str(p.relative_to(root)))[1]:
            created.append(c["code"])
    return {"files": len(items), "published": created, "kept_constructor": kept, "stale": stale}


def history(db: Session, code: str) -> list[Description]:
    return list(db.scalars(select(Description).where(Description.code == code).order_by(Description.version.desc())))


def listing_prefix(db: Session, prefix: str) -> list[Description]:
    """Отбор по началу кода в базе — без чтения всего каталога (опросники «scr.» читаются на каждом шаге карты)."""
    q = select(Description).where(Description.status == "published", Description.code.startswith(prefix, autoescape=True)).order_by(Description.code)
    return list(db.scalars(q))


def listing(db: Session, kind: str | None = None) -> list[Description]:
    q = select(Description).where(Description.status == "published").order_by(Description.code)
    return list(db.scalars(q.where(Description.kind == kind) if kind else q))


def basis_map(db: Session) -> dict[str, dict]:
    """Обоснование элементов интерфейса (роль, рабочее место, раздел, форма, опросник, правило): собственное поле basis описания
    и требования реестра актов (dict.acts), которые этот элемент покрывает. Код раздела рабочего места — «wp.код#раздел»."""
    out: dict[str, dict] = {}
    reqs: dict[str, list[dict]] = {}
    acts = next((r.content for r in listing(db) if r.code == "dict.acts"), None)
    for r in (acts or {}).get("requirements", []):
        for code in r.get("covered_by", []):
            reqs.setdefault(code, []).append({"no": r.get("no"), "text": r.get("text") or r.get("title"), "basis": r.get("basis")})
    posts: dict[str, list[dict]] = {}      # роль ← штатные должности норматива с их основанием (приказ № 186 и др.)
    norms = next((r.content for r in listing(db) if r.code == "dict.staff.norms"), None)
    for st in (norms or {}).get("sets", {}).values():
        for ps in st.get("posts", []):
            if ps.get("role") and ps.get("basis"):
                row = {"title": ps.get("title"), "basis": ps["basis"]}
                key = lambda r: ((r["title"] or {}).get("uz") or (r["title"] or {}).get("ru"), r["basis"])   # одна должность в разных типах учреждений — одна строка
                if key(row) not in {key(r) for r in posts.setdefault(ps["role"], [])}:
                    posts[ps["role"]].append(row)

    def put(code: str, title, basis) -> None:
        b = {k: v for k, v in (basis or {}).items() if k in ("state", "act", "ref", "note") and v} if isinstance(basis, dict) else {}
        if b or reqs.get(code) or posts.get(code):
            out[code] = {"title": title, **b, "reqs": reqs.get(code, []), "posts": posts.get(code, [])}
    for d in listing(db):
        if d.code == "dict.acts":
            continue
        put(d.code, d.content.get("title"), d.content.get("basis"))
        if d.kind == "workplace":
            for sec in d.content.get("sections", []):
                put(f"{d.code}#{sec['code']}", sec.get("title"), sec.get("basis"))
    return out
