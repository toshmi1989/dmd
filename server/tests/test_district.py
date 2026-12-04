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
    assert kpi["vaccination"]["state"] == "draft" and kpi["vaccination"]["pct"] is None          # календарь — черновик из вторичного источника: план есть, охвата нет
    assert seg["vac_over"]["count"] >= 1 and any("Penta-3" in m["why"] for m in seg["vac_over"]["members"])   # пропущенные дозы у 7-месячной видны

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


def test_vaccine_plan_by_age_marks_done_refused_overdue_and_upcoming():
    """План прививок строится по возрасту из календаря; запись о проведённой дозе закрывает её, отказ виден отказом, без записи — «срок прошёл»."""
    from datetime import date
    from types import SimpleNamespace as R

    from dmd.modules.care.service import vaccine_plan
    cal = {"items": [{"code": "dtp", "title": {}, "doses": [{"no": 1, "label": "Penta-1", "months": 2}, {"no": 2, "label": "Penta-2", "months": 3}, {"no": 4, "label": "AKDS-4", "months": 16}]},
                     {"code": "mmr", "title": {}, "doses": [{"no": 1, "label": "KPK-1", "months": 12}]},
                     {"code": "hpv", "title": {}, "doses": [{"no": 1, "label": "VPCH", "years": 9, "sex": "f"}]}]}
    recs = [R(vaccine="dtp", dose_no=1, state="done", given_on=date(2026, 1, 5), review_on=None), R(vaccine="mmr", dose_no=1, state="refused", given_on=None, review_on=None)]
    plan = {x["label"]: x for x in vaccine_plan({"birth_date": "2025-11-01", "sex": "m"}, recs, cal, date(2026, 11, 20))}
    assert plan["Penta-1"]["state"] == "done" and plan["Penta-2"]["state"] == "overdue" and plan["KPK-1"]["state"] == "refused"
    assert plan["AKDS-4"]["state"] == "planned" and plan["AKDS-4"]["due"] == "2027-03-01" and "VPCH" not in plan       # ВПЧ — только девочкам
    soon = vaccine_plan({"birth_date": "2025-11-01", "sex": "m"}, recs, cal, date(2026, 10, 15))
    assert next(x for x in soon if x["label"] == "KPK-1")["state"] == "refused"
