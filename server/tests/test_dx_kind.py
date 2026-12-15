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


def test_full_icd_registry_search_and_suspected_diagnosis(clinic):
    """Реестр DMED: 14,5 тыс. кодов. Ищем по коду без точки, латинице с любым апострофом, кириллице; подрубрика выше рубрики;
    подозрение («?») сохраняется и попадает в запись визита."""
    p, vid = to_doctor(clinic)
    d = clinic["doctor"]
    assert d.get(f"/api/visits/{vid}/dx/search?q=j069")[0]["code"] == "J06.9"
    cyr = d.get(f"/api/visits/{vid}/dx/search?q=" + "ўткир аппендицит")
    lat = d.get(f"/api/visits/{vid}/dx/search?q=o'tkir appenditsit")
    assert {x["code"] for x in cyr} == {x["code"] for x in lat} and "K35.2" in {x["code"] for x in lat}
    k35 = [x["code"] for x in lat]
    assert k35.index("K35.2") < k35.index("K35")                                     # уточнённый код выше рубрики с подрубриками
    assert next(x for x in lat if x["code"] == "K35")["group"] is True
    assert next(x for x in lat if x["code"] == "K35.2")["dmed"] is False             # обновление ВОЗ — в перечне DMED его нет
    c151 = d.get(f"/api/visits/{vid}/dx/search?q=C15.1")[0]
    assert c151["title"]["uz"].startswith("Qiziloʻngach xavfli oʻsmasi: ") and c151["parent"] is None   # подрубрика-продолжение — с рубрикой
    assert d.get(f"/api/visits/{vid}/dx/search?q=U07.1")[0]["code"] == "U07.1"          # класс XXII (COVID-19)
    a = d.post(f"/api/visits/{vid}/dx", 201, code="A01.0", suspected=True)
    assert a["suspected"] is True and a["title"]["uz"]
    assert d.put(f"/api/visits/{vid}/dx/A01.0/suspected", suspected=False)["suspected"] is False
    d.put(f"/api/visits/{vid}/dx/A01.0/suspected", suspected=True)
    assert [x["suspected"] for x in d.get(f"/api/visits/{vid}/card")["dx"]] == [True]
