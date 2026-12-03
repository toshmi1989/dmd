from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from dmd.core.db import get_db
from dmd.modules.identity.contract import Principal, auth

from . import service

router = APIRouter(prefix="/api/descriptions", tags=["registry"])
_row = lambda r: {"code": r.code, "title": r.content.get("title"), "kind": r.kind, "version": r.version, "status": r.status, "sha256": r.sha256, "source": r.source, "published_at": r.published_at}


@router.get("")
def listing(kind: str | None = None, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return [_row(r) for r in service.listing(db, kind)]


@router.get("/-/basis")
def basis(db: Session = Depends(get_db, scope="function")):
    """Обоснования по кодам — для значка «i» у ролей, разделов, форм. Без входа: экран выбора роли тоже показывает обоснование;
    это ссылки на нормативные акты, не персональные данные."""
    return {"items": service.basis_map(db)}


@router.get("/{code}")
def get(code: str, version: int | None = None, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    content = service.version(db, code, version) if version else service.published(db, code)
    return {"content": content, "history": [_row(r) for r in service.history(db, code)]}
