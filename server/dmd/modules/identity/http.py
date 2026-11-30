from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from dmd.core.config import settings
from dmd.core.db import get_db
from dmd.core.errors import Forbidden, NotFound
from dmd.modules.org import contract as org
from dmd.modules.registry import contract as registry

from . import service
from .contract import COOKIE, Principal, actor, auth, session_only
from .models import LoginLog

router = APIRouter(prefix="/api", tags=["identity"])


class LoginIn(BaseModel):
    login: str
    password: str
    code: str | None = None
    remember: bool = False


@router.post("/auth/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db, scope="function")):
    ip = request.client.host if request.client else None
    try:
        token, out = service.login(db, login=body.login, password=body.password, code=body.code, remember=body.remember, ip=ip)
    except service.LoginFailed:
        db.commit()   # отказ во входе тоже записывается в журнал входов и счётчик попыток
        raise
    response.set_cookie(COOKIE, token, httponly=True, secure=settings.cookie_secure, samesite="strict", path="/",
                        max_age=settings.session_remember_days * 86400 if body.remember else None)
    return out


@router.get("/auth/mode")
def mode(db: Session = Depends(get_db, scope="function")):
    """Режим входа — чтобы экран входа не запрашивал список ролей, когда он выключен (и не получал 404)."""
    return {"test_login": service.test_login_enabled(db)}


@router.get("/auth/test-roles")
def test_roles(db: Session = Depends(get_db, scope="function")):
    """Роли по регионам, районам и учреждениям — для входа выбором роли. Только в режиме испытаний (DMD_TEST_LOGIN=1)."""
    if not service.test_login_enabled(db):
        raise NotFound("auth.test_login_off", "Вход выбором роли выключен.")
    return {"items": service.picker_roles(db)}


class RoleLoginIn(BaseModel):
    account_id: str


@router.post("/auth/test-login")
def test_login(body: RoleLoginIn, request: Request, response: Response, db: Session = Depends(get_db, scope="function")):
    token = service.login_as_role(db, account_id=body.account_id, ip=request.client.host if request.client else None)
    response.set_cookie(COOKIE, token, httponly=True, secure=settings.cookie_secure, samesite="strict", path="/", max_age=settings.session_remember_days * 86400)
    return {"status": "ok"}


@router.post("/auth/logout")
def logout(response: Response, p: Principal = Depends(session_only), db: Session = Depends(get_db, scope="function")):
    service.logout(db, p)
    response.delete_cookie(COOKIE, path="/")
    return {"status": "ok"}


@router.get("/auth/me")
def me(p: Principal = Depends(session_only), db: Session = Depends(get_db, scope="function")):
    """Кто вошёл и какие у него рабочие места. Рабочее место определяется ролью должности (ТЗ 4.1)."""
    workplaces = []
    for g, r in p.grants:
        wp = registry.resolved(db, r.workplace, g.node_id) if r.workplace and registry.exists(db, r.workplace) else None
        node = org.node_info(db, g.node_id) if g.node_id else None
        workplaces.append({"grant_id": g.id, "role": r.code, "role_title": r.title, "node": node and {"id": node["id"], "name": node["name"], "type": node["type"]},
                           "permissions": r.permissions, "workplace": wp and {"code": wp["code"], "title": wp["title"], "sections": wp["sections"]}})
    pending = "enroll_2fa" if not p.session.twofa_ok else "change_password" if p.account.must_change_password and not p.session.test_login else None
    out = {"account": {"id": p.account.id, "login": p.account.login, "display_name": p.account.display_name}, "pending": pending, "workplaces": workplaces}
    if pending == "enroll_2fa":      # страницу могли перезагрузить: секрет нужен снова, пока второй фактор не подтверждён
        out.update(service.totp_enrolment(p.account))
    return out


class CodeIn(BaseModel):
    code: str


@router.post("/auth/2fa/confirm")
def confirm_2fa(body: CodeIn, p: Principal = Depends(session_only), db: Session = Depends(get_db, scope="function")):
    service.confirm_2fa(db, p, body.code)
    return {"status": "ok"}


class PasswordIn(BaseModel):
    old: str
    new: str


@router.post("/auth/password")
def change_password(body: PasswordIn, p: Principal = Depends(session_only), db: Session = Depends(get_db, scope="function")):
    service.change_password(db, p, body.old, body.new)
    return {"status": "ok"}


@router.post("/accounts/{account_id}/reset-password")
def reset_password(account_id: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Сброс пароля — в пределах своей области: во всех узлах, где у учётной записи есть роль, у сбрасывающего должно быть право."""
    nodes = service.account_nodes(db, account_id)
    if not nodes or not all(service.can(db, p, "account.reset_password", n) for n in nodes):
        raise Forbidden("access.denied", "Сбросить пароль можно только сотруднику своего подразделения.")
    acc, temp = service.reset_password(db, actor(request, p), account_id)
    return {"login": acc.login, "temporary_password": temp}   # показывается один раз


@router.get("/login-log")
def login_log(limit: int = 100, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    service.require(db, p, "audit.read", None)
    rows = db.scalars(select(LoginLog).order_by(LoginLog.ts.desc()).limit(min(limit, 500)))
    return [{"ts": r.ts, "login": r.login, "ip": r.ip, "ok": r.ok, "reason": r.reason} for r in rows]
