"""Боевой каталог описаний: содержание, перенесённое из Прототипа, исполняется от записи до подписи (критерий этапа 2).

Ответы подставляются автоматически: норма, где она задана, иначе первый вариант или допустимое число. Тест проверяет исполнимость
и состав карточки по полу и возрасту, а не клиническую верность содержания.
"""
import json
from pathlib import Path

import pytest
from conftest import REAL, confirm_review
from test_visit import clinic, patient, steps  # noqa: F401

from dmd.modules.forms import engine
from dmd.modules.registry import service as registry

pytestmark = pytest.mark.real_descriptions
FILES = [p for p in sorted(REAL.rglob("*.json")) if "vectors" not in p.parts]


def test_every_real_description_is_valid():
    for p in FILES:
        assert registry.validate(json.loads(p.read_text(encoding="utf-8"))) == [], p.name
    assert len(FILES) > 100


def test_rules_pass_their_own_examples():
    n = 0
    for p in FILES:
        c = json.loads(p.read_text(encoding="utf-8"))
        for t in c.get("tests", []) if c["code"].startswith("rule.") else []:
            assert engine.evaluate(c["when"], t["given"], t.get("patient")) is t["expect"], (c["code"], t)
            n += 1
    assert n > 100


def answer(field):
    t = field["type"]
    if t == "yesno":
        return field.get("normal", "no")
    if t == "choice":
        return field.get("normal") or field["options"][0]["code"]
    if t == "multi":
        return [field["options"][0]["code"]]
    if t == "number":
        lo, hi = field.get("min", 1), field.get("max", 100)
        return round((lo + hi) / 2) if (hi - lo) >= 2 else lo
    if t == "date":
        return "2026-11-28"
    return "matn"


def fill(api, vid, item):
    """Заполняет форму так, как это делал бы клиент: сохранил — получил, чего не хватает, — дополнил."""
    fields, answers = {f["code"]: f for f in item["form"]["fields"]}, dict(item["answers"])
    for _ in range(40):
        run = api.put(f"/api/visits/{vid}/forms/{item['code']}", answers=answers)["run"]
        if run["complete"]:
            return api.put(f"/api/visits/{vid}/forms/{item['code']}", answers=answers, finish=True)["state"]
        for code in run["missing"]:
            answers[code] = answer(fields[code])
        # Необычное, но возможное значение: медсестра перемерила и подтвердила (как кнопка «Qayta oʻlchandi, toʻgʻri»).
        answers["_ok"] = {**answers.get("_ok", {}), **{c["code"]: c["value"] for c in run["checks"] if c["level"] == "confirm" and not c["confirmed"]}}
    raise AssertionError(f"{item['code']}: форма не заполняется: {run['missing'][:5]}")


def walk(c, p, expect_screening):
    reg, nurse, doctor = c["reg"], c["nurse"], c["doctor"]
    v = reg.post("/api/visits", 201, patient_id=p["id"], purpose="Profilaktik koʻrik")
    card = nurse.get(f"/api/visits/{v['id']}/card")
    st = steps(card)
    assert list(st) == ["purpose", "vitals", "anthropometry", "triage", "glucose", "risk", "screening", "advice", "education", "route"]
    assert {f["code"] for f in st["screening"]["forms"]} == expect_screening, p["full_name"]
    for s in card["steps"]:
        for item in s["forms"]:
            assert fill(nurse, v["id"], item) == "done", item["code"]
    assert nurse.post(f"/api/visits/{v['id']}/move", to="doctor")["stage"] == "doctor"
    card = doctor.get(f"/api/visits/{v['id']}/card")
    assert [s["code"] for s in card["steps"]] == ["attention", "triage", "complaints", "morbi", "vitae", "epid", "measure", "screening", "objective", "physical", "dx", "plan", "rx", "outcome", "sign"]
    for s in card["steps"]:
        for item in [i for i in s["forms"] if not i["readonly"]]:
            assert fill(doctor, v["id"], item) == "done", item["code"]
    found = [x for x in doctor.get(f"/api/visits/{v['id']}/dx/search?q=I10") if x["allowed"]]
    doctor.post(f"/api/visits/{v['id']}/dx", 201, code=found[0]["code"])
    sugg = doctor.get(f"/api/visits/{v['id']}/suggestions")
    assert all(s["reasons"] and s["title"] for s in sugg)                       # предложение всегда с причиной
    doctor.put(f"/api/visits/{v['id']}/orders", items=[{"kind": s["kind"], "code": s["code"]} for s in sugg if s["kind"] in ("lab", "fd", "referral")])
    doctor.put(f"/api/visits/{v['id']}/kind", value="first")
    confirm_review(doctor, v['id'])
    done = doctor.post(f"/api/visits/{v['id']}/sign")
    assert done["stage"] == "done" and done["signature"]["trial"] is True
    return {s["code"]: [r["kind"] for r in s["reasons"]] for s in sugg}


def test_visit_on_the_transferred_content_by_sex_and_age(clinic):  # noqa: F811
    """Сквозной сценарий «запись → медсестра → врач → подпись» на описаниях из Прототипа; состав опросников — по приказу № 175."""
    cases = [
        ("Ayol 58", "f", "1968-05-10", {"scr.angina", "scr.cvd", "scr.breast", "scr.findrisc", "scr.gyn"}),
        ("Erkak 45", "m", "1981-05-10", {"scr.angina", "scr.cvd", "scr.findrisc", "scr.prostate"}),
        ("Erkak 39", "m", "1987-05-10", {"scr.angina"}),
        ("Bola 3", "m", "2023-05-10", {"scr.helminth", "scr.onc", "scr.speech3"}),
    ]
    out = {}
    for name, sex, birth, expect in cases:
        out[name] = walk(clinic, patient(clinic, name, sex, birth), expect)
    # Исследования по полу и возрасту приходят из программ приказа с пометкой «скрининг».
    assert any("screening" in kinds for kinds in out["Ayol 58"].values()), out["Ayol 58"]


def test_vitals_are_judged_by_age(clinic):  # noqa: F811
    """Нормы ЖВП по возрасту — данные справочника: одно и то же давление у взрослого и у ребёнка оценивается по-разному."""
    reg, nurse = clinic["reg"], clinic["nurse"]

    def flags(name, birth, vit, anth=None):
        v = reg.post("/api/visits", 201, patient_id=patient(clinic, name, "m", birth)["id"])
        nurse.put(f"/api/visits/{v['id']}/forms/form.nurse.vitals", answers=vit)
        if anth:
            nurse.put(f"/api/visits/{v['id']}/forms/form.nurse.anthropometry", answers=anth)
        return {(f["field"], f["level"]) for f in nurse.get(f"/api/visits/{v['id']}/card")["flags"]}

    assert flags("Katta 1", "1970-01-01", {"sys": 120, "dia": 80, "hr": 70, "spo2": 98}) == set()
    assert flags("Katta 2", "1971-01-01", {"sys": 162, "dia": 98, "hr": 45, "spo2": 91}, {"height": 165, "weight": 81}) == {
        ("sys", "warn"), ("dia", "warn"), ("hr", "warn"), ("spo2", "danger"), ("bmi", "warn")}
    assert flags("Katta 3", "1972-01-01", {"sys": 185, "dia": 80}) == {("sys", "danger")}
    # Ребёнок 4 лет: пульс 120 — норма (80–140), у взрослого это «внимание»; АД 125 — выше границы 120; нижняя граница САД 78.
    assert flags("Bola 4", "2022-05-10", {"sys": 100, "dia": 60, "hr": 120, "rr": 26}) == set()
    assert flags("Bola 4b", "2022-06-10", {"sys": 125, "dia": 60, "hr": 180, "rr": 26}) == {("sys", "warn"), ("hr", "danger")}
    assert flags("Bola 4c", "2022-07-10", {"sys": 75, "hr": 75}) == {("sys", "warn"), ("hr", "warn")}


def test_emergency_path_nurse_calls_103_and_closes_the_visit(clinic):  # noqa: F811
    """Решение заказчика (30.11.2026): экстренное состояние — 103 вызывает медсестра, визит закрывается у неё; врачу пациент не попадает."""
    reg, nurse, doctor = clinic["reg"], clinic["nurse"], clinic["doctor"]

    def call_103(vid):
        card = nurse.get(f"/api/visits/{vid}/card")
        assert card["card"]["code"] == "card.emergency" and [s["code"] for s in card["steps"]] == ["call", "sign"]
        # Пока вызов не отмечен, закрыть визит нельзя; «не выполнен» требует причины.
        assert nurse.post(f"/api/visits/{vid}/sign", 400)["details"]["steps"][0]["step"] == "call"
        assert nurse.put(f"/api/visits/{vid}/forms/form.nurse.emergency", 400, answers={"called": "not_called"}, finish=True)["details"]["fields"] == ["reason"]
        nurse.put(f"/api/visits/{vid}/forms/form.nurse.emergency", answers={"called": "called", "called_at": "10:42", "note": "1-son shahar shifoxonasi"}, finish=True)
        confirm_review(nurse, vid)
        done = nurse.post(f"/api/visits/{vid}/sign")
        assert done["stage"] == "done" and done["signature"]["trial"] is True
        assert nurse.get("/api/visits/queue") == [] and doctor.get("/api/visits/queue") == []
        doctor.get(f"/api/visits/{vid}/card", 409)           # закрыт: карточка недоступна никому для правки

    # 1. Красный флаг на любом этапе открывает экстренный путь.
    v = reg.post("/api/visits", 201, patient_id=patient(clinic)["id"])
    for s in nurse.get(f"/api/visits/{v['id']}/card")["steps"]:
        for item in s["forms"]:
            if item["code"] == "form.nurse.triage":
                item = {**item, "answers": {"rf_chest": "yes"}}
            fill(nurse, v["id"], item)
    assert nurse.post(f"/api/visits/{v['id']}/move", to="doctor") == {"stage": "emergency", "urgent": True, "branched": True}
    assert nurse.get(f"/api/visits/{v['id']}/card")["danger"][0]["field"] == "rf_chest"
    call_103(v["id"])
    # 2. Медсестра сама выбирает «Экстренная помощь» в итоговом шаге.
    v = reg.post("/api/visits", 201, patient_id=patient(clinic, "Boshqa Bemor", "f", "1975-02-02")["id"])
    for s in nurse.get(f"/api/visits/{v['id']}/card")["steps"]:
        for item in s["forms"]:
            if item["code"] == "form.nurse.routing":
                item = {**item, "answers": {"urgency": "emergency"}}
            fill(nurse, v["id"], item)
    assert nurse.post(f"/api/visits/{v['id']}/move", to="doctor")["stage"] == "emergency"
    call_103(v["id"])
    # 3. Экстренный вызов возможен сразу, не дожидаясь заполнения карточки.
    v = reg.post("/api/visits", 201, patient_id=patient(clinic, "Uchinchi Bemor", "m", "1960-03-03")["id"])
    assert nurse.post(f"/api/visits/{v['id']}/move", to="emergency") == {"stage": "emergency", "urgent": True, "branched": False}
    call_103(v["id"])


def test_urgent_route_goes_to_the_doctor_ahead_of_the_queue(clinic):  # noqa: F811
    """«Неотложная помощь»: к врачу, но вне очереди — срочным."""
    reg, nurse, doctor = clinic["reg"], clinic["nurse"], clinic["doctor"]
    first = reg.post("/api/visits", 201, patient_id=patient(clinic, "Navbatdagi", "m", "1970-01-01")["id"])
    urgent = reg.post("/api/visits", 201, patient_id=patient(clinic, "Kechiktirib", "f", "1971-01-01")["id"])
    for v, urg in ((first, "normal"), (urgent, "urgent")):
        for s in nurse.get(f"/api/visits/{v['id']}/card")["steps"]:
            for item in s["forms"]:
                if item["code"] == "form.nurse.routing":
                    item = {**item, "answers": {"urgency": urg}}
                fill(nurse, v["id"], item)
        nurse.post(f"/api/visits/{v['id']}/move", to="doctor")
    q = doctor.get("/api/visits/queue")
    assert [x["id"] for x in q] == [urgent["id"], first["id"]] and q[0]["urgent"] and not q[1]["urgent"] and q[0]["stage"] == "doctor"


def test_dangerous_vitals_suggest_emergency_and_normal_needs_a_reason(clinic):  # noqa: F811
    """SpO2 80 % у ребёнка: система предлагает «экстренную» с причинами; «обычный приём» — только с объяснением, оно в записи.
    Пустой прогноз объясняет себя: шкалы для взрослых ребёнку не считаются."""
    reg, nurse = clinic["reg"], clinic["nurse"]
    v = reg.post("/api/visits", 201, patient_id=patient(clinic, "Bola Bemor", "m", "2019-04-04")["id"])
    nurse.put(f"/api/visits/{v['id']}/forms/form.nurse.vitals", answers={"sys": 100, "dia": 60, "hr": 110, "spo2": 80, "_ok": {"spo2_odd": 80}}, finish=True)
    item = next(i for s in nurse.get(f"/api/visits/{v['id']}/card")["steps"] for i in s["forms"] if i["code"] == "form.nurse.routing")
    assert item["hint"]["level"] == "danger" and item["hint"]["suggest"] == "emergency"
    assert any(f["field"] == "spo2" for f in item["hint"]["flags"])
    assert item["answers"]["urgency"] == "emergency" and item["derived"]["urgency"] == "form.nurse.vitals"
    assert item["context"] == {"ctx.vitals": "danger", "ctx.today": "2026-11-28"}
    url = f"/api/visits/{v['id']}/forms/form.nurse.routing"
    run = nurse.put(url, answers={"urgency": "normal"})["run"]
    assert "why_normal" in run["missing"]
    nurse.put(url, 400, answers={"urgency": "normal"}, finish=True)
    nurse.put(url, answers={"urgency": "normal", "why_normal": "Pulsoksimetr xato, qayta oʻlchandi: 97 %"}, finish=True)
    adv = nurse.get(f"/api/visits/{v['id']}/advice")
    assert not adv["scores"] and {s["title"]["ru"] if isinstance(s["title"], dict) else s["title"] for s in adv["skipped"]}
    # «Вне нормы» (АД 162/98): подсказка «неотложная», но выбор не подставляется — гипертоник не обгоняет очередь сам собой.
    h = reg.post("/api/visits", 201, patient_id=patient(clinic, "Gipertonik", "f", "1968-05-10")["id"])
    nurse.put(f"/api/visits/{h['id']}/forms/form.nurse.vitals", answers={"sys": 162, "dia": 98, "hr": 80}, finish=True)
    item = next(i for s in nurse.get(f"/api/visits/{h['id']}/card")["steps"] for i in s["forms"] if i["code"] == "form.nurse.routing")
    assert item["hint"]["level"] == "warn" and item["hint"]["suggest"] == "urgent" and "urgency" not in item["answers"]
    # Без опасных показателей поле причины не появляется.
    w = reg.post("/api/visits", 201, patient_id=patient(clinic, "Sogʻlom Bemor", "f", "1980-01-01")["id"])
    nurse.put(f"/api/visits/{w['id']}/forms/form.nurse.vitals", answers={"sys": 118, "dia": 76, "hr": 72, "spo2": 98}, finish=True)
    item = next(i for s in nurse.get(f"/api/visits/{w['id']}/card")["steps"] for i in s["forms"] if i["code"] == "form.nurse.routing")
    assert item["hint"]["suggest"] is None and "urgency" not in item["answers"]
    assert "why_normal" not in nurse.put(f"/api/visits/{w['id']}/forms/form.nurse.routing", answers={"urgency": "normal"})["run"]["missing"]


def test_questionnaire_results_count_signs():
    """Результаты опросников с подсчётом «не менее N из»: порог онкогематологии — по приказу (8), остальное — из Прототипа."""
    load = lambda c: json.loads((REAL / "forms" / f"scr.{c}.json").read_text(encoding="utf-8"))
    onc = load("onc")
    qs = [f["code"] for f in onc["fields"] if f["type"] == "yesno"]
    kid = {"sex": "m", "age": 5}
    level = lambda form, ans, pat=kid: [r["level"] for r in engine.run(form, ans, pat)["results"]]
    assert level(onc, {q: "no" for q in qs}) == ["ok"]
    assert level(onc, {**{q: "no" for q in qs}, **{q: "yes" for q in qs[:7]}}) == ["warn"]        # в Прототипе это было бы «высокий риск» (порог 3)
    assert level(onc, {**{q: "no" for q in qs}, **{q: "yes" for q in qs[:8]}}) == ["bad"]
    hel = load("helminth")
    hq = [f["code"] for f in hel["fields"] if f["type"] == "yesno"]
    assert level(hel, {**{q: "no" for q in hq}, **{q: "yes" for q in hq[:2]}}) == ["ok"] and level(hel, {**{q: "no" for q in hq}, **{q: "yes" for q in hq[:3]}}) == ["warn"]
    prs, man = load("prostate"), {"sex": "m", "age": 50}
    base = {f"p{i}": "no" for i in range(1, 8)}
    assert level(prs, base, man) == ["ok"] and level(prs, {**base, "p1": "yes", "p2": "yes"}, man) == ["warn"]
    assert level(prs, {**base, "p6": "yes"}, man) == ["warn"] and level(prs, {**base, "p1": "yes", "p2": "yes", "p7": "yes"}, man) == ["bad"]
    assert engine.run(prs, {**base, "p5": "yes"}, man)["suggest"] == [{"lab": "lc_psa"}, {"referral": "uro"}]


def test_calculated_fields_prognosis_and_education(clinic):  # noqa: F811
    """Пачка-лет и ИМТ считаются на сервере и участвуют в правилах; прогноз и темы обучения — с причиной (ТЗ, Б.1, строки 8, 13, 14)."""
    reg, nurse = clinic["reg"], clinic["nurse"]
    risk = json.loads((REAL / "forms" / "form.nurse.risk.json").read_text(encoding="utf-8"))
    assert engine.calc_fields(risk, {"cpd": 20, "yrs": 12}) == {"pack_years": 12.0}              # 20 сигарет в день 12 лет = 12 пачка-лет
    assert engine.calc_fields(risk, {"cpd": 20}) == {}
    assert engine.formula("waist / hips", {"waist": 90, "hips": 0}) is None and engine.formula("__import__('os')", {}) is None
    v = reg.post("/api/visits", 201, patient_id=patient(clinic, "Erkak 45", "m", "1981-05-10")["id"])
    nurse.put(f"/api/visits/{v['id']}/forms/form.nurse.anthropometry", answers={"height": 170, "weight": 92, "waist": 104, "hips": 100})
    out = nurse.put(f"/api/visits/{v['id']}/forms/form.nurse.risk", answers={"smoke": "current", "cpd": 20, "yrs": 12, "fdm": "yes"})
    assert out["run"]["calc"] == {"pack_years": 12.0}
    adv = nurse.get(f"/api/visits/{v['id']}/advice")
    by = {w["source"]: w for w in adv["warnings"]}
    assert "rule.calc.pack_years.copd" in by and "rule.progn.dm2" in by and by["rule.progn.dm2"]["text"]["ru"] == "Повышен риск сахарного диабета 2 типа"
    edu = [s for s in nurse.get(f"/api/visits/{v['id']}/suggestions") if s["kind"] == "education"]
    assert edu and all(s["title"] and s["reasons"][0]["kind"] == "rule" for s in edu)
    saved = nurse.put(f"/api/visits/{v['id']}/orders", items=[{"kind": "education", "code": s["code"]} for s in edu], education=True)
    assert {o["kind"] for o in saved} == {"education"} and all(o["reason"] for o in saved)
    assert nurse.put(f"/api/visits/{v['id']}/orders", 400, items=[{"kind": "lab", "code": "glu"}], education=True)["code"] == "visits.order_wrong_scope"


def test_prescription_in_pharmaceutical_latin_and_visit_record_text(clinic):  # noqa: F811
    """Рецепт по МНН: МНН → доза в граммах → раз в день → дни (ТЗ, Б.2, строка 32); запись визита связным текстом, диагноз отдельной строкой (строка 36)."""
    from dmd.modules.visits.service import gram, lat_gen
    assert [lat_gen(x) for x in ("Enalaprilum", "Acidum acetylsalicylicum", "Levothyroxinum natricum")] == ["Enalaprili", "Acidi acetylsalicylici", "Levothyroxini natrici"]
    assert [lat_gen(x) for x in ("Ferrosi sulfas", "Isosorbidi dinitras", "Dabigatrani etexilas")] == ["Ferrosi sulfatis", "Isosorbidi dinitratis", "Dabigatrani etexilatis"]
    assert [gram(x) for x in ("10 mg", "20 mg", "50 mcg", "200 mcg/dosi", "250/125 mg")] == ["0,01", "0,02", "0,00005", "0,0002/dosi", "0,25/0,125"]
    reg, nurse, doctor = clinic["reg"], clinic["nurse"], clinic["doctor"]
    v = reg.post("/api/visits", 201, patient_id=patient(clinic)["id"], purpose="Bosh ogʻrigʻi")
    for s in nurse.get(f"/api/visits/{v['id']}/card")["steps"]:
        for item in s["forms"]:
            fill(nurse, v["id"], item)
    nurse.post(f"/api/visits/{v['id']}/move", to="doctor")
    for s in doctor.get(f"/api/visits/{v['id']}/card")["steps"]:
        for item in [i for i in s["forms"] if not i["readonly"]]:
            fill(doctor, v["id"], item)
    doctor.post(f"/api/visits/{v['id']}/dx", 201, code="I10")
    cat = doctor.get(f"/api/visits/{v['id']}/rx/catalog")
    assert len(cat["items"]) > 40 and "enal" in [i["code"] for i in cat["items"]]
    rx = doctor.put(f"/api/visits/{v['id']}/rx", items=[{"code": "enal", "dose": "10 mg", "freq": 2, "days": 30}, {"code": "amlo"}])
    assert rx[0]["line"] == "Rp.: Tab. Enalaprili 0,01 N. 60 D.S." and rx[0]["signa"] == {"ru": "По 1 табл. 2 раз в день, 30 дн.", "uz": "1 tabl.dan kuniga 2 marta, 30 kun"}
    assert rx[1]["line"] == "Rp.: Tab. Amlodipini 0,005 N. 30 D.S." and rx[1]["signa"]["ru"].endswith("длительно")       # схема по умолчанию из справочника
    assert doctor.put(f"/api/visits/{v['id']}/rx", 400, items=[{"code": "enal", "dose": "7 mg"}])["code"] == "visits.rx_bad_dose"
    assert doctor.put(f"/api/visits/{v['id']}/rx", 400, items=[{"code": "aspirin-cardio"}])["code"] == "visits.rx_unknown"   # только МНН из справочника
    nurse.put(f"/api/visits/{v['id']}/rx", 403, items=[])
    doctor.put(f"/api/visits/{v['id']}/kind", value="first")
    confirm_review(doctor, v['id'])
    doctor.post(f"/api/visits/{v['id']}/sign")
    v2 = reg.post("/api/visits", 201, patient_id=v["patient"]["id"])
    for s in nurse.get(f"/api/visits/{v2['id']}/card")["steps"]:
        for item in s["forms"]:
            if item["state"] not in ("carried", "done"):
                fill(nurse, v2["id"], item)
    nurse.post(f"/api/visits/{v2['id']}/move", to="doctor")
    first = doctor.get(f"/api/visits/{v2['id']}/history")["items"][0]
    assert first["org"]                                                    # учреждение — для шапки листа карты в истории
    content = first["content"]
    text = content["text"]["uz"]
    titles = [s["title"] for s in text]
    assert titles[0] == "Tashrif maqsadi" and titles.index("Tashxis") < titles.index("Retseptlar")
    assert next(s for s in text if s["title"] == "Tashxis")["lines"] == ["Asosiy tashxis: I10 Essensial (birlamchi) gipertenziya"]
    assert next(s for s in text if s["title"] == "Retseptlar")["lines"][0] == "Rp.: Tab. Enalaprili 0,01 N. 60 D.S. 1 tabl.dan kuniga 2 marta, 30 kun."
    assert content["text"]["ru"][0] == {"title": "Цель визита", "lines": ["Bosh ogʻrigʻi"]}
    # Данные медсестры доходят до записи (аудит Прототипа): в тексте есть раздел ЖВП с измерениями.
    assert any("mm" in ln or "/min" in ln for s in text for ln in s["lines"])


def test_risk_group_is_proposed_by_the_order_and_confirmed_by_the_doctor(clinic):  # noqa: F811
    """Группа риска: предложение с основаниями, подтверждает врач. По приказу избыточный вес — группа 2 (Прототип ставил 3 при ИМТ ≥ 30)."""
    reg, nurse, doctor = clinic["reg"], clinic["nurse"], clinic["doctor"]

    def start(name, birth, anth, risk, **kw):
        p = patient(clinic, name, "m", birth, **kw)
        v = reg.post("/api/visits", 201, patient_id=p["id"])
        nurse.put(f"/api/visits/{v['id']}/forms/form.nurse.anthropometry", answers=anth)
        nurse.put(f"/api/visits/{v['id']}/forms/form.nurse.risk", answers=risk)
        return v, nurse.get(f"/api/visits/{v['id']}/risk-group")

    _, g = start("Sogʻlom", "1990-01-01", {"height": 180, "weight": 75}, {"smoke": "never", "alco": "none"})
    assert g["proposed"] == 1 and g["reasons"] == [] and g["basis"]["ref"] == "прил. 6, п. 24"
    _, g = start("Semiz", "1991-01-01", {"height": 170, "weight": 95}, {"smoke": "current", "alco": "none"})
    assert g["proposed"] == 2 and [r["text"]["ru"] for r in g["reasons"]] == ["Избыточный вес (ИМТ ≥ 25)", "Курит"]       # ИМТ 32,9 — группа 2, не 3
    v, g = start("Surunkali", "1960-01-01", {"height": 170, "weight": 70}, {"smoke": "never", "alco": "none"}, chronic=["I10"])
    assert g["proposed"] == 3 and g["confirmed"] is None
    assert nurse.put(f"/api/visits/{v['id']}/risk-group", 403, group=3)["code"] == "visits.risk_group_doctor"                       # подтверждает врач
    for s in nurse.get(f"/api/visits/{v['id']}/card")["steps"]:
        for item in s["forms"]:
            fill(nurse, v["id"], item)
    nurse.post(f"/api/visits/{v['id']}/move", to="doctor")
    assert doctor.put(f"/api/visits/{v['id']}/risk-group", 400, group=7)["code"] == "visits.bad_risk_group"
    assert doctor.put(f"/api/visits/{v['id']}/risk-group", group=4)["confirmed"] == 4       # врач вправе изменить: декомпенсацию видит только он
    for s in doctor.get(f"/api/visits/{v['id']}/card")["steps"]:
        for item in [i for i in s["forms"] if not i["readonly"]]:
            fill(doctor, v["id"], item)
    # Группа вместе с подписью — одна транзакция: подпись не прошла (нет диагноза) — группа не изменилась.
    assert doctor.post(f"/api/visits/{v['id']}/sign", 400, risk_group=2)["code"] == "visits.not_ready"
    assert doctor.get(f"/api/visits/{v['id']}/risk-group")["confirmed"] == 4
    doctor.post(f"/api/visits/{v['id']}/dx", 201, code="I10")
    doctor.put(f"/api/visits/{v['id']}/kind", value="first")
    confirm_review(doctor, v['id'])
    doctor.post(f"/api/visits/{v['id']}/sign", risk_group=4)
    assert reg.get(f"/api/patients/{v['patient']['id']}")["risk_group"] == 4
    e = clinic["admin"].get("/api/audit?type=visits.risk_group_confirmed")[0]["payload"]
    assert e == {"group": 4, "proposed": 3, "changed": True}


# ── Тавсия: диагноз → препарат и доза → обоснование со страницей протокола (по Прототипу: recs(), приказ МЗ № 180) ──

def to_doctor(c, p, override):
    """Медсестра заполняет визит (норма по умолчанию), override — ответы, которые важны сценарию."""
    v = c["reg"].post("/api/visits", 201, patient_id=p["id"], purpose="Nazorat")
    for s in c["nurse"].get(f"/api/visits/{v['id']}/card")["steps"]:
        for item in s["forms"]:
            fill(c["nurse"], v["id"], {**item, "answers": {**item["answers"], **override.get(item["code"], {})}})
    assert c["nurse"].post(f"/api/visits/{v['id']}/move", to="doctor")["stage"] == "doctor"
    return v["id"]


def doctor_fill(c, vid, override):
    for s in c["doctor"].get(f"/api/visits/{vid}/card")["steps"]:
        for item in [i for i in s["forms"] if not i["readonly"]]:
            fill(c["doctor"], vid, {**item, "answers": {**item["answers"], **override.get(item["code"], {})}})


def sugg(c, vid):
    return {(x["kind"], x["code"]): x for x in c["doctor"].get(f"/api/visits/{vid}/suggestions")}


def test_tavsiya_hypertension_ladder_with_protocol_pages(clinic):
    d = clinic["doctor"]
    p = patient(clinic, name="Rahimov Akmal", sex="m", birth="1960-03-01", chronic=["I10"])
    vid = to_doctor(clinic, p, {"form.nurse.vitals": {"sys": 165, "dia": 100}})
    s = sugg(clinic, vid)
    assert s[("dx", "I10")]["reasons"][0]["kind"] == "chronic"                         # диагноз на учёте — «продолжается»
    enal = s[("rx", "enal")]
    assert (enal["dose"], enal["freq"], enal["days"], enal["mode"]) == ("10 mg", 2, 0, "start") and enal["line"].startswith("Rp.: Tab. Enalaprili")
    why = enal["reasons"][0]
    assert "165/100" in why["text"]["ru"] and why["refs"][0]["page"] == 45 and why["refs"][0]["url"].endswith("#page=45") and "api-portal.gov.uz" in why["refs"][0]["url"]
    assert ("rx", "amlo") in s and ("rx", "ator") in s and ("rx", "indapx") not in s     # старт с двойной комбинации; статин в 66 лет
    d.post(f"/api/visits/{vid}/dx", 201, code="I10")
    assert d.get(f"/api/visits/{vid}/protocols")["I10"][0]["title"]["ru"] == "Артериальная гипертензия"
    rx = d.put(f"/api/visits/{vid}/rx", items=[{"code": "enal", "dose": "10 mg", "freq": 2, "days": 0, "reason": why}, {"code": "amlo", "dose": "5 mg", "freq": 1, "days": 0, "reason": s[("rx", "amlo")]["reasons"][0]}])
    assert rx[0]["reason"]["refs"][0]["page"] == 45
    assert ("rx", "enal") not in sugg(clinic, vid)                                       # выписанное больше не предлагается
    doctor_fill(clinic, vid, {})
    d.put(f"/api/visits/{vid}/kind", value="first")
    confirm_review(d, vid)
    done = d.post(f"/api/visits/{vid}/sign")
    lines = [ln for sec in done["text"]["ru"] for ln in sec["lines"]]
    assert any("Enalaprili" in ln and "[обоснование: АД 165/100" in ln for ln in lines)

    # Второй визит: на двух препаратах АД выше цели — третий (диуретик), прежние — «продолжить».
    vid2 = to_doctor(clinic, p, {"form.nurse.vitals": {"sys": 152, "dia": 94}})
    s2 = sugg(clinic, vid2)
    assert s2[("rx", "indapx")]["mode"] == "add" and s2[("rx", "enal")]["mode"] == "continue" and s2[("rx", "amlo")]["mode"] == "continue"
    assert ("rx", "amlo") in s2 and s2[("rx", "enal")]["reasons"][0]["kind"] == "therapy"


def test_tavsiya_checks_allergy(clinic):
    p = patient(clinic, name="Saidova Malika", sex="f", birth="1994-02-11", allergies=["Penitsillin"])
    vid = to_doctor(clinic, p, {})
    clinic["doctor"].put(f"/api/visits/{vid}/forms/form.doctor.objective", answers={"ent": "path", "ent_f": ["tonsil_plaque"]})
    clinic["doctor"].post(f"/api/visits/{vid}/dx", 201, code="J03.9")
    amox = sugg(clinic, vid)[("rx", "amoxc")]
    assert amox["reasons"][0]["refs"][0]["src"] == "orvi_pr"
    assert [(x["kind"], x["level"]) for x in amox["checks"]] == [("allergy", "danger")]



def test_rx_interactions_with_the_visit_and_with_current_therapy(clinic):
    """Взаимодействия: выписываемые друг с другом и с тем, что пациент уже принимает (длительная терапия прошлого визита);
    предложение «продолжить» тоже проверяется против нового назначения. Только префиксы ATC из правил справочника."""
    d = clinic["doctor"]
    p = patient(clinic, name="Qodirov Bahrom", sex="m", birth="1958-05-02", chronic=["I10"])
    vid = to_doctor(clinic, p, {"form.nurse.vitals": {"sys": 150, "dia": 95}})
    d.post(f"/api/visits/{vid}/dx", 201, code="I10")
    rx = d.put(f"/api/visits/{vid}/rx", items=[{"code": "enal", "dose": "10 mg", "freq": 2, "days": 0}, {"code": "para"}])
    assert all(not [c for c in r["checks"] if c["kind"] == "interaction"] for r in rx)          # эналаприл + парацетамол — без предупреждений
    doctor_fill(clinic, vid, {})
    d.put(f"/api/visits/{vid}/kind", value="first")
    confirm_review(d, vid)
    d.post(f"/api/visits/{vid}/sign")

    vid2 = to_doctor(clinic, p, {"form.nurse.vitals": {"sys": 148, "dia": 92}})
    rx = {r["code"]: r for r in d.put(f"/api/visits/{vid2}/rx", items=[{"code": "losar"}, {"code": "ibu"}, {"code": "inn_napro"}])}
    ix = lambda code: {(c["rule"], c["with"], c["level"], c["current"]) for c in rx[code]["checks"] if c["kind"] == "interaction"}
    assert ("raas_dual", "enal", "danger", True) in ix("losar")                                 # уже принимает эналаприл
    assert ("same_nsaid", "ibu", "danger", False) in ix("inn_napro")                            # два НПВП в одном визите
    assert ("nsaid_raas", "enal", "warn", True) in ix("ibu") and ("nsaid_raas", "losar", "warn", False) in ix("ibu")
    text = next(c for c in rx["losar"]["checks"] if c.get("rule") == "raas_dual")["text"]
    assert text["ru"].startswith("Losartanum + Enalaprilum (уже принимает): ИАПФ вместе с сартаном") and "allaqachon" in text["uz"]
    enal = sugg(clinic, vid2)[("rx", "enal")]                                                     # «продолжить» эналаприл — против нового лозартана
    assert enal["mode"] == "continue" and ("raas_dual", "danger") in {(c.get("rule"), c["level"]) for c in enal["checks"]}
    rx = d.put(f"/api/visits/{vid2}/rx", items=[{"code": "amlo"}])                             # продолжение без конфликтов — тихо
    assert not [c for c in rx[0]["checks"] if c["kind"] == "interaction"]


def test_rx_catalog_carries_the_state_registry(clinic):
    """Справочник МНН сверен с госреестром ЛС: у каждого МНН — действующие свидетельства и торговые названия для поиска;
    МНН реестра вне справочника видны, но выписать их нельзя (нет латыни и дозировок)."""
    d = clinic["doctor"]
    p = patient(clinic, name="Reyestr Tekshiruv", sex="m", birth="1970-03-03")
    vid = to_doctor(clinic, p, {"form.nurse.vitals": {"sys": 120, "dia": 80}})
    cat = d.get(f"/api/visits/{vid}/rx/catalog")
    assert cat["registry"]["records"] > 7000 and cat["registry"]["url"].startswith("https://uzpharm-control.uz")
    enal = next(i for i in cat["items"] if i["code"] == "enal")
    assert enal["reg"]["n"] > 0 and "ЭНАП" in enal["reg"]["trade"]
    assert all(i["reg"]["n"] > 0 for i in cat["items"])                                    # все МНН справочника зарегистрированы
    assert any(u["ru"] == "левофлоксацин" for u in cat["unlisted"])
    rx = d.put(f"/api/visits/{vid}/rx", items=[{"code": "enal"}])
    assert not [c for c in rx[0]["checks"] if c["kind"] == "registry"]


def test_visit_is_not_signed_with_a_dangerous_prescription(clinic):
    """Опасное назначение (здесь — иАПФ вместе с сартаном) не даёт подписать визит; убрали препарат — подпись проходит."""
    d = clinic["doctor"]
    p = patient(clinic, name="Xavfli Retsept", sex="m", birth="1962-02-02", chronic=["I10"])
    vid = to_doctor(clinic, p, {"form.nurse.vitals": {"sys": 150, "dia": 95}})
    d.post(f"/api/visits/{vid}/dx", 201, code="I10")
    d.put(f"/api/visits/{vid}/rx", items=[{"code": "enal"}, {"code": "losar"}])
    doctor_fill(clinic, vid, {})
    d.put(f"/api/visits/{vid}/kind", value="first")
    err = d.post(f"/api/visits/{vid}/sign", 400)
    assert err["code"] == "visits.rx_danger" and set(err["details"]["rx"]) == {"losar"}, err
    d.put(f"/api/visits/{vid}/rx", items=[{"code": "enal"}])
    confirm_review(d, vid)
    d.post(f"/api/visits/{vid}/sign")


def test_frequent_registry_inn_prescribe_with_their_rules(clinic):
    """Частые МНН из госреестра: строка рецепта по-латыни, правила взаимодействий по новым группам ATC."""
    d = clinic["doctor"]
    p = patient(clinic, name="Yangi Dorilar", sex="m", birth="1960-04-04")
    vid = to_doctor(clinic, p, {"form.nurse.vitals": {"sys": 130, "dia": 80}})
    rx = {r["code"]: r for r in d.put(f"/api/visits/{vid}/rx", items=[{"code": "inn_rivar"}, {"code": "inn_melox"}, {"code": "inn_ursod"}, {"code": "inn_tams"}])}
    assert rx["inn_ursod"]["line"] == "Rp.: Caps. Acidi ursodeoxycholici 0,25 N. 60 D.S."
    assert rx["inn_tams"]["line"] == "Rp.: Caps. Tamsulosini 0,0004 N. 30 D.S."
    rules = lambda r: {(c.get("rule"), c["level"]) for c in r["checks"] if c["kind"] == "interaction"}
    assert ("doac_nsaid", "warn") in rules(rx["inn_melox"]) | rules(rx["inn_rivar"])                # антикоагулянт + НПВП
    rx = {r["code"]: r for r in d.put(f"/api/visits/{vid}/rx", items=[{"code": "inn_ticag"}, {"code": "inn_clar"}, {"code": "glic"}, {"code": "inn_glim"}])}
    every = set().union(*(rules(r) for r in rx.values()))
    assert ("clar_ticag", "danger") in every and ("same_su", "danger") in every and ("sulf_hypo", "warn") in every


def test_crb65_and_centor_in_the_doctor_prognosis_with_their_rules(clinic):
    """Шкалы тяжести пневмонии и стрептококкового фарингита: карточка в «Прогнозе», предупреждение и что предлагается в план."""
    d = clinic["doctor"]
    old = patient(clinic, name="Qodirov Botir", sex="m", birth="1955-01-10")                  # 71 год
    vid = to_doctor(clinic, old, {"form.nurse.vitals": {"rr": 32, "sys": 118, "dia": 72}})
    d.put(f"/api/visits/{vid}/forms/form.doctor.objective", answers={"cons": "clear", "resp": "path", "resp_f": ["crepitation"]})
    d.post(f"/api/visits/{vid}/dx", 201, code="J18.9")
    adv = d.get(f"/api/visits/{vid}/advice")
    crb = next(s for s in adv["scores"] if s["code"] == "crb65")
    assert crb["value"] == 2 and crb["level"] == "warn"                                       # ЧДД ≥ 30 и возраст ≥ 65
    assert any(w["source"] == "rule.progn.crb65_mid" and "CRB-65 2 " in w["text"]["ru"] for w in adv["warnings"])
    assert not any(s["code"] == "centor" for s in adv["scores"])                               # горло не болит — шкалы нет

    young = patient(clinic, name="Karimova Zuhra", sex="f", birth="1975-06-01")               # 51 год
    vid = to_doctor(clinic, young, {"form.nurse.vitals": {"temp": 36.9}})
    d.put(f"/api/visits/{vid}/forms/form.doctor.complaints", answers={"throat": "yes", "cough": "yes", "fever": "no"})
    d.put(f"/api/visits/{vid}/forms/form.doctor.objective", answers={"lymph": "norm", "ent": "path", "ent_f": ["tonsil_plaque"]})
    d.post(f"/api/visits/{vid}/dx", 201, code="J03.9")
    cen = next(s for s in d.get(f"/api/visits/{vid}/advice")["scores"] if s["code"] == "centor")
    assert cen["value"] == 0                                                                   # налёт +1, возраст ≥ 45 −1
    s = sugg(clinic, vid)
    assert ("rx", "amoxc") not in s and ("lab", "swab") not in s                               # Centor ≤ 1: антибиотик убран, мазок не нужен


def test_combination_half_needs_a_reason_and_the_record_says_it(clinic):
    """Правило рекомендует два препарата вместе: врач взял один — второй либо назначается, либо причина одной кнопкой; запись не противоречит себе."""
    d = clinic["doctor"]
    p = patient(clinic, name="Toshmatov Ilhom", sex="m", birth="1958-05-05", chronic=["I10"])
    vid = to_doctor(clinic, p, {"form.nurse.vitals": {"sys": 168, "dia": 100}})
    s = sugg(clinic, vid)
    assert s[("rx", "enal")]["together"] == ["amlo"] and s[("rx", "amlo")]["together"] == ["enal"]
    why = s[("rx", "enal")]["reasons"][0]
    half = d.put(f"/api/visits/{vid}/rx", items=[{"code": "enal", "dose": "10 mg", "freq": 2, "days": 0, "reason": why}])
    assert half[0]["mates_missing"] == [{"code": "amlo", "latin": "Amlodipinum"}]                    # правило «старт с двух» — второго нет
    d.put(f"/api/visits/{vid}/rx", 400, items=[{"code": "enal", "dose": "10 mg", "freq": 2, "days": 0, "reason": {**why, "skip": {"codes": ["amlo"], "why": "whim"}}}])
    rx = d.put(f"/api/visits/{vid}/rx", items=[{"code": "enal", "dose": "10 mg", "freq": 2, "days": 0, "reason": {**why, "skip": {"codes": ["amlo"], "why": "frail"}}}])
    assert rx[0]["reason"]["skip"] == {"codes": ["amlo"], "why": "frail", "names": ["Amlodipinum"]} and rx[0]["mates_missing"] == []
    d.post(f"/api/visits/{vid}/dx", 201, code="I10")
    doctor_fill(clinic, vid, {})
    d.put(f"/api/visits/{vid}/kind", value="first")
    confirm_review(d, vid)
    done = d.post(f"/api/visits/{vid}/sign")
    ru = [ln for sec in done["text"]["ru"] for ln in sec["lines"] if "Enalaprili" in ln][0]
    uz = [ln for sec in done["text"]["uz"] for ln in sec["lines"] if "Enalaprili" in ln][0]
    assert "не назначен(ы) Amlodipinum: пожилой или ослабленный пациент, риск гипотонии]" in ru
    assert "Amlodipinum tayinlanmadi: keksa yoki holsiz bemor, gipotoniya xavfi]" in uz
    # «Частые диагнозы»: пока своих подписанных визитов мало — по учреждению; поставленный уже диагноз в частых не показывается.
    vid2 = to_doctor(clinic, p, {})
    often = d.get(f"/api/visits/{vid2}/dx/frequent")
    assert often[0]["code"] == "I10" and often[0]["scope"] == "clinic" and often[0]["n"] >= 1
    d.post(f"/api/visits/{vid2}/dx", 201, code="I10")
    assert all(x["code"] != "I10" for x in d.get(f"/api/visits/{vid2}/dx/frequent"))


def test_input_checks_block_the_impossible_and_ask_to_confirm_the_unusual(clinic):  # noqa: F811
    """Этап 1 проверок ввода: невозможное (АД 80/120, рост в метрах, дата вне окна) не сохраняется — с объяснением и
    исправлением в одно касание; необычное (t 34,2 °C, вес +19 % за месяц) закрывается только после «перемерил, верно»,
    подтверждение привязано к значению и попадает в запись."""
    from sqlalchemy import text

    from dmd.core.db import engine
    reg, nurse, doctor = clinic["reg"], clinic["nurse"], clinic["doctor"]
    p = patient(clinic, "Tekshiruv Bemor", "m", "1980-03-03")
    v = reg.post("/api/visits", 201, patient_id=p["id"])
    url = f"/api/visits/{v['id']}/forms/form.nurse.vitals"
    bad = nurse.put(url, 400, answers={"sys": 80, "dia": 120, "hr": 70})
    assert bad["code"] == "visits.invalid_answers" and bad["details"]["fields"] == ["sys", "dia"] and bad["details"]["checks"][0]["code"] == "bp_order"
    ask = nurse.put(url, 400, answers={"sys": 120, "dia": 80, "hr": 70, "temp": 34.2}, finish=True)
    assert ask["code"] == "visits.needs_confirm" and [c["code"] for c in ask["details"]["checks"]] == ["temp_odd"]
    # Подтверждение другого значения не засчитывается.
    assert nurse.put(url, 400, answers={"sys": 120, "dia": 80, "hr": 70, "temp": 34.2, "_ok": {"temp_odd": 34.5}}, finish=True)["code"] == "visits.needs_confirm"
    assert nurse.put(url, answers={"sys": 120, "dia": 80, "hr": 70, "temp": 34.2, "_ok": {"temp_odd": 34.2}}, finish=True)["state"] == "done"
    a_url = f"/api/visits/{v['id']}/forms/form.nurse.anthropometry"
    m = nurse.put(a_url, 400, answers={"height": 1.75, "weight": 80})
    assert m["details"]["fields"] == ["height"] and m["details"]["checks"][0]["code"] == "height_m"
    run = nurse.put(a_url, answers={"height": 175, "weight": 80})["run"]
    assert run["checks"] == [] and run["complete"]
    nurse.put(a_url, answers={"height": 175, "weight": 80}, finish=True)
    card = nurse.get(f"/api/visits/{v['id']}/card")
    vit = next(i for s in card["steps"] for i in s["forms"] if i["code"] == "form.nurse.vitals")
    assert vit["answers"]["_ok"] == {"temp_odd": 34.2} and vit["run"]["checks"][0]["confirmed"] is True
    for s in card["steps"]:
        for item in s["forms"]:
            if item["code"] == "form.nurse.routing":
                item["answers"] = {**item["answers"], "urgency": "normal"}       # t 34,2 °C перемерена — обычный приём с причиной
            if item["state"] not in ("done", "carried"):
                fill(nurse, v["id"], item)
    assert nurse.post(f"/api/visits/{v['id']}/move", to="doctor")["stage"] == "doctor"
    dcard = doctor.get(f"/api/visits/{v['id']}/card")
    for s in dcard["steps"]:
        for item in s["forms"]:
            if item["code"] == "form.doctor.outcome":
                o_url = f"/api/visits/{v['id']}/forms/form.doctor.outcome"
                assert "next" in doctor.put(o_url, 400, answers={**item["answers"], "next": "2026-11-01"})["details"]["fields"]
                assert "next" in doctor.put(o_url, 400, answers={**item["answers"], "next": "2026-02-30"})["details"]["fields"]
            if item["state"] not in ("done", "carried") and not item["readonly"]:
                fill(doctor, v["id"], item)
    doctor.post(f"/api/visits/{v['id']}/dx", 201, code="I10")
    doctor.put(f"/api/visits/{v['id']}/kind", value="first")
    confirm_review(doctor, v['id'])
    doc = doctor.post(f"/api/visits/{v['id']}/sign")
    signed = json.dumps(doc, ensure_ascii=False)
    assert "Qayta oʻlchandi va tasdiqlandi: harorat 34,2 °C." in signed and "Перемерено и подтверждено: температура 34,2 °C." in signed

    # Следующий визит через месяц: вес +19 % к подписанной карте — «перевзвесьте».
    with engine.begin() as cx:             # подписанная карта — месяц назад (сессия медсестры при этом не истекает)
        cx.execute(text("update visits.visit_form set updated_at = updated_at - interval '30 days' where visit_id = :v"), {"v": v["id"]})
    v2 = reg.post("/api/visits", 201, patient_id=p["id"])
    item = next(i for s in nurse.get(f"/api/visits/{v2['id']}/card")["steps"] for i in s["forms"] if i["code"] == "form.nurse.anthropometry")
    assert item["context"]["prev_weight"] == 80 and item["context"]["prev_days"] == 30
    run = nurse.put(f"/api/visits/{v2['id']}/forms/form.nurse.anthropometry", answers={"height": 175, "weight": 95})["run"]
    assert run["unconfirmed"] == ["weight_jump"]


def test_hypertension_plan_yearly_workup_and_ecg_for_grade_3(clinic):
    """АГ на учёте, АД 185/110: план предлагает обязательное обследование (протокол АГ, табл. 9) и ЭКГ сегодня (3-я степень).
    Раньше при опасном давлении и I10 план был пуст, если скрининги пациента ещё не просрочены."""
    d = clinic["doctor"]
    p = patient(clinic, name="Bosim Reja", sex="m", birth="1965-03-01", chronic=["I10"])
    vid = to_doctor(clinic, p, {"form.nurse.vitals": {"sys": 185, "dia": 110}})
    d.post(f"/api/visits/{vid}/dx", 201, code="I10")
    s = sugg(clinic, vid)
    assert {r["source"] for r in s[("fd", "ecg")]["reasons"]} >= {"rule.tv.ag.workup", "rule.tv.ag.severe"}
    for code in ("creat", "elec", "oam", "lip", "glu"):
        assert "rule.tv.ag.workup" in {r["source"] for r in s[("lab", code)]["reasons"]}, code
    severe = next(r for r in s[("fd", "ecg")]["reasons"] if r["source"] == "rule.tv.ag.severe")
    assert severe["text"]["ru"].startswith("АД 185/110 — 3-я степень") and severe["refs"]


def test_dangerous_nurse_values_reach_the_plan(clinic):
    """Опасные значения доврачебного осмотра попадают в план с причиной и протоколом: SpO₂ < 92 — рентген и ОАК,
    пульс ≥ 100 без лихорадки — ЭКГ, ТТГ, электролиты, глюкоза ≥ 16,7 — моча (кетоны), креатинин, электролиты, эндокринолог."""
    d = clinic["doctor"]
    p = patient(clinic, name="Xavfli Qiymat", sex="m", birth="1970-04-04", chronic=["E11.9"])
    vid = to_doctor(clinic, p, {"form.nurse.vitals": {"sys": 130, "dia": 80, "hr": 118, "spo2": 89, "temp": 36.8}, "form.nurse.glucose": {"glu": 18.2}})
    s = sugg(clinic, vid)
    src = lambda kind, code: {r["source"] for r in s[(kind, code)]["reasons"]}
    assert "rule.tv.spo2.low" in src("fd", "xray") and "rule.tv.spo2.low" in src("lab", "oak")
    for kind, code in (("fd", "ecg"), ("lab", "tsh"), ("lab", "elec")):
        assert "rule.tv.hr.abnormal" in src(kind, code), code
    for kind, code in (("lab", "oam"), ("lab", "creat"), ("lab", "elec"), ("referral", "endo")):
        assert "rule.tv.glu.high" in src(kind, code), code
    spo2 = next(r for r in s[("fd", "xray")]["reasons"] if r["source"] == "rule.tv.spo2.low")
    assert spo2["text"]["ru"].startswith("SpO₂ 89 %") and spo2["refs"]
    assert ("dx", "R73.0") not in s                                            # диабет уже на учёте — не «гипергликемия»


def test_hypoglycemia_in_diabetes_asks_for_kidneys_and_education(clinic):
    d = clinic["doctor"]
    p = patient(clinic, name="Past Qand", sex="f", birth="1958-04-04", chronic=["E11.9"])
    vid = to_doctor(clinic, p, {"form.nurse.glucose": {"glu": 3.2}})
    s = sugg(clinic, vid)
    assert "rule.tv.glu.hypo_dm" in {r["source"] for r in s[("lab", "creat")]["reasons"]}
    assert ("education", "glu") in s and ("referral", "endo") not in s
