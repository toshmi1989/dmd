"""Визит поликлиники (ТЗ, раздел 7 и 7.1; этап 2).

Состав карточки роли, порядок шагов, какие формы и кому из пациентов — описания (card.*, form.*, scr.*, route.*).
Здесь только исполнение: собрать карточку под пациента, сохранить ответы, проверить переход, подписать.
"""
import hashlib
import json
import re
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dmd.core import clock, events
from dmd.core.db import new_id
from dmd.core.errors import Conflict, DomainError, Forbidden, NotFound
from dmd.modules.care import contract as care
from dmd.modules.documents import contract as documents
from dmd.modules.forms import contract as forms
from dmd.modules.orders import contract as lab_orders
from dmd.modules.org import contract as org
from dmd.modules.patients import contract as patients
from dmd.modules.registry import contract as registry
from dmd.modules.routes import contract as routes

from . import bookings, drug_registry, icd, icd_variants, interactions, liquid, record, renal, specialists
from .models import Booking, Visit, VisitDx, VisitForm, VisitOrder, VisitRx

ROUTE = "route.clinic.visit"
YESNO = {"yes": {"ru": "Да", "uz": "Ha"}, "no": {"ru": "Нет", "uz": "Yoʻq"}}
FILLED = ("done", "refused", "carried")


def get(db: Session, visit_id: str) -> Visit:
    v = db.get(Visit, visit_id)
    if not v:
        raise NotFound("visits.not_found", "Визит не найден.")
    return v


def card_of_stage(db: Session, route: dict, stage: str) -> dict | None:
    code = route.get("cards", {}).get(stage)
    return registry.published(db, code) if code else None


def route_of(db: Session, v: Visit) -> dict:
    return registry.version(db, v.route_code, v.route_version)


def card_of(db: Session, v: Visit, stage: str | None = None) -> dict | None:
    code = route_of(db, v).get("cards", {}).get(stage or v.stage)
    return registry.published(db, code) if code else None


def _rows(db: Session, visit_id: str) -> dict[str, VisitForm]:
    return {r.form_code: r for r in db.scalars(select(VisitForm).where(VisitForm.visit_id == visit_id))}


def _asks(form: dict, role: str) -> bool:
    marks = [f["asks"] for f in form["fields"] if f.get("asks")]
    return not marks or any(role in m for m in marks)


def _period_months(db: Session, step: dict, form: dict, ctx: dict) -> float | None:
    """Периодичность: «спрашивать раз в N» (ТЗ 6.2.1). Из справочника по возрасту или из самой формы."""
    if step.get("period_dict") and registry.exists(db, step["period_dict"]):
        for it in registry.published(db, step["period_dict"])["items"]:
            if it["age_months_from"] <= ctx["age_months"] < it.get("age_months_to", 10 ** 6):
                return it["period_months"]
    return (form.get("applies") or {}).get("period_months")


def _step_forms(db: Session, step: dict, role: str, ctx: dict) -> list[dict]:
    """Формы шага, положенные этому пациенту по полу и возрасту (ТЗ 7.1 Б)."""
    if "select" in step:
        found = sorted((f for f in registry.published_by_prefix(db, step["select"]["prefix"]) if not f.get("remote_only")), key=lambda f: f["code"])
    else:
        found = [registry.published(db, c) for c in step.get("forms", [])]
    # Шаг «смешанный» (mixed): показывает все положенные формы; те, где роль ничего не спрашивает, — только для просмотра.
    return [f for f in found if forms.applies(f, ctx) and (step.get("readonly") or step.get("mixed") or _asks(f, role))]


def _own(form: dict, role: str) -> list[str] | None:
    """Поля, которые задаёт роль. None — все (в форме нет пометок «кто задаёт»)."""
    if not any(f.get("asks") for f in form["fields"]):
        return None
    return [f["code"] for f in form["fields"] if not f.get("asks") or role in f["asks"]]


def _item_done(i: dict) -> bool:
    """Форма закрыта для роли: только для просмотра, отказ пациента или заполнена, и своих пропусков нет."""
    return i["readonly"] or i["state"] == "refused" or (i["state"] in FILLED and not i["run"]["missing"])


def compose(db: Session, v: Visit, card: dict, *, create_carried: bool = True) -> list[dict]:
    """Карточка роли для этого пациента: шаги → формы с ответами и состоянием."""
    pat = patients.info(db, v.patient_id)
    rows, out, now = _rows(db, v.id), [], clock.now()
    ctx = _context(db, v)    # ответы других форм визита — для условий, которые на них ссылаются
    track = track_of(db, v)
    said = nurse_complaints(rows) if track == "acute" else set()
    for step in card["steps"]:
        if step.get("kind") and step["kind"] != v.kind:      # шаг «Динамика» — только при повторном визите
            continue
        if step.get("tracks") and track and track not in step["tracks"]:      # короткий путь по типу обращения; тип не определён — путь полный
            continue
        if "took" in step and step["took"] != bool(v.took):  # «Доврачебный осмотр» врача — только если он принял пациента сам
            continue
        role = step.get("as_role", card["role"])             # врач заполняет доврачебный осмотр от имени медсестры
        repeat = bool(step.get("repeat")) and track == "chronic"    # хроника: «как в прошлый раз» — из прошлой подписанной карты
        items = []
        for form in _step_forms(db, step, role, pat):
            row = rows.get(form["code"])
            months = None if step.get("readonly") else _period_months(db, step, form, pat)
            if row is None and not step.get("readonly") and create_carried:
                if months:
                    prev = db.scalar(select(VisitForm).where(VisitForm.patient_id == v.patient_id, VisitForm.form_code == form["code"], VisitForm.state == "done",
                                                             VisitForm.updated_at >= now - timedelta(days=months * 30.44)).order_by(VisitForm.updated_at.desc()))
                    if prev:    # срок не истёк — подставить прошлое значение с датой и пометкой
                        row = VisitForm(id=new_id(), visit_id=v.id, patient_id=v.patient_id, form_code=form["code"], form_version=prev.form_version, answers=dict(prev.answers),
                                        state="carried", carried_from=prev.updated_at, role_code=prev.role_code, updated_at=now)
                        db.add(row)
                        db.flush()
            if row is not None and row.form_version != form["version"]:
                form = registry.version(db, form["code"], row.form_version)      # начатое дорабатывается по своей версии
            answers = dict(row.answers) if row else {}
            derived = {}
            for f in form["fields"]:      # «не спрашивать дважды»: ответ другой формы этого визита (ТЗ 6.2.1)
                src = f.get("from")
                if src and "orders" in src and f["code"] not in answers and db.scalar(select(VisitOrder.id).where(VisitOrder.visit_id == v.id, VisitOrder.kind == src["orders"]).limit(1)):
                    answers[f["code"]], derived[f["code"]] = src["value"], "orders"      # исход выводится из плана: направление → «направление к специалисту»
                    continue
                if src and "control" in src:
                    if f["code"] not in answers and not step.get("readonly"):
                        ctl = control_day(db, v)
                        if ctl:
                            answers[f["code"]], derived[f["code"]] = ctl["day"], "control"      # врач видит, откуда дата, и может изменить
                    continue
                srow = rows.get(src["form"]) if src and "form" in src else None
                if not src or "form" not in src or f["code"] in answers or not srow or srow.state in ("refused", "prefilled") or srow.answers.get(src["field"]) is None:
                    continue
                val = srow.answers[src["field"]]
                if "map" in src:
                    val = src["map"].get(val, val)
                if "below" in src:
                    val = src["below"]["then"] if val < src["below"]["lt"] else src["below"]["else"]
                if f.get("options") and val not in {o["code"] for o in f["options"]}:
                    continue                                  # у этой формы такого варианта нет: не подставляется
                answers[f["code"]], derived[f["code"]] = val, src["form"]
            hint = None
            if form["code"] == ROUTING_FORM:
                hint = routing_hint(db, v)
                # Подставляем только при «опасно»: «вне нормы» (например, АД 162/98 у гипертоника) — подсказка, а не очередь вперёд всех.
                if hint["level"] == "danger" and "urgency" not in answers and not step.get("readonly"):
                    answers["urgency"], derived["urgency"] = hint["suggest"], "form.nurse.vitals"     # система предлагает, медсестра может изменить
            own = _own(form, role)
            ro = bool(step.get("readonly")) or (own is not None and not own)
            fctx = form_context(db, v, form)
            if any("control" in (f.get("from") or {}) for f in form["fields"]):
                fctx["ctx.control"] = control_day(db, v)
            run = forms.run(form, answers, pat, None if ro else role, {**ctx, **fctx})
            items.append({"code": form["code"], "version": form["version"], "form": form, "answers": answers, "state": row.state if row else "empty", "readonly": ro, "own": None if ro else own,
                          "carried_from": row.carried_from.isoformat() if row and row.carried_from else None, "role": row.role_code if row else None, "run": run,
                          "source": row.source if row else None, "as_role": step.get("as_role"), "derived": derived, "period_months": months,
                          "valid_until": (row.carried_from + timedelta(days=months * 30.44)).isoformat() if row and row.state == "carried" and row.carried_from and months else None, "info": bookings.info_of(v.application) if form["code"] == bookings.PROBLEM_FORM and v.application else None,
                          "hint": hint, "context": {**fctx, **({"ctx.vitals": ctx["ctx.vitals"]} if hint else {})},
                          "focus": [f["code"] for f in form["fields"] if f["type"] == "section" and said & set(f.get("focus") or [])] or None,
                          "last": _last_out(db, v, form["code"]) if repeat and not ro and (row is None or row.state != "done") else None})
        done = bool(step.get("readonly") or step.get("block")) or all(_item_done(i) for i in items)
        out.append({"code": step["code"], "title": step["title"], "readonly": bool(step.get("readonly")), "block": step.get("block"), "forms": items, "complete": done})
    return out


ROUTING_FORM = "form.nurse.routing"
URGENCY_BY_LEVEL = {"danger": "emergency", "warn": "urgent"}


def routing_hint(db: Session, v: Visit) -> dict:
    """Куда направить пациента по измерениям и тревожным признакам: «опасно» → экстренная помощь, «вне нормы» → неотложная.

    Пороги — справочник dict.vitals.norms (рабочие значения). Система только предлагает; «обычный приём» при опасных
    показателях выбирается с причиной (поле why_normal формы маршрутизации), причина остаётся в записи.
    """
    flags = [f for f in vital_flags(db, v) if f["level"] in URGENCY_BY_LEVEL]
    tri = _rows(db, v.id).get("form.nurse.triage")
    if tri and tri.state != "refused":
        form = registry.version(db, tri.form_code, tri.form_version)
        flags += [{"form": tri.form_code, "field": f["code"], "label": f["label"], "value": YESNO["yes"], "level": "danger"}
                  for f in form["fields"] if f["code"].startswith("rf_") and tri.answers.get(f["code"]) == "yes"]
    level = "danger" if any(f["level"] == "danger" for f in flags) else "warn" if flags else None
    return {"level": level, "suggest": URGENCY_BY_LEVEL.get(level), "flags": flags}


def _context(db: Session, v: Visit) -> dict:
    """Ответы форм визита + ctx.vitals — уровень измерений для условий формы маршрутизации; ctx.today — для проверки дат."""
    out = values(db, v)
    out["ctx.vitals"] = routing_hint(db, v)["level"] or "ok"
    out["ctx.today"] = clock.now().date().isoformat()
    return out


def form_context(db: Session, v: Visit, form: dict) -> dict:
    """Для проверок формы: сегодняшняя дата и, если проверки сравнивают с прошлым (prev_<поле>), — ответы этой формы из
    последней подписанной карты пациента и сколько дней назад (prev_days)."""
    out = {"ctx.today": clock.now().date().isoformat()}
    if "prev_" not in json.dumps(form.get("checks", [])):
        return out
    prev = _last_row(db, v, form["code"])
    if prev:
        out.update({f"prev_{k}": x for k, x in prev.answers.items() if isinstance(x, (int, float)) and not isinstance(x, bool)})
        out["prev_days"] = (clock.now().date() - prev.updated_at.date()).days
    return out


def _find(steps: list[dict], form_code: str) -> tuple[dict, dict]:
    for st in steps:
        for it in st["forms"]:
            if it["code"] == form_code:
                return st, it
    raise NotFound("visits.form_not_in_card", "Этой формы нет в карточке визита для этого пациента.")


def save_form(db: Session, actor: events.Actor, v: Visit, role: str, form_code: str, answers: dict, *, finish: bool = False, refused: bool = False) -> dict:
    """Сохраняет ответы. finish — закрыть форму: только если всё обязательное заполнено. refused — пациент отказался."""
    _editable(v)
    card = card_of(db, v)
    if not card or card["role"] != role:
        raise Forbidden("visits.not_your_stage", "Визит сейчас на другом этапе — заполнять его может другая роль.")
    step, item = _find(compose(db, v, card), form_code)
    if step["readonly"] or item["readonly"]:
        raise Forbidden("visits.readonly", "Эти данные внесла другая роль. Здесь они только для просмотра.")
    form = item["form"]
    known = {f["code"] for f in form["fields"]}
    raw_ok = answers.get("_ok")
    answers = {k: val for k, val in answers.items() if k in known and val not in (None, "")}
    row = _rows(db, v.id).get(form_code)
    # «Перемерил, верно» к проверкам правдоподобия: {код проверки: значение, которое подтверждено}.
    confirm_codes = {c["code"] for c in form.get("checks", []) if c["level"] == "confirm"}
    ok = {**((row.answers.get("_ok") or {}) if row else {}), **(raw_ok if isinstance(raw_ok, dict) else {})}
    ok = {k: x for k, x in ok.items() if k in confirm_codes and isinstance(x, (int, float)) and not isinstance(x, bool)}
    if item["own"] is not None:
        # Ответы на вопросы другой роли не перезаписываются: «один задал — остальные видят ответ» (ТЗ 6.2.1).
        own = set(item["own"])
        answers = {**{k: val for k, val in answers.items() if k in own}, **{k: val for k, val in (row.answers if row else {}).items() if k not in own}}
    role = item.get("as_role") or role
    run = forms.run(form, {**answers, "_ok": ok}, patients.info(db, v.patient_id), role, {**_context(db, v), **form_context(db, v, form)})
    if run["invalid"]:
        blocks = [c for c in run["checks"] if c["level"] == "block"]
        raise DomainError("visits.invalid_answers", "Недопустимое значение. Исправьте отмеченные поля.", fields=run["invalid"],
                          checks=[{"code": c["code"], "fields": c["fields"], "text": c["text"]} for c in blocks])
    if finish and not refused and run["missing"]:
        raise DomainError("visits.form_incomplete", "Заполните обязательные поля — они перечислены.", fields=run["missing"])
    if finish and not refused and run["unconfirmed"]:
        raise DomainError("visits.needs_confirm", "Необычное значение: перемерьте и подтвердите или исправьте.",
                          checks=[{"code": c["code"], "fields": c["fields"], "text": c["text"]} for c in run["checks"] if c["code"] in run["unconfirmed"]])
    row = row or VisitForm(id=new_id(), visit_id=v.id, patient_id=v.patient_id, form_code=form_code, form_version=form["version"])
    row.answers = {k: answers[k] for k in run["visible"] if k in answers}        # ответ скрытого вопроса не хранится
    kept_ok = {c["code"]: c["value"] for c in run["checks"] if c.get("confirmed")}
    if kept_ok:
        row.answers["_ok"] = kept_ok          # подтверждение хранится только для сработавшей проверки и того же значения
    row.state = "refused" if refused else "done" if finish else "draft"
    # «Как в прошлый раз»: отметка источника сохраняется — врач поправил и подтвердил ответы прошлой карты, запись это скажет.
    kept = row.source == LAST_VISIT
    row.carried_from, row.role_code, row.filled_by, row.updated_at, row.source = row.carried_from if kept else None, role, actor.account_id, clock.now(), LAST_VISIT if kept else None
    db.add(row)
    db.flush()
    if finish or refused:
        events.publish(db, events.Event("visits.form_" + row.state, {"form": form_code, "version": form["version"]}, v.node_id, f"visit:{v.id}"), actor)
    return {"state": row.state, "run": run}


def _editable(v: Visit) -> None:
    if v.document_id or v.closed_at:
        raise Conflict("visits.signed", "Визит подписан — изменить его нельзя. Дополнение вносится новой записью.")


def values(db: Session, v: Visit) -> dict:
    """Данные визита для правил и переходов: «<код формы>.<код поля>»; рост и вес — ещё и коротко, для расчётов."""
    out, pat = {}, None
    for code, row in _rows(db, v.id).items():
        if row.state in ("refused", "prefilled"):       # слова пациента, пока медсестра их не подтвердила, в расчёты и правила не идут
            continue
        for k, val in row.answers.items():
            out[f"{code}.{k}"] = val
            if k in ("height", "weight"):
                out[k] = val
        # Расчётные поля (ИМТ, талия/бёдра, пачка-лет) попадают в данные визита: на них ссылаются правила.
        form = registry.version(db, code, row.form_version)
        if pat is None and any("score" in f for f in form["fields"]):
            pat = patients.info(db, v.patient_id)          # итог балльной анкеты зависит от возраста пациента
        for k, val in forms.calc_fields(form, row.answers, pat).items():
            out[f"{code}.{k}"] = val
            out[k] = val
    return out


def facts(db: Session, v: Visit) -> dict:
    """Всё, что видят правила рекомендаций (ТЗ 6.2.4): данные визита + диагнозы, текущая терапия и анализы пациента.

    ctx.dx — диагнозы этого визита и диагнозы на учёте; ctx.dx_visit — только этого визита;
    ctx.rx — МНН, выписанные в подписанных визитах за год (текущая терапия); ctx.rx_group.<группа> — сколько из них в группе;
    lab.<исследование>.<показатель> — последний результат, ….days — сколько дней назад.
    """
    out = values(db, v)
    pat = patients.info(db, v.patient_id)
    visit_dx = [d.code for d in dx_list(db, v.id)]
    out["ctx.dx_visit"] = visit_dx
    out["ctx.dx"] = sorted(set(visit_dx) | set(pat.get("chronic") or []))
    since = clock.now() - timedelta(days=365)
    prev = select(Visit.id).where(Visit.patient_id == v.patient_id, Visit.id != v.id, Visit.document_id.is_not(None), Visit.created_at >= since)
    current = sorted({r.code for r in db.scalars(select(VisitRx).where(VisitRx.visit_id.in_(prev)))})
    out["ctx.rx"] = current
    if registry.exists(db, "dict.inn"):
        d = registry.published(db, "dict.inn")
        atc = {i["code"]: i.get("atc", "") for i in d["items"]}
        for g in d.get("groups", []):
            out[f"ctx.rx_group.{g['code']}"] = sum(1 for c in current if atc.get(c, "").startswith(tuple(g["atc"])))
    out.update(lab_orders.lab_facts(db, v.patient_id))
    out.update(lab_orders.fd_facts(db, v.patient_id))
    out.update(forms.score_facts(out, pat, risk_region(db)))      # score.findrisc.*, score.score2.* — правила прогноза опираются на них
    return out


def risk_region(db: Session) -> str:
    """Регион риска ESC для перекалибровки SCORE2 — из справочника dict.risk.scores (по умолчанию «очень высокий», как Узбекистан в ESC 2021)."""
    return registry.published(db, "dict.risk.scores").get("region", "very_high") if registry.exists(db, "dict.risk.scores") else "very_high"


def _refs(db: Session, rule: dict) -> list[dict]:
    """Ссылки правила на документ и страницу: название и адрес PDF (с #page=N) из dict.protocols."""
    if not rule.get("refs") or not registry.exists(db, "dict.protocols"):
        return []
    d = registry.published(db, "dict.protocols")
    src, protos = {x["code"]: x for x in d.get("sources", [])}, {p["code"]: p for p in d["items"]}
    out = []
    for r in rule["refs"]:
        s = src.get(r["src"])
        p = protos.get(s["protocol"]) if s else None
        if not s or not p:
            continue
        url = p.get("protocol_url") if s["part"] == "protocol" else p.get("standard_url")
        out.append({"src": r["src"], "title": s["title"], "page": r.get("page"), "url": f"{url}#page={r['page']}" if url and r.get("page") else url, "order": d.get("order")})
    return out


def protocols_for(db: Session, code: str, adult: bool) -> list[dict]:
    """Национальный протокол к диагнозу: самый узкий диапазон кодов МКБ; взрослому — сначала взрослые (как в Прототипе, protoFor)."""
    if not registry.exists(db, "dict.protocols"):
        return []
    def key(c: str) -> tuple:
        m = re.match(r"^([A-Z])(\d{2})(?:\.(\d+))?", c.strip().upper())
        return (m.group(1), int(m.group(2)), int((m.group(3) or "0")[:1])) if m else None
    def span(a, b):
        return (ord(b[0]) - ord(a[0])) * 1000 + (b[1] - a[1]) * 10 + (b[2] - a[2])
    k = key(code)
    if not k:
        return []
    d = registry.published(db, "dict.protocols")
    hits = []
    for p in d["items"]:
        best = None
        for lo, hi in p["icd"]:
            a, b = key(lo), key(hi)
            if a and b:
                b = b if "." in hi else (b[0], b[1], 9)
                if a <= k <= b and (best is None or span(a, b) < best):
                    best = span(a, b)
        if best is not None:
            hits.append((best, p))
    if adult and any(not p.get("pediatric") for _, p in hits):
        hits = [(b, p) for b, p in hits if not p.get("pediatric")]
    hits.sort(key=lambda h: (h[0], len(h[1]["title"].get("ru", ""))))
    return [{"code": p["code"], "title": p["title"], "specialty": p.get("specialty"), "protocol_url": p.get("protocol_url"), "standard_url": p.get("standard_url"),
             "note": p.get("note"), "order": d.get("order")} for _, p in hits[:2]]


def visit_protocols(db: Session, v: Visit) -> dict:
    adult = patients.info(db, v.patient_id)["age"] >= 18
    return {d.code: protocols_for(db, d.code, adult) for d in dx_list(db, v.id)}


def _rx_check(drug: dict, pat: dict, vals: dict, dose: str | None = None, freq: int | None = None, adjusted_from: tuple[str, int] | None = None) -> list[dict]:
    """Почему препарат может не подойти этому пациенту: аллергия, беременность, функция почек (СКФ — полосы renal, см. renal.py)."""
    out = []
    hit = patients.allergy_hit(pat["allergies"], drug)
    if hit:
        out.append({"kind": "allergy", "level": "danger", "text": {"ru": f"Аллергия у пациента: {hit}", "uz": f"Bemorda allergiya: {hit}"}})
    if pat.get("pregnant") and drug.get("pregnancy"):
        bad = drug["pregnancy"] == "contra"
        out.append({"kind": "pregnancy", "level": "danger" if bad else "warn",
                    "text": {"ru": "Беременность: противопоказан" if bad else "Беременность: с осторожностью", "uz": "Homiladorlik: mumkin emas" if bad else "Homiladorlik: ehtiyotkorlik bilan"}})
    dose = dose or drug["doses"][0]
    freq = drug.get("freq_per_day", 1) if freq is None else freq
    out += renal.checks(drug, vals, pat, dose, freq, adjusted_from)
    out += drug_registry.check(drug, clock.now().date().isoformat())
    return out


def _taking(db: Session, patient_id: str, visit_id: str) -> list[str]:
    """Что пациент уже принимает: рецепты подписанных визитов за год — длительные (days = 0) и курсы, которые ещё не закончились."""
    since = clock.now() - timedelta(days=365)
    rows = db.execute(select(VisitRx.code, VisitRx.days, Visit.created_at).join(Visit, Visit.id == VisitRx.visit_id)
                      .where(VisitRx.patient_id == patient_id, Visit.id != visit_id, Visit.document_id.is_not(None), Visit.created_at >= since)).all()
    now = clock.now()
    return sorted({c for c, days, at in rows if days == 0 or at + timedelta(days=days) >= now})


def _ix_checks(db: Session, inn: dict, new: list[str], patient_id: str, visit_id: str, extra: list[str] | None = None) -> dict[str, list[dict]]:
    """Взаимодействия (interactions.py) — проверки к каждому препарату: new — выписываемые в визите по порядку; extra — проверяемые
    отдельно (предложения: каждое против выписанного и принимаемого, не друг против друга)."""
    rules = registry.published(db, "dict.inn").get("interactions", [])
    if not rules:
        return {}
    taking = [c for c in _taking(db, patient_id, visit_id) if c in inn and c not in new]
    name = lambda c: inn[c]["latin"]
    out: dict[str, list[dict]] = {}

    def check(drugs: list[dict], only: str | None = None) -> None:
        for p in interactions.pairs(rules, drugs):
            if only and only not in (p["a"], p["b"]):
                continue
            target = only or (p["a"] if p["b"] in taking else p["b"])      # к выписываемому: к позднему из двух или к тому, что вместе с текущей терапией
            other = p["a"] if target == p["b"] else p["b"]
            cur = other in taking
            pre = {"ru": f"{name(other)} (уже принимает)" if cur else name(other), "uz": f"{name(other)} (allaqachon qabul qilmoqda)" if cur else name(other)}
            out.setdefault(target, []).append({"kind": "interaction", "level": p["level"], "with": other, "current": cur, "rule": p["rule"], "basis": p["basis"],
                                               "text": {lang: f"{name(target)} + {pre[lang]}: {p['text'].get(lang) or p['text'].get('ru')}" for lang in ("ru", "uz")}})

    base = [{"code": c, "atc": inn[c].get("atc", ""), "current": False} for c in new if c in inn] + [{"code": c, "atc": inn[c].get("atc", ""), "current": True} for c in taking]
    check(base)
    for c in extra or []:
        if c in inn and c not in new:                 # продолжение текущей терапии — только против нового, не против другой текущей
            check([{"code": c, "atc": inn[c].get("atc", ""), "current": c in taking}] + [b for b in base if b["code"] != c], only=c)
    return out


def danger(db: Session, v: Visit) -> list[dict]:
    """Красные флаги: отмеченные варианты уровня «опасно» в любой заполненной форме визита."""
    out = []
    for code, row in _rows(db, v.id).items():
        form = registry.version(db, code, row.form_version)
        for f in form["fields"]:
            opt = next((o for o in f.get("options", []) if o["code"] == row.answers.get(f["code"])), None)
            if opt and opt.get("level") == "danger":
                out.append({"form": code, "field": f["code"], "label": f["label"], "value": opt["label"]})
    return out


def attention(db: Session, v: Visit) -> list[dict]:
    """«Обратите внимание — данные медсестры»: только вне нормы; каждая строка ведёт в свою форму (ТЗ, Б.2, строка 17)."""
    pat, out = patients.info(db, v.patient_id), []
    for code, row in sorted(_rows(db, v.id).items()):
        if row.state == "refused":
            continue
        form = registry.version(db, code, row.form_version)
        run = forms.run(form, row.answers, pat)
        fields = {f["code"]: f for f in form["fields"]}
        for fc in run["abnormal"]:
            f = fields[fc]
            val = row.answers[fc]
            opts = {o["code"]: o for o in f.get("options", [])}
            if f["type"] == "yesno":
                shown = YESNO.get(val, val)
            elif isinstance(val, list):
                shown = [opts[x]["label"] if x in opts else x for x in val]
            else:
                shown = opts[val]["label"] if val in opts else val
            level = opts[val].get("level", "warn") if not isinstance(val, list) and val in opts else "warn"
            out.append({"form": code, "field": fc, "label": f["label"], "value": shown, "level": level})
        out += [{"form": code, "field": None, "label": form["title"], "value": r["text"], "level": "danger" if r["level"] == "bad" else "warn"} for r in run["results"] if r["level"] != "ok"]
    if pat["allergies"]:      # аллергия видна врачу не только в шапке: она в блоке «Обратите внимание» (ТЗ, Б.2, строка 17)
        out.insert(0, {"form": None, "field": None, "label": {"ru": "Аллергия", "uz": "Allergiya"}, "value": ", ".join(pat["allergies"]), "level": "danger"})
    return vital_flags(db, v) + out


def _level(val: float, lo: float | None, hi: float | None, dlo: float | None, dhi: float | None) -> str | None:
    if (dlo is not None and val < dlo) or (dhi is not None and val >= dhi):
        return "danger"
    if (lo is not None and val < lo) or (hi is not None and val >= hi):
        return "warn"
    return None


def vital_flags(db: Session, v: Visit) -> list[dict]:
    """Оценка измерений по таблице норм «возраст → границы» (справочник dict.vitals.norms): что вне нормы и насколько.

    Нормы — данные: взрослым — пороги «внимание» и «опасно»; детям — границы по возрасту. Значения рабочие, из Прототипа.
    """
    if not registry.exists(db, "dict.vitals.norms"):
        return []
    norms, pat, vals, out = registry.published(db, "dict.vitals.norms"), patients.info(db, v.patient_id), values(db, v), []

    def put(field: str, title: dict, val, level: str | None, norm: str) -> None:
        if level:
            form, _, code = field.rpartition(".")
            out.append({"form": form, "field": code, "label": title, "value": val, "level": level, "norm": norm})

    num = lambda x: x if isinstance(x, (int, float)) and not isinstance(x, bool) else None
    adult = {it["code"]: it for it in norms["adult"]["items"]}
    child = norms.get("child", {})
    is_child = pat["age"] <= child.get("age_max", -1)
    limits: dict[str, tuple] = {}
    if is_child:
        band = next((b for b in child["bands"] if b["age_from"] <= pat["age"] < b["age_to"]), None)
        f = child["levels"]
        rule = child["sys"]["min_by_age"]
        sys_max = next(m["value"] for m in child["sys"]["max"] if pat["age"] < m.get("age_lt", 10 ** 6) and pat["age"] >= m.get("age_gte", 0))
        ranges = {"sys": (max(rule["floor"], rule["base"] + rule["per_year"] * pat["age"]), sys_max), "dia": (child["dia"]["min"], child["dia"]["max"])}
        if band:
            ranges.update({k: (band[k]["min"], band[k]["max"]) for k in ("hr", "rr")})
        # У детей верхняя граница включительна: «выше max» — поэтому сравнение со следующим значением.
        limits = {k: (lo, hi, lo * f["danger_low_factor"], hi * f["danger_high_factor"]) for k, (lo, hi) in ranges.items()}
    for code, it in adult.items():
        val = num(vals.get(it["field"]))
        if val is None:
            continue
        if code in limits:
            lo, hi, dlo, dhi = limits[code]
            level = "danger" if val < dlo or val > dhi else "warn" if val < lo or val > hi else None
            put(it["field"], it["title"], val, level, f"{lo:g}–{hi:g}")
        else:
            level = _level(val, it.get("warn_lt"), it.get("warn_gte"), it.get("danger_lt"), it.get("danger_gte"))
            lo, hi = it.get("warn_lt", it.get("danger_lt")), it.get("warn_gte", it.get("danger_gte"))
            put(it["field"], it["title"], val, level, f"{lo:g}–{hi:g}" if lo is not None and hi is not None else f"< {hi:g}" if hi is not None else f"≥ {lo:g}")
    if not is_child and num(vals.get("height")) and num(vals.get("weight")):
        bmi = round(vals["weight"] / (vals["height"] / 100) ** 2, 1)
        cat = next((b for b in norms.get("bmi", {}).get("adult", []) if bmi >= b.get("gte", 0) and bmi < b.get("lt", 10 ** 6)), None)
        if cat and cat["code"] != "normal":
            out.append({"form": "form.nurse.anthropometry", "field": "bmi", "label": cat["title"], "value": bmi, "level": "warn", "norm": ""})
    return out


def state_data(db: Session, v: Visit) -> dict:
    card = card_of(db, v)
    steps = compose(db, v, card, create_carried=False) if card else []
    return {**values(db, v), "card.complete": "yes" if all(s["complete"] for s in steps) else None,
            "visit.danger": "yes" if danger(db, v) else "no", "visit.dx": "yes" if dx_list(db, v.id) else None, "visit.signed": "yes" if v.document_id else None, "visit.kind": v.kind}


def create(db: Session, actor: events.Actor, role: str, *, patient_id: str, purpose: str, booking: Booking | None = None, took: bool = False, track: str | None = None) -> Visit:
    """Приём пациента: визит создаётся на первом этапе маршрута и сразу передаётся дальше, если роль это может.

    Пациента, записавшегося онлайн, регистратура не принимает (booked_online); его принимает медсестра — визит сразу на её этапе, с заявкой пациента.
    """
    pat = patients.info(db, patient_id)
    if db.scalar(select(Visit.id).where(Visit.patient_id == patient_id, Visit.closed_at.is_(None))):
        raise Conflict("visits.already_open", "У пациента уже есть незавершённый визит. Откройте его в очереди.")
    if booking is None and bookings.waiting_online_today(db, patient_id):
        raise Conflict("visits.booked_online", "Пациент записался онлайн на сегодня: его принимает медсестра, регистратура не нужна.")
    if track is not None and track not in TRACKS:
        raise DomainError("visits.bad_track", "Выберите тип обращения: острое, хроническое или профилактика.")
    route = registry.published(db, ROUTE)
    online = booking is not None and booking.source == "online"
    now = clock.now()
    v = Visit(id=new_id(), patient_id=patient_id, node_id=pat["node_id"], route_code=ROUTE, route_version=route["version"], stage=route["stages"][2 if took else 1 if online else 0], stage_since=now, took=took,
              purpose=purpose.strip()[:500], created_at=now, created_by=actor.account_id, booking_id=booking.id if booking else None,
              application=booking.application if online else None, urgent=bool(booking and booking.urgent), track=track)
    db.add(v)
    db.flush()
    events.publish(db, events.Event("visits.created", {"stage": v.stage, "patient_id": v.patient_id}, v.node_id, f"visit:{v.id}"), actor)
    if online:
        bookings.prefill(db, v, booking.application or {})
        return v
    if took:
        return v
    nxt = next((t["to"] for t in route["transitions"] if t["from"] == v.stage and role in t["who"]), None)
    if nxt:
        move(db, actor, v, role, nxt)
    return v


def kind_out(db: Session, v: Visit) -> dict:
    """Первичный или повторный: выбирает врач, система только предлагает (по наличию прошлых подписанных карт)."""
    return {"options": ["first", "repeated"], "value": v.kind, "suggested": "repeated" if documents.of_patient(db, v.patient_id) else "first"}


# ── Тип обращения: острое / хроническое / профилактика ──
# Определяется у медсестры (система предлагает по цели визита, жалобам и диспансерному учёту), врач может изменить.
# Тип меняет только глубину опроса (шаги с «tracks» в карточке); тревожные признаки, скрининги, диагноз, план и подпись
# от типа не зависят — схема карточки не позволяет пометить их «tracks».
TRACKS = ("acute", "chronic", "prevent")
PURPOSE_TRACK = (("acute", {"acute", "exac", "doc"}), ("chronic", {"disp", "ctrl", "res", "rx"}), ("prevent", {"prof"}))


def track_suggest(db: Session, v: Visit, rows: dict[str, VisitForm] | None = None) -> tuple[str | None, str | None]:
    """Подсказка системы и её основание: цель визита у медсестры → жалобы → диспансерный учёт. Острое важнее: при «обострение + контроль» опрос полнее."""
    row = (rows if rows is not None else _rows(db, v.id)).get(bookings.PROBLEM_FORM)
    a = row.answers if row is not None and row.state != "refused" else {}
    purposes = set(a.get("purpose") or [])
    for track, codes in PURPOSE_TRACK:
        if purposes & codes:
            return track, "purpose"
    if a.get("complaints"):
        return "acute", "complaints"
    if care.dispensary_of(db, v.patient_id):
        return "chronic", "dispensary"
    return None, None


def track_of(db: Session, v: Visit) -> str | None:
    """Действующий тип: выбранный, иначе подсказка системы; None — путь полный."""
    return v.track or track_suggest(db, v)[0]


def track_out(db: Session, v: Visit) -> dict:
    suggested, why = track_suggest(db, v)
    return {"options": list(TRACKS), "value": v.track, "suggested": suggested, "why": why, "dispensary": [d["icd"] for d in care.dispensary_of(db, v.patient_id)]}


def set_track(db: Session, v: Visit, value: str | None) -> dict:
    _editable(v)
    if value is not None and value not in TRACKS:
        raise DomainError("visits.bad_track", "Выберите тип обращения: острое, хроническое или профилактика.")
    v.track = value
    if value == "chronic" and v.kind is None and documents.of_patient(db, v.patient_id):
        v.kind = "repeated"         # хроника на контроле с прошлыми картами — повторный визит: сразу появляется «Динамика»
    db.flush()
    return track_out(db, v)


def nurse_complaints(rows: dict[str, VisitForm]) -> set[str]:
    """Жалобы, отмеченные медсестрой. При остром обращении разделы большой анкеты жалоб с этими кодами в «focus» открываются первыми."""
    row = rows.get(bookings.PROBLEM_FORM)
    return set((row.answers.get("complaints") or []) if row is not None and row.state != "refused" else [])


# ── Хроника: «как в прошлый раз» ──
LAST_VISIT = "last_visit"


def _last_row(db: Session, v: Visit, form_code: str) -> VisitForm | None:
    """Ответы этой формы из последней подписанной карты пациента (заполненные, не отказ)."""
    signed = select(Visit.id).where(Visit.patient_id == v.patient_id, Visit.id != v.id, Visit.document_id.is_not(None))
    return db.scalar(select(VisitForm).where(VisitForm.visit_id.in_(signed), VisitForm.form_code == form_code, VisitForm.state == "done").order_by(VisitForm.updated_at.desc()))


def _last_out(db: Session, v: Visit, form_code: str) -> dict | None:
    prev = _last_row(db, v, form_code)
    return {"date": prev.updated_at.isoformat(), "n": len(prev.answers)} if prev and prev.answers else None


def repeat_last(db: Session, actor: events.Actor, v: Visit, role: str, form_code: str) -> dict:
    """Подставляет ответы прошлой подписанной карты как черновик: врач сверяет, правит изменившееся и закрывает форму сам.

    Только для шагов с «repeat» при хроническом обращении (жалобы, анамнез заболевания). Осмотр не копируется никогда: его делают заново.
    Уже введённое в этом визите важнее прошлого.
    """
    _editable(v)
    card = card_of(db, v)
    if not card or card["role"] != role:
        raise Forbidden("visits.not_your_stage", "Визит сейчас на другом этапе — заполнять его может другая роль.")
    _, item = _find(compose(db, v, card), form_code)
    if not item.get("last"):
        raise DomainError("visits.no_last", "Прошлой подписанной карты с этой формой нет — или форма здесь не повторяется.")
    prev = _last_row(db, v, form_code)
    form = item["form"]
    row = _rows(db, v.id).get(form_code)
    answers = {**{k: val for k, val in prev.answers.items() if k in {f["code"] for f in form["fields"]}}, **(row.answers if row else {})}
    run = forms.run(form, answers, patients.info(db, v.patient_id), role, _context(db, v))
    row = row or VisitForm(id=new_id(), visit_id=v.id, patient_id=v.patient_id, form_code=form_code, form_version=form["version"])
    row.answers = {k: answers[k] for k in run["visible"] if k in answers}
    row.state, row.source, row.carried_from, row.role_code, row.filled_by, row.updated_at = "draft", LAST_VISIT, prev.updated_at, role, actor.account_id, clock.now()
    db.add(row)
    db.flush()
    events.publish(db, events.Event("visits.form_repeated", {"form": form_code, "from": prev.visit_id}, v.node_id, f"visit:{v.id}"), actor)
    return {"state": row.state, "answers": row.answers, "run": run, "carried_from": row.carried_from.isoformat()}


# ── Профилактика: чек-лист по полу и возрасту ──
def prevent_checklist(db: Session, v: Visit, card: dict) -> list[dict]:
    """Что положено этому пациенту на профилактическом приёме и что уже сделано.

    Измерения (card.checklist) и анкеты скрининга по полу и возрасту — по формам визита; исследования программ скрининга —
    назначено сейчас / ещё действительно / пора; прививки ребёнка — просроченные и ближайшие. Ничего не назначает само: только показывает.
    """
    pat, rows, out = patients.info(db, v.patient_id), _rows(db, v.id), []
    def form_item(group: str, form: dict) -> dict:
        row = rows.get(form["code"])
        state = {"done": "done", "carried": "fresh", "refused": "refused"}.get(row.state, "due") if row else "due"
        return {"group": group, "code": form["code"], "title": form["title"], "state": state, "date": row.carried_from.isoformat() if row is not None and row.carried_from else None}
    for code in card.get("checklist") or []:
        if registry.exists(db, code) and forms.applies(registry.published(db, code), pat):
            out.append(form_item("measure", registry.published(db, code)))
    for f in sorted((f for f in registry.published_by_prefix(db, "scr.") if not f.get("remote_only") and forms.applies(f, pat)), key=lambda f: f["code"]):
        out.append(form_item("screen", f))
    out += _program_tests(db, v, pat)
    for d in care.vaccines_due(db, v.patient_id):
        out.append({"group": "vaccine", "code": f"{d['vaccine']}.{d['dose_no']}", "title": d["title"], "label": d["label"], "state": d["state"], "date": d["due"]})
    return out


def _program_tests(db: Session, v: Visit, pat: dict) -> list[dict]:
    """Исследования программ скрининга, положенные по полу и возрасту: назначено в этом визите / ещё действительно / пора."""
    if not registry.exists(db, "dict.screening.programs"):
        return []
    titles, now, out = _order_titles(db), clock.now(), []
    kinds = {code: kind for kind, code in titles}
    here = {o.code for o in db.scalars(select(VisitOrder).where(VisitOrder.visit_id == v.id))}
    for prog in registry.published(db, "dict.screening.programs")["items"]:
        if not _program_applies(prog, pat):
            continue
        for oc in prog.get("orders", []):
            if oc not in kinds:
                continue
            months = prog.get("period_months")
            last = db.scalar(select(VisitOrder.created_at).where(VisitOrder.patient_id == v.patient_id, VisitOrder.code == oc, VisitOrder.visit_id != v.id).order_by(VisitOrder.created_at.desc()))
            fresh = bool(months and last and last >= now - timedelta(days=months * 30.44))
            out.append({"group": "test", "code": oc, "title": titles[(kinds[oc], oc)], "program": prog["title"], "state": "ordered" if oc in here else "fresh" if fresh else "due",
                        "date": last.isoformat() if last and fresh else None})
    return out


# ── Паспорт пациента: продольная сводка над визитом ──
PASSPORT_N = 4          # сколько последних значений показателя показать в динамике


def _measure_series(db: Session, v: Visit, m: dict) -> list[dict]:
    """Последние значения показателя из форм медсестры по всем визитам пациента (от новых к старым).
    Перенесённые из прошлого визита ответы (carried) не считаются: это то же измерение, а не новое."""
    rows = db.execute(select(VisitForm.answers, Visit.created_at).join(Visit, Visit.id == VisitForm.visit_id)
                      .where(VisitForm.patient_id == v.patient_id, VisitForm.form_code == m["form"], VisitForm.state == "done")
                      .order_by((Visit.id == v.id).desc(), Visit.created_at.desc())).all()          # сегодняшнее измерение — первым
    out = []
    for answers, at in rows:
        vals = [answers.get(f) for f in m["fields"]]
        if all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in vals):
            out.append({"values": vals, "date": at.date().isoformat()})
        if len(out) >= PASSPORT_N:
            break
    return out


def _icd_covered(code: str, ranges: list[str]) -> bool:
    """Код МКБ входит в учётную группу: «I10–I15» — по трём знакам рубрики, «J45» — по префиксу."""
    head = code[:3]
    for r in ranges:
        lo, _, hi = r.replace("-", "–").partition("–")
        if (hi and lo[:3] <= head <= hi[:3]) or (not hi and code.startswith(lo)):
            return True
    return False


def passport(db: Session, v: Visit, card: dict) -> dict | None:
    """Паспорт пациента — то, что врач иначе собирает из старых карт: учёт и хронические диагнозы, длительная терапия,
    динамика давления, ИМТ, глюкозы и ключевых анализов, что просрочено. Что показывать из измерений и анализов — описание (card.passport).

    Не повторяет шапку (аллергия, группа риска) и блок непросмотренных результатов. Ничего не решает: только сводит.
    Нет никаких данных (первое обращение) — None, блок не показывается.
    """
    cfg = card.get("passport") or {}
    pat = patients.info(db, v.patient_id)
    ix = icd.index(db)
    icd_title = ix.title if ix else (lambda c: None)
    disp = care.dispensary_plan(db, v.patient_id)
    on_disp = [d["icd"] for d in disp]
    chronic = [{"code": c, "title": icd_title(c)} for c in pat.get("chronic") or [] if not _icd_covered(c, on_disp)]
    # Диагнозы прошлых подписанных визитов за год (кроме хронических) — последний раз и сколько раз.
    since = clock.now() - timedelta(days=365)
    prev = select(Visit.id).where(Visit.patient_id == v.patient_id, Visit.id != v.id, Visit.document_id.is_not(None), Visit.created_at >= since)
    seen: dict[str, dict] = {}
    for code, at in db.execute(select(VisitDx.code, Visit.created_at).join(Visit, Visit.id == VisitDx.visit_id).where(VisitDx.visit_id.in_(prev)).order_by(Visit.created_at.desc())).all():
        if _icd_covered(code, on_disp) or code in (pat.get("chronic") or []):
            continue
        r = seen.setdefault(code, {"code": code, "title": icd_title(code), "last": at.date().isoformat(), "n": 0})
        r["n"] += 1
    recent = list(seen.values())[:5]
    # Длительная терапия: выписанное «длительно» за год, по МНН — последнее назначение.
    inn = {i["code"]: i for i in registry.published(db, "dict.inn")["items"]} if registry.exists(db, "dict.inn") else {}
    therapy: dict[str, dict] = {}
    for r, at in db.execute(select(VisitRx, Visit.created_at).join(Visit, Visit.id == VisitRx.visit_id).where(VisitRx.visit_id.in_(prev), VisitRx.days == 0).order_by(Visit.created_at.desc(), VisitRx.position)).all():
        if r.code not in therapy:
            d = inn.get(r.code, {})
            therapy[r.code] = {"code": r.code, "title": d.get("title"), "latin": d.get("latin"), "dose": r.dose, "freq": r.freq, "since": at.date().isoformat()}
    measures = []
    for m in cfg.get("measures", []):
        series = _measure_series(db, v, m)
        if series:
            measures.append({"key": m["key"], "title": m["title"], "unit": m.get("unit", ""), "series": series})
    labs = lab_orders.lab_series(db, v.patient_id, cfg.get("labs", []), n=3)
    overdue = [{"kind": "dispensary", "code": d["icd"], "title": d["title"], "date": d["overdue_since"], "n": d["overdue"]} for d in disp if d["overdue"]]
    overdue += [{"kind": "screening", "code": t["code"], "title": t["title"], "program": t["program"]} for t in _program_tests(db, v, pat) if t["state"] == "due"]
    overdue += [{"kind": "vaccine", "code": f"{d['vaccine']}.{d['dose_no']}", "title": d["title"], "label": d["label"], "date": d["due"]} for d in care.vaccines_due(db, v.patient_id) if d["state"] == "overdue"]
    visits_year = db.scalar(select(func.count()).select_from(prev.subquery())) or 0
    last = db.scalar(select(Visit.created_at).where(Visit.patient_id == v.patient_id, Visit.id != v.id, Visit.document_id.is_not(None)).order_by(Visit.created_at.desc()))
    out = {"dispensary": disp, "chronic": chronic, "recent": recent, "therapy": list(therapy.values()), "measures": measures, "labs": labs,
           "overdue": overdue, "pregnant": bool(pat.get("pregnant")), "visits_year": visits_year, "last_visit": last.date().isoformat() if last else None}
    if not any(out[k] for k in ("dispensary", "chronic", "recent", "therapy", "measures", "labs", "overdue", "pregnant", "last_visit")):
        return None
    return out


# ── Хроника: следующий контроль и памятка пациенту ──
FOLLOW_DAYS = (14, 30, 90, 180, 365)
CHANGED_DAYS = 30       # лечение начато или изменено — оценить эффект и переносимость раньше планового срока


def _future_booking(db: Session, patient_id: str) -> Booking | None:
    return db.scalar(select(Booking).where(Booking.patient_id == patient_id, Booking.state == "waiting", Booking.day > bookings.today()).order_by(Booking.day, Booking.time))


def _control_plan(db: Session, v: Visit, disp: list[dict]) -> tuple[int, bool, int]:
    regular = max(1, 365 // max(d["per_year"] for d in disp))
    changed = any((r.reason or {}).get("kind") != "therapy" for r in rx_list(db, v.id))
    return regular, changed, CHANGED_DAYS if changed else regular


def control_day(db: Session, v: Visit) -> dict | None:
    """Дата повторного приёма, которую система подставляет в исход визита: запись на контроль, если она есть;
    иначе — по графику диспансерного наблюдения (лечение изменено — через месяц). Не на учёте и не записан — ничего."""
    b = _future_booking(db, v.patient_id)
    if b:
        return {"day": b.day.isoformat(), "source": "booked"}
    disp = care.dispensary_of(db, v.patient_id)
    if not disp:
        return None
    _, changed, days = _control_plan(db, v, disp)
    return {"day": (bookings.today() + timedelta(days=days)).isoformat(), "source": "changed" if changed else "plan", "days": days, "icd": [d["icd"] for d in disp]}


def next_control(db: Session, v: Visit, days: int | None = None) -> dict | None:
    """Когда пациенту на диспансерном учёте прийти снова: система предлагает, врач выбирает срок и время, запись создаётся одной кнопкой.

    По приказу у нозологии — минимальная частота (АГ — не реже раза в год), поэтому плановый срок — по самой частой нозологии;
    если в этом визите лечение начато или изменено (рецепт не «продолжить»), предлагается контроль через месяц. Решение — за врачом.
    """
    disp = care.dispensary_of(db, v.patient_id)
    if not disp:
        return None
    regular, changed, suggested = _control_plan(db, v, disp)
    days = days if days in (*FOLLOW_DAYS, regular) else suggested
    want = bookings.today() + timedelta(days=days)
    day, times = want, []
    for i in range(15):                          # первый день с этой даты, где есть свободное время
        d = want + timedelta(days=i)
        times = [x["time"] for x in bookings.slots(db, v.node_id, d) if x["free"]]
        if times:
            day = d
            break
    b = _future_booking(db, v.patient_id)
    return {"suggested": suggested, "why": "changed" if changed else "plan", "regular": regular, "days": days, "options": sorted({*FOLLOW_DAYS, regular}),
            "icd": [d["icd"] for d in disp], "day": day.isoformat(), "times": times[:8],
            "booked": {"id": b.id, "day": b.day.isoformat(), "time": b.time} if b else None}


def book_next(db: Session, actor: events.Actor, v: Visit, day: str, time: str) -> dict:
    """Запись на следующий контроль из приёма: обычная запись регистратуры (уведомление пациенту уходит как у любой записи)."""
    from datetime import date as _date
    if not care.dispensary_of(db, v.patient_id):
        raise DomainError("visits.no_dispensary", "Пациент не состоит на диспансерном учёте — запишите его через регистратуру.")
    if _future_booking(db, v.patient_id):
        raise Conflict("visits.next_booked", "Пациент уже записан на следующий приём.")
    try:
        when = _date.fromisoformat(day)
    except ValueError:
        raise DomainError("bookings.bad_time", "Это время недоступно: выберите время из предложенных.") from None
    dx = ", ".join(d["icd"] for d in care.dispensary_of(db, v.patient_id))
    planned = (control_day(db, v) or {}).get("day")
    b = bookings.create(db, actor, patient_id=v.patient_id, day=when, time=time, source="registry", application={"problem": f"Dispanser nazorati ({dx})"})
    _follow_booking(db, v, planned, b.day.isoformat())
    return {"id": b.id, "day": b.day.isoformat(), "time": b.time}


def _follow_booking(db: Session, v: Visit, planned: str | None, booked: str) -> None:
    """Дата повторного приёма идёт за записью, если её не меняли руками: пусто или равна той, что подставила система.
    Дату, которую врач вписал сам, система не трогает — расхождение спросит проверка карты перед подписью."""
    if v.document_id:
        return
    for code, row in _rows(db, v.id).items():
        form = registry.version(db, code, row.form_version)
        for f in form["fields"]:
            if "control" in (f.get("from") or {}) and row.answers.get(f["code"]) in (None, planned):
                row.answers = {**row.answers, f["code"]: booked}
    db.flush()


def memo(db: Session, v: Visit) -> dict | None:
    """Памятка пациенту после приёма, простыми словами: как принимать лекарства, когда прийти, с чем обращаться сразу.

    Тревожные признаки — из справочника dict.memo.warnings по диагнозам визита. Пустая памятка не отправляется.
    """
    inn = {i["code"]: i for i in registry.published(db, "dict.inn")["items"]} if registry.exists(db, "dict.inn") else {}
    warn = registry.published(db, "dict.memo.warnings")["items"] if registry.exists(db, "dict.memo.warnings") else []
    codes = [d.code for d in dx_list(db, v.id)]
    b = _future_booking(db, v.patient_id)
    out = {}
    for lang in ("uz", "ru"):
        L = {"uz": ("Dorilar", "Keyingi nazorat", "Darhol murojaat qiling", "soat"), "ru": ("Лекарства", "Следующий контроль", "Обращайтесь сразу", "в")}[lang]
        lines = []
        rx = rx_list(db, v.id)
        if rx:
            lines.append(f"{L[0]}:")
            for r in rx:
                drug = inn.get(r.code, {})
                name = (drug.get("title") or {}).get(lang) if lang == "ru" else None
                sig = (r.signa.get(lang) or r.signa.get("ru") or "") if isinstance(r.signa, dict) else str(r.signa or "")
                lines.append(f"• {name or drug.get('latin') or r.code} {r.dose} — {sig}".rstrip(" —"))
        if b:
            lines.append(f"{L[1]}: {b.day.strftime('%d.%m.%Y')}, {L[3]} {b.time}")
        for w in warn:
            if any(c.startswith(tuple(w["icd"])) for c in codes):
                lines.append(f"{L[2]}: {w['text'][lang]}")
        if not lines:
            return None
        out[lang] = "\n".join(lines)
    return out


def memo_channel(db: Session, patient_id: str) -> str | None:
    """Куда ушла памятка: telegram / cabinet; None — у пациента нет кабинета (памятку врач отдаёт распечаткой или на словах)."""
    from dmd.modules.cabinet import contract as cabinet
    ch = cabinet.channels(db, [patient_id]).get(patient_id)
    return None if not ch else "telegram" if ch["telegram"] else "cabinet"


def set_kind(db: Session, v: Visit, value: str) -> dict:
    _editable(v)
    if value not in ("first", "repeated"):
        raise DomainError("visits.bad_kind", "Выберите: первичный или повторный визит.")
    v.kind = value
    db.flush()
    return kind_out(db, v)


def dynamics(db: Session, v: Visit) -> dict | None:
    """Повторный визит: что было в прошлый раз — диагнозы, назначения, жалобы; врач сверяет динамику."""
    docs = documents.of_patient(db, v.patient_id)
    if not docs:
        return None
    last = docs[-1]
    c = last["content"]
    complaints = next((f for f in c["forms"] if f["code"] == "form.doctor.complaints"), None)
    return {"signed_at": last["signed_at"], "dx": c.get("dx", []), "orders": c.get("orders", []), "rx": c.get("rx", []),
            "complaints": {"answers": complaints["answers"], "form": complaints["form"]} if complaints else None}


def no_show(db: Session, actor: events.Actor, v: Visit) -> Visit:
    """Пациент не явился: визит закрывается, у медсестры и врача его больше нет. Если приём уже начат — это уже не неявка."""
    if v.closed_at or v.document_id:
        raise Conflict("visits.closed", "Визит уже закрыт.")
    if db.scalar(select(VisitForm.id).where(VisitForm.visit_id == v.id, VisitForm.state.in_(("draft", "done", "refused")))):
        raise Conflict("visits.already_started", "Приём уже начат — неявку отметить нельзя.")
    old, v.stage, v.stage_since, v.closed_at = v.stage, "no_show", clock.now(), clock.now()
    db.flush()
    events.publish(db, events.Event("visits.stage_changed", {"from": old, "to": v.stage, "branched": None, "notify": [], "patient_id": v.patient_id}, v.node_id, f"visit:{v.id}"), actor)
    return v


def move(db: Session, actor: events.Actor, v: Visit, role: str, to: str) -> dict:
    """Переход по маршруту. Нельзя — ответ говорит, чего не хватает и где (ТЗ: кнопка сама объясняет)."""
    res = routes.check(route_of(db, v), frm=v.stage, to=to, role=role, data=state_data(db, v))
    if not res["allowed"]:
        if res["reason"] == "wrong_role":
            raise Forbidden("visits.wrong_role", "Этот переход выполняет другая роль.", who=res.get("who"))
        if res["reason"] == "missing_fields":
            raise DomainError("visits.not_ready", "Визит не готов к передаче: заполните недостающее.", missing=res["missing"], steps=incomplete_steps(db, v))
        raise DomainError("visits.no_transition", "Такого перехода в маршруте нет.")
    old, v.stage, v.stage_since = v.stage, res["to"], clock.now()
    if res["urgent"]:
        v.urgent = True     # красный флаг, неотложный или экстренный маршрут: пациент идёт вне очереди
    db.flush()
    events.publish(db, events.Event("visits.stage_changed", {"from": old, "to": v.stage, "branched": res["branched"], "notify": res["notify"], "patient_id": v.patient_id}, v.node_id, f"visit:{v.id}"), actor)
    return res


def incomplete_steps(db: Session, v: Visit) -> list[dict]:
    card = card_of(db, v)
    return [{"step": s["code"], "title": s["title"], "forms": [{"code": i["code"], "missing": i["run"]["missing"], "confirm": "patient" if i["state"] == "prefilled" else None} for i in s["forms"] if not _item_done(i)]}
            for s in (compose(db, v, card, create_carried=False) if card else []) if not s["complete"]]


def CARD_ROLES(db: Session) -> set[str]:
    """Роли, у которых в маршруте визита есть своя карточка."""
    return {registry.published(db, c)["role"] for c in registry.published(db, ROUTE).get("cards", {}).values()}


def take(db: Session, actor: events.Actor, v: Visit, roles: list[str]) -> Visit:
    """Врач принимает пациента, который ждёт медсестру: доврачебный осмотр тогда заполняет он сам, у медсестры пациента больше нет."""
    route = route_of(db, v)
    nurse_stage, doctor_stage = route["stages"][1], route["stages"][2]
    card = card_of(db, v, doctor_stage)
    if not card or card["role"] not in roles:
        raise Forbidden("visits.wrong_role", "Принять пациента без медсестры может врач.")
    if v.stage != nurse_stage or v.closed_at:
        raise Conflict("visits.cannot_take", "Пациента можно принять самому, пока он ждёт медсестру.")
    old, v.stage, v.stage_since, v.took = v.stage, doctor_stage, clock.now(), True
    db.flush()
    events.publish(db, events.Event("visits.stage_changed", {"from": old, "to": v.stage, "branched": None, "notify": [], "took": True, "patient_id": v.patient_id}, v.node_id, f"visit:{v.id}"), actor)
    return v


def today_list(db: Session, node_ids: list[str] | None) -> list[dict]:
    """Список регистратуры за сегодня: где сейчас каждый пациент (у регистратуры, у медсестры, у врача, передан на экстренную помощь, принят, не явился)."""
    day = bookings.today()
    q = select(Visit).order_by(Visit.created_at)
    if node_ids is not None:
        q = q.where(Visit.node_id.in_(node_ids))
    out = []
    for v in db.scalars(q):
        if bookings.local_day(v.created_at) != day and v.closed_at is not None:      # прежние дни — только то, что ещё не закрыто
            continue
        pat = patients.info(db, v.patient_id)
        out.append({"id": v.id, "state": v.stage, "urgent": v.urgent, "purpose": v.purpose, "signed": v.document_id is not None, "booking": bookings.of_visit(db, v),
                    "patient": {k: pat[k] for k in ("id", "full_name", "sex", "age")}})
    return out


def _priority(db: Session, pat: dict) -> list[str]:
    """Приоритет в очереди (прил. 13 п. 4, прил. 14 п. 10): явные признаки из карты + беременность и возраст (порог — в справочнике)."""
    cfg = registry.published(db, "dict.queue.priority") if registry.exists(db, "dict.queue.priority") else {}
    out = set(pat.get("priority") or [])
    if pat.get("pregnant"):
        out.add("pregnant")
    if pat.get("age", 0) >= cfg.get("elderly_age", 65):
        out.add("elderly")
    return sorted(out)


def queue(db: Session, node_ids: list[str] | None, roles: list[str], *, with_nurse: bool = False, everyone: bool = False) -> list[dict]:
    """Очередь роли: кто ждёт, сколько, что срочно. Срочные — первыми, дальше по времени ожидания."""
    q = select(Visit).where(Visit.closed_at.is_(None))
    if node_ids is not None:
        q = q.where(Visit.node_id.in_(node_ids))
    out, now = [], clock.now()
    for v in db.scalars(q):
        card = card_of(db, v)
        mine = bool(card) and card["role"] in roles
        # Врач может принять и того, кто ещё ждёт медсестру («можно принять самому»): такие строки — только по запросу with=nurse.
        takeable = with_nurse and not mine and v.stage == route_of(db, v)["stages"][1] and (dc := card_of(db, v, route_of(db, v)["stages"][2])) is not None and dc["role"] in roles
        if not (mine or takeable or everyone):
            continue
        pat = patients.info(db, v.patient_id)
        wait = int((now - v.stage_since).total_seconds() // 60)
        sla = min((t["sla_minutes"] for t in route_of(db, v)["transitions"] if t["from"] == v.stage and t.get("sla_minutes")), default=None)
        out.append({"id": v.id, "can_take": takeable, "stage": v.stage, "urgent": v.urgent, "purpose": v.purpose, "wait_minutes": wait, "sla_minutes": sla, "wait_exceeded": bool(sla and wait > sla),
                    "priority": _priority(db, pat), "track": track_of(db, v), "track_set": v.track is not None,     # тип обращения: врач видит его ещё в очереди
                    "booked": (bookings.of_visit(db, v) or {}).get("source"), "time": (bookings.of_visit(db, v) or {}).get("time"),
                    "patient": {k: pat[k] for k in ("id", "full_name", "sex", "age", "allergies", "risk_group")}})
    if any(r in CARD_ROLES(db) for r in roles) and not everyone:     # онлайн-записи на сегодня: пациента ещё не приняли, но ждут и медсестра, и врач
        out += bookings.queue_items(db, node_ids)
    return sorted(out, key=lambda x: (not x["urgent"], not x.get("priority"), -x["wait_minutes"], x.get("time") or ""))


# ── История амбулаторных карт перед визитом (ТЗ 7.1 А) ──

def history(db: Session, v: Visit) -> dict:
    cfg = (card_of(db, v) or {}).get("history", {})      # карточка без раздела history (экстренный путь) просмотра не требует
    docs = documents.of_patient(db, v.patient_id)                         # от старой к новой
    full = cfg.get("full", 3)
    names: dict[str, str] = {}

    def org_name(node_id: str | None) -> str | None:          # учреждение — для шапки листа карты (в снимке записи только id узла)
        if node_id and node_id not in names:
            try:
                names[node_id] = org.node_info(db, node_id)["name"]
            except NotFound:
                names[node_id] = ""
        return names.get(node_id) or None if node_id else None

    items = [{"id": d["id"], "signed_at": d["signed_at"], "group": d["signed_at"][:7], "full": i >= len(docs) - full,
              "org": org_name((d["content"].get("visit") or {}).get("node_id")),
              "content": d["content"], "signature": d["signature"], "intact": d["intact"]} for i, d in enumerate(docs)]
    required = bool(cfg.get("require_seen")) and bool(docs)
    return {"items": items, "full": full, "required": required, "seen": v.history_seen_at is not None, "can_open": not required or v.history_seen_at is not None}


def mark_history_seen(db: Session, actor: events.Actor, v: Visit) -> None:
    if v.history_seen_at is None:
        v.history_seen_at, v.history_seen_by = clock.now(), actor.account_id
        db.flush()
        events.publish(db, events.Event("visits.history_seen", {"cards": len(documents.of_patient(db, v.patient_id))}, v.node_id, f"visit:{v.id}"), actor)


def require_history(db: Session, v: Visit) -> None:
    if "history" not in (card_of(db, v) or {}):
        return
    h = history(db, v)
    if not h["can_open"]:
        raise Conflict("visits.history_required", "Сначала просмотрите историю амбулаторных карт пациента до конца.", cards=len(h["items"]))


# ── Диагноз ──

def dx_list(db: Session, visit_id: str) -> list[VisitDx]:
    return list(db.scalars(select(VisitDx).where(VisitDx.visit_id == visit_id).order_by(VisitDx.position)))


def _sex_rule(db: Session, code: str) -> str | None:
    if not registry.exists(db, "dict.dx.sex"):
        return None
    for it in registry.published(db, "dict.dx.sex")["items"]:
        if code == it["code"] or (it.get("match") == "prefix" and code.startswith(it["code"])):
            return it["sex"]
    return None


def dx_search(db: Session, v: Visit, q: str) -> list[dict]:
    """Поиск по МКБ-10: по коду («j069»), латинице, кириллице, русскому названию; несколько слов — все должны встретиться.
    Диагноз не по полу не скрывается, а помечается с причиной (ТЗ, Б.2, строка 26). Рубрика с подрубриками (group) и код вне
    перечня DMED (dmed=false) не запрещены — помечаются: решает врач."""
    ix = icd.index(db)
    if not ix:
        return []
    pat = patients.info(db, v.patient_id)
    out = []
    for it in ix.search(q, skip={d.code for d in dx_list(db, v.id)}):
        sex = _sex_rule(db, it["code"])
        par = ix.by_code.get(it.get("parent") or "")
        out.append({"code": it["code"], "title": icd.display(it), "allowed": sex in (None, pat["sex"]), "only_sex": sex if sex not in (None, pat["sex"]) else None,
                    "group": bool(it.get("group")), "dmed": it.get("dmed", True), "dual": it.get("dual"), "age_note": dx_age_note(db, it["code"], pat),
                    "parent": {"code": par["code"], "title": icd.display(par)} if par and not it.get("full") else None})
    return out


def dx_frequent(db: Session, v: Visit, account_id: str, limit: int = 10) -> list[dict]:
    """«Мои частые диагнозы»: что этот врач ставил чаще всего за год (у семейного врача 20 диагнозов — это большинство приёмов).
    Пока своих подписанных визитов мало — частые по учреждению. Название — из справочника (на языке интерфейса)."""
    from collections import Counter
    pat = patients.info(db, v.patient_id)
    chosen = {d.code for d in dx_list(db, v.id)}
    ix = icd.index(db)
    titles = ix.by_code if ix else {}
    def top(ids: list[str]) -> Counter:
        if not ids:
            return Counter()
        return Counter(c for c in db.scalars(select(VisitDx.code).where(VisitDx.visit_id.in_(ids))) if c in titles and c not in chosen)
    count, scope = top(documents.visits_signed(db, by=account_id)), "mine"
    if sum(count.values()) < 5:
        count, scope = top(documents.visits_signed(db, node_id=v.node_id)), "clinic"
    out = []
    for code, n in count.most_common():
        sex = _sex_rule(db, code)
        if sex and sex != pat["sex"]:
            continue                                     # не по полу — в частых не показываем
        out.append({"code": code, "title": icd.display(titles[code]), "allowed": True, "only_sex": None, "n": n, "scope": scope})
        if len(out) >= limit:
            break
    return out


def dx_add(db: Session, actor: events.Actor, v: Visit, code: str, kind: str | None = None, suspected: bool = False) -> VisitDx:
    _editable(v)
    ix = icd.index(db)
    title = ix.title(code) if ix else None
    if not title:
        raise DomainError("visits.dx_unknown", "Такого кода нет в справочнике диагнозов.")
    sex = _sex_rule(db, code)
    if sex and sex != patients.info(db, v.patient_id)["sex"]:
        raise DomainError("visits.dx_wrong_sex", "Этот диагноз ставится только пациентам другого пола.", only_sex=sex)
    cur = dx_list(db, v.id)
    if any(d.code == code for d in cur):
        raise Conflict("visits.dx_exists", "Этот диагноз уже выбран.")
    if kind not in (None, "main", "concomitant"):
        raise DomainError("visits.dx_bad_kind", "Вид диагноза: основной или сопутствующий.")
    d = VisitDx(id=new_id(), visit_id=v.id, code=code, title=title, position=len(cur), kind=kind or ("concomitant" if cur else "main"), suspected=bool(suspected))
    db.add(d)
    db.flush()
    return d


def dx_set_kind(db: Session, v: Visit, code: str, kind: str) -> VisitDx:
    """Основной или сопутствующий: основной диагноз один — прежний основной становится сопутствующим."""
    _editable(v)
    if kind not in ("main", "concomitant"):
        raise DomainError("visits.dx_bad_kind", "Вид диагноза: основной или сопутствующий.")
    cur = dx_list(db, v.id)
    d = next((x for x in cur if x.code == code), None)
    if not d:
        raise NotFound("visits.dx_not_chosen", "Этого диагноза нет среди выбранных.")
    if kind == "main":
        for x in cur:
            x.kind = "concomitant"
    d.kind = kind
    db.flush()
    return d


def dx_set_suspected(db: Session, v: Visit, code: str, suspected: bool) -> VisitDx:
    """Подозрение («?») или подтверждённый диагноз. По реестру DMED от этого зависит маршрут: подозрение ставит и направляет
    семейный врач, подтверждает — специалист."""
    _editable(v)
    d = next((x for x in dx_list(db, v.id) if x.code == code), None)
    if not d:
        raise NotFound("visits.dx_not_chosen", "Этого диагноза нет среди выбранных.")
    d.suspected = bool(suspected)
    c = d.clinical
    if c:                                   # строка реестра с тем же «?» — у неё свой маршрут
        d.clinical = icd_variants.choose(db, code, c["base"], c["segs"], c.get("values") or {}, d.suspected)
    db.flush()
    return d


def dx_out(d: VisitDx) -> dict:
    c = d.clinical
    return {"code": d.code, "title": d.title, "kind": d.kind, "suspected": bool(d.suspected),
            "clinical": {"uz": c["uz"], "cyr": c["cyr"], "base": c["base"], "segs": c["segs"], "values": c.get("values", {})} if c else None}


def dx_set_clinical(db: Session, v: Visit, code: str, choice: dict | None) -> VisitDx:
    """Клиническая формулировка диагноза из реестра DMED (сборщик); None — убрать."""
    _editable(v)
    d = next((x for x in dx_list(db, v.id) if x.code == code), None)
    if not d:
        raise NotFound("visits.dx_not_chosen", "Этого диагноза нет среди выбранных.")
    d.clinical = None if choice is None else icd_variants.choose(db, code, choice["base"], choice["segs"], choice.get("values") or {}, bool(d.suspected))
    db.flush()
    return d


def dx_route(db: Session, v: Visit, code: str) -> dict | None:
    """Подсказка маршрута выбранного диагноза (проект реестра DMED, не правило)."""
    d = next((x for x in dx_list(db, v.id) if x.code == code), None)
    if not d:
        raise NotFound("visits.dx_not_chosen", "Этого диагноза нет среди выбранных.")
    return icd_variants.route_hint(db, code, bool(d.suspected), d.clinical)


def dx_remove(db: Session, v: Visit, code: str) -> None:
    _editable(v)
    for d in dx_list(db, v.id):
        if d.code == code:
            db.delete(d)
    db.flush()


# ── План: предложения с причиной и назначения ──

def _order_titles(db: Session) -> dict[tuple[str, str], dict]:
    out = {}
    if registry.exists(db, "dict.orders"):
        out.update({(it["group"], it["code"]): it["title"] for it in registry.published(db, "dict.orders")["items"]})
    if registry.exists(db, "dict.specialists"):
        out.update({("referral", it["code"]): it["title"] for it in registry.published(db, "dict.specialists")["items"]})
    if registry.exists(db, "dict.education"):  # темы обучения пациента — предлагаются по проблемам, с причиной (ТЗ, Б.1, строка 14)
        out.update({("education", it["code"]): it["title"] for it in registry.published(db, "dict.education")["items"]})
    ix = icd.index(db)                         # подсказка диагноза — тоже предложение с причиной (ТЗ, Б.2, строка 25)
    if ix:
        out.update({("dx", it["code"]): icd.display(it) for it in ix.items})
    return out


def _program_applies(prog: dict, pat: dict) -> bool:
    a = prog.get("applies", {})
    if "sex" in a and a["sex"] != pat["sex"]:
        return False
    if "ages" in a:
        return pat["age"] in a["ages"]
    return a.get("age_min", pat["age"]) <= pat["age"] <= a.get("age_max", pat["age"])


def suggestions(db: Session, v: Visit) -> list[dict]:
    """Что предложить в план и почему (ТЗ, Б.2, строка 29; 7.1 Б): по ответам опросников, по правилам, по полу и возрасту.

    Предложение всегда сопровождается причиной. Исследование программы скрининга не предлагается, если срок программы ещё не прошёл.
    """
    pat, vals, titles = patients.info(db, v.patient_id), facts(db, v), _order_titles(db)
    inn = {i["code"]: i for i in registry.published(db, "dict.inn")["items"]} if registry.exists(db, "dict.inn") else {}
    kinds = {code: kind for kind, code in titles if kind not in ("dx", "education")}
    found: dict[tuple[str, str], dict] = {}

    def add(item: dict, reason: dict) -> None:
        raw_kind, code = next(iter(item.items()))
        if raw_kind == "rx":                            # препарат: МНН из справочника, доза и схема — из правила
            drug = inn.get(code["code"]) if isinstance(code, dict) else None
            if not drug:
                return
            dose = code.get("dose") if code.get("dose") in drug["doses"] else drug["doses"][0]
            freq = code.get("freq", drug.get("freq_per_day", 1))
            days = code.get("days", drug.get("days", 0))
            planned = (dose, freq)
            dose, freq = renal.adjust(drug, vals, pat, dose, freq)          # при сниженной СКФ — сразу допустимая схема
            line, signa = rx_line(drug, dose, freq, days)
            s = found.setdefault(("rx", drug["code"]), {"kind": "rx", "code": drug["code"], "title": drug["title"], "latin": drug["latin"], "dose": dose, "freq": freq, "days": days,
                                                         "line": line, "signa": signa, "mode": code.get("mode", "start"), "checks": _rx_check(drug, pat, vals, dose, freq, planned), "reasons": []})
            s["reasons"].append(reason)
            return
        kind = raw_kind if raw_kind in ("referral", "dx", "education") else kinds.get(code, raw_kind)
        if (kind, code) in titles:                       # предлагается только то, что есть в справочниках
            found.setdefault((kind, code), {"kind": kind, "code": code, "title": titles[(kind, code)], "reasons": []})["reasons"].append(reason)

    for code, row in sorted(_rows(db, v.id).items()):
        if row.state == "refused":
            continue
        form = registry.version(db, code, row.form_version)
        for res, src in zip(forms.run(form, row.answers, pat)["results"], [r for r in form.get("result", []) if forms.evaluate(r["when"], row.answers, pat)][:1]):
            for s in src.get("suggest", []):
                add(s, {"kind": "form", "source": code, "text": res["text"]})
    for rule in sorted(registry.published_by_prefix(db, "rule."), key=lambda r: r["code"]):
        if forms.evaluate(rule["when"], vals, pat):
            text = rule.get("explain") or rule.get("title")
            reason = {"kind": "rule", "source": rule["code"], "text": {k: _fill(t, vals) for k, t in text.items()} if isinstance(text, dict) else text,
                      "basis": rule.get("basis"), "refs": _refs(db, rule), "grounds": _grounds(rule, vals, pat)}
            for act in rule["then"]:
                for s in act.get("suggest", []):
                    add(s, reason)
                for topic in act.get("education", []):
                    add({"education": topic}, reason)
    # Диагнозы на учёте — подсказка «продолжается» (Прототип, dxSuggest: «имеющийся диагноз»).
    for code in pat.get("chronic") or []:
        add({"dx": code}, {"kind": "chronic", "source": "patient", "text": {"ru": "диагноз на учёте — продолжается", "uz": "hisobdagi tashxis — davom etmoqda"}})
    # Длительная терапия из прошлых подписанных визитов (выписано «длительно») — «продолжить» (Прототип: «продолжить текущую терапию»).
    since = clock.now() - timedelta(days=365)
    prev = select(Visit.id).where(Visit.patient_id == v.patient_id, Visit.id != v.id, Visit.document_id.is_not(None), Visit.created_at >= since)
    for r in db.scalars(select(VisitRx).where(VisitRx.visit_id.in_(prev), VisitRx.days == 0).order_by(VisitRx.position)):
        if ("rx", r.code) not in found:
            add({"rx": {"code": r.code, "dose": r.dose, "freq": r.freq, "days": 0, "mode": "continue"}},
                {"kind": "therapy", "source": "patient", "text": {"ru": "текущая длительная терапия — продолжить", "uz": "joriy uzoq muddatli davolash — davom ettirish"}})
    if registry.exists(db, "dict.screening.programs"):
        now = clock.now()
        for prog in registry.published(db, "dict.screening.programs")["items"]:
            if not _program_applies(prog, pat):
                continue
            for oc in prog.get("orders", []):
                kind = kinds.get(oc)
                if not kind:
                    continue
                months = prog.get("period_months")
                last = db.scalar(select(VisitOrder.created_at).where(VisitOrder.patient_id == v.patient_id, VisitOrder.code == oc, VisitOrder.visit_id != v.id).order_by(VisitOrder.created_at.desc()))
                if months and last and last >= now - timedelta(days=months * 30.44):
                    continue                              # срок программы не прошёл
                add({kind: oc}, {"kind": "screening", "source": prog["code"], "text": prog["title"], "basis": prog.get("basis"), "sex": pat["sex"], "age": pat["age"]})
    prescribed = {r.code for r in rx_list(db, v.id)}
    chosen = {d.code for d in dx_list(db, v.id)}
    avoided = {(k, c) for rule in registry.published_by_prefix(db, "rule.") if forms.evaluate(rule["when"], vals, pat) for act in rule["then"] for s in act.get("avoid", []) for k, c in s.items()}
    out = []
    for s in found.values():
        if (s["kind"], s["code"]) in avoided:
            continue                                      # правило «не рекомендуется»: подсказка снимается, врач может назначить сам
        if s["kind"] == "rx" and s["code"] in prescribed:
            continue                                      # уже выписан в этом визите
        if s["kind"] == "dx":
            if s["code"] in chosen:
                continue                                  # уже поставлен
            sex = _sex_rule(db, s["code"])
            if sex and sex != pat["sex"]:
                continue                                  # диагноз не по полу не подсказывается
        out.append(s)
    out = _plan_tidy(db, v, out)
    # Препараты одного правила назначаются вместе (старт АГ с двойной комбинации): у каждого — коды напарников.
    by_rule: dict[str, set[str]] = {}
    for s in out:
        if s["kind"] == "rx":
            for r in s["reasons"]:
                if r.get("kind") == "rule":
                    by_rule.setdefault(r["source"], set()).add(s["code"])
    for s in out:
        if s["kind"] == "rx":
            mates = {c for r in s["reasons"] if r.get("kind") == "rule" and len(by_rule.get(r["source"], ())) > 1 for c in by_rule[r["source"]]} - {s["code"]}
            if mates:
                s["together"] = sorted(mates)
    offers = [s["code"] for s in out if s["kind"] == "rx"]
    if offers:                                            # предложенный препарат — против выписанного и уже принимаемого
        ix = _ix_checks(db, inn, [r.code for r in rx_list(db, v.id)], v.patient_id, v.id, extra=offers)
        for s in out:
            if s["kind"] == "rx":
                s["checks"] = s["checks"] + ix.get(s["code"], [])
    if db.scalar(select(VisitOrder.id).where(VisitOrder.visit_id == v.id, VisitOrder.kind == "referral")):
        # Есть направление — повторный приём назначает специалист: врач его не выбирает, а получает дату из записи.
        out.append({"kind": "followup", "code": "spec", "title": {"ru": "Повторный приём — по назначению специалиста", "uz": "Takroriy qabul — mutaxassis tayinlashi boʻyicha"},
                    "reasons": [{"kind": "rule", "source": "referral", "text": {"ru": "Выдано направление к специалисту", "uz": "Mutaxassisga yoʻllanma berilgan"}}]})
    return out


def _plan_tidy(db: Session, v: Visit, out: list[dict]) -> list[dict]:
    """План без лишних анализов.

    1. Поглощение: анализ, который входит в другой предложенный (холестерин — в липидный профиль), не предлагается отдельно;
       его причины переходят к большему анализу («covers» в dict.orders).
    2. Свежий результат: если такой анализ уже сдан и ещё действителен (valid_days каталога) или уже назначен и не готов,
       предложение остаётся с пометкой «fresh» — врач видит дату и по умолчанию не назначает повторно.
    """
    covers = {it["code"]: it.get("covers", []) for it in registry.published(db, "dict.orders")["items"]} if registry.exists(db, "dict.orders") else {}
    labs = {s["code"]: s for s in out if s["kind"] == "lab"}
    gone: set[str] = set()
    for code, s in labs.items():
        for small in covers.get(code, []):
            if small in labs and small != code:
                s["reasons"] += [r for r in labs[small]["reasons"] if r not in s["reasons"]]
                gone.add(small)
    out = [s for s in out if not (s["kind"] == "lab" and s["code"] in gone)]
    fresh = lab_orders.fresh_lab(db, v.patient_id, exclude_visit=v.id)
    for big, smalls in covers.items():                    # сданный липидный профиль закрывает и холестерин
        for small in smalls:
            if big in fresh and small not in fresh:
                fresh[small] = fresh[big]
    for s in out:
        if s["kind"] == "lab" and s["code"] in fresh:
            s["fresh"] = fresh[s["code"]]
    return out


def _fill(text: str, vals: dict) -> str:
    """Подстановка фактических значений: «ИМТ {bmi:.1}» → «ИМТ 30,9»."""
    def one(m: re.Match) -> str:
        val = vals.get(m.group(1))
        if val is None:
            return "?"
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            digits = int(m.group(2)) if m.group(2) else None
            return (f"{val:.{digits}f}" if digits is not None else f"{val:g}").replace(".", ",")
        return str(val)
    return re.sub(r"\{([\w.]+)(?::\.(\d))?\}", one, text)


def _grounds(rule: dict, vals: dict, pat: dict) -> list[dict]:
    """Какие основания правила сработали у этого пациента и с какими значениями (ТЗ, Б.1, строка 13)."""
    return [{lang: _fill(g["text"][lang], vals) for lang in g["text"]} for g in rule.get("grounds", []) if forms.evaluate(g["when"], vals, pat)]


def referral_context(db: Session, v: Visit) -> dict:
    """Что должен знать исполнитель направления: показание, диагнозы, жалобы, измерения (ТЗ, Б.3, строка 40). Снимок на момент подписи."""
    vals, rows = values(db, v), _rows(db, v.id)
    complaints = []
    row = rows.get("form.doctor.complaints")
    if row:
        form = registry.version(db, row.form_code, row.form_version)
        complaints = [f["label"] for f in form["fields"] if f["type"] == "yesno" and f["code"] != "none" and row.answers.get(f["code"]) == "yes"][:12]
        if row.answers.get("other"):
            complaints.append({"ru": row.answers["other"], "uz": row.answers["other"]})
    pick = lambda k: vals.get(f"form.nurse.vitals.{k}")
    return {"bookings": specialists.of_visit(db, v.id), "purpose": v.purpose, "diagnosis": [dx_out(d) for d in dx_list(db, v.id)], "complaints": complaints,
            "vitals": {"sys": pick("sys"), "dia": pick("dia"), "hr": pick("hr"), "temp": pick("temp"), "height": vals.get("height"), "weight": vals.get("weight"),
                       "bmi": vals.get("form.nurse.anthropometry.bmi")}}


def advice(db: Session, v: Visit) -> dict:
    """Прогноз и пояснения по правилам (ТЗ, Б.1, строка 13): предупреждения и заметки, каждое — с правилом-источником и основанием.

    scores — валидированные шкалы (FINDRISC, SCORE2) с разбором: из каких данных посчитано и чего не хватает.
    """
    pat, vals, warnings, notes = patients.info(db, v.patient_id), facts(db, v), [], []
    for rule in sorted(registry.published_by_prefix(db, "rule."), key=lambda r: r["code"]):
        if not forms.evaluate(rule["when"], vals, pat):
            continue
        for act in rule["then"]:
            grounds = _grounds(rule, vals, pat)
            explain = {k: _fill(t, vals) for k, t in rule["explain"].items()} if isinstance(rule.get("explain"), dict) else rule.get("explain")
            if "warn" in act:
                warnings.append({"text": {k: _fill(t, vals) for k, t in act["warn"].items()}, "source": rule["code"], "explain": explain, "grounds": grounds})
            if "note" in act:
                notes.append({"text": act["note"], "source": rule["code"], "explain": explain, "grounds": grounds})
    region = risk_region(db)
    every = [forms.findrisc(vals, pat), forms.score2(vals, pat, region), forms.crb65(vals, pat), forms.centor(vals, pat)]
    scores = [s for s in every[:2] if s.get("applicable") or s.get("category")]
    scores += [s for s in every[2:] if s.get("applicable")]      # только когда есть пневмония / боль в горле
    # Пустой прогноз — не «всё хорошо»: врач и медсестра видят, какие шкалы не считались и почему (например, ребёнку — шкалы для взрослых).
    skipped = [{"title": s["title"], "reason": s["reason"]} for s in every if s not in scores and s.get("reason")]
    return {"warnings": warnings, "notes": notes, "scores": scores, "skipped": skipped}


def orders(db: Session, visit_id: str) -> list[VisitOrder]:
    return list(db.scalars(select(VisitOrder).where(VisitOrder.visit_id == visit_id).order_by(VisitOrder.created_at, VisitOrder.kind, VisitOrder.code)))


def orders_out(db: Session, visit_id: str) -> list[dict]:
    """Назначения с названиями: запись визита читается без справочника под рукой."""
    titles, booked = _order_titles(db), specialists.of_visit(db, visit_id)
    return [{"kind": o.kind, "code": o.code, "title": titles.get((o.kind, o.code)), "reason": o.reason, **({"booking": booked.get(o.code)} if o.kind == "referral" else {})} for o in orders(db, visit_id)]


def catalog(db: Session) -> list[dict]:
    """Всё, что врач может назначить сверх предложенного: исследования и специалисты из справочников."""
    return [{"kind": k, "code": c, "title": t} for (k, c), t in sorted(_order_titles(db).items()) if k != "dx"]      # включая темы обучения


def next_moves(db: Session, v: Visit, role: str) -> list[dict]:
    """Куда роль может передать визит с текущего этапа — чтобы клиент не знал маршрут наизусть."""
    return [{"to": t["to"], "require": t.get("require", [])} for t in route_of(db, v)["transitions"] if t["from"] == v.stage and role in t["who"]]


def set_orders(db: Session, actor: events.Actor, v: Visit, items: list[dict], education: bool = False) -> list[VisitOrder]:
    """Назначения визита целиком. Каждое принимается отдельно; причина предложения сохраняется вместе с назначением."""
    _editable(v)
    titles, sugg = _order_titles(db), {(s["kind"], s["code"]): s for s in suggestions(db, v)}
    wanted = []
    for it in items:
        key = (it["kind"], it["code"])
        if key not in titles or key[0] == "dx":
            raise DomainError("visits.order_unknown", "Такого исследования или специалиста нет в справочнике.", order=it["code"])
        if key not in wanted:
            wanted.append(key)
    # Обучение пациента отмечает медсестра, план назначает врач: каждый сохраняет свою часть, не затирая чужую.
    scope = {"education"} if education else {"lab", "fd", "referral"}
    if any(k not in scope for k, _ in wanted):
        raise DomainError("visits.order_wrong_scope", "Темы обучения и назначения сохраняются отдельно.")
    cur = {(o.kind, o.code): o for o in orders(db, v.id)}
    for key, o in cur.items():
        if key not in wanted and key[0] in scope:
            if key[0] == "referral":       # направление снято — запись к специалисту тоже
                for b in db.scalars(select(specialists.ReferralBooking).where(specialists.ReferralBooking.visit_id == v.id, specialists.ReferralBooking.code == key[1])):
                    db.delete(b)
            db.delete(o)
    for key in wanted:
        if key not in cur:
            reason = sugg[key]["reasons"][0] if key in sugg else None
            db.add(VisitOrder(id=new_id(), visit_id=v.id, patient_id=v.patient_id, kind=key[0], code=key[1], reason=reason, created_at=clock.now(), created_by=actor.account_id))
    db.flush()
    return orders(db, v.id)


# ── Группа риска 1–4 (ТЗ, Б.1, строка 12; приказ № 175, прил. 6, п. 24) ──

def risk_group(db: Session, v: Visit) -> dict:
    """Предложение группы риска с основаниями. Предварительно — у медсестры; подтверждает или меняет врач."""
    d, pat, vals = registry.published(db, "dict.risk.groups"), patients.info(db, v.patient_id), values(db, v)
    hits = [r for r in d.get("rules", []) if forms.evaluate(r["when"], vals, pat)]
    proposed = max([r["group"] for r in hits], default=1)
    return {"proposed": proposed, "reasons": [{"group": r["group"], "text": r["reason"]} for r in hits if r["group"] == proposed],
            "groups": [{"number": g["number"], "title": g["title"], "criteria": g.get("criteria"), "follow_up": g.get("follow_up")} for g in d["items"]],
            "confirmed": v.risk_group, "previous": pat["risk_group"], "basis": {k: d["basis"].get(k) for k in ("act", "ref", "state")}, "adult": pat["age"] >= 18}


def confirm_risk_group(db: Session, actor: events.Actor, v: Visit, group: int) -> dict:
    _editable(v)
    if not any(s.get("block") == "dx" for s in (card_of(db, v) or {"steps": []})["steps"]):
        raise Forbidden("visits.risk_group_doctor", "Группу риска подтверждает врач при постановке диагноза.")
    if group not in [g["number"] for g in registry.published(db, "dict.risk.groups")["items"]]:
        raise DomainError("visits.bad_risk_group", "Группа риска — от 1 до 4.")
    proposed = risk_group(db, v)["proposed"]
    v.risk_group = group
    db.flush()
    events.publish(db, events.Event("visits.risk_group_confirmed", {"group": group, "proposed": proposed, "changed": group != proposed}, v.node_id, f"visit:{v.id}"), actor)
    return risk_group(db, v)


# ── Рецепт по МНН на фармацевтической латыни (ТЗ, Б.2, строка 32) ──

def lat_gen(nom: str) -> str:
    """Родительный падеж латинского названия для рецепта: Enalaprilum → Enalaprili, Acidum … → Acidi …"""
    def word(w: str) -> str:
        if w == "et":
            return w
        if w == "Acidum":
            return "Acidi"
        if w.endswith("as"):                 # соли: sulfas → sulfatis, dinitras → dinitratis, etexilas → etexilatis
            return w[:-2] + "atis"
        return w[:-2] + "i" if w.endswith("um") else w
    return " ".join(word(w) for w in nom.split(" "))


def gram(dose: str) -> str:
    """Доза в граммах, как пишут в рецепте: 10 mg → 0,01; 50 mcg → 0,00005; 250/125 mg → 0,25/0,125."""
    import re
    m = re.match(r"^([\d.,]+)(?:/([\d.,]+))?\s*(mg|mcg)", dose or "")
    if not m:
        return dose or ""
    from decimal import Decimal
    scale = Decimal("0.000001") if m.group(3) == "mcg" else Decimal("0.001")
    # Десятичная запись без экспоненты: 50 mcg → 0,00005, а не 5e-05.
    g = lambda x: format((Decimal(x.replace(",", ".")) * scale).normalize(), "f").replace(".", ",")
    return g(m.group(1)) + ("/" + g(m.group(2)) if m.group(2) else "") + ("/dosi" if "dosi" in dose else "")


UNIT = {"Tab.": {"ru": "табл.", "uz": "tabl."}, "Caps.": {"ru": "капс.", "uz": "kaps."}, "Aer.": {"ru": "вдох", "uz": "nafas"}}


def rx_line(item: dict, dose: str, freq: int, days: int, amount: float | None = None) -> tuple[str, dict]:
    if liquid.is_liquid(item):                # суспензия, сироп, капли: объём на приём и флаконы (liquid.py)
        return liquid.line(item, lat_gen(item["latin"]), dose, amount or float(item.get("amount", 5)), freq, days)
    form = item.get("form", "Tab.")
    n = freq * days if freq and days else freq * 30 if freq else 0
    unit = UNIT.get(form, UNIT["Tab."])
    signa = {"ru": f"По 1 {unit['ru']} " + (f"{freq} раз в день" if freq else "по требованию") + ", " + (f"{days} дн." if days else "длительно"),
             "uz": f"1 {unit['uz']}dan " + (f"kuniga {freq} marta" if freq else "talab boʻyicha") + ", " + (f"{days} kun" if days else "uzoq muddat")}
    line = f"Rp.: {form} {lat_gen(item['latin'])} {gram(dose)}" + (f" N. {n}" if form != "Aer." and n else "") + " D.S."
    return line, signa


def _child_measures(db: Session, visit_id: str, pat: dict) -> tuple[float | None, int, str | None]:
    """Вес и возраст в месяцах — для доз жидких форм. Вес — из этого визита, иначе последний из подписанных карт, если он не старше
    периода антропометрии для этого возраста (dict.anthropometry.schedule: до 1 года — месяц, до 3 лет — 3, до 7 — 6, далее — год):
    ребёнка не взвешивают на каждом приёме. Третье значение — дата прошлого взвешивания (None — вес из этого визита или веса нет)."""
    born, today = date.fromisoformat(pat["birth_date"]), clock.now().date()
    months = (today.year - born.year) * 12 + today.month - born.month - (today.day < born.day)
    ok = lambda w: isinstance(w, (int, float)) and not isinstance(w, bool) and w > 0
    v = db.get(Visit, visit_id)
    w = values(db, v).get("weight") if v else None
    if ok(w):
        return float(w), months, None
    sched = registry.published(db, "dict.anthropometry.schedule")["items"]
    period = next((x["period_months"] for x in sched if x["age_months_from"] <= months < x.get("age_months_to", 10 ** 6)), 12)
    signed = select(Visit.id).where(Visit.patient_id == v.patient_id, Visit.id != visit_id, Visit.document_id.is_not(None))
    for row in db.scalars(select(VisitForm).where(VisitForm.visit_id.in_(signed), VisitForm.form_code == "form.nurse.anthropometry", VisitForm.state == "done")
                          .order_by(VisitForm.updated_at.desc())):
        if ok(row.answers.get("weight")):
            when = row.updated_at.date()
            if (today - when).days <= period * 31:
                return float(row.answers["weight"]), months, when.isoformat()
            break
    return None, months, None


def rx_list(db: Session, visit_id: str) -> list[VisitRx]:
    return list(db.scalars(select(VisitRx).where(VisitRx.visit_id == visit_id).order_by(VisitRx.position)))


def rx_out(db: Session, visit_id: str) -> list[dict]:
    """Выписанное с проверками этого пациента: аллергия, беременность, доза по СКФ — и для ручных назначений, не только для предложенных."""
    rows = rx_list(db, visit_id)
    if not rows:
        return []
    inn = {i["code"]: i for i in registry.published(db, "dict.inn")["items"]}
    pat = patients.info(db, rows[0].patient_id)
    vals = lab_orders.lab_facts(db, rows[0].patient_id)
    ix = _ix_checks(db, inn, [r.code for r in rows], rows[0].patient_id, visit_id)
    weight, months, weighed = _child_measures(db, visit_id, pat) if any(liquid.is_liquid(inn.get(r.code, {})) for r in rows) else (None, None, None)

    def fluid(r: VisitRx) -> dict:
        """Жидкая форма: объём на приём, единица, предложение по весу и проверки по весу и возрасту."""
        d = inn.get(r.code, {})
        if not liquid.is_liquid(d):
            return {"amount": None, "unit": None, "suggest_amount": None, "packs": None, "liquid_checks": []}
        amount = r.amount or float(d.get("amount", 5))
        return {"amount": amount, "unit": liquid.unit(d), "suggest_amount": liquid.suggest(d, r.dose, r.freq, weight, months),
                "packs": liquid.bottles(d, amount, r.freq, r.days), "liquid_checks": liquid.checks(d, r.dose, amount, r.freq, weight, months, weighed)}
    have = {r.code for r in rows}

    def mates(r: VisitRx) -> list[dict]:
        """Правило, по которому выписан препарат, рекомендует его вместе с другими (старт АГ с двойной комбинации): кого из них нет.
        Берётся из правила-обоснования, а не из текущих подсказок: после первого препарата условие «терапии нет» уже не выполняется."""
        src = (r.reason or {}).get("source") or ""
        if (r.reason or {}).get("skip") or not src.startswith("rule.") or not registry.exists(db, src):
            return []
        codes = [s["rx"]["code"] for act in registry.published(db, src).get("then", []) for s in act.get("suggest", []) if isinstance(s.get("rx"), dict)]
        if r.code not in codes or len(codes) < 2:
            return []
        return [{"code": c, "latin": inn[c]["latin"]} for c in codes if c not in have and c in inn]
    out = []
    for r in rows:
        fl = fluid(r)
        checks = fl.pop("liquid_checks") + ([c for c in _rx_check(inn[r.code], pat, vals, r.dose, r.freq) if c["kind"] != "allergy"] if r.code in inn else []) + ix.get(r.code, [])
        out.append({"code": r.code, "dose": r.dose, "freq": r.freq, "days": r.days, **fl, "line": r.line, "signa": r.signa, "reason": r.reason, "mates_missing": mates(r),
                    "allergy": patients.allergy_hit(pat["allergies"], inn.get(r.code, {})), "checks": checks})
    return out


def rx_blocked(db: Session, visit_id: str) -> list[str]:
    """Препараты, с которыми визит не подписать: проверка уровня «опасно» (беременность, СКФ, взаимодействие).
    Аллергия сюда не входит: у неё свой путь — аптека не отпустит без письменной причины (совпадение по тексту аллергии бывает ложным)."""
    return [r["code"] for r in rx_out(db, visit_id) if any(c["level"] == "danger" for c in r["checks"])]


def rx_catalog(db: Session) -> dict:
    d = registry.published(db, "dict.inn")
    return {"items": d["items"], "forms": d.get("forms", []), "freq_options": d.get("freq_options", []), "days_options": d.get("days_options", []),
            "registry": d.get("registry"), "unlisted": d.get("unlisted", [])}


def set_rx(db: Session, actor: events.Actor, v: Visit, items: list[dict]) -> list[dict]:
    """Рецепты визита целиком. Препарат — только по МНН из справочника; доза — из допустимых для него.
    Два сохранения подряд (двойное нажатие, Enter и уход с поля) идут по очереди: строка визита блокируется до конца транзакции."""
    db.refresh(v, with_for_update=True)
    _editable(v)
    inn = {it["code"]: it for it in registry.published(db, "dict.inn")["items"]}
    for r in rx_list(db, v.id):
        db.delete(r)
    db.flush()
    seen = set()
    measures = None
    for i, it in enumerate(items):
        d = inn.get(it["code"])
        if not d:
            raise DomainError("visits.rx_unknown", "Такого препарата нет в справочнике МНН.", rx=it["code"])
        if it["code"] in seen:
            raise DomainError("visits.rx_duplicate", "Этот препарат уже выписан в этом визите.", rx=it["code"])
        seen.add(it["code"])
        dose = it.get("dose") or d["doses"][0]
        if dose not in d["doses"]:
            raise DomainError("visits.rx_bad_dose", "Такой дозировки у препарата нет. Выберите из списка.", rx=it["code"], doses=d["doses"])
        freq = d.get("freq_per_day", 1) if it.get("freq") is None else it["freq"]
        days = d.get("days", 0) if it.get("days") is None else it["days"]
        if not (0 <= freq <= 6 and 0 <= days <= 365):
            raise DomainError("visits.rx_bad_scheme", "Проверьте кратность и число дней.", rx=it["code"])
        amount = None
        if liquid.is_liquid(d):                  # объём на приём: от врача или по весу ребёнка (если веса нет — объём из справочника)
            amount = it.get("amount")
            if amount is None:
                if measures is None:
                    measures = _child_measures(db, v.id, patients.info(db, v.patient_id))
                amount = liquid.default_amount(d, dose, freq, measures[0], measures[1])
            if isinstance(amount, bool) or not isinstance(amount, (int, float)) or not (0 < amount <= (60 if liquid.unit(d) == "gtt" else 50)):
                raise DomainError("visits.rx_bad_amount", "Проверьте объём на приём.", rx=it["code"])
            amount = float(amount)
        line, signa = rx_line(d, dose, freq, days, amount)
        reason = it.get("reason")
        if reason is not None:
            reason = {k: reason[k] for k in ("text", "source", "refs", "skip") if k in reason}
            skip = reason.get("skip")
            if skip is not None and not (isinstance(skip, dict) and skip.get("why") in record.SKIP_WHY and isinstance(skip.get("codes"), list)
                                         and all(isinstance(c, str) and c in inn for c in skip["codes"])):
                raise DomainError("visits.rx_bad_skip", "Укажите, почему второй препарат комбинации не назначен.", rx=it["code"])
            if skip is not None:
                reason["skip"] = {"codes": skip["codes"], "why": skip["why"], "names": [inn[c]["latin"] for c in skip["codes"]]}
            if len(json.dumps(reason, ensure_ascii=False)) > 4000:
                raise DomainError("visits.rx_reason_long", "Обоснование слишком длинное.", rx=it["code"])
        db.add(VisitRx(id=new_id(), visit_id=v.id, patient_id=v.patient_id, code=it["code"], dose=dose, amount=amount, freq=freq, days=days, line=line, signa=signa, reason=reason, position=i))
    db.flush()
    return rx_out(db, v.id)


# ── Связный текст записи визита (ТЗ, Б.2, строка 36) ──

def record_text(content: dict, lang: str) -> list[dict]:
    """Запись визита так, как пишет врач (фразы — в record.py): раздел на форму; каждый диагноз — отдельной строкой.

    Собирается из снимка, поэтому текст старой карты не меняется при правке форм.
    """
    pick = lambda t: (t or {}).get(lang) or (t or {}).get("ru") or (t or {}).get("uz") or ""
    L = {"ru": {"dx": "Диагноз", "orders": "Назначения", "rx": "Рецепты", "edu": "Обучение пациента", "refused": "пациент отказался отвечать", "purpose": "Цель визита", "why": "обоснование", "review": "Проверка карты", "reviewed": "Проверено врачом, подтверждено."},
         "uz": {"dx": "Tashxis", "orders": "Tayinlovlar", "rx": "Retseptlar", "edu": "Bemorni oʻqitish", "refused": "bemor javob berishdan bosh tortdi", "purpose": "Tashrif maqsadi", "why": "asos", "review": "Kartani tekshirish", "reviewed": "Shifokor tekshirdi va tasdiqladi."}}[lang]
    out = []
    if content["visit"].get("track"):
        out.append({"title": record.TRACK_TITLE[lang], "lines": [record.TRACK_NAME[content["visit"]["track"]][lang]]})
    if content["visit"].get("purpose"):
        out.append({"title": L["purpose"], "lines": [content["visit"]["purpose"]]})
    for f in sorted(content["forms"], key=lambda f: record.doctor_rank(f["code"])):   # стабильная: внутри группы — порядок карточек
        form = f["form"]
        if f["state"] == "refused":
            out.append({"title": pick(form["title"]), "lines": [L["refused"]]})
            continue
        lines = record.form_lines(f["code"], form, f["answers"], f.get("calc") or {}, lang)
        if lines and f.get("source") == LAST_VISIT and f.get("carried_from"):
            lines.append(record.repeat_text(f["carried_from"], lang))      # честно: взято из прошлой карты и подтверждено
        if lines:
            out.append({"title": pick(form["title"]), "lines": lines})
    if content.get("dx"):
        kinds = {"ru": {"main": "Основной диагноз", "concomitant": "Сопутствующий"}, "uz": {"main": "Asosiy tashxis", "concomitant": "Hamroh tashxis"}}[lang]
        sus = {"ru": " (подозрение)", "uz": " (gumon)"}[lang]
        out.append({"title": L["dx"], "lines": [f"{kinds.get(d.get('kind', 'main'), kinds['main'])}: {d['code']} {pick(d['title'])}{' — ' + d['clinical']['uz'] if d.get('clinical') else ''}{sus if d.get('suspected') else ''}" for d in content["dx"]]})
    plan = [o for o in content.get("orders", []) if o["kind"] != "education"]
    if plan:
        out.append({"title": L["orders"], "lines": [pick(o.get("title")) or o["code"] for o in plan]})
    if content.get("rx"):
        def why(r: dict) -> str:
            t = (r.get("reason") or {}).get("text")
            t = pick(t) if isinstance(t, dict) else (t or "")
            skip = (r.get("reason") or {}).get("skip")
            if skip:                                  # вторая половина комбинации не назначена — с причиной, без противоречия в записи
                t = f"{t}; {record.skip_text(skip, lang)}" if t else record.skip_text(skip, lang)
            return f" [{L['why']}: {t}]" if t else ""
        out.append({"title": L["rx"], "lines": [f"{r['line']} {pick(r['signa']).rstrip('.')}.{why(r)}" for r in content["rx"]]})
    edu = [o for o in content.get("orders", []) if o["kind"] == "education"]
    if edu:
        out.append({"title": L["edu"], "lines": [pick(o.get("title")) or o["code"] for o in edu]})
    if content.get("review"):
        out.append({"title": L["review"], "lines": [f"{_fact(pick(i['text']))} {L['reviewed']}" for i in content["review"]]})
    return out


# ── Проверка карты перед подписью (docs/24-card-review.md) ──
# Не запрет, а вопрос врачу: возраст и диагноз, жалобы и диагноз, измерения и впервые поставленный диагноз,
# «как в прошлый раз» без единой правки, дата повторного приёма против записи. Подтверждение хранится с отпечатком данных:
# изменились данные — вопрос задаётся снова. Подтверждённое попадает в запись визита.
REVIEW = "dict.card.review"
DATE_GAP = 3          # дней: расхождение даты повторного приёма и записи меньше этого — не вопрос


def _sig(*parts) -> str:
    return hashlib.sha1(json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _cond_fields(cond: dict) -> list[str]:
    out = []
    for k in ("all", "any", "count"):
        for c in cond.get(k, []):
            out += _cond_fields(c)
    if "not" in cond:
        out += _cond_fields(cond["not"])
    if "field" in cond:
        out.append(cond["field"])
    return out


def _fact(text: str) -> str:
    """Первая фраза пункта — сам факт расхождения; она и идёт в запись («врач проверил и подтвердил»)."""
    return re.split(r"(?<=[.!?])\s", text, maxsplit=1)[0]


def dx_age_note(db: Session, code: str, pat: dict) -> dict | None:
    if not registry.exists(db, REVIEW):
        return None
    age = pat.get("age")
    if age is None:
        return None
    for it in registry.published(db, REVIEW).get("dx_age", []):
        if code.startswith(tuple(it["prefix"])) and (age < it.get("age_min", 0) or age > it.get("age_max", 999)):
            return it["text"]
    return None


def review(db: Session, v: Visit) -> list[dict]:
    if not registry.exists(db, REVIEW):
        return []
    d = registry.published(db, REVIEW)
    pat = patients.info(db, v.patient_id)
    rows = _rows(db, v.id)
    data = {**facts(db, v), "visit.kind": v.kind, **{f"{c}._done": "yes" for c, r in rows.items() if r.state == "done"}}
    inn = {i["code"]: i for i in registry.published(db, "dict.inn")["items"]} if registry.exists(db, "dict.inn") else {}
    data["visit.rx_atc"] = [inn[r.code]["atc"] for r in rx_list(db, v.id) if inn.get(r.code, {}).get("atc")]     # АТХ назначенного в этом визите
    ok = v.review_ok or {}
    items = []

    def add(code: str, kind: str, text: dict, step: str | None, sig: str, form: str | None = None, refs: list | None = None) -> None:
        items.append({"code": code, "kind": kind, "text": text, "step": step, "form": form, "sig": sig, "confirmed": ok.get(code) == sig, "refs": refs or []})

    for dx in dx_list(db, v.id):
        t = dx_age_note(db, dx.code, pat)
        if t:
            add(f"dx_age:{dx.code}", "dx_age", {k: f"{dx.code}: {x}" for k, x in t.items()}, "dx", _sig(dx.code, pat.get("age")))
    for r in d.get("rules", []):
        if forms.evaluate(r["when"], data, pat):
            add(r["code"], "rule", r["text"], r.get("step"), _sig(r["code"], [data.get(f) for f in _cond_fields(r["when"])]), refs=_refs(db, r))
    for code, row in rows.items():
        if row.source != LAST_VISIT or row.state == "refused":
            continue
        prev = _last_row(db, v, code)
        own = {k: x for k, x in row.answers.items() if not k.startswith("_")}
        if prev and own and all(prev.answers.get(k) == x for k, x in own.items()):
            form = registry.version(db, code, row.form_version)
            add(f"repeat:{code}", "repeat", {lang: t.replace("{form}", form["title"].get(lang) or form["title"]["ru"]) for lang, t in d["texts"]["repeat"].items()},
                None, _sig(code, own), form=code)
    nxt = data.get("form.doctor.outcome.next")
    b = _future_booking(db, v.patient_id)
    if nxt and b:
        try:
            gap = abs((date.fromisoformat(nxt) - b.day).days)
        except ValueError:
            gap = 0
        if gap > DATE_GAP:
            dm = lambda x: f"{x[8:10]}.{x[5:7]}.{x[:4]}"     # noqa: E731 — как в интерфейсе: 15.01.2027
            add("dates", "dates", {lang: t.replace("{next}", dm(nxt)).replace("{booked}", dm(b.day.isoformat())) for lang, t in d["texts"]["dates"].items()},
                None, _sig(nxt, b.day.isoformat()), form="form.doctor.outcome")
    return items


def review_seen(db: Session, v: Visit, items: list[dict]) -> None:
    """Какие пункты врач видел (для отчёта «подтвердил или исправил»): пункт, которого нет среди подписанных, — исправлен."""
    if v.document_id or not items:
        return
    cur = dict(v.review_ok or {})
    seen = sorted(set(cur.get("_seen") or []) | {i["code"] for i in items})
    if seen != cur.get("_seen"):
        cur["_seen"] = seen
        v.review_ok = cur
        db.flush()


def review_confirm(db: Session, actor: events.Actor, v: Visit, role: str, code: str, ok: bool) -> list[dict]:
    _editable(v)
    card = card_of(db, v)
    if not card or card["role"] != role:
        raise Forbidden("visits.not_your_stage", "Визит сейчас на другом этапе — заполнять его может другая роль.")
    it = next((i for i in review(db, v) if i["code"] == code), None)
    if not it:
        raise NotFound("visits.review_item", "Такого пункта проверки в карте нет — данные уже изменились.")
    cur = dict(v.review_ok or {})
    if ok:
        cur[code] = it["sig"]
    else:
        cur.pop(code, None)
    v.review_ok = cur
    db.flush()
    events.publish(db, events.Event("visits.review_confirmed", {"code": code, "ok": ok}, v.node_id, f"visit:{v.id}"), actor)
    return review(db, v)


# ── Подпись ──

def sign(db: Session, actor: events.Actor, v: Visit, role: str, signer_name: str) -> dict:
    """Подпись записи визита: снимок данных и форм, отпечаток, подпись (пока пробная). После подписи визит неизменяем."""
    _editable(v)
    card = card_of(db, v)
    if not card or card["role"] != role or not any(s.get("block") == "sign" for s in card["steps"]):
        raise Forbidden("visits.cannot_sign", "Подписать визит может врач на своём этапе.")
    require_history(db, v)
    todo = incomplete_steps(db, v)
    dxs = dx_list(db, v.id)
    needs_dx = any(s.get("block") == "dx" for s in card["steps"])       # экстренная карточка медсестры диагноза не требует
    needs_kind = any(s.get("block") == "dynamics" for s in card["steps"] if s.get("kind")) and not v.kind
    missing = (["visit.kind"] if needs_kind else []) + ([] if dxs or not needs_dx else ["visit.dx"])
    if todo or missing:
        raise DomainError("visits.not_ready", "Визит не готов к подписи: заполните недостающее.", steps=todo, missing=missing)
    blocked = rx_blocked(db, v.id)
    if blocked:
        raise DomainError("visits.rx_danger", "В рецептах есть опасное назначение: замените или уберите препарат.", rx=blocked)
    checked = review(db, v)
    pending = [i for i in checked if not i["confirmed"]]
    if pending:
        raise DomainError("visits.review_pending", "Перед подписью проверьте карту: подтвердите или исправьте отмеченное.", items=pending)
    pat = patients.info(db, v.patient_id)
    rows = _rows(db, v.id)
    # Порядок разделов записи — порядок карточек визита: сначала медсестра, затем врач.
    order = [f for stage in ("nurse", "doctor", "emergency") for c in [card_of(db, v, stage)] if c for st in c["steps"] for f in st.get("forms", [])]
    ordered = sorted(rows.items(), key=lambda kv: (order.index(kv[0]) if kv[0] in order else len(order), kv[0]))
    content = {
        "patient": {k: pat[k] for k in ("id", "full_name", "sex", "birth_date", "age", "allergies")},
        "visit": {"id": v.id, "node_id": v.node_id, "purpose": v.purpose, "kind": v.kind, "track": track_of(db, v), "created_at": v.created_at.isoformat(), "route": {"code": v.route_code, "version": v.route_version}},
        # Снимок формы той версии, по которой она заполнена: правка формы не меняет старые карты (ТЗ, принцип 4).
        "forms": [{"code": c, "version": r.form_version, "state": r.state, "role": r.role_code, "answers": r.answers,
                   "calc": forms.calc_fields(registry.version(db, c, r.form_version), r.answers, pat),
                   "carried_from": r.carried_from.isoformat() if r.carried_from else None, "source": r.source, "form": registry.version(db, c, r.form_version)} for c, r in ordered],
        "dx": [dx_out(d) for d in dxs],
        "orders": orders_out(db, v.id),
        "rx": rx_out(db, v.id),
        "risk_group": v.risk_group,
        "attention": attention(db, v),
        "review": [{"code": i["code"], "kind": i["kind"], "text": i["text"]} for i in checked],
    }
    content["text"] = {lang: record_text(content, lang) for lang in ("uz", "ru")}
    v.review_ok = {**(v.review_ok or {}), "_final": [i["code"] for i in checked]}
    doc = documents.sign(db, actor, kind="visit_record", patient_id=v.patient_id, visit_id=v.id, node_id=v.node_id, content=content, signer_name=signer_name)
    v.document_id = doc["id"]
    issued = [{"kind": o["kind"], "code": o["code"], "reason": o.get("reason")} for o in content["orders"] if o["kind"] in ("lab", "fd", "referral")]
    if issued:      # назначения уходят к исполнению: лаборатория, диагностика, специалист (модуль «Заказы и результаты»)
        events.publish(db, events.Event("visits.orders_issued", {"visit_id": v.id, "patient_id": v.patient_id, "orders": issued, "urgent": v.urgent, "context": referral_context(db, v)}, v.node_id, f"visit:{v.id}"), actor)
    prescriptions = rx_out(db, v.id)
    if prescriptions:      # рецепты уходят в аптеку: электронный рецепт к отпуску (модуль «Аптека»)
        events.publish(db, events.Event("visits.rx_issued", {"visit_id": v.id, "patient_id": v.patient_id, "rx": [{"code": x["code"], "dose": x["dose"], "amount": x["amount"], "packs": x.get("packs"), "line": x["line"], "freq": x["freq"], "days": x["days"]} for x in prescriptions]},
                                        v.node_id, f"visit:{v.id}"), actor)
    if v.risk_group:
        patients.set_risk_group(db, v.patient_id, v.risk_group)      # подтверждённая группа становится группой пациента
    if track_of(db, v) == "chronic":     # хронический приём — это и есть диспансерный осмотр: плановый контакт закрывается
        care.control_done(db, actor, v.patient_id, v.id)
    note = memo(db, v)
    if note:                              # памятка пациенту: кабинет и Telegram (описание ntf.visit.memo)
        events.publish(db, events.Event("visits.memo", {"patient_id": v.patient_id, "ru": note["ru"], "uz": note["uz"]}, v.node_id, f"visit:{v.id}"), actor)
    doc["memo"] = note
    db.flush()
    final = next(t["to"] for t in route_of(db, v)["transitions"] if t["from"] == v.stage and role in t["who"])
    move(db, actor, v, role, final)
    v.closed_at = clock.now()
    db.flush()
    return doc


# ── Печатные формы по подписанному визиту (ТЗ 6.2.6) ──

def _signed_doc(db: Session, v: Visit) -> dict:
    if not v.document_id:
        raise DomainError("visits.not_signed", "Печатные формы доступны после подписи визита.")
    doc = next((d for d in documents.of_patient(db, v.patient_id) if d["id"] == v.document_id), None)
    if not doc:
        raise NotFound("visits.document_not_found", "Подписанная запись визита не найдена.")
    return doc


def print_forms(db: Session, v: Visit) -> list[dict]:
    if not v.document_id:
        return []
    return [{"code": t["code"], "title": t["title"], "locked": bool(t.get("locked"))} for t in registry.published_of_kind(db, "document") if t["source"] == "visit_record"]


def print_form(db: Session, v: Visit, code: str, lang: str) -> dict:
    doc = _signed_doc(db, v)
    if not code.startswith("doc."):
        raise NotFound("visits.print_not_found", "Такой печатной формы нет.")
    tpl = registry.published(db, code)
    return registry.render_document(tpl, doc["content"], doc, lang if lang in ("uz", "ru") else "uz")
