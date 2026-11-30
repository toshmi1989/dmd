"""Эталонный сценарий Прототипа `dmed/tests/paths.js`: боковые пути — без записи, неявка, отмена записи, экстренный маршрут.

Строки реестра: 2, 15.
"""
import pytest
from _acc import *  # noqa: F401,F403
from _acc import _clock_at_t0, clinic, fresh_db  # noqa: F401

pytestmark = pytest.mark.real_descriptions

SCREEN_ONLY = [
    ("paths.19", 15, "экран врача отрисовывается на узбекском — проверка отрисовки (в Прототипе условие всегда истинно: `|| true`)"),
]
OUT_OF_SCOPE = [
    ("paths.03", "кабинет пациента следит за визитом — строки 51–52"),
    ("paths.11", "кабинет пациента: «вы не явились» — строки 51–52"),
    ("paths.17", "кабинет пациента: «направила вас на экстренную помощь» — строки 51–52"),
    ("paths.20", "служебная: нет ошибок страницы"),
]

FLAG = {"form.nurse.triage": {"rf_chest": "yes"}}


def test_paths_01_walk_in_registry_finds_the_patient_by_pinfl(clinic):
    """paths.01 · строка 2 · PASS «walk-in: the registry finds the patient by PINFL»."""
    p = new_patient(clinic, pinfl="31204730140017")
    found = clinic["reg"].get("/api/patients?q=31204730140017")["items"]
    assert [(x["id"], x["full_name"]) for x in found] == [(p["id"], p["full_name"])]


def test_paths_02_walk_in_the_nurse_gets_the_patient(clinic):
    """paths.02 · строка 2 · PASS «walk-in: the nurse gets the patient»."""
    p = new_patient(clinic)
    v = clinic["reg"].post("/api/visits", 201, patient_id=p["id"], purpose="Yoʻtal")
    assert v["stage"] == "nurse"
    assert [x["patient"]["id"] for x in clinic["nurse"].get("/api/visits/queue") if x["id"] == v["id"]] == [p["id"]]
    assert v["id"] not in {x["id"] for x in clinic["doctor"].get("/api/visits/queue")}


@missing(F_ONLINE)
def test_paths_04_booking_is_in_the_registry(clinic):
    """paths.04 · строка 2 · PASS «booking: in the registry»."""
    p = new_patient(clinic)
    b = online_booking(clinic, p)
    assert b["id"] in {x["id"] for x in clinic["reg"].get("/api/bookings")}


@missing(F_NOSHOW)
def test_paths_05_cancelled_booking_is_gone_from_the_registry(clinic):
    """paths.05 · строка 2 · PASS «cancelled booking: gone from the registry»."""
    p = new_patient(clinic)
    b = online_booking(clinic, p)
    clinic["reg"].post(f"/api/bookings/{b['id']}/cancel", by="patient")
    assert b["id"] not in {x["id"] for x in clinic["reg"].get("/api/bookings")}


@missing(F_NOSHOW)
def test_paths_06_cancelled_booking_patient_can_book_again(clinic):
    """paths.06 · строка 2 · PASS «cancelled booking: the patient is told, and can book again»."""
    p = new_patient(clinic)
    b = online_booking(clinic, p)
    assert clinic["reg"].post(f"/api/bookings/{b['id']}/cancel", by="patient")["state"] == "cancelled"
    assert online_booking(clinic, p, "11:30")["state"] == "waiting"


@missing(F_ONLINE)
def test_paths_07_booking_for_tomorrow_is_not_in_todays_list(clinic):
    """paths.07 · строка 2 · PASS «a booking for tomorrow is not in today's list, the registry is told that one is coming» («следующие дни: 1»)."""
    p = new_patient(clinic)
    b = online_booking(clinic, p, "09:30", day="2026-11-29")
    today = clinic["reg"].get("/api/bookings?date=2026-11-28")
    assert b["id"] not in {x["id"] for x in today["items"]} and today["later"] >= 1


@missing(F_ONLINE)
def test_paths_08_booking_for_tomorrow_does_not_set_todays_visit_time(clinic):
    """paths.08 · строка 2 · PASS «and it does not set the time of today's visit»."""
    p = new_patient(clinic)
    online_booking(clinic, p, "09:30", day="2026-11-29")
    v = clinic["reg"].post("/api/visits", 201, patient_id=p["id"], purpose="bugun")
    assert v["booking"] is None


@missing(F_ONLINE)
def test_paths_09_times_in_the_past_are_not_offered(clinic):
    """paths.09 · строка 2 · PASS «today the times in the past are not offered (it is 15:10: only later slots)»."""
    from datetime import timedelta

    from dmd.core import clock
    clock.set_now(T0 + timedelta(hours=7, minutes=10))
    slots = clinic["reg"].get("/api/bookings/slots?date=2026-11-28")
    assert slots and all(s["time"] > "15:10" for s in slots)


@missing(F_NOSHOW)
def test_paths_10_no_show_registry_list_says_so(clinic):
    """paths.10 · строка 2 · PASS «no-show: the registry's list says «не явился», not «приём завершён»»."""
    p = new_patient(clinic)
    b = online_booking(clinic, p)
    assert clinic["reg"].post(f"/api/bookings/{b['id']}/no-show")["state"] == "no_show"
    assert [x["state"] for x in clinic["reg"].get("/api/bookings?all=1") if x["id"] == b["id"]] == ["no_show"]


@missing(F_NOSHOW)
def test_paths_12_no_show_the_nurse_never_gets_the_patient(clinic):
    """paths.12 · строка 2 · PASS «no-show: the nurse never gets the patient»."""
    p = new_patient(clinic)
    vid = booked(clinic, p)
    assert clinic["reg"].post(f"/api/visits/{vid}/no-show")["stage"] == "no_show"
    assert vid not in {x["id"] for x in clinic["nurse"].get("/api/visits/queue")}


@missing(F_NOSHOW)
def test_paths_13_no_show_neither_does_the_doctor(clinic):
    """paths.13 · строка 2 · PASS «no-show: neither does the doctor»."""
    p = new_patient(clinic)
    vid = booked(clinic, p)
    assert clinic["reg"].post(f"/api/visits/{vid}/no-show")["stage"] == "no_show"
    assert vid not in {x["id"] for x in clinic["doctor"].get("/api/visits/queue")}
    assert clinic["reg"].post("/api/visits", 201, patient_id=p["id"])["stage"] == "nurse"      # неявка закрыла визит: можно записать снова


def test_paths_14_emergency_103_the_visit_ends_at_the_nurse(clinic):
    """paths.14 · строка 15 · PASS «emergency (103): the visit ends at the nurse».

    Решение заказчика (30.11.2026): 103 вызывает медсестра, визит закрывается у неё. Маршрут выбирается в итоговом шаге карточки.
    """
    p = new_patient(clinic)
    vid = booked(clinic, p)
    nurse_fill(clinic, vid, {"form.nurse.triage": {"rf_chest": "yes"}, "form.nurse.routing": {"urgency": "emergency"}})
    out = clinic["nurse"].post(f"/api/visits/{vid}/move", to="doctor")
    assert out["stage"] == "emergency" and out["urgent"] is True
    clinic["nurse"].put(f"/api/visits/{vid}/forms/form.nurse.emergency", answers={"called": "called", "called_at": "10:42"}, finish=True)
    assert clinic["nurse"].post(f"/api/visits/{vid}/sign")["stage"] == "done"
    assert clinic["reg"].post("/api/visits", 201, patient_id=p["id"])["stage"] == "nurse"      # визит закрыт: открытого у пациента нет


def test_paths_15_emergency_103_patient_is_not_in_the_doctors_queue(clinic):
    """paths.15 · строка 15 · PASS «emergency (103): the patient is NOT in the family doctor's queue»."""
    p = new_patient(clinic)
    vid = booked(clinic, p)
    nurse_fill(clinic, vid, {"form.nurse.triage": {"rf_chest": "yes"}, "form.nurse.routing": {"urgency": "emergency"}})
    clinic["nurse"].post(f"/api/visits/{vid}/move", to="doctor")
    assert vid not in {x["id"] for x in clinic["doctor"].get("/api/visits/queue")}
    assert vid in {x["id"] for x in clinic["nurse"].get("/api/visits/queue")}             # пока вызов не оформлен, пациент остаётся у медсестры


@missing(F_REGLIST)
def test_paths_16_emergency_103_registry_sees_handed_over(clinic):
    """paths.16 · строка 15 · PASS «emergency (103): the registry sees «передан на экстренную помощь»»."""
    p = new_patient(clinic)
    vid = booked(clinic, p)
    nurse_fill(clinic, vid, {"form.nurse.triage": {"rf_chest": "yes", "urgency": "emergency"}})
    clinic["nurse"].post(f"/api/visits/{vid}/move", to="doctor")
    mine = [x for x in clinic["reg"].get("/api/visits/today") if x["id"] == vid]
    assert [x["state"] for x in mine] == ["emergency"]


def test_paths_18_urgent_but_not_an_emergency_still_goes_to_the_doctor(clinic):
    """paths.18 · строка 15 · PASS «urgent but not an emergency («Неотложная помощь»): still goes to the family doctor».

    Сценарий Прототипа: боль в груди «да», медсестра выбирает «Неотложная помощь» — пациент в очереди семейного врача.
    """
    p = new_patient(clinic)
    vid = booked(clinic, p)
    nurse_fill(clinic, vid, {"form.nurse.triage": {"rf_chest": "yes"}, "form.nurse.routing": {"urgency": "urgent"}})
    clinic["nurse"].post(f"/api/visits/{vid}/move", to="doctor")
    mine = [x for x in clinic["doctor"].get("/api/visits/queue") if x["id"] == vid]
    assert len(mine) == 1 and mine[0]["urgent"] is True and mine[0]["patient"]["id"] == p["id"]
