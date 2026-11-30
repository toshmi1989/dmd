"""Платформа: приложение. Модульный монолит (ТЗ 3.1): одно развёртываемое приложение, внутри — модули с контрактами."""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from dmd.core.errors import DomainError
from dmd import demo_http
from dmd.modules.audit import http as audit_http
from dmd.modules.cabinet import http as cabinet_http
from dmd.modules.audit import service as _audit  # noqa: F401  подписка журнала на все события
from dmd.modules.forms import http as forms_http
from dmd.modules.identity import access_http
from dmd.modules.identity import http as identity_http
from dmd.modules.orders import http as orders_http
from dmd.modules.org import http as org_http
from dmd.modules.patients import http as patients_http
from dmd.modules.pharmacy import http as pharmacy_http
from dmd.modules.registry import constructor_http
from dmd.modules.registry import http as registry_http
from dmd.modules.routes import http as routes_http
from dmd.modules.staff import http as staff_http
from dmd.modules.visits import bookings_http, http as visits_http

app = FastAPI(title="Platforma", version="0.1.0", docs_url="/api/docs", openapi_url="/api/openapi.json")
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
    app.mount("/", StaticFiles(directory=_dist, html=True), name="web")
