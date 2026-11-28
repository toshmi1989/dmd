"""Критерий приёмки этапа 1 (ТЗ, раздел 13): цепочка 5.1 работает целиком.

Администратор создаёт руководителя и службу персонала → руководитель создаёт структуру и штат → кадры предлагают работника →
после подтверждения руководителя вход открывает рабочее место должности.
"""
from conftest import PERSON, Api, first_login


def build_clinic(d, population=24000):
    head = d["head"]
    clinic = head.post("/api/org/nodes", 201, parent_id=d["district"]["id"], type="clinic2", name="1-son oilaviy poliklinika", params={"population": population})
    prop = head.get(f"/api/staff/nodes/{clinic['id']}")["proposal"]
    head.put(f"/api/staff/nodes/{clinic['id']}/positions", positions=[{"post": r["post"], "rates": r["rates"]} for r in prop["rows"] if r["rates"]])
    return clinic


def position(api, clinic, post):
    return next(p for p in api.get(f"/api/staff/nodes/{clinic['id']}")["positions"] if p["post"] == post)


def test_chain_5_1_end_to_end(district):
    head, hr, admin = district["head"], district["hr"], district["admin"]

    # Руководитель видит рабочее место своей должности.
    me = head.get("/api/auth/me")
    assert me["workplaces"][0]["role"] == "role.dept_head" and me["workplaces"][0]["workplace"]["code"] == "wp.dept_head"

    # Руководитель создаёт структуру и определяет штат в пределах нормативов.
    clinic = build_clinic(district)
    fam = position(head, clinic, "family_doctor")
    assert fam["rates"] == 8 and fam["free"] == 8 and fam["role_code"] == "role.family_doctor"

    # Служба персонала вносит работника и предлагает его на свободную ставку.
    person = hr.post("/api/staff/persons", 201, **PERSON("Aliyev Bobur", "30505800000003"), specialty="Oilaviy shifokor")
    req = hr.post("/api/staff/assignments", 201, position_id=fam["id"], person_id=person["id"], start_date="2026-12-01")
    assert req["status"] == "proposed"
    fam = position(head, clinic, "family_doctor")
    assert fam["proposed"] == 1 and fam["free"] == 7        # состояние ставки: предложен кандидат

    # До подтверждения учётной записи нет: войти нельзя.
    pending = head.get("/api/staff/assignments?status=proposed")
    assert len(pending) == 1 and pending[0]["account"] is None

    # Руководитель подтверждает — работник в штате, учётная запись включена с ролью должности.
    done = head.post(f"/api/staff/assignments/{req['id']}/approve")
    assert done["status"] == "approved" and done["account"]["enabled"] is True
    fam = position(head, clinic, "family_doctor")
    assert fam["occupied"] == 1 and fam["proposed"] == 0 and fam["free"] == 7

    # Вход работника открывает рабочее место должности.
    temp = head.post(f"/api/accounts/{done['account']['id']}/reset-password")
    doctor = first_login(temp["login"], temp["temporary_password"])
    me = doctor.get("/api/auth/me")
    wp = me["workplaces"][0]
    assert wp["role"] == "role.family_doctor" and wp["node"]["id"] == clinic["id"]
    assert wp["workplace"]["code"] == "wp.family_doctor" and [s["code"] for s in wp["workplace"]["sections"]][0] == "visit"

    # Врач не управляет штатом: права проверяет сервер.
    doctor.put(f"/api/staff/nodes/{clinic['id']}/positions", 403, positions=[])

    # Вся цепочка есть в журнале аудита: кто, что, когда.
    types = [e["type"] for e in admin.get("/api/audit?limit=500")]
    for t in ("org.node.created", "staff.plan.saved", "staff.person.created", "staff.assignment.proposed", "staff.assignment.approved", "identity.grant.created", "identity.account.password_reset"):
        assert t in types, t


def test_account_does_not_work_without_approved_assignment(district):
    head, hr = district["head"], district["hr"]
    clinic = build_clinic(district)
    fam = position(head, clinic, "family_doctor")
    person = hr.post("/api/staff/persons", 201, **PERSON("Saidov Otabek", "30505800000004"))
    req = hr.post("/api/staff/assignments", 201, position_id=fam["id"], person_id=person["id"], start_date="2026-12-01")
    # Отклонение — с причиной; ставка снова свободна.
    head.post(f"/api/staff/assignments/{req['id']}/reject", 400, reason=" ")
    assert head.post(f"/api/staff/assignments/{req['id']}/reject", reason="Нет сертификата")["status"] == "rejected"
    assert position(head, clinic, "family_doctor")["free"] == 8
    assert head.get("/api/staff/assignments?status=rejected")[0]["account"] is None


def test_hr_cannot_approve_and_head_cannot_be_bypassed(district):
    head, hr, admin = district["head"], district["hr"], district["admin"]
    clinic = build_clinic(district)
    fam = position(head, clinic, "family_doctor")
    person = hr.post("/api/staff/persons", 201, **PERSON("Hamidova Zilola", "40505800000005"))
    req = hr.post("/api/staff/assignments", 201, position_id=fam["id"], person_id=person["id"], start_date="2026-12-01")
    hr.post(f"/api/staff/assignments/{req['id']}/approve", 403)          # кадры не подтверждают (ТЗ 5.6)
    admin.post(f"/api/staff/assignments/{req['id']}/approve", 403)       # администратор не назначает рядовых в обход руководителя
    hr.put(f"/api/staff/nodes/{clinic['id']}/positions", 403, positions=[])   # кадры не меняют штат
    hr.post("/api/org/nodes", 403, parent_id=district["district"]["id"], type="clinic1", name="x")   # и структуру


def test_head_cannot_touch_another_district(district):
    admin, head = district["admin"], district["head"]
    other = admin.post("/api/org/nodes", 201, parent_id=district["region"]["id"], type="district", name="Boshqa tuman")
    head.post("/api/org/nodes", 403, parent_id=other["id"], type="clinic2", name="x")
    assert other["id"] not in [n["id"] for n in head.get("/api/org/tree")]
    head.get(f"/api/staff/nodes/{other['id']}", 403)


def test_no_more_staff_than_approved_rates(district):
    head, hr = district["head"], district["hr"]
    clinic = build_clinic(district)
    chief = position(head, clinic, "head")                 # заведующий — одна ставка
    a = hr.post("/api/staff/persons", 201, **PERSON("Karimov Anvar", "30505800000006"))
    b = hr.post("/api/staff/persons", 201, **PERSON("Tursunov Jasur", "30505800000007"))
    hr.post("/api/staff/assignments", 201, position_id=chief["id"], person_id=a["id"], start_date="2026-12-01")
    err = hr.post("/api/staff/assignments", 409, position_id=chief["id"], person_id=b["id"], start_date="2026-12-01")
    assert err["code"] == "staff.no_free_rate"


def test_dismissal_goes_the_same_way_and_disables_the_account(district):
    head, hr = district["head"], district["hr"]
    clinic = build_clinic(district)
    fam = position(head, clinic, "family_doctor")
    person = hr.post("/api/staff/persons", 201, **PERSON("Nazarov Ilhom", "30505800000008"))
    req = hr.post("/api/staff/assignments", 201, position_id=fam["id"], person_id=person["id"], start_date="2026-12-01")
    acc = head.post(f"/api/staff/assignments/{req['id']}/approve")["account"]
    temp = head.post(f"/api/accounts/{acc['id']}/reset-password")
    doctor = first_login(temp["login"], temp["temporary_password"])
    hr.post(f"/api/staff/assignments/{req['id']}/end", end_date="2026-12-31", reason="По собственному желанию")
    assert head.post(f"/api/staff/assignments/{req['id']}/approve-end")["status"] == "ended"
    doctor.get("/api/auth/me", 401)                                         # сессия завершена
    assert Api().login(temp["login"], "Yangi-parol-2026", 401)["code"] == "auth.inactive"
    assert position(head, clinic, "family_doctor")["free"] == 8             # ставка свободна, история назначения сохранена
    assert head.get("/api/staff/assignments?status=ended")[0]["person"]["full_name"] == "Nazarov Ilhom"


def test_admin_appoints_directly_only_head_and_hr(district):
    admin = district["admin"]
    admin.post("/api/staff/officials", 400, node_id=district["district"]["id"], kind="doctor", person=PERSON("X Y", "30101900000098"), start_date="2026-11-28")
