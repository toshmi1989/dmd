from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from dmd.core.db import get_db
from dmd.modules.identity.contract import Principal, actor, auth, require

from . import constructor

router = APIRouter(prefix="/api/constructor", tags=["constructor"])
EDIT = "registry.manage"


def _p(db: Session, p: Principal, package_id: str):
    require(db, p, EDIT, None)
    return constructor._pkg(db, package_id)


class PackageIn(BaseModel):
    title: str
    fix: bool = False


def _locked(db: Session, p: Principal, pkg) -> None:
    """Утверждённые МЗ формы (locked) меняет только тот, у кого право registry.locked — администратор сети (ТЗ 6.2.6)."""
    if constructor.locked_codes(db, pkg):
        require(db, p, "registry.locked", None)


@router.post("/packages", status_code=201)
def create(body: PackageIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, EDIT, None)
    return constructor.package_out(db, constructor.create(db, actor(request, p), body.title, body.fix))


@router.get("/packages")
def packages(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, EDIT, None)
    return [constructor.package_out(db, x) for x in constructor.packages(db)]


@router.get("/packages/{package_id}")
def get(package_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    pkg = _p(db, p, package_id)
    return {**constructor.package_out(db, pkg), "drafts": [{"code": d.code, "base_version": d.base_version, "version": d.content["version"], "content": d.content} for d in constructor.drafts(db, pkg)]}


class DraftIn(BaseModel):
    content: dict[str, Any]


@router.put("/packages/{package_id}/drafts/{code}")
def save_draft(package_id: str, code: str, body: DraftIn, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    d = constructor.save_draft(db, _p(db, p, package_id), code, body.content)
    return {"code": d.code, "version": d.content["version"], "base_version": d.base_version}


@router.delete("/packages/{package_id}/drafts/{code}")
def delete_draft(package_id: str, code: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    constructor.delete_draft(db, _p(db, p, package_id), code)
    return {"status": "ok"}


@router.post("/packages/{package_id}/check")
def check(package_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return constructor.check(db, _p(db, p, package_id))


class PreviewIn(BaseModel):
    code: str
    answers: dict[str, Any] = {}
    patient: dict[str, Any] = {}
    role: str | None = None


@router.post("/packages/{package_id}/preview")
def preview(package_id: str, body: PreviewIn, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return constructor.preview(db, _p(db, p, package_id), body.code, body.answers, body.patient, body.role)


class CommentIn(BaseModel):
    comment: str


@router.post("/packages/{package_id}/publish")
def publish(package_id: str, body: CommentIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    pkg = _p(db, p, package_id)
    _locked(db, p, pkg)
    return constructor.package_out(db, constructor.publish(db, actor(request, p), pkg, body.comment))


@router.post("/packages/{package_id}/rollback")
def rollback(package_id: str, body: CommentIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return constructor.package_out(db, constructor.rollback(db, actor(request, p), _p(db, p, package_id), body.comment))


@router.get("/diff")
def diff(code: str, v_from: int, v_to: int, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, EDIT, None)
    return constructor.diff(db, code, v_from, v_to)


@router.get("/impact")
def impact(target: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Анализ влияния: кто использует описание («form.nurse.risk») или его поле («form.nurse.risk.smoke»)."""
    require(db, p, EDIT, None)
    return constructor.impact(db, target)


@router.get("/bank")
def bank(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Единый банк вопросов: таблица «вопрос × кому»."""
    require(db, p, EDIT, None)
    return constructor.bank(db)


class BankChange(BaseModel):
    form: str
    field: str
    asks: list[str] = []
    sees: list[str] = []


class BankIn(BaseModel):
    changes: list[BankChange]


@router.post("/packages/{package_id}/bank")
def bank_apply(package_id: str, body: BankIn, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return {"drafts": constructor.bank_apply(db, _p(db, p, package_id), [c.model_dump() for c in body.changes])}


@router.get("/links")
def links(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, EDIT, None)
    return constructor.links(db)


class ScheduleIn(BaseModel):
    at: datetime
    notice_minutes: int = 10
    comment: str


@router.post("/packages/{package_id}/schedule")
def schedule(package_id: str, body: ScheduleIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    at = body.at if body.at.tzinfo else body.at.replace(tzinfo=timezone.utc)
    pkg = _p(db, p, package_id)
    _locked(db, p, pkg)
    return constructor.package_out(db, constructor.schedule(db, actor(request, p), pkg, at, body.notice_minutes, body.comment))


@router.delete("/packages/{package_id}/schedule")
def unschedule(package_id: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return constructor.package_out(db, constructor.unschedule(db, actor(request, p), _p(db, p, package_id)))


class RulesRunIn(BaseModel):
    given: dict[str, Any] = {}
    patient: dict[str, Any] = {}


@router.post("/packages/{package_id}/rules/run")
def rules_run(package_id: str, body: RulesRunIn, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Песочница правил: что сработает на заданных фактах — по действующим правилам и черновикам этого пакета."""
    return constructor.rules_run(db, _p(db, p, package_id), body.given, body.patient)


class NoticeTestIn(BaseModel):
    code: str
    payload: dict[str, Any] = {}


@router.post("/packages/{package_id}/notices/preview")
def notice_preview(package_id: str, body: NoticeTestIn, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return constructor.notice_preview(db, _p(db, p, package_id), body.code, body.payload)


class DocPreviewIn(BaseModel):
    code: str
    document_id: str
    lang: str = "uz"


@router.post("/packages/{package_id}/documents/preview")
def document_preview(package_id: str, body: DocPreviewIn, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return constructor.document_preview(db, _p(db, p, package_id), body.code, body.document_id, body.lang)


@router.get("/sample-documents")
def sample_documents(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, EDIT, None)
    return constructor.sample_documents(db)


@router.get("/rules/conflicts")
def rule_conflicts(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Все конфликты правил сейчас: предлагает × не рекомендует при совместимых условиях."""
    require(db, p, EDIT, None)
    return constructor.rule_conflicts(db)


@router.get("/map")
def role_map(package_id: str | None = None, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Карта ролей: рабочее место, разделы, этапы и карточки, вопросники — с черновиками пакета, если он указан."""
    require(db, p, EDIT, None)
    return constructor.role_map(db, _p(db, p, package_id) if package_id else None)


@router.get("/notices")
def notices(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Предупреждение о скорой публикации — любому вошедшему: рабочее место показывает его вверху."""
    return constructor.notices(db)


@router.get("/coverage")
def coverage(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, EDIT, None)
    return constructor.coverage(db)


@router.get("/basis")
def basis(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, EDIT, None)
    return constructor.basis_report(db)
