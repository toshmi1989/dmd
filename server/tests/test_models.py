"""Единый стандарт 2026: модель учреждения («amaldagi» / «yangi») меняет нормы штата и типизацию (прил. 8)."""
import sys
sys.path.insert(0, "tests/acceptance")
import pytest
from _acc import *  # noqa: F401,F403
from _acc import _clock_at_t0, clinic, fresh_db  # noqa: F401

pytestmark = pytest.mark.real_descriptions


def _rows(c, node):
    return {r["post"]: r for r in c["admin"].get(f"/api/staff/nodes/{node}")["proposal"]["rows"]}


def test_the_current_model_uses_one_doctor_per_2000_and_leaves_nurses_to_the_head(clinic):
    a, node = clinic["admin"], clinic["clinic"]["id"]
    pop = a.get(f"/api/staff/nodes/{node}")["node"]["params"]["population"]
    new = _rows(clinic, node)
    assert new["family_doctor"]["rule"]["per"] == 3000 and new["practice_nurse"]["rates"] is not None
    a.patch(f"/api/org/nodes/{node}", params={"model": "current"})
    cur = _rows(clinic, node)
    assert cur["family_doctor"]["rule"]["per"] == 2000 and cur["family_doctor"]["raw"] == round(pop / 2000, 3)
    assert cur["practice_nurse"]["rates"] is None and cur["family_nurse"]["rates"] is None          # числа действующих норм акт не задаёт
    assert a.get(f"/api/staff/nodes/{node}")["proposal"]["teams"] is None                            # бригады 1+1+3 — понятие новой модели
    a.patch(f"/api/org/nodes/{node}", params={"model": "new"})
    assert _rows(clinic, node)["family_doctor"]["rule"]["per"] == 3000


def test_the_type_threshold_warning_is_only_for_the_new_model_and_unknown_models_are_refused(clinic):
    a = clinic["admin"]
    node = a.post("/api/org/nodes", 201, parent_id=clinic["district"]["id"], type="clinic1", name="Model sinovi", params={"population": 5000})
    out = a.patch(f"/api/org/nodes/{node['id']}", params={"population": 20000})
    assert [w["code"] for w in out["warnings"]] == ["org.node.type_threshold"]
    a.patch(f"/api/org/nodes/{node['id']}", params={"model": "current"})
    assert a.patch(f"/api/org/nodes/{node['id']}", params={"population": 21000})["warnings"] == []
    assert a.patch(f"/api/org/nodes/{node['id']}", 400, params={"model": "weird"})["code"] == "org.node.unknown_model"


def test_the_mandatory_lab_list_of_the_standard_is_tagged_in_the_catalog_and_the_visit_time_norms_are_data(clinic):
    cat = clinic["admin"].get("/api/descriptions/dict.lab.catalog")["content"]
    tiers = {i["code"]: i["fp"]["tier"] for i in cat["items"] if "fp" in i}
    assert len(tiers) == 35 and tiers["hba1c"] == "mandatory" and tiers["hiv"] == "sample_only" and tiers["thy"] == "if_capable"
    norms = {i["code"]: i for i in clinic["admin"].get("/api/descriptions/dict.visit.norms")["content"]["items"]}
    assert (norms["family_doctor"]["minutes"], norms["family_doctor"]["per_hour"]) == (20, 3) and (norms["dentist"]["minutes"], norms["dentist"]["per_hour"]) == (30, 2)


def test_queue_priority_goes_after_urgency_and_the_wait_limit_of_the_route_is_reported(clinic):
    from _acc import new_patient, to_doctor
    young = new_patient(clinic, "m", 30)
    old = new_patient(clinic, "m", 70)
    for pt in (young, old):
        clinic["reg"].post("/api/visits", 201, patient_id=pt["id"], purpose="Qabul")
    assert clinic["reg"].put(f"/api/patients/{young['id']}/priority", 400, codes=["pregnant"])["code"] == "patients.bad_priority"      # беременность берётся из карты сама
    q = clinic["nurse"].get("/api/visits/queue")
    names = [x["patient"]["id"] for x in q if x["patient"]["id"] in (young["id"], old["id"])]
    assert names[0] == old["id"] and "elderly" in next(x for x in q if x["patient"]["id"] == old["id"])["priority"]               # пожилой идёт раньше при равной срочности
    assert next(x for x in q if x["patient"]["id"] == young["id"])["sla_minutes"] == 30
    clinic["reg"].put(f"/api/patients/{young['id']}/priority", codes=["disabled"])
    assert "disabled" in next(x for x in clinic["nurse"].get("/api/visits/queue") if x["patient"]["id"] == young["id"])["priority"]
