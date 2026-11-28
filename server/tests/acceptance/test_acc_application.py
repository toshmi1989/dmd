"""Эталонный сценарий Прототипа `dmed/tests/application.js`: онлайн-заявка пациента и цель визита, с которой начинается осмотр медсестры.

Строки реестра: 1, 2, 3, 4, 19, 36.
"""
import pytest
from _acc import *  # noqa: F401,F403
from _acc import _clock_at_t0, clinic, fresh_db  # noqa: F401

pytestmark = pytest.mark.real_descriptions

SCREEN_ONLY = [
    ("application.21", 19, "перенос цели визита в жалобы одним нажатием — действие экрана; сама «своя жалоба» проверена в exam.05"),
]
OUT_OF_SCOPE = [("application.24", "служебная: нет ошибок страницы")]

APPLICATION = {"problem": "Третий день болит горло, температура 38", "complaints": ["throat", "fever"], "duration": "d3",
               "flags": {"chest": "no", "dysp": "yes"}, "height": 168, "weight": 64, "sys": 128, "dia": 82, "meds": "парацетамол",
               "smoke": "never", "allergy": "no"}


@missing(F_APP)
def test_application_01_asks_for_the_problem_of_the_visit(clinic):
    """application.01 · строка 1 · PASS «the application asks for the problem of the visit»."""
    form = describe(clinic["reg"], "form.patient.application")
    problem = next(f for f in form["fields"] if f["code"] == "problem")
    assert "С какой проблемой" in ru(problem["label"])


@missing(F_APP)
def test_application_02_without_the_problem_the_booking_is_not_made(clinic):
    """application.02 · строка 1 · PASS «without the problem the booking is not made»."""
    p = new_patient(clinic)
    err = clinic["reg"].post("/api/bookings", 400, patient_id=p["id"], date="2026-11-28", time="10:30", source="online", application={"problem": ""})
    assert err["code"] == "bookings.problem_required"
    assert [b for b in clinic["reg"].get("/api/bookings") if b["patient"]["id"] == p["id"]] == []


@missing(F_APP)
def test_application_03_no_red_flag_no_alarm(clinic):
    """application.03 · строка 1 · PASS «no red flag: no alarm»."""
    out = run_form(clinic["reg"], "form.patient.application", {"problem": "Болит горло", "complaints": ["throat", "fever"], "duration": "d3"})
    assert out["results"] == []


@missing(F_APP)
def test_application_04_red_flag_says_call_103_at_once(clinic):
    """application.04 · строка 1 · PASS «a red flag in the application: «вызовите скорую — 103» at once»."""
    out = run_form(clinic["reg"], "form.patient.application", {"problem": "Болит горло", "rf_chest": "yes"})
    assert [r["level"] for r in out["results"]] == ["bad"] and "103" in ru(out["results"][0]["text"])


@missing(F_APP)
def test_application_05_alarm_goes_away_when_answered_no(clinic):
    """application.05 · строка 1 · PASS «and it goes away when answered «нет»»."""
    assert "103" in ru(run_form(clinic["reg"], "form.patient.application", {"problem": "Болит горло", "rf_chest": "yes"})["results"][0]["text"])
    assert run_form(clinic["reg"], "form.patient.application", {"problem": "Болит горло", "rf_chest": "no"})["results"] == []


@missing(F_APP)
def test_application_06_booked_the_urgent_mark_stays(clinic):
    """application.06 · строка 1 · PASS «booked: the patient sees what he wrote, the urgent mark stays (a red flag was answered «да»)»."""
    p = new_patient(clinic)
    b = online_booking(clinic, p, "10:30", application=APPLICATION)
    assert b["application"]["problem"] == "Третий день болит горло, температура 38" and b["urgent"] is True


@missing(F_APP)
def test_application_07_keeps_everything_the_patient_wrote(clinic):
    """application.07 · строка 1 · PASS «the application keeps the purpose, the complaints, the duration, the red flags, the extra data»."""
    p = new_patient(clinic)
    b = online_booking(clinic, p, "10:30", application=APPLICATION)
    a = clinic["reg"].get(f"/api/bookings/{b['id']}")["application"]
    assert a["complaints"] == ["throat", "fever"] and a["duration"] == "d3" and a["height"] == 168 and a["flags"]["dysp"] == "yes"


def test_application_08_nurses_queue_shows_the_problem(clinic):
    """application.08 · строка 2 · PASS «the nurse's queue shows the problem before the patient is opened».

    Заявки пациента в Платформе нет; проблему при записи вносит регистратура — в очереди медсестры она видна до открытия карточки.
    """
    p = new_patient(clinic)
    vid = booked(clinic, p, "Третий день болит горло, температура 38")
    mine = [x for x in clinic["nurse"].get("/api/visits/queue") if x["id"] == vid]
    assert [x["purpose"] for x in mine] == ["Третий день болит горло, температура 38"]


@missing(F_REGLIST, "у регистратуры нет права visits.work: GET /api/visits/queue → 403")
def test_application_09_registrys_queue_shows_the_problem_too(clinic):
    """application.09 · строка 2 · PASS «the registry's queue too»."""
    p = new_patient(clinic)
    vid = booked(clinic, p, "Третий день болит горло, температура 38")
    mine = [x for x in clinic["reg"].get("/api/visits/queue") if x["id"] == vid]
    assert [x["purpose"] for x in mine] == ["Третий день болит горло, температура 38"]


@missing(F_ROUTE_STEP, "шаги 1–6 стоят в порядке Прототипа (антропометрия вынесена из ЖВП отдельным шагом), седьмого шага «итог и маршрутизация» нет")
def test_application_10_order_of_the_nurses_examination(clinic):
    """application.10 · строка 3 · PASS «the order of the nurse's examination: 1 purpose, 2 vital signs, then the rest» (NCARDS = purp,nvit,tri,exp,risk,scr,route)."""
    p = new_patient(clinic)
    card = clinic["nurse"].get(f"/api/visits/{booked(clinic, p)}/card")
    codes = [s["code"] for s in card["steps"] if s["code"] != "anthropometry"]      # в Прототипе рост и вес — внутри шага ЖВП
    assert codes[:7] == ["purpose", "vitals", "triage", "glucose", "risk", "screening", "route"]


@diverges("первый шаг медсестры в Прототипе называется «Цель визита (проблема пациента)», в card.nurse и form.nurse.purpose — «Цель обращения»")
def test_application_11_the_first_step_is_the_purpose_of_the_visit(clinic):
    """application.11 · строка 3 · PASS «the first step is «Цель визита»»."""
    p = new_patient(clinic)
    first = clinic["nurse"].get(f"/api/visits/{booked(clinic, p)}/card")["steps"][0]
    assert first["code"] == "purpose" and [f["code"] for f in first["forms"]] == ["form.nurse.purpose"]
    assert "Цель визита" in ru(first["title"])


def _from_application(c):
    p = new_patient(c)
    b = online_booking(c, p, "10:30", application=APPLICATION)
    v = c["nurse"].post(f"/api/bookings/{b['id']}/start", 201)
    return p, v["id"], forms_of(c["nurse"].get(f"/api/visits/{v['id']}/card"))


@missing(F_PREFILL)
def test_application_12_purpose_is_filled_and_marked_as_filled_by_the_patient(clinic):
    """application.12 · строка 4 · PASS «it is already filled with the application and marked «заполнено пациентом»»."""
    p, vid, f = _from_application(clinic)
    item = f["form.nurse.purpose"]
    assert item["answers"]["problem"] == APPLICATION["problem"] and item["answers"]["complaints"] == ["throat", "fever"]
    assert item["state"] == "prefilled" and item["source"] == "patient"


@missing(F_PREFILL)
def test_application_13_home_data_are_shown_not_copied_into_the_measurements(clinic):
    """application.13 · строка 4 · PASS «the data for information (home BP, medicines) are shown, not copied into the measurements»."""
    p, vid, f = _from_application(clinic)
    info = f["form.nurse.purpose"]["info"]
    assert info["home_bp"] == "128/82" and info["meds"] == "парацетамол"


@missing(F_PREFILL)
def test_application_14_vital_signs_are_not_taken_from_the_application(clinic):
    """application.14 · строка 4 · PASS «the vital signs are NOT taken from the application (the nurse measures them)»."""
    p, vid, f = _from_application(clinic)
    assert f["form.nurse.purpose"]["info"]["home_bp"] == "128/82"          # домашнее давление в заявке есть …
    assert f["form.nurse.vitals"]["state"] == "empty" and f["form.nurse.vitals"]["answers"] == {}     # … но в измерения не попало


@missing(F_PREFILL)
def test_application_15_nurse_must_confirm_what_the_patient_wrote(clinic):
    """application.15 · строка 4 · PASS «the nurse must confirm what the patient wrote»."""
    p, vid, f = _from_application(clinic)
    todo = {s["step"]: s for s in clinic["nurse"].get(f"/api/visits/{vid}/card")["todo"]}
    assert todo["purpose"]["forms"][0]["confirm"] == "patient"          # «подтвердите данные пациента»


@missing(F_PREFILL)
def test_application_16_confirmed(clinic):
    """application.16 · строка 4 · PASS «confirmed»."""
    p, vid, f = _from_application(clinic)
    out = clinic["nurse"].put(f"/api/visits/{vid}/forms/form.nurse.purpose", answers=f["form.nurse.purpose"]["answers"], finish=True)
    assert out["state"] == "done"
    assert "purpose" not in {s["step"] for s in clinic["nurse"].get(f"/api/visits/{vid}/card")["todo"]}


@missing(F_PREFILL)
def test_application_17_height_and_weight_are_prefilled_and_must_be_confirmed(clinic):
    """application.17 · строка 4 · PASS «step 2 = vital signs; height and weight are prefilled and must be confirmed»."""
    p, vid, f = _from_application(clinic)
    a = f["form.nurse.anthropometry"]
    assert a["answers"] == {"height": 168, "weight": 64} and a["state"] == "prefilled" and a["source"] == "patient"


@missing(F_PREFILL)
def test_application_18_red_flags_of_the_patient_are_there_with_the_alarm(clinic):
    """application.18 · строка 4 · PASS «then the red flags: the answers of the patient are there, the alarm is on, to be checked by the nurse»."""
    p, vid, f = _from_application(clinic)
    t = f["form.nurse.triage"]
    assert t["answers"]["rf_dysp"] == "yes" and t["answers"]["rf_chest"] == "no" and t["state"] == "prefilled"
    assert [d["field"] for d in clinic["nurse"].get(f"/api/visits/{vid}/card")["danger"]] == ["rf_dysp"]


@missing(F_PREFILL)
def test_application_19_smoking_comes_from_the_application(clinic):
    """application.19 · строка 4 · PASS «the risk factors: smoking from the application, to be confirmed»."""
    p, vid, f = _from_application(clinic)
    r = f["form.nurse.risk"]
    assert r["answers"]["smoke"] == "never" and r["state"] == "prefilled" and r["source"] == "patient"


def test_application_20_doctor_sees_the_purpose_confirmed_by_the_nurse(clinic):
    """application.20 · строка 19 · PASS «the doctor's complaints card starts with the purpose confirmed by the nurse».

    В Платформе цель визита врач видит в блоке данных медсестры (только для просмотра), а не в начале карточки жалоб.
    """
    p, vid = to_doctor(clinic, given={"form.nurse.purpose": {"problem": "Третий день болит горло, температура 38", "complaints": ["throat", "fever"], "duration": "d3"}})
    st = steps(clinic["doctor"].get(f"/api/visits/{vid}/card"))
    item = forms_of({"steps": [st["nurse"]]})["form.nurse.purpose"]
    assert st["nurse"]["readonly"] and item["state"] == "done" and item["role"] == NURSE
    assert item["answers"] == {"problem": "Третий день болит горло, температура 38", "complaints": ["throat", "fever"], "duration": "d3"}
    assert clinic["doctor"].put(f"/api/visits/{vid}/forms/form.nurse.purpose", 403, answers={"problem": "x"})["code"] == "visits.readonly"


def test_application_22_record_of_the_visit_has_the_purpose(clinic):
    """application.22 · строка 36 · PASS «the record of the visit has the purpose»."""
    p, vid, _ = signed_visit(clinic, given={"form.nurse.purpose": {"problem": "Третий день болит горло, температура 38", "complaints": ["throat"], "duration": "d3"}})
    f = record_forms(record(clinic, p))["form.nurse.purpose"]
    assert f["answers"]["problem"] == "Третий день болит горло, температура 38" and f["answers"]["duration"] == "d3"
    labels = {x["code"]: x for x in f["form"]["fields"]}
    assert "Проблема пациента" in ru(labels["problem"]["label"])      # запись читается без справочника: вопрос лежит рядом с ответом
    assert [ru(o["label"]) for o in labels["duration"]["options"] if o["code"] == "d3"] == ["1–3 дня"]


@missing(F_PURPOSE_REQ, "в form.nurse.purpose все поля необязательны (журнал переноса, разд. 4, п. 10)")
def test_application_23_walk_in_first_step_needs_the_purpose(clinic):
    """application.23 · строка 3 · PASS «walk-in: the first step cannot be finished without the purpose of the visit» (missOf: «проблема пациента»)."""
    p = new_patient(clinic)
    vid = booked(clinic, p, "")
    err = clinic["nurse"].put(f"/api/visits/{vid}/forms/form.nurse.purpose", 400, answers={}, finish=True)
    assert err["code"] == "visits.form_incomplete" and "problem" in err["details"]["fields"]
