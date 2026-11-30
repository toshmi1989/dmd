from datetime import date

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from dmd.core.db import get_db
from dmd.core.errors import DomainError, Forbidden
from dmd.modules.identity.contract import Principal, actor, auth, require, scope_nodes
from dmd.modules.patients import contract as patients

from . import service

router = APIRouter(prefix="/api/pharmacy", tags=["pharmacy"])
reqs = APIRouter(prefix="/api/requisitions", tags=["requisitions"])
WORK, CREATE, APPROVE = "pharmacy.work", "requisition.create", "requisition.approve"


def _node(db: Session, p: Principal, permission: str, node_id: str | None) -> str:
    nodes = scope_nodes(db, p, permission)
    node = node_id or (nodes[0] if nodes else None)
    if not node:
        raise DomainError("pharmacy.node_required", "Укажите учреждение.")
    require(db, p, permission, node)
    return node


@router.get("/rx")
def rx_to_dispense(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return [service.rx_out(db, r) for r in service.rx_list(db, scope_nodes(db, p, WORK))]


class DispenseIn(BaseModel):
    packs: int | None = None
    allergy_reason: str = ""


@router.post("/rx/{rx_id}/dispense")
def dispense(rx_id: str, request: Request, body: DispenseIn | None = None, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    r = service.get_rx(db, rx_id)
    require(db, p, WORK, r.node_id)
    return service.rx_out(db, service.dispense(db, actor(request, p), r, body.packs if body else None, body.allergy_reason if body else ""))


@router.get("/prescriptions")
def prescriptions(visit_id: str | None = None, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Врачу: статус рецептов его пациентов («ждёт отпуска», «отпущен», «отпущен частично»)."""
    return [service.rx_out(db, r) for r in service.rx_of(db, scope_nodes(db, p, "visits.work"), visit_id)]


@router.get("/stock")
def stock(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.stock(db, scope_nodes(db, p, WORK))


class ReceiveIn(BaseModel):
    drug: str
    qty: int
    expiry: str
    batch: str | None = None
    node_id: str | None = None


@router.post("/receive", status_code=201)
def receive(body: ReceiveIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    try:
        expiry = date.fromisoformat(body.expiry)
    except ValueError:
        raise DomainError("pharmacy.bad_date", "Срок годности указан неверно. Нужен вид 2028-06-30.")
    b = service.receive(db, actor(request, p), _node(db, p, WORK, body.node_id), body.drug, body.qty, expiry, body.batch)
    return {"id": b.id, "batch": b.batch, "qty": b.qty, "expiry": b.expiry.isoformat()}


class NodeIn(BaseModel):
    node_id: str | None = None


@router.post("/writeoff")
def writeoff(request: Request, body: NodeIn | None = None, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return {"batches": service.write_off_expired(db, actor(request, p), _node(db, p, WORK, body.node_id if body else None))}


@router.get("/moves")
def moves(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.moves(db, scope_nodes(db, p, WORK))


@router.get("/reimbursement")
def reimbursement(month: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.reimbursement(db, scope_nodes(db, p, WORK), month)


@router.get("/catalog")
def catalog(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Что можно заказать: лекарства и расходные материалы — для заявки кабинета."""
    for perm in (CREATE, WORK, APPROVE):
        if _has(db, p, perm):
            return [{k: i[k] for k in ("code", "title", "pack", "supply")} for i in service._items(db).values()]
    raise Forbidden("access.denied", "У вашей должности нет права на это действие.", permission=CREATE)


def _has(db: Session, p: Principal, perm: str) -> bool:
    try:
        scope_nodes(db, p, perm)
        return True
    except Forbidden:
        return False


# ── Заявки кабинетов ──

class ReqIn(BaseModel):
    cabinet: str
    items: list[dict]
    note: str = ""
    node_id: str | None = None


@reqs.post("", status_code=201)
def req_create(body: ReqIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    node = _node(db, p, CREATE, body.node_id)
    return service._req_out(db, service.req_create(db, actor(request, p), node, body.cabinet, body.items, body.note))


@reqs.get("")
def req_list(state: str | None = None, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Аптека и главная медсестра видят заявки учреждения; медсестра кабинета — свои."""
    states = tuple(state.split(",")) if state else None
    for perm in (WORK, APPROVE):
        if _has(db, p, perm):
            return service.req_list(db, scope_nodes(db, p, perm), states)
    mine = service.req_list(db, scope_nodes(db, p, CREATE), states)
    return [r for r in mine if r["created_by"] == p.account.id]


def _req(db: Session, p: Principal, req_id: str, permission: str):
    r = service.get_req(db, req_id)
    require(db, p, permission, r.node_id)
    return r


@reqs.post("/{req_id}/approve")
def approve(req_id: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service._req_out(db, service.req_decide(db, actor(request, p), _req(db, p, req_id, APPROVE), True))


@reqs.post("/{req_id}/reject")
def reject(req_id: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service._req_out(db, service.req_decide(db, actor(request, p), _req(db, p, req_id, APPROVE), False))


@reqs.post("/{req_id}/issue")
def issue(req_id: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service._req_out(db, service.req_issue(db, actor(request, p), _req(db, p, req_id, WORK)))
