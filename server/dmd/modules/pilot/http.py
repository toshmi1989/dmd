from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from dmd.core import clock
from dmd.core.db import get_db
from dmd.core.errors import Forbidden
from dmd.modules.identity.contract import Principal, actor, auth, require, scope_nodes
from dmd.modules.org import contract as org

from . import service

router = APIRouter(prefix="/api/pilot", tags=["pilot"])
MANAGE = "pilot.manage"


def _worker(db: Session, p: Principal) -> None:
    scope_nodes(db, p, "workplace.use")        # только работающие в системе: у пациента кабинета этого права нет


def _home(p: Principal, given: str | None) -> str | None:
    """Учреждение сотрудника: то, что прислал рабочий экран, иначе узел первого назначения."""
    return given or next((g.node_id for g, _ in p.grants if g.node_id), None)


def _nodes(db: Session, p: Principal) -> list[str] | None:
    """Узлы отчёта: где есть право и, если задано учреждение пилота, — только оно."""
    mine = scope_nodes(db, p, MANAGE)
    cfg = service.config(db)
    if not cfg.node_id:
        return mine
    sub = org.subtree(db, cfg.node_id)
    return sub if mine is None else [n for n in sub if n in mine]


@router.get("/me")
def me(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    try:
        _worker(db, p)
        worker = True
    except Forbidden:        # администратор платформы без рабочего места: опрос и замечания ему не показываются, но и ошибки нет
        worker = False
    c = service.config(db)
    return {"survey_due": worker and service.survey_due(db, p.account.id), "freeze_until": c.freeze_until.isoformat() if c.freeze_until and c.freeze_until >= clock.now().date() else None, "transfer_limit_s": c.transfer_limit_s}


class RemarkIn(BaseModel):
    kind: str
    severity: str
    text: str
    where: str = ""
    role_code: str | None = None
    node_id: str | None = None
    data_loss: bool = False


@router.post("/remarks", status_code=201)
def add_remark(body: RemarkIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    _worker(db, p)
    data = body.model_dump()
    data["node_id"] = _home(p, data["node_id"])
    return service.remark_out(service.add_remark(db, actor(request, p), **data))


@router.get("/remarks")
def remarks(status: str | None = None, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return [service.remark_out(r) for r in service.remarks(db, _nodes(db, p), status)]


class StatusIn(BaseModel):
    status: str
    resolution: str = ""


@router.put("/remarks/{remark_id}")
def set_status(remark_id: str, body: StatusIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, MANAGE, None)
    return service.remark_out(service.set_status(db, actor(request, p), remark_id, body.status, body.resolution))


class SurveyIn(BaseModel):
    score: int
    comment: str = ""
    node_id: str | None = None


@router.post("/survey", status_code=201)
def survey(body: SurveyIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    _worker(db, p)
    service.answer_survey(db, actor(request, p), body.score, body.comment, _home(p, body.node_id))
    return {"status": "ok"}


class TransferIn(BaseModel):
    visit_id: str
    seconds: int
    node_id: str | None = None


@router.post("/transfer", status_code=201)
def transfer(body: TransferIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    _worker(db, p)
    service.add_transfer(db, actor(request, p), body.visit_id, body.seconds, _home(p, body.node_id))
    return {"status": "ok"}


@router.get("/config")
def get_config(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    scope_nodes(db, p, MANAGE)
    return service.config_out(service.config(db))


class ConfigIn(BaseModel):
    node_id: str | None = None
    started_on: str | None = None
    baseline_nurse_min: float | None = None
    baseline_doctor_min: float | None = None
    transfer_limit_s: int = 60
    freeze_until: str | None = None


@router.put("/config")
def set_config(body: ConfigIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, MANAGE, None)
    return service.config_out(service.set_config(db, actor(request, p), body.model_dump()))


@router.get("/report")
def report(days: int = 14, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    nodes = _nodes(db, p)
    return service.report(db, nodes, clock.now() - timedelta(days=min(max(days, 1), 365)))
