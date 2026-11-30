"""Функциональная диагностика (этап 3): назначение уходит к исполнителю, протокол заполняется и подписывается, «выполнено» только после подписи,
врач просматривает, пациент видит только просмотренное."""
import sys
sys.path.insert(0, "tests/acceptance")
import pytest
from _acc import *  # noqa: F401,F403
from _acc import _clock_at_t0, clinic, fresh_db  # noqa: F401

pytestmark = pytest.mark.real_descriptions
ECG = {"rhythm": "sinus", "hr": 78, "ischemia": "no", "conclusion": "Синусовый ритм, ЧСС 78, признаков ишемии нет.", "urgent": "no"}


@pytest.fixture()
def ordered(clinic):
    p, vid, _ = signed_visit(clinic, new_patient(clinic, "m", 55), orders=[("fd", "ecg"), ("fd", "echo"), ("fd", "xray")])
    work = {o["code"]: o for o in clinic["fd"].get("/api/fd/worklist") if o["visit_id"] == vid}
    return p, vid, work


def test_the_order_goes_to_the_functional_diagnostics_doctor(clinic, ordered):
    p, vid, work = ordered
    assert set(work) == {"ecg", "echo", "xray"} and {o["state"] for o in work.values()} == {"ordered"}
    d = clinic["fd"].get(f"/api/fd/orders/{work['ecg']['id']}")
    assert d["protocol"]["code"] == "ECG-01-01" and d["protocol"]["form"]["code"] == "form.fd.ecg"
    assert clinic["fd"].get(f"/api/fd/orders/{work['xray']['id']}")["protocol"]["code"] == "XR-01-01"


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
    clinic["fd"].put(f"/api/fd/orders/{other}/protocol", answers={"projection": "прямая", "description": "очаговых теней нет", "pathology": "no", "conclusion": "без патологии", "urgent": "no"})
    clinic["fd"].post(f"/api/fd/orders/{other}/sign")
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
