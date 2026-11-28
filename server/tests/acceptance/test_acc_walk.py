"""Эталонный сценарий Прототипа `dmed/tests/walk.js`: весь визит через все роли.

Строки реестра (ТЗ, Приложение Б): 2, 3, 15, 16, 18, 25, 29, 35. Проверки 19–38 относятся к строкам 39–43 (лаборатория,
УЗИ, специалист, просмотр результатов) и здесь не переносятся.
"""
import pytest
from _acc import *  # noqa: F401,F403
from _acc import _clock_at_t0, clinic, fresh_db  # noqa: F401

pytestmark = pytest.mark.real_descriptions

SCREEN_ONLY = [
    ("walk.07", 2, "состояние экрана Прототипа (S.pid, S.role): открыт пациент"),
    ("walk.13", 16, "визит в окне поверх истории — механика окна"),
    ("walk.15", 29, "свёрнутое дерево групп и значок 💡 у группы — отрисовка; причина предложения проверена в care.71"),
]
OUT_OF_SCOPE = [
    ("walk.18", "кабинет пациента — строки 51–52"),
    *[(f"walk.{n}", "лаборатория, УЗИ, специалист, просмотр результатов — строки 39–43") for n in range(19, 39)],
    ("walk.39", "служебная: нет ошибок страницы"),
]


@missing(F_ONLINE)
def test_walk_01_patient_books_without_the_registry(clinic):
    """walk.01 · строка 2 · PASS «patient: booked, «регистратура не нужна»»."""
    p = new_patient(clinic)
    b = online_booking(clinic, p, "10:30")
    assert b["time"] == "10:30" and b["via_registry"] is False


@missing(F_ONLINE)
def test_walk_02_registry_sees_the_online_booking(clinic):
    """walk.02 · строка 2 · PASS «registry: sees the online booking (the time is taken)»."""
    p = new_patient(clinic)
    online_booking(clinic, p, "10:30")
    mine = [b for b in clinic["reg"].get("/api/bookings") if b["patient"]["id"] == p["id"]]
    assert [(b["time"], b["source"]) for b in mine] == [("10:30", "online")]


@missing(F_ONLINE)
def test_walk_03_online_booking_is_not_sent_through_the_registry(clinic):
    """walk.03 · строка 2 · PASS «registry: the online booking is NOT sent through the registry (no «open»)»."""
    p = new_patient(clinic)
    b = online_booking(clinic, p, "10:30")
    assert clinic["reg"].post(f"/api/bookings/{b['id']}/send", 403)["code"] == "bookings.online_not_via_registry"


@missing(F_ONLINE)
def test_walk_04_doctor_sees_the_online_booking_in_his_queue(clinic):
    """walk.04 · строка 2 · PASS «doctor: sees the online booking in his queue»."""
    p = new_patient(clinic)
    online_booking(clinic, p, "10:30")
    assert p["id"] in {x["patient"]["id"] for x in clinic["doctor"].get("/api/visits/queue") if x.get("booked") == "online"}


@missing(F_ONLINE)
def test_walk_05_online_booking_is_in_the_nurses_queue(clinic):
    """walk.05 · строка 2 · PASS «nurse: the online booking is in her queue»."""
    p = new_patient(clinic)
    online_booking(clinic, p, "10:30")
    assert p["id"] in {x["patient"]["id"] for x in clinic["nurse"].get("/api/visits/queue") if x.get("booked") == "online"}


@missing(F_ONLINE)
def test_walk_06_nurse_opening_an_online_booking_starts_the_visit(clinic):
    """walk.06 · строка 2 · PASS «nurse: opening an online booking starts the visit (no registry)»."""
    p = new_patient(clinic)
    b = online_booking(clinic, p, "10:30")
    v = clinic["nurse"].post(f"/api/bookings/{b['id']}/start", 201)
    assert v["stage"] == "nurse" and v["patient"]["id"] == p["id"]


def test_walk_08_all_nurse_steps_done_the_route_is_offered(clinic):
    """walk.08 · строка 15 · PASS «nurse: all steps done, the route is offered».

    В Платформе «маршрут предложен» — это переход из маршрута визита: карточка заполнена, ничего не осталось, переход к врачу открыт.
    """
    p = new_patient(clinic)
    vid = booked(clinic, p)
    before = clinic["nurse"].get(f"/api/visits/{vid}/card")
    assert before["todo"] and clinic["nurse"].post(f"/api/visits/{vid}/move", 400, to="doctor")["code"] == "visits.not_ready"
    nurse_fill(clinic, vid)
    card = clinic["nurse"].get(f"/api/visits/{vid}/card")
    assert card["todo"] == [] and all(s["complete"] for s in card["steps"])
    assert card["next"] == [{"to": "doctor", "require": ["card.complete"]}]


def test_walk_09_nurse_to_family_doctor_the_stage_changed(clinic):
    """walk.09 · строка 15 · PASS «nurse → family doctor: the stage changed»."""
    p = new_patient(clinic)
    vid = booked(clinic, p)
    nurse_fill(clinic, vid)
    assert clinic["nurse"].post(f"/api/visits/{vid}/move", to="doctor") == {"stage": "doctor", "urgent": False, "branched": False}
    assert clinic["nurse"].get(f"/api/visits/{vid}")["stage"] == "doctor"
    assert vid not in {x["id"] for x in clinic["nurse"].get("/api/visits/queue")}


def test_walk_10_patient_is_told_to_wait_for_the_doctor(clinic):
    """walk.10 · строка 15 · PASS «patient: «ожидайте приём врача»».

    Кабинета пациента в Платформе нет (строки 51–52); на сервере переносится то, что его питает: переход к врачу
    объявляет уведомление пациенту «ожидайте врача».
    """
    p, vid = to_doctor(clinic)
    ev = [e for e in clinic["admin"].get(f"/api/audit?type=visits.stage_changed&obj=visit:{vid}") if e["payload"]["to"] == "doctor"]
    assert len(ev) == 1 and ev[0]["payload"]["notify"] == ["patient.waiting_doctor"]


def test_walk_11_doctor_the_patient_is_in_the_queue(clinic):
    """walk.11 · строка 15 · PASS «doctor: the patient is in the queue»."""
    p, vid = to_doctor(clinic, purpose="Qorin ogʻrigʻi")
    mine = [x for x in clinic["doctor"].get("/api/visits/queue") if x["id"] == vid]
    assert [(x["stage"], x["patient"]["full_name"], x["purpose"]) for x in mine] == [("doctor", p["full_name"], "Qorin ogʻrigʻi")]


def test_walk_12_history_of_the_cards_comes_first(clinic):
    """walk.12 · строка 16 · PASS «doctor: the history of the cards comes first, with a summary beside every card; the visit window is not open yet»."""
    doctor = clinic["doctor"]
    p, first, _ = signed_visit(clinic, dx="K80.2", orders=[("lab", "oak")], purpose="birinchi tashrif")
    vid = booked(clinic, p, "ikkinchi tashrif")
    nurse_fill(clinic, vid)
    clinic["nurse"].post(f"/api/visits/{vid}/move", to="doctor")
    # Визит ещё не открыт: карточка не выдаётся, пока история не просмотрена.
    assert doctor.get(f"/api/visits/{vid}/card", 409)["code"] == "visits.history_required"
    h = doctor.get(f"/api/visits/{vid}/history")
    assert h["required"] and not h["seen"] and not h["can_open"] and len(h["items"]) == 1
    # У каждой карты — то, из чего строится сводка: кто смотрел, диагноз, назначения.
    it = h["items"][0]
    assert it["content"]["visit"]["purpose"] == "birinchi tashrif" and it["signature"]["signer_name"] == "Aliyev Bobur"
    assert [d["code"] for d in it["content"]["dx"]] == ["K80.2"] and [o["code"] for o in it["content"]["orders"]] == ["oak"]
    assert doctor.post(f"/api/visits/{vid}/history/seen")["can_open"]
    assert doctor.get(f"/api/visits/{vid}/card")["visit"]["id"] == vid


@diverges("порядок карточки врача: строка 18 и Прототип — тревожные признаки → жалобы → анамнез заболевания → анамнез жизни → эпиданамнез → "
          "измерения → скрининг → объективный статус; в card.doctor измерения и скрининг (блок медсестры) стоят ДО жалоб")
def test_walk_14_examination_goes_in_the_order_of_the_rules(clinic):
    """walk.14 · строка 18 · PASS «doctor: the examination goes in the order of the rules: red flags → complaints → anamnesis → life anamnesis → epidemiological anamnesis → measurements → screening and risk group → status: tri,compl,am,av,epi,vit,scr,obj»."""
    p, vid = to_doctor(clinic)
    pos = doctor_order(clinic["doctor"].get(f"/api/visits/{vid}/card"))
    seq = [pos[k] for k in ("form.nurse.triage", "complaints", "morbi", "vitae", "epid", "form.nurse.vitals", "screening", "objective")]
    assert seq == sorted(seq) and len(set(seq)) == len(seq), seq


def test_walk_16_plan_has_a_lab_test_an_ultrasound_and_a_specialist(clinic):
    """walk.16 · строка 29 · PASS «doctor: the plan has a laboratory test, an ultrasound and a specialist»."""
    p, vid = to_doctor(clinic)
    saved = clinic["doctor"].put(f"/api/visits/{vid}/orders", items=[{"kind": "lab", "code": "oak"}, {"kind": "fd", "code": "usabd"}, {"kind": "referral", "code": "gast"}])
    assert {(o["kind"], o["code"], o["title"]["ru"]) for o in saved} == {
        ("lab", "oak", "Общий анализ крови"), ("fd", "usabd", "УЗИ органов брюшной полости"), ("referral", "gast", "Гастроэнтеролог")}
    assert {(o["kind"], o["code"]) for o in clinic["doctor"].get(f"/api/visits/{vid}/card")["orders"]} == {("lab", "oak"), ("fd", "usabd"), ("referral", "gast")}


def test_walk_17_doctor_signs_the_orders_keep_their_destination(clinic):
    """walk.17 · строка 35 · PASS «doctor signs: the orders go to the laboratory, to functional diagnostics (with the context) and to the specialist: oak:lab,usabd:fd:ctx,gast:spec».

    Очередей лаборатории, ФД и специалиста в Платформе ещё нет (строки 39–42). Здесь — то, что относится к подписи: визит закрыт,
    в подписанной записи каждое назначение стоит со своим видом (лаборатория / функциональная диагностика / специалист).
    """
    p, vid, done = signed_visit(clinic, dx="K80.2", orders=[("lab", "oak"), ("fd", "usabd"), ("referral", "gast")], purpose="Qorin ogʻrigʻi")
    assert done["stage"] == "done" and len(done["sha256"]) == 64 and done["signature"]["signer_name"] == "Aliyev Bobur"
    rec = record(clinic, p)
    assert {(o["code"], o["kind"]) for o in rec["orders"]} == {("oak", "lab"), ("usabd", "fd"), ("gast", "referral")}
    assert [d["code"] for d in rec["dx"]] == ["K80.2"] and rec["visit"]["purpose"] == "Qorin ogʻrigʻi"
