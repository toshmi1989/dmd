"""Кнопка «Загрузить демонстрационные данные» в админ-панели. Оркестратор вне модулей: ходит в сервисы модулей, поэтому не лежит в dmd/modules."""
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from dmd import demo
from dmd.core.db import get_db
from dmd.modules.identity import service as identity
from dmd.modules.identity.contract import Principal, actor, auth, require

router = APIRouter(prefix="/api/demo", tags=["demo"])


@router.post("/load")
def load(request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Структура, штат, роли, тестовые пациенты, очередь и история карт. Заодно включает вход выбором роли, чтобы сразу тестировать."""
    require(db, p, "access.manage", None)
    if demo.exists(db):
        summary = demo.top_up(db)            # загружено прежней версией — дозаполнить новых сотрудников (рентгенолог, врач ФД)
    else:
        summary = demo.load(db)
    was = identity.test_login_enabled(db)
    if not was:
        identity.set_test_login(db, actor(request, p), True)
    return {**summary, "test_login_enabled_now": not was}
