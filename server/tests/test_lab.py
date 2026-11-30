"""Лаборатория (этап 3): назначение уходит к исполнению при подписи, лаборант вносит результаты (флаги, расчёты), подтверждает,
врач просматривает, и только после этого результат виден пациенту."""
import sys
sys.path.insert(0, "tests/acceptance")
import pytest
from _acc import *  # noqa: F401,F403
from _acc import _clock_at_t0, clinic, fresh_db  # noqa: F401

pytestmark = pytest.mark.real_descriptions
ORDERS = [("lab", "oak"), ("lab", "lip"), ("lab", "creat"), ("lab", "lc_coag")]


@pytest.fixture()
def signed(clinic):
    p, vid, _ = signed_visit(clinic, new_patient(clinic, "f", 58), orders=ORDERS)
    return p, vid


def _lab_orders(clinic, vid):
    return {o["code"]: o for o in clinic["lab"].get("/api/lab/worklist") if o["visit_id"] == vid}


def test_orders_go_to_the_laboratory_when_the_visit_is_signed(clinic, signed):
    p, vid = signed
    got = _lab_orders(clinic, vid)
    assert set(got) == {"oak", "lip", "creat", "lc_coag"} and {o["state"] for o in got.values()} == {"ordered"}
    assert got["oak"]["patient"]["id"] == p["id"] and "Общий анализ крови" in ru(got["oak"]["titles"][0])


def test_the_laboratory_sees_the_tubes_the_preparation_and_where_it_is_done(clinic, signed):
    _, vid = signed
    d = clinic["lab"].get(f"/api/lab/orders/{_lab_orders(clinic, vid)['lip']['id']}")
    t = d["tests"][0]
    assert t["tube"]["color"] and t["prep"] and ru(t["prep"][0]).startswith("Строго натощак")
    assert clinic["lab"].get(f"/api/lab/orders/{_lab_orders(clinic, vid)['oak']['id']}")["elsewhere"] is False


def test_hemoglobin_of_a_woman_is_flagged_and_the_references_depend_on_sex(clinic, signed):
    _, vid = signed
    o = _lab_orders(clinic, vid)["oak"]
    d = clinic["lab"].put(f"/api/lab/orders/{o['id']}/results", values={"cbc": {"hb": 98, "wbc": 6.1}})
    par = {p["code"]: p for p in d["tests"][0]["params"]}
    assert par["hb"]["ref"] == {"lo": 120, "hi": 150} and par["hb"]["flag"] == "L" and par["wbc"]["flag"] == "N" and d["state"] == "resulted"


def test_ldl_is_calculated_by_friedewald_and_refused_for_high_triglycerides(clinic, signed):
    _, vid = signed
    o = _lab_orders(clinic, vid)["lip"]
    d = clinic["lab"].put(f"/api/lab/orders/{o['id']}/results", values={"lipid": {"tc": 6.2, "hdl": 1.1, "tg": 2.2}})
    ldl = next(p for p in d["tests"][0]["params"] if p["code"] == "ldl")
    assert ldl["value"] == 4.1 and ldl["flag"] == "H"
    d = clinic["lab"].put(f"/api/lab/orders/{o['id']}/results", values={"lipid": {"tc": 6.2, "hdl": 1.1, "tg": 5}})
    assert next(p for p in d["tests"][0]["params"] if p["code"] == "ldl")["value"] == "TG"


def test_egfr_is_calculated_from_creatinine_age_and_sex(clinic, signed):
    _, vid = signed
    o = _lab_orders(clinic, vid)["creat"]
    d = clinic["lab"].put(f"/api/lab/orders/{o['id']}/results", values={"egfr": {"cr": 160}})
    gfr = next(p for p in d["tests"][0]["params"] if p["code"] == "gfr")
    assert isinstance(gfr["value"], (int, float)) and 20 < gfr["value"] < 45 and gfr["flag"] == "L"
    assert next(p for p in d["tests"][0]["params"] if p["code"] == "cr")["flag"] == "H"


def test_wrong_values_are_refused(clinic, signed):
    _, vid = signed
    o = _lab_orders(clinic, vid)["oak"]
    assert clinic["lab"].put(f"/api/lab/orders/{o['id']}/results", 400, values={"cbc": {"hb": "много"}})["code"] == "orders.bad_value"
    assert clinic["lab"].put(f"/api/lab/orders/{o['id']}/results", 400, values={"nope": {"x": 1}})["code"] == "orders.unknown_test"


def test_the_patient_sees_a_result_only_after_the_doctor_has_reviewed_it(clinic, signed):
    p, vid = signed
    o = _lab_orders(clinic, vid)["oak"]
    clinic["lab"].put(f"/api/lab/orders/{o['id']}/results", values={"cbc": {"hb": 98}})
    assert clinic["doctor"].post(f"/api/orders/{o['id']}/review", 409)["code"] == "orders.not_ready"      # лаборатория ещё не подтвердила
    assert clinic["lab"].post(f"/api/lab/orders/{o['id']}/confirm")["confirmed"] is True
    assert clinic["lab"].put(f"/api/lab/orders/{o['id']}/results", 409, values={"cbc": {"hb": 100}})["code"] == "orders.locked"
    mine = [x for x in clinic["doctor"].get(f"/api/orders?visit_id={vid}") if x["code"] == "oak"]
    assert mine[0]["state"] == "confirmed" and mine[0]["reviewed"] is False                                  # врач видит сразу
    assert clinic["doctor"].get(f"/api/orders/visible?patient_id={p['id']}") == []                           # пациент — ещё нет
    assert clinic["doctor"].post(f"/api/orders/{o['id']}/review")["state"] == "reviewed"
    seen = clinic["doctor"].get(f"/api/orders/visible?patient_id={p['id']}")
    assert [x["code"] for x in seen] == ["oak"] and seen[0]["valid_until"]


def test_only_the_laboratory_enters_results_and_only_the_doctor_reviews(clinic, signed):
    _, vid = signed
    o = _lab_orders(clinic, vid)["oak"]
    assert clinic["nurse"].put(f"/api/lab/orders/{o['id']}/results", 403, values={"cbc": {"hb": 98}})["code"] == "access.denied"
    assert clinic["nurse"].post(f"/api/orders/{o['id']}/review", 403)["code"] == "access.denied"


def test_the_doctors_inbox_lists_confirmed_results_first(clinic, signed):
    _, vid = signed
    o = _lab_orders(clinic, vid)["oak"]
    clinic["lab"].put(f"/api/lab/orders/{o['id']}/results", values={"cbc": {"hb": 98}})
    clinic["lab"].post(f"/api/lab/orders/{o['id']}/confirm")
    box = clinic["doctor"].get("/api/orders/inbox")
    assert o["id"] in [x["id"] for x in box] and box[0]["state"] == "confirmed"


def test_the_referral_carries_its_context(clinic):
    p = new_patient(clinic, "f", 50)
    _, vid, _ = signed_visit(clinic, p, given={"form.nurse.vitals": {"sys": 150, "dia": 95, "hr": 78}}, dgiven={"form.doctor.complaints": {"weak": "yes", "other": "Боль при глотании"}},
                             dx="I10", orders=[("lab", "oak"), ("fd", "ecg")])
    for api, path in ((clinic["lab"], "/api/lab/worklist"), (clinic["fd"], "/api/fd/worklist")):
        o = next(x for x in api.get(path) if x["visit_id"] == vid)
        ctx = o["context"]
        assert [d["code"] for d in ctx["diagnosis"]] == ["I10"] and ctx["vitals"]["sys"] == 150 and ctx["vitals"]["dia"] == 95
        assert any("Боль при глотании" in c["ru"] for c in ctx["complaints"])
    first = next(x for x in clinic["lab"].get("/api/lab/worklist") if x["visit_id"] == vid)
    clinic["lab"].put(f"/api/lab/orders/{first['id']}/results", values={"cbc": {"hb": 98}})
    clinic["lab"].post(f"/api/lab/orders/{first['id']}/confirm")
    _, v2, _ = signed_visit(clinic, p, orders=[("lab", "oak")])
    again = next(x for x in clinic["lab"].get("/api/lab/worklist") if x["visit_id"] == v2)
    assert [x["id"] for x in again["prior_orders"]] == [first["id"]] and again["prior_orders"][0]["abnormal"] == 1
