"""Коррекция доз по СКФ: полосы справочника, суточный максимум, выбор допустимой схемы для предложения."""
from dmd.modules.visits import renal

METF = {"code": "metf", "doses": ["500 mg", "850 mg", "1000 mg"], "freq_per_day": 2, "renal": [
    {"lt": 30, "action": "avoid", "text": {"ru": "нет", "uz": "yoʻq"}},
    {"lt": 45, "gte": 30, "action": "adjust", "max_daily_mg": 1000, "text": {"ru": "≤ 1000 мг/сут", "uz": "≤ 1000 mg"}},
    {"lt": 60, "gte": 45, "action": "caution", "text": {"ru": "контроль", "uz": "nazorat"}}]}
AMOXC = {"code": "amoxc", "doses": ["500/125 mg", "875/125 mg"], "renal": [{"lt": 30, "action": "adjust", "doses": ["500/125 mg"], "max_freq": 2, "text": {"ru": "500/125", "uz": "500/125"}}]}
ADULT = {"age": 60, "sex": "m"}
OLD = {"age": 70, "sex": "m"}
gfr = lambda g, days=10: {"lab.egfr.gfr": g, "lab.egfr.gfr.days": days}


def test_dose_parsing():
    assert [renal.mg(x) for x in ("500 mg", "875/125 mg", "2,5 mg", "25 mcg", "100 mcg/dosi", "x")] == [500, 875, 2.5, 0.025, 0.1, None]


def test_the_strictest_matching_band_wins():
    assert renal.band(METF, 25)["action"] == "avoid" and renal.band(METF, 30)["action"] == "adjust"
    assert renal.band(METF, 50)["action"] == "caution" and renal.band(METF, 60) is None


def test_suggestions_are_fitted_to_the_daily_maximum_keeping_the_frequency_first():
    assert renal.adjust(METF, gfr(38), ADULT, "1000 mg", 2) == ("500 mg", 2)                   # 1000 × 2 → 500 × 2 = 1000
    assert renal.adjust(METF, gfr(70), ADULT, "1000 mg", 2) == ("1000 mg", 2)                  # почки в норме — без изменений
    assert renal.adjust(AMOXC, gfr(20), ADULT, "875/125 mg", 2) == ("500/125 mg", 2)
    c = renal.checks(METF, gfr(38), ADULT, "500 mg", 2, adjusted_from=("1000 mg", 2))
    assert c[0]["adjusted"] and "1000 mg × 2 → 500 mg × 2" in c[0]["text"]["ru"]


def test_checks_for_each_band_and_for_missing_or_old_egfr():
    assert renal.checks(METF, gfr(25), ADULT, "500 mg", 2)[0]["level"] == "danger"
    over = renal.checks(METF, gfr(38), ADULT, "850 mg", 2)[0]
    assert over["level"] == "danger" and "Допустимо: 500 mg × 2" in over["text"]["ru"]
    assert renal.checks(METF, gfr(50), ADULT, "1000 mg", 2)[0]["level"] == "warn"
    assert renal.checks(METF, {}, OLD, "500 mg", 2)[0]["level"] == "info"
    assert renal.checks(METF, {"ctx.dx": ["E11.9"]}, ADULT, "500 mg", 2)[0]["level"] == "info"       # диабет — группа риска
    assert renal.checks(METF, {}, ADULT, "500 mg", 2) == []                                         # 60 лет без факторов — без напоминания
    assert renal.checks(METF, gfr(25, days=400), OLD, "500 mg", 2)[0]["level"] == "info"            # анализ старше года не берётся
    assert renal.checks(METF, gfr(25), {"age": 10, "sex": "m"}, "500 mg", 2) == []                  # дети — СКФ по CKD-EPI не считается
    assert renal.checks({"doses": ["5 mg"]}, gfr(20), ADULT, "5 mg", 1) == []                       # у препарата нет полос
