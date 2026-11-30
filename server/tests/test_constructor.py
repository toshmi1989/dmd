"""Конструктор (этап 4): черновик → проверка связок → публикация пакетом с комментарием → откат; анализ влияния; сравнение версий; песочница."""
import copy
import sys
sys.path.insert(0, "tests/acceptance")
import pytest
from _acc import *  # noqa: F401,F403
from _acc import _clock_at_t0, clinic, fresh_db  # noqa: F401

pytestmark = pytest.mark.real_descriptions
FORM = "form.nurse.anthropometry"


def _pkg(c, title="Подпись роста"):
    return c["admin"].post("/api/constructor/packages", 201, title=title)["id"]


def _current(c, code):
    return c["admin"].get(f"/api/descriptions/{code}")["content"]


def _relabel(c, code, field, text):
    d = copy.deepcopy(_current(c, code))
    next(f for f in d["fields"] if f["code"] == field)["label"] = {"ru": text, "uz": text + " (uz)"}
    return d


def test_a_draft_is_invisible_until_the_package_is_published_with_a_comment(clinic):
    before = _current(clinic, FORM)["version"]
    pid = _pkg(clinic)
    clinic["admin"].put(f"/api/constructor/packages/{pid}/drafts/{FORM}", content=_relabel(clinic, FORM, "height", "Рост пациента"))
    assert _current(clinic, FORM)["version"] == before                                              # рабочие места видят прежнее
    assert clinic["admin"].post(f"/api/constructor/packages/{pid}/check")["ok"] is True
    assert clinic["admin"].post(f"/api/constructor/packages/{pid}/publish", 400, comment="  ")["code"] == "constructor.comment_required"
    out = clinic["admin"].post(f"/api/constructor/packages/{pid}/publish", comment="Уточнили подпись")
    assert out["state"] == "published" and out["result"] == {FORM: [before, before + 1]}
    now = clinic["admin"].get(f"/api/descriptions/{FORM}")
    assert now["content"]["version"] == before + 1 and next(f for f in now["content"]["fields"] if f["code"] == "height")["label"]["ru"] == "Рост пациента"
    assert clinic["admin"].put(f"/api/constructor/packages/{pid}/drafts/{FORM}", 409, content=now["content"])["code"] == "constructor.package_closed"


def test_a_field_cannot_be_deleted_or_change_its_type(clinic):
    pid = _pkg(clinic, "Сломать форму")
    d = copy.deepcopy(_current(clinic, FORM))
    d["fields"] = [f for f in d["fields"] if f["code"] != "waist"]
    next(f for f in d["fields"] if f["code"] == "weight")["type"] = "text"
    clinic["admin"].put(f"/api/constructor/packages/{pid}/drafts/{FORM}", content=d)
    rep = clinic["admin"].post(f"/api/constructor/packages/{pid}/check")
    errs = " | ".join(rep["items"][0]["errors"])
    assert rep["ok"] is False and "«waist» нельзя удалить" in errs and "«weight» нельзя менять тип" in errs
    assert clinic["admin"].post(f"/api/constructor/packages/{pid}/publish", 400, comment="x")["code"] == "constructor.check_failed"


def test_a_dangling_reference_and_a_failing_rule_example_block_the_package(clinic):
    pid = _pkg(clinic, "Связки")
    card = copy.deepcopy(_current(clinic, "card.nurse"))
    card["steps"][0]["forms"] = ["form.nurse.ghost"]
    clinic["admin"].put(f"/api/constructor/packages/{pid}/drafts/card.nurse", content=card)
    rule = copy.deepcopy(_current(clinic, "rule.suggest.exam.murmur"))
    rule["tests"][0]["expect"] = False
    clinic["admin"].put(f"/api/constructor/packages/{pid}/drafts/rule.suggest.exam.murmur", content=rule)
    rep = clinic["admin"].post(f"/api/constructor/packages/{pid}/check")
    by = {i["code"]: " | ".join(i["errors"]) for i in rep["items"]}
    assert "form «form.nurse.ghost» не существует" in by["card.nurse"] and "пример 1 правила не прошёл" in by["rule.suggest.exam.murmur"]


def test_removing_what_others_use_is_reported_as_broken_dependents(clinic):
    pid = _pkg(clinic, "Убрать роль")
    role = copy.deepcopy(_current(clinic, "role.nurse"))
    role["workplace"] = "wp.nurse"
    # правка формы, на поле которой ссылаются другие: влияние показано до публикации
    clinic["admin"].put(f"/api/constructor/packages/{pid}/drafts/form.nurse.risk", content=_current(clinic, "form.nurse.risk"))
    items = clinic["admin"].post(f"/api/constructor/packages/{pid}/check")["items"]
    assert {"card.nurse", "card.doctor", "form.doctor.vitae"} <= {x["code"] for x in items[0]["affected"]}
    imp = clinic["admin"].get("/api/constructor/impact?target=form.nurse.risk.smoke")
    assert "form.doctor.vitae" in {x["code"] for x in imp}


def test_missing_uzbek_text_blocks_publication(clinic):
    pid = _pkg(clinic, "Без узбекского")
    d = copy.deepcopy(_current(clinic, FORM))
    next(f for f in d["fields"] if f["code"] == "height")["label"] = {"ru": "Рост", "uz": ""}
    clinic["admin"].put(f"/api/constructor/packages/{pid}/drafts/{FORM}", content=d)
    errs = " | ".join(clinic["admin"].post(f"/api/constructor/packages/{pid}/check")["items"][0]["errors"])
    assert "нет узбекского текста" in errs


def test_rollback_restores_the_previous_package_as_new_versions_and_keeps_the_history(clinic):
    start = _current(clinic, "form.nurse.glucose")
    pid = _pkg(clinic, "Подпись глюкозы")
    clinic["admin"].put(f"/api/constructor/packages/{pid}/drafts/form.nurse.glucose", content=_relabel(clinic, "form.nurse.glucose", "gst", "Глюкоза: показание"))
    clinic["admin"].post(f"/api/constructor/packages/{pid}/publish", comment="Правка подписи")
    assert next(f for f in _current(clinic, "form.nurse.glucose")["fields"] if f["code"] == "gst")["label"]["ru"] == "Глюкоза: показание"
    back = clinic["admin"].post(f"/api/constructor/packages/{pid}/rollback", comment="Не то написали")
    now = _current(clinic, "form.nurse.glucose")
    assert now["version"] == start["version"] + 2 and next(f for f in now["fields"] if f["code"] == "gst")["label"] == next(f for f in start["fields"] if f["code"] == "gst")["label"]
    assert back["rollback_of"] == pid and [p["state"] for p in clinic["admin"].get("/api/constructor/packages") if p["id"] == pid] == ["rolled_back"]
    versions = [h["version"] for h in clinic["admin"].get("/api/descriptions/form.nurse.glucose")["history"]]
    assert versions[:3] == [start["version"] + 2, start["version"] + 1, start["version"]]          # старые версии на месте
    assert clinic["admin"].post(f"/api/constructor/packages/{pid}/rollback", 409, comment="ещё раз")["code"] == "constructor.not_published"


def test_the_diff_shows_what_changed(clinic):
    cur = _current(clinic, FORM)["version"]
    pid = _pkg(clinic, "Для сравнения")
    clinic["admin"].put(f"/api/constructor/packages/{pid}/drafts/{FORM}", content=_relabel(clinic, FORM, "weight", "Масса тела"))
    clinic["admin"].post(f"/api/constructor/packages/{pid}/publish", comment="Масса тела")
    changes = clinic["admin"].get(f"/api/constructor/diff?code={FORM}&v_from={cur}&v_to={cur + 1}")
    assert any(c["path"] == "/fields/weight/label/ru" and c["after"] == "Масса тела" for c in changes)


def test_the_sandbox_runs_a_draft_form_as_a_role_without_publishing(clinic):
    pid = _pkg(clinic, "Песочница")
    d = copy.deepcopy(_current(clinic, "form.nurse.vitals"))
    clinic["admin"].put(f"/api/constructor/packages/{pid}/drafts/form.nurse.vitals", content=d)
    out = clinic["admin"].post(f"/api/constructor/packages/{pid}/preview", code="form.nurse.vitals", answers={"sys": 150}, patient={"sex": "m", "age": 50, "age_months": 600}, role="role.nurse")
    assert "sys" in out["visible"] and out["complete"] is False and out["applies"] is True


def test_only_the_methodist_and_the_administrator_use_the_constructor(clinic):
    assert clinic["nurse"].get("/api/constructor/packages", 403)["code"] == "access.denied"
    assert clinic["doctor"].post("/api/constructor/packages", 403, title="x")["code"] == "access.denied"


def test_the_question_bank_is_edited_in_one_place_and_the_change_reaches_the_form_after_publication(clinic):
    bank = clinic["admin"].get("/api/constructor/bank")
    row = next(r for r in bank["rows"] if r["form"] == "form.nurse.risk" and r["field"] == "act")
    assert "role.nurse" in row["asks"] and "role.family_doctor" in row["sees"]
    assert {r["code"] for r in bank["roles"]} >= {"role.nurse", "role.family_doctor"}
    pid = _pkg(clinic, "Кто спрашивает про активность")
    clinic["admin"].post(f"/api/constructor/packages/{pid}/bank", changes=[{"form": "form.nurse.risk", "field": "act", "asks": ["role.nurse", "role.patronage_nurse"], "sees": ["role.family_doctor"]}])
    assert clinic["admin"].post(f"/api/constructor/packages/{pid}/check")["ok"] is True
    clinic["admin"].post(f"/api/constructor/packages/{pid}/publish", comment="Патронажная медсестра тоже спрашивает")
    f = next(f for f in _current(clinic, "form.nurse.risk")["fields"] if f["code"] == "act")
    assert f["asks"] == ["role.nurse", "role.patronage_nurse"]
    assert clinic["admin"].post(f"/api/constructor/packages/{_pkg(clinic, 'x')}/bank", 400, changes=[{"form": "form.nurse.risk", "field": "act", "asks": ["role.ghost"]}])["code"] == "constructor.unknown_role"


def test_the_links_panel_and_the_basis_report_are_built_from_the_descriptions(clinic):
    panel = clinic["admin"].get("/api/constructor/links")
    assert panel["summary"]["red"] == 0 and panel["summary"]["green"] > 50
    node = next(n for n in panel["nodes"] if n["code"] == "form.nurse.risk")
    assert {"card.nurse", "form.doctor.vitae"} <= set(node["used_by"]) and node["status"] == "green"
    rep = clinic["admin"].get("/api/constructor/basis")
    assert rep["total"] > 100 and rep["by_kind"]["form"] and all("code" in x for x in rep["undetermined"])
