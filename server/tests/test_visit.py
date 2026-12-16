"""Этап 2 (ТЗ, раздел 13): сквозной сценарий «запись → медсестра → врач → подпись» и требования раздела 7.1."""
from datetime import timedelta

import pytest
from conftest import PERSON, T0, first_login, confirm_review
from sqlalchemy import text

from dmd.core import clock
from dmd.core.db import engine

NURSE_OK = {"form.nurse.purpose": {"text": "Bosh ogʻrigʻi"}, "form.nurse.vitals": {"sys": 162, "dia": 98, "hr": 86},
            "form.nurse.anthropometry": {"height": 165, "weight": 81}, "form.nurse.triage": {"state": "ok", "rf_chest": "no", "rf_preg": "no"},
            "form.nurse.risk": {"fdm": "yes"}, "scr.angina": {"a1": "no", "a4": "no"}}


@pytest.fixture
def clinic(district):
    """Поликлиника с регистратурой, медсестрой и врачом, назначенными по цепочке 5.1."""
    head, hr = district["head"], district["hr"]
    c = head.post("/api/org/nodes", 201, parent_id=district["district"]["id"], type="clinic2", name="1-son oilaviy poliklinika", params={"population": 24000})
    prop = head.get(f"/api/staff/nodes/{c['id']}")["proposal"]["rows"]
    head.put(f"/api/staff/nodes/{c['id']}/positions", positions=[{"post": r["post"], "rates": r["rates"]} for r in prop if r["rates"]])
    pos = {p["post"]: p for p in head.get(f"/api/staff/nodes/{c['id']}")["positions"]}
    out = {**district, "clinic": c}
    for key, post, name, ident in (("reg", "registry_nurse", "Tosheva Nodira", "40505800000011"), ("nurse", "practice_nurse", "Sodiqova Nargiza", "40505800000012"),
                                   ("doctor", "family_doctor", "Aliyev Bobur", "30505800000013")):
        person = hr.post("/api/staff/persons", 201, **PERSON(name, ident))
        req = hr.post("/api/staff/assignments", 201, position_id=pos[post]["id"], person_id=person["id"], start_date="2026-11-28")
        acc = head.post(f"/api/staff/assignments/{req['id']}/approve")["account"]
        temp = head.post(f"/api/accounts/{acc['id']}/reset-password")
        out[key] = first_login(temp["login"], temp["temporary_password"])
    return out


def patient(c, name="Karimova Dilnoza", sex="f", birth="1968-05-10", **kw):
    return c["reg"].post("/api/patients", 201, full_name=name, sex=sex, birth_date=birth, node_id=c["clinic"]["id"], **kw)


def nurse_pass(c, visit_id, answers=NURSE_OK, skip=()):
    for code, a in answers.items():
        if code not in skip:
            c["nurse"].put(f"/api/visits/{visit_id}/forms/{code}", answers=a, finish=True)


def steps(card):
    return {s["code"]: s for s in card["steps"]}


def doctor_pass(c, vid):
    d = c["doctor"]
    d.put(f"/api/visits/{vid}/forms/form.doctor.complaints", answers={"text": "Bosh ogʻrigʻi"}, finish=True)
    d.put(f"/api/visits/{vid}/forms/form.doctor.objective", answers={"heart": "norm"}, finish=True)
    d.post(f"/api/visits/{vid}/dx", 201, code="I10")


def test_booking_nurse_doctor_signature(clinic):
    reg, nurse, doctor = clinic["reg"], clinic["nurse"], clinic["doctor"]
    p = patient(clinic, allergies=["Penitsillin"])
    v = reg.post("/api/visits", 201, patient_id=p["id"], purpose="Bosh ogʻrigʻi")
    assert v["stage"] == "nurse"
    assert reg.post("/api/visits", 409, patient_id=p["id"])["code"] == "visits.already_open"

    # Очередь медсестры: кто ждёт и сколько; у врача пока пусто.
    clock.set_now(T0 + timedelta(minutes=12))
    q = nurse.get("/api/visits/queue")
    assert [(x["patient"]["full_name"], x["wait_minutes"], x["purpose"]) for x in q] == [("Karimova Dilnoza", 12, "Bosh ogʻrigʻi")]
    assert doctor.get("/api/visits/queue") == []
    doctor.get(f"/api/visits/{v['id']}/card", 403)                    # визит на этапе медсестры

    # Передать врачу нельзя, пока карточка не заполнена: ответ говорит, чего не хватает и где.
    err = nurse.post(f"/api/visits/{v['id']}/move", 400, to="doctor")
    assert err["code"] == "visits.not_ready" and [s["step"] for s in err["details"]["steps"]] == ["purpose", "vitals", "anthropometry", "triage", "risk", "screening"]
    # Незавершённый ввод сохраняется черновиком; закрыть форму с пропуском нельзя; недопустимое значение не принимается.
    assert nurse.put(f"/api/visits/{v['id']}/forms/form.nurse.vitals", answers={"sys": 162})["state"] == "draft"
    assert nurse.put(f"/api/visits/{v['id']}/forms/form.nurse.vitals", 400, answers={"sys": 162}, finish=True)["details"]["fields"] == ["dia", "hr"]
    assert nurse.put(f"/api/visits/{v['id']}/forms/form.nurse.vitals", 400, answers={"sys": 999})["code"] == "visits.invalid_answers"
    nurse_pass(clinic, v["id"])
    assert nurse.post(f"/api/visits/{v['id']}/move", to="doctor") == {"stage": "doctor", "urgent": False, "branched": False}
    nurse.put(f"/api/visits/{v['id']}/forms/form.nurse.vitals", 403, answers={"sys": 120})     # этап ушёл — медсестра больше не правит

    # Врач: данные медсестры — только для просмотра и только вне нормы в блоке «обратите внимание».
    card = doctor.get(f"/api/visits/{v['id']}/card")
    st = steps(card)
    assert st["nurse"]["readonly"] and [f["answers"] for f in st["nurse"]["forms"]][1] == {"sys": 162, "dia": 98, "hr": 86}
    assert [(a["form"], a["field"], a["value"]["uz"]) for a in card["attention"] if a["form"]] == [("form.nurse.risk", "fdm", "Ha")]
    assert card["next"] == [{"to": "done", "require": ["card.complete", "visit.dx", "visit.signed"]}]
    assert nurse.get(f"/api/visits/{v['id']}/history", 403)["code"] == "visits.not_your_stage"       # история — врачу
    assert doctor.put(f"/api/visits/{v['id']}/forms/form.nurse.vitals", 403, answers={"sys": 1})["code"] == "visits.readonly"

    # Подписать нельзя, пока не заполнено и нет диагноза.
    doctor.put(f"/api/visits/{v['id']}/kind", value="first")
    err = doctor.post(f"/api/visits/{v['id']}/sign", 400)
    assert err["code"] == "visits.not_ready" and err["details"]["missing"] == ["visit.dx"]
    # Зависимое поле: «изменения» требуют описания.
    assert doctor.put(f"/api/visits/{v['id']}/forms/form.doctor.objective", 400, answers={"heart": "chg"}, finish=True)["details"]["fields"] == ["heart_note"]
    # Подсказка диагноза — по правилу, с причиной; диагноз не по полу не подсказывается.
    hint = [s for s in doctor.get(f"/api/visits/{v['id']}/suggestions") if s["kind"] == "dx"]
    assert [(h["code"], h["reasons"][0]["source"]) for h in hint] == [("I10", "rule.t.dx")]
    doctor_pass(clinic, v["id"])

    # План: предложения с причиной — по правилу (ИМТ и наследственность) и по полу и возрасту (женщина 58 лет — маммография).
    sugg = {s["code"]: s for s in doctor.get(f"/api/visits/{v['id']}/suggestions")}
    assert set(sugg) == {"glu", "hba1c", "mammo"}                     # «unknown_test» из правила нет в справочнике — не предлагается; I10 уже поставлен; N40 — не по полу
    assert sugg["glu"]["reasons"][0]["kind"] == "rule" and sugg["mammo"]["reasons"][0] == {
        "kind": "screening", "source": "breast_mammo", "text": {"ru": "Скрининг рака молочной железы", "uz": "Скрининг рака молочной железы"},
        "basis": {"act": "Приказ МЗ № 175", "ref": "прил. 6, п. 33", "state": "by_act"}, "sex": "f", "age": 58}
    saved = doctor.put(f"/api/visits/{v['id']}/orders", items=[{"kind": "fd", "code": "mammo"}, {"kind": "lab", "code": "glu"}, {"kind": "referral", "code": "cardiologist"}])
    assert {o["code"]: o["reason"] and o["reason"]["kind"] for o in saved} == {"mammo": "screening", "glu": "rule", "cardiologist": None}
    assert {o["title"]["ru"] for o in saved} == {"Маммография", "Глюкоза", "Кардиолог"}
    assert {"kind": "referral", "code": "cardiologist", "title": {"ru": "Кардиолог", "uz": "Кардиолог"}} in doctor.get(f"/api/visits/{v['id']}/catalog")
    assert doctor.put(f"/api/visits/{v['id']}/orders", 400, items=[{"kind": "lab", "code": "nope"}])["code"] == "visits.order_unknown"

    # Подпись: пробная ЭЦП, отпечаток, визит закрыт и неизменяем.
    doctor.put(f"/api/visits/{v['id']}/kind", value="first")
    confirm_review(doctor, v['id'])
    done = doctor.post(f"/api/visits/{v['id']}/sign")
    assert done["stage"] == "done" and done["signature"]["provider"] == "simulated" and done["signature"]["trial"] is True and len(done["sha256"]) == 64
    assert doctor.post(f"/api/visits/{v['id']}/dx", 409, code="J06.9")["code"] == "visits.signed"
    assert nurse.get("/api/visits/queue") == [] and doctor.get("/api/visits/queue") == []
    with pytest.raises(Exception, match="immutable"), engine.begin() as conn:
        conn.execute(text("UPDATE documents.signed SET sha256 = 'x'"))
    types = [e["type"] for e in clinic["admin"].get("/api/audit?limit=500")]
    for t in ("patients.created", "visits.created", "visits.stage_changed", "visits.form_done", "documents.signed"):
        assert t in types, t
    assert "Karimova" not in str(clinic["admin"].get("/api/audit?limit=500"))        # в журнале действий нет персональных данных пациента


def test_card_follows_sex_and_age(clinic):
    """ТЗ 7.1 Б: опросники и исследования — по полу и возрасту; неподходящего нет; то, что спрашивает врач, не попадает медсестре."""
    reg, nurse = clinic["reg"], clinic["nurse"]
    cases = [("Ayol 58", "f", "1968-05-10", {"scr.angina"}, True), ("Erkak 45", "m", "1981-11-28", {"scr.angina", "scr.prostate"}, False),
             ("Erkak 44", "m", "1981-11-29", {"scr.angina"}, False), ("Qiz 7", "f", "2019-06-01", set(), True), ("Erkak 17", "m", "2008-11-29", set(), False)]
    for name, sex, birth, expected, has_preg in cases:
        p = patient(clinic, name, sex, birth)
        v = reg.post("/api/visits", 201, patient_id=p["id"])
        st = steps(nurse.get(f"/api/visits/{v['id']}/card"))
        assert {f["code"] for f in st["screening"]["forms"]} == expected, name
        triage = st["triage"]["forms"][0]["run"]["visible"]
        assert ("rf_preg" in triage) is has_preg, name


def test_screening_by_age_is_not_offered_again_within_its_period(clinic):
    """ТЗ 7.1 Б, п. 3: положенное предлагается, только если срок программы прошёл."""
    reg, nurse, doctor = clinic["reg"], clinic["nurse"], clinic["doctor"]
    p = patient(clinic)
    v = reg.post("/api/visits", 201, patient_id=p["id"])
    nurse_pass(clinic, v["id"])
    nurse.post(f"/api/visits/{v['id']}/move", to="doctor")
    assert "mammo" in {s["code"] for s in doctor.get(f"/api/visits/{v['id']}/suggestions")}
    doctor.put(f"/api/visits/{v['id']}/orders", items=[{"kind": "fd", "code": "mammo"}])
    doctor_pass(clinic, v["id"])
    doctor.put(f"/api/visits/{v['id']}/kind", value="first")
    confirm_review(doctor, v['id'])
    doctor.post(f"/api/visits/{v['id']}/sign")
    # Следующий визит в тот же день: маммография только что назначена — срок программы (24 мес.) не прошёл.
    clock.set_now(T0 + timedelta(minutes=20))
    v2 = reg.post("/api/visits", 201, patient_id=p["id"])
    nurse_pass(clinic, v2["id"], skip=("form.nurse.anthropometry", "form.nurse.risk"))
    nurse.post(f"/api/visits/{v2['id']}/move", to="doctor")
    doctor.post(f"/api/visits/{v2['id']}/history/seen")
    assert "mammo" not in {s["code"] for s in doctor.get(f"/api/visits/{v2['id']}/suggestions")}


def test_periodic_forms_are_carried_with_date(clinic):
    """Антропометрия и факторы риска: срок не истёк — подставляется прошлое значение с датой (ТЗ 6.2.1, Б.1 строки 6 и 8)."""
    reg, nurse, doctor = clinic["reg"], clinic["nurse"], clinic["doctor"]
    p = patient(clinic)
    v = reg.post("/api/visits", 201, patient_id=p["id"])
    nurse_pass(clinic, v["id"])
    nurse.post(f"/api/visits/{v['id']}/move", to="doctor")
    doctor_pass(clinic, v["id"])
    doctor.put(f"/api/visits/{v['id']}/kind", value="first")
    confirm_review(doctor, v['id'])
    doctor.post(f"/api/visits/{v['id']}/sign")
    v2 = reg.post("/api/visits", 201, patient_id=p["id"])
    st = steps(nurse.get(f"/api/visits/{v2['id']}/card"))
    a, r, vit = st["anthropometry"]["forms"][0], st["risk"]["forms"][0], st["vitals"]["forms"][0]
    assert a["state"] == "carried" and a["answers"] == {"height": 165, "weight": 81} and a["carried_from"].startswith("2026-11-28")
    assert r["state"] == "carried" and st["anthropometry"]["complete"] and st["risk"]["complete"]
    assert vit["state"] == "empty"                                    # давление и пульс — каждый визит
    # «Измерить заново»: медсестра перезаписывает подставленное.
    assert nurse.put(f"/api/visits/{v2['id']}/forms/form.nurse.anthropometry", answers={"height": 165, "weight": 79}, finish=True)["state"] == "done"


def test_anthropometry_period_by_age_follows_the_spec(clinic):
    """До 1 г. ежемесячно; 1–3 г. раз в 3 мес.; 3–7 лет раз в 6 мес.; с 7 лет ежегодно (ТЗ, Б.1, строка 6)."""
    from dmd.core.db import session_scope
    from dmd.modules.registry import contract as registry
    from dmd.modules.visits.service import _period_months
    step = {"period_dict": "dict.anthropometry.schedule"}
    with session_scope() as db:
        got = [_period_months(db, step, {}, {"age_months": m}) for m in (0, 11, 12, 35, 36, 72, 83, 84, 700)]
    assert got == [1, 1, 3, 3, 6, 6, 6, 12, 12]


def test_red_flag_opens_the_emergency_path(clinic):
    reg, nurse, doctor = clinic["reg"], clinic["nurse"], clinic["doctor"]
    p = patient(clinic)
    v = reg.post("/api/visits", 201, patient_id=p["id"])
    nurse_pass(clinic, v["id"], {**NURSE_OK, "form.nurse.triage": {"state": "ok", "rf_chest": "yes", "rf_preg": "no"}})
    assert nurse.get(f"/api/visits/{v['id']}/card")["danger"][0]["field"] == "rf_chest"
    assert nurse.post(f"/api/visits/{v['id']}/move", to="doctor") == {"stage": "emergency", "urgent": True, "branched": True}
    # Решение заказчика (30.11.2026): 103 вызывает медсестра, визит закрывается у неё; врачу пациент не попадает.
    assert doctor.get("/api/visits/queue") == []
    q = nurse.get("/api/visits/queue")
    assert q[0]["urgent"] and q[0]["stage"] == "emergency"
    err = nurse.post(f"/api/visits/{v['id']}/sign", 400)
    assert err["code"] == "visits.not_ready" and err["details"]["steps"][0]["step"] == "call"
    nurse.put(f"/api/visits/{v['id']}/forms/form.nurse.emergency", answers={"called": "called", "called_at": "10:42"}, finish=True)
    confirm_review(nurse, v['id'])
    done = nurse.post(f"/api/visits/{v['id']}/sign")
    assert done["stage"] == "done" and done["signature"]["trial"]
    assert nurse.get("/api/visits/queue") == []
    doctor.get(f"/api/visits/{v['id']}/card", 409)


def test_urgent_patients_go_first_in_the_queue(clinic):
    reg, nurse = clinic["reg"], clinic["nurse"]
    a = reg.post("/api/visits", 201, patient_id=patient(clinic, "Birinchi Bemor")["id"])
    clock.set_now(T0 + timedelta(minutes=5))
    b = reg.post("/api/visits", 201, patient_id=patient(clinic, "Ikkinchi Bemor", birth="1970-01-01")["id"])
    assert [x["id"] for x in nurse.get("/api/visits/queue")] == [a["id"], b["id"]]


def test_diagnosis_by_sex_is_shown_grey_with_the_reason(clinic):
    reg, nurse, doctor = clinic["reg"], clinic["nurse"], clinic["doctor"]
    v = reg.post("/api/visits", 201, patient_id=patient(clinic)["id"])
    nurse_pass(clinic, v["id"])
    nurse.post(f"/api/visits/{v['id']}/move", to="doctor")
    assert doctor.get(f"/api/visits/{v['id']}/dx/search?q=") == []                       # пустой запрос — без списка на 14 тыс. кодов
    n40 = doctor.get(f"/api/visits/{v['id']}/dx/search?q=N40")[0]
    assert {k: n40[k] for k in ("code", "title", "allowed", "only_sex")} == {"code": "N40", "title": {"ru": "Гиперплазия предстательной железы"}, "allowed": False, "only_sex": "m"}
    assert doctor.get(f"/api/visits/{v['id']}/dx/search?q=I10")[0]["allowed"]
    assert doctor.post(f"/api/visits/{v['id']}/dx", 400, code="N40")["code"] == "visits.dx_wrong_sex"
    assert [x["code"] for x in doctor.get(f"/api/visits/{v['id']}/dx/search?q=гиперт")] == ["I10"]


def test_history_must_be_seen_before_a_new_card(clinic):
    """ТЗ 7.1 А: от старой к новой; последние три целиком; пока история не просмотрена, новая карта не открывается; просмотр — в журнале."""
    reg, nurse, doctor = clinic["reg"], clinic["nurse"], clinic["doctor"]
    p = patient(clinic)

    def visit(n):
        clock.set_now(T0 + timedelta(minutes=4 * n))
        v = reg.post("/api/visits", 201, patient_id=p["id"], purpose=f"tashrif {n}")
        nurse_pass(clinic, v["id"], skip=("form.nurse.anthropometry", "form.nurse.risk") if n else ())
        nurse.post(f"/api/visits/{v['id']}/move", to="doctor")
        return v["id"]

    first = visit(0)
    h = doctor.get(f"/api/visits/{first}/history")
    assert h["items"] == [] and h["required"] is False and h["can_open"]          # истории нет — карта открывается сразу
    doctor_pass(clinic, first)
    doctor.put(f"/api/visits/{first}/kind", value="first")
    confirm_review(doctor, first)
    doctor.post(f"/api/visits/{first}/sign")
    for n in range(1, 5):
        vid = visit(n)
        assert doctor.get(f"/api/visits/{vid}/card", 409)["code"] == "visits.history_required"
        assert doctor.post(f"/api/visits/{vid}/sign", 409)["code"] == "visits.history_required"
        h = doctor.post(f"/api/visits/{vid}/history/seen")
        assert h["can_open"] and len(h["items"]) == n
        doctor_pass(clinic, vid)
        doctor.put(f"/api/visits/{vid}/kind", value="first")
        confirm_review(doctor, vid)
        doctor.post(f"/api/visits/{vid}/sign")
    last = visit(5)
    h = doctor.get(f"/api/visits/{last}/history")
    purposes = [i["content"]["visit"]["purpose"] for i in h["items"]]
    assert purposes == [f"tashrif {n}" for n in range(5)]                          # от старой к новой
    assert [i["full"] for i in h["items"]] == [False, False, True, True, True] and h["full"] == 3
    assert all(i["intact"] and i["signature"]["trial"] for i in h["items"]) and {i["group"] for i in h["items"]} == {"2026-11"}
    seen = [e for e in clinic["admin"].get("/api/audit?type=visits.history_seen")]
    assert len(seen) == 4 and seen[0]["payload"] == {"cards": 4} and seen[0]["actor"]["display_name"] == "Aliyev Bobur"


def test_old_card_keeps_the_form_version_it_was_filled_with(clinic):
    """Принцип 4: правка формы не меняет старые карты."""
    import copy
    import json
    from pathlib import Path

    from dmd.core.config import settings
    from dmd.core.db import session_scope
    from dmd.core.events import Actor
    from dmd.modules.registry import service as registry
    reg, nurse, doctor = clinic["reg"], clinic["nurse"], clinic["doctor"]
    p = patient(clinic)
    v = reg.post("/api/visits", 201, patient_id=p["id"])
    nurse_pass(clinic, v["id"], skip=("form.nurse.vitals",))
    nurse.put(f"/api/visits/{v['id']}/forms/form.nurse.vitals", answers={"sys": 120})         # черновик по версии 1
    form = json.loads(next(Path(settings.descriptions_dir).rglob("form.nurse.vitals.json")).read_text(encoding="utf-8"))
    new = copy.deepcopy(form)
    new["version"] = 2
    new["fields"].append({"code": "spo2", "type": "number", "label": {"ru": "SpO2"}, "min": 50, "max": 100, "required": True, "asks": ["role.nurse"]})
    with session_scope() as db:
        registry.publish(db, Actor.system(), new, "test")
    # Начатый визит дорабатывается по своей версии формы: нового обязательного поля в нём нет.
    assert nurse.put(f"/api/visits/{v['id']}/forms/form.nurse.vitals", answers={"sys": 120, "dia": 80, "hr": 70}, finish=True)["state"] == "done"
    nurse.post(f"/api/visits/{v['id']}/move", to="doctor")
    doctor_pass(clinic, v["id"])
    doctor.put(f"/api/visits/{v['id']}/kind", value="first")
    confirm_review(doctor, v['id'])
    doctor.post(f"/api/visits/{v['id']}/sign")
    v2 = reg.post("/api/visits", 201, patient_id=patient(clinic, "Boshqa Bemor", birth="1975-01-01")["id"])
    assert nurse.put(f"/api/visits/{v2['id']}/forms/form.nurse.vitals", 400, answers={"sys": 120, "dia": 80, "hr": 70}, finish=True)["details"]["fields"] == ["spo2"]
    v3 = reg.post("/api/visits", 201, patient_id=p["id"])
    nurse_pass(clinic, v3["id"], skip=("form.nurse.anthropometry", "form.nurse.risk", "form.nurse.vitals"))
    nurse.put(f"/api/visits/{v3['id']}/forms/form.nurse.vitals", answers={"sys": 120, "dia": 80, "hr": 70, "spo2": 98}, finish=True)
    nurse.post(f"/api/visits/{v3['id']}/move", to="doctor")
    doc = doctor.get(f"/api/visits/{v3['id']}/history")["items"][0]["content"]
    vit = next(f for f in doc["forms"] if f["code"] == "form.nurse.vitals")
    assert vit["version"] == 1 and [x["code"] for x in vit["form"]["fields"]] == ["sys", "dia", "hr"]


def test_scope_of_patients_and_visits(clinic):
    reg, hr = clinic["reg"], clinic["hr"]
    p = patient(clinic)
    hr.get(f"/api/patients/{p['id']}", 403)                            # у кадров нет доступа к картам
    assert reg.get("/api/patients?q=Karim")["items"][0]["id"] == p["id"]
    assert reg.post("/api/patients", 400, full_name="X", sex="f", birth_date="1990-01-01", node_id=clinic["clinic"]["id"], pinfl="123")["code"] == "patients.bad_pinfl"
    clinic["nurse"].post("/api/visits", 403, patient_id=p["id"])        # запись — не дело медсестры
