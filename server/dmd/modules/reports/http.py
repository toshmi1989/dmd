from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from dmd.core import clock
from dmd.core.db import get_db
from dmd.core.errors import NotFound
from dmd.modules.identity.contract import Principal, auth, scope_nodes
from dmd.modules.registry import contract as registry

from . import service

router = APIRouter(prefix="/api/reports", tags=["reports"])
VIEW = "reports.view"


class RunIn(BaseModel):
    code: str | None = None
    definition: dict[str, Any] | None = None       # черновик определения из редактора: можно посчитать до публикации
    since: date | None = None
    until: date | None = None
    key: list[Any] | None = None


def _defn(db: Session, body: RunIn) -> dict:
    if body.definition:
        return body.definition
    if not body.code or not body.code.startswith("rep."):
        raise NotFound("reports.not_found", "Такого отчёта нет.")
    return registry.published(db, body.code)


def _period(body: RunIn) -> tuple[date, date]:
    today = clock.now().date()
    return body.since or today - timedelta(days=30), body.until or today


@router.get("")
def listing(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    scope_nodes(db, p, VIEW)
    return [{"code": r["code"], "title": r["title"]} for r in registry.published_of_kind(db, "report")]


@router.post("/run")
def run(body: RunIn, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    nodes = scope_nodes(db, p, VIEW)
    since, until = _period(body)
    return service.run(db, _defn(db, body), nodes, since, until)


@router.post("/drill")
def drill(body: RunIn, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    nodes = scope_nodes(db, p, VIEW)
    since, until = _period(body)
    return service.drill(db, _defn(db, body), nodes, since, until, body.key or [])


@router.post("/csv", response_class=PlainTextResponse)
def csv(body: RunIn, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    nodes = scope_nodes(db, p, VIEW)
    since, until = _period(body)
    return service.csv_of(service.run(db, _defn(db, body), nodes, since, until))
