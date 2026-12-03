from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from dmd.core.db import get_db
from dmd.core.errors import Forbidden
from dmd.modules.identity.contract import Principal, actor, auth, require, scope_nodes
from dmd.modules.patients import contract as patients

from . import service

lab = APIRouter(prefix="/api/lab", tags=["lab"])
logistics = APIRouter(prefix="/api/logistics", tags=["logistics"])
fd = APIRouter(prefix="/api/fd", tags=["fd"])
spec = APIRouter(prefix="/api/specialist", tags=["specialist"])
router = APIRouter(prefix="/api/orders", tags=["orders"])
WORK, REVIEW, FD_WORK, SPEC_WORK = "lab.work", "orders.review", "fd.work", "specialist.work"
APPROVE, COURIER = "lab.approve", "logistics.work"


def _order(db: Session, p: Principal, order_id: str, permission: str):
    o = service.get(db, order_id)
    require(db, p, permission, o.node_id)
    if permission == FD_WORK:
        require(db, p, f"fd.cabinet.{service.fd_cabinet(db, o)}", o.node_id)     # врач УЗИ не открывает рентген и наоборот
    return o


CABINETS = ("fd", "us", "xray")


def _cabinets(db: Session, p: Principal) -> dict[str, list[str] | None]:
    out = {}
    for c in CABINETS:
        try:
            out[c] = scope_nodes(db, p, f"fd.cabinet.{c}")
        except Forbidden:
            pass
    return out


# ── Лаборатория ──

@lab.get("/worklist")
def worklist(done: int = 0, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Что ждёт лабораторию: назначено, проба взята, результат внесён (с done=1 — ещё подтверждённые)."""
    states = service.OPEN + (("confirmed",) if done else ())
    return service.worklist(db, scope_nodes(db, p, WORK), states)


def _lab_order(db: Session, p: Principal, order_id: str, permission: str, *, at_perform: bool = True):
    """Пункт сбора работает с назначением в своём учреждении; приём, ввод, отказ и утверждение — в учреждении, где делается анализ."""
    o = service.get(db, order_id)
    require(db, p, permission, (o.perform_node_id or o.node_id) if at_perform else o.node_id)
    return o


@lab.get("/orders/{order_id}")
def lab_order(order_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    o = service.get(db, order_id)
    scope = scope_nodes(db, p, WORK)
    if scope is not None and o.node_id not in scope and o.perform_node_id not in scope:
        require(db, p, WORK, o.node_id)
    return service.detail(db, o)


@lab.post("/orders/{order_id}/collect")
def collect(order_id: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.detail(db, service.collect(db, actor(request, p), _lab_order(db, p, order_id, WORK, at_perform=False)))


@lab.post("/orders/{order_id}/centrifuge")
def centrifuge(order_id: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.detail(db, service.centrifuge(db, actor(request, p), _lab_order(db, p, order_id, WORK, at_perform=False)))


class RejectIn(BaseModel):
    criterion: str
    note: str = ""


@lab.post("/orders/{order_id}/reject")
def reject(order_id: str, body: RejectIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.detail(db, service.reject(db, actor(request, p), _lab_order(db, p, order_id, WORK), body.criterion, body.note))


@lab.get("/process")
def process(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Правила процесса: критерии отказа, сроки, температурный режим — для экранов."""
    scope_nodes(db, p, WORK)
    return service.process(db)


@lab.get("/incoming")
def incoming(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Листы сопровождения, едущие к этой лаборатории."""
    return [service.transfer_out(db, t) for t in service.incoming(db, scope_nodes(db, p, WORK))]


class ReceiveIn(BaseModel):
    temp_c: float


@lab.post("/transfers/{transfer_id}/receive")
def receive(transfer_id: str, body: ReceiveIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    t = service.get_transfer(db, transfer_id)
    require(db, p, WORK, t.to_node_id)
    return service.transfer_out(db, service.receive_transfer(db, actor(request, p), t, body.temp_c))


@lab.get("/rejections")
def rejections(month: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Ежемесячный отчёт по отказам (месяц — 2026-11)."""
    return service.rejections_report(db, scope_nodes(db, p, WORK), month)


class QcIn(BaseModel):
    node_id: str | None = None
    kind: str = "daily"
    ok: bool = True
    note: str = ""


@lab.post("/qc", status_code=201)
def qc_add(body: QcIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    nodes = scope_nodes(db, p, WORK)
    node = body.node_id or (nodes[0] if nodes else None)
    require(db, p, WORK, node)
    r = service.record_qc(db, actor(request, p), node, body.kind, body.ok, body.note)
    return {"id": r.id, "day": r.day.isoformat(), "kind": r.kind, "ok": r.ok}


@lab.get("/qc")
def qc_get(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    nodes = scope_nodes(db, p, WORK)
    return {"records": service.qc_list(db, nodes), "done_today": [n for n in (nodes or []) if service.qc_done_today(db, n)]}


# ── Курьер ──

@logistics.get("/pending")
def courier_pending(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.pending_for_courier(db, scope_nodes(db, p, COURIER))


class TransferIn(BaseModel):
    order_ids: list[str]
    temp_c: float
    urgent: bool = False


@logistics.post("/transfers", status_code=201)
def courier_transfer(body: TransferIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    for i in body.order_ids:
        require(db, p, COURIER, service.get(db, i).node_id)
    return service.transfer_out(db, service.create_transfer(db, actor(request, p), body.order_ids, body.temp_c, body.urgent))


@logistics.get("/transfers")
def courier_transfers(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return [service.transfer_out(db, t) for t in service.transfers_of(db, scope_nodes(db, p, COURIER))]


class ResultsIn(BaseModel):
    values: dict[str, dict[str, Any]] = {}


@lab.put("/orders/{order_id}/results")
def results(order_id: str, body: ResultsIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.detail(db, service.enter(db, actor(request, p), _lab_order(db, p, order_id, WORK), body.values))


@lab.post("/orders/{order_id}/confirm")
def confirm(order_id: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """На месте подтверждает лаборатория; результат центральной лаборатории утверждает заведующий (право lab.approve)."""
    o = service.get(db, order_id)
    require(db, p, APPROVE if service.elsewhere(o) else WORK, o.perform_node_id or o.node_id)
    return service.detail(db, service.confirm(db, actor(request, p), o))


# ── Функциональная диагностика ──

@fd.get("/worklist")
def fd_worklist(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.fd_worklist(db, scope_nodes(db, p, FD_WORK), cabinets=_cabinets(db, p))


class DemoIn(BaseModel):
    code: str
    node_id: str


def _sandbox(db: Session) -> None:
    from dmd.modules.identity.contract import test_login_enabled
    if not test_login_enabled(db):
        raise Forbidden("orders.demo_off", "Намуна-исследования — только в испытательном режиме (вход выбором роли).")


@fd.get("/demo")
def fd_demo_options(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Что может создать диагност для проверки своего кабинета; пусто — испытательный режим выключен."""
    from dmd.modules.identity.contract import test_login_enabled
    if not test_login_enabled(db):
        return {"enabled": False, "items": []}
    return {"enabled": True, "items": service.fd_demo_options(db, _cabinets(db, p))}


@fd.post("/demo", status_code=201)
def fd_demo(body: DemoIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    _sandbox(db)
    require(db, p, FD_WORK, body.node_id)
    opts = {x["code"]: x for x in service.fd_demo_options(db, _cabinets(db, p))}
    if body.code not in opts:
        raise Forbidden("access.denied", "Это исследование не вашего кабинета.")
    require(db, p, f"fd.cabinet.{opts[body.code]['cabinet']}", body.node_id)
    return service.detail(db, service.fd_demo(db, actor(request, p), body.node_id, body.code))


@fd.get("/orders/{order_id}")
def fd_order(order_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.detail(db, _order(db, p, order_id, FD_WORK))


class ProtocolIn(BaseModel):
    answers: dict[str, Any] = {}


@fd.put("/orders/{order_id}/protocol")
def fd_protocol(order_id: str, body: ProtocolIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.detail(db, service.fd_save(db, actor(request, p), _order(db, p, order_id, FD_WORK), body.answers))


class ToolIn(BaseModel):
    state: dict[str, Any]


class ToolSignIn(BaseModel):
    state: dict[str, Any]
    conclusion: str
    rec: str = ""
    urgent: bool = False
    text: str = ""


@fd.put("/orders/{order_id}/tool")
def fd_tool(order_id: str, body: ToolIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    service.fd_tool_save(db, actor(request, p), _order(db, p, order_id, FD_WORK), body.state)
    return {"status": "ok"}


@fd.post("/orders/{order_id}/tool/sign")
def fd_tool_sign(order_id: str, body: ToolSignIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    o = service.fd_tool_sign(db, actor(request, p), _order(db, p, order_id, FD_WORK), body.state, body.conclusion, body.rec, body.urgent, body.text, p.account.display_name)
    return service.detail(db, o)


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
