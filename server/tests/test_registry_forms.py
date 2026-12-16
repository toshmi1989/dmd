"""Реестр описаний с версиями и исполнители форм и маршрутов (этап 1: «описания исполняются из файлов»)."""
import copy
import json
from pathlib import Path

import pytest
from sqlalchemy import text

from dmd.core.config import settings
from dmd.core.db import engine, session_scope
from dmd.core.errors import Conflict, DomainError
from dmd.core.events import Actor
from dmd.modules.forms import engine as forms
from dmd.modules.registry import service as registry
from dmd.modules.routes import engine as routes

D = settings.descriptions_dir
load = lambda rel: json.loads((D / rel).read_text(encoding="utf-8"))
ANGINA = load("forms/scr.angina.json")
# Переход «медсестра → врач» из Приложения А ТЗ — образец формата.
ROUTE = {"code": "route.sample", "version": 1, "title": {"ru": "Образец"}, "stages": ["registry", "nurse", "doctor", "emergency", "done"], "transitions": [
    {"from": "registry", "to": "nurse", "who": ["role.registry"]},
    {"from": "nurse", "to": "doctor", "who": ["role.nurse"], "require": ["nurse.purpose", "nurse.vit.sys", "nurse.vit.dia", "nurse.vit.hr", "nurse.redflags"],
     "branch": [{"when": {"field": "nurse.redflags.any", "eq": "yes"}, "to": "emergency"}], "notify": ["patient.waiting_doctor"], "sla_minutes": 30},
    {"from": "doctor", "to": "done", "who": ["role.family_doctor"], "require": ["doctor.dx"]},
    {"from": "emergency", "to": "done", "who": ["role.nurse"]}]}                  # экстренный этап не тупик: проверка графа (ТЗ 6.2.2) требует выхода


@pytest.mark.parametrize("v", load("vectors/conditions.json")["vectors"])
def test_condition_vectors(v):
    """Общие векторы: их же обязан проходить исполнитель условий на клиенте."""
    assert forms.evaluate(v["cond"], v["values"], v.get("patient")) is v["expect"]


def test_every_description_file_is_valid_and_published(admin):
    files = [p for p in D.rglob("*.json") if "vectors" not in p.parts]
    listed = {r["code"]: r for r in admin.get("/api/descriptions")}
    assert len(files) == len(listed) and all(r["status"] == "published" for r in listed.values())
    got = admin.get("/api/descriptions/scr.angina")
    assert got["content"] == ANGINA and got["history"][0]["source"] == "forms/scr.angina.json"


def test_rule_tests_inside_descriptions_pass():
    rule = load("stage2/rule.dm2_risk.json")
    for t in rule["tests"]:
        assert forms.evaluate(rule["when"], t["given"]) is t["expect"]


def test_versions_are_immutable_and_must_be_raised():
    with session_scope() as db:
        assert registry.publish(db, Actor.system(), ANGINA, "x")[1] is False          # то же содержимое — версия не создаётся
        changed = copy.deepcopy(ANGINA)
        base = ANGINA["version"]
        changed["applies"]["age_min"] = 40
        with pytest.raises(Conflict) as e:
            registry.publish(db, Actor.system(), changed, "x")                        # изменено, а версия не повышена
        assert e.value.code == "registry.version_not_raised"
        changed["version"] = base + 1
        assert registry.publish(db, Actor.system(), changed, "x")[1] is True
        assert registry.published(db, "scr.angina")["applies"]["age_min"] == 40
        assert registry.version(db, "scr.angina", base)["applies"]["age_min"] == 18      # старая версия читается: по ней заполнены старые карты
        assert [r.status for r in registry.history(db, "scr.angina")] == ["published", "superseded"]


def test_broken_links_are_rejected_with_explanation():
    """Зачаток валидатора связок (ТЗ, принцип 3): условие не может ссылаться на несуществующее поле."""
    bad = copy.deepcopy(ANGINA)
    bad["version"] = ANGINA["version"] + 1
    bad["fields"] = [f for f in bad["fields"] if f["code"] != "a4"]
    with session_scope() as db, pytest.raises(DomainError) as e:
        registry.publish(db, Actor.system(), bad, "x")
    assert "ссылается на поле «a4»" in e.value.message
    route = copy.deepcopy(ROUTE)
    route["version"], route["transitions"][0]["to"] = 2, "nowhere"
    assert any("nowhere" in x for x in registry.validate(route))
    assert registry.validate({"code": "scr.x", "version": 1, "title": {"ru": "x"}, "fields": [{"code": "Bad Code", "type": "yesno", "label": {"ru": "x"}}]})


def test_form_dependent_questions_and_result():
    adult = {"sex": "f", "age": 58}
    s = forms.run(ANGINA, {}, adult)
    assert s["visible"] == ["a1", "a4"] and s["missing"] == ["a1", "a4"] and not s["complete"]
    s = forms.run(ANGINA, {"a1": "no", "a4": "no"}, adult)
    assert s["complete"] and [r["level"] for r in s["results"]] == ["ok"] and s["abnormal"] == []
    s = forms.run(ANGINA, {"a1": "yes", "a4": "no"}, adult)
    assert s["visible"] == ["a1", "a4", "a2", "a3"] and s["missing"] == ["a2", "a3"]
    s = forms.run(ANGINA, {"a1": "yes", "a4": "no", "a2": "yes", "a3": "yes"}, adult)
    assert [r["level"] for r in s["results"]] == ["bad"] and s["suggest"] == [{"fd": "ecg"}, {"referral": "card"}]      # срабатывает первое подходящее
    assert forms.run(ANGINA, {"a1": "no", "a4": "yes", "a2": "no", "a3": "no"}, adult)["results"][0]["text"]["ru"] == "Одышка — требуется оценка"
    assert forms.run(ANGINA, {"a1": "yes", "a4": "no", "a2": "no", "a3": "no"}, adult)["results"][0]["text"]["ru"] == "Частично положительный — оценка врача"
    assert s["abnormal"] == ["a1", "a2", "a3"]
    # Ответ на вопрос, который перестал показываться, не влияет на результат.
    s = forms.run(ANGINA, {"a1": "no", "a4": "no", "a2": "yes", "a3": "yes"}, adult)
    assert s["complete"] and [r["level"] for r in s["results"]] == ["ok"]
    assert forms.run(ANGINA, {"a1": "maybe", "a4": "no"}, adult)["invalid"] == ["a1"]


def test_form_applies_by_sex_and_age():
    """Состав по полу и возрасту (ТЗ 7.1 Б)."""
    assert forms.applies(ANGINA, {"sex": "m", "age": 18}) and not forms.applies(ANGINA, {"sex": "m", "age": 17})
    prostate = {"applies": {"sex": "m", "age_min": 45}}
    assert [forms.applies(prostate, p) for p in ({"sex": "m", "age": 45}, {"sex": "m", "age": 44}, {"sex": "f", "age": 60})] == [True, False, False]


def test_form_is_executed_through_api_by_version(admin):
    out = admin.post("/api/forms/scr.angina/run", answers={"a1": "yes", "a4": "yes", "a2": "yes", "a3": "yes"}, patient={"sex": "f", "age": 58}, version=ANGINA["version"])
    assert out["applies"] and out["version"] == ANGINA["version"] and out["results"][0]["text"]["uz"] == "Ijobiy: tipik stenokardiya gumoni"
    assert admin.post("/api/forms/scr.none/run", 404, role="x")["code"] == "registry.not_found"


def test_route_transition_from_appendix_a(admin):
    data = {"nurse.purpose": "x", "nurse.vit.sys": 120, "nurse.vit.dia": 80, "nurse.vit.hr": 70, "nurse.redflags": "done", "nurse.redflags.any": "no"}
    ok = routes.check(ROUTE, frm="nurse", to="doctor", role="role.nurse", data=data)
    assert ok["allowed"] and ok["to"] == "doctor" and ok["sla_minutes"] == 30 and ok["notify"] == ["patient.waiting_doctor"]
    assert routes.check(ROUTE, frm="nurse", to="doctor", role="role.registry", data=data)["reason"] == "wrong_role"
    miss = routes.check(ROUTE, frm="nurse", to="doctor", role="role.nurse", data={**data, "nurse.vit.hr": None})
    assert not miss["allowed"] and miss["missing"] == ["nurse.vit.hr"]
    red = routes.check(ROUTE, frm="nurse", to="doctor", role="role.nurse", data={**data, "nurse.redflags.any": "yes"})
    assert red["to"] == "emergency" and red["branched"]                                  # красный флаг открывает экстренный путь
    assert routes.check(ROUTE, frm="registry", to="doctor", role="role.registry", data={})["reason"] == "no_transition"
    assert registry.validate(ROUTE) == []
    assert admin.post("/api/routes/route.clinic.visit/check", frm="nurse", to="doctor", role="role.nurse", data={"card.complete": "yes", "visit.danger": "no"})["allowed"]


def test_audit_journal_is_append_only(admin):
    admin.post("/api/org/nodes", 201, type="region", name="R")
    for sql in ("UPDATE audit.event SET type = 'x'", "DELETE FROM audit.event", "TRUNCATE audit.event"):
        with pytest.raises(Exception, match="append-only"), engine.begin() as conn:
            conn.execute(text(sql))
    e = admin.get("/api/audit?type=org.node.created")[0]
    assert e["actor_account_id"] == admin.get("/api/auth/me")["account"]["id"] and e["actor_ip"] and e["ts"]


def test_findrisc_points_match_on_both_sides():
    """Балльная анкета: баллы вариантов, полосы ИМТ и баллы по возрасту пациента; те же случаи — web/src/lib/forms.test.ts."""
    import json
    from pathlib import Path

    from dmd.modules.forms import engine
    f = json.loads((Path(__file__).resolve().parents[2] / "descriptions" / "forms" / "scr.findrisc.json").read_text(encoding="utf-8"))
    full = {"height": 170, "weight": 92, "waist_m": 104, "act": "no", "veg": "no", "bpmed": "yes", "glu": "no", "family": "first"}
    r = engine.run(f, full, {"sex": "m", "age": 58})
    assert r["calc"] == {"bmi": 31.8, "score": 20} and r["results"][0]["level"] == "bad"
    r = engine.run(f, {k: v for k, v in full.items() if k != "waist_m"}, {"sex": "m", "age": 58})
    assert r["calc"]["score"] == 16 and r["missing"] == ["waist_m"] and r["results"] == []
    r = engine.run(f, {"height": 170, "weight": 60, "waist_m": 90, "act": "yes", "veg": "yes", "bpmed": "no", "glu": "no", "family": "no"}, {"sex": "m", "age": 41})
    assert r["calc"]["score"] == 0 and r["results"][0]["level"] == "ok"


@pytest.mark.parametrize("v", load("vectors/checks.json")["vectors"])
def test_check_vectors(v):
    """Проверки ввода на настоящих формах: тот же набор проходит исполнитель форм на клиенте (web/src/lib/forms.test.ts)."""
    src = Path(__file__).resolve().parents[2] / "descriptions" / "forms" / f"{v['form']}.json"       # файлы репозитория, не временная копия
    r = forms.run(json.loads(src.read_text(encoding="utf-8")), v["answers"], v["patient"], None, v["context"])
    assert {"invalid": r["invalid"], "checks": [c["code"] for c in r["checks"]], "unconfirmed": r["unconfirmed"],
            "fix": [c["fix"] for c in r["checks"] if "fix" in c]} == v["expect"]
