"""Эталонный сценарий Прототипа `dmed/tests/audit.js`: скрининг поделён между медсестрой и врачом; подтверждения врача.

Строки реестра: 9, 10, 12, 28, 35.
"""
import pytest
from conftest import confirm_review
from _acc import *  # noqa: F401,F403
from _acc import _clock_at_t0, clinic, fresh_db  # noqa: F401

pytestmark = pytest.mark.real_descriptions

SCREEN_ONLY = [
    ("audit.03", 10, "надпись на шаге медсестры «Вопросы осмотра, пальпации и гинекологии задаёт врач» — текст экрана; признак «кто задаёт» проверен в audit.01"),
    ("audit.08", 10, "проверка-заглушка в Прототипе (подготовка случая менопаузы, условие `>= 0`)"),
]
OUT_OF_SCOPE = [
    ("audit.14", "анализ, который ещё ждёт в лаборатории, не назначается повторно — состояние заказа, строки 39–43"),
    ("audit.15", "служебная: нет ошибок страницы"),
]

ONC_NURSE = {f"o{i}": "no" for i in range(1, 11)}


def test_audit_01_examination_and_palpation_questions_are_the_doctors(clinic):
    """audit.01 · строка 10 · PASS «onco-haematology «осмотр» (e1–e5) and the breast palpation / inspection (b5, b6) are the doctor's»."""
    onc, brs = (describe(clinic["nurse"], c)["fields"] for c in ("scr.onc", "scr.breast"))
    assert [f["code"] for f in onc if f.get("asks") == [DOCTOR]] == ["e1", "e2", "e3", "e4", "e5"]
    assert [f["code"] for f in brs if f.get("asks") == [DOCTOR]] == ["b5", "b6"]
    assert all("(осмотр)" in ru(f["label"]) for f in onc if f["code"].startswith("e"))


def test_audit_02_nurses_card_does_not_ask_them(clinic):
    """audit.02 · строка 10 · PASS «the nurse's card does not offer them, the rest of the questionnaires stays»."""
    kid, woman = new_patient(clinic, "m", 5), new_patient(clinic, "f", 30)
    onc = forms_of(clinic["nurse"].get(f"/api/visits/{booked(clinic, kid)}/card"))["scr.onc"]["run"]["missing"]
    brs = forms_of(clinic["nurse"].get(f"/api/visits/{booked(clinic, woman)}/card"))["scr.breast"]["run"]["missing"]
    assert onc == [f"o{i}" for i in range(1, 11)] and brs == ["b1", "b2", "b3", "b4", "b7", "b8", "b9", "b10"]


def test_audit_04_after_the_nurse_the_result_waits_for_the_doctor(clinic):
    """audit.04 · строка 10 · PASS «onco-haematology after the nurse: «Врач дополнит при осмотре», not «Признаков нет»»."""
    kid = new_patient(clinic, "m", 5)
    vid = booked(clinic, kid)
    out = clinic["nurse"].put(f"/api/visits/{vid}/forms/scr.onc", answers=ONC_NURSE, finish=True)
    assert out["state"] == "done"                                   # своё медсестра ответила — её шаг закрыт
    res = out["run"]["results"]
    assert "Признаков нет" not in [ru(r["text"]) for r in res]
    assert [r["level"] for r in res] == ["wait"] and "Врач дополнит" in ru(res[0]["text"])


def test_audit_05_nothing_goes_to_the_record_until_the_doctor_has_asked(clinic):
    """audit.05 · строка 10 · PASS «and nothing is written into the record of the visit until the doctor has asked»."""
    kid, vid = to_doctor(clinic, sex="m", age=5, given={"scr.onc": ONC_NURSE})
    item = forms_of(clinic["doctor"].get(f"/api/visits/{vid}/card"))["scr.onc"]
    assert item["run"]["results"] == [] and item["run"]["missing"] == ["e1", "e2", "e3", "e4", "e5"]
    doctor_fill(clinic, vid)
    clinic["doctor"].post(f"/api/visits/{vid}/dx", 201, code="J06.9")
    confirm_review(clinic["doctor"], vid)
    clinic["doctor"].post(f"/api/visits/{vid}/sign")
    rec = record(clinic, kid)
    assert [a for a in rec["attention"] if a["form"] == "scr.onc"] == []          # результата опросника в записи нет


def test_audit_06_doctors_card_has_the_examination_questions(clinic):
    """audit.06 · строка 10 · PASS «the doctor's card has the examination questions» (e1, e5, b5, b6)."""
    kid, v1 = to_doctor(clinic, sex="m", age=5)
    woman, v2 = to_doctor(clinic, sex="f", age=30)
    onc = forms_of(clinic["doctor"].get(f"/api/visits/{v1}/card"))["scr.onc"]
    brs = forms_of(clinic["doctor"].get(f"/api/visits/{v2}/card"))["scr.breast"]
    assert {"e1", "e5"} <= set(onc["run"]["visible"]) and {"b5", "b6"} <= set(brs["run"]["visible"])
    assert onc["run"]["missing"] == ["e1", "e2", "e3", "e4", "e5"] and brs["run"]["missing"] == ["b5", "b6"]     # ждут врача


def test_audit_07_answers_of_the_nurse_stay(clinic):
    """audit.07 · строка 10 · PASS «and the answers of the nurse stay (not asked again)» (onc.o1)."""
    kid, vid = to_doctor(clinic, sex="m", age=5, given={"scr.onc": {**ONC_NURSE, "o1": "yes"}})
    onc = forms_of(clinic["doctor"].get(f"/api/visits/{vid}/card"))["scr.onc"]
    assert onc["answers"] == {**ONC_NURSE, "o1": "yes"} and onc["role"] == NURSE and onc["state"] == "done"
    assert not set(onc["run"]["missing"]) & set(ONC_NURSE)


def test_audit_09_menopause_hidden_cycle_is_not_required(clinic):
    """audit.09 · строка 10 · PASS «menopause + empty cycle: the gynaecological questionnaire can be completed (the hidden question is not required)»."""
    woman = new_patient(clinic, "f", 58)
    vid = booked(clinic, woman)
    run = clinic["nurse"].put(f"/api/visits/{vid}/forms/scr.gyn", answers={"g2": "yes"})["run"]
    assert not {"g1", "g_lmp", "g4"} & set(run["visible"]) and run["missing"] == ["g4n", "g5n", "g12"]
    out = clinic["nurse"].put(f"/api/visits/{vid}/forms/scr.gyn", answers={"g2": "yes", "g4n": 3, "g5n": 2, "g12": "no"}, finish=True)
    assert out["state"] == "done" and out["run"]["complete"]


def _ready_to_sign(c, **pk):
    p, vid = to_doctor(c, **pk)
    doctor_fill(c, vid)
    c["doctor"].post(f"/api/visits/{vid}/dx", 201, code="J02.9")
    return p, vid


@diverges(D_GROUP_GATE)
def test_audit_10_plan_is_blocked_until_the_doctor_confirms_the_risk_group(clinic):
    """audit.10 · строка 12 · PASS «the step to the plan is blocked until the doctor confirms or changes the risk group» (missOf: «группу риска»)."""
    p, vid = _ready_to_sign(clinic)
    err = clinic["doctor"].post(f"/api/visits/{vid}/sign", 400)
    assert err["code"] == "visits.not_ready" and "visit.risk_group" in err["details"]["missing"]


def test_audit_11_confirmation_of_the_calculated_group_is_recorded(clinic):
    """audit.11 · строка 12 · PASS «Подтверждаю расчётную» is recorded»."""
    p, vid = _ready_to_sign(clinic)
    proposed = group_of(clinic["doctor"], vid)["proposed"]
    g = clinic["doctor"].put(f"/api/visits/{vid}/risk-group", group=proposed)
    assert g["confirmed"] == proposed
    ev = clinic["admin"].get(f"/api/audit?type=visits.risk_group_confirmed&obj=visit:{vid}")
    assert [e["payload"] for e in ev] == [{"group": proposed, "proposed": proposed, "changed": False}]
    confirm_review(clinic["doctor"], vid)
    assert clinic["doctor"].post(f"/api/visits/{vid}/sign")["stage"] == "done"
    assert record(clinic, p)["risk_group"] == proposed


def test_audit_12_confirmation_holds_only_for_the_group_it_was_given_to(clinic):
    """audit.12 · строка 12 · PASS «if the answers change the group, the confirmation is asked again».

    В Прототипе врач правит ответы медсестры у себя, расчётная группа меняется — подтверждение спрашивается заново. В Платформе
    ответы медсестры после передачи врачу не меняет никто, поэтому расчёт под подтверждением измениться не может: проверяется это.
    """
    p, vid = _ready_to_sign(clinic)
    g = clinic["doctor"].put(f"/api/visits/{vid}/risk-group", group=group_of(clinic["doctor"], vid)["proposed"])
    assert clinic["doctor"].put(f"/api/visits/{vid}/forms/form.nurse.risk", 403, answers={"smoke": "current"})["code"] == "visits.readonly"
    assert clinic["nurse"].put(f"/api/visits/{vid}/forms/form.nurse.risk", 403, answers={"smoke": "current"})["code"] == "visits.not_your_stage"
    after = group_of(clinic["doctor"], vid)
    assert (after["proposed"], after["confirmed"]) == (g["proposed"], g["confirmed"])


def test_audit_13_signing_twice_makes_one_record(clinic):
    """audit.13 · строка 35 · PASS «signing twice in a row makes one record and one order, not two: orders +1, history +1»."""
    p, vid = _ready_to_sign(clinic)
    clinic["doctor"].put(f"/api/visits/{vid}/orders", items=[{"kind": "lab", "code": "oak"}])
    confirm_review(clinic["doctor"], vid)
    first = clinic["doctor"].post(f"/api/visits/{vid}/sign")
    assert clinic["doctor"].post(f"/api/visits/{vid}/sign", 409)["code"] == "visits.signed"
    nxt = to_doctor(clinic, p)[1]
    items = clinic["doctor"].get(f"/api/visits/{nxt}/history")["items"]
    assert len(items) == 1 and items[0]["id"] == first["document_id"]
    assert [(o["kind"], o["code"]) for o in items[0]["content"]["orders"]] == [("lab", "oak")]
