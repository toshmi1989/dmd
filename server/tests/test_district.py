"""«Mening uchastkam»: контингент семейного врача и семейной медсестры, показатели прил. 12, сегменты-списки; прикрепление к участку."""
import pytest
from conftest import Api

pytestmark = pytest.mark.real_descriptions


def _enter(items, role, place="1-son oilaviy poliklinika", nth=0):
    it = [i for i in items if i["role_code"] == role and i["path"] and i["path"][-1]["name"] == place][nth]
    api = Api()
    api.post("/api/auth/test-login", account_id=it["account_id"])
    return api, it


def test_district_shows_my_panel_with_kpis_and_lists_and_the_head_attaches_patients(admin):
    out = admin.post("/api/demo/load")
    assert out["district"]["panel_patients"] >= 40 and out["district"]["visits_signed"] >= 60
    items = Api().get("/api/auth/test-roles")["items"]
    doctors = [_enter(items, "role.family_doctor", nth=i)[0] for i in range(2)]
    boards = [d.get("/api/care/district?who=doctor") for d in doctors]
    big = max(boards, key=lambda b: b["total"])
    assert big["total"] == 35 and min(b["total"] for b in boards) == 20          # 20 жителей участка; у первой бригады ещё 10 прежних намуна-пациентов и 5 из очереди регистратуры
    seg = {s["id"]: s for s in big["segments"]}
    assert all(seg[k]["count"] >= 1 for k in ("inf", "pg_late", "pg_edd", "d_over", "d_gap", "inf_nov", "novisit", "vac_refused", "vac_review", "ev_week", "rg4", "rg0"))
    assert seg["all"]["count"] == big["total"] and {m["id"] for m in seg["kids"]["members"]} <= {m["id"] for m in seg["all"]["members"]}
    assert "haftada hisobga olingan" in seg["pg_late"]["members"][0]["why"]
    kpi = {k["code"]: k for k in big["kpis"]}
    assert kpi["pregnancy12"]["of"] >= 3 and kpi["pregnancy12"]["state"] == "bad"              # одна из трёх поставлена после 12 недель — ниже 89 %
    assert kpi["vaccination"]["state"] == "no_calendar" and kpi["vaccination"]["pct"] is None   # календарь прививок не получен — охват не придумывается
    assert kpi["screening"]["low"] == "zero" and kpi["pregnancy12"]["low"] == "penalty"
    assert len(big["weeks"]) == 4

    # У каждого прикреплённого есть история: подписанный визит
    assert all(m["last"] for m in seg["all"]["members"] if m["age_months"] >= 1)

    # Медсестра видит свой участок — те же люди, показатели в её порядке (патронаж первым)
    nurse, _ = _enter(items, "role.patronage_nurse")
    nb = nurse.get("/api/care/district?who=nurse")
    assert nb["total"] in (20, 35) and nb["kpis"][0]["code"] == "patronage"
    nurse.get("/api/care/district?who=boss", 400)

    # Прикрепление: заведующий перекрепляет пациента к другому врачу; медсестра на месте врача — отказ
    head, _ = _enter(items, "role.clinic_head")
    pid = seg["novisit"]["members"][0]["id"]
    opts = head.get(f"/api/patients/{pid}/panel")
    assert len(opts["doctor_id"]) == 2 and len(opts["nurse_id"]) == 2
    head.put(f"/api/patients/{pid}/panel", 400, doctor_id=opts["nurse_id"][0]["account_id"], nurse_id=None)
    cur = opts["current"]["doctor_id"]
    new = next(o["account_id"] for o in opts["doctor_id"] if o["account_id"] != cur)
    head.put(f"/api/patients/{pid}/panel", doctor_id=new, nurse_id=opts["nurse_id"][1]["account_id"])
    after = sorted(d.get("/api/care/district?who=doctor")["total"] for d in doctors)
    assert after == [21, 34]
