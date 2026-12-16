"""Эталонный сценарий Прототипа `dmed/tests/history.js`: история амбулаторных карт перед врачом и новый визит в окне.

Строка реестра: 16 (подробно — ТЗ 7.1 А). Большая часть проверок Прототипа — механика окна и вёрстка; на сервер переносится
состав и порядок истории, группировка, содержание сводки, сохранность черновика и случай «истории нет».
"""
from datetime import datetime, timezone

import pytest
from conftest import confirm_review
from _acc import *  # noqa: F401,F403
from _acc import _clock_at_t0, clinic, fresh_db  # noqa: F401

pytestmark = pytest.mark.real_descriptions

SCREEN_ONLY = [
    ("history.04", 16, "старые группы и их карты свёрнуты — состояние экрана (сервер отдаёт признак «целиком / свёрнута», он проверен в history.01)"),
    ("history.05", 16, "раскрытие группы на экране"),
    ("history.08", 16, "сводка «прилипает» рядом с картой при прокрутке — вёрстка"),
    ("history.09", 16, "в картах нет таблицы с данными пациента — вёрстка"),
    ("history.12", 16, "до нового визита на странице нет новой карты — состояние экрана"),
    ("history.13", 16, "новая карта — последняя на странице истории — вёрстка"),
    ("history.14", 16, "страница прокручивается к новой карте"),
    ("history.15", 16, "визит открывается в окне"),
    ("history.16", 16, "история остаётся на странице под окном"),
    ("history.17", 16, "окно перетаскивается"),
    ("history.20", 16, "нажатие не закрывает окно и историю"),
    ("history.21", 16, "окно сворачивается (сохранность введённого при сворачивании — history.18)"),
    ("history.22", 16, "«на всю страницу»"),
    ("history.23", 16, "и обратно в окно"),
]
OUT_OF_SCOPE = [
    ("history.10", "«Открыть анализы» у карты с результатами лаборатории — строки 39, 43"),
    ("history.11", "просмотр результатов лаборатории — строки 39, 43"),
    ("history.25", "служебная: нет ошибок страницы"),
]

# Восемь карт за семь лет: 2019 (три карты в разные месяцы), 2021, 2024, 2026 (три карты).
DATES = [(2019, 3, 5), (2019, 7, 12), (2019, 11, 20), (2021, 5, 14), (2024, 2, 9), (2026, 9, 3), (2026, 10, 15), (2026, 11, 20)]


@pytest.fixture(scope="module")
def long_history(clinic):
    """Пациент с восемью подписанными картами и новым визитом у врача. Карты подписываются «в прошлом» — часы сервера переводятся."""
    p = new_patient(clinic, "m", 52)
    for n, (y, m, d) in enumerate(DATES, 1):
        travel(datetime(y, m, d, 9, 0, tzinfo=timezone.utc))
        vid = booked(clinic, p, f"karta {n}")
        nurse_fill(clinic, vid)
        clinic["nurse"].post(f"/api/visits/{vid}/move", to="doctor")
        clinic["doctor"].post(f"/api/visits/{vid}/history/seen")
        doctor_fill(clinic, vid, {"form.doctor.complaints": {"abd": "yes"}})
        clinic["doctor"].post(f"/api/visits/{vid}/dx", 201, code="I10")
        clinic["doctor"].put(f"/api/visits/{vid}/orders", items=[{"kind": "lab", "code": "glu"}])
        confirm_review(clinic["doctor"], vid)
        clinic["doctor"].post(f"/api/visits/{vid}/sign")
    travel(T0)
    vid = booked(clinic, p, "yangi tashrif")
    nurse_fill(clinic, vid)
    clinic["nurse"].post(f"/api/visits/{vid}/move", to="doctor")
    return p, vid


def test_history_01_the_last_cards_are_open(clinic, long_history):
    """history.01 · строка 16 · PASS «the last 5 cards are open».

    Решение: ТЗ 7.1 А, п. 2 и п. 8 — целиком показываются ТРИ последние карты (значение по умолчанию, правится в конструкторе
    рабочего места); в Прототипе — пять.
    """
    h = clinic["doctor"].get(f"/api/visits/{long_history[1]}/history")
    assert h["full"] == 3 and [i["full"] for i in h["items"]] == [False] * 5 + [True] * 3


def test_history_02_the_open_ones_are_the_newest_from_the_old_to_the_new(clinic, long_history):
    """history.02 · строка 16 · PASS «the last 5 are the newest, from the old to the new: 36 / 40, … 40 / 40»."""
    items = clinic["doctor"].get(f"/api/visits/{long_history[1]}/history")["items"]
    assert [i["content"]["visit"]["purpose"] for i in items] == [f"karta {n}" for n in range(1, 9)]
    assert [i["signed_at"][:10] for i in items] == ["%04d-%02d-%02d" % d for d in DATES]
    assert [i["content"]["visit"]["purpose"] for i in items if i["full"]] == ["karta 6", "karta 7", "karta 8"]


def test_history_03_older_cards_are_grouped_by_year_oldest_first(clinic, long_history):
    """history.03 · строка 16 · PASS «the older cards are grouped by year, from the OLDEST year to the newest: 2019 …»."""
    items = clinic["doctor"].get(f"/api/visits/{long_history[1]}/history")["items"]
    years = [i["group"][:4] for i in items if not i["full"]]
    assert years == ["2019", "2019", "2019", "2021", "2024"] and years == sorted(years)


def test_history_06_a_year_with_many_cards_is_split_by_months(clinic, long_history):
    """history.06 · строка 16 · PASS «a year with many cards is split by months (oldest first)»."""
    items = clinic["doctor"].get(f"/api/visits/{long_history[1]}/history")["items"]
    assert [i["group"] for i in items if i["group"].startswith("2019")] == ["2019-03", "2019-07", "2019-11"]


def test_history_07_summary_has_who_saw_the_patient_complaints_diagnosis_orders(clinic, long_history):
    """history.07 · строка 16 · PASS «the summary has who saw the patient, complaints, diagnosis, orders» («Кто смотрел», «Жалобы», «Диагноз», «Назначения»)."""
    it = clinic["doctor"].get(f"/api/visits/{long_history[1]}/history")["items"][-1]
    c = it["content"]
    assert it["signature"]["signer_name"] == "Aliyev Bobur"                                          # кто смотрел
    compl = record_forms(c)["form.doctor.complaints"]
    assert compl["answers"] == {"abd": "yes"} and ru(fields_of(compl)["abd"]["label"]) == "Боль в животе"   # жалобы
    assert c["dx"] == [{"code": "I10", "kind": "main", "suspected": False, "clinical": None, "title": c["dx"][0]["title"]}] and "ипертенз" in ru(c["dx"][0]["title"])      # диагноз
    assert [(o["kind"], o["code"], ru(o["title"])) for o in c["orders"]] == [("lab", "glu", "Глюкоза крови натощак")]       # назначения
    assert it["intact"] is True


def test_history_18_what_is_entered_is_kept_at_once_as_a_draft(clinic):
    """history.18 · строка 16 · PASS «what is entered in the window appears in the new card at once (a draft, not signed)» («боль в животе», «ЧЕРНОВИК»)."""
    p, vid = to_doctor(clinic)
    assert clinic["doctor"].put(f"/api/visits/{vid}/forms/form.doctor.complaints", answers={"abd": "yes"})["state"] == "draft"
    card = clinic["doctor"].get(f"/api/visits/{vid}/card")           # перечитали — как после сворачивания окна
    item = forms_of(card)["form.doctor.complaints"]
    assert item["state"] == "draft" and item["answers"] == {"abd": "yes"} and ru(fields_of(item)["abd"]["label"]) == "Боль в животе"
    assert card["visit"]["signed"] is False and card["visit"]["document_id"] is None


def test_history_19_also_an_own_complaint(clinic):
    """history.19 · строка 16 · PASS «also an own complaint» («Тошнота по утрам»)."""
    p, vid = to_doctor(clinic)
    clinic["doctor"].put(f"/api/visits/{vid}/forms/form.doctor.complaints", answers={"abd": "yes", "other": "Тошнота по утрам"})
    item = forms_of(clinic["doctor"].get(f"/api/visits/{vid}/card"))["form.doctor.complaints"]
    assert item["state"] == "draft" and item["answers"] == {"abd": "yes", "other": "Тошнота по утрам"}


def test_history_24_a_patient_with_no_cards(clinic):
    """history.24 · строка 16 · PASS «a patient with no cards: no window (nothing to read in parallel)».

    На сервере: истории нет — просмотр не требуется, карта открывается сразу (ТЗ 7.1 А, п. 4).
    """
    p = new_patient(clinic)
    vid = booked(clinic, p)
    nurse_fill(clinic, vid)
    clinic["nurse"].post(f"/api/visits/{vid}/move", to="doctor")
    h = clinic["doctor"].get(f"/api/visits/{vid}/history")
    assert h == {"items": [], "full": 3, "required": False, "seen": False, "can_open": True}
    assert clinic["doctor"].get(f"/api/visits/{vid}/card")["visit"]["id"] == vid
