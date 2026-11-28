"""Эталонный сценарий Прототипа `dmed/tests/patient.js`: роль «Пациент», онлайн-запись попадает в список регистратуры.

Строка реестра: 2. Проверки 04–05 (результат виден пациенту только после просмотра врачом) — строка 43.
"""
import pytest
from _acc import *  # noqa: F401,F403
from _acc import _clock_at_t0, clinic, fresh_db  # noqa: F401

pytestmark = pytest.mark.real_descriptions

SCREEN_ONLY = [
    ("patient.02", 2, "стартовый экран Прототипа предлагает роль — выбор роли без входа, в Платформе его нет"),
    ("patient.03", 2, "пациент выбирает себя из трёх демонстрационных — эмуляция"),
    ("patient.11", 2, "проверка-заглушка в Прототипе: ok(true)"),
]
OUT_OF_SCOPE = [
    ("patient.04", "результат до просмотра врачом — строка 43"),
    ("patient.05", "результат после просмотра врачом — строка 43"),
    ("patient.12", "служебная: нет ошибок страницы"),
]


@missing(F_ONLINE)
def test_patient_01_the_role_patient_exists(clinic):
    """patient.01 · строка 2 · PASS «the role «Пациент» exists»."""
    assert describe(clinic["admin"], "role.patient")["code"] == "role.patient"


@missing(F_ONLINE)
def test_patient_06_before_the_booking_registry_has_no_online_records(clinic):
    """patient.06 · строка 2 · PASS «before the booking the registry has no online records»."""
    p = new_patient(clinic)
    assert [b for b in clinic["reg"].get("/api/bookings") if b["patient"]["id"] == p["id"]] == []


@missing(F_ONLINE)
def test_patient_07_the_patient_sees_their_booking(clinic):
    """patient.07 · строка 2 · PASS «the patient sees their booking» (11:30)."""
    p = new_patient(clinic)
    b = online_booking(clinic, p, "11:30", application={"problem": "Боль в горле"})
    assert clinic["reg"].get(f"/api/bookings/{b['id']}")["time"] == "11:30"


@missing(F_ONLINE)
def test_patient_08_booking_appears_in_the_registry_list_with_the_time(clinic):
    """patient.08 · строка 2 · PASS «the booking appears in the registry queue with the time»."""
    p = new_patient(clinic)
    online_booking(clinic, p, "11:30", application={"problem": "Боль в горле"})
    mine = [b for b in clinic["reg"].get("/api/bookings") if b["patient"]["id"] == p["id"]]
    assert [(b["patient"]["full_name"], b["time"]) for b in mine] == [(p["full_name"], "11:30")]


@missing(F_ONLINE)
def test_patient_09_registry_only_sees_the_booking(clinic):
    """patient.09 · строка 2 · PASS «the registry only sees the booking: it is not sent through the registry»."""
    p = new_patient(clinic)
    b = online_booking(clinic, p, "11:30")
    assert clinic["reg"].post("/api/visits", 409, patient_id=p["id"])["code"] == "visits.booked_online"
    assert clinic["reg"].get(f"/api/bookings/{b['id']}")["state"] == "waiting"


@missing(F_ONLINE)
def test_patient_10_nurse_takes_the_patient_directly(clinic):
    """patient.10 · строка 2 · PASS «the nurse takes the patient directly: the time and the way of coming (online) come from the booking, the visit started»."""
    p = new_patient(clinic)
    b = online_booking(clinic, p, "11:30")
    v = clinic["nurse"].post(f"/api/bookings/{b['id']}/start", 201)
    assert v["stage"] == "nurse" and v["booking"] == {"time": "11:30", "source": "online"}
    assert clinic["reg"].get(f"/api/bookings/{b['id']}")["state"] == "taken"
