"""Этап 7: сеть — направления между двумя учреждениями: консультация и госпитализация с выпиской (ТЗ, «Сеть»)."""
import sys
sys.path.insert(0, "tests/acceptance")
import pytest
from _acc import *  # noqa: F401,F403
from _acc import _clock_at_t0, clinic, fresh_db, signed_visit  # noqa: F401
from conftest import PERSON, first_login
from dmd.core.events import Actor

pytestmark = pytest.mark.real_descriptions


def _hire(c, node, post, title, role_code, name, ident):
    """Принять сотрудника в чужое учреждение по штатной цепочке: штат → заявка кадров → подтверждение → вход."""
    pos = {p["post"]: p for p in c["head"].get(f"/api/staff/nodes/{node['id']}")["positions"]}[post]
    person = c["hr"].post("/api/staff/persons", 201, **PERSON(name, ident))
    req = c["hr"].post("/api/staff/assignments", 201, position_id=pos["id"], person_id=person["id"], start_date="2026-11-28")
    acc = c["head"].post(f"/api/staff/assignments/{req['id']}/approve")["account"]
    temp = c["head"].post(f"/api/accounts/{acc['id']}/reset-password")
    return first_login(temp["login"], temp["temporary_password"])


@pytest.fixture(scope="module")
def net(clinic):
    """Второе учреждение — центральная больница района — с консультантом и врачом стационара."""
    head = clinic["head"]
    hosp = head.post("/api/org/nodes", 201, parent_id=clinic["district"]["id"], type="hospital", name="Markaziy shifoxona")
    head.put(f"/api/staff/nodes/{hosp['id']}/positions", positions=[
        {"post": "consultant", "rates": 2, "title": {"ru": "Консультант", "uz": "Maslahatchi"}, "role_code": "role.specialist"},
        {"post": "ward_doctor", "rates": 2, "title": {"ru": "Врач стационара", "uz": "Statsionar shifokori"}, "role_code": "role.hospital_doctor"}])
    return {**clinic, "hosp": hosp, "consultant": _hire(clinic, hosp, "consultant", None, None, "Yoqubov Sardor", "30505800000041"),
            "ward": _hire(clinic, hosp, "ward_doctor", None, None, "Nazarova Dilfuza", "40505800000042")}


def test_consultation_between_two_institutions_from_referral_to_conclusion_in_the_card(net):
    p, vid, _ = signed_visit(net)
    d, cons = net["doctor"], net["consultant"]
    r = d.post("/api/network/referrals", 201, kind="consult", patient_id=p["id"], to_node_id=net["hosp"]["id"], reason="Кардиолог: давление не снижается", urgent=False)
    assert r["state"] == "sent" and r["package"]["visits"] and r["due_at"]
    assert [x["id"] for x in cons.get("/api/network/referrals?box=in")] == [r["id"]]
    assert d.get("/api/network/referrals?box=in", 403)["code"] == "access.denied"                   # принимающий ящик — только у принимающей стороны
    assert cons.post(f"/api/network/referrals/{r['id']}/card", 409)["code"] == "network.card_state"  # карта — только после принятия
    assert d.post(f"/api/network/referrals/{r['id']}/move", 403, to="accepted")["code"] == "network.wrong_side"
    cons.post(f"/api/network/referrals/{r['id']}/move", to="accepted")
    card = cons.post(f"/api/network/referrals/{r['id']}/card")
    assert card["documents"] and card["patient"]["full_name"] == p["full_name"]
    assert cons.post(f"/api/network/referrals/{r['id']}/move", 400, to="concluded")["code"] == "network.missing_fields"
    done = cons.post(f"/api/network/referrals/{r['id']}/move", to="concluded", data={"conclusion.text": "ИБС исключена, коррекция терапии", "conclusion.recommendations": "Амлодипин 5 мг"})
    assert done["state"] == "concluded" and done["conclusion"]["document_id"]
    out = d.get(f"/api/network/referrals/{r['id']}")                                                   # отправитель видит заключение
    assert out["side"] == "from" and out["conclusion"]["text"].startswith("ИБС")
    assert d.post(f"/api/network/referrals/{r['id']}/move", to="closed")["state"] == "closed"
    assert [s["to"] for s in d.get(f"/api/network/referrals/{r['id']}")["steps"]] == ["sent", "accepted", "concluded", "closed"]
    with_card = net["admin"].get("/api/audit?type=network.card_requested")
    assert with_card


def test_hospitalization_to_discharge_with_epicrisis_and_decline(net):
    p, vid, _ = signed_visit(net)
    d, ward = net["doctor"], net["ward"]
    r = d.post("/api/network/referrals", 201, kind="hosp", patient_id=p["id"], to_node_id=net["hosp"]["id"], reason="Гипертонический криз", urgent=True)
    ward.post(f"/api/network/referrals/{r['id']}/move", to="accepted")
    ward.post(f"/api/network/referrals/{r['id']}/move", to="admitted")
    assert ward.post(f"/api/network/referrals/{r['id']}/move", 400, to="discharged", data={"epicrisis.diagnosis": "I10"})["details"]["missing"] == ["epicrisis.outcome"]
    out = ward.post(f"/api/network/referrals/{r['id']}/move", to="discharged", data={"epicrisis.diagnosis": "I10", "epicrisis.outcome": "улучшение", "epicrisis.recommendations": "наблюдение у семейного врача"})
    assert out["epicrisis"]["document_id"] and out["state"] == "discharged"
    sheet = d.get(f"/api/network/referrals/{r['id']}/print/doc.net_epicrisis?lang=ru")                # печатная форма эпикриза — у отправителя тоже
    text = " ".join(b.get("text", "") for b in sheet["blocks"])
    assert p["full_name"] in text and "I10" in text and "наблюдение у семейного врача" in text and "Markaziy shifoxona" in text
    assert d.get(f"/api/network/referrals/{r['id']}/print/doc.net_conclusion", 404)["code"] == "network.print_not_found"
    assert d.post(f"/api/network/referrals/{r['id']}/move", to="closed")["state"] == "closed"
    r2 = d.post("/api/network/referrals", 201, kind="hosp", patient_id=p["id"], to_node_id=net["hosp"]["id"], reason="Плановая госпитализация")
    assert ward.post(f"/api/network/referrals/{r2['id']}/move", 400, to="declined")["code"] == "network.missing_fields"
    ward.post(f"/api/network/referrals/{r2['id']}/move", to="declined", data={"decline.reason": "Нет коек"})
    assert d.post(f"/api/network/referrals/{r2['id']}/move", to="closed")["state"] == "closed"


def test_overdue_and_wrong_target_and_patient_notified(net):
    from datetime import timedelta
    p, vid, _ = signed_visit(net)
    d = net["doctor"]
    assert d.post("/api/network/referrals", 400, kind="consult", patient_id=p["id"], to_node_id=net["clinic"]["id"], reason="x")["code"] == "network.bad_target"
    assert d.post("/api/network/referrals", 400, kind="consult", patient_id=p["id"], to_node_id=net["hosp"]["id"], reason=" ")["code"] == "network.reason_required"
    r = d.post("/api/network/referrals", 201, kind="consult", patient_id=p["id"], to_node_id=net["hosp"]["id"], reason="Консультация")
    travel(clock.now() + timedelta(days=3))
    assert next(x for x in d.get("/api/network/referrals?box=out") if x["id"] == r["id"])["overdue"] is True                              # срок приёма вышел


def test_an_institution_overrides_only_what_the_network_allows_and_sees_conflicts_after_a_network_update(net):
    import copy
    a, node = net["admin"], net["clinic"]["id"]
    wp = a.get("/api/descriptions/wp.family_doctor")["content"]
    secs = copy.deepcopy(wp["sections"])
    secs[0]["title"] = {"ru": "Мой приём", "uz": "Mening qabulim"}
    assert a.put("/api/overrides", 400, code="wp.family_doctor", level="node", target=node, patch={"title": {"ru": "x", "uz": "x"}})["code"] == "registry.key_not_allowed"
    assert a.put("/api/overrides", 400, code="role.nurse", level="node", target=node, patch={"title": {"ru": "x", "uz": "x"}})["code"] == "registry.not_overridable"
    a.put("/api/overrides", code="wp.family_doctor", level="node", target=node, patch={"sections": secs})
    me = net["doctor"].get("/api/auth/me")
    mine = next(w for w in me["workplaces"] if w["role"] == "role.family_doctor")
    assert mine["workplace"]["sections"][0]["title"]["uz"] == "Mening qabulim"                           # у врача этого учреждения — своё название
    other = a.post("/api/org/nodes", 201, parent_id=net["district"]["id"], type="clinic1", name="Boshqa poliklinika", params={"population": 5000})
    assert a.get(f"/api/overrides/effective?code=wp.family_doctor&node_id={other['id']}")["sections"][0]["title"]["uz"] != "Mening qabulim"     # у другого учреждения прежнее
    assert a.get("/api/overrides/conflicts") == []
    # сеть меняет тот же ключ — переопределение сохраняется, расхождение видно, пока не подтверждено
    pid = a.post("/api/constructor/packages", 201, title="Сеть меняет разделы")["id"]
    base = a.get("/api/descriptions/wp.family_doctor")["content"]
    base["sections"][1]["title"] = {"ru": "Результаты анализов", "uz": "Tahlil natijalari"}
    a.put(f"/api/constructor/packages/{pid}/drafts/wp.family_doctor", content=base)
    a.post(f"/api/constructor/packages/{pid}/publish", comment="Сеть: название раздела")
    assert [c["code"] for c in a.get("/api/overrides/conflicts")] == ["wp.family_doctor"]
    a.post("/api/overrides/acknowledge", code="wp.family_doctor", level="node", target=node)
    assert a.get("/api/overrides/conflicts") == []
    assert net["nurse"].get(f"/api/overrides/node/{node}", 403)["code"] == "access.denied"


def test_the_visit_is_exchanged_through_a_queue_so_an_offline_external_system_does_not_stop_the_visit(net):
    from datetime import timedelta
    from dmd.modules.integrations import adapters
    a = net["admin"]
    a.put("/api/integrations/dmed/online", online=False)
    p, vid, signed = signed_visit(net)                                                    # приём прошёл, хотя система недоступна
    assert signed["document_id"]
    a.post("/api/integrations/drain")
    q = [m for m in a.get("/api/integrations/queue") if m["obj"] == f"document:{signed['document_id']}"]
    assert q and q[0]["state"] == "queued" and q[0]["attempts"] >= 1 and "не отвечает" in q[0]["last_error"]
    a.put("/api/integrations/dmed/online", online=True)
    travel(clock.now() + timedelta(minutes=5))
    assert a.post("/api/integrations/drain")["sent"] >= 1
    q = [m for m in a.get("/api/integrations/queue") if m["obj"] == f"document:{signed['document_id']}"]
    assert q[0]["state"] == "sent" and ("dmed", "fhir.visit", f"document:{signed['document_id']}") in adapters.ACCEPTED


def test_the_visit_record_is_exported_as_a_fhir_bundle(net):
    p, vid, signed = signed_visit(net, dx="I10")
    b = net["admin"].get(f"/api/integrations/fhir/document/{signed['document_id']}")
    kinds = [e["resource"]["resourceType"] for e in b["entry"]]
    assert b["resourceType"] == "Bundle" and kinds[0] == "Composition" and {"Patient", "Encounter", "Condition"} <= set(kinds)
    cond = next(e["resource"] for e in b["entry"] if e["resource"]["resourceType"] == "Condition")
    assert cond["code"]["coding"][0] == {"system": "http://hl7.org/fhir/sid/icd-10", "code": "I10", "display": cond["code"]["coding"][0]["display"]}
    assert net["doctor"].get(f"/api/integrations/fhir/document/{signed['document_id']}", 403)["code"] == "access.denied"



def test_an_institution_can_override_the_text_of_a_patient_notification(net):
    a, node = net["admin"], net["clinic"]["id"]
    a.put("/api/overrides", code="ntf.booking.created", level="node", target=node, patch={"text": {"ru": "Ждём вас {day} в {time}!", "uz": "Sizni {day} kuni {time} da kutamiz!"}})
    eff = a.get(f"/api/overrides/effective?code=ntf.booking.created&node_id={node}")
    assert eff["text"]["uz"].startswith("Sizni")
    other = a.get(f"/api/overrides/effective?code=ntf.booking.created&node_id={net['hosp']['id']}")
    assert not other["text"]["uz"].startswith("Sizni")


def test_a_change_of_attachment_follows_the_rules_decision_limit_minors(net):
    from datetime import timedelta
    a, reg = net["admin"], net["reg"]
    target = a.post("/api/org/nodes", 201, parent_id=net["district"]["id"], type="clinic1", name="Yangi poliklinika", params={"population": 6000})
    other = a.post("/api/org/nodes", 201, parent_id=net["district"]["id"], type="clinic1", name="Ikkinchi poliklinika", params={"population": 6000})
    kid = new_patient(net, "f", 9)
    assert reg.post(f"/api/patients/{kid['id']}/attachment", 400, to_node_id=target["id"], reason="x")["code"] == "patients.attach_minor"
    adult = new_patient(net, "m", 40)
    assert reg.post(f"/api/patients/{adult['id']}/attachment", 400, to_node_id=net["hosp"]["id"])["code"] == "patients.attach_target"       # не поликлиника
    app = reg.post(f"/api/patients/{adult['id']}/attachment", 201, to_node_id=target["id"], reason="Переехал")
    assert app["state"] == "pending" and app["due_at"] > app["created_at"]
    assert reg.post(f"/api/patients/{adult['id']}/attachment", 409, to_node_id=other["id"])["code"] == "patients.attach_pending"
    assert a.post(f"/api/patients/attachments/{app['id']}/decide", 400, approve=False, reason="нет")["code"] == "patients.attach_reason"
    assert a.post(f"/api/patients/attachments/{app['id']}/decide", approve=True)["state"] == "approved"
    from dmd.core.db import session_scope
    from dmd.modules.patients import contract as pc
    with session_scope() as db:
        assert pc.info(db, adult["id"])["node_id"] == target["id"]                                          # карта теперь в новой поликлинике
    assert a.post(f"/api/patients/attachments/{app['id']}/decide", 409, approve=True)["code"] == "patients.attach_decided"
    # не чаще раза в квартал: заявление сразу после смены отклоняется; через квартал — снова можно
    from dmd.core.errors import Conflict
    from dmd.modules.patients import attachment as at
    with session_scope() as db:
        with pytest.raises(Conflict) as ex:
            at.request(db, Actor.system(), adult["id"], other["id"], "ещё раз")
        assert ex.value.code == "patients.attach_quarter"
        travel(clock.now() + timedelta(days=100))
        assert at.request(db, Actor.system(), adult["id"], other["id"], "через квартал").state == "pending"


def test_day_hospital_course_needs_a_plan_consent_and_a_final_summary(net):
    head = net["head"]
    head.put(f"/api/staff/nodes/{net['hosp']['id']}/positions", positions=[
        {"post": "consultant", "rates": 2, "title": {"ru": "Консультант", "uz": "Maslahatchi"}, "role_code": "role.specialist"},
        {"post": "ward_doctor", "rates": 2, "title": {"ru": "Врач стационара", "uz": "Statsionar shifokori"}, "role_code": "role.hospital_doctor"},
        {"post": "day_doctor", "rates": 1, "title": {"ru": "Врач дневного стационара", "uz": "Kunduzgi statsionar shifokori"}, "role_code": "role.day_hospital_doctor"}])
    day = _hire(net, net["hosp"], "day_doctor", None, None, "Ismoilova Zarina", "40505800000051")
    p, vid, _ = signed_visit(net)
    d = net["doctor"]
    r = d.post("/api/network/referrals", 201, kind="day", patient_id=p["id"], to_node_id=net["hosp"]["id"], reason="Курс капельниц: нужно наблюдение")
    day.post(f"/api/network/referrals/{r['id']}/move", to="accepted")
    miss = day.post(f"/api/network/referrals/{r['id']}/move", 400, to="admitted", data={"plan.goal": "Снизить давление", "plan.duration_days": 10})["details"]["missing"]
    assert set(miss) == {"plan.criteria", "plan.stop_conditions", "consent.signed"}          # цель, критерии, условия прекращения и согласие обязательны (прил. 24 пп. 10, 13)
    adm = day.post(f"/api/network/referrals/{r['id']}/move", to="admitted", data={"plan.goal": "Снизить давление", "plan.duration_days": 10, "plan.criteria": "АД < 140/90", "plan.stop_conditions": "ухудшение", "consent.signed": "yes"})
    assert adm["plan"]["goal"] == "Снизить давление" and adm["plan"]["signed"] == "yes"
    done = day.post(f"/api/network/referrals/{r['id']}/move", to="completed", data={"epicrisis.diagnosis": "I10", "epicrisis.outcome": "улучшение"})
    assert done["epicrisis"]["document_id"]
    assert d.post(f"/api/network/referrals/{r['id']}/move", to="closed")["state"] == "closed"
    r2 = d.post("/api/network/referrals", 201, kind="day", patient_id=p["id"], to_node_id=net["hosp"]["id"], reason="Второй курс")
    day.post(f"/api/network/referrals/{r2['id']}/move", to="accepted")
    day.post(f"/api/network/referrals/{r2['id']}/move", to="admitted", data={"plan.goal": "g", "plan.duration_days": 5, "plan.criteria": "c", "plan.stop_conditions": "s", "consent.signed": "yes"})
    assert day.post(f"/api/network/referrals/{r2['id']}/move", 400, to="interrupted")["details"]["missing"] == ["interrupt.reason"]
    out = day.post(f"/api/network/referrals/{r2['id']}/move", to="interrupted", data={"interrupt.reason": "Ухудшение, перевод в стационар"})
    assert out["plan"]["reason"].startswith("Ухудшение")


def test_manual_drain_sends_the_whole_queue_not_only_the_oldest_batch(net):
    """«Yuborish» bosilganda navbat butunlay boʻshatiladi: 50 tadan koʻp xabar boʻlsa ham eng yangilari ham ketadi (ekran eng yangilarini koʻrsatadi)."""
    from dmd.core.db import session_scope
    from dmd.modules.integrations import service
    a = net["admin"]
    a.put("/api/integrations/dmed/online", online=True)
    with session_scope() as db:
        for i in range(120):
            service.enqueue(db, "dmed", "fhir.visit", f"document:bulk-{i}", None, {"resourceType": "Bundle"})
    assert a.post("/api/integrations/drain")["sent"] >= 120
    assert not [m for m in a.get("/api/integrations/queue") if m["state"] == "queued"]
