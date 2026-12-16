import os

os.environ.setdefault("DMD_DATABASE_URL", "postgresql+psycopg://dmd:dmd@127.0.0.1:5432/dmd_test")
os.environ["DMD_COOKIE_SECURE"] = "0"

# Тесты идут на своём наборе описаний: ядро этапа 1 из боевого каталога + малые формы и справочники этапа 2 из fixtures.
# Так тесты не зависят от объёма и правок клинического содержания; боевой каталог целиком проверяет test_real_descriptions.py.
import shutil  # noqa: E402
import tempfile  # noqa: E402
from pathlib import Path  # noqa: E402

REAL = Path(__file__).resolve().parents[2] / "descriptions"
_dir = Path(tempfile.mkdtemp(prefix="dmd-descriptions-"))
for sub in ("roles", "workplaces", "vectors"):
    shutil.copytree(REAL / sub, _dir / sub)
for rel in ("dict/dict.org.node_types.json", "dict/dict.staff.norms.json", "forms/scr.angina.json"):
    (_dir / rel).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(REAL / rel, _dir / rel)
shutil.copytree(Path(__file__).parent / "fixtures" / "descriptions", _dir / "stage2")
os.environ["DMD_DESCRIPTIONS_DIR"] = str(_dir)

from datetime import datetime, timezone  # noqa: E402

import pyotp  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from dmd.core import clock  # noqa: E402
from dmd.core.config import settings  # noqa: E402
from dmd.core.db import SCHEMAS, create_schema, engine, session_scope  # noqa: E402
from dmd.core.events import Actor  # noqa: E402
from dmd.main import app  # noqa: E402
from dmd.modules.identity import service as identity  # noqa: E402
from dmd.modules.identity.models import Account  # noqa: E402
from dmd.modules.registry import service as registry  # noqa: E402

ADMIN_PASSWORD = "Admin-parol-2026"
T0 = datetime(2026, 11, 28, 8, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def fresh_db(request):
    """Каждый тест — на чистой базе с загруженными описаниями и первым администратором."""
    with engine.begin() as conn:
        for s in SCHEMAS:
            conn.execute(text(f"DROP SCHEMA IF EXISTS {s} CASCADE"))
    create_schema()
    clock.set_now(T0)
    with session_scope() as db:
        # Тест с меткой real_descriptions идёт на боевом каталоге описаний — на содержании, перенесённом из Прототипа.
        registry.load_dir(db, Actor.system(), REAL if request.node.get_closest_marker("real_descriptions") else settings.descriptions_dir)
        identity.create_platform_admin(db, "admin", ADMIN_PASSWORD, "Администратор Платформы")
    yield
    clock.set_now(None)


class Api:
    """Клиент одного пользователя: свои cookie, служебный заголовок, разбор ошибок."""

    def __init__(self):
        self.c = TestClient(app, headers={"x-requested-with": "dmd"})

    def call(self, method, url, expect=200, **json):
        r = self.c.request(method, url, json=json or None)
        assert r.status_code == expect, f"{method} {url}: {r.status_code} {r.text}"
        return r.json()

    def get(self, url, expect=200): return self.call("GET", url, expect)
    def post(self, url, expect=200, **json): return self.call("POST", url, expect, **json)
    def put(self, url, expect=200, **json): return self.call("PUT", url, expect, **json)
    def patch(self, url, expect=200, **json): return self.call("PATCH", url, expect, **json)

    def login(self, login, password, expect=200, **kw):
        return self.post("/api/auth/login", expect, login=login, password=password, **kw)


def totp_now(login: str) -> str:
    with session_scope() as db:
        secret = db.query(Account).filter_by(login=login).one().totp_secret
    return pyotp.TOTP(secret).at(clock.now())


@pytest.fixture
def admin() -> Api:
    """Администратор Платформы. Второй фактор не требуется (решение заказчика, 30.11.2026); он остаётся свойством роли — см. require_2fa."""
    api = Api()
    assert api.login("admin", ADMIN_PASSWORD)["status"] == "ok"
    return api


def require_2fa(*role_codes: str) -> None:
    """Включает обязательный второй фактор у ролей — публикацией новой версии описания роли (в конструкторе так же)."""
    import json
    for code in role_codes:
        content = json.loads(next((settings.descriptions_dir / "roles").glob(f"{code}.json")).read_text(encoding="utf-8"))
        with session_scope() as db:
            current = registry.published(db, code)
            registry.publish(db, Actor.system(), {**content, "version": current["version"] + 1, "requires_2fa": True}, "test")


def first_login(login: str, temp: str, new: str = "Yangi-parol-2026") -> Api:
    """Первый вход работника: временный пароль обязателен к смене."""
    api = Api()
    out = api.login(login, temp)
    if out["status"] == "enroll_2fa":      # роли со вторым фактором сначала подключают его
        api.post("/api/auth/2fa/confirm", code=pyotp.TOTP(out["totp_secret"]).at(clock.now()))
        assert api.get("/api/auth/me")["pending"] == "change_password"
    else:
        assert out["status"] == "change_password"
    api.post("/api/auth/password", old=temp, new=new)
    return api


PERSON = lambda name, ident: {"full_name": name, "ident": ident}


@pytest.fixture
def district(admin):
    """Район с руководителем и службой персонала, созданными администратором (ТЗ 5.1, первый шаг)."""
    region = admin.post("/api/org/nodes", 201, type="region", name="Namuna viloyati")
    d = admin.post("/api/org/nodes", 201, parent_id=region["id"], type="district", name="Namuna tumani")
    out = {"region": region, "district": d, "admin": admin}
    for kind, name, ident in (("head", "Ismoilov Rustam", "30101900000001"), ("hr", "Qodirova Malika", "40101900000002")):
        r = admin.post("/api/staff/officials", 201, node_id=d["id"], kind=kind, person=PERSON(name, ident), start_date="2026-11-28")
        temp = admin.post(f"/api/accounts/{r['account']['id']}/reset-password")
        out[kind] = first_login(temp["login"], temp["temporary_password"])
        out[kind + "_login"] = temp["login"]
    return out


def confirm_review(api, vid):
    """Проверка карты перед подписью: врач подтверждает каждый пункт (как кнопка «Tasdiqlayman»). Возвращает коды пунктов."""
    items = api.get(f"/api/visits/{vid}/review")["items"]
    for i in items:
        if not i["confirmed"]:
            api.put(f"/api/visits/{vid}/review/{i['code']}", ok=True)
    return [i["code"] for i in items]
