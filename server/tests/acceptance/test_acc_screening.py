"""Эталонный сценарий Прототипа `dmed/tests/screening.js`: скрининг по полу и возрасту, группы риска (по документу),
осмотр врача по полу и возрасту.

Строки реестра: 5, 9, 10, 12, 18, 23, 28, 36, 37; ТЗ 7.1 Б (состав карты по полу и возрасту).
"""
import pytest
from conftest import confirm_review
from _acc import *  # noqa: F401,F403
from _acc import _clock_at_t0, clinic, fresh_db  # noqa: F401

pytestmark = pytest.mark.real_descriptions

SCREEN_ONLY = [
    ("screening.28", 12, "проверка-заглушка в Прототипе (условие `>= 0`): вопросы о сладком и жирном задаются тут же"),
    ("screening.34", 10, "заполненные опросники свёрнуты в строку, открыт только незаполненный — состояние экрана"),
    ("screening.36", 37, "вопросы пронумерованы, незаполненные подсвечены — отрисовка (какие именно не заполнены — screening.35)"),
    ("screening.37", 37, "заголовок опросника считает «не заполнено: 8 из 15» — счёт на экране по тем же данным"),
    ("screening.38", 37, "нажатие на серую кнопку подсвечивает ровно незаполненные вопросы"),
    ("screening.39", 37, "одно сообщение под кнопкой, а не два"),
    ("screening.40", 10, "«Показать все опросники» раскрывает все"),
    ("screening.41", 10, "один заполненный опросник раскрывается для правки"),
    ("screening.48", 28, "две панели и кнопка «Подтверждаете?» — вёрстка; само подтверждение — screening.50–52"),
    ("screening.63", 10, "проверка-заглушка в Прототипе (условие `!== undefined`)"),
]
OUT_OF_SCOPE = [("screening.64", "служебная: нет ошибок страницы")]

O175 = "приказ МЗ № 175, прил. 6 (журнал переноса, разд. 2: где Прототип расходится с приказом, действует приказ)"


def _questionnaires(c, sex, age):
    p = new_patient(c, sex, age)
    return {f["code"] for f in steps(c["nurse"].get(f"/api/visits/{booked(c, p)}/card"))["screening"]["forms"]}


# ── Состав опросников по полу и возрасту ──

def test_screening_01_woman_of_30(clinic):
    """screening.01 · строка 9 · PASS «woman of 30: angina, cardiovascular risk, onco-haematology, breast, gynaecological».

    Решение: приказ МЗ № 175, прил. 6 — опросник ССЗ с 40 лет (п. 30), онкогематология — детям 3–18 лет (п. 29). Женщине 30 лет
    положены стенокардия, молочная железа (30–65 лет, п. 33) и гинекологический.
    """
    assert _questionnaires(clinic, "f", 30) == {"scr.angina", "scr.breast", "scr.gyn"}


def test_screening_02_man_of_65(clinic):
    """screening.02 · строка 9 · PASS «man of 65: angina, cardiovascular risk, onco-haematology, the prostate — nothing from the women's lists».

    Решение: приказ МЗ № 175, прил. 6, п. 29 — онкогематология только детям 3–18 лет; у мужчины 65 лет её нет. С 40 лет — FINDRISC (п. 31, риск диабета).
    """
    assert _questionnaires(clinic, "m", 65) == {"scr.angina", "scr.cvd", "scr.findrisc", "scr.prostate"}


def test_screening_03_man_of_40_no_prostate_yet(clinic):
    """screening.03 · строка 9 · PASS «man of 40: no prostate questionnaire yet (it is from 45)».

    Решение: приказ МЗ № 175, прил. 6, п. 29 — онкогематологии у взрослого нет. Граница простаты (45 лет) — из Прототипа:
    проверяются 44 и 45 лет. С 40 лет — FINDRISC (п. 31).
    """
    assert _questionnaires(clinic, "m", 40) == {"scr.angina", "scr.cvd", "scr.findrisc"}
    assert "scr.prostate" not in _questionnaires(clinic, "m", 44) and "scr.prostate" in _questionnaires(clinic, "m", 45)


def test_screening_04_girl_of_12(clinic):
    """screening.04 · строка 9 · PASS «girl of 12: only the children's questionnaire on helminths».

    Решение: приказ МЗ № 175, прил. 6 — гельминтозы 2–10 лет (п. 28), онкогематология 3–18 лет в нечётные возрасты (п. 29).
    Девочке 12 лет не положен ни один опросник.
    """
    assert _questionnaires(clinic, "f", 12) == set()


def test_screening_05_boy_of_3(clinic):
    """screening.05 · строка 9 · PASS «boy of 3: helminths and the speech development of the 3-year-olds».

    Решение: приказ МЗ № 175, прил. 6, п. 29 — в 3 года (нечётный возраст) положена и онкогематология.
    """
    assert _questionnaires(clinic, "m", 3) == {"scr.helminth", "scr.onc", "scr.speech3"}
    assert "scr.speech3" not in _questionnaires(clinic, "m", 4) and "scr.speech3" not in _questionnaires(clinic, "m", 2)


def test_screening_06_teenager_of_16_no_adult_questionnaire(clinic):
    """screening.06 · строка 9 · PASS «a teenager of 16: no adult questionnaire» (в Прототипе — ни одного опросника).

    Решение: приказ МЗ № 175, прил. 6, п. 29 — онкогематология в нечётные возрасты; в 16 лет опросников нет, в 17 — онкогематология.
    """
    assert _questionnaires(clinic, "m", 16) == set()
    assert _questionnaires(clinic, "m", 17) == {"scr.onc"}


# ── Группа риска по документу (в Прототипе — calcGroup) ──

GOOD = {"smoke": "never", "alco": "none", "act": 200, "salt": "no", "fcvd": "no", "fdm": "no", "fonc": "no"}


def _group(c, weight=65, risk=None, age=30, chronic=None, dx=None):
    """Предложенная группа: у медсестры — предварительно; после диагноза — у врача."""
    p = new_patient(c, "f", age, chronic=chronic or [])
    vid = booked(c, p)
    nurse_fill(c, vid, {"form.nurse.anthropometry": {"height": 170 if age >= 18 else 116, "weight": weight}, "form.nurse.risk": {**GOOD, **(risk or {})}})
    if dx:
        c["nurse"].post(f"/api/visits/{vid}/move", to="doctor")
        c["doctor"].post(f"/api/visits/{vid}/dx", 201, code=dx)
        return group_of(c["doctor"], vid)
    return group_of(c["nurse"], vid)


def test_screening_07_group_1(clinic):
    """screening.07 · строка 12 · PASS «group 1 (базовая): BMI 22,5, no tobacco, no alcohol, active, no excess salt / sweets / fat, no heredity, no chronic disease»."""
    g = _group(clinic)
    assert g["proposed"] == 1 and g["reasons"] == [] and g["adult"] is True


def test_screening_08_group_2_bmi_27(clinic):
    """screening.08 · строка 12 · PASS «group 2 (низкий риск): BMI 27 (избыток массы)»."""
    g = _group(clinic, weight=78)
    assert g["proposed"] == 2 and [ru(r["text"]) for r in g["reasons"]] == ["Избыточный вес (ИМТ ≥ 25)"]


def test_screening_09_group_2_smoking(clinic):
    """screening.09 · строка 12 · PASS «group 2: smoking»."""
    g = _group(clinic, risk={"smoke": "current"})
    assert g["proposed"] == 2 and [ru(r["text"]) for r in g["reasons"]] == ["Курит"]


@diverges(D_GROUP_RULES)
def test_screening_10_group_2_sweets_low_activity_heredity(clinic):
    """screening.10 · строка 12 · PASS «group 2: sweets / low activity / heredity».

    Вопроса о сладком в формах медсестры нет (см. screening.14); проверяются низкая активность и наследственность.
    """
    assert _group(clinic, risk={"act": 60})["proposed"] == 2
    assert _group(clinic, risk={"fcvd": "yes"})["proposed"] == 2


@diverges(D_GROUP_RULES)
def test_screening_11_group_2_bmi_below_18_5(clinic):
    """screening.11 · строка 12 · PASS «group 2: BMI below 18,5»."""
    assert _group(clinic, weight=48)["proposed"] == 2


def test_screening_12_bmi_32_9(clinic):
    """screening.12 · строка 12 · PASS «group 3 (средний риск): BMI 32,9 (30–39,9)».

    Решение: приказ МЗ № 175, прил. 6, п. 24 — избыточный вес относится к группе 2; группа 3 — хронические заболевания в стадии
    компенсации и субкомпенсации (журнал переноса, разд. 2, dict.risk.groups). Ожидается группа 2, а не 3.
    """
    g = _group(clinic, weight=95)
    assert g["proposed"] == 2 and [ru(r["text"]) for r in g["reasons"]] == ["Избыточный вес (ИМТ ≥ 25)"]
    assert g["basis"] == {"act": "Приказ МЗ № 175 от 20.06.2025", "ref": "прил. 6, п. 24", "state": "by_act"}


def test_screening_13_group_3_chronic_disease_in_the_card(clinic):
    """screening.13 · строка 12 · PASS «group 3: a chronic disease in the card» (E11.9)."""
    g = _group(clinic, chronic=["E11.9"])
    assert g["proposed"] == 3 and [ru(r["text"]) for r in g["reasons"]] == ["Есть хроническое заболевание на учёте"]


@missing(F_ACUTE_Q, "dict.risk.groups, rules_note: «часто болеющие не определяются: в визите нет таких данных»")
def test_screening_14_frequent_acute_diseases(clinic):
    """screening.14 · строка 12 · PASS «group 3: frequent acute diseases (3 and more in a season) confirmed».

    Решение: приказ МЗ № 175, прил. 6, п. 24 — часто болеющие острыми заболеваниями относятся к группе 2. Ожидается группа 2, а не 3.
    """
    p = new_patient(clinic, "f", 30)
    vid = booked(clinic, p)
    out = nurse_fill(clinic, vid, {"form.nurse.anthropometry": {"height": 170, "weight": 65}, "form.nurse.risk": {**GOOD, "acute": "yes"}})
    assert "acute" in out["form.nurse.risk"]["run"]["visible"]
    assert group_of(clinic["nurse"], vid)["proposed"] == 2


@diverges(D_GROUP_RULES)
def test_screening_15_group_4_decompensation_code_among_todays_diagnoses(clinic):
    """screening.15 · строка 12 · PASS «group 4 (высокий риск): a decompensation code (I50) among today's diagnoses»."""
    assert _group(clinic, dx="I50.0")["proposed"] == 4


@diverges(D_GROUP_RULES)
def test_screening_16_group_4_n18_in_the_card(clinic):
    """screening.16 · строка 12 · PASS «group 4: N18 in the card»."""
    assert _group(clinic, chronic=["N18.5"])["proposed"] == 4


@diverges(D_GROUP_RULES)
def test_screening_17_group_4_needs_care(clinic):
    """screening.17 · строка 12 · PASS «group 4: «нуждается в постороннем уходе»».

    Отметки «нуждается в постороннем уходе» у пациента и в визите нет; ожидается, что её можно поставить и группа станет 4.
    """
    p = new_patient(clinic, "f", 70, needs_care=True)
    assert p["needs_care"] is True
    assert group_of(clinic["nurse"], booked(clinic, p))["proposed"] == 4


@diverges(D_GROUP_RULES)
def test_screening_18_pregnancy_and_z_codes_are_not_chronic_diseases(clinic):
    """screening.18 · строка 12 · PASS «O00–O99 and Z00–Z99 are not chronic diseases»."""
    assert _group(clinic, chronic=["O24", "Z00.0"])["proposed"] == 1


@diverges(D_GROUP_RULES)
def test_screening_19_children_adult_criteria_are_not_applied(clinic):
    """screening.19 · строка 12 · PASS «children: the adult criteria are not applied» (ребёнок 6 лет: расчётной взрослой группы нет)."""
    g = _group(clinic, age=6, weight=40)          # ИМТ 29,7 — у взрослого это была бы группа 2
    assert g["adult"] is False and g["proposed"] is None and g["reasons"] == []


# ── Карточка медсестры ──

def test_screening_20_nurses_step_offers_the_questionnaires_of_a_woman_of_30(clinic):
    """screening.20 · строка 9 · PASS «nurse: the step «Скрининг по полу и возрасту и группа риска» offers the 5 questionnaires of a woman of 30».

    Решение: приказ МЗ № 175, прил. 6, пп. 29–30 — женщине 30 лет положены три опросника (без ССЗ и онкогематологии).
    """
    p = new_patient(clinic, "f", 30)
    st = steps(clinic["nurse"].get(f"/api/visits/{booked(clinic, p)}/card"))["screening"]
    assert ru(st["title"]).startswith("Скрининг") and [f["code"] for f in st["forms"]] == ["scr.angina", "scr.breast", "scr.gyn"]
    assert all(f["state"] == "empty" for f in st["forms"]) and st["complete"] is False


def test_screening_21_and_says_by_what_they_are_chosen(clinic):
    """screening.21 · строка 9 · PASS «and says by what they are chosen» («женщина, 30»).

    На сервере: карточка несёт пол и возраст пациента, а каждый опросник — условие, по которому он положен.
    """
    p = new_patient(clinic, "f", 30)
    card = clinic["nurse"].get(f"/api/visits/{booked(clinic, p)}/card")
    assert (card["visit"]["patient"]["sex"], card["visit"]["patient"]["age"]) == ("f", 30)
    applies = {f["code"]: f["form"]["applies"] for f in steps(card)["screening"]["forms"]}
    assert applies["scr.angina"] == {"age_min": 18} and applies["scr.gyn"] == {"sex": "f", "age_min": 18}
    assert applies["scr.breast"] == {"sex": "f", "age_min": 30, "age_max": 65, "period_months": 24}


def test_screening_22_step_cannot_be_finished_before_the_questionnaires_are_answered(clinic):
    """screening.22 · строка 10 · PASS «the step cannot be finished before the questionnaires are answered (or refused)»."""
    p = new_patient(clinic, "f", 30)
    vid = booked(clinic, p)
    nurse_fill(clinic, vid, skip=("scr.angina", "scr.breast", "scr.gyn"))
    err = clinic["nurse"].post(f"/api/visits/{vid}/move", 400, to="doctor")
    assert err["code"] == "visits.not_ready" and [s["step"] for s in err["details"]["steps"]] == ["screening"]
    assert [f["code"] for f in err["details"]["steps"][0]["forms"]] == ["scr.angina", "scr.breast", "scr.gyn"]


def test_screening_23_card_says_why_it_cannot_go_on_without_a_click(clinic):
    """screening.23 · строка 37 · PASS «the button says WHY it is grey, without a click: «Чтобы продолжить: опросник: …»».

    На сервере: карточка сама, до попытки перехода, отдаёт, чего не хватает и где, — из этого клиент пишет подсказку у кнопки.
    """
    p = new_patient(clinic, "f", 30)
    vid = booked(clinic, p)
    nurse_fill(clinic, vid, skip=("scr.angina", "scr.breast", "scr.gyn"))
    todo = clinic["nurse"].get(f"/api/visits/{vid}/card")["todo"]
    assert [(s["step"], ru(s["title"])) for s in todo] == [("screening", "Скрининг")]
    assert {f["code"]: f["missing"] for f in todo[0]["forms"]} == {
        "scr.angina": ["a1", "a4"], "scr.breast": ["b1", "b2", "b3", "b4", "b7", "b8", "b9", "b10"], "scr.gyn": ["g2", "g1", "g4", "g4n", "g5n", "g12"]}


def test_screening_24_patient_refused_all_the_questionnaires(clinic):
    """screening.24 · строка 10 · PASS «Пациент отказался от всех опросников»: one click, nothing is missing, the button is active»."""
    p = new_patient(clinic, "f", 30)
    vid = booked(clinic, p)
    nurse_fill(clinic, vid, skip=("scr.angina", "scr.breast", "scr.gyn"))
    for code in ("scr.angina", "scr.breast", "scr.gyn"):
        assert clinic["nurse"].put(f"/api/visits/{vid}/forms/{code}", refused=True)["state"] == "refused"
    card = clinic["nurse"].get(f"/api/visits/{vid}/card")
    assert card["todo"] == [] and steps(card)["screening"]["complete"]
    assert clinic["nurse"].post(f"/api/visits/{vid}/move", to="doctor")["stage"] == "doctor"


def test_screening_25_taking_the_refusals_back_returns_the_questionnaires(clinic):
    """screening.25 · строка 10 · PASS «Снять все отказы» returns the questionnaires»."""
    p = new_patient(clinic, "f", 30)
    vid = booked(clinic, p)
    for code in ("scr.angina", "scr.breast", "scr.gyn"):
        clinic["nurse"].put(f"/api/visits/{vid}/forms/{code}", refused=True)
    assert steps(clinic["nurse"].get(f"/api/visits/{vid}/card"))["screening"]["complete"]
    for code in ("scr.angina", "scr.breast", "scr.gyn"):
        assert clinic["nurse"].put(f"/api/visits/{vid}/forms/{code}", answers={})["state"] == "draft"
    st = steps(clinic["nurse"].get(f"/api/visits/{vid}/card"))["screening"]
    assert st["complete"] is False and [f["run"]["missing"] for f in st["forms"]][0] == ["a1", "a4"]


@missing(F_CVD_RESULT, "журнал переноса, разд. 2: по приказу результат — степень риска 5/10/20/30/40 %, шкала не получена; в scr.cvd результата нет")
def test_screening_26_cardiovascular_questionnaire_gives_the_result(clinic):
    """screening.26 · строка 9 · PASS «cardiovascular questionnaire: the result and the recommendation in the form of the programme (низкий риск, повторное обследование через 12 месяцев)»."""
    out = run_form(clinic["nurse"], "scr.cvd", {"c1": "no", "c2": "no", "c3": "no", "c4": "no"}, sex="m", age=45, role=NURSE)
    assert out["complete"] and [r["level"] for r in out["results"]] == ["ok"]
    assert "Низкий риск развития сердечно-сосудистых заболеваний" in ru(out["results"][0]["text"])


def test_screening_27_preliminary_group_is_shown_by_the_document(clinic):
    """screening.27 · строка 12 · PASS «the preliminary group is shown by the document: «1 — базовая группа», «предварительно — подтвердит врач»»."""
    g = _group(clinic)
    title = {x["number"]: ru(x["title"]) for x in g["groups"]}
    assert g["proposed"] == 1 and title[1] == "Базовая группа (практически здоров)" and sorted(title) == [1, 2, 3, 4]
    assert g["confirmed"] is None                                  # предварительно: врач ещё не подтвердил
    p = new_patient(clinic, "f", 30)                               # и подтвердить может только врач
    assert clinic["nurse"].put(f"/api/visits/{booked(clinic, p)}/risk-group", 403, group=1)["code"] == "visits.risk_group_doctor"


def test_screening_29_positive_answers_give_the_result(clinic):
    """screening.29 · строка 9 · PASS «the positive answers give the result (angina; changes of the breast: mammography / ultrasound)»."""
    p = new_patient(clinic, "f", 30)
    vid = booked(clinic, p)
    ang = clinic["nurse"].put(f"/api/visits/{vid}/forms/scr.angina", answers={"a1": "yes", "a2": "yes", "a3": "yes", "a4": "no"}, finish=True)["run"]["results"]
    assert [(r["level"], ru(r["text"])) for r in ang] == [("bad", "Положительный: подозрение на типичную стенокардию")]
    answers = {**{f"b{i}": "no" for i in range(1, 11)}, "b6": "yes"}
    brs = run_form(clinic["doctor"], "scr.breast", answers)["results"]
    assert [r["level"] for r in brs] == ["bad"] and "маммография" in ru(brs[0]["text"]) and "УЗИ" in ru(brs[0]["text"])


@diverges(D_USBCA)
def test_screening_30_plan_suggests_what_follows_from_the_positive_answers(clinic):
    """screening.30 · строка 29 · PASS «and the plan suggests the ECG, the cardiologist, the mammography, the breast ultrasound, the mammologist».

    ЭКГ, кардиолог, маммография и маммолог Платформой предлагаются; расходится пятое — УЗИ.
    """
    p = new_patient(clinic, "f", 30)
    vid = booked(clinic, p)
    clinic["nurse"].put(f"/api/visits/{vid}/forms/scr.angina", answers={"a1": "yes", "a2": "yes", "a3": "yes", "a4": "no"}, finish=True)
    clinic["nurse"].put(f"/api/visits/{vid}/forms/scr.breast", answers={**{f"b{i}": "no" for i in range(1, 11)}, "b6": "yes"}, finish=True)
    s = sugg(clinic["nurse"], vid)
    assert {("fd", "ecg"), ("referral", "card"), ("fd", "mammo"), ("referral", "mamm")} <= set(s)
    assert s[("fd", "ecg")]["reasons"][0] == {"kind": "form", "source": "scr.angina", "text": s[("fd", "ecg")]["reasons"][0]["text"]}
    assert "стенокардию" in reasons(s[("referral", "card")]) and "молочной железы" in reasons(s[("referral", "mamm")])
    by_breast = [ru(x["title"]) for x in s.values() if x["kind"] == "fd" and any(r.get("source") == "scr.breast" for r in x["reasons"])]
    assert sorted(by_breast) == ["Маммография", "УЗИ молочных желёз"], by_breast


def test_screening_31_nurse_the_step_is_finished(clinic):
    """screening.31 · строка 10 · PASS «nurse: the step is finished»."""
    p = new_patient(clinic, "f", 30)
    vid = booked(clinic, p)
    nurse_fill(clinic, vid)
    st = steps(clinic["nurse"].get(f"/api/visits/{vid}/card"))["screening"]
    assert st["complete"] and [(f["code"], f["state"]) for f in st["forms"]] == [("scr.angina", "done"), ("scr.breast", "done"), ("scr.gyn", "done")]


# ── Врач ──

def test_screening_32_screening_card_comes_after_the_measurements(clinic):
    """screening.32 · строка 18 · PASS «doctor: the screening card comes after the measurements (the group needs the BMI): tri,compl,am,av,epi,vit,scr,obj»."""
    p, vid = to_doctor(clinic)
    pos = doctor_order(clinic["doctor"].get(f"/api/visits/{vid}/card"))
    seq = [pos[k] for k in ("form.nurse.triage", "complaints", "morbi", "vitae", "epid", "form.nurse.vitals", "screening", "objective")]
    assert seq == sorted(seq) and len(set(seq)) == len(seq), seq


@diverges(D_SCR_DOC)
def test_screening_33_screening_is_in_the_doctors_examination_and_he_can_fill_it(clinic):
    """screening.33 · строка 10 · PASS «doctor: the card is in his examination (he fills it himself when the nurse did not)» («Скрининг и группа риска»)."""
    p, vid = to_doctor(clinic)
    st = steps(clinic["doctor"].get(f"/api/visits/{vid}/card"))["screening"]
    assert ru(st["title"]).startswith("Скрининг") and [f["code"] for f in st["forms"]] == ["scr.angina", "scr.breast", "scr.gyn"]
    out = clinic["doctor"].put(f"/api/visits/{vid}/forms/scr.angina", answers={"a1": "no", "a4": "no"}, finish=True)       # врач заполняет сам
    assert out["state"] == "done"


def test_screening_35_the_message_says_which_questions(clinic):
    """screening.35 · строка 37 · PASS «the message says WHICH questions: Онкогематология … №8, 9, 10, 11, 12, 13, 14, 15 из 15».

    В сценарии Прототипа отвечены вопросы 1–7 из 15. На сервере — та же картина у медсестры: названы ровно неотвеченные вопросы
    (её вопросов десять: №8, 9, 10; вопросы осмотра 11–15 — врача, см. расхождение о вопросах врача).
    """
    kid = new_patient(clinic, "m", 5)
    vid = booked(clinic, kid)
    clinic["nurse"].put(f"/api/visits/{vid}/forms/scr.onc", answers={f"o{i}": "no" for i in range(1, 8)})
    todo = {s["step"]: s for s in clinic["nurse"].get(f"/api/visits/{vid}/card")["todo"]}["screening"]
    onc = next(f for f in todo["forms"] if f["code"] == "scr.onc")
    assert onc["missing"] == ["o8", "o9", "o10"]
    form = forms_of(clinic["nurse"].get(f"/api/visits/{vid}/card"))["scr.onc"]["form"]
    asked = [f["code"] for f in form["fields"] if f["type"] == "yesno"]
    assert len(asked) == 15 and [asked.index(c) + 1 for c in onc["missing"]] == [8, 9, 10] and "онкогематолог" in ru(form["title"]).lower()


def test_screening_42_all_answered_nothing_is_missing(clinic):
    """screening.42 · строка 37 · PASS «all answered: every questionnaire is folded, nothing is missing»."""
    kid = new_patient(clinic, "m", 5)
    vid = booked(clinic, kid)
    clinic["nurse"].put(f"/api/visits/{vid}/forms/scr.onc", answers={f"o{i}": "no" for i in range(1, 11)}, finish=True)
    card = clinic["nurse"].get(f"/api/visits/{vid}/card")
    assert forms_of(card)["scr.onc"]["run"]["missing"] == [] and forms_of(card)["scr.onc"]["state"] == "done"
    assert "scr.onc" not in [f["code"] for s in card["todo"] for f in s["forms"]]


# ── Объективный статус по полу и возрасту ──

def _systems(c, sex, age):
    p, vid = to_doctor(c, sex=sex, age=age)
    item = forms_of(c["doctor"].get(f"/api/visits/{vid}/card"))["form.doctor.objective"]
    return {ru(fields_of(item)[code]["label"]) for code in item["run"]["visible"]}


def test_screening_43_woman_of_30_objective_status(clinic):
    """screening.43 · строка 23 · PASS «woman of 30: the objective status has the breasts and the gynaecological part, not the men's»."""
    s = _systems(clinic, "f", 30)
    assert "Молочные железы" in s and "Гинекологический осмотр (по показаниям)" in s and "Мочеполовая система (мужская)" not in s


def test_screening_44_man_of_66_objective_status(clinic):
    """screening.44 · строка 23 · PASS «man of 66: the genito-urinary system and cognition / falls, no breasts»."""
    s = _systems(clinic, "m", 66)
    assert "Мочеполовая система (мужская)" in s and "Когнитивные функции и риск падений" in s and "Молочные железы" not in s


def test_screening_45_boy_of_6_objective_status(clinic):
    """screening.45 · строка 23 · PASS «boy of 6: physical and psychomotor development»."""
    s = _systems(clinic, "m", 6)
    assert "Физическое и психомоторное развитие" in s and "Мочеполовая система (мужская)" not in s and "Молочные железы" not in s


# ── Детские нормы ЖВП ──

def _flags(c, sex, age, vit):
    p = new_patient(c, sex, age)
    vid = booked(c, p)
    c["nurse"].put(f"/api/visits/{vid}/forms/form.nurse.vitals", answers=vit)
    return {f["field"]: (f["level"], f["norm"]) for f in c["nurse"].get(f"/api/visits/{vid}/card")["flags"]}


def test_screening_46_child_of_5_norms(clinic):
    """screening.46 · строка 5 · PASS «a child of 5: pulse 130 is normal (the norm of 80–140), 70 is not; BP 135 is high for a child» (vcrit: hr 130 — '', hr 70 — wrn, rr 24 — '', sys 135 — wrn)."""
    assert _flags(clinic, "m", 5, {"hr": 130, "rr": 24, "sys": 135}) == {"sys": ("warn", "80–120")}
    assert _flags(clinic, "m", 5, {"hr": 70}) == {"hr": ("warn", "80–140")}


def test_screening_47_adult_pulse_130_is_above_the_norm(clinic):
    """screening.47 · строка 5 · PASS «an adult: pulse 130 is above the norm»."""
    f = _flags(clinic, "f", 30, {"hr": 130})
    assert set(f) == {"hr"} and f["hr"][0] in ("warn", "danger")


# ── Диагноз и группа риска у врача ──

def _doctor_at_dx(c):
    p, vid = to_doctor(c, given={"form.nurse.anthropometry": {"height": 170, "weight": 65}, "form.nurse.risk": GOOD})
    doctor_fill(c, vid)
    c["doctor"].post(f"/api/visits/{vid}/dx", 201, code="I10")
    return p, vid


def test_screening_49_diagnosis_comes_with_the_risk_group(clinic):
    """screening.49 · строка 28 · PASS «the right panel: the diagnosis set and the risk group» («Гипертоническая болезнь», «Группа риска»)."""
    p, vid = _doctor_at_dx(clinic)
    card = clinic["doctor"].get(f"/api/visits/{vid}/card")
    assert [(d["code"], "ипертенз" in ru(d["title"])) for d in card["dx"]] == [("I10", True)]
    g = group_of(clinic["doctor"], vid)
    assert g["proposed"] == 1 and len(g["groups"]) == 4 and all(ru(x["title"]) and ru(x["criteria"]) for x in g["groups"])


@diverges(D_GROUP_GATE)
def test_screening_50_group_is_not_confirmed_yet(clinic):
    """screening.50 · строка 28 · PASS «the group is not confirmed yet, but the button is active: the click on «Подтверждаете?» confirms it» (missOf «к плану»: группа не подтверждена)."""
    p, vid = _doctor_at_dx(clinic)
    assert group_of(clinic["doctor"], vid)["confirmed"] is None
    err = clinic["doctor"].post(f"/api/visits/{vid}/sign", 400)                         # без подтверждения дальше нельзя
    assert err["code"] == "visits.not_ready" and "visit.risk_group" in err["details"]["missing"]


def test_screening_51_doctor_can_change_the_group(clinic):
    """screening.51 · строка 28 · PASS «the doctor can change the group (in the right panel)» (группа 4, overridden)."""
    p, vid = _doctor_at_dx(clinic)
    g = clinic["doctor"].put(f"/api/visits/{vid}/risk-group", group=4)
    assert g["confirmed"] == 4 and g["proposed"] == 1
    ev = clinic["admin"].get(f"/api/audit?type=visits.risk_group_confirmed&obj=visit:{vid}")
    assert [e["payload"] for e in ev] == [{"group": 4, "proposed": 1, "changed": True}] and ev[0]["actor"]["display_name"] == "Aliyev Bobur"
    assert clinic["doctor"].put(f"/api/visits/{vid}/risk-group", 400, group=5)["code"] == "visits.bad_risk_group"


def test_screening_52_confirmation_confirms_the_group_and_opens_the_plan(clinic):
    """screening.52 · строка 28 · PASS «Подтверждаете?» → the group is confirmed and the plan opens»."""
    p, vid = _doctor_at_dx(clinic)
    proposed = group_of(clinic["doctor"], vid)["proposed"]
    g = clinic["doctor"].put(f"/api/visits/{vid}/risk-group", group=proposed)
    assert g["confirmed"] == proposed == 1
    saved = clinic["doctor"].put(f"/api/visits/{vid}/orders", items=[{"kind": "lab", "code": "oak"}])           # план открыт
    confirm_review(clinic["doctor"], vid)
    assert [o["code"] for o in saved] == ["oak"] and clinic["doctor"].post(f"/api/visits/{vid}/sign")["stage"] == "done"
    assert clinic["reg"].get(f"/api/patients/{p['id']}")["risk_group"] == 1                                    # подтверждённая группа — группа пациента


@missing(F_TEXT_GROUP, "номер подтверждённой группы в подписанной записи есть (risk_group); строки «Группа риска: N — …» в связном тексте нет")
def test_screening_53_record_of_the_visit_has_the_group(clinic):
    """screening.53 · строка 12 · PASS «the record of the visit has the group: Группа риска: N — Группа …»."""
    p, vid = _doctor_at_dx(clinic)
    clinic["doctor"].put(f"/api/visits/{vid}/risk-group", group=2)
    confirm_review(clinic["doctor"], vid)
    clinic["doctor"].post(f"/api/visits/{vid}/sign")
    rec = record(clinic, p)
    assert rec["risk_group"] == 2
    lines = [l for ls in text_of(rec).values() for l in ls]
    assert any(l.startswith("Группа риска: 2 — Группа низкого риска") for l in lines)


def test_screening_54_record_has_the_screening_results_and_the_gynaecological_anamnesis(clinic):
    """screening.54 · строка 36 · PASS «and the screening results and the gynaecological anamnesis: Скрининг — стенокардия … Акушерско-гинекологический анамнез …»."""
    gyn = {"g2": "no", "g1": "reg", "g4": "no", "g4n": 2, "g5n": 1, "g12": "no"}
    p, vid, _ = signed_visit(clinic, given={"scr.angina": {"a1": "yes", "a2": "yes", "a3": "yes", "a4": "no"}, "scr.gyn": gyn})
    rec = record(clinic, p)
    f = record_forms(rec)
    assert f["scr.angina"]["answers"] == {"a1": "yes", "a2": "yes", "a3": "yes", "a4": "no"} and "стенокарди" in ru(f["scr.angina"]["form"]["title"])
    assert [(a["level"], ru(a["value"])) for a in rec["attention"] if a["form"] == "scr.angina" and a["field"] is None] == [
        ("danger", "Положительный: подозрение на типичную стенокардию")]
    # В записи ответы медсестры (вопросы врача заполнены им отдельно — см. тесты ниже о разделе вопросов между ролями).
    assert {k: v for k, v in f["scr.gyn"]["answers"].items() if k in gyn} == gyn and ru(fields_of(f["scr.gyn"])["g5n"]["label"]) == "Родов"


# ── Гинекологический опросник поделён между медсестрой и врачом ──

GYN_NURSE = {"g2": "no", "g1": "reg", "g4": "no", "g4n": 2, "g5n": 1, "g12": "no"}
GYN_DOCTOR = ["g3", "g6", "g7", "g8", "g9", "g10", "g11"]


def test_screening_55_nurse_gynaecological_questionnaire_has_only_her_questions(clinic):
    """screening.55 · строка 10 · PASS «nurse: the gynaecological questionnaire has only her questions (cycle, menopause, pregnancy now, the number of pregnancies and births, contact bleeding): g1,g2,g4,g4n,g5n,g12»."""
    p = new_patient(clinic, "f", 30)
    item = forms_of(clinic["nurse"].get(f"/api/visits/{booked(clinic, p)}/card"))["scr.gyn"]
    hers = [f["code"] for f in item["form"]["fields"] if f.get("asks") == [NURSE] and f["type"] != "date"]
    assert sorted(hers) == ["g1", "g12", "g2", "g4", "g4n", "g5n"] and sorted(item["run"]["missing"]) == sorted(hers)


def test_screening_56_and_nothing_of_the_doctors(clinic):
    """screening.56 · строка 10 · PASS «and nothing of the doctor's (operations, chemo / radiation, hormone therapy, treatment of the cervix, contraception, abortion, sexual life, the last smear)».

    На сервере: эти вопросы помечены как вопросы врача и от медсестры не требуются; скрывает их клиент по этой пометке.
    """
    p = new_patient(clinic, "f", 30)
    item = forms_of(clinic["nurse"].get(f"/api/visits/{booked(clinic, p)}/card"))["scr.gyn"]
    doctors = {f["code"]: ru(f["label"]) for f in item["form"]["fields"] if f.get("asks") == [DOCTOR]}
    assert sorted(doctors) == sorted(GYN_DOCTOR + ["g_dt"]) and not set(doctors) & set(item["run"]["missing"])
    text = " ".join(doctors.values())
    for word in ("Химиотерапия", "гормонотерапии", "Лечение шейки матки", "гинекологические операции", "Контрацептив", "Медицинский аборт", "половой жизни", "последнего мазка"):
        assert word in text, word


def test_screening_57_doctors_questions_do_not_block_the_nurse(clinic):
    """screening.57 · строка 10 · PASS «nurse: with her questions answered the step is finished — the doctor's questions do not block her»."""
    p = new_patient(clinic, "f", 30)
    vid = booked(clinic, p)
    out = clinic["nurse"].put(f"/api/visits/{vid}/forms/scr.gyn", answers=GYN_NURSE, finish=True)
    assert out["state"] == "done" and out["run"]["missing"] == []
    assert "scr.gyn" not in [f["code"] for s in clinic["nurse"].get(f"/api/visits/{vid}/card")["todo"] for f in s["forms"]]


def test_screening_58_for_the_doctor_the_questionnaire_is_not_complete(clinic):
    """screening.58 · строка 10 · PASS «doctor: the gynaecological questionnaire is NOT complete for him until the rest is asked» (missOf: «Гинеколог…»)."""
    p, vid = to_doctor(clinic, given={"scr.gyn": GYN_NURSE})
    card = clinic["doctor"].get(f"/api/visits/{vid}/card")
    assert forms_of(card)["scr.gyn"]["run"]["missing"] == GYN_DOCTOR          # вопросы врача видны и не отвечены …
    todo = {f["code"]: f["missing"] for s in card["todo"] for f in s["forms"]}          # … значит, шаг не закрыт и подписать нельзя
    assert steps(card)["screening"]["complete"] is False and todo.get("scr.gyn") == GYN_DOCTOR


def test_screening_59_doctor_sees_the_whole_questionnaire_with_the_nurses_answers(clinic):
    """screening.59 · строка 10 · PASS «doctor: the whole questionnaire, the nurse's answers already in it: g1,g2,g3,g4,g4n,g5n,g6,g7,g8,g9,g10,g11,g12»."""
    p, vid = to_doctor(clinic, given={"scr.gyn": GYN_NURSE})
    item = forms_of(clinic["doctor"].get(f"/api/visits/{vid}/card"))["scr.gyn"]
    asked = sorted(c for c in item["run"]["visible"] if fields_of(item)[c]["type"] not in ("note", "date"))
    assert asked == sorted(["g1", "g2", "g3", "g4", "g4n", "g5n", "g6", "g7", "g8", "g9", "g10", "g11", "g12"])
    assert item["answers"] == GYN_NURSE and item["role"] == NURSE


def test_screening_60_doctors_questions_are_marked(clinic):
    """screening.60 · строка 10 · PASS «the doctor's questions are marked» (g8 — «…операции», значок врача)."""
    p, vid = to_doctor(clinic)
    f = fields_of(forms_of(clinic["doctor"].get(f"/api/visits/{vid}/card"))["scr.gyn"])
    assert f["g8"]["asks"] == [DOCTOR] and "операции" in ru(f["g8"]["label"]) and f["g1"]["asks"] == [NURSE]


def test_screening_61_answered_by_the_doctor_complete(clinic):
    """screening.61 · строка 10 · PASS «answered by the doctor: complete»."""
    p, vid = to_doctor(clinic, given={"scr.gyn": GYN_NURSE})
    out = clinic["doctor"].put(f"/api/visits/{vid}/forms/scr.gyn", answers={**GYN_NURSE, **{k: "no" for k in GYN_DOCTOR}}, finish=True)
    assert out["state"] == "done" and out["run"]["missing"] == []


def test_screening_62_record_has_the_gynaecological_anamnesis_with_the_doctors_answers(clinic):
    """screening.62 · строка 36 · PASS «the record has the gynaecological anamnesis with the doctor's answers: … контрацепция: нет … аборты: нет …»."""
    p, vid = to_doctor(clinic, given={"scr.gyn": GYN_NURSE})
    clinic["doctor"].put(f"/api/visits/{vid}/forms/scr.gyn", answers={**GYN_NURSE, **{k: "no" for k in GYN_DOCTOR}}, finish=True)
    doctor_fill(clinic, vid)
    clinic["doctor"].post(f"/api/visits/{vid}/dx", 201, code="I10")
    confirm_review(clinic["doctor"], vid)
    clinic["doctor"].post(f"/api/visits/{vid}/sign")
    a = record_forms(record(clinic, p))["scr.gyn"]["answers"]
    assert a["g7"] == "no" and a["g6"] == "no"           # контрацепция: нет; аборты: нет
