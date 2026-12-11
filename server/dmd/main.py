"""Платформа: приложение. Модульный монолит (ТЗ 3.1): одно развёртываемое приложение, внутри — модули с контрактами."""
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from dmd.core.errors import DomainError
from dmd import demo_http
from dmd.modules.audit import http as audit_http
from dmd.modules.cabinet import http as cabinet_http
from dmd.modules.care import http as care_http
from dmd.modules.audit import service as _audit  # noqa: F401  подписка журнала на все события
from dmd.modules.forms import http as forms_http
from dmd.modules.integrations import http as integrations_http
from dmd.modules.identity import access_http
from dmd.modules.identity import http as identity_http
from dmd.modules.orders import http as orders_http
from dmd.modules.network import http as network_http
from dmd.modules.org import http as org_http
from dmd.modules.patients import http as patients_http
from dmd.modules.pharmacy import http as pharmacy_http
from dmd.modules.pilot import http as pilot_http
from dmd.modules.registry import constructor_http
from dmd.modules.reports import http as reports_http
from dmd.modules.registry import http as registry_http
from dmd.modules.registry import inherit_http
from dmd.modules.routes import http as routes_http
from dmd.modules.staff import http as staff_http
from dmd.modules.visits import bookings_http, http as visits_http



@asynccontextmanager
async def lifespan(_: FastAPI):
    # Назначенные публикации конструктора: раз в 20 секунд (ТЗ 6.3). Сбой не роняет приложение.
    async def tick():
        while True:
            await asyncio.sleep(20)
            try:
                await run_in_threadpool(_run_due)
            except Exception:  # noqa: BLE001
                pass
    task = asyncio.create_task(tick())
    # Бот Telegram (опрос скрининга, ТЗ 7.3): длинный опрос getUpdates — серверу не нужен открытый адрес. Включает администратор
    # на экране «Ovozli yordamchi» (care/voice_config.py); поток ждёт, пока опрос выключен или нет токена.
    import threading
    stop = threading.Event()
    from dmd.modules.cabinet import contract as cabinet
    from dmd.modules.care import survey, voice_config  # noqa: F401 — survey регистрирует обработчик
    threading.Thread(target=cabinet.bot_poll, args=(stop, lambda: voice_config.get()["telegram"]["polling"]), daemon=True, name="tg-poll").start()
    yield
    stop.set()
    task.cancel()


def _run_due() -> None:
    from dmd.core.db import session_scope
    from dmd.modules.registry import constructor
    with session_scope() as db:
        constructor.run_due(db)
    with session_scope() as db:
        from dmd.modules.integrations import service as integrations
        integrations.drain(db)
    with session_scope() as db:
        from dmd.modules.care import service as care
        care.sweep(db)
    with session_scope() as db:
        from dmd.modules.care import survey
        survey.sweep(db)


app = FastAPI(title="Platforma", version="0.1.0", docs_url="/api/docs", openapi_url="/api/openapi.json", lifespan=lifespan)


_slow = __import__("logging").getLogger("dmd.slow")


@app.middleware("http")
async def _slow_log(request: Request, call_next):
    """Sekin soʻrov jurnali: 3 soniyadan uzoq javob — yoʻl, holat va vaqt (qotib qolgan ekranni topish uchun)."""
    import time
    t, status = time.monotonic(), "error"
    try:
        r = await call_next(request)
        status = r.status_code
        return r
    finally:
        if (took := time.monotonic() - t) > 3:
            _slow.warning("SLOW %s %s %.1fs status=%s", request.method, request.url.path, took, status)
for m in (demo_http, identity_http, access_http, org_http, staff_http, audit_http, registry_http, forms_http, routes_http, patients_http, bookings_http, visits_http):
    app.include_router(m.router)
app.include_router(orders_http.lab)
app.include_router(orders_http.logistics)
app.include_router(orders_http.fd)
app.include_router(orders_http.spec)
app.include_router(orders_http.router)
app.include_router(pharmacy_http.router)
app.include_router(pharmacy_http.reqs)
app.include_router(cabinet_http.router)
app.include_router(constructor_http.router)
app.include_router(pilot_http.router)
app.include_router(reports_http.router)
app.include_router(network_http.router)
app.include_router(inherit_http.router)
app.include_router(integrations_http.router)
app.include_router(care_http.router)


@app.exception_handler(DomainError)
def domain_error(request: Request, exc: DomainError):
    # Ответ об ошибке: постоянный код (для клиента и перевода), что случилось и что делать, детали для перехода к месту.
    return JSONResponse(status_code=exc.status, content={"code": exc.code, "message": exc.message, "details": exc.details})


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


# Собранный клиент отдаётся тем же приложением: одна выкладка, один адрес (ТЗ 3.1).
from pathlib import Path  # noqa: E402

from fastapi.staticfiles import StaticFiles  # noqa: E402

_dist = Path(__file__).resolve().parents[2] / "web" / "dist"
if _dist.is_dir():
    from fastapi.responses import FileResponse  # noqa: E402

    @app.get("/m", include_in_schema=False)
    @app.get("/m/{rest:path}", include_in_schema=False)
    def patient_cabinet(rest: str = ""):
        """Кабинет пациента по адресу /m (кнопка бота Telegram): тот же клиент; маршрут #/m клиент ставит сам."""
        return FileResponse(_dist / "index.html", headers={"Cache-Control": "no-cache"})

    app.mount("/", StaticFiles(directory=_dist, html=True), name="web")
