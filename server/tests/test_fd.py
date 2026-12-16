"""Функциональная диагностика (этап 3): назначение уходит к исполнителю, протокол заполняется и подписывается, «выполнено» только после подписи,
врач просматривает, пациент видит только просмотренное."""
import sys
sys.path.insert(0, "tests/acceptance")
import pytest
from conftest import confirm_review
from _acc import *  # noqa: F401,F403
from _acc import _clock_at_t0, clinic, fresh_db  # noqa: F401

pytestmark = pytest.mark.real_descriptions
ECG = {"rhythm": "sinus", "hr": 78, "ischemia": "no", "conclusion": "Синусовый ритм, ЧСС 78, признаков ишемии нет.", "urgent": "no"}


@pytest.fixture()
def ordered(clinic):
    p, vid, _ = signed_visit(clinic, new_patient(clinic, "m", 55), orders=[("fd", "ecg"), ("fd", "echo"), ("fd", "xray")])
    work = {o["code"]: o for api in ("fd", "xray") for o in clinic[api].get("/api/fd/worklist") if o["visit_id"] == vid}
    return p, vid, work


def test_each_study_goes_to_its_cabinet(clinic, ordered):
    """Kabinetlar alohida (buyurtmachi qarori 03.12.2026): EKG va ExoKG — funksional diagnostika, rentgen — rentgenolog, UTT — UTT shifokori."""
    p, vid, work = ordered
    mine = lambda api: {o["code"] for o in clinic[api].get("/api/fd/worklist") if o["visit_id"] == vid}
    assert mine("fd") == {"ecg", "echo"} and mine("xray") == {"xray"} and mine("us") == set()
    assert {o["state"] for o in work.values()} == {"ordered"}
    d = clinic["fd"].get(f"/api/fd/orders/{work['ecg']['id']}")
    assert d["protocol"]["code"] == "ECG-01-01" and d["protocol"]["form"]["code"] == "form.fd.ecg"
    assert clinic["xray"].get(f"/api/fd/orders/{work['xray']['id']}")["protocol"]["code"] == "XR-01-01"
    assert clinic["fd"].get(f"/api/fd/orders/{work['xray']['id']}", 403)["code"] == "access.denied"      # chuzhoy kabinet
    assert clinic["us"].get(f"/api/fd/orders/{work['echo']['id']}", 403)["code"] == "access.denied"
    _, v2, _ = signed_visit(clinic, new_patient(clinic, "f", 40), orders=[("fd", "usabd")])
    assert {o["code"] for o in clinic["us"].get("/api/fd/worklist") if o["visit_id"] == v2} == {"usabd"}


def test_the_protocol_cannot_be_signed_incomplete_and_done_only_after_the_signature(clinic, ordered):
    _, vid, work = ordered
    oid = work["ecg"]["id"]
    d = clinic["fd"].put(f"/api/fd/orders/{oid}/protocol", answers={"rhythm": "sinus", "hr": 78})
    assert d["state"] == "draft" and "conclusion" in d["protocol"]["run"]["missing"]
    err = clinic["fd"].post(f"/api/fd/orders/{oid}/sign", 400)
    assert err["code"] == "orders.protocol_incomplete" and "conclusion" in err["details"]["fields"]
    assert clinic["doctor"].post(f"/api/orders/{oid}/review", 409)["code"] == "orders.not_ready"        # «выполнено» нет без подписи
    clinic["fd"].put(f"/api/fd/orders/{oid}/protocol", answers=ECG)
    done = clinic["fd"].post(f"/api/fd/orders/{oid}/sign")
    assert done["state"] == "confirmed" and done["protocol"]["conclusion"].startswith("Синусовый") and done["protocol"]["document_id"]
    assert clinic["fd"].put(f"/api/fd/orders/{oid}/protocol", 409, answers=ECG)["code"] == "orders.locked"
    assert oid not in {o["id"] for o in clinic["fd"].get("/api/fd/worklist")}


def test_the_doctor_reviews_and_then_the_patient_sees_it(clinic, ordered):
    p, vid, work = ordered
    oid = work["ecg"]["id"]
    clinic["fd"].put(f"/api/fd/orders/{oid}/protocol", answers=ECG)
    clinic["fd"].post(f"/api/fd/orders/{oid}/sign")
    mine = [x for x in clinic["doctor"].get("/api/orders/inbox") if x["id"] == oid]
    assert mine and mine[0]["state"] == "confirmed" and mine[0]["protocol"]["conclusion"]
    assert clinic["doctor"].get(f"/api/orders/visible?patient_id={p['id']}") == []
    clinic["doctor"].post(f"/api/orders/{oid}/review")
    assert [x["code"] for x in clinic["doctor"].get(f"/api/orders/visible?patient_id={p['id']}")] == ["ecg"]


def test_an_urgent_finding_goes_first_to_the_doctor(clinic, ordered):
    _, vid, work = ordered
    oid = work["echo"]["id"]
    clinic["fd"].put(f"/api/fd/orders/{oid}/protocol", answers={"ef": 25, "valves": "changes", "effusion": "yes", "conclusion": "ФВ резко снижена", "urgent": "yes"})
    clinic["fd"].post(f"/api/fd/orders/{oid}/sign")
    other = work["xray"]["id"]
    clinic["xray"].put(f"/api/fd/orders/{other}/protocol", answers={"projection": "прямая", "description": "очаговых теней нет", "pathology": "no", "conclusion": "без патологии", "urgent": "no"})
    clinic["xray"].post(f"/api/fd/orders/{other}/sign")
    box = [x for x in clinic["doctor"].get("/api/orders/inbox") if x["id"] in (oid, other)]
    assert [x["id"] for x in box] == [oid, other] and box[0]["urgent"] is True


def test_earlier_studies_of_the_same_kind_are_offered(clinic):
    p = new_patient(clinic, "m", 60)
    _, v1, _ = signed_visit(clinic, p, orders=[("fd", "ecg")])
    first = next(o for o in clinic["fd"].get("/api/fd/worklist") if o["visit_id"] == v1)
    clinic["fd"].put(f"/api/fd/orders/{first['id']}/protocol", answers=ECG)
    clinic["fd"].post(f"/api/fd/orders/{first['id']}/sign")
    _, v2, _ = signed_visit(clinic, p, orders=[("fd", "ecg"), ("fd", "xray")])
    second = next(o for o in clinic["fd"].get("/api/fd/worklist") if o["visit_id"] == v2 and o["code"] == "ecg")
    d = clinic["fd"].get(f"/api/fd/orders/{second['id']}")
    assert [x["id"] for x in d["prior"]] == [first["id"]] and "Синусовый" in d["prior"][0]["conclusion"]


def test_only_the_functional_diagnostics_doctor_signs_protocols(clinic, ordered):
    _, vid, work = ordered
    assert clinic["nurse"].put(f"/api/fd/orders/{work['ecg']['id']}/protocol", 403, answers=ECG)["code"] == "access.denied"
    assert clinic["lab"].post(f"/api/fd/orders/{work['ecg']['id']}/sign", 403)["code"] == "access.denied"


def test_the_structured_tool_opens_for_echo_saves_a_draft_and_signs(clinic, ordered):
    """ExoKG, EKG, rentgen, UTT — tuzilmali bayonnoma vositasi (buyurtmachi fayli, web/fd-tool/source.html): qoralama va imzo Platformada."""
    p, vid, work = ordered
    oid, fd = work["echo"]["id"], clinic["fd"]
    tool = fd.get(f"/api/fd/orders/{oid}")["protocol"]["tool"]
    assert (tool["mod"], tool["proto"], tool["state"]) == ("echo", "echo", None) and tool["patient"]["sex"] == "m" and tool["patient"]["name"] == p["full_name"]
    assert tool["def"]["code"] == "dict.fd.proto.echo" and any(f["id"] == "ef" for b in tool["def"]["blocks"] for f in b["fields"])     # bayonnoma — konstruktordagi tavsifdan
    assert clinic["xray"].get(f"/api/fd/orders/{work['xray']['id']}")["protocol"]["tool"]["proto"] == "chest"
    state = {"proto": "echo", "vals": {"lvedd": 49, "ef": 58, "wma": "n"}, "doc": {"concl": "", "rec": ""}}
    fd.put(f"/api/fd/orders/{oid}/tool", state=state)
    d = fd.get(f"/api/fd/orders/{oid}")
    assert d["state"] == "draft" and d["protocol"]["tool"]["state"]["vals"]["ef"] == 58
    assert fd.post(f"/api/fd/orders/{oid}/tool/sign", 400, state=state, conclusion="  ")["code"] == "orders.protocol_incomplete"
    done = fd.post(f"/api/fd/orders/{oid}/tool/sign", state=state, conclusion="ФВ ЛЖ (Simpson) 58 %. Структурных изменений не выявлено.", rec="", urgent=False, text="ПРОТОКОЛ ЭХОКАРДИОГРАФИИ\n…")
    assert done["state"] == "confirmed" and done["protocol"]["document_id"] and done["protocol"]["tool"]["signed_at"] and done["protocol"]["tool"]["text"].startswith("ПРОТОКОЛ")
    assert fd.put(f"/api/fd/orders/{oid}/tool", 409, state=state)["code"] == "orders.locked"
    mine = [x for x in clinic["doctor"].get("/api/orders/inbox") if x["id"] == oid]
    assert mine and mine[0]["protocol"]["conclusion"].startswith("ФВ ЛЖ")


def test_a_study_without_the_tool_keeps_the_simple_form(clinic):
    _, vid, _ = signed_visit(clinic, new_patient(clinic, "f", 50), orders=[("fd", "spiro")])
    o = next(x for x in clinic["fd"].get("/api/fd/worklist") if x["visit_id"] == vid)
    assert clinic["fd"].get(f"/api/fd/orders/{o['id']}")["protocol"]["tool"] is None
    assert clinic["fd"].put(f"/api/fd/orders/{o['id']}/tool", 400, state={})["code"] == "orders.no_tool"


def test_radiologist_protocols_open_for_their_orders(clinic):
    """Rentgenolog: flyuorografiya, mammografiya (BI-RADS), burun yon boʻshliqlari, qorin boʻshligʻi umumiy rentgenogrammasi — vositaning bayonnomalari."""
    _, vid, _ = signed_visit(clinic, new_patient(clinic, "f", 52), orders=[("fd", "fluoro"), ("fd", "mammo"), ("fd", "xrsinus"), ("fd", "xrabd")])
    work = {o["code"]: o for o in clinic["xray"].get("/api/fd/worklist") if o["visit_id"] == vid}
    got = {c: clinic["xray"].get(f"/api/fd/orders/{o['id']}")["protocol"] for c, o in work.items()}
    assert {c: (p["code"], p["tool"]["proto"]) for c, p in got.items()} == {"fluoro": ("XR-04-01", "fluoro"), "mammo": ("XR-03-01", "mammo"), "xrsinus": ("XR-05-01", "sinus"), "xrabd": ("XR-06-01", "abdx")}
    assert any(f["id"] == "birads" for b in got["mammo"]["tool"]["def"]["blocks"] for f in b["fields"])


def test_fluorography_is_suggested_to_the_tb_risk_group_every_two_years(clinic):
    """Приказ № 175, п. 34: группа риска по ТБ (диагноз на учёте) — флюорография раз в 2 года; после подписанной флюорографии не предлагается."""
    p = new_patient(clinic, "m", 55, chronic=["E11.9"])
    _, vid = to_doctor(clinic, p)
    f = sugg(clinic["doctor"], vid)[("fd", "fluoro")]
    assert f["reasons"][0]["source"] == "rule.tv.fluoro.risk" and f["reasons"][0]["basis"]["state"] == "by_act"
    doctor_fill(clinic, vid)
    clinic["doctor"].post(f"/api/visits/{vid}/dx", 201, code="E11.9")
    clinic["doctor"].put(f"/api/visits/{vid}/orders", items=[{"kind": "fd", "code": "fluoro"}])
    confirm_review(clinic["doctor"], vid)
    clinic["doctor"].post(f"/api/visits/{vid}/sign")
    o = next(x for x in clinic["xray"].get("/api/fd/worklist") if x["visit_id"] == vid and x["code"] == "fluoro")
    clinic["xray"].post(f"/api/fd/orders/{o['id']}/tool/sign", state={"proto": "fluoro"}, conclusion="Patologik oʻzgarishsiz.")
    _, vid2 = to_doctor(clinic, p)
    assert ("fd", "fluoro") not in sugg(clinic["doctor"], vid2)
    _, vid3 = to_doctor(clinic, new_patient(clinic, "f", 30))
    assert ("fd", "fluoro") not in sugg(clinic["doctor"], vid3)


def test_an_update_moves_existing_us_doctors_to_their_cabinet(clinic):
    """Обновление на работающем сервере: должность «Врач УЗИ» раньше давала роль ФД; после выкладки (resync) работник получает роль УЗИ."""
    from sqlalchemy import select, update
    from dmd.core.db import session_scope
    from dmd.core.events import Actor
    from dmd.modules.identity.models import Grant
    from dmd.modules.staff import service as staff
    from dmd.modules.staff.models import Assignment, Position
    with session_scope() as db:      # как было до обновления
        pos = db.scalar(select(Position).where(Position.node_id == clinic["clinic"]["id"], Position.post == "us_doctor"))
        pos.role_code = "role.fd_doctor"
        ids = list(db.scalars(select(Assignment.id).where(Assignment.position_id == pos.id)))
        db.execute(update(Grant).where(Grant.source_id.in_(ids)).values(role_code="role.fd_doctor"))
    _, vid, _ = signed_visit(clinic, new_patient(clinic, "f", 40), orders=[("fd", "usabd")])
    assert clinic["us"].get("/api/fd/worklist") == [] or all(o["code"] != "usabd" for o in clinic["us"].get("/api/fd/worklist"))
    with session_scope() as db:
        moved = staff.resync_roles(db, Actor.system())
    assert any(m["post"] == "us_doctor" and m["to"] == "role.us_doctor" for m in moved)
    assert "usabd" in {o["code"] for o in clinic["us"].get("/api/fd/worklist") if o["visit_id"] == vid}


def test_a_diagnostician_can_create_a_sample_study_only_in_test_mode(clinic):
    """Namuna tekshiruv: diagnost oʻz kabinetini sinab koʻrishi uchun — faqat sinov rejimida, faqat oʻz kabineti tekshiruvlari."""
    node = clinic["clinic"]["id"]
    assert clinic["fd"].get("/api/fd/demo") == {"enabled": False, "items": []}
    assert clinic["fd"].post("/api/fd/demo", 403, code="ecg", node_id=node)["code"] == "orders.demo_off"
    clinic["admin"].put("/api/access/test-login", enabled=True)
    try:
        codes = lambda api: {i["code"] for i in clinic[api].get("/api/fd/demo")["items"]}
        assert codes("fd") == {"ecg", "echo"} and {"xray", "fluoro", "mammo"} <= codes("xray") and {"usabd", "usthy"} <= codes("us")
        assert clinic["fd"].post("/api/fd/demo", 403, code="xray", node_id=node)["code"] == "access.denied"
        d = clinic["xray"].post("/api/fd/demo", 201, code="fluoro", node_id=node)
        assert d["state"] == "ordered" and d["context"]["demo"] and d["context"]["diagnosis"][0]["code"] == "E11.9"
        assert d["protocol"]["tool"]["proto"] and d["patient"]["full_name"].startswith("Namuna")
        assert d["id"] in {o["id"] for o in clinic["xray"].get("/api/fd/worklist")}
        assert d["id"] not in {o["id"] for o in clinic["fd"].get("/api/fd/worklist")}
    finally:
        clinic["admin"].put("/api/access/test-login", enabled=False)
