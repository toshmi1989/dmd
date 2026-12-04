"""Запись визита так, как пишет врач (docs/20, раздел 1): фразы вместо «Поле: значение»."""
import json
from pathlib import Path

from dmd.modules.visits.record import form_lines

ROOT = Path(__file__).resolve().parents[2] / "descriptions" / "forms"


def form(code: str) -> dict:
    return json.loads((ROOT / f"{code}.json").read_text())


def lines(code, answers, lang="ru", calc=None):
    return form_lines(code, form(code), answers, calc or {}, lang)


def test_complaints_read_as_one_sentence_with_temperature_duration_and_sputum():
    t = lines("form.doctor.complaints", {"cough": "yes", "cough_cough_t": "wet", "cough_sput": "purulent", "cough_dur": "d4_7", "cough_dyn": "worse",
                                         "fever": "yes", "fever_temp": "t38_39", "weak": "yes", "weak_int": "moderate", "chest": "yes", "chest_ch_irr": "none"})
    assert t == ["Слабость умеренной интенсивности; повышение температуры до 38–39 °C; боль в груди; кашель с мокротой (гнойная), в течение 4–7 дней, с нарастанием."]
    assert lines("form.doctor.complaints", {"none": "yes"}) == ["Жалоб нет."]
    assert lines("form.doctor.complaints", {"fever": "yes", "fever_temp": "t39plus"}, "uz") == ["Isitma 39 °C dan yuqori."]


def test_vitals_in_one_line_with_blood_pressure_as_a_fraction():
    t = lines("form.nurse.vitals", {"sys": 140, "dia": 90, "hr": 88, "temp": 38.4, "tmeth": "axillary", "spo2": 96})
    assert t == ["АД 140/90 mm Hg, пульс 88 /min, температура 38,4 °C (подмышечно), SpO₂ 96 %."]
    assert lines("form.nurse.anthropometry", {"height": 170, "weight": 82}, calc={"bmi": 28.4}) == ["Рост 170 cm, вес 82 kg, ИМТ 28,4 kg/m²."]


def test_objective_status_lists_normal_systems_once_and_each_changed_system_with_findings():
    t = lines("form.doctor.objective", {"state": "moderate", "cons": "clear", "skin": "norm", "cv": "norm", "endo": "nd",
                                        "resp": "path", "resp_f": ["harsh", "wet_rales"], "resp_note": "справа ниже угла лопатки"})
    assert t[0] == "Общее состояние средней тяжести, сознание ясное."
    assert t[1].startswith("Дыхательная система: ") and t[1].endswith("справа ниже угла лопатки.")
    assert t[2] == "Без патологии: кожа и слизистые, сердечно-сосудистая система." and t[3] == "Не осматривалось: эндокринная система."


def test_negative_history_is_one_phrase_and_positives_are_named():
    no = {k: "no" for k in ("contact", "fever", "travel", "bites", "food", "parent", "group", "tb")}
    assert lines("form.doctor.epid", no) == ["Эпидемиологический анамнез не отягощён."]
    t = lines("form.doctor.epid", {**no, "travel": "yes", "travelwhere": "Самарканд"})[0]
    assert t.startswith("Выезд за 21 день — да") and "Самарканд" in t and t.endswith("остальное отрицает.")
    flags = {f"rf_{k}": "no" for k in ("chest", "dysp", "faint")}
    assert lines("form.nurse.triage", flags)[0] == "Тревожных признаков нет."
    assert lines("form.nurse.triage", {**flags, "rf_chest": "yes"})[0] == "Тревожные признаки: боль в груди."


def test_physical_exam_reads_like_auscultation_and_other_forms_use_the_generic_rule():
    t = lines("form.doctor.physical", {"resp_br": "hard", "resp_ra": ["wetf"], "resp_side": ["r"], "resp_zone": ["low"], "cv_to": "clear"})
    assert t == ["Лёгкие: дыхание жёсткое, хрипы влажные мелкопузырчатые справа в нижних отделах.", "Сердце: тоны ясные."]
    assert lines("form.doctor.physical", {"resp_ra": ["no"], "resp_side": ["r"]}) == ["Лёгкие: хрипов нет."]       # «где» без хрипов не пишется
    assert lines("form.doctor.morbi", {"ep": "repeat", "cause": ["stress", "exertion"]})[0].startswith("Эпизод — ")
    assert lines("form.doctor.outcome", {"next": "2026-12-10"}) == ["Дата следующего осмотра — 10.12.2026."]


def test_questionnaires_do_not_list_every_no():
    f = form("scr.breast")
    no = {x["code"]: "no" for x in f["fields"] if x["type"] == "yesno"}
    assert form_lines("scr.breast", f, no, {}, "ru") == ["На все вопросы — нет."]
    one = {**no, "b2": "yes"}
    assert form_lines("scr.breast", f, one, {}, "uz") == ["Sut bezida operatsiya boʻlganmi? — ha; qolgan savollarga — yoʻq."]


def test_unit_words_are_written_in_the_language_of_the_record():
    f = form("form.nurse.risk")
    code = next(x["code"] for x in f["fields"] if x.get("unit") == "years")
    assert any("лет" in ln for ln in form_lines("form.nurse.risk", f, {code: 12}, {}, "ru"))
    assert any("12 yil" in ln for ln in form_lines("form.nurse.risk", f, {code: 12}, {}, "uz"))


def test_sections_follow_the_doctor_not_the_order_of_the_cards():
    from dmd.modules.visits.record import doctor_rank
    cards = ["form.nurse.purpose", "form.nurse.triage", "form.nurse.vitals", "form.nurse.risk", "scr.cvd", "form.doctor.complaints",
             "form.doctor.morbi", "form.doctor.vitae", "form.doctor.epid", "form.doctor.objective", "form.doctor.physical", "form.doctor.outcome"]
    assert sorted(cards, key=doctor_rank) == ["form.nurse.purpose", "form.doctor.complaints", "form.doctor.morbi", "form.doctor.vitae", "form.nurse.risk",
                                              "form.doctor.epid", "form.nurse.triage", "form.nurse.vitals", "form.doctor.objective",
                                              "form.doctor.physical", "scr.cvd", "form.doctor.outcome"]
