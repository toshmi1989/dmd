"""Шкалы риска FINDRISC и SCORE2 / SCORE2-OP: опубликованные примеры и правила неполных данных."""
import pytest

from dmd.modules.forms.scores import band175, esc_category, facts, findrisc, score2, score2_risk


@pytest.mark.parametrize("sex,region,expected", [
    # SCORE2, аннотация статьи (Eur Heart J 2021;42:2439): 50 лет, курит, САД 140, ОХС 5,5, ЛПВП 1,3
    ("m", "low", 5.9), ("m", "very_high", 14.0), ("f", "low", 4.2), ("f", "very_high", 13.7),
])
def test_score2_reproduces_the_published_abstract_example(sex, region, expected):
    assert score2_risk(50, sex, True, 140, 5.5, 1.3, region) == pytest.approx(expected, abs=0.1)


@pytest.mark.parametrize("region,men,women", [
    # SCORE2, доп. табл. 4: 50 лет, курит, САД 140, ОХС 6,3, ЛПВП 1,4
    ("low", 6.3, 4.3), ("moderate", 8.1, 5.2), ("high", 8.8, 7.1), ("very_high", 15.1, 14.1),
])
def test_score2_reproduces_the_supplementary_table_for_every_region(region, men, women):
    assert score2_risk(50, "m", True, 140, 6.3, 1.4, region) == pytest.approx(men, abs=0.1)
    assert score2_risk(50, "f", True, 140, 6.3, 1.4, region) == pytest.approx(women, abs=0.1)


@pytest.mark.parametrize("region,men,women", [("low", 18.6, 15.2), ("moderate", 23.9, 20.0)])
def test_score2_op_reproduces_the_published_example(region, men, women):
    # SCORE2-OP, доп. табл. 3: 75 лет, курит, САД 140, ОХС 5,5, ЛПВП 1,3, без диабета
    assert score2_risk(75, "m", True, 140, 5.5, 1.3, region) == pytest.approx(men, abs=0.1)
    assert score2_risk(75, "f", True, 140, 5.5, 1.3, region) == pytest.approx(women, abs=0.1)


def test_esc_categories_depend_on_age_and_order_175_bands():
    assert [esc_category(45, r) for r in (2.4, 2.5, 7.5)] == ["low", "high", "very_high"]
    assert [esc_category(60, r) for r in (4.9, 5, 10)] == ["low", "high", "very_high"]
    assert [esc_category(75, r) for r in (7.4, 7.5, 15)] == ["low", "high", "very_high"]
    assert [band175(r) for r in (3, 7, 14, 25, 35, 52)] == ["< 5 %", "5–10 %", "10–20 %", "20–30 %", "30–40 %", "≥ 40 %"]


FULL = {"form.nurse.risk.smoke": "current", "form.nurse.vitals.sys": 140, "lab.lipid.tc": 5.5, "lab.lipid.tc.days": 30, "lab.lipid.hdl": 1.3, "lab.lipid.hdl.days": 30}


def test_score2_from_visit_facts_uses_the_region_and_says_what_is_missing():
    s = score2(FULL, {"age": 50, "sex": "m"})
    assert s["value"] == pytest.approx(14.0, abs=0.1) and s["category"] == "very_high" and s["band175"] == "10–20 %" and s["model"] == "SCORE2"
    no_hdl = score2({**FULL, "lab.lipid.hdl": None}, {"age": 50, "sex": "m"})
    assert no_hdl["value"] is None and no_hdl["suggest"] == ["lipid"] and facts({**FULL, "lab.lipid.hdl": None}, {"age": 50, "sex": "m"})["score.score2.need_lipid"] == "yes"
    old = score2({**FULL, "lab.lipid.tc.days": 400, "lab.lipid.hdl.days": 400}, {"age": 50, "sex": "m"})
    assert old["value"] is None                                                    # анализ старше года не берётся
    assert score2({**FULL, "lab.chol.tc": 5.5, "lab.chol.tc.days": 10, "lab.lipid.tc": 7.0}, {"age": 50, "sex": "m"})["value"] == pytest.approx(14.0, abs=0.1)  # свежий ОХС


def test_score2_is_not_calculated_where_the_risk_is_already_set_by_a_disease():
    assert score2(FULL, {"age": 35, "sex": "m"})["applicable"] is False
    mi = score2({**FULL, "form.nurse.risk.mi": "yes"}, {"age": 50, "sex": "m"})
    assert mi["applicable"] is False and mi["category"] == "very_high"
    assert score2({**FULL, "ctx.dx": ["I25.1"]}, {"age": 50, "sex": "m"})["category"] == "very_high"
    dm = score2({**FULL, "ctx.dx": ["E11.9"]}, {"age": 50, "sex": "m"})
    assert dm["applicable"] is False and "SCORE2-Diabetes" in dm["reason"]["ru"]
    assert score2({**FULL, "ctx.dx": ["E11.9"]}, {"age": 75, "sex": "m"})["model"] == "SCORE2-OP"   # в 70+ диабет — переменная модели
    assert score2({**FULL, "lab.egfr.gfr": 25}, {"age": 50, "sex": "m"})["category"] == "very_high"


def test_findrisc_full_answers_give_one_number_and_the_order_175_action():
    vals = {"bmi": 31.0, "form.nurse.anthropometry.waist": 104, "form.nurse.risk.act": 60, "form.nurse.risk.veg": "yes",
            "form.nurse.risk.aht": "yes", "scr.cvd.c2": "no", "form.nurse.risk.fdm": "no"}
    f = findrisc(vals, {"age": 58, "sex": "m"})
    assert (f["min"], f["max"]) == (3 + 3 + 4 + 2 + 0 + 2 + 0 + 0, 14) and f["value"] == 14
    assert f["category"]["ru"] == "умеренный" and "12–14" in f["action"]["ru"] and f["missing"] == []


def test_findrisc_unknown_answers_give_a_range_and_no_category_across_bands():
    f = findrisc({"bmi": 31.2, "form.nurse.risk.fdm": "yes"}, {"age": 45, "sex": "f"})
    assert (f["min"], f["max"]) == (8, 24) and f["value"] is None and f["category"] is None
    assert len(f["missing"]) == 5
    assert findrisc({}, {"age": 45, "sex": "f", }) ["min"] == 2
    assert findrisc({"scr.cvd.c2": "dm"}, {"age": 45, "sex": "f"})["applicable"] is False      # диабет уже есть
    assert findrisc({}, {"age": 16, "sex": "f"})["applicable"] is False


# ───────────── CRB-65 ─────────────
from dmd.modules.forms.scores import centor, crb65  # noqa: E402

PNEU = {"ctx.dx_visit": ["J18.9"]}


def test_crb65_counts_confusion_breathing_pressure_and_age():
    v = {**PNEU, "form.doctor.objective.cons": "confused", "form.nurse.vitals.rr": 30, "form.nurse.vitals.sys": 120, "form.nurse.vitals.dia": 60}
    r = crb65(v, {"age": 66, "sex": "m"})
    assert r["value"] == 4 and r["level"] == "danger" and "Срочная госпитализация" in r["action"]["ru"]
    ok = crb65({**PNEU, "form.nurse.triage.cons": "clear", "form.nurse.vitals.rr": 18, "form.nurse.vitals.sys": 125, "form.nurse.vitals.dia": 80}, {"age": 40, "sex": "f"})
    assert ok["value"] == 0 and ok["level"] == "ok" and "на дому" in ok["action"]["ru"]
    mid = crb65({**PNEU, "form.nurse.triage.cons": "clear", "form.nurse.vitals.rr": 18, "form.nurse.vitals.sys": 125, "form.nurse.vitals.dia": 80}, {"age": 70, "sex": "f"})
    assert mid["value"] == 1 and mid["level"] == "warn"


def test_crb65_applies_only_to_adults_with_pneumonia_and_gives_a_range_when_data_are_missing():
    assert crb65({}, {"age": 50, "sex": "m"})["applicable"] is False
    assert crb65(PNEU, {"age": 10, "sex": "m"})["applicable"] is False
    by_findings = crb65({"form.doctor.complaints.cough": "yes", "form.doctor.objective.resp_f": ["crepitation"]}, {"age": 50, "sex": "m"})
    assert by_findings["applicable"] and (by_findings["min"], by_findings["max"]) == (0, 3) and by_findings["value"] is None and len(by_findings["missing"]) == 3
    low_spo2 = crb65({**PNEU, "form.nurse.vitals.spo2": 90}, {"age": 30, "sex": "m"})
    assert low_spo2["level"] == "danger" and "92" in low_spo2["extra"]["ru"]
    assert facts({**PNEU, "form.nurse.vitals.rr": 32}, {"age": 70, "sex": "m"})["score.crb65.min"] == 2


# ───────────── Centor / McIsaac ─────────────
THROAT = {"form.doctor.complaints.throat": "yes"}


def test_centor_mcisaac_with_age_correction():
    full = {**THROAT, "form.doctor.complaints.cough": "no", "form.nurse.vitals.temp": 38.5, "form.doctor.objective.lymph": "path",
            "form.doctor.objective.lymph_f": ["cervical", "tender"], "form.doctor.objective.ent": "path", "form.doctor.objective.ent_f": ["tonsil_plaque"]}
    assert centor(full, {"age": 10, "sex": "f"})["value"] == 5
    assert centor(full, {"age": 30, "sex": "f"})["value"] == 4
    r = centor(full, {"age": 50, "sex": "f"})
    assert r["value"] == 3 and "только при положительном" in r["action"]["ru"]
    viral = {**THROAT, "form.doctor.complaints.cough": "yes", "form.doctor.complaints.fever": "no", "form.doctor.objective.lymph": "norm", "form.doctor.objective.ent": "norm"}
    v = centor(viral, {"age": 50, "sex": "m"})
    assert v["value"] == -1 and v["level"] == "ok" and "не нужны" in v["action"]["ru"]


def test_centor_applies_to_sore_throat_from_3_years_and_ranges_over_unknown_findings():
    assert centor({}, {"age": 30, "sex": "m"})["applicable"] is False
    assert centor(THROAT, {"age": 2, "sex": "m"})["applicable"] is False
    assert centor({"ctx.dx_visit": ["J03.9"]}, {"age": 30, "sex": "m"})["applicable"] is True
    r = centor(THROAT, {"age": 30, "sex": "m"})
    assert (r["min"], r["max"]) == (0, 4) and r["value"] is None and r["category"] is None
    untender = centor({**THROAT, "form.doctor.objective.lymph": "path", "form.doctor.objective.lymph_f": ["cervical"]}, {"age": 30, "sex": "m"})
    assert any(i["note"] for i in untender["items"])                                     # болезненность не отмечена — предупреждение
    f = facts({**THROAT, "form.doctor.complaints.cough": "yes", "form.doctor.complaints.fever": "no", "form.doctor.objective.lymph": "norm",
               "form.doctor.objective.ent": "norm"}, {"age": 50, "sex": "m"})
    assert f["score.centor"] == -1 and f["score.centor.max"] == -1
