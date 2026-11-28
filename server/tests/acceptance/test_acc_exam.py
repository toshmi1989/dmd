"""Эталонный сценарий Прототипа `dmed/tests/exam.js`: осмотр врача — порядок карточек, своя жалоба, эпидемиологический анамнез.

Строки реестра: 18, 19, 22, 36. Строка 34 (протокольные рекомендации) в реестре отнесена к `exam.js`, но ни одной проверки
на неё в этом файле Прототипа нет.
"""
import pytest
from _acc import *  # noqa: F401,F403
from _acc import _clock_at_t0, clinic, fresh_db  # noqa: F401

pytestmark = pytest.mark.real_descriptions

SCREEN_ONLY = [
    ("exam.07", 19, "клавиша Enter добавляет жалобу — ввод с клавиатуры"),
    ("exam.09", 22, "проверка-заглушка в Прототипе: условие с `|| true` (кнопка «Всё — нет»)"),
    ("exam.11", 22, "сводка свёрнутой карточки называет положительный фактор — строка-сводка на экране"),
]
OUT_OF_SCOPE = [("exam.16", "служебная: нет ошибок страницы")]

ORDER = ("порядок карточки врача: строка 18 и Прототип — тревожные признаки → жалобы → анамнез заболевания → анамнез жизни → эпиданамнез → "
         "измерения → скрининг → объективный статус; в card.doctor измерения и скрининг (блок медсестры) стоят ДО жалоб")


@diverges(ORDER)
def test_exam_01_cards_follow_the_rules_of_the_examination(clinic):
    """exam.01 · строка 18 · PASS «the cards follow the rules of the examination: Тревожные … → Жалобы → Анамнез заболевания → Анамнез жизни → Эпидемиологический → Измерения → Скрининг → Объективный»."""
    p, vid = to_doctor(clinic)
    card = clinic["doctor"].get(f"/api/visits/{vid}/card")
    pos, title = doctor_order(card), {s["code"]: ru(s["title"]) for s in card["steps"]}
    assert (title["complaints"], title["morbi"], title["vitae"], title["epid"]) == ("Жалобы", "Анамнез заболевания", "Анамнез жизни", "Эпидемиологический анамнез")
    assert title["screening"].startswith("Скрининг") and title["objective"].startswith("Объективный")
    seq = [pos[k] for k in ("form.nurse.triage", "complaints", "morbi", "vitae", "epid", "form.nurse.vitals", "screening", "objective")]
    assert seq == sorted(seq) and len(set(seq)) == len(seq), seq


@missing(F_DOC_FLAGS, "тревожные признаки врач видит в блоке медсестры только для просмотра (журнал переноса, разд. 6: «красные флаги врача — не запрошены»)")
def test_exam_02_first_card_holds_the_red_flags_only(clinic):
    """exam.02 · строка 18 · PASS «the first card holds the red flags only (the measurements are not there any more)»."""
    p, vid = to_doctor(clinic)
    first = next(s for s in clinic["doctor"].get(f"/api/visits/{vid}/card")["steps"] if s["forms"])
    assert first["readonly"] is False and [f["code"] for f in first["forms"]] == ["form.doctor.redflags"]
    assert not {"sys", "dia", "hr"} & set(fields_of(first["forms"][0]))


@missing(F_KIND)
def test_exam_03_repeated_visit_dynamics_come_right_after_the_red_flags(clinic):
    """exam.03 · строка 18 · PASS «repeated visit: the dynamics of the previous complaints come right after the red flags» (tri,rep,compl,am,av,epi,vit,scr,obj)."""
    p, _, _ = signed_visit(clinic, dgiven={"form.doctor.complaints": {"abd": "yes"}}, dx="K80.2")
    vid = to_doctor(clinic, p)[1]
    clinic["doctor"].put(f"/api/visits/{vid}/kind", value="repeated")
    codes = [s["code"] for s in clinic["doctor"].get(f"/api/visits/{vid}/card")["steps"]]
    assert codes.index("dynamics") + 1 == codes.index("complaints")


def test_exam_04_complaints_card_offers_an_own_complaint(clinic):
    """exam.04 · строка 19 · PASS «the complaints card offers «Своя жалоба»»."""
    p, vid = to_doctor(clinic)
    f = fields_of(forms_of(clinic["doctor"].get(f"/api/visits/{vid}/card"))["form.doctor.complaints"])
    assert f["other"]["type"] == "text" and "своими словами" in ru(f["other"]["label"]) and f["other"]["asks"] == [DOCTOR]


def test_exam_05_own_complaint_is_added_to_the_chosen_complaints(clinic):
    """exam.05 · строка 19 · PASS «the own complaint is added to the chosen complaints (with the usual onset / duration / dynamics)» («Боль при глотании справа»)."""
    p, vid = to_doctor(clinic)
    out = clinic["doctor"].put(f"/api/visits/{vid}/forms/form.doctor.complaints", answers={"other": "Боль при глотании справа"}, finish=True)
    assert out["state"] == "done"
    assert forms_of(clinic["doctor"].get(f"/api/visits/{vid}/card"))["form.doctor.complaints"]["answers"] == {"other": "Боль при глотании справа"}


def test_exam_06_own_complaint_goes_together_with_the_template_ones(clinic):
    """exam.06 · строка 19 · PASS «and goes together with the template ones» (своя жалоба + «боль в животе»)."""
    p, vid = to_doctor(clinic)
    clinic["doctor"].put(f"/api/visits/{vid}/forms/form.doctor.complaints", answers={"other": "Боль при глотании справа", "abd": "yes", "abd_ab_loc": "epigastric"}, finish=True)
    item = forms_of(clinic["doctor"].get(f"/api/visits/{vid}/card"))["form.doctor.complaints"]
    assert item["answers"] == {"other": "Боль при глотании справа", "abd": "yes", "abd_ab_loc": "epigastric"}
    assert "abd_ab_loc" in item["run"]["visible"] and "chest_onset" not in item["run"]["visible"]      # уточнения — только у выбранной жалобы


def test_exam_08_epidemiological_anamnesis_comes_after_the_life_anamnesis(clinic):
    """exam.08 · строка 22 · PASS «the epidemiological anamnesis card is open after the life anamnesis»."""
    p, vid = to_doctor(clinic)
    card = clinic["doctor"].get(f"/api/visits/{vid}/card")
    codes = [s["code"] for s in card["steps"]]
    assert codes.index("epid") == codes.index("vitae") + 1 and ru(steps(card)["epid"]["title"]) == "Эпидемиологический анамнез"


def test_exam_10_yes_at_the_journey_asks_where_and_when(clinic):
    """exam.10 · строка 22 · PASS «Да» at the journey asks where and when»."""
    p, vid = to_doctor(clinic)
    no = clinic["doctor"].put(f"/api/visits/{vid}/forms/form.doctor.epid", answers={"travel": "no"})["run"]
    yes = clinic["doctor"].put(f"/api/visits/{vid}/forms/form.doctor.epid", answers={"travel": "yes"})["run"]
    assert "travelwhere" not in no["visible"] and "travelwhere" in yes["visible"]
    f = fields_of(forms_of(clinic["doctor"].get(f"/api/visits/{vid}/card"))["form.doctor.epid"])
    assert ru(f["travelwhere"]["label"]) == "Куда и когда"


EPID = {"contact": "no", "fever": "no", "travel": "yes", "travelwhere": "Бухара, 12.11", "bites": "no", "food": "no", "parent": "no", "group": "no", "tb": "no"}


def test_exam_12_record_of_the_visit_has_the_epidemiological_anamnesis(clinic):
    """exam.12 · строка 22 · PASS «the record of the visit has the epidemiological anamnesis: … выявлено … Бухара, 12.11 … Отрицает …»."""
    p, vid, _ = signed_visit(clinic, dgiven={"form.doctor.epid": EPID})
    rec = record(clinic, p)
    f = record_forms(rec)["form.doctor.epid"]
    assert f["answers"] == EPID and f["state"] == "done" and f["role"] == DOCTOR
    fs = fields_of(f)
    assert "Выезд" in ru(fs["travel"]["label"]) and fs["travel"]["normal"] == "no"       # «выявлено» — ответ вне нормы; остальное «отрицает»
    assert [x["field"] for x in rec["attention"] if x["form"] == "form.doctor.epid"] == ["travel"]


def test_exam_13_epidemiological_anamnesis_is_in_the_section_of_the_anamnesis(clinic):
    """exam.13 · строка 36 · PASS «in the section of the anamnesis».

    В тексте записи Платформы раздел — на каждую форму; эпидемиологический анамнез стоит среди анамнезов: после анамнеза жизни,
    до объективного статуса.
    """
    p, vid, _ = signed_visit(clinic, dgiven={"form.doctor.epid": EPID})
    text = text_of(record(clinic, p))
    titles = list(text)
    i = titles.index("Эпидемиологический анамнез")
    assert titles[i - 1] == "Анамнез жизни" and titles[i + 1] == "Объективный статус"
    assert "Куда и когда: Бухара, 12.11" in text["Эпидемиологический анамнез"]
    assert "Выезд за 21 день (за пределы города / области, за рубеж): Да" in text["Эпидемиологический анамнез"]
    assert "Контакт с больным туберкулёзом: Нет" in text["Эпидемиологический анамнез"]


def test_exam_14_signed_card_keeps_the_texts_of_the_own_complaints(clinic):
    """exam.14 · строка 19 · PASS «the signed card keeps the texts of the own complaints (also in the stored copy)».

    В Прототипе своих жалоб две («Боль при глотании справа», «Жжение в горле»), каждая отдельной записью; в Платформе своя жалоба —
    одно текстовое поле, обе записаны в него.
    """
    own = "Боль при глотании справа; Жжение в горле"
    p, vid, done = signed_visit(clinic, dgiven={"form.doctor.complaints": {"other": own, "abd": "yes"}}, dx="K80.2")
    rec = record(clinic, p)
    assert record_forms(rec)["form.doctor.complaints"]["answers"] == {"other": own, "abd": "yes"}
    assert clinic["doctor"].put(f"/api/visits/{vid}/forms/form.doctor.complaints", 409, answers={"other": "x"})["code"] == "visits.signed"    # копия неизменяема


def test_exam_15_card_is_readable_where_the_complaint_is_not_known(clinic):
    """exam.15 · строка 19 · PASS «another computer (the complaint is not known there) still reads the card, the complaint is restored from the card».

    На сервере: подписанная запись несёт в себе снимок формы — вопрос и варианты лежат рядом с ответом, справочник для чтения не нужен.
    """
    p, vid, _ = signed_visit(clinic, dgiven={"form.doctor.complaints": {"other": "Боль при глотании справа", "abd": "yes", "abd_ab_loc": "epigastric"}}, dx="K80.2")
    h = clinic["doctor"].get(f"/api/visits/{to_doctor(clinic, p)[1]}/history")["items"][-1]
    f = record_forms(h["content"])["form.doctor.complaints"]
    fs = fields_of(f)
    assert h["intact"] is True and f["version"] == f["form"]["version"]
    assert ru(fs["other"]["label"]).startswith("Другая жалоба") and ru(fs["abd"]["label"]) == "Боль в животе"
    assert [ru(o["label"]) for o in fs["abd_ab_loc"]["options"] if o["code"] == f["answers"]["abd_ab_loc"]] == ["Эпигастрий"]
