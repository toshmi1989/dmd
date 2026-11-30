"""Волна 3: сопровождение во времени — патронаж, беременные, диспансерный учёт, прививки, выезды (единый стандарт 2026, № 175)."""
import sys
from datetime import timedelta

sys.path.insert(0, "tests/acceptance")
import pytest
from _acc import *  # noqa: F401,F403
from _acc import _clock_at_t0, clinic, fresh_db, new_patient  # noqa: F401
from dmd.core import clock

pytestmark = pytest.mark.real_descriptions


def _d(offset=0):
    return (clock.now() + timedelta(days=offset)).date().isoformat()


def test_a_pregnancy_registered_late_gets_the_remaining_universal_visits_and_delivery_opens_postpartum_and_child_schedules(clinic):
    nurse, p = clinic["nurse"], new_patient(clinic, "f", 28)
    g = nurse.post(f"/api/care/patient/{p['id']}/pregnancy", 201, weeks=20, risk="low")
    assert g["late"] is True and g["weeks_at_reg"] == 20                                       # позже 12 недель — показатель рейтинга
    assert nurse.post(f"/api/care/patient/{p['id']}/pregnancy", 409, weeks=21)["code"] == "care.pregnancy_active"
    card = nurse.get(f"/api/care/patient/{p['id']}")
    assert [e["code"] for e in card["events"]] == ["preg_w32"] and card["patient"]["pregnant"] is True      # 12-я неделя уже прошла
    out = nurse.post(f"/api/care/pregnancy/{g['id']}/deliver", on=_d(-1), discharge_on=_d(0), outcome="роды", child_name="Yangi tugʻilgan", child_sex="m")
    assert out["state"] == "delivered" and out["child_patient_id"]
    mom = nurse.get(f"/api/care/patient/{p['id']}")
    assert mom["patient"]["pregnant"] is False and {"post_d3", "post_d15", "post_m1"} <= {e["code"] for e in mom["events"] if e["state"] == "planned"}
    assert all(e["state"] == "cancelled" for e in mom["events"] if e["code"] == "preg_w32")
    kid = nurse.get(f"/api/care/patient/{out['child_patient_id']}")
    assert {"child_d3", "child_d15", "child_m1", "child_m60"} <= {e["code"] for e in kid["events"]}


def test_a_patronage_visit_needs_a_risk_and_a_plan_date_for_medium_and_a_missed_one_needs_a_reason(clinic):
    nurse, p = clinic["nurse"], new_patient(clinic, "f", 30)
    nurse.post(f"/api/care/patient/{p['id']}/pregnancy", 201, weeks=5, risk="low")
    ev = nurse.get(f"/api/care/patient/{p['id']}")["events"]
    w12 = next(e for e in ev if e["code"] == "preg_w12")
    assert nurse.post(f"/api/care/events/{w12['id']}/done", 400, notes="ok")["code"] == "care.risk_required"
    assert nurse.post(f"/api/care/events/{w12['id']}/done", 400, risk="medium", notes="давление")["code"] == "care.next_required"
    res = nurse.post(f"/api/care/events/{w12['id']}/done", risk="medium", notes="давление 135/85", next_on=_d(14))
    assert res["state"] == "done" and res["risk"] == "medium"
    assert any(e["code"] == "preg_w12+" and e["due_date"] == _d(14) for e in nurse.get(f"/api/care/patient/{p['id']}")["events"])      # прогрессивный визит
    w32 = next(e for e in ev if e["code"] == "preg_w32")
    assert nurse.post(f"/api/care/events/{w32['id']}/miss", 400, reason="лень")["code"] == "care.bad_reason"
    assert nurse.post(f"/api/care/events/{w32['id']}/miss", reason="moved", notes="уехала")["state"] == "missed"
    assert any(x["patient"]["id"] == p["id"] for x in nurse.get("/api/care/worklist?days=400"))


def test_dispensary_enrolment_is_the_doctors_decision_with_a_yearly_plan_and_a_single_plan_for_multimorbidity(clinic):
    p = new_patient(clinic, "m", 55)
    assert clinic["nurse"].post(f"/api/care/patient/{p['id']}/dispensary", 403, nosology="fd1", basis="АГ 2 степени")["code"] == "access.denied"      # медсестра не ставит на учёт
    assert clinic["doctor"].post(f"/api/care/patient/{p['id']}/dispensary", 400, nosology="fd1", basis="")["code"] == "care.basis_required"
    assert clinic["doctor"].post(f"/api/care/patient/{p['id']}/dispensary", 404, nosology="zz", basis="основание есть")["code"] == "care.nosology_not_found"
    out = clinic["doctor"].post(f"/api/care/patient/{p['id']}/dispensary", 201, nosology="fd2", basis="ИБС, стенокардия напряжения")
    assert out["items"][0]["per_year"] == 2 and out["multimorbid"] is False                    # ИБС: не реже 2 раз в год (прил. 8, строка 2)
    plan = [e for e in clinic["doctor"].get(f"/api/care/patient/{p['id']}")["events"] if e["kind"] == "dispensary"]
    assert len(plan) == 2
    out = clinic["doctor"].post(f"/api/care/patient/{p['id']}/dispensary", 201, nosology="fd8", basis="СД 2 типа")
    assert out["multimorbid"] is True and out["single_plan"] is True                           # два и более — единый индивидуальный план
    first = next(i for i in out["items"] if i["nosology"] == "fd2")
    assert clinic["doctor"].post(f"/api/care/dispensary/{first['id']}/exit", 400, reason="")["code"] == "care.reason_required"
    out = clinic["doctor"].post(f"/api/care/dispensary/{first['id']}/exit", reason="Снят по решению врача: ремиссия")
    assert out["multimorbid"] is False
    left = [e for e in clinic["doctor"].get(f"/api/care/patient/{p['id']}")["events"] if e["code"] == "disp:fd2" and e["state"] == "planned"]
    assert left == []
    # выполнение планового осмотра назначает следующий по периодичности
    e = next(e for e in clinic["doctor"].get(f"/api/care/patient/{p['id']}")["events"] if e["code"] == "disp:fd8" and e["state"] == "planned")
    clinic["doctor"].post(f"/api/care/events/{e['id']}/done", notes="осмотр")
    assert any(x["code"] == "disp:fd8" and x["state"] == "planned" and x["due_date"] > e["due_date"] for x in clinic["doctor"].get(f"/api/care/patient/{p['id']}")["events"])


def test_a_vaccination_cannot_be_recorded_without_the_facts_and_an_exemption_must_be_reviewed(clinic):
    nurse, p = clinic["nurse"], new_patient(clinic, "f", 6)
    base = {"vaccine": "mmr", "dose_no": 1}
    assert nurse.post(f"/api/care/patient/{p['id']}/vaccination", 400, **base, given_on=_d(3), series="A1", expiry=_d(300), consent=True)["code"] == "care.vac_date"       # прививка «в будущем» — фикция
    assert nurse.post(f"/api/care/patient/{p['id']}/vaccination", 400, **base, given_on=_d(0), series="", expiry=_d(300), consent=True)["code"] == "care.vac_series"
    assert nurse.post(f"/api/care/patient/{p['id']}/vaccination", 400, **base, given_on=_d(0), series="A1", expiry=_d(-5), consent=True)["code"] == "care.vac_expired"
    assert nurse.post(f"/api/care/patient/{p['id']}/vaccination", 400, **base, given_on=_d(0), series="A1", expiry=_d(300), consent=False)["code"] == "care.vac_consent"
    ok = nurse.post(f"/api/care/patient/{p['id']}/vaccination", 201, **base, given_on=_d(0), series="A1", expiry=_d(300), consent=True, site="плечо", route="п/к")
    assert ok[0]["state"] == "done" and ok[0]["series"] == "A1"
    assert nurse.post(f"/api/care/patient/{p['id']}/vaccination", 400, vaccine="flu", state="exempt", reason="ОРВИ")["code"] == "care.review_required"
    out = nurse.post(f"/api/care/patient/{p['id']}/vaccination", 201, vaccine="flu", state="exempt", reason="ОРВИ, температура", review_on=_d(14))
    assert out[-1]["review_on"] == _d(14)
    assert any(e["code"] == "exempt_review:flu" for e in nurse.get(f"/api/care/patient/{p['id']}")["events"])           # обязательная повторная оценка попадает в рабочий список
    assert nurse.post(f"/api/care/patient/{p['id']}/vaccination", 404, vaccine="nope", given_on=_d(0), series="A", expiry=_d(5), consent=True)["code"] == "care.vaccine_not_found"


def test_outreach_needs_four_reported_trips_a_month(clinic):
    head = clinic["head"]
    node = clinic["clinic"]["id"]
    # руководитель поликлиники в фикстуре — начальник отдела; право care.outreach у заведующего: проверяем сервис напрямую
    from dmd.core.db import session_scope
    from dmd.core.events import Actor
    from dmd.modules.care import service as cs
    from datetime import date
    with session_scope() as db:
        ids = []
        for i in range(4):
            o = cs.outreach_plan(db, Actor.system(), node, day=date(2026, 11, 10 + i), mahalla="Qorakoʻl", time_from="09:00", time_to="13:00", staff=["врач", "медсестра"], services=["screening"], reason="distance", order_no="№ 12")
            ids.append(o)
        assert cs.outreach_month(db, [node], "2026-11")["meets_minimum"] is False
        for o in ids[:3]:
            cs.outreach_report(db, Actor.system(), o, {"served": 20})
        assert cs.outreach_month(db, [node], "2026-11")["done"] == 3 and cs.outreach_month(db, [node], "2026-11")["meets_minimum"] is False
        cs.outreach_report(db, Actor.system(), ids[3], {"served": 15})
        m = cs.outreach_month(db, [node], "2026-11")
        assert m["meets_minimum"] is True and m["served"] == 75
        with pytest.raises(Exception) as ex:
            cs.outreach_plan(db, Actor.system(), node, day=date(2026, 11, 20), mahalla="x", time_from="", time_to="", staff=["a"], services=[], reason="whim", order_no="")
        assert "care.outreach_reason" in str(getattr(ex.value, "code", ex.value))
