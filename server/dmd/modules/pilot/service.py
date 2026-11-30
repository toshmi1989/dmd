"""Пилот: замечания, опрос, замер переноса, отчёт по критериям успеха (ТЗ 14.2)."""
from datetime import date, datetime
from statistics import median

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dmd.core import clock, events
from dmd.core.db import new_id
from dmd.core.errors import DomainError, NotFound
from dmd.modules.audit import contract as audit
from dmd.modules.org import contract as org
from dmd.modules.visits import contract as visits

from .models import Config, Remark, Survey, Transfer

KINDS, SEVERITIES, STATUSES = ("bug", "wish", "question"), ("critical", "major", "minor"), ("new", "in_work", "closed")
SHARE_GOAL = 0.9


def config(db: Session) -> Config:
    c = db.get(Config, 1)
    if not c:
        c = Config(id=1, transfer_limit_s=60)
        db.add(c)
        db.flush()
    return c


def config_out(c: Config) -> dict:
    return {"node_id": c.node_id, "started_on": c.started_on.isoformat() if c.started_on else None, "baseline_nurse_min": c.baseline_nurse_min, "baseline_doctor_min": c.baseline_doctor_min,
            "transfer_limit_s": c.transfer_limit_s, "freeze_until": c.freeze_until.isoformat() if c.freeze_until else None}


def set_config(db: Session, actor: events.Actor, data: dict) -> Config:
    c = config(db)
    if data.get("node_id"):
        try:
            org.node_info(db, data["node_id"])
        except Exception as e:  # noqa: BLE001
            raise NotFound("pilot.node_not_found", "Такого учреждения нет в структуре.") from e
    for k in ("node_id", "baseline_nurse_min", "baseline_doctor_min", "transfer_limit_s"):
        if k in data:
            setattr(c, k, data[k] or None if k == "node_id" else data[k])
    for k in ("started_on", "freeze_until"):
        if k in data:
            setattr(c, k, date.fromisoformat(data[k]) if data[k] else None)
    c.updated_at = clock.now()
    db.flush()
    events.publish(db, events.Event("pilot.configured", {"node_id": c.node_id}, c.node_id, "pilot:config"), actor)
    return c


def add_remark(db: Session, actor: events.Actor, *, kind: str, severity: str, text: str, where: str, role_code: str | None, node_id: str | None, data_loss: bool) -> Remark:
    if kind not in KINDS or severity not in SEVERITIES:
        raise DomainError("pilot.bad_remark", "Укажите вид и важность замечания.")
    if len(text.strip()) < 5:
        raise DomainError("pilot.text_required", "Опишите замечание: что случилось и где.")
    r = Remark(id=new_id(), created_at=clock.now(), account_id=actor.account_id, node_id=node_id, role_code=role_code, kind=kind, severity="critical" if data_loss else severity,
               text=text.strip()[:2000], where=where[:200], data_loss=data_loss)
    db.add(r)
    db.flush()
    events.publish(db, events.Event("pilot.remark_added", {"kind": kind, "severity": r.severity}, node_id, f"remark:{r.id}"), actor)
    return r


def remarks(db: Session, node_ids: list[str] | None, status: str | None = None, limit: int = 200) -> list[Remark]:
    q = select(Remark).order_by(Remark.created_at.desc()).limit(limit)
    if node_ids is not None:
        q = q.where(Remark.node_id.in_(node_ids))
    if status:
        q = q.where(Remark.status == status)
    return list(db.scalars(q))


def set_status(db: Session, actor: events.Actor, remark_id: str, status: str, resolution: str) -> Remark:
    r = db.get(Remark, remark_id)
    if not r:
        raise NotFound("pilot.remark_not_found", "Замечание не найдено.")
    if status not in STATUSES:
        raise DomainError("pilot.bad_remark", "Неизвестное состояние замечания.")
    if status == "closed" and not resolution.strip():
        raise DomainError("pilot.resolution_required", "Чтобы закрыть замечание, напишите, что сделано.")
    r.status, r.resolution = status, resolution.strip()[:500]
    r.closed_at = clock.now() if status == "closed" else None
    db.flush()
    events.publish(db, events.Event("pilot.remark_status", {"status": status}, r.node_id, f"remark:{r.id}"), actor)
    return r


def remark_out(r: Remark) -> dict:
    return {"id": r.id, "created_at": r.created_at.isoformat(), "kind": r.kind, "severity": r.severity, "text": r.text, "where": r.where, "role_code": r.role_code, "node_id": r.node_id,
            "data_loss": r.data_loss, "status": r.status, "resolution": r.resolution, "closed_at": r.closed_at.isoformat() if r.closed_at else None, "account_id": r.account_id}


def week_of(d: datetime) -> str:
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def survey_due(db: Session, account_id: str) -> bool:
    return db.scalar(select(Survey.id).where(Survey.account_id == account_id, Survey.week == week_of(clock.now()))) is None


def answer_survey(db: Session, actor: events.Actor, score: int, comment: str, node_id: str | None) -> Survey:
    if not 1 <= score <= 5:
        raise DomainError("pilot.bad_score", "Оценка — от 1 до 5.")
    if not survey_due(db, actor.account_id):
        raise DomainError("pilot.survey_done", "На этой неделе вы уже ответили. Спасибо.")
    s = Survey(id=new_id(), account_id=actor.account_id, node_id=node_id, week=week_of(clock.now()), score=score, comment=comment.strip()[:500], created_at=clock.now())
    db.add(s)
    db.flush()
    return s


def add_transfer(db: Session, actor: events.Actor, visit_id: str, seconds: int, node_id: str | None) -> Transfer:
    if not 0 <= seconds <= 3600:
        raise DomainError("pilot.bad_seconds", "Время переноса вне разумных границ.")
    t = Transfer(id=new_id(), visit_id=visit_id, account_id=actor.account_id, node_id=node_id, seconds=seconds, created_at=clock.now())
    db.add(t)
    db.flush()
    return t


def _stage_minutes(db: Session, node_ids: list[str] | None, since: datetime) -> dict[str, dict]:
    """Время на этапе визита: от прихода на этап до перехода дальше (по журналу). Простой дольше 12 часов (ночь) не считается."""
    evs = audit.events_since(db, "visits.", since, node_ids)
    by_visit: dict[str, list[dict]] = {}
    for e in evs:
        if e["type"] in ("visits.created", "visits.stage_changed"):
            by_visit.setdefault(e["obj"], []).append(e)
    spent: dict[str, list[float]] = {}
    for rows in by_visit.values():
        for prev, cur in zip(rows, rows[1:]):
            stage = cur["payload"].get("from")
            minutes = (cur["ts"] - prev["ts"]).total_seconds() / 60
            if stage and 0 <= minutes <= 720:
                spent.setdefault(stage, []).append(minutes)
    return {s: {"n": len(v), "median_min": round(median(v), 1)} for s, v in spent.items()}


def report(db: Session, node_ids: list[str] | None, since: datetime) -> dict:
    """Отчёт пилота: показатели и критерии успеха из ТЗ 14.2. Каждый критерий — «выполнен / не выполнен / нет данных»."""
    c = config(db)
    v = visits.stats(db, node_ids, since)
    stages = _stage_minutes(db, node_ids, since)
    rq = [r for r in remarks(db, node_ids, limit=500) if r.created_at >= since]
    users = len({e["actor"] for e in audit.events_since(db, "visits.", since, node_ids) if e["actor"]})
    q = select(func.avg(Survey.score), func.count()).where(Survey.created_at >= since)
    tq = select(func.avg(Transfer.seconds), func.count()).where(Transfer.created_at >= since)
    if node_ids is not None:
        q, tq = q.where(Survey.node_id.in_(node_ids)), tq.where(Transfer.node_id.in_(node_ids))
    sat, sat_n = db.execute(q).one()
    tr, tr_n = db.execute(tq).one()
    share = v["signed"] / v["total"] if v["total"] else None
    open_critical = [r for r in rq if r.severity == "critical" and r.status != "closed"]
    lost = [r for r in rq if r.data_loss]

    def verdict(ok):
        return "no_data" if ok is None else ("ok" if ok else "fail")
    nurse, doctor = stages.get("nurse"), stages.get("doctor")
    criteria = [
        {"code": "share", "state": verdict(None if share is None else share >= SHARE_GOAL), "value": share, "goal": SHARE_GOAL},
        {"code": "no_loss", "state": verdict(None if not v["total"] else not lost), "value": len(lost), "goal": 0},
        {"code": "nurse_time", "state": verdict(None if not nurse or c.baseline_nurse_min is None else nurse["median_min"] <= c.baseline_nurse_min), "value": nurse["median_min"] if nurse else None, "goal": c.baseline_nurse_min},
        {"code": "doctor_time", "state": verdict(None if not doctor or c.baseline_doctor_min is None else doctor["median_min"] <= c.baseline_doctor_min), "value": doctor["median_min"] if doctor else None, "goal": c.baseline_doctor_min},
        {"code": "critical_closed", "state": verdict(None if not rq else not open_critical), "value": len(open_critical), "goal": 0},
        {"code": "transfer", "state": verdict(None if not tr_n else tr <= c.transfer_limit_s), "value": round(float(tr), 1) if tr_n else None, "goal": c.transfer_limit_s},
    ]
    return {"since": since.isoformat(), "visits": v, "share": share, "auto_share": v["auto_forms"] / v["forms"] if v["forms"] else None, "stages": stages,
            "remarks": {"total": len(rq), "per_user": round(len(rq) / users, 2) if users else None, "by_severity": {s: sum(1 for r in rq if r.severity == s) for s in SEVERITIES},
                        "open": sum(1 for r in rq if r.status != "closed"), "data_loss": len(lost)},
            "active_users": users, "satisfaction": {"avg": round(float(sat), 2) if sat_n else None, "n": sat_n}, "transfer": {"avg_s": round(float(tr), 1) if tr_n else None, "n": tr_n},
            "criteria": criteria, "success": all(x["state"] == "ok" for x in criteria)}
