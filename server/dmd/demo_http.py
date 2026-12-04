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
    summary = {**summary, "district": demo.districts(db), "queue": demo.seed_queue(db)}   # участки: контингент врача и медсестры с историей визитов   # очередь в регистратуру всех учреждений — для передвижения карт по ролям
    was = identity.test_login_enabled(db)
    if not was:
        identity.set_test_login(db, actor(request, p), True)
    return {**summary, "test_login_enabled_now": not was}


def _test_mode(db: Session) -> None:
    from dmd.core.errors import NotFound
    if not identity.test_login_enabled(db):
        raise NotFound("auth.test_login_off", "Вход выбором роли выключен.")


@router.get("/waiting")
def waiting(db: Session = Depends(get_db, scope="function")):
    """Экран выбора роли: у каких назначений ждут пациенты (карточка мигает). Только в испытательном режиме — как и сам список ролей."""
    _test_mode(db)
    return {"items": demo.waiting(db)}


@router.post("/reset")
def reset(db: Session = Depends(get_db, scope="function")):
    """«Сбросить демо-передвижения»: только в испытательном режиме и только демо-пациенты песочницы (ПИНФЛ на «8»); настоящие данные не трогает."""
    _test_mode(db)
    return demo.reset_queue(db)
