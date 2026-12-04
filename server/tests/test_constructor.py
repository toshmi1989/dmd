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


def _put(c, pid, d):
    c["admin"].put(f"/api/constructor/packages/{pid}/drafts/{d['code']}", content=d)


def test_a_field_is_retired_not_deleted_and_disappears_from_new_visits(clinic):
    pid = _pkg(clinic, "Вывести поле")
    d = copy.deepcopy(_current(clinic, FORM))
    free = next(f["code"] for f in d["fields"] if f["type"] not in ("section", "note") and not clinic["admin"].get(f"/api/constructor/impact?target={FORM}.{f['code']}"))
    next(f for f in d["fields"] if f["code"] == free)["retired"] = True
    _put(clinic, pid, d)
    rep = clinic["admin"].post(f"/api/constructor/packages/{pid}/check")
    assert rep["ok"] is True, (rep["items"][0]["errors"], rep["scenarios"])
    clinic["admin"].post(f"/api/constructor/packages/{pid}/publish", comment="Талию больше не меряем")
    from dmd.modules.forms import contract as forms
    assert free not in forms.run(_current(clinic, FORM), {}, {})["visible"]


def test_a_field_used_by_others_cannot_be_retired(clinic):
    pid = _pkg(clinic, "Вывести занятое")
    form = "form.nurse.risk"
    used = next(n for n in clinic["admin"].get("/api/constructor/links")["nodes"] if n["code"] == form)["used_by"]
    assert used
    d = copy.deepcopy(_current(clinic, form))
    # поле, на которое ссылаются соседи
    target = next(f["code"] for f in d["fields"] if clinic["admin"].get(f"/api/constructor/impact?target={form}.{f['code']}"))
    next(f for f in d["fields"] if f["code"] == target)["retired"] = True
    _put(clinic, pid, d)
    rep = clinic["admin"].post(f"/api/constructor/packages/{pid}/check")
    assert rep["ok"] is False and "нельзя вывести из использования" in " ".join(rep["items"][0]["errors"])


def test_an_element_without_a_basis_is_not_published(clinic):
    pid = _pkg(clinic, "Без основания")
    d = copy.deepcopy(_current(clinic, FORM))
    d.pop("basis", None)
    _put(clinic, pid, d)
    assert "нет основания" in " ".join(clinic["admin"].post(f"/api/constructor/packages/{pid}/check")["items"][0]["errors"])
    d["basis"] = {"state": "institution_decision"}
    _put(clinic, pid, d)
    assert "напишите, кем и почему" in " ".join(clinic["admin"].post(f"/api/constructor/packages/{pid}/check")["items"][0]["errors"])
    d["basis"] = {"state": "institution_decision", "note": "Решение главного врача, протокол № 3"}
    _put(clinic, pid, d)
    assert clinic["admin"].post(f"/api/constructor/packages/{pid}/check")["ok"] is True


def test_form_examples_are_reference_scenarios_that_block_a_broken_change(clinic):
    pid = _pkg(clinic, "Примеры формы")
    d = copy.deepcopy(_current(clinic, FORM))
    from dmd.modules.forms import contract as forms
    seen = forms.run(d, {}, {})["visible"][0]
    d["tests"] = [{"given": {}, "expect": {"hidden": [seen]}}]            # видимое поле названо скрытым: пример неверный
    _put(clinic, pid, d)
    rep = clinic["admin"].post(f"/api/constructor/packages/{pid}/check")
    assert rep["ok"] is False and "пример 1 формы не прошёл" in " ".join(rep["items"][0]["errors"])


def test_publication_by_schedule_warns_users_and_runs_when_due(clinic):
    from datetime import timedelta
    from dmd.core import clock
    from dmd.core.db import session_scope
    from dmd.modules.registry import constructor
    before = _current(clinic, FORM)["version"]
    pid = _pkg(clinic, "По расписанию")
    clinic["admin"].put(f"/api/constructor/packages/{pid}/drafts/{FORM}", content=_relabel(clinic, FORM, "height", "Рост (по расписанию)"))
    at = clock.now() + timedelta(minutes=30)
    out = clinic["admin"].post(f"/api/constructor/packages/{pid}/schedule", notice_minutes=10, comment="Вне приёма", at=at.isoformat())
    assert out["scheduled_at"] and clinic["admin"].put(f"/api/constructor/packages/{pid}/drafts/{FORM}", 409, content=_current(clinic, FORM))["code"] == "constructor.scheduled"
    assert clinic["admin"].get("/api/constructor/notices") == []                          # до срока предупреждения — тихо
    clock.set_now(at - timedelta(minutes=5))
    assert [n["minutes"] for n in clinic["admin"].get("/api/constructor/notices")] == [5]
    with session_scope() as db:
        assert constructor.run_due(db) == []                                              # час ещё не настал
    assert _current(clinic, FORM)["version"] == before
    clock.set_now(at + timedelta(minutes=1))
    with session_scope() as db:
        assert constructor.run_due(db) == [pid]
    assert _current(clinic, FORM)["version"] == before + 1
    assert clinic["admin"].get(f"/api/constructor/packages/{pid}")["state"] == "published"


def test_the_acts_registry_gives_a_coverage_report(clinic):
    cov = clinic["admin"].get("/api/constructor/coverage")
    assert cov["total"] == 64 and 0 < cov["uncovered"] < 64 and cov["acts"]
    covered = next(r for r in cov["requirements"] if r["covered"])
    assert covered["covered_by"] and not covered["missing"]
    assert sum(cov["by_state"].values()) > 100


def test_a_route_with_an_unreachable_stage_or_a_dead_end_is_blocked_and_a_valid_change_is_published(clinic):
    code = "route.clinic.visit"
    pid = _pkg(clinic, "Маршрут")
    d = copy.deepcopy(_current(clinic, code))
    d["stages"].insert(-1, "waiting")                         # этап без входа и без выхода
    _put(clinic, pid, d)
    errs = " | ".join(clinic["admin"].post(f"/api/constructor/packages/{pid}/check")["items"][0]["errors"])
    assert "«waiting» недостижим" in errs and "«waiting» — тупик" in errs
    d = copy.deepcopy(_current(clinic, code))
    next(t for t in d["transitions"] if t["from"] == "nurse" and t["to"] == "doctor")["sla_minutes"] = 25
    _put(clinic, pid, d)
    rep = clinic["admin"].post(f"/api/constructor/packages/{pid}/check")
    assert rep["ok"] is True, (rep["items"][0]["errors"], rep["scenarios"])
    clinic["admin"].post(f"/api/constructor/packages/{pid}/publish", comment="Срок ожидания врача — 25 минут")
    now = _current(clinic, code)
    assert next(t for t in now["transitions"] if t["from"] == "nurse" and t["to"] == "doctor")["sla_minutes"] == 25


def test_reference_scenarios_run_on_every_package_and_block_a_rule_that_breaks_them(clinic):
    code = "rule.progn.dm2"
    pid = _pkg(clinic, "Порог ИМТ")
    d = copy.deepcopy(_current(clinic, code))
    bmi = d["when"]                                            # порог FINDRISC
    bmi["gte"] = 20                                            # правило перестало срабатывать на 12 баллах
    _put(clinic, pid, d)
    rep = clinic["admin"].post(f"/api/constructor/packages/{pid}/check")
    bad = {s["code"]: s["errors"] for s in rep["scenarios"] if s["errors"]}
    assert rep["ok"] is False and rep["scenarios_run"] >= 6 and "правило «rule.progn.dm2» должно сработать" in " ".join(bad["scn.dm2_risk"])
    assert clinic["admin"].post(f"/api/constructor/packages/{pid}/publish", 400, comment="x")["code"] == "constructor.check_failed"
    bmi["gte"] = 11                                            # безопасная правка порога проходит все сценарии
    _put(clinic, pid, d)
    assert clinic["admin"].post(f"/api/constructor/packages/{pid}/check")["ok"] is True


def test_the_rules_sandbox_shows_what_fires_on_given_facts_including_drafts(clinic):
    pid = _pkg(clinic, "Песочница правил")
    facts = {"given": {"bmi": 31.2, "form.nurse.risk.fdm": "yes", "form.nurse.anthropometry.waist": 92}, "patient": {"sex": "f", "age": 45}}
    fired = {r["code"] for r in clinic["admin"].post(f"/api/constructor/packages/{pid}/rules/run", **facts)["fired"]}
    assert {"rule.progn.dm2", "rule.dx.obesity"} <= fired
    d = copy.deepcopy(_current(clinic, "rule.dx.obesity"))
    d["when"] = {"patient": "age", "gte": 200}
    _put(clinic, pid, d)
    fired = {r["code"] for r in clinic["admin"].post(f"/api/constructor/packages/{pid}/rules/run", **facts)["fired"]}
    assert "rule.dx.obesity" not in fired and "rule.progn.dm2" in fired


def test_a_rule_that_a_scenario_relies_on_cannot_be_removed_silently(clinic):
    imp = clinic["admin"].get("/api/constructor/impact?target=rule.progn.dm2")
    assert any(x["code"] == "scn.dm2_risk" for x in imp)


def test_a_notification_is_data_validated_against_the_event_and_previewed(clinic):
    code = "ntf.booking.created"
    pid = _pkg(clinic, "Текст записи")
    d = copy.deepcopy(_current(clinic, code))
    d["text"] = {"ru": "Вы записаны к {doctor} на {day}.", "uz": "Siz {doctor} ga {day} yozildingiz."}
    _put(clinic, pid, d)
    rep = clinic["admin"].post(f"/api/constructor/packages/{pid}/check")
    assert rep["ok"] is False and "«{doctor}»" in " ".join(rep["items"][0]["errors"])
    d["text"] = {"ru": "Запись на {day}, {time} — ждём вас!", "uz": "{day}, {time} ga yozildingiz — kutamiz!"}
    _put(clinic, pid, d)
    assert clinic["admin"].post(f"/api/constructor/packages/{pid}/check")["ok"] is True
    pv = clinic["admin"].post(f"/api/constructor/packages/{pid}/notices/preview", code=code, payload={"day": "2026-12-01", "time": "09:30", "patient_id": "p"})
    assert pv["ru"] == "Запись на 2026-12-01, 09:30 — ждём вас!" and pv["would_send"] is True
    unknown = copy.deepcopy(d)
    unknown["event"] = "visits.nothing"
    _put(clinic, pid, unknown)
    assert "не описано в dict.events" in " ".join(clinic["admin"].post(f"/api/constructor/packages/{pid}/check")["items"][0]["errors"])


def test_a_print_form_is_data_previewed_on_a_signed_visit_and_printed_from_it(clinic):
    from _acc import signed_visit
    p, vid, _ = signed_visit(clinic, dx="I10", orders=[("lab", "glu")] if False else ())
    prints = clinic["doctor"].get(f"/api/visits/{vid}/prints")
    assert {x["code"] for x in prints} == {"doc.visit_record", "doc.referral", "doc.rx"}
    card = clinic["doctor"].get(f"/api/visits/{vid}/print/doc.visit_record?lang=ru")
    texts = " ".join(b.get("text", "") + " ".join(b.get("lines", [])) for b in card["blocks"])
    assert p["full_name"] in texts and "Подписано:" in texts and any(b["type"] == "section" for b in card["blocks"])
    # шаблон: правка в черновике, ошибка подстановки блокирует, предпросмотр на тестовом документе
    pid = _pkg(clinic, "Печатная форма")
    d = copy.deepcopy(_current(clinic, "doc.visit_record"))
    d["blocks"][1]["text"] = {"ru": "Пациент: {patient.name}", "uz": "Bemor: {patient.name}"}
    _put(clinic, pid, d)
    assert "«{patient.name}»" in " ".join(clinic["admin"].post(f"/api/constructor/packages/{pid}/check")["items"][0]["errors"])
    d["blocks"][1]["text"] = {"ru": "ФИО: {patient.full_name}", "uz": "FISH: {patient.full_name}"}
    _put(clinic, pid, d)
    assert clinic["admin"].post(f"/api/constructor/packages/{pid}/check")["ok"] is True
    sample = clinic["admin"].get("/api/constructor/sample-documents")[0]["id"]
    pv = clinic["admin"].post(f"/api/constructor/packages/{pid}/documents/preview", code="doc.visit_record", document_id=sample, lang="ru")
    assert any(b.get("text", "").startswith("ФИО:") for b in pv["blocks"])


def test_a_locked_form_is_changed_only_by_the_network_administrator(clinic):
    pid = _pkg(clinic, "Рецепт")
    d = copy.deepcopy(_current(clinic, "doc.rx"))
    d["blocks"][0]["text"] = {"ru": "Рецепт №", "uz": "Retsept №"}
    _put(clinic, pid, d)
    assert d["locked"] is True
    from dmd.core.db import session_scope
    from dmd.modules.registry import constructor
    with session_scope() as db:                                      # пакет с утверждённой формой требует права registry.locked — его нет у методиста
        assert constructor.locked_codes(db, constructor._pkg(db, pid)) == ["doc.rx"]
        other = constructor.create(db, constructor.events.Actor.system(), "обычный")
        constructor.save_draft(db, other, "doc.visit_record", _current(clinic, "doc.visit_record"))
        assert constructor.locked_codes(db, other) == []
    assert clinic["admin"].post(f"/api/constructor/packages/{pid}/check")["ok"] is True
    assert clinic["admin"].post(f"/api/constructor/packages/{pid}/publish", comment="Заголовок")["state"] == "published"    # у администратора платформы право есть


def test_a_report_is_data_computed_over_visits_with_drill_down_and_validated(clinic):
    from _acc import signed_visit
    signed_visit(clinic)
    a = clinic["admin"]
    listing = {r["code"] for r in a.get("/api/reports")}
    assert {"rep.workload.day", "rep.signed_share", "rep.dx_structure"} <= listing
    run = a.post("/api/reports/run", code="rep.dx_structure")
    assert run["total"] >= 1 and any(r["key"] == ["I"] for r in run["rows"])
    cell = a.post("/api/reports/drill", code="rep.dx_structure", key=["I"])
    assert cell and cell[0]["dx"].startswith("I")
    from dmd.modules.reports import service as rs
    assert rs.csv_of(run).splitlines()[0] == "dx_group,n,count"
    # черновик определения считается до публикации; ошибка поля блокирует пакет
    d = {"code": "rep.t", "version": 1, "title": {"ru": "t", "uz": "t"}, "source": "visits", "group_by": ["sex"], "measure": {"type": "count"}}
    assert sum(r["n"] for r in a.post("/api/reports/run", definition=d)["rows"]) >= 1
    pid = _pkg(clinic, "Отчёт")
    bad = copy.deepcopy(_current(clinic, "rep.signed_share"))
    bad["filter"] = {"field": "weight", "gt": 1}
    _put(clinic, pid, bad)
    assert "«weight»" in " ".join(a.post(f"/api/constructor/packages/{pid}/check")["items"][0]["errors"])
    assert clinic["nurse"].get("/api/reports", 403)["code"] == "access.denied"


def test_a_change_freeze_lets_only_bug_fixes_through(clinic):
    a = clinic["admin"]
    a.put("/api/pilot/config", freeze_until="2026-12-12", transfer_limit_s=60)
    try:
        pid = _pkg(clinic, "Обычное изменение")
        clinic["admin"].put(f"/api/constructor/packages/{pid}/drafts/{FORM}", content=_relabel(clinic, FORM, "weight", "Масса тела"))
        assert a.post(f"/api/constructor/packages/{pid}/publish", 409, comment="Правка")["code"] == "constructor.frozen"
        fix = a.post("/api/constructor/packages", 201, title="Исправление опечатки", fix=True)["id"]
        a.put(f"/api/constructor/packages/{fix}/drafts/{FORM}", content=_relabel(clinic, FORM, "weight", "Вес"))
        assert a.post(f"/api/constructor/packages/{fix}/publish", comment="Опечатка")["state"] == "published"
    finally:
        a.put("/api/pilot/config", transfer_limit_s=60)


def test_rules_that_suggest_and_avoid_the_same_item_conflict_unless_conditions_cannot_meet(clinic):
    from dmd.modules.registry import conflicts
    suggest = {"code": "rule.a", "when": {"field": "x", "gt": 10}, "then": [{"suggest": [{"lab": "oak"}]}]}
    avoid = {"code": "rule.b", "when": {"field": "x", "lt": 5}, "then": [{"avoid": [{"lab": "oak"}]}]}
    assert conflicts.find({"rule.a": suggest, "rule.b": avoid}) == []                              # x>10 и x<5 вместе невозможны
    avoid["when"] = {"all": [{"field": "x", "lt": 50}, {"patient": "sex", "eq": "f"}]}
    found = conflicts.find({"rule.a": suggest, "rule.b": avoid})
    assert [(c["suggests"], c["avoids"], c["acknowledged"]) for c in found] == [("rule.a", "rule.b", False)]
    avoid["allow_conflict_with"] = ["rule.a"]
    assert conflicts.find({"rule.a": suggest, "rule.b": avoid})[0]["acknowledged"] is True
    assert conflicts.consistent([(("field", "k"), "eq", "a"), (("field", "k"), "ne", "a")]) is False
    # через конструктор: новое правило с запретом на уже предлагаемое назначение блокирует пакет
    pid = _pkg(clinic, "Запрет")
    base = copy.deepcopy(_current(clinic, "rule.suggest.byc.hba1c"))
    d = {"code": "rule.test.avoid_hba1c", "version": 1, "title": {"ru": "t", "uz": "t"}, "basis": base["basis"], "when": {"patient": "age", "gte": 18}, "then": [{"avoid": [{"lab": "hba1c"}]}], "tests": []}
    _put(clinic, pid, d)
    assert "конфликт:" in " ".join(clinic["admin"].post(f"/api/constructor/packages/{pid}/check")["items"][0]["errors"])
    d["allow_conflict_with"] = ["rule.suggest.byc.hba1c", "rule.progn.dm2", "rule.tv.dm.hba1c", "rule.tv.hyperglycemia"]
    _put(clinic, pid, d)
    assert clinic["admin"].post(f"/api/constructor/packages/{pid}/check")["ok"] is True
    published = clinic["admin"].get("/api/constructor/rules/conflicts")
    assert all(c["acknowledged"] for c in published)                                             # опубликованные — только подтверждённые
    assert {(c["suggests"], c["avoids"]) for c in published} <= {("rule.tv.orvi.abx", "rule.tv.centor_noabx")}   # Centor ≤ 1 убирает антибиотик


def test_a_published_avoid_rule_removes_the_suggestion_but_the_doctor_can_still_order(clinic):
    from _acc import sugg, to_doctor
    p, vid = to_doctor(clinic, sex="m", age=30)
    clinic["doctor"].put(f"/api/visits/{vid}/forms/form.doctor.complaints", answers={"thirst": "yes"}, finish=True)
    assert ("lab", "hba1c") in sugg(clinic["doctor"], vid)
    pid = _pkg(clinic, "Не рекомендовать HbA1c молодым")
    base = _current(clinic, "rule.suggest.byc.hba1c")
    d = {"code": "rule.test.young_no_hba1c", "version": 1, "title": {"ru": "t", "uz": "t"}, "basis": base["basis"], "when": {"patient": "age", "lt": 35},
         "then": [{"avoid": [{"lab": "hba1c"}]}], "tests": [], "allow_conflict_with": ["rule.suggest.byc.hba1c", "rule.progn.dm2", "rule.tv.dm.hba1c", "rule.tv.hyperglycemia"]}
    _put(clinic, pid, d)
    clinic["admin"].post(f"/api/constructor/packages/{pid}/publish", comment="Молодым HbA1c по жалобам не предлагаем")
    assert ("lab", "hba1c") not in sugg(clinic["doctor"], vid)
    clinic["doctor"].put(f"/api/visits/{vid}/orders", items=[{"kind": "lab", "code": "hba1c"}])           # врач вправе назначить сам


def test_the_role_map_shows_sections_stages_and_forms_per_role_and_reflects_drafts(clinic):
    a = clinic["admin"]
    m = {r["code"]: r for r in a.get("/api/constructor/map")["roles"]}
    nurse = m["role.nurse"]
    assert nurse["workplace"]["code"] == "wp.nurse" and nurse["workplace"]["sections"]
    stage = next(s for s in nurse["stages"] if s["card"] == "card.nurse")
    steps = {s["code"]: s for s in stage["steps"]}
    assert steps["vitals"]["forms"][0]["code"] == "form.nurse.vitals" and steps["vitals"]["forms"][0]["fields"] > 3
    assert any(f["code"].startswith("scr.") for f in steps["screening"]["forms"]) and "route.clinic.visit" in stage["routes"]
    assert any(mv["to"] == "doctor" for mv in nurse["moves"])
    pid = _pkg(clinic, "Подпись в карте")
    wp = copy.deepcopy(_current(clinic, "wp.nurse"))
    wp["sections"][0]["title"] = {"ru": "Мой приём", "uz": "Mening qabulim"}
    _put(clinic, pid, wp)
    after = {r["code"]: r for r in a.get(f"/api/constructor/map?package_id={pid}")["roles"]}["role.nurse"]
    assert after["workplace"]["sections"][0]["title"]["uz"] == "Mening qabulim" and after["workplace"]["draft"] is True
    assert {r["code"]: r for r in a.get("/api/constructor/map")["roles"]}["role.nurse"]["workplace"]["sections"][0]["title"]["uz"] != "Mening qabulim"


def test_a_redeploy_keeps_what_was_published_in_the_constructor(clinic):
    """Выкладка (load-descriptions при старте контейнера) не затирает правки конструктора и не падает на них."""
    from conftest import REAL
    from dmd.core.db import session_scope
    from dmd.core.events import Actor
    from dmd.modules.registry import service as registry
    pid = _pkg(clinic, "Правка на сервере")
    clinic["admin"].put(f"/api/constructor/packages/{pid}/drafts/{FORM}", content=_relabel(clinic, FORM, "height", "Рост (правка методиста)"))
    clinic["admin"].post(f"/api/constructor/packages/{pid}/publish", comment="Правка методиста")
    with session_scope() as db:
        out = registry.load_dir(db, Actor.system(), REAL)
    assert FORM in {x["code"] for x in out["kept_constructor"]} and FORM not in out["published"]
    assert next(f for f in _current(clinic, FORM)["fields"] if f["code"] == "height")["label"]["ru"] == "Рост (правка методиста)"
