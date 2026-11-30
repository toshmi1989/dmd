"""Область данных (ТЗ 4.2) и поправки по замечаниям клиента."""
from conftest import ADMIN_PASSWORD, PERSON, Api


def test_hr_sees_only_persons_of_own_scope(district):
    admin, hr = district["admin"], district["hr"]
    other = admin.post("/api/org/nodes", 201, parent_id=district["region"]["id"], type="district", name="Boshqa tuman")
    admin.post("/api/staff/officials", 201, node_id=other["id"], kind="head", person=PERSON("Begona Rahbar", "30101900000099"), start_date="2026-11-28")
    mine = hr.post("/api/staff/persons", 201, **PERSON("Aliyev Bobur", "30505800000003"))
    names = [x["full_name"] for x in hr.get("/api/staff/persons")["items"]]
    assert "Begona Rahbar" not in names and "Aliyev Bobur" in names and "Ismoilov Rustam" in names
    assert hr.get("/api/staff/persons?q=Aliyev")["items"][0]["id"] == mine["id"]
    assert "Begona Rahbar" in [x["full_name"] for x in admin.get("/api/staff/persons")["items"]]


def test_person_identifier_is_checked(district):
    assert district["hr"].post("/api/staff/persons", 400, **PERSON("X Y", "123"))["code"] == "staff.bad_ident"


def test_assignments_mark_own_requests_and_audit_names_the_actor(district):
    hr, head, admin = district["hr"], district["head"], district["admin"]
    rows = hr.get("/api/staff/assignments")
    assert rows and not any(r["mine"] for r in rows)            # прямые назначения администратора — не заявки кадров
    e = admin.get("/api/audit?type=org.node.created")[0]
    assert e["actor"] == {"login": "admin", "display_name": "Администратор Платформы"}
    assert head.post("/api/auth/password", 400, old="Yangi-parol-2026", new="x1")["details"]["min_length"] >= 8


def test_second_factor_secret_survives_page_reload(admin):
    from conftest import require_2fa
    require_2fa("role.platform_admin")
    api = Api()
    secret = api.login("admin", ADMIN_PASSWORD)["totp_secret"]
    assert api.get("/api/auth/me")["totp_secret"] == secret
