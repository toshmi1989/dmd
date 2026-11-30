"""Эталонный сценарий Прототипа `dmed/tests/care.js`: правки клиницистов — антропометрия по сроку, норма первой, факторы риска
раз в год, прогноз и обучение, опросники, блок «Обратите внимание», диагноз по полу, план, рецепт, физикальное обследование, запись.

Строки реестра: 5–11, 13, 14, 17, 19–33, 35, 36.
"""
import pytest
from _acc import *  # noqa: F401,F403
from _acc import _clock_at_t0, clinic, fresh_db  # noqa: F401

pytestmark = pytest.mark.real_descriptions

SCREEN_ONLY = [
    ("care.29", 27, "«Да, уточнить» раскрывает меню уточнений — состояние экрана (сама функция уточнений — care.28)"),
    ("care.30", 27, "«Нет, оставить так»: одна строка, меню закрыты — состояние экрана"),
    ("care.53", 10, "опросники: один открыт, остальные свёрнуты и ждут — состояние экрана"),
    ("care.58", 23, "редкие статусы осмотра спрятаны под «⋯» — вёрстка (сами варианты в форме есть)"),
    ("care.64", 19, "жалобы: новая раскрыта, прежние свёрнуты в строку — состояние экрана"),
    ("care.65", 19, "свёрнутая жалоба раскрывается нажатием"),
    ("care.70", 29, "у группы исследований значок 💡 и число предложений — отрисовка по тем же данным, что в care.71"),
]
OUT_OF_SCOPE = [("care.83", "служебная: нет ошибок страницы")]


# ───────────── 1. Антропометрия по сроку возраста (строка 6) ─────────────

@pytest.fixture(scope="module")
def measured_2_months_ago(clinic):
    """Женщина 30 лет, рост 163, вес 58, талия 72 измерены 2 месяца назад; сегодня новый визит у медсестры."""
    p = new_patient(clinic, "f", 30)
    _, _, done = past_visit(clinic, p, 2, {"form.nurse.anthropometry": {"height": 163, "weight": 58, "waist": 72}, "form.nurse.vitals": {"sys": 118, "dia": 76, "hr": 70}})
    vid = booked(clinic, p)
    return p, vid, clinic["nurse"].get(f"/api/visits/{vid}/card"), done["signed_at"]


def test_care_01_adult_measured_2_months_ago_no_new_data_needed(clinic, measured_2_months_ago):
    """care.01 · строка 6 · PASS «adult measured 2 months ago: «вносить новые данные не нужно до …», with the date of the measurement»."""
    p, vid, card, signed_at = measured_2_months_ago
    a = forms_of(card)["form.nurse.anthropometry"]
    assert a["state"] == "carried" and a["carried_from"][:10] == signed_at[:10] == "2026-09-28"
    assert "anthropometry" not in [s["step"] for s in card["todo"]]              # вносить заново не требуется


def test_care_02_values_came_by_themselves(clinic, measured_2_months_ago):
    """care.02 · строка 6 · PASS «the values came by themselves (height, weight, waist)» (163, 58, 72)."""
    a = forms_of(measured_2_months_ago[2])["form.nurse.anthropometry"]
    assert a["answers"] == {"height": 163, "weight": 58, "waist": 72}


def test_care_03_anthropometry_is_carried_the_bp_is_measured_every_visit(clinic, measured_2_months_ago):
    """care.03 · строка 6 · PASS «the anthropometry is locked, the BP is measured every visit»."""
    st = steps(measured_2_months_ago[2])
    assert st["anthropometry"]["complete"] and st["anthropometry"]["forms"][0]["state"] == "carried"
    assert st["vitals"]["complete"] is False and st["vitals"]["forms"][0]["state"] == "empty" and st["vitals"]["forms"][0]["answers"] == {}


@missing(F_PERIOD_SAID, "карточка отдаёт дату прошлого измерения (carried_from), но не период и не дату, до которой оно действует")
def test_care_04_the_period_is_said(clinic, measured_2_months_ago):
    """care.04 · строка 6 · PASS «the period is said (from 5 years — once a year)» («раз в год», «не нужно до …»).

    Решение: ТЗ, Б.1, строка 6 — ежегодно с 7 лет (а не с 5); для взрослого срок тот же, год.
    """
    a = forms_of(measured_2_months_ago[2])["form.nurse.anthropometry"]
    assert a["period_months"] == 12 and a["valid_until"][:10] == "2027-09-28"


def test_care_05_measure_again(clinic, measured_2_months_ago):
    """care.05 · строка 6 · PASS «Измерить заново» clears the fields and unlocks them»."""
    p, vid, card, _ = measured_2_months_ago
    out = clinic["nurse"].put(f"/api/visits/{vid}/forms/form.nurse.anthropometry", answers={"height": 163, "weight": 60}, finish=True)
    assert out["state"] == "done" and out["run"]["calc"]["bmi"] == 22.6
    a = forms_of(clinic["nurse"].get(f"/api/visits/{vid}/card"))["form.nurse.anthropometry"]
    assert a["state"] == "done" and a["carried_from"] is None and a["answers"] == {"height": 163, "weight": 60}       # талия не перенеслась: измерено заново


def _period(schedule, months):
    return next(i["period_months"] for i in schedule["items"] if i["age_months_from"] <= months < i.get("age_months_to", 10 ** 6))


def test_care_06_periods_by_age(clinic):
    """care.06 · строка 6 · PASS «the periods of the paper card: to 1 year monthly, to 3 years every 3 months, to 5 years every 6 months, then yearly» (0,5 г. — 1; 2 г. — 3; 4 г. — 6; 5 лет — 12; 10 лет — 12).

    Решение: ТЗ, Б.1, строка 6 — до 1 г. ежемесячно, 1–3 г. ежеквартально, 3–7 лет раз в 6 месяцев, с 7 лет ежегодно; код Прототипа
    «в этой части эталоном не служит». Пятилетнему — раз в 6 месяцев, а не раз в год.
    """
    sch = describe(clinic["nurse"], "dict.anthropometry.schedule")
    assert [_period(sch, m) for m in (6, 24, 48, 60, 120)] == [1, 3, 6, 6, 12]
    assert [_period(sch, m) for m in (11, 12, 35, 36, 83, 84)] == [1, 3, 3, 6, 6, 12]
    # Поведение на границе, где Платформа и Прототип расходятся: ребёнку 5 лет измерение 7-месячной давности уже не подставляется.
    kid = new_patient(clinic, "m", 5)
    past_visit(clinic, kid, 7, {"form.nurse.anthropometry": {"height": 108, "weight": 18}})
    assert forms_of(clinic["nurse"].get(f"/api/visits/{booked(clinic, kid)}/card"))["form.nurse.anthropometry"]["state"] == "empty"
    kid2 = new_patient(clinic, "m", 5)
    past_visit(clinic, kid2, 5, {"form.nurse.anthropometry": {"height": 108, "weight": 18}})
    assert forms_of(clinic["nurse"].get(f"/api/visits/{booked(clinic, kid2)}/card"))["form.nurse.anthropometry"]["state"] == "carried"


def test_care_07_newborn_of_10_days(clinic):
    """care.07 · строка 6 · PASS «a newborn of 10 days: the next measurement in 15 days (at birth, at 15 and at 30 days)».

    Решение: ТЗ, Б.1, строка 6 — до 1 года ежемесячно; правило Прототипа «каждые 15 дней в первый месяц» названо в ТЗ не эталоном.
    """
    sch = describe(clinic["nurse"], "dict.anthropometry.schedule")
    assert _period(sch, 0) == 1 and min(i["period_months"] for i in sch["items"]) == 1
    baby = new_patient(clinic, "f", birth=born(0, 0, 10))
    assert baby["age_months"] == 0
    assert steps(clinic["nurse"].get(f"/api/visits/{booked(clinic, baby)}/card"))["anthropometry"]["forms"][0]["state"] == "empty"


def test_care_08_measured_14_months_ago_the_period_is_over(clinic):
    """care.08 · строка 6 · PASS «measured 14 months ago: the period is over, «срок прошёл, измерьте»»."""
    p = new_patient(clinic, "f", 30)
    past_visit(clinic, p, 14, {"form.nurse.anthropometry": {"height": 163, "weight": 58}})
    vid = booked(clinic, p)
    card = clinic["nurse"].get(f"/api/visits/{vid}/card")
    a = forms_of(card)["form.nurse.anthropometry"]
    assert a["state"] == "empty" and a["answers"] == {} and a["carried_from"] is None
    assert "anthropometry" in [s["step"] for s in card["todo"]]


def test_care_09_child_of_2_measured_4_months_ago_is_due(clinic):
    """care.09 · строка 6 · PASS «a child of 2 measured 4 months ago: due (quarterly)»."""
    kid = new_patient(clinic, "m", 2)
    past_visit(clinic, kid, 4, {"form.nurse.anthropometry": {"height": 85, "weight": 12}})
    a = forms_of(clinic["nurse"].get(f"/api/visits/{booked(clinic, kid)}/card"))["form.nurse.anthropometry"]
    assert a["state"] == "empty"
    kid2 = new_patient(clinic, "m", 2)
    past_visit(clinic, kid2, 2, {"form.nurse.anthropometry": {"height": 85, "weight": 12}})
    assert forms_of(clinic["nurse"].get(f"/api/visits/{booked(clinic, kid2)}/card"))["form.nurse.anthropometry"]["state"] == "carried"


# ───────────── 2. Норма первой (строка 7) ─────────────

def test_care_10_normal_answers_come_first(clinic):
    """care.10 · строка 7 · PASS «the normal answers come first (salt, heredity, pain, red flags, the questionnaires)» (Нет, Нет, Нет, no, no, no)."""
    risk, tri = (fields_of({"form": describe(clinic["nurse"], c)}) for c in ("form.nurse.risk", "form.nurse.triage"))
    first = lambda f: (f["options"][0]["code"], ru(f["options"][0]["label"]))
    assert first(risk["salt"]) == first(risk["fcvd"]) == first(tri["pain"]) == ("no", "Нет")
    assert risk["salt"]["normal"] == risk["fcvd"]["normal"] == "no"
    assert all(first(f) == ("no", "Нет") and f["normal"] == "no" for c, f in tri.items() if c.startswith("rf_"))
    assert fields_of({"form": describe(clinic["nurse"], "scr.angina")})["a1"]["normal"] == "no"
    c1 = fields_of({"form": describe(clinic["nurse"], "scr.cvd")})["c1"]
    assert first(c1) == ("no", "Нет") and c1["normal"] == "no"


def test_care_11_where_yes_is_the_norm_it_stays_first(clinic):
    """care.11 · строка 7 · PASS «where «yes» is the norm it stays first (vegetables; the child asks questions)»."""
    veg = fields_of({"form": describe(clinic["nurse"], "form.nurse.risk")})["veg"]
    assert (veg["options"][0]["code"], ru(veg["options"][0]["label"])) == ("yes", "Да")
    d1 = fields_of({"form": describe(clinic["nurse"], "scr.speech3")})["d1"]
    assert d1["normal"] == "yes" and ru(d1["label"]) == "Задаёт вопросы."


# ───────────── 3. Факторы риска раз в год (строка 8) ─────────────

def test_care_12_risk_factors_asked_3_months_ago_come_back(clinic):
    """care.12 · строка 8 · PASS «risk factors asked 3 months ago: the answers come back, «раздел опрашивается раз в год»»."""
    p = new_patient(clinic, "f", 30)
    past_visit(clinic, p, 3, {"form.nurse.risk": {"smoke": "never", "alco": "none", "act": 200, "salt": "no", "fdm": "yes"}})
    r = forms_of(clinic["nurse"].get(f"/api/visits/{booked(clinic, p)}/card"))["form.nurse.risk"]
    assert r["state"] == "carried" and r["carried_from"][:10] == "2026-08-29"
    assert r["answers"]["fdm"] == "yes" and r["answers"]["act"] == 200 and r["answers"]["smoke"] == "never"
    assert r["form"]["applies"]["period_months"] == 12                    # «раз в год»
    older = new_patient(clinic, "f", 30)
    past_visit(clinic, older, 13, {"form.nurse.risk": {"smoke": "never", "fdm": "yes"}})
    assert forms_of(clinic["nurse"].get(f"/api/visits/{booked(clinic, older)}/card"))["form.nurse.risk"]["state"] == "empty"


def test_care_13_education_is_not_in_the_risk_card(clinic):
    """care.13 · строка 14 · PASS «the education is not in the risk card any more (it is at the end)»."""
    p = new_patient(clinic)
    card = clinic["nurse"].get(f"/api/visits/{booked(clinic, p)}/card")
    risk = forms_of(card)["form.nurse.risk"]["form"]
    assert not [f["code"] for f in risk["fields"] if "обучен" in ru(f["label"]).lower()]
    codes = [s["code"] for s in card["steps"]]
    assert codes.index("education") > codes.index("screening") > codes.index("risk") and codes[-2:] == ["education", "routing"]


# ───────────── 5. Прогноз и обучение (строки 13, 14) ─────────────

@pytest.fixture(scope="module")
def obese_with_heredity(clinic):
    """Сценарий Прототипа: рост 163, вес 82 (ИМТ 30,9), наследственность по диабету."""
    p = new_patient(clinic, "f", 30)
    vid = booked(clinic, p)
    nurse_fill(clinic, vid, {"form.nurse.anthropometry": {"height": 163, "weight": 82}, "form.nurse.risk": {"smoke": "never", "alco": "none", "act": 200, "salt": "no", "fdm": "yes"}})
    return p, vid


@missing(F_GROUNDS, "текст прогноза и общее пояснение правила есть («ИМТ ≥ 25 и хотя бы одно: …»); сработавших оснований со значениями («ИМТ 30,9») нет")
def test_care_14_prognosis_with_the_grounds(clinic, obese_with_heredity):
    """care.14 · строка 13 · PASS «the prognosis: BMI 30,9 + heredity of diabetes → «Повышен риск сахарного диабета 2 типа», with the grounds: …ИМТ 30,9 … наследственность по диабету»."""
    import json
    adv = clinic["nurse"].get(f"/api/visits/{obese_with_heredity[1]}/advice")
    w = [x for x in adv["warnings"] if x["source"] == "rule.progn.dm2"]
    assert [ru(x["text"]) for x in w] == ["Повышен риск сахарного диабета 2 типа"]
    said = json.dumps(w[0], ensure_ascii=False)
    assert "наследственность по диабету" in said and ("ИМТ 30,9" in said or "ИМТ 30.9" in said)


def test_care_15_topics_are_suggested_by_the_problems_with_the_reason(clinic, obese_with_heredity):
    """care.15 · строка 14 · PASS «the topics are suggested by the problems (weight loss, glucose control), with the reason» («Снижение массы тела», «Контроль глюкозы»)."""
    s = sugg(clinic["nurse"], obese_with_heredity[1])
    assert ru(s[("education", "wt")]["title"]) == "Снижение массы тела" and ru(s[("education", "glu")]["title"]) == "Контроль глюкозы"
    for code in ("wt", "glu"):
        r = s[("education", code)]["reasons"][0]
        assert r["kind"] == "rule" and r["source"] == "rule.progn.dm2" and "наследственность по диабету" in ru(r["text"])


def test_care_16_mark_all_the_suggested(clinic, obese_with_heredity):
    """care.16 · строка 14 · PASS «Отметить все предложенные» (в обучении — «Снижение массы тела» и не меньше трёх тем)."""
    p, vid = obese_with_heredity
    topics = [s for s in clinic["nurse"].get(f"/api/visits/{vid}/suggestions") if s["kind"] == "education"]
    saved = clinic["nurse"].put(f"/api/visits/{vid}/orders", items=[{"kind": "education", "code": s["code"]} for s in topics], education=True)
    assert "wt" in {o["code"] for o in saved} and len(saved) >= 3 and all(o["kind"] == "education" and o["reason"] for o in saved)
    assert {o["code"] for o in clinic["nurse"].get(f"/api/visits/{vid}/card")["orders"]} == {s["code"] for s in topics}


def test_care_17_prognosis_suggests_its_tests_in_the_plan(clinic, obese_with_heredity):
    """care.17 · строка 13 · PASS «the prognosis suggests its tests in the plan (HbA1c …)» (причина — «прогноз»)."""
    s = sugg(clinic["nurse"], obese_with_heredity[1])
    assert ru(s[("lab", "hba1c")]["title"]) == "Гликированный гемоглобин (HbA1c)"
    assert [r["source"] for r in s[("lab", "hba1c")]["reasons"]] == ["rule.progn.dm2"]
    assert {("lab", "glu"), ("lab", "glupp")} <= set(s)


# ───────────── 4, 6, 8, 11. Опросники (строки 9–11) ─────────────

def test_care_18_man_of_56_the_prostate_questionnaire(clinic):
    """care.18 · строка 9 · PASS «a man of 56: the prostate questionnaire» (ang,cvd,onc,prs).

    Решение: приказ МЗ № 175, прил. 6, п. 29 — онкогематология только детям 3–18 лет; мужчине 56 лет — стенокардия, ССЗ, простата.
    """
    p = new_patient(clinic, "m", 56)
    st = steps(clinic["nurse"].get(f"/api/visits/{booked(clinic, p)}/card"))["screening"]
    assert [f["code"] for f in st["forms"]] == ["scr.angina", "scr.cvd", "scr.prostate"]


def test_care_19_pregnancies_and_births_are_numbers(clinic):
    """care.19 · строка 9 · PASS «the question texts are marked (.scrqq); the pregnancies and the births are numbers (0–4 or typed)»."""
    f = fields_of({"form": describe(clinic["nurse"], "scr.gyn")})
    assert (f["g4n"]["type"], f["g4n"]["min"], f["g4n"]["required"]) == ("number", 0, True) and ru(f["g4n"]["label"]).startswith("Беременностей всего")
    assert (f["g5n"]["type"], f["g5n"]["min"], ru(f["g5n"]["label"])) == ("number", 0, "Родов")


def test_care_20_the_numbers_are_kept(clinic):
    """care.20 · строка 9 · PASS «the numbers are kept» (беременностей 2, родов 7)."""
    p = new_patient(clinic, "f", 30)
    vid = booked(clinic, p)
    clinic["nurse"].put(f"/api/visits/{vid}/forms/scr.gyn", answers={"g4n": 2, "g5n": 7})
    assert forms_of(clinic["nurse"].get(f"/api/visits/{vid}/card"))["scr.gyn"]["answers"] == {"g4n": 2, "g5n": 7}
    assert clinic["nurse"].put(f"/api/visits/{vid}/forms/scr.gyn", 400, answers={"g4n": "два"})["details"]["fields"] == ["g4n"]


@missing(F_LAB_AUTO, "результатов лаборатории в Платформе нет (строки 39–43); у поля g_dt источник записан только подсказкой")
def test_care_21_date_of_the_cervical_smear_comes_from_the_laboratory(clinic):
    """care.21 · строка 11 · PASS «the date of the cervical smear comes from the laboratory by itself» (2025-03-01, «Автоматически»)."""
    p = new_patient(clinic, "f", 30)
    clinic["reg"].post(f"/api/patients/{p['id']}/results", 201, kind="lab", code="lc_cyto", collected="2025-03-01", done="2025-03-04")
    item = forms_of(clinic["nurse"].get(f"/api/visits/{booked(clinic, p)}/card"))["scr.gyn"]
    assert item["answers"]["g_dt"] == "2025-03-01" and item["auto"]["g_dt"] == {"lab": "lc_cyto"}


# ───────────── 7. Врач открывает карточку медсестры (строка 17) ─────────────

@missing(F_ATT_ALLERGY, "АД 145/90 в блоке есть; аллергия лежит только в шапке пациента (visit.patient.allergies)")
def test_care_22_doctor_sees_what_is_out_of_the_norm(clinic):
    """care.22 · строка 17 · PASS «doctor: the card of the nurse opens with what is out of the norm (BP 145/90, the allergy …)» («Обратите внимание», «145», «Аллергия»)."""
    p = new_patient(clinic, "f", 58, allergies=["Пенициллин"])
    p, vid = to_doctor(clinic, p, {"form.nurse.vitals": {"sys": 145, "dia": 90, "hr": 82}, "form.nurse.anthropometry": {"height": 165, "weight": 78}})
    card = clinic["doctor"].get(f"/api/visits/{vid}/card")
    assert ru(steps(card)["attention"]["title"]).startswith("Обратите внимание")
    att = {(a["form"], a["field"]): a for a in card["attention"]}
    assert att[("form.nurse.vitals", "sys")]["value"] == 145 and att[("form.nurse.vitals", "dia")]["value"] == 90
    assert ("form.nurse.vitals", "hr") not in att                                           # пульс 82 — в норме, в блок не попал
    assert any("ллерги" in ru(a["label"]) and "Пенициллин" in str(a["value"]) for a in card["attention"])


def test_care_23_every_line_opens_its_card(clinic):
    """care.23 · строка 17 · PASS «every line opens its card for a correction».

    На сервере: каждая строка блока называет форму и поле, из которых она взята, — по ним клиент открывает карточку.
    """
    p, vid = to_doctor(clinic, given={"form.nurse.vitals": {"sys": 145, "dia": 90, "hr": 82}, "form.nurse.risk": {"fdm": "yes"}})
    card = clinic["doctor"].get(f"/api/visits/{vid}/card")
    known = forms_of(card)
    assert {(a["form"], a["field"]) for a in card["attention"]} >= {("form.nurse.vitals", "sys"), ("form.nurse.vitals", "dia"), ("form.nurse.risk", "fdm")}
    assert all(a["form"] in known and (a["field"] is None or a["field"] in fields_of(known[a["form"]]) or a["field"] == "bmi") for a in card["attention"])


# ───────────── 9, 12. Диагноз (строки 26–28) ─────────────

def _hits(c, vid, q):
    return [(x["code"], x["allowed"], x["only_sex"]) for x in c["doctor"].get(f"/api/visits/{vid}/dx/search?q={q}")]


def test_care_24_woman_pregnancy_o21_is_offered(clinic):
    """care.24 · строка 26 · PASS «a woman: pregnancy O21 is offered»."""
    p, vid = to_doctor(clinic, sex="f", age=30)
    hits = _hits(clinic, vid, "O21")
    assert hits and all(allowed and only is None for _, allowed, only in hits)
    assert clinic["doctor"].post(f"/api/visits/{vid}/dx", 201, code="O21")["code"] == "O21"


def test_care_25_woman_prostatitis_n41_is_grey(clinic):
    """care.25 · строка 26 · PASS «a woman: prostatitis N41 is grey, «не для пациентки»»."""
    p, vid = to_doctor(clinic, sex="f", age=30)
    hits = _hits(clinic, vid, "N41")
    assert hits and all(not allowed and only == "m" for _, allowed, only in hits)        # найден, но недоступен, и названа причина: только для мужчин
    err = clinic["doctor"].post(f"/api/visits/{vid}/dx", 400, code="N41")
    assert err["code"] == "visits.dx_wrong_sex" and err["details"]["only_sex"] == "m"


def test_care_26_man_pregnancy_o21_is_grey(clinic):
    """care.26 · строка 26 · PASS «a man: pregnancy O21 is grey, «не для пациента (мужчина)»»."""
    p, vid = to_doctor(clinic, sex="m", age=30)
    hits = _hits(clinic, vid, "O21")
    assert hits and all(not allowed and only == "f" for _, allowed, only in hits)
    assert clinic["doctor"].post(f"/api/visits/{vid}/dx", 400, code="O21")["code"] == "visits.dx_wrong_sex"


def test_care_27_man_n41_is_active(clinic):
    """care.27 · строка 26 · PASS «a man: N41 is active»."""
    p, vid = to_doctor(clinic, sex="m", age=30)
    assert ("N41", True, None) in _hits(clinic, vid, "N41")
    assert clinic["doctor"].post(f"/api/visits/{vid}/dx", 201, code="N41")["code"] == "N41"


@missing(F_DX_REFINE, "групп уточнений диагноза (стадия, вид, течение — MODS Прототипа) в описаниях нет (журнал переноса, разд. 6)")
def test_care_28_chosen_diagnosis_asks_whether_to_refine(clinic):
    """care.28 · строка 27 · PASS «a chosen diagnosis does not open the menus of the stage: it asks «Уточнить …?»» (I11)."""
    p, vid = to_doctor(clinic)
    d = clinic["doctor"].post(f"/api/visits/{vid}/dx", 201, code="I11")
    assert d["refine"]["asked"] is False and d["refine"]["groups"]              # уточнения есть, но не раскрыты: сначала вопрос


def test_care_31_findings_to_consider_at_the_diagnosis(clinic):
    """care.31 · строка 28 · PASS «the left panel lists the findings to consider (the measurements …)» («Патологические моменты», «АД», «Измерения»).

    На сервере: к моменту диагноза карточка отдаёт все находки вне нормы — и измерения медсестры, и находки осмотра врача.
    """
    p, vid = to_doctor(clinic, given={"form.nurse.vitals": {"sys": 145, "dia": 90, "hr": 82}})
    doctor_fill(clinic, vid, {"form.doctor.objective": {"resp": "path", "resp_f": ["wet_rales"]}})
    att = clinic["doctor"].get(f"/api/visits/{vid}/card")["attention"]
    found = {(a["form"], a["field"]) for a in att}
    assert {("form.nurse.vitals", "sys"), ("form.nurse.vitals", "dia"), ("form.doctor.objective", "resp")} <= found
    assert [ru(a["label"]) for a in att if a["field"] == "sys"] == ["САД"]


# ───────────── 10, 14. План: жалобы, глюкоза (строки 29, 30) ─────────────

def test_care_32_investigations_say_by_which_complaints_they_are_suggested(clinic):
    """care.32 · строка 29 · PASS «the investigations say by which complaints they are suggested (жажда → HbA1c; боль в суставах → СРБ)» («по жалобам: жажда», «по жалобам: боль в суставах»)."""
    p, vid = to_doctor(clinic)
    clinic["doctor"].put(f"/api/visits/{vid}/forms/form.doctor.complaints", answers={"thirst": "yes", "joint": "yes"}, finish=True)
    s = sugg(clinic["doctor"], vid)
    assert "по жалобам: жажда" in reasons(s[("lab", "hba1c")]) and "по жалобам: боль в суставах" in reasons(s[("lab", "crp")])
    assert ru(s[("lab", "crp")]["title"]) == "С-реактивный белок"


def test_care_33_no_urine_albumin_creatinine_glucose_2h_next_to_fasting(clinic):
    """care.33 · строка 30 · PASS «no albumin/creatinine of urine anywhere; the glucose 2 h after a meal is next to the fasting one»."""
    p, vid = to_doctor(clinic)
    cat = {(x["kind"], x["code"]) for x in clinic["doctor"].get(f"/api/visits/{vid}/catalog")}
    assert not {code for _, code in cat if code in ("uacr", "pkg", "biochem")} and {("lab", "glu"), ("lab", "glupp")} <= cat
    clinic["doctor"].put(f"/api/visits/{vid}/forms/form.doctor.complaints", answers={"thirst": "yes"}, finish=True)
    s = sugg(clinic["doctor"], vid)
    assert ("lab", "glu") in s and ("lab", "glupp") in s and not [k for k in s if k[1] == "uacr"]
    orders = [i["code"] for i in describe(clinic["doctor"], "dict.orders")["items"]]
    assert "uacr" not in orders


def test_care_34_glucose_2_hours_after_a_meal_is_in_the_plan(clinic):
    """care.34 · строка 30 · PASS «Глюкоза крови через 2 часа после еды» is in the plan»."""
    p, vid = to_doctor(clinic)
    saved = clinic["doctor"].put(f"/api/visits/{vid}/orders", items=[{"kind": "lab", "code": "glu"}, {"kind": "lab", "code": "glupp"}])
    assert sorted(ru(o["title"]) for o in saved) == ["Глюкоза крови натощак", "Глюкоза крови через 2 часа после еды"]


# ───────────── 15, 17. Запись к специалисту, советы, повторный осмотр (строки 31, 33) ─────────────

def _with_referral(c):
    p, vid = to_doctor(c)
    c["doctor"].put(f"/api/visits/{vid}/orders", items=[{"kind": "referral", "code": "card"}])
    return p, vid


@missing(F_SPEC_BOOK, "расписание специалистов не переносилось (журнал переноса, разд. 6: SPECDOC — вымышленные данные)")
def test_care_35_referral_offers_the_booking_at_once(clinic):
    """care.35 · строка 31 · PASS «a referral offers the booking at once: the cardiologists, their rooms, the free times» (два кардиолога, «каб. 301»)."""
    p, vid = _with_referral(clinic)
    slots = clinic["doctor"].get(f"/api/visits/{vid}/referrals/card/slots")
    assert len({s["doctor"]["id"] for s in slots}) >= 1 and all(s["room"] and s["date"] and s["time"] for s in slots)


@missing(F_SPEC_BOOK)
def test_care_36_booked(clinic):
    """care.36 · строка 31 · PASS «booked: {doc, d, t}» («Записан»)."""
    p, vid = _with_referral(clinic)
    s = clinic["doctor"].get(f"/api/visits/{vid}/referrals/card/slots")[0]
    b = clinic["doctor"].post(f"/api/visits/{vid}/referrals/card/book", 201, slot=s["id"])
    assert b["doctor"] and b["date"] and b["time"]


@missing(F_ADVICE, "раздела «Советы и режим» в плане Платформы нет вовсе — проверять «скрыт при направлении» не на чем")
def test_care_37_with_a_referral_there_is_no_advice_card(clinic):
    """care.37 · строка 33 · PASS «with a referral the card «Маслаҳат ва режим» is not shown (the specialist gives it)»."""
    p, vid = to_doctor(clinic)
    assert "advice" in clinic["doctor"].get(f"/api/visits/{vid}/card")["plan"]["sections"]              # без направления раздел есть
    clinic["doctor"].put(f"/api/visits/{vid}/orders", items=[{"kind": "referral", "code": "card"}])
    assert "advice" not in clinic["doctor"].get(f"/api/visits/{vid}/card")["plan"]["sections"]          # с направлением — нет


@missing(F_FOLLOWUP)
def test_care_38_return_visit_by_the_appointment_of_the_specialist(clinic):
    """care.38 · строка 33 · PASS «the return visit «по назначению специалиста» is offered»."""
    p, vid = _with_referral(clinic)
    s = sugg(clinic["doctor"], vid)
    assert "по назначению специалиста" in ru(s[("followup", "spec")]["title"])


# ───────────── 16. Лекарства по МНН (строка 32) ─────────────

def test_care_39_medicine_is_the_inn_in_latin_no_trade_name(clinic):
    """care.39 · строка 32 · PASS «a medicine: the INN in Latin, no trade name» (Enalaprilum).

    На сервере: справочник лекарств — по МНН, латинское и русское название; торговых названий в нём нет.
    """
    inn = describe(clinic["doctor"], "dict.inn")
    enal = next(i for i in inn["items"] if i["code"] == "enal")
    assert enal["latin"] == "Enalaprilum" and ru(enal["title"]) == "эналаприл" and enal["doses"] == ["5 mg", "10 mg", "20 mg"]
    assert all(set(i) <= {"code", "title", "latin", "form", "doses", "freq_per_day", "days", "genitive", "note"} for i in inn["items"])
    assert not [i for i in inn["items"] if "нурофен" in str(i).lower() or "trade" in i]


def test_care_40_inn_dosage_times_a_day_days(clinic):
    """care.40 · строка 32 · PASS «the INN → the dosage → times a day → days: 20 mg, 1 раз в день, 30 дней»."""
    p, vid = to_doctor(clinic)
    cat = clinic["doctor"].get(f"/api/visits/{vid}/rx/catalog")
    enal = next(i for i in cat["items"] if i["code"] == "enal")
    assert enal["doses"] == ["5 mg", "10 mg", "20 mg"] and 1 in cat["freq_options"] and 30 in cat["days_options"]      # выбор: доза → раз в день → дни
    saved = clinic["doctor"].put(f"/api/visits/{vid}/rx", items=[{"code": "enal", "dose": "20 mg", "freq": 1, "days": 30}])
    assert [(r["code"], r["dose"], r["freq"], r["days"]) for r in saved] == [("enal", "20 mg", 1, 30)]
    assert ru(saved[0]["signa"]).startswith("По 1 табл. 1 раз в день")
    assert clinic["doctor"].put(f"/api/visits/{vid}/rx", 400, items=[{"code": "enal", "dose": "40 mg"}])["code"] == "visits.rx_bad_dose"
    assert [r["code"] for r in clinic["doctor"].get(f"/api/visits/{vid}/card")["rx"]] == ["enal"]


def test_care_41_search_finds_the_inn_not_the_trade_names(clinic):
    """care.41 · строка 32 · PASS «the search finds the INN (in Latin or in Russian), not the trade names» («ибупро» → Ibuprofenum; «нурофен» → ничего).

    На сервере: каталог рецепта — только МНН с латинским и русским названием (по ним ищет клиент); торговое название выписать нельзя.
    """
    p, vid = to_doctor(clinic)
    items = clinic["doctor"].get(f"/api/visits/{vid}/rx/catalog")["items"]
    find = lambda q: [i["latin"] for i in items if q in ru(i["title"]).lower() or q in i["latin"].lower()]
    assert find("ибупро") == ["Ibuprofenum"] and find("ibuprof") == ["Ibuprofenum"] and find("нурофен") == []
    assert clinic["doctor"].put(f"/api/visits/{vid}/rx", 400, items=[{"code": "nurofen"}])["code"] == "visits.rx_unknown"


@diverges(D_RX_DAYS)
def test_care_42_record_has_the_prescription_line(clinic):
    """care.42 · строка 32 · PASS «the record: «Rp.: Tab. Enalaprili 0,02 N. 30 D.S. По 1 табл. 1 раз в день, 30 дней»; the booking of the referral» («Запись к специалисту: Кардиолог»).

    Вторая половина проверки — запись к специалисту в записи визита — отдельно: care.44 (функции нет).
    """
    p, vid = to_doctor(clinic)
    doctor_fill(clinic, vid)
    clinic["doctor"].post(f"/api/visits/{vid}/dx", 201, code="I10")
    saved = clinic["doctor"].put(f"/api/visits/{vid}/rx", items=[{"code": "enal", "dose": "20 mg", "freq": 1, "days": 30}])
    assert saved[0]["line"] == "Rp.: Tab. Enalaprili 0,02 N. 30 D.S."
    clinic["doctor"].post(f"/api/visits/{vid}/sign")
    rec = record(clinic, p)
    assert [r["line"] for r in rec["rx"]] == ["Rp.: Tab. Enalaprili 0,02 N. 30 D.S."]
    assert text_of(rec)["Рецепты"] == ["Rp.: Tab. Enalaprili 0,02 N. 30 D.S. По 1 табл. 1 раз в день, 30 дней"]


@missing(F_FOLLOWUP, "зависит от записи к специалисту, которой нет")
def test_care_43_date_of_the_return_visit_comes_from_the_specialists_appointment(clinic):
    """care.43 · строка 33 · PASS «the date of the return visit is taken from the appointment of the specialist» («Приём у специалиста»)."""
    p, vid = _with_referral(clinic)
    s = clinic["doctor"].get(f"/api/visits/{vid}/referrals/card/slots")[0]
    clinic["doctor"].post(f"/api/visits/{vid}/referrals/card/book", 201, slot=s["id"])
    out = forms_of(clinic["doctor"].get(f"/api/visits/{vid}/card"))["form.doctor.outcome"]
    assert out["answers"]["next"] == s["date"]


@missing(F_SPEC_BOOK)
def test_care_44_order_of_the_referral_keeps_the_booking(clinic):
    """care.44 · строка 31 · PASS «the order of the referral keeps the booking» («запись: …»)."""
    p, vid = _with_referral(clinic)
    s = clinic["doctor"].get(f"/api/visits/{vid}/referrals/card/slots")[0]
    clinic["doctor"].post(f"/api/visits/{vid}/referrals/card/book", 201, slot=s["id"])
    order = next(o for o in clinic["doctor"].get(f"/api/visits/{vid}/card")["orders"] if o["kind"] == "referral")
    assert order["booking"]["date"] == s["date"] and order["booking"]["time"] == s["time"]


def test_care_45_prescription_is_by_the_inn(clinic):
    """care.45 · строка 32 · PASS «the prescription is by the INN: Enalaprilum 20 mg …» (назначение после подписи)."""
    p, vid = to_doctor(clinic)
    doctor_fill(clinic, vid)
    clinic["doctor"].post(f"/api/visits/{vid}/dx", 201, code="I10")
    clinic["doctor"].put(f"/api/visits/{vid}/rx", items=[{"code": "enal", "dose": "20 mg", "freq": 1, "days": 30}])
    clinic["doctor"].post(f"/api/visits/{vid}/sign")
    rx = record(clinic, p)["rx"]
    assert [(r["code"], r["dose"]) for r in rx] == [("enal", "20 mg")] and "Enalaprili" in rx[0]["line"]
    inn = {i["code"]: i["latin"] for i in describe(clinic["doctor"], "dict.inn")["items"]}
    assert inn[rx[0]["code"]] == "Enalaprilum"


# ───────────── Аускультация в объективном статусе (строка 24) ─────────────

def test_care_46_without_pathology_the_auscultation_is_filled_with_the_norm(clinic):
    """care.46 · строка 24 · PASS «Без патологии»: the auscultation of the lungs and of the heart is there, filled with the norm» (дыхание — везикулярное, тоны — ясные).

    На сервере: норма каждого поля физикального обследования задана в форме; заполненное нормой не даёт ни одной находки.
    """
    p, vid = to_doctor(clinic)
    item = forms_of(clinic["doctor"].get(f"/api/visits/{vid}/card"))["form.doctor.physical"]
    f = fields_of(item)
    assert (f["resp_br"]["normal"], f["cv_to"]["normal"], f["resp_pc"]["normal"], f["cv_rh"]["normal"]) == ("ves", "clear", "clear", "reg")
    norm = {c: x["normal"] for c, x in f.items() if "normal" in x}
    out = clinic["doctor"].put(f"/api/visits/{vid}/forms/form.doctor.physical", answers=norm, finish=True)
    assert out["state"] == "done" and out["run"]["abnormal"] == []
    assert [a for a in clinic["doctor"].get(f"/api/visits/{vid}/card")["attention"] if a["form"] == "form.doctor.physical"] == []


PHYS = {"resp_pc": "clear", "resp_br": "ves", "resp_ra": ["wetf"], "resp_side": ["r"], "resp_zone": ["low"], "cv_to": "clear", "cv_rh": "reg", "cv_mu": ["sys"], "cv_pt": ["apex"]}


@missing(F_PHYS_LINK, "form.doctor.physical заполняется отдельно от form.doctor.objective (журнал переноса, разд. 7)")
def test_care_47_abnormal_value_marks_the_system_as_changed(clinic):
    """care.47 · строка 24 · PASS «an abnormal value: «Есть изменения» and the matching finding (the rules of pneumonia read it)» (влажные хрипы; систолический шум)."""
    p, vid = to_doctor(clinic)
    clinic["doctor"].put(f"/api/visits/{vid}/forms/form.doctor.objective", answers={"state": "satisfactory", "cons": "clear", "resp": "norm", "cv": "norm"})
    clinic["doctor"].put(f"/api/visits/{vid}/forms/form.doctor.physical", answers=PHYS, finish=True)
    obj = forms_of(clinic["doctor"].get(f"/api/visits/{vid}/card"))["form.doctor.objective"]["answers"]
    assert obj["resp"] == "path" and "wet_rales" in obj["resp_f"] and obj["cv"] == "path" and "systolic_murmur" in obj["cv_f"]


@missing(F_TEXT, "PROGRESS.md: «Текст — „раздел: ответы“, а не фразы Прототипа»; сами ответы в записи есть")
def test_care_48_record_says_the_auscultation_as_a_sentence(clinic):
    """care.48 · строка 36 · PASS «the record: Дыхательная … дыхание везикулярное, хрипы влажные мелкопузырчатые справа в нижних отделах … шум систолический на верхушке (митральный)»."""
    p, vid, _ = signed_visit(clinic, dgiven={"form.doctor.physical": PHYS})
    rec = record(clinic, p)
    assert record_forms(rec)["form.doctor.physical"]["answers"] == PHYS                  # данные до записи дошли
    lines = text_of(rec)["Физикальное обследование"]
    assert {"Дыхание: везикулярное", "Хрипы: влажные мелкопузырчатые", "Где: справа", "Отделы: нижние", "Шумы: систолический"} <= set(lines)
    status = " ".join(lines)
    assert "дыхание везикулярное, хрипы влажные мелкопузырчатые справа в нижних отделах" in status
    assert "шум систолический на верхушке (митральный)" in status


# ═════════════ Второй круг правок ═════════════

def test_care_49_first_card_of_the_nurse_has_no_complaints_and_no_temperature(clinic):
    """care.49 · строка 3 · PASS «nurse, the first card: no «Жалобы» and no «температура со слов» (they are in the purpose and the measurements)»."""
    tri = describe(clinic["nurse"], "form.nurse.triage")
    labels = {f["code"]: ru(f["label"]) for f in tri["fields"]}
    assert labels["state"] == "Общее состояние" and not [c for c, l in labels.items() if "Жалоб" in l or "емператур" in l]
    assert "Жалобы" in [ru(f["label"]) for f in describe(clinic["nurse"], "form.nurse.purpose")["fields"]]
    assert "Температура" in [ru(f["label"]) for f in describe(clinic["nurse"], "form.nurse.vitals")["fields"]]


def test_care_50_risk_card_has_no_need_of_screening_vaccination_patronage(clinic):
    """care.50 · строка 8 · PASS «the risk card: no «Скрининг / эмлаш / патронаж зарурати»»."""
    labels = [ru(f["label"]).lower() for f in describe(clinic["nurse"], "form.nurse.risk")["fields"]]
    assert not [l for l in labels if "скрининг" in l or "вакцин" in l or "привив" in l or "патронаж" in l]


def test_care_51_pack_years_and_the_activity_category_are_counted(clinic):
    """care.51 · строка 8 · PASS «the pack-years and the category of the activity are counted at once, with the formula: 25 пачка-лет … ≥20 … достаточная … ÷ 20» (20 сигарет в день, стаж 25 лет, активность 200 мин/нед)."""
    p = new_patient(clinic, "m", 50)
    vid = booked(clinic, p)
    out = clinic["nurse"].put(f"/api/visits/{vid}/forms/form.nurse.risk", answers={"smoke": "current", "cpd": 20, "yrs": 25, "act": 200})
    assert out["run"]["calc"] == {"pack_years": 25.0}                                   # считается при вводе, до закрытия формы
    py = fields_of(forms_of(clinic["nurse"].get(f"/api/visits/{vid}/card"))["form.nurse.risk"])["pack_years"]
    assert ru(py["label"]) == "Пачка-лет" and "÷ 20" in ru(py["hint"])
    adv = clinic["nurse"].get(f"/api/visits/{vid}/advice")
    assert [ru(w["text"]) for w in adv["warnings"] if w["source"].startswith("rule.calc.pack_years")] == ["Пачка-лет — высокий (≥20 — показание к скринингу рака лёгкого)"]
    assert [ru(n["text"]) for n in adv["notes"] if n["source"].startswith("rule.calc.activity")] == ["Физическая активность: достаточная (≥150)"]


def test_care_52_alcohol_answer_says_uses(clinic):
    """care.52 · строка 8 · PASS «no notice of the cardiovascular scale; «Истеъмол қилади» for the alcohol» («Употребляет»).

    Вторая половина проверки — содержание формы; первая (на карточке нет плашки шкалы ССЗ) — экран.
    """
    alco = fields_of({"form": describe(clinic["nurse"], "form.nurse.risk")})["alco"]
    assert [ru(o["label"]) for o in alco["options"]] == ["Не употребляет", "Употребляет", "Употреблял ранее", "Неизвестно"]
    assert [o["label"]["uz"] for o in alco["options"]][1] == "Isteʼmol qiladi"


def test_care_54_angina_without_the_pain_the_questions_on_it_are_not_asked(clinic):
    """care.54 · строка 10 · PASS «angina: without the pain (and the dyspnoea) the questions on it are not asked»."""
    p = new_patient(clinic, "f", 30)
    item = forms_of(clinic["nurse"].get(f"/api/visits/{booked(clinic, p)}/card"))["scr.angina"]
    assert item["run"]["visible"] == ["a1", "a4"] and item["run"]["missing"] == ["a1", "a4"]


def test_care_55_pain_yes_the_questions_on_the_pain_appear(clinic):
    """care.55 · строка 10 · PASS «the pain «yes» → the questions on the pain appear»."""
    p = new_patient(clinic, "f", 30)
    vid = booked(clinic, p)
    run = clinic["nurse"].put(f"/api/visits/{vid}/forms/scr.angina", answers={"a1": "yes"})["run"]
    assert run["visible"] == ["a1", "a4", "a2", "a3"] and run["missing"] == ["a4", "a2", "a3"]
    back = clinic["nurse"].put(f"/api/visits/{vid}/forms/scr.angina", answers={"a1": "no", "a2": "yes"})["run"]
    assert back["visible"] == ["a1", "a4"]                                               # «нет» — зависимые вопросы убраны
    assert forms_of(clinic["nurse"].get(f"/api/visits/{vid}/card"))["scr.angina"]["answers"] == {"a1": "no"}       # и ответ скрытого вопроса не хранится


def test_care_56_two_no_answers_finish_the_angina(clinic):
    """care.56 · строка 10 · PASS «two «no» answers finish the angina, it folds and the next one opens by itself» (результат — норма)."""
    p = new_patient(clinic, "f", 30)
    vid = booked(clinic, p)
    out = clinic["nurse"].put(f"/api/visits/{vid}/forms/scr.angina", answers={"a1": "no", "a4": "no"}, finish=True)
    assert out["state"] == "done" and [(r["level"], ru(r["text"])) for r in out["run"]["results"]] == [("ok", "Отрицательный")]
    st = steps(clinic["nurse"].get(f"/api/visits/{vid}/card"))["screening"]["forms"]
    assert [f["code"] for f in st if f["state"] != "done"][0] == "scr.breast"            # следующий незаполненный — его и открывает клиент


# ── Врач ──

@missing(F_NURSE_TO_DOC, "общее состояние и сознание в form.doctor.objective врач вводит заново")
def test_care_57_general_state_and_consciousness_come_from_the_nurse(clinic):
    """care.57 · строка 23 · PASS «the general state and the consciousness come from the nurse» («по данным медсестры»; «Средней тяжести», «Ясное»)."""
    p, vid = to_doctor(clinic, given={"form.nurse.triage": {"state": "moderate", "cons": "clear"}})
    obj = forms_of(clinic["doctor"].get(f"/api/visits/{vid}/card"))["form.doctor.objective"]
    assert obj["answers"] == {"state": "moderate", "cons": "clear"} and obj["source"] == {"state": "form.nurse.triage", "cons": "form.nurse.triage"}


OBJ_MIN = {"state": "satisfactory", "cons": "clear"}


@missing(F_CROSS_REQ, "журнал переноса, разд. 4, п. 7: условие показа и обязательности по полю ДРУГОЙ формы не поддержано")
def test_care_59_cough_requires_the_examination_of_the_respiratory_system(clinic):
    """care.59 · строка 24 · PASS «a cough: the examination of the respiratory system is required: … дыхательная система … кашель»."""
    p, vid = to_doctor(clinic)
    clinic["doctor"].put(f"/api/visits/{vid}/forms/form.doctor.complaints", answers={"cough": "yes"}, finish=True)
    err = clinic["doctor"].put(f"/api/visits/{vid}/forms/form.doctor.objective", 400, answers=OBJ_MIN, finish=True)
    assert err["code"] == "visits.form_incomplete" and "resp" in err["details"]["fields"]


@missing(F_CROSS_REQ)
def test_care_60_examined_nothing_is_missing_for_it(clinic):
    """care.60 · строка 24 · PASS «examined: nothing is missing for it»."""
    p, vid = to_doctor(clinic)
    clinic["doctor"].put(f"/api/visits/{vid}/forms/form.doctor.complaints", answers={"cough": "yes"}, finish=True)
    before = clinic["doctor"].put(f"/api/visits/{vid}/forms/form.doctor.objective", answers=OBJ_MIN)["run"]["missing"]
    after = clinic["doctor"].put(f"/api/visits/{vid}/forms/form.doctor.objective", answers={**OBJ_MIN, "resp": "norm"})["run"]["missing"]
    assert before == ["resp"] and after == []


def test_care_61_no_status_localis(clinic):
    """care.61 · строка 23 · PASS «no status localis (taken out)»."""
    labels = [ru(f["label"]).lower() for c in ("form.doctor.objective", "form.doctor.physical") for f in describe(clinic["doctor"], c)["fields"]]
    assert not [l for l in labels if "localis" in l or "локальн" in l or "местный статус" in l]


def test_care_62_record_has_the_percussion_and_the_auscultation(clinic):
    """care.62 · строка 24 · PASS «the record: the percussion, the auscultation» («перкуторно — звук притупление»)."""
    phys = {"resp_pc": "dull", "resp_br": "ves", "cv_to": "clear", "cv_rh": "reg", "cv_mu": ["sys"]}
    p, vid, _ = signed_visit(clinic, dgiven={"form.doctor.physical": phys})
    rec = record(clinic, p)
    f = record_forms(rec)["form.doctor.physical"]
    fs = fields_of(f)
    assert f["answers"] == phys
    assert ru(fs["resp_pc"]["label"]) == "Перкуторный звук" and [ru(o["label"]) for o in fs["resp_pc"]["options"] if o["code"] == "dull"] == ["притупление"]
    assert ru(fs["resp_pc"]["hint"]) == "Перкуссия" and ru(fs["cv_mu"]["hint"]) == "Аускультация"
    assert "Перкуторный звук: притупление" in text_of(rec)["Физикальное обследование"]


@missing(F_MURMUR_RULE, "«притупление → рентген» перенесено (rule.suggest.exam.xray); правило по шуму сердца не написано (журнал переноса, разд. 4, п. 1)")
def test_care_63_findings_go_to_the_plan(clinic):
    """care.63 · строка 24 · PASS «the findings go to the plan: dullness → X-ray, a murmur → echocardiography and the cardiologist» (причина — «осмотр»)."""
    p, vid = to_doctor(clinic, sex="m", age=30)
    clinic["doctor"].put(f"/api/visits/{vid}/forms/form.doctor.physical", answers={"resp_pc": "dull", "cv_mu": ["sys"]}, finish=True)
    s = sugg(clinic["doctor"], vid)
    assert "осмотр" in reasons(s[("fd", "xray")])
    assert "осмотр" in reasons(s[("fd", "echo")]) and ("referral", "card") in s


def test_care_66_presumed_cause_several_all_in_the_record(clinic):
    """care.66 · строка 20 · PASS «the presumed cause: several, all in the record» («стресс, физ. нагрузка»)."""
    p, vid, _ = signed_visit(clinic, dgiven={"form.doctor.morbi": {"ep": "repeat", "cause": ["stress", "exertion"]}})
    rec = record(clinic, p)
    f = record_forms(rec)["form.doctor.morbi"]
    assert f["answers"]["cause"] == ["stress", "exertion"] and f["answers"]["ep"] == "repeat"
    assert "Предполагаемая причина: Стресс, Физ. нагрузка" in text_of(rec)["Анамнез заболевания"]
    cause = fields_of(f)["cause"]
    assert cause["type"] == "multi" and ru(cause["label"]) == "Предполагаемая причина"
    assert [ru(o["label"]) for o in cause["options"] if o["code"] in f["answers"]["cause"]] == ["Стресс", "Физ. нагрузка"]


@missing(F_NURSE_TO_DOC, "form.doctor.vitae не знает сегодняшних ответов медсестры; врач видит их только в блоке медсестры")
def test_care_67_life_anamnesis_takes_what_the_nurse_asked_today(clinic):
    """care.67 · строка 21 · PASS «the life anamnesis shows what the nurse asked today and takes it (activity 60 → «низкая»)» («Сегодня опрошено медсестрой»)."""
    p, vid = to_doctor(clinic, given={"form.nurse.risk": {"smoke": "never", "act": 60, "fdm": "yes"}})
    av = forms_of(clinic["doctor"].get(f"/api/visits/{vid}/card"))["form.doctor.vitae"]
    assert av["suggested"] == {"smoke": "never", "act": "low"} and av["source"] == "form.nurse.risk"


def test_care_68_epidemiological_anamnesis_has_no_vaccination_line(clinic):
    """care.68 · строка 22 · PASS «the epidemiological anamnesis: no «Прививки по календарю»»."""
    labels = [ru(f["label"]) for f in describe(clinic["doctor"], "form.doctor.epid")["fields"]]
    assert len(labels) == 10 and not [l for l in labels if "ривив" in l or "акцин" in l]


# ── План ──

def test_care_69_investigations_are_groups_no_separate_package(clinic):
    """care.69 · строка 29 · PASS «the plan: no summary card; the investigations are a list of groups, folded (no separate package)» (групп не меньше шести, пакета «pkg» нет)."""
    items = describe(clinic["doctor"], "dict.orders")["items"]
    groups = {(i["group"], i["subgroup"]) for i in items}
    assert len(groups) >= 6 and {("lab", "hem"), ("lab", "bio"), ("lab", "ifa"), ("fd", "us")} <= groups
    assert not [i["code"] for i in items if i["code"] in ("pkg", "biochem")]


def _thirsty(c):
    p, vid = to_doctor(c, sex="m", age=30)
    c["doctor"].put(f"/api/visits/{vid}/forms/form.doctor.complaints", answers={"thirst": "yes", "joint": "yes"}, finish=True)
    return p, vid


def test_care_71_suggested_ones_have_the_reason(clinic):
    """care.71 · строка 29 · PASS «opened: the suggested ones have 💡 and the reason under the name» (не меньше трёх предложенных, у каждого причина).

    В сценарии Прототипа предложения дают диагнозы I10 и E11.9 (протокол — строка 34, в Платформе её нет, см. care.75);
    здесь те же свойства проверены на предложениях по жалобам.
    """
    p, vid = _thirsty(clinic)
    labs = [s for s in clinic["doctor"].get(f"/api/visits/{vid}/suggestions") if s["kind"] in ("lab", "fd")]
    assert len(labs) >= 3 and all(s["reasons"] and ru(s["reasons"][0]["text"]) and ru(s["title"]) for s in labs)
    assert {s["code"] for s in labs} >= {"glu", "glupp", "hba1c", "crp"}


def test_care_72_choosing_a_suggested_one_keeps_the_reason(clinic):
    """care.72 · строка 29 · PASS «a click chooses it (the reason goes with it)»."""
    p, vid = _thirsty(clinic)
    saved = clinic["doctor"].put(f"/api/visits/{vid}/orders", items=[{"kind": "lab", "code": "hba1c"}])
    assert [(o["code"], o["reason"]["kind"], o["reason"]["source"]) for o in saved] == [("hba1c", "rule", "rule.suggest.byc.hba1c")]
    assert "по жалобам: жажда" in ru(saved[0]["reason"]["text"])


def test_care_73_second_click_takes_it_back(clinic):
    """care.73 · строка 29 · PASS «a second click takes it back; nothing is greyed»."""
    p, vid = _thirsty(clinic)
    clinic["doctor"].put(f"/api/visits/{vid}/orders", items=[{"kind": "lab", "code": "hba1c"}, {"kind": "lab", "code": "crp"}])
    left = clinic["doctor"].put(f"/api/visits/{vid}/orders", items=[{"kind": "lab", "code": "crp"}])
    assert [o["code"] for o in left] == ["crp"]
    assert ("lab", "hba1c") in sugg(clinic["doctor"], vid)                               # снятое по-прежнему предлагается, ничего не заблокировано


def test_care_74_a_group_holds_the_list_of_its_tests(clinic):
    """care.74 · строка 29 · PASS «a click on a group opens the list of its tests» (группа «ИФА» — не меньше восьми анализов)."""
    ifa = [i for i in describe(clinic["doctor"], "dict.orders")["items"] if i["subgroup"] == "ifa"]
    assert len(ifa) >= 8 and all(i["group"] == "lab" and ru(i["title"]) for i in ifa) and "lc_psa" in {i["code"] for i in ifa}


@missing(F_PROTOCOL, "строка 34: правила по диагнозам АГ и СД 2 не перенесены (журнал переноса, разд. 6) — по диагнозам I10 и E11.9 не предлагается ничего")
def test_care_75_accept_the_suggested_every_test_on_its_own(clinic):
    """care.75 · строка 29 · PASS «Принять предложенное»: every test on its own (the package of the dispensary is split)» (диагнозы I10 и E11.9 → не меньше пяти анализов, пакета нет)."""
    p, vid = to_doctor(clinic, sex="m", age=30)
    doctor_fill(clinic, vid)
    for code in ("I10", "E11.9"):
        clinic["doctor"].post(f"/api/visits/{vid}/dx", 201, code=code)
    offered = [s for s in clinic["doctor"].get(f"/api/visits/{vid}/suggestions") if s["kind"] in ("lab", "fd")]
    saved = clinic["doctor"].put(f"/api/visits/{vid}/orders", items=[{"kind": s["kind"], "code": s["code"]} for s in offered])
    assert len(saved) >= 5 and "pkg" not in {o["code"] for o in saved} and all(o["reason"] for o in saved)


def test_care_76_inn_in_the_genitive_and_the_dose_in_grams(clinic):
    """care.76 · строка 32 · PASS «the INN: «Rp.: Tab. Amoxicillini et Acidi clavulanici 0,875/0,125 …», the dose in grams» («0,875/0,125 (875/125 mg)»)."""
    p, vid = to_doctor(clinic)
    saved = clinic["doctor"].put(f"/api/visits/{vid}/rx", items=[{"code": "amoxc", "dose": "875/125 mg", "freq": 2, "days": 7}])
    assert saved[0]["line"] == "Rp.: Tab. Amoxicillini et Acidi clavulanici 0,875/0,125 N. 14 D.S." and saved[0]["dose"] == "875/125 mg"


@missing(F_OUTCOME, "в form.doctor.outcome исход — необязательный выбор врача, от назначений не зависит")
def test_care_77_outcome_follows_the_plan(clinic):
    """care.77 · строка 35 · PASS «the end: no card of the outcome (it follows the plan: a referral → «направление к специалисту»), the date of the next visit stays»."""
    p, vid = to_doctor(clinic)
    clinic["doctor"].put(f"/api/visits/{vid}/orders", items=[{"kind": "referral", "code": "endo"}])
    out = forms_of(clinic["doctor"].get(f"/api/visits/{vid}/card"))["form.doctor.outcome"]
    assert "next" in fields_of(out)                                                       # дата следующего осмотра остаётся
    assert out["answers"].get("out") == "referral" and "out" not in out["run"]["missing"]  # исход выведен из плана, врач его не выбирает


@missing(F_DX_KIND, "каждый диагноз в тексте записи стоит отдельной строкой; признака «основной / сопутствующий» у диагноза нет (журнал переноса, разд. 6: DXSLOTS не запрошены)")
def test_care_78_record_every_diagnosis_on_its_own_line(clinic):
    """care.78 · строка 36 · PASS «the record: every diagnosis on its own line: Основной диагноз: I10 … | Сопутствующий: E11.9 …»."""
    p, vid = to_doctor(clinic)
    doctor_fill(clinic, vid)
    clinic["doctor"].post(f"/api/visits/{vid}/dx", 201, code="I10", kind="main")
    clinic["doctor"].post(f"/api/visits/{vid}/dx", 201, code="E11.9", kind="concomitant")
    clinic["doctor"].post(f"/api/visits/{vid}/sign")
    lines = text_of(record(clinic, p))["Диагноз"]
    assert len(lines) == 2 and "I10" in lines[0] and "E11.9" in lines[1]                 # каждый диагноз — своей строкой
    assert lines[0].startswith("Основной диагноз: I10") and lines[1].startswith("Сопутствующий: E11.9")


def test_care_79_what_the_nurse_asked_reaches_the_record(clinic):
    """care.79 · строка 36 · PASS «the audit: the movement, the kind of tobacco, the adherence with its reason, the vegetables reach the record (and «на левой руке»)» («передвижение: с помощью», «вид табака: насвай», «приём препаратов: нерегулярно (цена)», «фрукты/овощи менее 5 порций»).

    Рука при измерении АД из формы убрана (строка 5) — эта часть проверки отпала.
    """
    risk = {"smoke": "current", "prod": "nasvay", "aht": "yes", "adh": "irregular", "adhw": "cost", "veg": "no", "fcvd": "yes"}
    p, vid, _ = signed_visit(clinic, given={"form.nurse.triage": {"mob": "assisted"}, "form.nurse.risk": risk, "form.nurse.vitals": {"sys": 130, "dia": 85, "hr": 72}})
    rec = record(clinic, p)
    f = record_forms(rec)
    tri, r = f["form.nurse.triage"], f["form.nurse.risk"]
    label = lambda form, code: [ru(o["label"]) for o in fields_of(form)[code]["options"] if o["code"] == form["answers"][code]][0]
    assert (ru(fields_of(tri)["mob"]["label"]), label(tri, "mob")) == ("Передвижение", "С помощью")
    assert (ru(fields_of(r)["prod"]["label"]), label(r, "prod")) == ("Вид табака", "Насвай")
    assert (label(r, "adh"), label(r, "adhw")) == ("Нерегулярно", "Цена")
    assert r["answers"]["veg"] == "no" and "Фрукты/овощи ≥5 порций" in ru(fields_of(r)["veg"]["label"])
    assert f["form.nurse.vitals"]["answers"] == {"sys": 130, "dia": 85, "hr": 72} and r["role"] == NURSE
    text = text_of(rec)
    assert "Передвижение: С помощью" in text["Первичная оценка и тревожные признаки"]
    assert {"Вид табака: Насвай", "Приверженность лечению: Нерегулярно", "Причина несоблюдения: Цена"} <= set(text["Факторы риска и профилактика"])


@missing(F_NURSE_TO_DOC, "form.doctor.epid не знает ответа медсестры о контакте (form.nurse.triage.contact)")
def test_care_80_contact_asked_by_the_nurse_comes_into_the_epidemiological_anamnesis(clinic):
    """care.80 · строка 22 · PASS «the contact with an infectious patient asked by the nurse comes into the epidemiological anamnesis (not asked twice)» («ответ медсестры»)."""
    p, vid = to_doctor(clinic, given={"form.nurse.triage": {"contact": "yes"}})
    epid = forms_of(clinic["doctor"].get(f"/api/visits/{vid}/card"))["form.doctor.epid"]
    assert epid["answers"].get("contact") == "yes" and "contact" not in epid["run"]["missing"]


def test_care_81_vital_signs_without_the_arm_the_position_the_rhythm(clinic):
    """care.81 · строка 5 · PASS «the vital signs: no arm, position, rhythm; «Пульс, уд/мин»»."""
    f = describe(clinic["nurse"], "form.nurse.vitals")["fields"]
    assert [x["code"] for x in f] == ["sys", "dia", "hr", "rr", "temp", "tmeth", "spo2"]
    labels = " ".join(ru(x["label"]).lower() for x in f)
    assert "рука" not in labels and "положение" not in labels and "ритм" not in labels
    hr = next(x for x in f if x["code"] == "hr")
    assert ru(hr["label"]) == "Пульс" and hr["unit"] == "/min"


@missing(F_CVD_RESULT, "журнал переноса, разд. 2: шкала приказа не получена, счёт факторов Прототипа не перенесён — у scr.cvd результата нет")
def test_care_82_cardiovascular_result_the_level_and_the_factors(clinic):
    """care.82 · строка 9 · PASS «the cardiovascular result: the level and the factors, no «контроль через 6 месяцев», no disclaimer» (курит, холестерин повышен)."""
    p = new_patient(clinic, "m", 45)
    vid = booked(clinic, p)
    clinic["nurse"].put(f"/api/visits/{vid}/forms/form.nurse.risk", answers={"smoke": "current"}, finish=True)
    out = clinic["nurse"].put(f"/api/visits/{vid}/forms/scr.cvd", answers={"c1": "no", "c2": "no", "c3": "hi", "c4": "no"}, finish=True)
    res = out["run"]["results"]
    assert len(res) == 1 and res[0]["level"] in ("ok", "warn", "bad")
    text = ru(res[0]["text"])
    assert "контроль через" not in text and "повторное обследование" not in text and "SCORE" not in text
