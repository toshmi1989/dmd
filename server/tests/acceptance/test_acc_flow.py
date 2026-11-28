"""Эталонный сценарий Прототипа `dmed/tests/flow.js`: как работает поликлиника — онлайн-записи без регистратуры, врач может сам
заполнить доврачебный осмотр, первичный или повторный визит решает врач.

Строки реестра: 2, 3, 18.
"""
import pytest
from _acc import *  # noqa: F401,F403
from _acc import _clock_at_t0, clinic, fresh_db  # noqa: F401

pytestmark = pytest.mark.real_descriptions

SCREEN_ONLY = [
    ("flow.04", 2, "счётчики на стартовом экране ролей — экран без входа, в Платформе его нет"),
]
OUT_OF_SCOPE = [("flow.17", "служебная: нет ошибок страницы")]


@missing(F_ONLINE)
def test_flow_01_registry_sees_both_online_bookings(clinic):
    """flow.01 · строка 2 · PASS «registry: both online bookings are visible (the time is taken), neither can be sent through the registry»."""
    a, b = new_patient(clinic), new_patient(clinic)
    ids = {online_booking(clinic, a, "10:30")["id"], online_booking(clinic, b, "11:00")["id"]}
    seen = [x for x in clinic["reg"].get("/api/bookings") if x["id"] in ids]
    assert len(seen) == 2 and all(x["can_send"] is False for x in seen)


@missing(F_ONLINE)
def test_flow_02_nurse_both_are_in_her_queue(clinic):
    """flow.02 · строка 2 · PASS «nurse: both are in her queue»."""
    a, b = new_patient(clinic), new_patient(clinic)
    online_booking(clinic, a, "10:30"), online_booking(clinic, b, "11:00")
    assert {a["id"], b["id"]} <= {x["patient"]["id"] for x in clinic["nurse"].get("/api/visits/queue") if x.get("booked") == "online"}


@missing(F_ONLINE)
def test_flow_03_doctor_both_are_in_his_queue_too(clinic):
    """flow.03 · строка 2 · PASS «doctor: both are in his queue too»."""
    a, b = new_patient(clinic), new_patient(clinic)
    online_booking(clinic, a, "10:30"), online_booking(clinic, b, "11:00")
    assert {a["id"], b["id"]} <= {x["patient"]["id"] for x in clinic["doctor"].get("/api/visits/queue") if x.get("booked") == "online"}


@missing(F_DOC_TAKES, "очередь врача показывает только визиты на его этапе")
def test_flow_05_patient_taken_by_the_nurse_is_shown_to_the_doctor_as_at_the_nurse(clinic):
    """flow.05 · строка 2 · PASS «the nurse took the patient: she is no longer «online», she is «у медсестры» (the doctor may still take her)»."""
    p = new_patient(clinic)
    vid = booked(clinic, p)
    mine = [x for x in clinic["doctor"].get("/api/visits/queue?with=nurse") if x["id"] == vid]
    assert [(x["stage"], x["can_take"]) for x in mine] == [("nurse", True)]


@missing(F_DOC_TAKES)
def test_flow_06_doctor_takes_the_patient_no_registry_no_nurse(clinic):
    """flow.06 · строка 3 · PASS «the doctor took the patient: no registry, no nurse»."""
    p = new_patient(clinic)
    v = clinic["doctor"].post("/api/visits", 201, patient_id=p["id"], purpose="Yoʻtal")
    assert v["stage"] == "doctor"
    assert forms_of(clinic["doctor"].get(f"/api/visits/{v['id']}/card"))["form.nurse.vitals"]["state"] == "empty"


@missing(F_DOC_TAKES)
def test_flow_07_pre_visit_examination_is_the_doctors_to_fill(clinic):
    """flow.07 · строка 3 · PASS «the pre-visit examination is the doctor's to fill (the history comes first)» («Доврачебный осмотр не проводился — заполните здесь»)."""
    p = new_patient(clinic)
    vid = booked(clinic, p)
    assert clinic["doctor"].post(f"/api/visits/{vid}/take")["stage"] == "doctor"
    st = steps(clinic["doctor"].get(f"/api/visits/{vid}/card"))
    assert st["nurse"]["readonly"] is False
    assert clinic["doctor"].put(f"/api/visits/{vid}/forms/form.nurse.vitals", answers=VITALS_OK, finish=True)["state"] == "done"


@missing(F_KIND)
def test_flow_08_two_choices_first_or_repeated_nothing_chosen(clinic):
    """flow.08 · строка 18 · PASS «two chips «первичный / повторный», nothing chosen for the doctor»."""
    p, vid = to_doctor(clinic)
    kind = clinic["doctor"].get(f"/api/visits/{vid}/card")["visit"]["kind"]
    assert kind["options"] == ["first", "repeated"] and kind["value"] is None


@missing(F_KIND)
def test_flow_09_the_system_only_suggests(clinic):
    """flow.09 · строка 18 · PASS «the system only suggests» («Предложено: …»)."""
    p, _, _ = signed_visit(clinic)
    vid = to_doctor(clinic, p)[1]
    kind = clinic["doctor"].get(f"/api/visits/{vid}/card")["visit"]["kind"]
    assert kind["suggested"] == "repeated" and kind["value"] is None


@missing(F_KIND)
def test_flow_10_examination_cannot_go_on_until_the_doctor_chooses(clinic):
    """flow.10 · строка 18 · PASS «the examination cannot go on until the doctor chooses» (missOf: «первичный или повторный»)."""
    p, vid = to_doctor(clinic)
    doctor_fill(clinic, vid)
    clinic["doctor"].post(f"/api/visits/{vid}/dx", 201, code="I10")
    err = clinic["doctor"].post(f"/api/visits/{vid}/sign", 400)
    assert err["code"] == "visits.not_ready" and "visit.kind" in err["details"]["missing"]


@missing(F_KIND)
def test_flow_11_repeated_the_dynamics_card_appears(clinic):
    """flow.11 · строка 18 · PASS «повторный»: the screen of repeated visit (dynamics of the previous orders) appears»."""
    p, _, _ = signed_visit(clinic)
    vid = to_doctor(clinic, p)[1]
    clinic["doctor"].put(f"/api/visits/{vid}/kind", value="repeated")
    assert "dynamics" in [s["code"] for s in clinic["doctor"].get(f"/api/visits/{vid}/card")["steps"]]


@missing(F_KIND)
def test_flow_12_first_the_dynamics_card_goes_away(clinic):
    """flow.12 · строка 18 · PASS «первичный»: it goes away — the doctor's choice, not the system's»."""
    p, _, _ = signed_visit(clinic)
    vid = to_doctor(clinic, p)[1]
    clinic["doctor"].put(f"/api/visits/{vid}/kind", value="repeated")
    clinic["doctor"].put(f"/api/visits/{vid}/kind", value="first")
    assert "dynamics" not in [s["code"] for s in clinic["doctor"].get(f"/api/visits/{vid}/card")["steps"]]


@missing(F_KIND)
def test_flow_13_record_says_what_the_doctor_chose(clinic):
    """flow.13 · строка 18 · PASS «the record of the visit says what the doctor chose» («первичный по эпизоду»)."""
    p, vid, _ = signed_visit(clinic)
    assert record(clinic, p)["visit"]["kind"] == "first"


@missing(F_DOC_TAKES)
def test_flow_14_walk_in_waiting_at_the_nurse_is_offered_to_the_doctor(clinic):
    """flow.14 · строка 3 · PASS «doctor: the walk-in patient waiting at the nurse is offered («можно принять самому»)»."""
    p = new_patient(clinic, pinfl="30209610250031")
    vid = booked(clinic, p)
    assert vid in {x["id"] for x in clinic["doctor"].get("/api/visits/queue?with=nurse") if x["stage"] == "nurse"}


@missing(F_DOC_TAKES)
def test_flow_15_the_doctor_took_him_from_the_nurse(clinic):
    """flow.15 · строка 3 · PASS «the doctor took him from the nurse»."""
    p = new_patient(clinic)
    vid = booked(clinic, p)
    assert clinic["doctor"].post(f"/api/visits/{vid}/take")["stage"] == "doctor"


@missing(F_DOC_TAKES)
def test_flow_16_he_is_no_longer_in_the_nurses_queue(clinic):
    """flow.16 · строка 3 · PASS «he is no longer in the nurse's queue»."""
    p = new_patient(clinic)
    vid = booked(clinic, p)
    clinic["doctor"].post(f"/api/visits/{vid}/take")
    assert vid not in {x["id"] for x in clinic["nurse"].get("/api/visits/queue")}
