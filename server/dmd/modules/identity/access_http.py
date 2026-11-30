"""Настройки доступа для администратора Платформы: переключатели входа (раздел «Kirish sozlamalari»)."""
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from dmd.core.db import get_db
from dmd.core.errors import DomainError
from dmd.modules.registry import contract as registry

from . import service
from .contract import Principal, actor, auth, require

router = APIRouter(prefix="/api/access", tags=["access"])
ALWAYS_PASSWORD = "role.platform_admin"       # администратор Платформы всегда входит с паролем (решение заказчика)


@router.get("")
def get_access(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, "access.manage", None)
    return {"test_login": service.test_login_enabled(db), "patient_cabinet": service.patient_cabinet_enabled(db), "roles": service.role_switches(db), "always_password": ALWAYS_PASSWORD}


class FlagIn(BaseModel):
    enabled: bool


@router.put("/test-login")
def set_test_login(body: FlagIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Вход выбором роли без пароля. Включать только в песочнице: без пароля любой, кто открыл адрес, входит под любой ролью, кроме защищённых паролем."""
    require(db, p, "access.manage", None)
    service.set_test_login(db, actor(request, p), body.enabled)
    return {"test_login": body.enabled}


@router.put("/patient-cabinet")
def set_patient_cabinet(body: FlagIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Кабинет пациента в испытательном режиме: можно зарегистрироваться вымышленным пациентом (ПИНФЛ начинается с 9)."""
    require(db, p, "access.manage", None)
    service.set_patient_cabinet(db, actor(request, p), body.enabled)
    return {"patient_cabinet": body.enabled}


class RoleSwitchIn(BaseModel):
    requires_password: bool | None = None
    requires_2fa: bool | None = None


@router.put("/roles/{code}")
def set_role(code: str, body: RoleSwitchIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Свойства входа роли меняются публикацией новой версии описания роли — так же, как это будет делать конструктор."""
    require(db, p, "access.manage", None)
    if code == ALWAYS_PASSWORD and body.requires_password is False:
        raise DomainError("access.admin_password", "Администратор Платформы всегда входит с паролем — это свойство нельзя снять.")
    if not registry.exists(db, code):
        raise DomainError("access.unknown_role", "Такой роли нет.")
    content = dict(registry.published(db, code))
    changed = {}
    for field in ("requires_password", "requires_2fa"):
        want = getattr(body, field)
        if want is not None and bool(content.get(field, False)) != want:
            changed[field] = [bool(content.get(field, False)), want]
            content[field] = want
    if changed:
        content["version"] += 1
        registry.publish(db, actor(request, p), content, "admin-panel:access")
    return {"code": code, "changed": changed}
