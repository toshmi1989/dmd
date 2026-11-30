"""Вход выбором роли без пароля — только для испытаний (DMD_TEST_LOGIN=1). Администратор Платформы входит по логину и паролю."""
import pytest
from conftest import ADMIN_PASSWORD, Api

from dmd.core.config import settings


@pytest.fixture
def test_mode():
    object.__setattr__(settings, "test_login", True)
    yield
    object.__setattr__(settings, "test_login", False)


def test_it_is_off_by_default(district):
    """Без переменной окружения беспарольного входа нет вообще: ни списка, ни входа."""
    assert not settings.test_login
    assert Api().get("/api/auth/mode") == {"test_login": False}
    Api().get("/api/auth/test-roles", 404)
    acc = district["head"].get("/api/auth/me")["account"]
    assert Api().post("/api/auth/test-login", 404, account_id=acc["id"])["code"] == "auth.test_login_off"


def test_mode_is_reported_when_on(test_mode):
    assert Api().get("/api/auth/mode") == {"test_login": True}


def test_roles_are_listed_by_region_district_institution_without_the_admin(district, test_mode):
    head = district["head"]
    clinic = head.post("/api/org/nodes", 201, parent_id=district["district"]["id"], type="clinic2", name="1-son oilaviy poliklinika", params={"population": 24000})
    rows = {r["post"]: r for r in head.get(f"/api/staff/nodes/{clinic['id']}")["proposal"]["rows"] if r["rates"]}
    head.put(f"/api/staff/nodes/{clinic['id']}/positions", positions=[{"post": p, "rates": r["rates"]} for p, r in rows.items()])
    pos = {p["post"]: p for p in head.get(f"/api/staff/nodes/{clinic['id']}")["positions"]}
    from conftest import PERSON
    person = district["hr"].post("/api/staff/persons", 201, **PERSON("Aliyev Bobur", "30505800000013"))
    req = district["hr"].post("/api/staff/assignments", 201, position_id=pos["family_doctor"]["id"], person_id=person["id"], start_date="2026-11-28")
    head.post(f"/api/staff/assignments/{req['id']}/approve")

    items = Api().get("/api/auth/test-roles")["items"]
    by_person = {i["person"]: i for i in items}
    assert "Administrator Platformy" not in by_person and not any(i["role_code"] == "role.platform_admin" for i in items)     # админ — только с паролем
    doc = by_person["Aliyev Bobur"]
    assert [(p["type"], p["name"]) for p in doc["path"]] == [("region", "Namuna viloyati"), ("district", "Namuna tumani"), ("clinic2", "1-son oilaviy poliklinika")]
    assert doc["role_code"] == "role.family_doctor" and doc["role_title"]["uz"] == "Oilaviy shifokor"
    head_item = next(i for i in items if i["role_code"] == "role.dept_head")
    assert [p["type"] for p in head_item["path"]] == ["region", "district"]


def test_login_by_role_needs_no_password_no_code_no_password_change(district, test_mode):
    """Учётная запись, у которой пароль ещё не задан и стоит «сменить временный», входит и работает сразу."""
    hr_item = next(i for i in Api().get("/api/auth/test-roles")["items"] if i["role_code"] == "role.hr")
    api = Api()
    assert api.post("/api/auth/test-login", account_id=hr_item["account_id"]) == {"status": "ok"}
    me = api.get("/api/auth/me")
    assert me["pending"] is None and me["workplaces"][0]["role"] == "role.hr"
    api.get("/api/staff/persons")                                   # рабочее место открыто полностью
    assert "test_login" in [e["reason"] for e in district["admin"].get("/api/login-log") if e["ok"]]
    assert district["admin"].get("/api/audit?type=identity.test_login")[0]["payload"] == {"login": me["account"]["login"]}


def test_the_platform_admin_cannot_enter_without_a_password(district, test_mode):
    admin_id = district["admin"].get("/api/auth/me")["account"]["id"]
    assert Api().post("/api/auth/test-login", 403, account_id=admin_id)["code"] == "auth.password_required"
    assert Api().login("admin", ADMIN_PASSWORD)["status"] == "ok"      # логин и пароль работают, как раньше


def test_unknown_or_without_role_account_is_refused(district, test_mode):
    assert Api().post("/api/auth/test-login", 401, account_id="00000000-0000-0000-0000-000000000000")["code"] == "auth.inactive"


def test_switching_the_role_replaces_the_session(district, test_mode):
    items = {i["role_code"]: i for i in Api().get("/api/auth/test-roles")["items"]}
    api = Api()
    api.post("/api/auth/test-login", account_id=items["role.hr"]["account_id"])
    assert api.get("/api/auth/me")["workplaces"][0]["role"] == "role.hr"
    api.post("/api/auth/test-login", account_id=items["role.dept_head"]["account_id"])
    assert api.get("/api/auth/me")["workplaces"][0]["role"] == "role.dept_head"


def test_the_admin_switches_it_in_the_panel_and_it_is_audited(district):
    """Переключатель — в разделе админа «Kirish sozlamalari», в базе; журнал знает, кто и когда."""
    admin, head = district["admin"], district["head"]
    assert admin.get("/api/access")["test_login"] is False and Api().get("/api/auth/mode") == {"test_login": False}
    head.get("/api/access", 403)                                       # только администратор Платформы
    head.put("/api/access/test-login", 403, enabled=True)
    assert admin.put("/api/access/test-login", enabled=True) == {"test_login": True}
    assert Api().get("/api/auth/mode") == {"test_login": True}
    item = Api().get("/api/auth/test-roles")["items"][0]
    Api().post("/api/auth/test-login", account_id=item["account_id"])
    admin.put("/api/access/test-login", enabled=False)
    assert Api().get("/api/auth/mode") == {"test_login": False}
    Api().post("/api/auth/test-login", 404, account_id=item["account_id"])
    e = admin.get("/api/audit?type=identity.access.changed")
    assert [(x["payload"]["from"], x["payload"]["to"]) for x in e] == [(True, False), (False, True)] and e[0]["actor"]["login"] == "admin"


def test_role_login_properties_are_published_as_a_new_role_version(district):
    admin = district["admin"]
    roles = {r["code"]: r for r in admin.get("/api/access")["roles"]}
    assert roles["role.platform_admin"]["requires_password"] is True and roles["role.dept_head"]["requires_password"] is False
    out = admin.put("/api/access/roles/role.dept_head", requires_password=True)
    assert out["changed"] == {"requires_password": [False, True]}
    assert admin.get("/api/descriptions/role.dept_head")["content"]["requires_password"] is True
    admin.put("/api/access/roles/role.dept_head", enabled=None)            # без изменений — версия не растёт
    object.__setattr__(settings, "test_login", True)
    try:
        assert not any(i["role_code"] == "role.dept_head" for i in Api().get("/api/auth/test-roles")["items"])     # роль теперь только с паролем
    finally:
        object.__setattr__(settings, "test_login", False)
    admin.put("/api/access/roles/role.platform_admin", 400, requires_password=False)
    assert admin.put("/api/access/roles/role.hr", requires_2fa=True)["changed"] == {"requires_2fa": [False, True]}
    admin.put("/api/access/roles/role.nobody", 400, requires_2fa=True)
