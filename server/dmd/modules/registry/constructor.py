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

from . import conflicts, deps, doc_render, inherit, service
from .models import Description, Draft, Package


def _pkg(db: Session, package_id: str) -> Package:
    p = db.get(Package, package_id)
    if not p:
        raise NotFound("constructor.package_not_found", "Пакет изменений не найден.")
    return p


def _open(p: Package) -> None:
    if p.state != "draft":
        raise Conflict("constructor.package_closed", "Пакет уже опубликован или откачен — изменить его нельзя. Заведите новый.")


def _unlocked(p: Package) -> None:
    if p.scheduled_at:
        raise Conflict("constructor.scheduled", "Публикация пакета назначена: сначала отмените её, потом правьте.")


def create(db: Session, actor: events.Actor, title: str, fix: bool = False) -> Package:
    if not title.strip():
        raise DomainError("constructor.title_required", "Назовите пакет изменений: что и зачем меняется.")
    p = Package(id=new_id(), title=title.strip()[:200], state="draft", created_by=actor.account_id, created_at=clock.now(), fix=fix)
    db.add(p)
    db.flush()
    return p


def drafts(db: Session, p: Package) -> list[Draft]:
    return list(db.scalars(select(Draft).where(Draft.package_id == p.id).order_by(Draft.code)))


def save_draft(db: Session, p: Package, code: str, content: dict) -> Draft:
    """Сохраняет черновик (его ошибки не мешают сохранить — они показываются при проверке). Версию ставит конструктор: опубликованная + 1."""
    _open(p)
    _unlocked(p)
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
    _unlocked(p)
    for d in db.scalars(select(Draft).where(Draft.package_id == p.id, Draft.code == code)):
        db.delete(d)
    db.flush()


def overlay(db: Session, p: Package) -> dict[str, dict]:
    """Опубликованное, поверх которого лежат черновики пакета: так выглядит система после публикации."""
    out = {r.code: r.content for r in service.listing(db)}
    out.update({d.code: d.content for d in drafts(db, p)})
    return out


def _evolution(old: dict, new: dict, base_all: dict | None = None) -> list[str]:
    """Правила эволюции данных (ТЗ 6.4.4): поле и вариант ответа не удаляются, тип поля не меняется."""
    if service.kind_of(new["code"]) != "form":
        return []
    errs = []
    nf = {f["code"]: f for f in new.get("fields", [])}
    for f in old.get("fields", []):
        n = nf.get(f["code"])
        if not n:
            errs.append(f"поле «{f['code']}» нельзя удалить: оно есть в старых картах. Выведите его из использования (retired) или заведите новое")
            continue
        if n["type"] != f["type"]:
            errs.append(f"у поля «{f['code']}» нельзя менять тип ({f['type']} → {n['type']}): заведите новое поле")
        if n.get("retired") and not f.get("retired"):
            users = [x for x in deps.dependents(base_all, f"{new['code']}.{f['code']}") if x["code"] != new["code"]]
            if users:
                errs.append(f"поле «{f['code']}» нельзя вывести из использования: его берут {', '.join(sorted({x['code'] for x in users})[:6])}")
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


BASIS_KINDS = ("form", "rule", "dict", "route", "card", "document", "notice", "report")
BASIS_STATES = ("by_act", "institution_decision", "waiting_text", "undetermined", "diverges")


def _basis(content: dict) -> list[str]:
    """Нормативное основание (ТЗ 6.4б): элемент без основания и без записанного решения учреждения не публикуется."""
    if service.kind_of(content["code"]) not in BASIS_KINDS:
        return []
    b = content.get("basis") or {}
    st = b.get("state")
    if st not in BASIS_STATES:
        return ["нет основания: укажите акт и пункт либо запишите решение учреждения (state: by_act / institution_decision)"]
    if st == "institution_decision" and not str(b.get("note", "")).strip():
        return ["решение учреждения: напишите, кем и почему принято (note)"]
    if st in ("by_act", "diverges") and not (b.get("act") or b.get("ref")):
        return ["по акту: укажите акт и пункт"]
    if st == "diverges" and not str(b.get("note", "")).strip():
        return ["расхождение с актом: запишите причину и согласование (note)"]
    return []


def _form_tests(content: dict) -> list[str]:
    """Эталонные примеры формы: given — ответы, expect — complete / missing / results (уровни) / visible / hidden."""
    from dmd.modules.forms import contract as forms
    if service.kind_of(content["code"]) != "form":
        return []
    errs = []
    for i, t in enumerate(content.get("tests", []), 1):
        got = forms.run(content, t["given"], t.get("patient"), t.get("role"))
        e = t["expect"]
        if "complete" in e and got["complete"] is not e["complete"]:
            errs.append(f"пример {i} формы не прошёл: complete ожидалось {e['complete']}, получилось {got['complete']}")
        if "missing" in e and sorted(got["missing"]) != sorted(e["missing"]):
            errs.append(f"пример {i} формы не прошёл: не заполнено {sorted(got['missing'])}, ожидалось {sorted(e['missing'])}")
        if "levels" in e and [r["level"] for r in got["results"]] != e["levels"]:
            errs.append(f"пример {i} формы не прошёл: результат {[r['level'] for r in got['results']]}, ожидалось {e['levels']}")
        for c in e.get("visible", []):
            if c not in got["visible"]:
                errs.append(f"пример {i} формы не прошёл: поле «{c}» должно быть видно")
        for c in e.get("hidden", []):
            if c in got["visible"]:
                errs.append(f"пример {i} формы не прошёл: поле «{c}» должно быть скрыто")
    return errs


def _event_fields(ov: dict[str, dict], event: str) -> list[str] | None:
    row = next((i for i in ov.get("dict.events", {}).get("items", []) if i["code"] == event), None)
    return row["payload"] if row else None


def _conflict_errors(code: str, ov: dict[str, dict]) -> list[str]:
    """Конфликты правил, в которых участвует правило пакета: «предлагает» против «не рекомендует» при совместимых условиях. Подтверждаются в allow_conflict_with."""
    if service.kind_of(code) != "rule":
        return []
    rules = {c: d for c, d in ov.items() if service.kind_of(c) == "rule"}
    return [f"конфликт: «{x['suggests']}» предлагает {', '.join(x['items'])}, а «{x['avoids']}» не рекомендует это при совместимых условиях. Разведите условия или подтвердите конфликт (allow_conflict_with)"
            for x in conflicts.find(rules, {code}) if not x["acknowledged"]]


def _report_errors(content: dict) -> list[str]:
    """Отчёт (ТЗ 6.2.8): фильтр и условие меры берут только поля источника."""
    from dmd.modules.visits import contract as visits
    if service.kind_of(content["code"]) != "report":
        return []
    refs = service._refs_in(content.get("filter", {})) + service._refs_in(content["measure"].get("where", {}))
    return [f"условие ссылается на «{r}», которого нет у источника «{content['source']}» (есть: {', '.join(visits.REPORT_FIELDS)})" for r in dict.fromkeys(refs) if r not in visits.REPORT_FIELDS]


def _notice_errors(content: dict, ov: dict[str, dict]) -> list[str]:
    """Уведомление (ТЗ 6.2.7): событие известно, подстановки и условие берут только то, что событие несёт."""
    from . import templating
    if service.kind_of(content["code"]) != "notice":
        return []
    fields = _event_fields(ov, content["event"])
    if fields is None:
        return [f"событие «{content['event']}» не описано в dict.events"]
    errs = [f"подстановка «{{{p}}}» в тексте: событие «{content['event']}» не несёт такого значения (есть: {', '.join(fields)})" for lang in ("ru", "uz")
            for p in dict.fromkeys(templating.placeholders(content["text"].get(lang, ""))) if p not in fields]
    errs += [f"условие: поле «{r}» не входит в данные события" for r in service._refs_in(content.get("when", {})) if r not in fields]
    return list(dict.fromkeys(errs))


def notice_preview(db: Session, p: Package, code: str, payload: dict) -> dict:
    """Тестовая отправка себе: как выглядит текст на этих данных и дошло бы уведомление (условие выполнено)."""
    from dmd.modules.forms import contract as forms
    from . import templating
    d = db.scalar(select(Draft).where(Draft.package_id == p.id, Draft.code == code))
    n = d.content if d else (overlay(db, p).get(code))
    if not n or service.kind_of(code) != "notice":
        raise NotFound("constructor.preview_notice_only", "Тестовая отправка доступна для уведомления.")
    return {"ru": templating.fill(n["text"].get("ru", ""), payload), "uz": templating.fill(n["text"].get("uz", ""), payload), "channels": n["channels"],
            "would_send": "patient_id" in payload and ("when" not in n or forms.evaluate(n["when"], payload, None))}


def document_preview(db: Session, p: Package, code: str, document_id: str, lang: str) -> dict:
    """Предпросмотр печатной формы на тестовом визите: шаблон из черновика (или действующий) и подписанная запись визита."""
    from dmd.modules.documents import contract as documents
    d = db.scalar(select(Draft).where(Draft.package_id == p.id, Draft.code == code))
    tpl = d.content if d else overlay(db, p).get(code)
    if not tpl or service.kind_of(code) != "document":
        raise NotFound("constructor.preview_document_only", "Предпросмотр доступен для печатной формы.")
    doc = documents.get(db, document_id)
    if not doc:
        raise NotFound("constructor.sample_not_found", "Тестовый документ не найден.")
    return doc_render.render(tpl, doc["content"], doc, lang)


def sample_documents(db: Session) -> list[dict]:
    from dmd.modules.documents import contract as documents
    return [{"id": d["id"], "patient": d["content"].get("patient", {}).get("full_name"), "signed_at": d["signed_at"], "purpose": d["content"].get("visit", {}).get("purpose")} for d in documents.recent(db)]


def locked_codes(db: Session, p: Package) -> list[str]:
    """Утверждённые МЗ формы в пакете: публикация и назначение требуют особого права."""
    return [d.code for d in drafts(db, p) if (service.current(db, d.code) and service.current(db, d.code).content.get("locked")) or d.content.get("locked")]


def fired(ov: dict[str, dict], given: dict, patient: dict | None) -> list[str]:
    """Какие правила срабатывают на фактах: условие каждого правила на значениях визита (ТЗ 6.2.4)."""
    from dmd.modules.forms import contract as forms
    region = (ov.get("dict.risk.scores") or {}).get("region", "very_high")
    given = {**given, **forms.score_facts(given, patient or {}, region)}       # шкалы риска считаются из тех же фактов, что и в визите
    return sorted(c for c, d in ov.items() if service.kind_of(c) == "rule" and forms.evaluate(d["when"], given, patient))


def scenario_errors(ov: dict[str, dict]) -> dict[str, list[str]]:
    """Прогон эталонных сценариев на описаниях «как будет после публикации». Возвращает только упавшие: код сценария → что не сошлось."""
    from dmd.modules.routes import contract as routes
    bad: dict[str, list[str]] = {}
    for code, s in ov.items():
        if service.kind_of(code) != "scenario":
            continue
        errs, now = [], set(fired(ov, s["given"], s.get("patient")))
        errs += [f"правило «{r}» должно сработать, но не сработало" for r in s["expect"].get("fires", []) if r not in now]
        errs += [f"правило «{r}» должно молчать, но сработало" for r in s["expect"].get("silent", []) if r in now]
        for step in s["expect"].get("route", []):
            route = ov.get(step["route"])
            if not route:
                errs.append(f"маршрута «{step['route']}» нет")
                continue
            got = routes.check(route, frm=step["from"], to=step["to"], role=step["role"], data={**s["given"], **step.get("data", {})})
            if got["allowed"] is not step["allowed"]:
                errs.append(f"переход {step['from']}→{step['to']} ({step['role']}): ожидалось allowed={step['allowed']}, получилось {got['allowed']}")
            elif step.get("lands") and got.get("to") != step["lands"]:
                errs.append(f"переход {step['from']}→{step['to']}: пациент должен оказаться на «{step['lands']}», а оказался на «{got.get('to')}»")
        if errs:
            bad[code] = errs
    return bad


def rules_run(db: Session, p: Package, given: dict, patient: dict | None) -> dict:
    """Песочница правил: что сработает на заданных фактах — по действующим правилам с учётом черновиков пакета."""
    ov = overlay(db, p)
    out = []
    for c in fired(ov, given, patient):
        r = ov[c]
        out.append({"code": c, "title": r.get("title"), "explain": r.get("explain"), "then": r["then"], "draft": c in {d.code for d in drafts(db, p)}})
    return {"fired": out}


def _texts(content: dict) -> list[str]:
    """У каждого текста должен быть узбекский вариант (ТЗ 6.4)."""
    errs = []
    if content["code"] == "dict.acts":      # цитаты актов остаются на языке акта
        return errs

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
            errs += _evolution(base[d.code], d.content, base)
        errs += _rule_tests(d.content) if not errs else []
        errs += _texts(d.content)
        errs += _basis(d.content)
        errs += _notice_errors(d.content, ov)
        errs += _report_errors(d.content)
        errs += _conflict_errors(d.code, ov)
        errs += [f"overridable: ключ «{k}» нельзя переопределять (обязательное ядро)" for k in d.content.get("overridable", []) if k in inherit.PROTECTED]
        errs += [f"overridable: в описании нет ключа «{k}»" for k in d.content.get("overridable", []) if k not in d.content]
        errs += doc_render.errors(d.content) if service.kind_of(d.code) == "document" else []
        errs += _form_tests(d.content)
        affected = [x for x in deps.dependents(base, d.code) if x["code"] != d.code]
        items.append({"code": d.code, "kind": service.kind_of(d.code), "base_version": d.base_version, "version": d.content["version"], "errors": errs, "affected": affected})
    # Правка не должна ломать тех, кто ссылается: после публикации у всех ссылок описаний пакета-соседей по-прежнему есть цель.
    touched = {d.code for d in ds}
    broken = [x for x in deps.problems(ov, [c for c in ov if c not in touched]) if any(x["target"] == t or x["target"].startswith(t + ".") for t in touched)]
    # Эталонные сценарии платформы (ТЗ 6.4.5) идут на каждом пакете: правило, форма или маршрут не должны ломать то, что уже проверено.
    scen = scenario_errors(ov)
    # Эталонные сценарии затронутых: формы, которые берут поля правленых форм, прогоняются по своим примерам уже на новых описаниях.
    scenarios = []
    for code in sorted({x["code"] for i in items for x in i["affected"] if service.kind_of(x["code"]) == "form"} - touched):
        errs = _form_tests(ov[code])
        scenarios.append({"code": code, "errors": errs})
    scenarios += [{"code": c, "errors": e} for c, e in scen.items()]
    ok = bool(ds) and not broken and all(not i["errors"] for i in items) and all(not s["errors"] for s in scenarios)
    return {"ok": ok, "empty": not ds, "items": items, "broken_dependents": broken, "scenarios": scenarios, "scenarios_run": sum(1 for c in ov if service.kind_of(c) == "scenario")}


def preview(db: Session, p: Package, code: str, answers: dict, patient: dict, role: str | None) -> dict:
    """Песочница: форма из черновика исполняется так, как её увидит роль, для заданного пациента — без записи чего-либо."""
    from dmd.modules.forms import contract as forms
    d = db.scalar(select(Draft).where(Draft.package_id == p.id, Draft.code == code))
    if not d or service.kind_of(code) != "form":
        raise NotFound("constructor.preview_form_only", "Просмотр «как роль» доступен для формы из черновика этого пакета.")
    return {**forms.run(d.content, answers, patient, role), "applies": forms.applies(d.content, patient)}


def _freeze(db: Session, p: Package) -> None:
    """Заморозка изменений пилота (ТЗ 14.2): до указанной даты публикуются только исправления ошибок."""
    from dmd.modules.pilot import contract as pilot
    until = pilot.frozen_until(db)
    if until and not p.fix:
        raise Conflict("constructor.frozen", f"Идёт заморозка изменений до {until.isoformat()}: публикуются только исправления ошибок. Отметьте пакет как исправление или дождитесь конца заморозки.", until=until.isoformat())


def publish(db: Session, actor: events.Actor, p: Package, comment: str) -> Package:
    _open(p)
    _freeze(db, p)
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
            "fix": p.fix, "scheduled_at": p.scheduled_at.isoformat() if p.scheduled_at else None, "notice_minutes": p.notice_minutes, "schedule_error": p.schedule_error,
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


# ── Публикация по расписанию и предупреждение пользователей (ТЗ 6.3) ──

def schedule(db: Session, actor: events.Actor, p: Package, at, notice_minutes: int, comment: str) -> Package:
    """Назначает публикацию на время at. Проверка идёт сразу, чтобы не узнать об ошибке в назначенный час; в срок она повторится."""
    _open(p)
    _freeze(db, p)
    if not comment.strip():
        raise DomainError("constructor.comment_required", "Напишите, зачем это изменение: комментарий обязателен.")
    if at <= clock.now():
        raise DomainError("constructor.schedule_past", "Время публикации должно быть в будущем.")
    report = check(db, p)
    if not report["ok"]:
        raise DomainError("constructor.check_failed", "Пакет не прошёл проверку связок: назначить публикацию нельзя.", report=report)
    p.scheduled_at, p.scheduled_by, p.notice_minutes, p.schedule_comment, p.schedule_error = at, actor.account_id, max(0, min(notice_minutes, 240)), comment.strip()[:300], ""
    db.flush()
    events.publish(db, events.Event("registry.package.scheduled", {"package": p.id, "title": p.title, "at": at.isoformat()}, None, f"package:{p.id}"), actor)
    return p


def unschedule(db: Session, actor: events.Actor, p: Package) -> Package:
    _open(p)
    p.scheduled_at = None
    db.flush()
    events.publish(db, events.Event("registry.package.unscheduled", {"package": p.id, "title": p.title}, None, f"package:{p.id}"), actor)
    return p


def notices(db: Session) -> list[dict]:
    """Что скоро изменится: пакеты, у которых до публикации осталось не больше срока предупреждения. Видят все работающие в системе."""
    now = clock.now()
    out = []
    for p in db.scalars(select(Package).where(Package.state == "draft", Package.scheduled_at.is_not(None)).order_by(Package.scheduled_at)):
        left = (p.scheduled_at - now).total_seconds() / 60
        if left <= p.notice_minutes:
            out.append({"id": p.id, "title": p.title, "at": p.scheduled_at.isoformat(), "minutes": max(0, int(left + 0.999))})
    return out


def run_due(db: Session) -> list[str]:
    """Публикует пакеты, чей час настал. Не прошедший проверку остаётся черновиком с записанной причиной — рабочие места не страдают."""
    done = []
    for p in list(db.scalars(select(Package).where(Package.state == "draft", Package.scheduled_at <= clock.now()))):
        by, comment = p.scheduled_by, p.schedule_comment
        p.scheduled_at = None
        try:
            with db.begin_nested():
                publish(db, events.Actor(by, None), p, comment)
            done.append(p.id)
        except DomainError as e:
            p.schedule_error = f"{e.code}: {e.message}"[:500]
    db.flush()
    return done


# ── Реестр актов и покрытие требований (ТЗ 6.4б) ──

def coverage(db: Session) -> dict:
    """Покрытие: требования акта без исполнения, элементы без основания, ждущие текста акта и расходящиеся с ним."""
    rows = {r.code: r.content for r in service.listing(db)}
    acts = rows.get("dict.acts") or {}
    reqs = []
    for r in acts.get("requirements", []):
        cov = r.get("covered_by", [])
        missing = [c for c in cov if c not in rows]
        reqs.append({"code": r["code"], "no": r.get("no"), "title": r["title"], "basis": r.get("basis"), "covered_by": cov, "missing": missing, "covered": bool(cov) and not missing})
    elements, by_state = [], {}
    for code, c in sorted(rows.items()):
        if service.kind_of(code) not in BASIS_KINDS or code == "dict.acts":
            continue
        b = c.get("basis") or {}
        st = b.get("state") or ("by_act" if b.get("ref") else "none")
        by_state[st] = by_state.get(st, 0) + 1
        if st in ("none", "undetermined", "waiting_text", "diverges"):
            elements.append({"code": code, "state": st, "title": c.get("title"), "note": str(b.get("note", ""))[:200]})
    return {"requirements": reqs, "uncovered": sum(1 for r in reqs if not r["covered"]), "total": len(reqs), "by_state": by_state, "elements": elements,
            "acts": acts.get("acts", [])}


def rule_conflicts(db: Session) -> list[dict]:
    return conflicts.find({r.code: r.content for r in service.listing(db, "rule")})


# ── Карта ролей: роль → рабочее место → разделы → этапы → вопросники (удобный вход в конструктор) ──

def role_map(db: Session, p: Package | None) -> dict:
    """Всё, что видит и делает каждая роль, одним взглядом. С пакетом — с учётом его черновиков, чтобы правки сразу были видны."""
    ov = overlay(db, p) if p else {r.code: r.content for r in service.listing(db)}
    touched = {d.code for d in drafts(db, p)} if p else set()
    kind = lambda c: service.kind_of(c)
    cards = {c: d for c, d in ov.items() if kind(c) == "card"}
    routes = {c: d for c, d in ov.items() if kind(c) == "route"}
    forms = {c: d for c, d in ov.items() if kind(c) == "form"}

    def form_ref(code: str) -> dict:
        f = forms.get(code)
        return {"code": code, "title": (f or {}).get("title"), "fields": len((f or {}).get("fields", [])), "exists": f is not None, "draft": code in touched}

    def step_out(s: dict) -> dict:
        fs = list(s.get("forms", []))
        if s.get("select"):
            fs = sorted(c for c in forms if c.startswith(s["select"]["prefix"]) and not forms[c].get("remote_only"))
        return {"code": s.get("code"), "title": s.get("title"), "block": s.get("block"), "forms": [form_ref(c) for c in fs], "selected": bool(s.get("select")), "period_dict": s.get("period_dict"), "tracks": s.get("tracks")}

    out = []
    for code, r in sorted(ov.items()):
        if kind(code) != "role":
            continue
        wp = ov.get(r.get("workplace") or "")
        mine_cards = [c for c in cards.values() if c.get("role") == code]
        stages = []
        for c in mine_cards:
            used = [(rc, rt) for rc, rt in routes.items() if c["code"] in rt.get("cards", {}).values()]
            stages.append({"card": c["code"], "title": c.get("title"), "stage": c.get("stage"), "draft": c["code"] in touched, "routes": [rc for rc, _ in used],
                           "steps": [step_out(s) for s in c.get("steps", [])], "has_history": bool(c.get("history"))})
        moves = [{"route": rc, "route_title": rt.get("title"), "from": t["from"], "to": t["to"], "sla": t.get("sla_minutes"), "require": t.get("require", [])}
                 for rc, rt in routes.items() for t in rt["transitions"] if code in t["who"]]
        out.append({"code": code, "title": r.get("title"), "service": bool(r.get("service")), "permissions": r.get("permissions", []), "draft": code in touched,
                    "workplace": wp and {"code": wp["code"], "title": wp.get("title"), "draft": wp["code"] in touched, "overridable": wp.get("overridable", []),
                                         "sections": [{"code": s["code"], "title": s.get("title"), "icon": s.get("icon")} for s in wp["sections"]]},
                    "stages": stages, "moves": moves})
    return {"roles": out, "touched": sorted(touched), "forms": [{"code": c, "title": f.get("title"), "fields": len(f.get("fields", []))} for c, f in sorted(forms.items())],
            "workplace_users": {w: sorted(r["code"] for r in out if (r["workplace"] or {}).get("code") == w) for w in {(r["workplace"] or {}).get("code") for r in out} if w}}
