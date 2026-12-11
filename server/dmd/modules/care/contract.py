"""Контракт модуля «Сопровождение» (care), версия 1: графики и учёт наблюдения во времени — патронаж, диспансерный учёт, беременные, прививки, выезды.

События: care.event_done {kind, code, risk, patient_id}; care.patronage_high_risk {patient_id, code}; care.dispensary_enrolled / care.dispensary_exited {patient_id, icd};
care.pregnancy_registered {patient_id, weeks, late}; care.pregnancy_delivered {patient_id}; care.vaccination_recorded {patient_id, vaccine, state}; care.outreach_done {node_id}.
Функции: dispensary_of(db, patient_id) — действующий диспансерный учёт пациента; vaccines_due(db, patient_id) — просроченные и ближайшие прививки;
control_done(db, actor, patient_id, visit_id) — диспансерный осмотр состоялся на приёме: ближайший плановый контакт закрывается;
dispensary_plan(db, patient_id) — учёт для паспорта пациента: с какого числа, последний и ближайший осмотр, сколько просрочено.
"""
CONTRACT_VERSION = 1


def dispensary_of(db, patient_id: str) -> list[dict]:
    """Действующий диспансерный учёт пациента: по каким заболеваниям он наблюдается (для подсказки типа обращения)."""
    from sqlalchemy import select
    from .models import Dispensary
    return [{"id": d.id, "icd": d.icd, "nosology": d.nosology, "per_year": d.per_year} for d in db.scalars(select(Dispensary).where(Dispensary.patient_id == patient_id, Dispensary.state == "active"))]


def vaccines_due(db, patient_id: str) -> list[dict]:
    """Прививки по календарю, которые просрочены или подходят в ближайшие 30 дней (для чек-листа профилактического приёма)."""
    from sqlalchemy import select

    from dmd.modules.patients import contract as patients

    from . import service
    from .models import Vaccination
    pat = patients.info(db, patient_id)
    cal = service.vaccine_calendar(db)
    if not cal["items"] or not pat.get("birth_date") or pat.get("age", 0) >= 18:
        return []           # календарь — детский (до 18 лет): взрослому он дал бы ложный список «просрочено»
    records = list(db.scalars(select(Vaccination).where(Vaccination.patient_id == patient_id)))
    return [d for d in service.vaccine_plan(pat, records, cal, service.today()) if d["state"] in ("overdue", "soon")]


def control_done(db, actor, patient_id: str, visit_id: str) -> list[str]:
    """Хронический приём подписан — это и есть диспансерный осмотр. По каждой нозологии на учёте закрывается ближайший плановый контакт,
    если его срок уже наступил или наступит в пределах половины интервала; если плановых больше нет — ставится следующий по периодичности."""
    from datetime import timedelta

    from sqlalchemy import select

    from dmd.core import clock, events

    from . import service
    from .models import CareEvent, Dispensary
    closed = []
    for d in db.scalars(select(Dispensary).where(Dispensary.patient_id == patient_id, Dispensary.state == "active")):
        step = max(1, 365 // d.per_year)
        e = db.scalar(select(CareEvent).where(CareEvent.source_id == d.id, CareEvent.kind == "dispensary", CareEvent.state == "planned",
                                              CareEvent.due_date <= service.today() + timedelta(days=step // 2)).order_by(CareEvent.due_date))
        if e is None:
            continue
        e.state, e.done_at, e.done_by = "done", clock.now(), actor.account_id
        e.record = {"notes": "Диспансерный осмотр на приёме", "visit_id": visit_id}
        if not db.scalar(select(CareEvent.id).where(CareEvent.source_id == d.id, CareEvent.state == "planned").limit(1)):
            service._event(db, patient_id=patient_id, node_id=d.node_id, kind="dispensary", code=e.code, label=e.label, due=service.today() + timedelta(days=step), source_id=d.id)
        db.flush()
        events.publish(db, events.Event("care.event_done", {"kind": "dispensary", "code": e.code, "risk": None, "patient_id": patient_id}, e.node_id, f"care:{e.id}"), actor)
        closed.append(e.code)
    return closed


def dispensary_plan(db, patient_id: str) -> list[dict]:
    """Паспорт пациента: действующий диспансерный учёт — нозология, дата постановки, последний состоявшийся и ближайший плановый осмотр,
    сколько плановых осмотров просрочено (срок прошёл, осмотра не было)."""
    from sqlalchemy import select

    from . import service
    from .models import CareEvent, Dispensary
    today, out = service.today(), []
    for d in db.scalars(select(Dispensary).where(Dispensary.patient_id == patient_id, Dispensary.state == "active").order_by(Dispensary.started_on)):
        ev = list(db.scalars(select(CareEvent).where(CareEvent.source_id == d.id, CareEvent.kind == "dispensary").order_by(CareEvent.due_date)))
        planned = [e for e in ev if e.state == "planned"]
        done = [e for e in ev if e.state == "done" and e.done_at]
        row = next((i for i in service.registry.published(db, "dict.dispensary.registry")["items"] if i["code"] == d.nosology), None) if service.registry.exists(db, "dict.dispensary.registry") else None
        out.append({"id": d.id, "icd": d.icd, "nosology": d.nosology, "title": row["title"] if row else None, "per_year": d.per_year,
                    "since": d.started_on.isoformat(), "last": max(e.done_at for e in done).date().isoformat() if done else None,
                    "next": next((e.due_date.isoformat() for e in planned if e.due_date >= today), None),
                    "overdue": sum(1 for e in planned if e.due_date < today),
                    "overdue_since": next((e.due_date.isoformat() for e in planned if e.due_date < today), None)})
    return out
