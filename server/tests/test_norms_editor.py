"""Редактор штатных нормативов (ТЗ 5.4, 6.2.3; решение заказчика: нормативы больницы вносит администратор)."""
import copy


def hospital_set():
    post = lambda code, rule, **kw: {"post": code, "title": {"ru": code, "uz": code}, "rule": rule, **kw}
    return {"rounding": "hospital", "posts": [
        post("chief", {"type": "per_institution", "n": 1}),
        post("surgeon", {"type": "per_beds", "profile": "surgery", "per": 20}, role="role.specialist"),
        post("cardiologist_cdo", {"type": "per_10000", "rate": 0.3, "min": 1}),
        post("post_nurse", {"type": "round_the_clock", "rates": 4.75})]}


def test_admin_enters_hospital_norms_and_they_work(district):
    admin, head = district["admin"], district["head"]
    got = admin.get("/api/staff/norms")
    draft = copy.deepcopy(got["content"])
    draft["sets"]["hospital"] = hospital_set()
    sample = {"node_type": "hospital", "params": {"population": 120000, "beds": {"surgery": 45}}}
    chk = admin.post("/api/staff/norms/check", content=draft, sample=sample)
    assert chk["errors"] == [] and {c["post"] for c in chk["changes"]} == {"chief", "surgeon", "cardiologist_cdo", "post_nurse"}
    assert chk["preview"]["before"]["supported"] is False
    assert {r["post"]: r["rates"] for r in chk["preview"]["after"]["rows"]} == {"chief": 1, "surgeon": 2.25, "cardiologist_cdo": 3.5, "post_nurse": 4.75}
    assert admin.get("/api/staff/norms")["content"]["version"] == got["content"]["version"]      # проверка ничего не сохраняет
    assert admin.post("/api/staff/norms/publish", 400, content=draft)["code"] == "staff.norms.comment_required"
    out = admin.post("/api/staff/norms/publish", content=draft, comment="Приказ МЗ № 186, прил. 2")
    assert out["version"] == got["content"]["version"] + 1
    # Руководитель сразу получает предложение штата для больницы.
    hosp = head.post("/api/org/nodes", 201, parent_id=district["district"]["id"], type="hospital", name="Markaziy shifoxona", params=sample["params"])
    rows = {r["post"]: r["rates"] for r in head.get(f"/api/staff/nodes/{hosp['id']}")["proposal"]["rows"]}
    assert rows["surgeon"] == 2.25
    e = admin.get("/api/audit?type=staff.norms.published")[0]
    assert e["payload"]["comment"] == "Приказ МЗ № 186, прил. 2" and e["actor"]["login"] == "admin"
    assert admin.post("/api/staff/norms/publish", 409, content=draft, comment="x")["code"] == "staff.norms.no_changes"


def test_broken_norms_are_not_published_and_say_why(district):
    admin = district["admin"]
    base = admin.get("/api/staff/norms")["content"]
    cases = []
    d = copy.deepcopy(base); d["sets"]["clinic2"]["posts"][2]["rule"] = {"type": "per_population"}; cases.append((d, "per"))
    d = copy.deepcopy(base); d["sets"]["clinic2"]["posts"][2]["role"] = "role.nobody"; cases.append((d, "role.nobody"))
    d = copy.deepcopy(base); d["sets"]["clinic2"]["rounding"] = "nowhere"; cases.append((d, "nowhere"))
    d = copy.deepcopy(base); d["sets"]["spaceport"] = hospital_set(); cases.append((d, "spaceport"))
    d = copy.deepcopy(base); d["sets"]["clinic2"]["posts"] = [p for p in d["sets"]["clinic2"]["posts"] if p["post"] != "radiologist"]; cases.append((d, "radiologist"))
    for draft, needle in cases:
        errs = admin.post("/api/staff/norms/check", content=draft)["errors"]
        assert errs and any(needle in e for e in errs), (needle, errs)
        assert admin.post("/api/staff/norms/publish", 400, content=draft, comment="x")["code"] == "staff.norms.invalid"


def test_change_affects_proposal_not_approved_staff_and_can_be_rolled_back(district):
    admin, head = district["admin"], district["head"]
    clinic = head.post("/api/org/nodes", 201, parent_id=district["district"]["id"], type="clinic2", name="P", params={"population": 24000})
    url = f"/api/staff/nodes/{clinic['id']}"
    head.put(url + "/positions", positions=[{"post": "family_doctor", "rates": 8}])
    base = admin.get("/api/staff/norms")["content"]
    draft = copy.deepcopy(base)
    next(p for p in draft["sets"]["clinic2"]["posts"] if p["post"] == "family_doctor")["rule"]["per"] = 2000
    v = admin.post("/api/staff/norms/publish", content=draft, comment="Проверка")["version"]
    data = head.get(url)
    assert next(r for r in data["proposal"]["rows"] if r["post"] == "family_doctor")["rates"] == 12      # предложение изменилось
    assert next(p for p in data["positions"] if p["post"] == "family_doctor")["rates"] == 8               # утверждённый штат — нет
    back = admin.post("/api/staff/norms/rollback", version=base["version"], comment="Ошибка ввода")
    assert back["version"] == v + 1                                                                        # история не переписывается
    assert next(r for r in head.get(url)["proposal"]["rows"] if r["post"] == "family_doctor")["rates"] == 8
    assert [h["version"] for h in admin.get("/api/staff/norms")["history"]][:2] == [v + 1, v]


def test_only_platform_admin_edits_norms(district):
    district["head"].get("/api/staff/norms", 403)
    district["hr"].post("/api/staff/norms/publish", 403, content={}, comment="x")
