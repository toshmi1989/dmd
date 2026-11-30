"""Условие по полю другой формы визита: «кашель в жалобах — значит, осмотр дыхательной системы обязателен»."""
from dmd.modules.forms import engine
from dmd.modules.registry.service import _check_form

FORM = {"code": "form.t.exam", "version": 1, "fields": [
    {"code": "resp", "type": "choice", "required": False, "options": [{"code": "norm", "label": {"ru": "Норма"}}],
     "require_if": {"field": "form.t.complaints.cough", "eq": "yes"}}]}


def test_the_condition_reads_the_answer_of_another_form():
    assert engine.run(FORM, {}, {}, None, {"form.t.complaints.cough": "yes"})["missing"] == ["resp"]
    assert engine.run(FORM, {}, {}, None, {"form.t.complaints.cough": "no"})["missing"] == []
    assert engine.run(FORM, {}, {})["missing"] == []                       # без контекста условие не выполнено


def test_validator_lets_a_reference_to_another_form_pass():
    assert _check_form(FORM) == []
