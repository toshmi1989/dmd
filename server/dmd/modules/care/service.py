"""Сопровождение пациента во времени: рабочий список контактов, патронаж, диспансерный учёт, беременные, прививки, выезды.
Сроки — данные: dict.patronage.schedule, dict.dispensary.registry, dict.vaccines. Решения клинические принимает врач; медсестра ведёт график и фиксирует результат."""
import calendar
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dmd.core import clock, events
from dmd.core.db import new_id
from dmd.core.errors import Conflict, DomainError, NotFound
from dmd.modules.patients import contract as patients
from dmd.modules.registry import contract as registry

from .models import CareEvent, Dispensary, Outreach, Pregnancy, Vaccination

GRACE_DAYS = 14        # после срока контакт считается пропущенным: причину выясняют, повторного направления не выдают (единый стандарт, прил. 19 п. 23)
MISS_REASONS = ("unreachable", "refused", "moved", "hospitalized", "other")


def today() -> date:
    return clock.now().date()


def add_months(d: date, n: int) -> date:
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def _event(db: Session, *, patient_id: str, node_id: str, kind: str, code: str, label: str, due: date, source_id: str | None = None) -> CareEvent | None:
    if db.scalar(select(CareEvent.id).where(CareEvent.patient_id == patient_id, CareEvent.kind == kind, CareEvent.code == code, CareEvent.due_date == due)):
        return None
    e = CareEvent(id=new_id(), patient_id=patient_id, node_id=node_id, kind=kind, code=code, label=label, due_date=due, state="planned", source_id=source_id, created_at=clock.now())
    db.add(e)
    db.flush()
    return e


# ── Рабочий список ──

def out(db: Session, e: CareEvent, with_patient: bool = True) -> dict:
    d = {"id": e.id, "kind": e.kind, "code": e.code, "label": e.label, "due_date": e.due_date.isoformat(), "state": e.state, "risk": e.risk, "record": e.record,
         "overdue": e.state == "planned" and e.due_date < today(), "missed_late": e.state == "planned" and e.due_date < today() - timedelta(days=GRACE_DAYS), "patient_id": e.patient_id}
    if with_patient:
        p = patients.info(db, e.patient_id)
        d["patient"] = {k: p[k] for k in ("id", "full_name", "sex", "age", "pregnant", "allergies")}
    return d


def worklist(db: Session, node_ids: list[str] | None, kind: str | None, days: int, state: str = "planned") -> list[dict]:
    """Контакты, срок которых уже наступил или наступит в ближайшие days дней (просроченные — первыми)."""
    q = select(CareEvent).where(CareEvent.state == state).order_by(CareEvent.due_date).limit(500)
    if state == "planned":
        q = q.where(CareEvent.due_date <= today() + timedelta(days=days))
    if node_ids is not None:
        q = q.where(CareEvent.node_id.in_(node_ids))
    if kind:
        q = q.where(CareEvent.kind == kind)
    return [out(db, e) for e in db.scalars(q)]


def complete(db: Session, actor: events.Actor, e: CareEvent, *, risk: str | None, notes: str, next_on: date | None, record: dict | None = None) -> CareEvent:
    if e.state != "planned":
        raise Conflict("care.event_closed", "Контакт уже закрыт.")
    if e.kind == "patronage":
        if risk not in ("none", "medium", "high"):
            raise DomainError("care.risk_required", "Укажите уровень риска по итогам визита: нет, средний или высокий.")
        if risk == "medium" and next_on is None:
            raise DomainError("care.next_required", "При среднем риске нужен индивидуальный план и дата следующего визита (прогрессивный патронаж).")
    e.state, e.risk, e.done_at, e.done_by = "done", risk, clock.now(), actor.account_id
    e.record = {"notes": notes.strip()[:1000], **(record or {})}
    db.flush()
    if next_on and e.kind in ("patronage", "dispensary"):
        _event(db, patient_id=e.patient_id, node_id=e.node_id, kind=e.kind, code=e.code + "+", label=e.label, due=next_on, source_id=e.source_id)
    if e.kind == "dispensary" and e.source_id and not next_on:
        d = db.get(Dispensary, e.source_id)
        if d and d.state == "active":      # следующий плановый осмотр по периодичности нозологии
            _event(db, patient_id=e.patient_id, node_id=e.node_id, kind="dispensary", code=e.code, label=e.label, due=today() + timedelta(days=max(1, 365 // d.per_year)), source_id=d.id)
    events.publish(db, events.Event("care.event_done", {"kind": e.kind, "code": e.code, "risk": risk, "patient_id": e.patient_id}, e.node_id, f"care:{e.id}"), actor)
    if risk == "high":      # высокий риск: врач и старшая медсестра узнают сразу (ТЗ Ж.4)
        events.publish(db, events.Event("care.patronage_high_risk", {"patient_id": e.patient_id, "code": e.code}, e.node_id, f"care:{e.id}"), actor)
    return e


def miss(db: Session, actor: events.Actor, e: CareEvent, reason: str, notes: str) -> CareEvent:
    """Контакт не состоялся: фиксируется причина (неявка, отказ, переезд…). Повторное направление не выдаётся — причину выясняют (прил. 19 п. 23)."""
    if e.state != "planned":
        raise Conflict("care.event_closed", "Контакт уже закрыт.")
    if reason not in MISS_REASONS:
        raise DomainError("care.bad_reason", "Укажите причину: не найден, отказ, переезд, госпитализация или иная.")
    e.state, e.record = "missed", {"reason": reason, "notes": notes.strip()[:500]}
    e.done_at, e.done_by = clock.now(), actor.account_id
    db.flush()
    events.publish(db, events.Event("care.event_missed", {"kind": e.kind, "code": e.code, "reason": reason, "patient_id": e.patient_id}, e.node_id, f"care:{e.id}"), actor)
    return e


# ── Патронаж детей и родильниц ──

def child_schedule(db: Session, patient_id: str, node_id: str, birth: date, source_id: str | None = None) -> int:
    """Универсальные визиты ребёнка (dict.patronage.schedule): 3-й и 15-й день, затем по месяцам до 5 лет. Создаются только ещё не прошедшие сроки."""
    cfg = registry.published(db, "dict.patronage.schedule")["child"]
    n = 0
    for dd in cfg["days"]:
        n += bool(_new_future(db, patient_id, node_id, f"child_d{dd}", f"Ребёнок: {dd}-й день", birth + timedelta(days=dd), source_id))
    for mm in cfg["months"]:
        n += bool(_new_future(db, patient_id, node_id, f"child_m{mm}", f"Ребёнок: {mm} мес.", add_months(birth, mm), source_id))
    return n


def _new_future(db: Session, patient_id, node_id, code, label, due, source_id) -> CareEvent | None:
    if due < today() - timedelta(days=GRACE_DAYS):
        return None
    return _event(db, patient_id=patient_id, node_id=node_id, kind="patronage", code=code, label=label, due=due, source_id=source_id)


# ── Беременные ──

def register_pregnancy(db: Session, actor: events.Actor, patient_id: str, *, edd: date | None, weeks: int | None, risk: str, factors: list[str]) -> Pregnancy:
    p = patients.info(db, patient_id)
    if p["sex"] != "f":
        raise DomainError("patients.bad_pregnant", "Беременность отмечается только у пациентки.")
    if db.scalar(select(Pregnancy.id).where(Pregnancy.patient_id == patient_id, Pregnancy.state == "active")):
        raise Conflict("care.pregnancy_active", "У пациентки уже ведётся беременность.")
    if risk not in ("low", "medium", "high"):
        raise DomainError("care.bad_risk", "Риск беременности: низкий, средний или высокий.")
    if (edd is None) == (weeks is None):
        raise DomainError("care.pregnancy_term", "Укажите либо предполагаемую дату родов, либо срок беременности в неделях.")
    if weeks is not None:
        if not 1 <= weeks <= 42:
            raise DomainError("care.pregnancy_term", "Срок беременности — от 1 до 42 недель.")
        edd = today() + timedelta(days=(40 - weeks) * 7)
    weeks_now = max(0, 40 - (edd - today()).days // 7)
    g = Pregnancy(id=new_id(), patient_id=patient_id, node_id=p["node_id"], registered_on=today(), edd=edd, weeks_at_reg=weeks_now, late=weeks_now > 12, risk=risk, factors=sorted(set(factors)), state="active", created_by=actor.account_id)
    db.add(g)
    db.flush()
    patients.set_pregnant(db, actor, patient_id, True)
    lmp = edd - timedelta(days=280)
    for w in registry.published(db, "dict.patronage.schedule")["pregnant"]["weeks"]:
        due = lmp + timedelta(weeks=w)
        if due >= today():
            _event(db, patient_id=patient_id, node_id=g.node_id, kind="patronage", code=f"preg_w{w}", label=f"Беременная: {w}-я неделя", due=due, source_id=g.id)
    events.publish(db, events.Event("care.pregnancy_registered", {"patient_id": patient_id, "weeks": weeks_now, "late": g.late}, g.node_id, f"pregnancy:{g.id}"), actor)
    return g


def deliver(db: Session, actor: events.Actor, g: Pregnancy, *, on: date, discharge_on: date | None, outcome: str, child: dict | None) -> Pregnancy:
    if g.state != "active":
        raise Conflict("care.pregnancy_closed", "Беременность уже закрыта.")
    if on > today():
        raise DomainError("care.bad_date", "Дата родов не может быть в будущем.")
    g.state, g.ended_on, g.outcome = "delivered", on, outcome.strip()[:200]
    for e in db.scalars(select(CareEvent).where(CareEvent.source_id == g.id, CareEvent.state == "planned")):
        e.state = "cancelled"
    patients.set_pregnant(db, actor, g.patient_id, False)
    anchor = discharge_on or on
    cfg = registry.published(db, "dict.patronage.schedule")["postpartum"]
    for dd in cfg["days_after_discharge"]:
        _new_future(db, g.patient_id, g.node_id, f"post_d{dd}", f"Родильница: {dd}-й день после выписки", anchor + timedelta(days=dd), g.id)
    for mm in cfg["months_after_discharge"]:
        _new_future(db, g.patient_id, g.node_id, f"post_m{mm}", f"Родильница: {mm} мес. после выписки", add_months(anchor, mm), g.id)
    if child:
        c = patients.create_newborn(db, actor, g.patient_id, full_name=child["full_name"], sex=child["sex"], birth_date=on)
        g.child_patient_id = c["id"]
        child_schedule(db, c["id"], g.node_id, on, g.id)
    db.flush()
    events.publish(db, events.Event("care.pregnancy_delivered", {"patient_id": g.patient_id}, g.node_id, f"pregnancy:{g.id}"), actor)
    return g


def pregnancy_out(db: Session, g: Pregnancy) -> dict:
    return {"id": g.id, "patient_id": g.patient_id, "registered_on": g.registered_on.isoformat(), "edd": g.edd.isoformat(), "weeks_at_reg": g.weeks_at_reg, "late": g.late, "risk": g.risk, "factors": g.factors,
            "state": g.state, "weeks_now": max(0, 40 - (g.edd - today()).days // 7) if g.state == "active" else None, "ended_on": g.ended_on.isoformat() if g.ended_on else None, "outcome": g.outcome, "child_patient_id": g.child_patient_id}


# ── Диспансерный учёт ──

def nosology(db: Session, code: str) -> dict:
    row = next((i for i in registry.published(db, "dict.dispensary.registry")["items"] if i["code"] == code), None)
    if not row:
        raise NotFound("care.nosology_not_found", "Такого заболевания нет в справочнике диспансерного наблюдения.")
    return row


def enrol(db: Session, actor: events.Actor, patient_id: str, nosology_code: str, basis: str, started_on: date | None) -> Dispensary:
    """Взятие на учёт решает врач (право care.dispensary): основание — диагноз и дата. Медсестра не ставит и не снимает."""
    row = nosology(db, nosology_code)
    p = patients.info(db, patient_id)
    if db.scalar(select(Dispensary.id).where(Dispensary.patient_id == patient_id, Dispensary.nosology == nosology_code, Dispensary.state == "active")):
        raise Conflict("care.dispensary_exists", "Пациент уже состоит на учёте по этому заболеванию.")
    if len(basis.strip()) < 5:
        raise DomainError("care.basis_required", "Запишите основание: диагноз и решение врача о взятии на учёт.")
    start = started_on or today()
    d = Dispensary(id=new_id(), patient_id=patient_id, node_id=p["node_id"], nosology=nosology_code, icd=row["icd"][0], per_year=row["min_per_year"], started_on=start, basis=basis.strip()[:300],
                   state="active", owner=actor.account_id, created_by=actor.account_id)
    db.add(d)
    db.flush()
    step = max(1, 365 // d.per_year)
    for i in range(1, d.per_year + 1):          # план года: равномерно по периодичности нозологии
        _event(db, patient_id=patient_id, node_id=d.node_id, kind="dispensary", code=f"disp:{nosology_code}", label=f"Диспансерный осмотр: {row['title']['ru'][:80]}", due=start + timedelta(days=step * i - step // 2), source_id=d.id)
    events.publish(db, events.Event("care.dispensary_enrolled", {"patient_id": patient_id, "icd": d.icd}, d.node_id, f"dispensary:{d.id}"), actor)
    return d


def exit_dispensary(db: Session, actor: events.Actor, d: Dispensary, reason: str, on: date | None) -> Dispensary:
    if d.state != "active":
        raise Conflict("care.dispensary_closed", "Пациент уже снят с учёта.")
    if len(reason.strip()) < 5:
        raise DomainError("care.reason_required", "Снятие с учёта — по основанию и дате, которые фиксирует врач: напишите причину.")
    d.state, d.exited_on, d.exit_reason = "exited", on or today(), reason.strip()[:300]
    for e in db.scalars(select(CareEvent).where(CareEvent.source_id == d.id, CareEvent.state == "planned")):
        e.state = "cancelled"
    db.flush()
    events.publish(db, events.Event("care.dispensary_exited", {"patient_id": d.patient_id, "icd": d.icd}, d.node_id, f"dispensary:{d.id}"), actor)
    return d


def dispensary_of(db: Session, patient_id: str) -> dict:
    rows = list(db.scalars(select(Dispensary).where(Dispensary.patient_id == patient_id).order_by(Dispensary.started_on)))
    active = [r for r in rows if r.state == "active"]
    mm = registry.published(db, "dict.dispensary.registry")["multimorbidity_min"]
    return {"items": [{"id": r.id, "nosology": r.nosology, "icd": r.icd, "per_year": r.per_year, "started_on": r.started_on.isoformat(), "state": r.state, "basis": r.basis,
                       "exited_on": r.exited_on.isoformat() if r.exited_on else None, "exit_reason": r.exit_reason} for r in rows],
            "multimorbid": len(active) >= mm, "single_plan": len(active) >= mm}


def sweep(db: Session) -> int:
    """Пропущенные контакты: срок вышел больше чем на GRACE_DAYS — отмечаются «пропущено» с пометкой, причину выясняет бригада."""
    n = 0
    for e in db.scalars(select(CareEvent).where(CareEvent.state == "planned", CareEvent.due_date < today() - timedelta(days=GRACE_DAYS))):
        e.state, e.record = "missed", {"reason": "no_contact", "notes": "Срок вышел: причина не выяснена"}
        n += 1
    db.flush()
    return n


# ── Прививки ──

def vaccinate(db: Session, actor: events.Actor, patient_id: str, *, vaccine: str, state: str, dose_no: int, given_on: date | None, series: str, expiry: date | None, site: str, route: str,
              reaction: str, reason: str, review_on: date | None, consent: bool) -> Vaccination:
    if not any(v["code"] == vaccine for v in registry.published(db, "dict.vaccines")["items"]):
        raise NotFound("care.vaccine_not_found", "Такой вакцины нет в справочнике.")
    p = patients.info(db, patient_id)
    if state == "done":
        if given_on is None or given_on > today():
            raise DomainError("care.vac_date", "Запись о непроведённой прививке запрещена: укажите фактическую дату (не в будущем).")
        if not series.strip() or expiry is None:
            raise DomainError("care.vac_series", "Для прививки обязательны серия и срок годности вакцины.")
        if expiry < given_on:
            raise DomainError("care.vac_expired", "Срок годности вакцины истёк на дату введения.")
        if not consent:
            raise DomainError("care.vac_consent", "Нужно информированное согласие пациента (или законного представителя).")
    elif state in ("refused", "exempt"):
        if len(reason.strip()) < 3:
            raise DomainError("care.reason_required", "Укажите причину отказа или медотвода.")
        if state == "exempt" and review_on is None:
            raise DomainError("care.review_required", "У временного медотвода обязательна дата повторной оценки.")
    else:
        raise DomainError("care.vac_state", "Состояние записи: проведена, отказ или медотвод.")
    v = Vaccination(id=new_id(), patient_id=patient_id, node_id=p["node_id"], vaccine=vaccine, dose_no=dose_no, state=state, given_on=given_on, series=series.strip(), expiry=expiry, site=site, route=route,
                    reaction=reaction.strip()[:300], reason=reason.strip()[:300], review_on=review_on, consent=consent, performer=actor.account_id, created_at=clock.now())
    db.add(v)
    db.flush()
    if state == "exempt" and review_on:
        _event(db, patient_id=patient_id, node_id=v.node_id, kind="vaccination", code=f"exempt_review:{vaccine}", label=f"Пересмотр медотвода: {vaccine}", due=review_on, source_id=v.id)
    events.publish(db, events.Event("care.vaccination_recorded", {"patient_id": patient_id, "vaccine": vaccine, "state": state}, v.node_id, f"vaccination:{v.id}"), actor)
    return v


def vaccine_calendar(db: Session) -> dict:
    """Календарь из dict.vaccines: дозы по возрасту и состояние основания (черновик — пока не сверен с приказом)."""
    if not registry.exists(db, "dict.vaccines"):
        return {"items": [], "draft": True, "basis": None}
    c = registry.published(db, "dict.vaccines")
    return {"items": [i for i in c["items"] if i.get("doses")], "draft": bool(c.get("draft")) or (c.get("basis") or {}).get("state") != "by_act",
            "basis": c.get("basis"), "source_url": c.get("source_url")}


def dose_due(birth: date, dose: dict) -> date:
    if "days" in dose:
        return birth + timedelta(days=dose["days"])
    return add_months(birth, dose.get("months", 0) + 12 * dose.get("years", 0))


SOON_DAYS = 30


def vaccine_plan(patient: dict, records: list, calendar: dict, on: date) -> list[dict]:
    """План прививок ребёнка по календарю (только по возрасту: интервалов и догоняющих схем в календаре нет).
    Состояние дозы: done — запись о проведённой есть; refused / exempt — отказ или медотвод; overdue — срок прошёл, записи нет;
    soon — срок в ближайшие 30 дней; planned — позже. records — записи Vaccination этого пациента."""
    birth = date.fromisoformat(patient["birth_date"]) if isinstance(patient["birth_date"], str) else patient["birth_date"]
    out = []
    for item in calendar["items"]:
        mine = [r for r in records if r.vaccine == item["code"]]
        for dose in item["doses"]:
            if dose.get("sex") and dose["sex"] != patient["sex"]:
                continue
            due = dose_due(birth, dose)
            if due > add_months(birth, 12 * 18):
                continue
            rec = next((r for r in mine if r.state == "done" and r.dose_no == dose["no"]), None) or next((r for r in mine if r.state in ("refused", "exempt") and r.dose_no == dose["no"]), None)
            if rec:
                state = rec.state
            elif due < on:
                state = "overdue"
            elif due <= on + timedelta(days=SOON_DAYS):
                state = "soon"
            else:
                state = "planned"
            out.append({"vaccine": item["code"], "title": item["title"], "dose_no": dose["no"], "label": dose["label"], "due": due.isoformat(), "state": state,
                        "given_on": rec.given_on.isoformat() if rec and rec.given_on else None, "review_on": rec.review_on.isoformat() if rec and rec.review_on else None})
    return sorted(out, key=lambda x: (x["due"], x["label"]))


def vaccinations_of(db: Session, patient_id: str) -> list[dict]:
    return [{"id": v.id, "vaccine": v.vaccine, "dose_no": v.dose_no, "state": v.state, "given_on": v.given_on.isoformat() if v.given_on else None, "series": v.series, "expiry": v.expiry.isoformat() if v.expiry else None,
             "reaction": v.reaction, "reason": v.reason, "review_on": v.review_on.isoformat() if v.review_on else None}
            for v in db.scalars(select(Vaccination).where(Vaccination.patient_id == patient_id).order_by(Vaccination.created_at))]


# ── Выездная служба ──

def outreach_plan(db: Session, actor: events.Actor, node_id: str, *, day: date, mahalla: str, time_from: str, time_to: str, staff: list[str], services: list[str], reason: str, order_no: str) -> Outreach:
    if reason not in ("distance", "vacancy"):
        raise DomainError("care.outreach_reason", "Основание выезда: население дальше 10 км от поликлиники или вакансия врача больше месяца.")
    if not mahalla.strip() or not staff:
        raise DomainError("care.outreach_fields", "В плане выезда нужны махалля и работники.")
    o = Outreach(id=new_id(), node_id=node_id, day=day, mahalla=mahalla.strip()[:120], time_from=time_from, time_to=time_to, staff=staff, services=services, reason=reason, order_no=order_no.strip()[:60], state="planned", created_by=actor.account_id)
    db.add(o)
    db.flush()
    return o


def outreach_report(db: Session, actor: events.Actor, o: Outreach, report: dict) -> Outreach:
    if o.state != "planned":
        raise Conflict("care.outreach_closed", "Выезд уже закрыт.")
    if not isinstance(report.get("served"), int) or report["served"] < 0:
        raise DomainError("care.outreach_report", "В отчёте укажите число обслуженных.")
    o.state, o.report = "done", report
    db.flush()
    events.publish(db, events.Event("care.outreach_done", {"node_id": o.node_id, "served": report["served"]}, o.node_id, f"outreach:{o.id}"), actor)
    return o


def outreach_month(db: Session, node_ids: list[str] | None, month: str) -> dict:
    """Выездов за месяц: не менее 4, по отчёту на каждый (единый стандарт, прил. 36 п. 5, 10)."""
    y, m = map(int, month.split("-"))
    first, last = date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])
    q = select(Outreach).where(Outreach.day >= first, Outreach.day <= last).order_by(Outreach.day)
    if node_ids is not None:
        q = q.where(Outreach.node_id.in_(node_ids))
    rows = list(db.scalars(q))
    done = [r for r in rows if r.state == "done"]
    return {"month": month, "planned": sum(1 for r in rows if r.state == "planned"), "done": len(done), "cancelled": sum(1 for r in rows if r.state == "cancelled"), "min_required": 4,
            "meets_minimum": len(done) >= 4, "served": sum((r.report or {}).get("served", 0) for r in done),
            "items": [{"id": r.id, "day": r.day.isoformat(), "mahalla": r.mahalla, "state": r.state, "reason": r.reason, "order_no": r.order_no, "staff": r.staff, "services": r.services, "report": r.report} for r in rows]}
