"""Контракт модуля «Идентификация и доступ», версия 1.

Соседи получают: зависимость auth (кто вошёл), проверку права require, список узлов области scope_nodes.
События: identity.account.locked, .password_changed, .password_reset, .2fa_enabled, .disabled; identity.grant.created, .revoked.
Слушает: registry.description.published (роли), staff.assignment.approved, staff.assignment.ended.
"""
from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from dmd.core.db import get_db
from dmd.core.errors import Forbidden, Unauthorized
from dmd.core.events import Actor

from . import service
from .models import Account
from .service import Principal

CONTRACT_VERSION = 1
COOKIE = "sid"
__all__ = ["patient_cabinet_enabled", "set_patient_cabinet", "create_patient_account", "open_session", "Principal", "auth", "session_only", "require", "can", "scope_nodes", "actor", "account_of_person", "account_labels", "role_exists", "roles_at", "COOKIE"]


def session_only(request: Request, db: Session = Depends(get_db, scope="function")) -> Principal:
    """Вошедший пользователь, даже если ему ещё нужно сменить пароль или подключить второй фактор."""
    if request.method not in ("GET", "HEAD") and request.headers.get("x-requested-with") != "dmd":
        # Защита от подделки запросов с чужого сайта: изменяющий запрос обязан нести заголовок, который чужой сайт поставить не может.
        raise Unauthorized("auth.csrf", "Запрос отклонён: нет служебного заголовка.")
    p = service.resolve(db, request.cookies.get(COOKIE))
    request.state.principal = p
    return p


def auth(p: Principal = Depends(session_only)) -> Principal:
    """Полноценная сессия: пароль сменён, второй фактор подтверждён."""
    if not p.session.twofa_ok:
        raise Forbidden("auth.2fa_enroll_required", "Подключите второй фактор: без него эта роль не работает.")
    if p.account.must_change_password and not p.session.test_login:
        raise Forbidden("auth.password_change_required", "Смените временный пароль, чтобы продолжить.")
    return p


def actor(request: Request, p: Principal) -> Actor:
    return Actor(p.account.id, request.client.host if request.client else None)


def require(db: Session, p: Principal, permission: str, node_id: str | None) -> None:
    service.require(db, p, permission, node_id)


def can(db: Session, p: Principal, permission: str, node_id: str | None) -> bool:
    return service.can(db, p, permission, node_id)


def scope_nodes(db: Session, p: Principal, permission: str) -> list[str] | None:
    return service.scope_nodes(db, p, permission)


def account_labels(db: Session, ids: list[str]) -> dict[str, dict]:
    """Логин и имя по идентификаторам учётных записей — чтобы журнал показывал человека, а не идентификатор."""
    return service.account_labels(db, ids)


def roles_at(db: Session, p: Principal, node_id: str) -> list[str]:
    """Роли пользователя, действующие в узле (выданы в нём или выше)."""
    from dmd.modules.org import contract as org
    chain = set(org.ancestors(db, node_id))
    return [r.code for g, r in p.grants if g.node_id is None or g.node_id in chain]


def role_exists(db: Session, code: str) -> bool:
    return db.get(service.Role, code) is not None


def account_of_person(db: Session, person_id: str) -> dict | None:
    a = db.scalar(select(Account).where(Account.person_id == person_id))
    return {"id": a.id, "login": a.login, "enabled": a.enabled} if a else None


def patient_cabinet_enabled(db: Session) -> bool:
    return service.patient_cabinet_enabled(db)


def set_patient_cabinet(db: Session, actor: Actor, enabled: bool) -> None:
    service.set_patient_cabinet(db, actor, enabled)


def create_patient_account(db: Session, actor: Actor, *, patient_id: str, display_name: str, node_id: str, login_hint: str) -> str:
    return service.create_patient_account(db, actor, patient_id=patient_id, display_name=display_name, node_id=node_id, login_hint=login_hint).id


def open_session(db: Session, *, account_id: str, ip: str | None) -> str:
    return service.open_session(db, account_id=account_id, ip=ip)


def test_login_enabled(db: Session) -> bool:
    """Включён ли испытательный режим (вход выбором роли) — признак песочницы: только тогда доступны намуна-действия."""
    return service.test_login_enabled(db)


def holders(db: Session, role_code: str, node_id: str) -> list[dict]:
    """Кто занимает роль в узле (действующие назначения): для выбора семейного врача и медсестры участка."""
    from sqlalchemy import select

    from .models import Account, Grant
    rows = db.execute(select(Account.id, Account.display_name).join(Grant, Grant.account_id == Account.id)
                      .where(Grant.role_code == role_code, Grant.node_id == node_id, Grant.active.is_(True), Account.enabled.is_(True)).order_by(Account.display_name)).all()
    return [{"account_id": a, "name": n} for a, n in rows]
