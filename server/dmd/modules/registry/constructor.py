"""Конструктор: жизненный цикл изменения (ТЗ 6.3) — черновик → проверка связок → песочница → публикация пакетом → откат.

Черновик рабочим местам не виден. Пакет публикуется целиком или не публикуется вовсе. Откат — тоже пакет: возвращает прежние версии целиком,
введённые за время новой версии данные не трогает (версия документа неизменяема, начатые визиты дорабатываются по своей версии).
"""
import copy
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from dmd.core import clock, events
from dmd.core.db import new_id
from dmd.core.errors import Conflict, DomainError, NotFound

from . import deps, service
from .models import Description, Draft, Package


def _pkg(db: Session, package_id: str) -> Package:
    p = db.get(Package, package_id)
    if not p:
        raise NotFound("constructor.package_not_found", "Пакет изменений не найден.")
    return p


def _open(p: Package) -> None:
    if p.state != "draft":
        raise Conflict("constructor.package_closed", "Пакет уже опубликован или откачен — изменить его нельзя. Заведите новый.")


def create(db: Session, actor: events.Actor, title: str) -> Package:
    if not title.strip():
        raise DomainError("constructor.title_required", "Назовите пакет изменений: что и зачем меняется.")
    p = Package(id=new_id(), title=title.strip()[:200], state="draft", created_by=actor.account_id, created_at=clock.now())
    db.add(p)
    db.flush()
    return p


def drafts(db: Session, p: Package) -> list[Draft]:
    return list(db.scalars(select(Draft).where(Draft.package_id == p.id).order_by(Draft.code)))


def save_draft(db: Session, p: Package, code: str, content: dict) -> Draft:
    """Сохраняет черновик (его ошибки не мешают сохранить — они показываются при проверке). Версию ставит конструктор: опубликованная + 1."""
    _open(p)
    content = copy.deepcopy(content)
    if content.get("code") != code:
        raise DomainError("constructor.code_mismatch", "Код внутри описания не совпадает с кодом черновика.")
    service.kind_of(code)
    cur = service.current(db, code)
    content["version"] = (cur.version if cur else 0) + 1
    d = db.scalar(select(Draft).where(Draft.package_id == p.id, Draft.code == code)) or Draft(id=new_id(), package_id=p.id, code=code, base_version=cur.version if cur else None)
    d.content, d.updated_at = content, clock.now()
    db.add(d)
    db.flush()
    return d


def delete_draft(db: Session, p: Package, code: str) -> None:
    _open(p)
    for d in db.scalars(select(Draft).where(Draft.package_id == p.id, Draft.code == code)):
        db.delete(d)
    db.flush()


def overlay(db: Session, p: Package) -> dict[str, dict]:
    """Опубликованное, поверх которого лежат черновики пакета: так выглядит система после публикации."""
    out = {r.code: r.content for r in service.listing(db)}
    out.update({d.code: d.content for d in drafts(db, p)})
    return out


def _evolution(old: dict, new: dict) -> list[str]:
    """Правила эволюции данных (ТЗ 6.4.4): поле и вариант ответа не удаляются, тип поля не меняется."""
    if service.kind_of(new["code"]) != "form":
        return []
    errs = []
    nf = {f["code"]: f for f in new.get("fields", [])}
    for f in old.get("fields", []):
        n = nf.get(f["code"])
        if not n:
            errs.append(f"поле «{f['code']}» нельзя удалить: оно используется в старых картах. Скройте его или заведите новое")
            continue
        if n["type"] != f["type"]:
            errs.append(f"у поля «{f['code']}» нельзя менять тип ({f['type']} → {n['type']}): заведите новое поле")
        lost = {o["code"] for o in f.get("options", [])} - {o["code"] for o in n.get("options", [])}
        if lost:
            errs.append(f"у поля «{f['code']}» нельзя удалять варианты ответа ({', '.join(sorted(lost))}): они есть в старых картах")
    return errs


def _rule_tests(content: dict) -> list[str]:
    from dmd.modules.forms import contract as forms
    if service.kind_of(content["code"]) != "rule":
        return []
    errs = []
    for i, t in enumerate(content.get("tests", []), 1):
        got = forms.evaluate(content["when"], t["given"], t.get("patient"))
        if got is not t["expect"]:
            errs.append(f"пример {i} правила не прошёл: ожидалось {t['expect']}, получилось {got}")
    return errs


def _texts(content: dict) -> list[str]:
    """У каждого текста должен быть узбекский вариант (ТЗ 6.4)."""
    errs = []

    def walk(node, path):
        if isinstance(node, dict):
            if "ru" in node and set(node) <= {"ru", "uz"}:
                if not str(node.get("uz", "")).strip():
                    errs.append(f"{path}: нет узбекского текста")
                return
            for k, v in node.items():
                walk(v, f"{path}/{k}")
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, f"{path}[{i}]")
    walk(content, content["code"])
    return errs[:20]


def check(db: Session, p: Package) -> dict:
    """Проверка связок пакета: схема и состав описания, ссылки без цели, эволюция данных, примеры правил, узбекские тексты.
    ok=False блокирует публикацию. Для каждого описания — влияние: кто на него ссылается."""
    ds = drafts(db, p)
    ov = overlay(db, p)
    items = []
    unresolved = deps.problems(ov, [d.code for d in ds])
    base = {r.code: r.content for r in service.listing(db)}
    for d in ds:
        errs = [f"схема: {e}" for e in service.validate(d.content)]
        errs += [f"связка: {x['kind']} «{x['target']}» не существует" for x in unresolved if x["code"] == d.code]
        if d.code in base:
            errs += _evolution(base[d.code], d.content)
        errs += _rule_tests(d.content) if not errs else []
        errs += _texts(d.content)
        affected = [x for x in deps.dependents(base, d.code) if x["code"] != d.code]
        items.append({"code": d.code, "kind": service.kind_of(d.code), "base_version": d.base_version, "version": d.content["version"], "errors": errs, "affected": affected})
    # Правка не должна ломать тех, кто ссылается: после публикации у всех ссылок описаний пакета-соседей по-прежнему есть цель.
    touched = {d.code for d in ds}
    broken = [x for x in deps.problems(ov, [c for c in ov if c not in touched]) if any(x["target"] == t or x["target"].startswith(t + ".") for t in touched)]
    ok = bool(ds) and not broken and all(not i["errors"] for i in items)
    return {"ok": ok, "empty": not ds, "items": items, "broken_dependents": broken}


def preview(db: Session, p: Package, code: str, answers: dict, patient: dict, role: str | None) -> dict:
    """Песочница: форма из черновика исполняется так, как её увидит роль, для заданного пациента — без записи чего-либо."""
    from dmd.modules.forms import contract as forms
    d = db.scalar(select(Draft).where(Draft.package_id == p.id, Draft.code == code))
    if not d or service.kind_of(code) != "form":
        raise NotFound("constructor.preview_form_only", "Просмотр «как роль» доступен для формы из черновика этого пакета.")
    return {**forms.run(d.content, answers, patient, role), "applies": forms.applies(d.content, patient)}


def publish(db: Session, actor: events.Actor, p: Package, comment: str) -> Package:
    _open(p)
    if not comment.strip():
        raise DomainError("constructor.comment_required", "Напишите, зачем это изменение: комментарий обязателен.")
    report = check(db, p)
    if not report["ok"]:
        raise DomainError("constructor.check_failed", "Пакет не прошёл проверку связок: публикация заблокирована.", report=report)
    result = {}
    for d in drafts(db, p):
        cur = service.current(db, d.code)
        if (cur.version if cur else None) != d.base_version:
            raise Conflict("constructor.base_changed", f"Описание «{d.code}» изменилось с тех пор, как начат черновик. Пересоздайте черновик на новой версии.", code=d.code)
        row, _ = service.publish(db, actor, d.content, f"constructor:{p.id}", p.id, comment.strip()[:300])
        result[d.code] = [d.base_version, row.version]
    p.state, p.comment, p.published_by, p.published_at, p.result = "published", comment.strip()[:300], actor.account_id, clock.now(), result
    db.flush()
    events.publish(db, events.Event("registry.package.published", {"package": p.id, "title": p.title, "result": result}, None, f"package:{p.id}"), actor)
    return p


def rollback(db: Session, actor: events.Actor, p: Package, comment: str) -> Package:
    """Откат пакета одной кнопкой: прежнее содержимое публикуется новыми версиями (история не стирается)."""
    if p.state != "published":
        raise Conflict("constructor.not_published", "Откатить можно только опубликованный пакет.")
    if not comment.strip():
        raise DomainError("constructor.comment_required", "Напишите, зачем откат: комментарий обязателен.")
    newer = db.scalar(select(Package.id).where(Package.state == "published", Package.published_at > p.published_at, Package.id != p.id))
    for code, (old, new) in (p.result or {}).items():
        cur = service.current(db, code)
        if cur and cur.version != new:
            raise Conflict("constructor.superseded", f"Описание «{code}» уже изменено более поздним пакетом: сначала откатите его.", code=code)
    back = Package(id=new_id(), title=f"Откат: {p.title}", state="draft", created_by=actor.account_id, created_at=clock.now(), rollback_of=p.id)
    db.add(back)
    db.flush()
    result = {}
    for code, (old, new) in (p.result or {}).items():
        if old is None:
            raise DomainError("constructor.cannot_rollback_new", f"«{code}» создано этим пакетом: отката к предыдущей версии нет. Опубликуйте исправление.", code=code)
        content = copy.deepcopy(service.version(db, code, old))
        cur = service.current(db, code)
        content["version"] = cur.version + 1
        row, _ = service.publish(db, actor, content, f"constructor:{back.id}", back.id, comment.strip()[:300])
        result[code] = [cur.version, row.version]
    back.state, back.comment, back.published_by, back.published_at, back.result = "published", comment.strip()[:300], actor.account_id, clock.now(), result
    p.state, p.rolled_back_by, p.rolled_back_at = "rolled_back", actor.account_id, clock.now()
    db.flush()
    events.publish(db, events.Event("registry.package.rolled_back", {"package": p.id, "by_package": back.id, "result": result}, None, f"package:{p.id}"), actor)
    return back


def diff(db: Session, code: str, v_from: int, v_to: int) -> list[dict]:
    """Что изменилось между версиями: пути и значения до/после (для полей формы — по коду поля)."""
    a, b = service.version(db, code, v_from), service.version(db, code, v_to)
    out: list[dict] = []

    def norm(c: dict) -> dict:
        c = copy.deepcopy(c)
        if isinstance(c.get("fields"), list):
            c["fields"] = {f["code"]: f for f in c["fields"]}
        if isinstance(c.get("items"), list) and c["items"] and "code" in c["items"][0]:
            c["items"] = {i["code"]: i for i in c["items"]}
        return c

    def walk(x, y, path):
        if isinstance(x, dict) and isinstance(y, dict):
            for k in sorted(set(x) | set(y)):
                if k not in x:
                    out.append({"path": f"{path}/{k}", "change": "added", "after": y[k]})
                elif k not in y:
                    out.append({"path": f"{path}/{k}", "change": "removed", "before": x[k]})
                else:
                    walk(x[k], y[k], f"{path}/{k}")
        elif x != y:
            out.append({"path": path, "change": "changed", "before": x, "after": y})
    walk(norm(a), norm(b), "")
    return out[:200]


def package_out(db: Session, p: Package) -> dict:
    return {"id": p.id, "title": p.title, "state": p.state, "comment": p.comment, "created_at": p.created_at.isoformat(), "created_by": p.created_by,
            "published_at": p.published_at.isoformat() if p.published_at else None, "result": p.result, "rollback_of": p.rollback_of,
            "drafts": [{"code": d.code, "base_version": d.base_version, "version": d.content["version"]} for d in drafts(db, p)]}


def packages(db: Session, limit: int = 50) -> list[Package]:
    return list(db.scalars(select(Package).order_by(Package.created_at.desc()).limit(limit)))


def impact(db: Session, target: str) -> list[dict]:
    return deps.dependents({r.code: r.content for r in service.listing(db)}, target)


# ── Банк вопросов: таблица «вопрос × кому» (ТЗ 6.2.1) ──

def bank(db: Session, prefixes: tuple[str, ...] = ("form.", "scr.")) -> dict:
    """Вопросы всех форм и опросников в одном списке; у каждого — кто задаёт и кто видит ответ. Строки без адресата и роли без вопросов отмечены."""
    roles = {r.code: r.content["title"] for r in service.listing(db, "role")}
    rows = []
    for r in service.listing(db):
        if not r.code.startswith(prefixes) or r.kind != "form":
            continue
        for f in r.content["fields"]:
            if f["type"] in ("section", "note", "calc"):
                continue
            rows.append({"form": r.code, "form_title": r.content["title"], "field": f["code"], "type": f["type"], "label": f["label"], "asks": f.get("asks", []), "sees": f.get("sees", []),
                         "orphan": not f.get("asks") and not f.get("sees") and not _derived(f)})
    used = {x for row in rows for x in (*row["asks"], *row["sees"])}
    return {"roles": [{"code": c, "title": t, "used": c in used} for c, t in sorted(roles.items())], "rows": rows,
            "unused_roles": sorted(c for c in roles if c not in used)}


def _derived(f: dict) -> bool:
    return bool(f.get("from"))


def bank_apply(db: Session, p: Package, changes: list[dict]) -> list[str]:
    """Отметки таблицы «вопрос × кому» становятся черновиками форм пакета: меняется один вопрос — он меняется у всех адресатов после публикации."""
    _open(p)
    roles = {r.code for r in service.listing(db, "role")}
    by_form: dict[str, list[dict]] = {}
    for c in changes:
        for r in (*c.get("asks", []), *c.get("sees", [])):
            if r not in roles:
                raise DomainError("constructor.unknown_role", f"Роли «{r}» нет.", role=r)
        by_form.setdefault(c["form"], []).append(c)
    touched = []
    for code, items in by_form.items():
        d = db.scalar(select(Draft).where(Draft.package_id == p.id, Draft.code == code))
        content = copy.deepcopy(d.content if d else service.published(db, code))
        fields = {f["code"]: f for f in content["fields"]}
        for c in items:
            f = fields.get(c["field"])
            if not f:
                raise DomainError("constructor.unknown_field", f"В форме «{code}» нет поля «{c['field']}».", field=c["field"])
            for key in ("asks", "sees"):
                if c.get(key):
                    f[key] = sorted(set(c[key]))
                else:
                    f.pop(key, None)
        save_draft(db, p, code, content)
        touched.append(code)
    return touched


# ── Паспорта и панель связей (ТЗ 6.4а) ──

def links(db: Session) -> dict:
    """Карта платформы по самим описаниям: что каждое даёт и берёт; 🟢 связано · 🔴 не хватает входа · 🟡 выход без потребителя."""
    ov = {r.code: r.content for r in service.listing(db)}
    edges = {code: deps.edges_of(c) for code, c in ov.items()}
    users: dict[str, set[str]] = {}
    for code, es in edges.items():
        for kind, target in es:
            users.setdefault(target, set()).add(code)
    nodes = []
    for code, c in sorted(ov.items()):
        kind = service.kind_of(code)
        takes = [{"kind": k, "target": t, "ok": deps.exists(ov, (k, t))} for k, t in edges[code]]
        gives = [f"{code}.{f['code']}" for f in c.get("fields", []) if f["type"] not in ("section", "note")] if kind == "form" else []
        used_by = sorted(users.get(code, set()) | {u for g in gives for u in users.get(g, set())})
        missing = [x for x in takes if not x["ok"]]
        status = "red" if missing else "yellow" if kind in ("form", "card", "rule") and not used_by and kind != "rule" else "green"
        nodes.append({"code": code, "kind": kind, "title": c.get("title"), "version": c["version"], "status": status, "takes": takes, "used_by": used_by, "gives": len(gives), "missing": missing})
    return {"nodes": nodes, "summary": {s: sum(1 for n in nodes if n["status"] == s) for s in ("green", "yellow", "red")}}


def basis_report(db: Session) -> dict:
    """Нормативное основание каждого элемента: сколько описаний с определённым основанием, а сколько — нет (ТЗ 6.4б)."""
    by_kind: dict[str, dict[str, int]] = {}
    undetermined = []
    for r in service.listing(db):
        state = (r.content.get("basis") or {}).get("state", "none")
        by_kind.setdefault(r.kind, {}).setdefault(state, 0)
        by_kind[r.kind][state] += 1
        if state in ("undetermined", "none"):
            undetermined.append({"code": r.code, "kind": r.kind, "title": r.content.get("title"), "state": state, "note": ((r.content.get("basis") or {}).get("note") or "")[:200]})
    return {"by_kind": by_kind, "total": sum(sum(v.values()) for v in by_kind.values()), "undetermined": undetermined}
