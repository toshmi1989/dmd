from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from dmd.core.db import get_db
from dmd.modules.identity.contract import Principal, account_labels, account_of_person, actor, auth, require, role_exists, scope_nodes
from dmd.modules.registry import contract as registry

from . import service

router = APIRouter(prefix="/api/staff", tags=["staff"])


def _assignment(db, a, pos, person, me: str | None = None) -> dict:
    return {"id": a.id, "mine": a.proposed_by == me or a.end_proposed_by == me, "status": a.status, "kind": a.kind, "rate": float(a.rate), "start_date": a.start_date, "end_date": a.end_date, "reason": a.reason,
            "end_reason": a.end_reason, "proposed_at": a.proposed_at, "decided_at": a.decided_at,
            "position": {"id": pos.id, "post": pos.post, "title": pos.title, "node_id": pos.node_id, "role_code": pos.role_code},
            "person": {"id": person.id, "full_name": person.full_name, "specialty": person.specialty, "category": person.category},
            "account": account_of_person(db, person.id)}


@router.get("/nodes/{node_id}")
def node_staff(node_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Штат узла: должности, занятость ставок (свободна / предложен кандидат / занята), предложение расчёта и версии."""
    require(db, p, "staff.view", node_id)
    prop = service.proposal(db, node_id)
    rows = [{"id": x.id, "post": x.post, "title": x.title, "rates": float(x.rates), "norm_rates": None if x.norm_rates is None else float(x.norm_rates),
             "role_code": x.role_code, "basis": x.basis, "occupied": float(service.occupied(db, x.id)), "proposed": service.proposed_count(db, x.id)}
            for x in service.positions(db, node_id)]
    for r in rows:
        r["free"] = max(0.0, r["rates"] - r["occupied"] - r["proposed"])
    return {"node": prop["node"], "positions": rows, "proposal": {"supported": prop["supported"], "rows": prop["rows"], "teams": prop["teams"]},
            "versions": [{"number": v.number, "effective_from": v.effective_from, "created_at": v.created_at, "author_account_id": v.author_account_id} for v in service.versions(db, node_id)]}


class PositionIn(BaseModel):
    post: str
    rates: Decimal
    title: dict | None = None
    role_code: str | None = None
    basis: str | None = None


class PlanIn(BaseModel):
    positions: list[PositionIn]
    effective_from: date | None = None


@router.put("/nodes/{node_id}/positions")
def save_positions(node_id: str, body: PlanIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, "staff.manage", node_id)
    ver = service.save_positions(db, actor(request, p), node_id, [x.model_dump() for x in body.positions], body.effective_from)
    return {"version": ver.number, "effective_from": ver.effective_from}


class PersonIn(BaseModel):
    full_name: str
    ident: str
    specialty: str | None = None
    category: str | None = None
    category_until: date | None = None


@router.post("/persons", status_code=201)
def create_person(body: PersonIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    scope_nodes(db, p, "staff.person")   # право должно быть хотя бы где-то
    person = service.create_person(db, actor(request, p), **body.model_dump())
    return {"id": person.id, "full_name": person.full_name}


@router.get("/persons")
def persons(q: str = "", p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    rows = service.persons(db, scope_nodes(db, p, "staff.person"), p.account.id, q)
    return {"items": [{"id": x.id, "full_name": x.full_name, "ident": x.ident, "specialty": x.specialty, "category": x.category} for x in rows[:50]], "more": len(rows) > 50}


class ProposeIn(BaseModel):
    position_id: str
    person_id: str
    start_date: date
    kind: str = "main"


@router.post("/assignments", status_code=201)
def propose(body: ProposeIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    pos = service._position(db, body.position_id)
    require(db, p, "staff.propose", pos.node_id)
    a = service.propose(db, actor(request, p), position_id=body.position_id, person_id=body.person_id, start_date=body.start_date, kind=body.kind)
    return {"id": a.id, "status": a.status}


@router.get("/assignments")
def list_assignments(status: str | None = None, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return [_assignment(db, *row, me=p.account.id) for row in service.assignments(db, scope_nodes(db, p, "staff.view"), status)]


def _node_of(db: Session, assignment_id: str) -> str:
    return service._position(db, service._assignment(db, assignment_id).position_id).node_id


@router.post("/assignments/{assignment_id}/approve")
def approve(assignment_id: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, "staff.approve", _node_of(db, assignment_id))
    a = service.approve(db, actor(request, p), assignment_id)
    return {"id": a.id, "status": a.status, "account": account_of_person(db, a.person_id)}


class ReasonIn(BaseModel):
    reason: str


@router.post("/assignments/{assignment_id}/reject")
def reject(assignment_id: str, body: ReasonIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, "staff.approve", _node_of(db, assignment_id))
    a = service.reject(db, actor(request, p), assignment_id, body.reason)
    return {"id": a.id, "status": a.status}


class EndIn(BaseModel):
    end_date: date
    reason: str


@router.post("/assignments/{assignment_id}/end")
def propose_end(assignment_id: str, body: EndIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, "staff.propose", _node_of(db, assignment_id))
    a = service.propose_end(db, actor(request, p), assignment_id, body.end_date, body.reason)
    return {"id": a.id, "status": a.status}


@router.post("/assignments/{assignment_id}/approve-end")
def approve_end(assignment_id: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, "staff.approve", _node_of(db, assignment_id))
    a = service.approve_end(db, actor(request, p), assignment_id)
    return {"id": a.id, "status": a.status}


@router.get("/norms")
def get_norms(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Действующие нормативы и история версий."""
    require(db, p, "staff.norms", None)
    hist = registry.history(db, service.NORMS)
    who = account_labels(db, [h["published_by"] for h in hist if h["published_by"]])
    return {"content": registry.published(db, service.NORMS), "history": [{**h, "author": who.get(h["published_by"])} for h in hist]}


class NormsIn(BaseModel):
    content: dict
    comment: str = ""
    sample: dict | None = None     # {node_type, params} — пробный расчёт на примере


@router.post("/norms/check")
def check_norms(body: NormsIn, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Проверка черновика: ошибки, что изменится, пробный расчёт. Ничего не сохраняет (ТЗ, принцип 2)."""
    require(db, p, "staff.norms", None)
    current = registry.published(db, service.NORMS)
    content = {**body.content, "code": service.NORMS, "version": current["version"] + 1}
    errors = service.norms_check(db, content, lambda code: role_exists(db, code))
    preview = None
    if not errors and body.sample:
        from . import norms
        preview = {"before": norms.calculate(current, body.sample["node_type"], body.sample.get("params", {})),
                   "after": norms.calculate(content, body.sample["node_type"], body.sample.get("params", {}))}
    return {"errors": errors, "changes": [] if errors else service.norms_diff(current, content), "preview": preview, "next_version": content["version"]}


@router.post("/norms/publish")
def publish_norms(body: NormsIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, "staff.norms", None)
    return service.norms_publish(db, actor(request, p), body.content, body.comment, lambda code: role_exists(db, code))


class RollbackIn(BaseModel):
    version: int
    comment: str = ""


@router.post("/norms/rollback")
def rollback_norms(body: RollbackIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, "staff.norms", None)
    return service.norms_rollback(db, actor(request, p), body.version, body.comment, lambda code: role_exists(db, code))


class OfficialIn(BaseModel):
    node_id: str
    kind: str             # head — руководитель отдела; hr — служба управления персоналом
    person: PersonIn
    start_date: date


OFFICIALS = {"head": ("dept_head", {"ru": "Начальник отдела здравоохранения", "uz": "Sog'liqni saqlash bo'limi boshlig'i"}, "role.dept_head"),
             "hr": ("hr_officer", {"ru": "Специалист службы управления персоналом", "uz": "Kadrlar xizmati mutaxassisi"}, "role.hr")}


@router.post("/officials", status_code=201)
def appoint_official(body: OfficialIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Администратор Платформы создаёт руководителя отдела и его службу персонала (ТЗ 5.1)."""
    require(db, p, "staff.appoint_direct", body.node_id)
    if body.kind not in OFFICIALS:
        from dmd.core.errors import DomainError
        raise DomainError("staff.bad_official", "Напрямую назначаются только руководитель отдела (head) и служба персонала (hr).")
    post, title, role = OFFICIALS[body.kind]
    person = service.create_person(db, actor(request, p), **body.person.model_dump())
    a = service.appoint_direct(db, actor(request, p), node_id=body.node_id, post=post, title=title, role_code=role, person_id=person.id, start_date=body.start_date)
    return {"assignment_id": a.id, "person_id": person.id, "account": account_of_person(db, person.id)}
