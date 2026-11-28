"""Эталонный сценарий Прототипа `dmed/tests/abbr.js`: сокращения с подсказкой-расшифровкой.

Строка реестра: 38. На сервере — только справочник сокращений (`dict.abbr`), который получает клиент; подчёркивание,
всплывающая подсказка и её поведение — экран.
"""
import pytest
from _acc import *  # noqa: F401,F403
from _acc import _clock_at_t0, clinic, fresh_db  # noqa: F401

pytestmark = pytest.mark.real_descriptions

SCREEN_ONLY = [
    ("abbr.02", 38, "подчёркивание пунктиром и курсор «help» — стиль"),
    ("abbr.03", 38, "подсказка появляется при наведении"),
    ("abbr.05", 38, "подсказка исчезает вместе с мышью"),
    ("abbr.06", 38, "нажатие на сокращение нажимает кнопку-вариант вокруг него"),
    ("abbr.09", 38, "размечается и то, что нарисовано позже (окно визита)"),
    ("abbr.10", 38, "поля ввода, списки и печатный документ не размечаются"),
    ("abbr.11", 38, "пять перерисовок подряд — скорость отрисовки"),
]
OUT_OF_SCOPE = [("abbr.12", "служебная: нет ошибок страницы")]


def _abbr(c):
    return {i["abbr"]: i for i in describe(c["nurse"], "dict.abbr")["items"]}


def test_abbr_01_nsaid_among_the_allergens_is_an_abbreviation(clinic):
    """abbr.01 · строка 38 · PASS «НЯҚВ» among the allergens is marked as an abbreviation».

    На сервере: сокращение есть в справочнике, который клиент получает из реестра описаний (доступен медсестре).
    """
    a = _abbr(clinic)
    assert "НЯҚВ" in a and "НПВС" in a and len(a) >= 80


def test_abbr_04_expansion_in_uzbek_and_the_russian_one(clinic):
    """abbr.04 · строка 38 · PASS «Uzbek screen: the expansion in Uzbek and the Russian one below: НЯҚВ — Нестероид яллиғланишга қарши воситалар / Нестероидные противовоспалительные средства».

    Решение: ТЗ 8.2 — язык интерфейса узбекский, латиница (правила транслитерации — журнал переноса, разд. 5); в Прототипе расшифровка
    кириллицей. Русская расшифровка — без изменений.
    """
    it = _abbr(clinic)["НЯҚВ"]
    assert it["title"] == {"ru": "Нестероидные противовоспалительные средства", "uz": "Nesteroid yalligʻlanishga qarshi vositalar"}


def test_abbr_07_pinfl_is_an_abbreviation(clinic):
    """abbr.07 · строка 38 · PASS «the page of the doctor: «ПИНФЛ» in the header of the patient is marked»."""
    assert "ПИНФЛ" in {i["abbr"] for i in describe(clinic["doctor"], "dict.abbr")["items"]}


def test_abbr_08_russian_expansion_of_pinfl(clinic):
    """abbr.08 · строка 38 · PASS «Russian screen: the expansion in Russian first: Персональный идентификационный номер физического лица»."""
    assert _abbr(clinic)["ПИНФЛ"]["title"]["ru"] == "Персональный идентификационный номер физического лица"
