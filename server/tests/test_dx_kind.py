"""Вид диагноза: основной один; врач может поменять."""
import sys
sys.path.insert(0, "tests/acceptance")
import pytest
from _acc import *  # noqa: F401,F403
from _acc import _clock_at_t0, clinic, fresh_db  # noqa: F401

pytestmark = pytest.mark.real_descriptions


def test_the_doctor_changes_which_diagnosis_is_the_main_one(clinic):
    p, vid = to_doctor(clinic)
    a = clinic["doctor"].post(f"/api/visits/{vid}/dx", 201, code="I10")
    b = clinic["doctor"].post(f"/api/visits/{vid}/dx", 201, code="E11.9")
    assert (a["kind"], b["kind"]) == ("main", "concomitant")
    assert clinic["doctor"].put(f"/api/visits/{vid}/dx/E11.9/kind", kind="main")["kind"] == "main"
    kinds = {d["code"]: d["kind"] for d in clinic["doctor"].get(f"/api/visits/{vid}/card")["dx"]}
    assert kinds == {"I10": "concomitant", "E11.9": "main"}
    assert clinic["doctor"].put(f"/api/visits/{vid}/dx/I10/kind", 400, kind="other")["code"] == "visits.dx_bad_kind"
