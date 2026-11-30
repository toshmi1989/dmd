from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from dmd.core.db import get_db
from dmd.modules.identity.contract import Principal, actor, auth, require, scope_nodes
from dmd.modules.patients import contract as patients

from . import service

lab = APIRouter(prefix="/api/lab", tags=["lab"])
fd = APIRouter(prefix="/api/fd", tags=["fd"])
spec = APIRouter(prefix="/api/specialist", tags=["specialist"])
router = APIRouter(prefix="/api/orders", tags=["orders"])
WORK, REVIEW, FD_WORK, SPEC_WORK = "lab.work", "orders.review", "fd.work", "specialist.work"


def _order(db: Session, p: Principal, order_id: str, permission: str):
    o = service.get(db, order_id)
    require(db, p, permission, o.node_id)
    return o


# ── Лаборатория ──

@lab.get("/worklist")
def worklist(done: int = 0, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Что ждёт лабораторию: назначено, проба взята, результат внесён (с done=1 — ещё подтверждённые)."""
    states = service.OPEN + (("confirmed",) if done else ())
    return service.worklist(db, scope_nodes(db, p, WORK), states)


@lab.get("/orders/{order_id}")
def lab_order(order_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.detail(db, _order(db, p, order_id, WORK))


@lab.post("/orders/{order_id}/collect")
def collect(order_id: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.detail(db, service.collect(db, actor(request, p), _order(db, p, order_id, WORK)))


class ResultsIn(BaseModel):
    values: dict[str, dict[str, Any]] = {}


@lab.put("/orders/{order_id}/results")
def results(order_id: str, body: ResultsIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.detail(db, service.enter(db, actor(request, p), _order(db, p, order_id, WORK), body.values))


@lab.post("/orders/{order_id}/confirm")
def confirm(order_id: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.detail(db, service.confirm(db, actor(request, p), _order(db, p, order_id, WORK)))


# ── Функциональная диагностика ──

@fd.get("/worklist")
def fd_worklist(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.fd_worklist(db, scope_nodes(db, p, FD_WORK))


@fd.get("/orders/{order_id}")
def fd_order(order_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.detail(db, _order(db, p, order_id, FD_WORK))


class ProtocolIn(BaseModel):
    answers: dict[str, Any] = {}


@fd.put("/orders/{order_id}/protocol")
def fd_protocol(order_id: str, body: ProtocolIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.detail(db, service.fd_save(db, actor(request, p), _order(db, p, order_id, FD_WORK), body.answers))


@fd.post("/orders/{order_id}/sign")
def fd_sign(order_id: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.detail(db, service.fd_sign(db, actor(request, p), _order(db, p, order_id, FD_WORK), p.account.display_name))


# ── Специалист: направление → заключение (то же исполнение, что у протокола диагностики) ──

@spec.get("/worklist")
def spec_worklist(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.fd_worklist(db, scope_nodes(db, p, SPEC_WORK), "referral")


@spec.get("/orders/{order_id}")
def spec_order(order_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.detail(db, _order(db, p, order_id, SPEC_WORK))


@spec.put("/orders/{order_id}/protocol")
def spec_protocol(order_id: str, body: ProtocolIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.detail(db, service.fd_save(db, actor(request, p), _order(db, p, order_id, SPEC_WORK), body.answers))


@spec.post("/orders/{order_id}/sign")
def spec_sign(order_id: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.detail(db, service.fd_sign(db, actor(request, p), _order(db, p, order_id, SPEC_WORK), p.account.display_name))


# ── Врач и пациент ──

@router.get("/inbox")
def inbox(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Пришедшие результаты по пациентам врача: ждущие просмотра — первыми."""
    return [service.detail(db, o) for o in service.inbox(db, scope_nodes(db, p, "visits.work"))]


@router.get("")
def of_visit(visit_id: str | None = None, patient_id: str | None = None, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Назначения визита или пациента с результатами — для врача (непросмотренные помечены)."""
    if visit_id:
        items = service.of_visit(db, visit_id)
    else:
        items = service.of_patient(db, patient_id or "")
    for o in items:
        require(db, p, "visits.work", o.node_id)
    return [service.detail(db, o) for o in items]


@router.post("/{order_id}/review")
def review(order_id: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.detail(db, service.review(db, actor(request, p), _order(db, p, order_id, REVIEW)))


@router.get("/visible")
def visible(patient_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Что видит пациент: только просмотренное врачом. Пока вход пациента не сделан — так проверяется то, что он увидит."""
    node = patients.info(db, patient_id)["node_id"]
    require(db, p, "visits.work", node)
    return [service.detail(db, o) for o in service.of_patient(db, patient_id, only_reviewed=True)]
