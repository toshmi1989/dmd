"""Демонстрационные данные: структура, роли, пациенты, очередь, история — на боевом каталоге описаний."""
import pytest
from conftest import Api

from dmd.core.config import settings

pytestmark = pytest.mark.real_descriptions


def test_demo_data_gives_roles_by_place_a_queue_and_a_history(admin):
    out = admin.post("/api/demo/load")
    assert out["districts"] == ["Shimoliy tuman", "Janubiy tuman"] and out["patients"] == 14 and out["visits_signed"] == 9 and out["visits_open"] == 7
    assert out["test_login_enabled_now"] is True and admin.get("/api/access")["test_login"] is True
    assert admin.post("/api/demo/load")["topped_up"] == []                           # повторно не загружается: дозаполняет — а добавлять нечего

    items = Api().get("/api/auth/test-roles")["items"]
    places = {}
    for i in items:
        places.setdefault(" › ".join(p["name"] for p in i["path"]), set()).add(i["role_code"])
    assert places["Sinov viloyati › Shimoliy tuman › 1-son oilaviy poliklinika"] >= {"role.family_doctor", "role.nurse", "role.registry", "role.lab", "role.patronage_nurse",
                                                                                      "role.clinic_head", "role.head_nurse", "role.specialist", "role.fd_doctor", "role.us_doctor", "role.radiologist", "role.inst_admin"}
    assert places["Sinov viloyati › Shimoliy tuman"] == {"role.dept_head", "role.hr", "role.courier"} and places["Sinov viloyati › Janubiy tuman"] == {"role.dept_head", "role.hr"}
    assert places["Sinov viloyati › Shimoliy tuman › Markaziy shifoxona"] == {"role.lab", "role.lab_head", "role.specialist", "role.hospital_doctor", "role.day_hospital_doctor"}
    assert {"role.methodist", "role.auditor"} <= places["(butun platforma)"] if "(butun platforma)" in places else True
    assert not any(i["role_code"] == "role.platform_admin" for i in items)

    def enter(role, place):
        it = next(i for i in items if i["role_code"] == role and i["path"] and i["path"][-1]["name"] == place)
        api = Api()
        api.post("/api/auth/test-login", account_id=it["account_id"])
        return api

    nurse, doctor, reg = enter("role.nurse", "1-son oilaviy poliklinika"), enter("role.family_doctor", "1-son oilaviy poliklinika"), enter("role.registry", "1-son oilaviy poliklinika")
    first = lambda queue, booked: sorted(x["patient"]["full_name"].split()[0] for x in queue if bool(x.get("booked")) == booked)
    assert first(nurse.get("/api/visits/queue"), False) == ["Nazarova", "Tosheva", "Yusupov"]
    q = [x for x in doctor.get("/api/visits/queue") if not x.get("booked")]
    assert sorted(x["patient"]["full_name"].split()[0] for x in q) == ["Karimova", "Rahimov"] and q[0]["stage"] == "doctor"
    # Онлайн-записи на сегодня — если в этот час остались свободные времена: видят и медсестра, и врач.
    assert set(first(nurse.get("/api/visits/queue"), True)) <= {"Mirzayev", "Normatov"} and first(nurse.get("/api/visits/queue"), True) == first(doctor.get("/api/visits/queue"), True)
    # История Karimova: шесть подписанных карт, от старой к новой; три последние целиком (ТЗ 7.1 А).
    karimova = next(x for x in q if x["patient"]["full_name"].startswith("Karimova"))
    h = doctor.get(f"/api/visits/{karimova['id']}/history")
    assert len(h["items"]) == 6 and [i["full"] for i in h["items"]] == [False, False, False, True, True, True] and h["required"] and not h["seen"]
    assert [i["signed_at"][:7] for i in h["items"]] == ["2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10"]
    doctor.get(f"/api/visits/{karimova['id']}/card", 409)                              # пока история не просмотрена — карта закрыта
    assert reg.get(f"/api/patients/{karimova['patient']['id']}")["allergies"] == ["Penitsillin"]


def test_demo_login_is_off_for_other_roles_until_enabled(admin):
    """Загрузка включает вход по ролям; администратор в списке не появляется ни при каких условиях."""
    admin.post("/api/demo/load")
    admin.put("/api/access/test-login", enabled=False)
    Api().get("/api/auth/test-roles", 404)
    assert Api().get("/api/auth/mode") == {"test_login": False}
    assert not settings.test_login



def test_demo_loaded_by_an_older_version_is_topped_up(admin, monkeypatch):
    """Песочница с намуна-данными прежней версии: кнопка дозаполняет новых сотрудников (рентгенолог, врач ФД), остальное не трогает."""
    from dmd import demo
    admin.post("/api/demo/load")
    before = Api().get("/api/auth/test-roles")["items"]
    monkeypatch.setitem(demo.STAFFING, "clinic5", {**demo.STAFFING["clinic5"], "ecg_nurse": 1})
    out = admin.post("/api/demo/load")
    assert len(out["topped_up"]) == 1 and out["topped_up"][0].startswith("5-son oilaviy poliklinika")
    after = Api().get("/api/auth/test-roles")["items"]
    assert len(after) == len(before) + 1 and {i["role_code"] for i in after} - {i["role_code"] for i in before} <= {"role.fd_doctor"}
    # Новое оборудование у учреждения (рентген) — появляется ставка рентгенолога, и её занимают.
    plans = [(d, [(k, t, n, ({**p, "equipment": {**p.get("equipment", {}), "xray": 1}} if k == "clinic5" else p)) for k, t, n, p in inst]) for d, inst in demo.PLANS]
    monkeypatch.setattr(demo, "PLANS", plans)
    monkeypatch.setitem(demo.STAFFING, "clinic5", {**demo.STAFFING["clinic5"], "radiologist": 1})
    out = admin.post("/api/demo/load")
    assert len(out["topped_up"]) == 1 and "Rentgenolog" in out["topped_up"][0]
    assert "role.radiologist" in {i["role_code"] for i in Api().get("/api/auth/test-roles")["items"]}


def test_demo_queue_moves_cards_between_roles_lights_the_waiting_role_and_resets(admin):
    """Демо-очередь: в регистратуре каждого учреждения ждут пять пациентов; направленный — «мигает» у следующей роли; «Сбросить» возвращает всё."""
    out = admin.post("/api/demo/load")
    assert out["queue"]["clinics"] >= 3 and out["queue"]["patients"] == 5 * out["queue"]["clinics"]
    items = Api().get("/api/auth/test-roles")["items"]
    grant = lambda role, place: next(i for i in items if i["role_code"] == role and i["path"] and i["path"][-1]["name"] == place)
    reg_g, nurse_g = grant("role.registry", "3-son oilaviy poliklinika"), grant("role.nurse", "3-son oilaviy poliklinika")
    w = Api().get("/api/demo/waiting")["items"]
    assert w[reg_g["grant_id"]] == 5 and w[nurse_g["grant_id"]] == 2 and w[grant("role.registry", "5-son oilaviy poliklinika")["grant_id"]] == 5

    reg = Api()
    reg.post("/api/auth/test-login", account_id=reg_g["account_id"])
    day = reg.get("/api/bookings/day")["items"]
    assert len([b for b in day if b["can_send"]]) == 5 and all(b["patient"]["full_name"] for b in day)
    reg.post(f"/api/bookings/{day[0]['id']}/send", 201)
    w = Api().get("/api/demo/waiting")["items"]
    assert w[reg_g["grant_id"]] == 4 and w[nurse_g["grant_id"]] == 3

    r = Api().post("/api/demo/reset")
    assert r["removed"] == 1 and r["patients"] == 0 and r["queued"] == 5 * out["queue"]["clinics"]     # открытый визит снят, пациенты те же — с историей
    w = Api().get("/api/demo/waiting")["items"]
    assert w[reg_g["grant_id"]] == 5 and w[nurse_g["grant_id"]] == 2

    admin.put("/api/access/test-login", enabled=False)
    Api().post("/api/demo/reset", 404)
    Api().get("/api/demo/waiting", 404)


def test_demo_reset_keeps_signed_cards_because_signed_documents_are_immutable(admin):
    """Подписанный документ не удаляется даже в песочнице: подписанная в демо карта остаётся в истории пациента, пациент снова ждёт в регистратуре."""
    from sqlalchemy import func, select

    from dmd import demo
    from dmd.core.db import SessionLocal
    from dmd.core.events import Actor
    from dmd.modules.patients.models import Patient
    from dmd.modules.visits.models import Booking, Visit
    admin.post("/api/demo/load")
    items = Api().get("/api/auth/test-roles")["items"]
    acc = lambda role: next(i["account_id"] for i in items if i["role_code"] == role and i["path"] and i["path"][-1]["name"] == "3-son oilaviy poliklinika")
    node3 = next(i["path"][-1]["id"] for i in items if i["path"] and i["path"][-1]["name"] == "3-son oilaviy poliklinika")
    signed = lambda db, pid: db.scalar(select(func.count()).select_from(Visit).where(Visit.patient_id == pid, Visit.document_id.is_not(None)))
    with SessionLocal() as db:
        p = db.scalars(select(Patient).where(Patient.pinfl.like("8%"), Patient.sex == "f", Patient.pregnant.is_(False), Patient.node_id == node3)).first()
        before = signed(db, p.id)
        assert before == 2 and p.doctor_id == acc("role.family_doctor")                   # история при посеве: два подписанных визита (хроническая), прикреплена к врачу
        demo._walk(db, {"reg": Actor(acc("role.registry"), None), "nurse": Actor(acc("role.nurse"), None), "doctor": Actor(acc("role.family_doctor"), None)},
                   p.id, None, purpose="Demo", dx="I10", age=58, sex="f")
        pid, pinfl = p.id, p.pinfl
        db.commit()
    out = Api().post("/api/demo/reset")
    assert out["patients"] == 0
    with SessionLocal() as db:
        kept = db.get(Patient, pid)
        assert kept.pinfl == pinfl and signed(db, pid) == before + 1
        assert db.scalar(select(Booking.id).where(Booking.patient_id == pid, Booking.state == "waiting")) is not None
