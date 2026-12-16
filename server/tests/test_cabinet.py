"""Кабинет пациента (этап 3): вход вымышленного пациента, запись с заявкой, уведомления, результаты после просмотра врачом, рецепты."""
import hashlib
import hmac
import json
import sys
import urllib.parse
sys.path.insert(0, "tests/acceptance")
import pytest
from _acc import *  # noqa: F401,F403
from _acc import _clock_at_t0, clinic, fresh_db  # noqa: F401
from conftest import Api, T0, confirm_review

from dmd.modules.cabinet import telegram

pytestmark = pytest.mark.real_descriptions
BIRTH = "1985-03-02"


def _reg(c, pinfl, **over):
    api = Api()
    api.post("/api/m/register", 201, pinfl=pinfl, fam="Testov", ism="Bemor", sharif="Olimovich", birth=BIRTH, sex="m", phone="+998900000000", node_id=c["clinic"]["id"], **over)
    return api


def test_the_cabinet_is_off_until_the_administrator_turns_it_on(clinic):
    api = Api()
    assert api.get("/api/m/config") == {"enabled": False, "orgs": []}
    assert api.post("/api/m/register", 403, pinfl="90000000000001", fam="A", ism="B", birth=BIRTH, sex="m", node_id=clinic["clinic"]["id"])["code"] == "cabinet.off"


def test_only_a_fictional_pinfl_is_accepted_and_the_patient_gets_a_cabinet(clinic):
    clinic["admin"].put("/api/access/patient-cabinet", enabled=True)
    cfg = Api().get("/api/m/config")
    assert cfg["enabled"] and [o["name"] for o in cfg["orgs"]] == ["1-son oilaviy poliklinika"]
    api = Api()
    assert api.post("/api/m/register", 400, pinfl="12345678901234", fam="A", ism="B", birth=BIRTH, sex="m", node_id=clinic["clinic"]["id"])["code"] == "cabinet.bad_pinfl"
    api = _reg(clinic, "90000000000011")
    me = api.get("/api/m/me")
    assert me["patient"]["full_name"] == "Testov Bemor Olimovich" and me["pinfl"] == "90000000000011" and me["node"] == "1-son oilaviy poliklinika"
    assert Api().post("/api/m/register", 409, pinfl="90000000000011", fam="A", ism="B", birth=BIRTH, sex="m", node_id=clinic["clinic"]["id"])["code"] == "cabinet.exists"
    # он — обычный пациент поликлиники: регистратура видит его в поиске
    assert any(x["full_name"].startswith("Testov") for x in clinic["reg"].get("/api/patients?q=Testov")["items"])


def test_login_needs_the_pinfl_and_the_birth_date(clinic):
    _reg(clinic, "90000000000021")
    assert Api().post("/api/m/login", 401, pinfl="90000000000021", birth="1990-01-01")["code"] == "cabinet.bad_credentials"
    api = Api()
    api.post("/api/m/login", pinfl="90000000000021", birth=BIRTH)
    assert api.get("/api/m/me")["pinfl"] == "90000000000021"


def test_booking_with_the_application_and_the_notices(clinic):
    api = _reg(clinic, "90000000000031")
    slots = api.get(f"/api/m/slots?date={T0.date().isoformat()}")
    assert slots and all("time" in s for s in slots)
    t = next(s["time"] for s in slots if s["free"])
    b = api.post("/api/m/bookings", 201, date=T0.date().isoformat(), time=t, application={"problem": "Boshim ogʻriyapti", "flags": {"chest": "yes"}})
    assert b["state"] == "waiting" and b["urgent"] is True and b["source"] == "online"
    assert api.post("/api/m/bookings", 400, date=T0.date().isoformat(), time=t, application={"problem": ""})["code"] in ("bookings.problem_required", "bookings.already")
    assert [x["id"] for x in api.get("/api/m/bookings")] == [b["id"]]
    assert any("yozildingiz" in n["text"]["uz"] for n in api.get("/api/m/notices"))
    assert api.get("/api/m/me")["unread"] >= 1
    api.post("/api/m/notices/read")
    assert api.get("/api/m/me")["unread"] == 0
    # регистратура видит онлайн-запись; пациент отменяет — приходит уведомление
    assert b["id"] in {x["id"] for x in clinic["reg"].get("/api/bookings")}
    assert api.post(f"/api/m/bookings/{b['id']}/cancel")["state"] == "cancelled"
    assert any("bekor" in n["text"]["uz"] for n in api.get("/api/m/notices"))
    other = _reg(clinic, "90000000000032")
    assert other.post(f"/api/m/bookings/{b['id']}/cancel", 403)["code"] == "bookings.not_yours"


def test_the_card_movements_the_result_after_the_review_and_the_prescription(clinic):
    api = _reg(clinic, "90000000000041")
    t = next(s["time"] for s in api.get(f"/api/m/slots?date={T0.date().isoformat()}") if s["free"])
    b = api.post("/api/m/bookings", 201, date=T0.date().isoformat(), time=t, application={"problem": "Qon bosimi"})
    v = clinic["nurse"].post(f"/api/bookings/{b['id']}/start", 201)
    nurse_fill(clinic, v["id"])
    clinic["nurse"].post(f"/api/visits/{v['id']}/move", to="doctor")
    h = clinic["doctor"].get(f"/api/visits/{v['id']}/history")
    if not h["can_open"]:
        clinic["doctor"].post(f"/api/visits/{v['id']}/history/seen")
    doctor_fill(clinic, v["id"])
    clinic["doctor"].post(f"/api/visits/{v['id']}/dx", 201, code="I10")
    clinic["doctor"].put(f"/api/visits/{v['id']}/orders", items=[{"kind": "lab", "code": "oak"}])
    clinic["doctor"].put(f"/api/visits/{v['id']}/rx", items=[{"code": "enal", "dose": "10 mg", "freq": 2, "days": 30}])
    confirm_review(clinic["doctor"], v['id'])
    clinic["doctor"].post(f"/api/visits/{v['id']}/sign")
    texts = " | ".join(n["text"]["uz"] for n in api.get("/api/m/notices"))
    assert "hamshira" in texts and "shifokor" in texts and "Qabul tugadi" in texts
    assert "Laboratoriyaga yoʻllanma: Umumiy qon tahlili" in texts and "Tayyorgarlik: Ertalab nahorga" in texts      # что, где и как подготовиться
    assert api.get("/api/m/results") == []                                                                  # результата ещё нет
    assert [r["state"] for r in api.get("/api/m/prescriptions")] == ["issued"]                              # рецепт ждёт отпуска
    o = next(x for x in clinic["lab"].get("/api/lab/worklist") if x["visit_id"] == v["id"])
    clinic["lab"].put(f"/api/lab/orders/{o['id']}/results", values={"cbc": {"hb": 140}})
    clinic["lab"].post(f"/api/lab/orders/{o['id']}/confirm")
    assert api.get("/api/m/results") == []                                                                  # подтверждено лабораторией, но врач не просмотрел
    clinic["doctor"].post(f"/api/orders/{o['id']}/review")
    res = api.get("/api/m/results")
    assert [r["code"] for r in res] == ["oak"] and any("Natija tayyor" in n["text"]["uz"] for n in api.get("/api/m/notices"))


def test_a_patient_sees_only_the_cabinet_and_the_staff_only_the_staff_side(clinic):
    api = _reg(clinic, "90000000000051")
    assert api.get("/api/lab/worklist", 403)["code"] == "access.denied"
    assert api.get("/api/visits/queue", 403)["code"] == "access.denied"
    assert clinic["nurse"].get("/api/m/me", 403)["code"] == "cabinet.not_patient"


def test_telegram_signature_is_checked_with_the_token_of_the_bot():
    token = "123456:TEST-TOKEN"
    user = json.dumps({"id": 777, "first_name": "Test"})
    pairs = {"auth_date": "1700000000", "query_id": "AAH", "user": user}
    check = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    good = urllib.parse.urlencode({**pairs, "hash": hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()})
    assert telegram.verify_init_data(good, token)["user"]["id"] == 777
    assert telegram.verify_init_data(good, "123456:OTHER") is None
    assert telegram.verify_init_data(good.replace("AAH", "BBH"), token) is None


def _init_data(token, user_id):
    pairs = {"auth_date": "1700000000", "query_id": "AAH", "user": json.dumps({"id": user_id, "first_name": "Test"})}
    check = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    return urllib.parse.urlencode({**pairs, "hash": hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()})


def test_the_cabinet_opened_from_the_bot_logs_in_without_pinfl_once_the_chat_is_tied(clinic, monkeypatch):
    """Как в прототипе DMED: бот открывает кабинет (WebApp); первый раз — вход по ПИНФЛ и привязка чата, дальше — сразу кабинет."""
    token = "123456:TEST-TOKEN"
    monkeypatch.setattr(telegram, "token", lambda: token)
    clinic["admin"].put("/api/access/patient-cabinet", enabled=True)
    first = _reg(clinic, "90000000000061")
    assert Api().post("/api/m/tg-login", 401, init_data=_init_data(token, 555))["code"] == "cabinet.tg_not_linked"
    first.post("/api/m/telegram", init_data=_init_data(token, 555))
    assert first.get("/api/m/me")["telegram"] is True
    again = Api()
    again.post("/api/m/tg-login", init_data=_init_data(token, 555))
    assert again.get("/api/m/me")["pinfl"] == "90000000000061"
    assert Api().post("/api/m/tg-login", 401, init_data=_init_data("123456:OTHER", 555))["code"] == "cabinet.tg_bad_signature"
    second = _reg(clinic, "90000000000062")
    second.post("/api/m/telegram", init_data=_init_data(token, 555))          # тот же чат — к другому кабинету: первый отвязан
    assert first.get("/api/m/me")["telegram"] is False and second.get("/api/m/me")["telegram"] is True
