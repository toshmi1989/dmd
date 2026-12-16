"""Специалист (этап 3): направление → заключение (простой вариант) → врач просматривает → пациент видит."""
import sys
sys.path.insert(0, "tests/acceptance")
import pytest
from conftest import confirm_review
from _acc import *  # noqa: F401,F403
from _acc import _clock_at_t0, clinic, fresh_db  # noqa: F401

pytestmark = pytest.mark.real_descriptions
CONCL = {"findings": "Жалобы на боль при глотании, осмотр без особенностей", "dx_text": "Хронический тонзиллит", "conclusion": "Рекомендована консервативная терапия", "rec": "Полоскания", "next": "2026-12-20", "urgent": "no"}


@pytest.fixture()
def referred(clinic):
    p, vid, _ = signed_visit(clinic, new_patient(clinic, "f", 40), orders=[("referral", "endo")])
    o = next(x for x in clinic["spec"].get("/api/specialist/worklist") if x["visit_id"] == vid)
    return p, vid, o


def test_the_referral_reaches_the_specialist_with_its_context_and_the_booking(clinic):
    p, vid = to_doctor(clinic, new_patient(clinic, "f", 40))
    doctor_fill(clinic, vid)
    clinic["doctor"].post(f"/api/visits/{vid}/dx", 201, code="I10")
    clinic["doctor"].put(f"/api/visits/{vid}/orders", items=[{"kind": "referral", "code": "card"}])
    slot = clinic["doctor"].get(f"/api/visits/{vid}/referrals/card/slots")[0]
    clinic["doctor"].post(f"/api/visits/{vid}/referrals/card/book", 201, slot=slot["id"])
    confirm_review(clinic["doctor"], vid)
    clinic["doctor"].post(f"/api/visits/{vid}/sign")
    o = next(x for x in clinic["spec"].get("/api/specialist/worklist") if x["visit_id"] == vid)
    assert o["context"]["diagnosis"][0]["code"] == "I10" and o["patient"]["id"] == p["id"] and "Кардиолог" in ru(o["titles"][0]) and o["context"]["booking"]["date"] == slot["date"] and o["context"]["booking"]["time"] == slot["time"]


def test_the_conclusion_is_signed_and_returns_to_the_doctor(clinic, referred):
    p, vid, o = referred
    d = clinic["spec"].get(f"/api/specialist/orders/{o['id']}")
    assert d["protocol"]["code"] == "SP-ENDO-01" and d["protocol"]["form"]["code"] == "form.specialist.visit"
    assert clinic["spec"].post(f"/api/specialist/orders/{o['id']}/sign", 400)["code"] == "orders.protocol_incomplete"
    clinic["spec"].put(f"/api/specialist/orders/{o['id']}/protocol", answers=CONCL)
    done = clinic["spec"].post(f"/api/specialist/orders/{o['id']}/sign")
    assert done["state"] == "confirmed" and done["protocol"]["next"] == "2026-12-20"
    mine = [x for x in clinic["doctor"].get("/api/orders/inbox") if x["id"] == o["id"]]
    assert mine and mine[0]["protocol"]["conclusion"].startswith("Рекомендована")
    assert clinic["doctor"].get(f"/api/orders/visible?patient_id={p['id']}") == []
    clinic["doctor"].post(f"/api/orders/{o['id']}/review")
    assert [x["code"] for x in clinic["doctor"].get(f"/api/orders/visible?patient_id={p['id']}")] == ["endo"]


def test_only_the_specialist_works_with_referrals(clinic, referred):
    _, _, o = referred
    assert clinic["nurse"].put(f"/api/specialist/orders/{o['id']}/protocol", 403, answers=CONCL)["code"] == "access.denied"
    assert clinic["fd"].get(f"/api/specialist/orders/{o['id']}", 403)["code"] == "access.denied"
