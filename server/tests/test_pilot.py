"""Этап 5: пилот — замечания, еженедельный опрос, замер переноса, отчёт по критериям успеха (ТЗ 14.2)."""
import sys
sys.path.insert(0, "tests/acceptance")
import pytest
from _acc import *  # noqa: F401,F403
from _acc import _clock_at_t0, clinic, fresh_db  # noqa: F401

pytestmark = pytest.mark.real_descriptions


def test_a_worker_leaves_a_remark_and_the_manager_closes_it_only_with_a_resolution(clinic):
    n = clinic["nurse"]
    assert n.get("/api/pilot/me")["survey_due"] is True
    r = n.post("/api/pilot/remarks", 201, kind="bug", severity="minor", text="Кнопка «Сохранить» не видна", where="Доврачебный осмотр")
    assert r["status"] == "new" and r["severity"] == "minor"
    assert n.post("/api/pilot/remarks", 400, kind="bug", severity="minor", text="  ", where="")["code"] == "pilot.text_required"
    lost = n.post("/api/pilot/remarks", 201, kind="bug", severity="minor", text="Ввёл давление, после обновления пропало", data_loss=True)
    assert lost["severity"] == "critical"                                  # потеря данных всегда критична
    assert n.get("/api/pilot/remarks", 403)                                # читать журнал замечаний может только руководитель пилота
    a = clinic["admin"]
    assert {x["id"] for x in a.get("/api/pilot/remarks")} >= {r["id"], lost["id"]}
    assert a.put(f"/api/pilot/remarks/{r['id']}", 400, status="closed", resolution=" ")["code"] == "pilot.resolution_required"
    assert a.put(f"/api/pilot/remarks/{r['id']}", status="closed", resolution="Исправлено в сборке")["status"] == "closed"


def test_the_survey_is_answered_once_a_week_and_the_transfer_is_measured(clinic):
    d = clinic["doctor"]
    d.post("/api/pilot/survey", 201, score=4, comment="Удобнее прежнего")
    assert d.get("/api/pilot/me")["survey_due"] is False
    assert d.post("/api/pilot/survey", 400, score=5)["code"] == "pilot.survey_done"
    assert clinic["nurse"].post("/api/pilot/survey", 400, score=9)["code"] == "pilot.bad_score"
    d.post("/api/pilot/transfer", 201, visit_id="v-1", seconds=42)
    assert d.post("/api/pilot/transfer", 400, visit_id="v-1", seconds=-5)["code"] == "pilot.bad_seconds"


def test_the_report_judges_the_success_criteria_and_says_when_there_is_no_data(clinic):
    a = clinic["admin"]
    a.put("/api/pilot/config", node_id=clinic["clinic"]["id"], started_on="2026-11-28", baseline_nurse_min=10, baseline_doctor_min=15, transfer_limit_s=60, freeze_until="2026-12-12")
    assert a.get("/api/pilot/config")["freeze_until"] == "2026-12-12"
    assert clinic["nurse"].get("/api/pilot/me")["freeze_until"] == "2026-12-12"
    rep = a.get("/api/pilot/report?days=14")
    by = {c["code"]: c for c in rep["criteria"]}
    assert set(by) == {"share", "no_loss", "nurse_time", "doctor_time", "critical_closed", "transfer"}
    assert by["transfer"]["state"] == "ok" and by["transfer"]["value"] == 42
    assert by["share"]["state"] == "no_data" and rep["success"] is False
    assert rep["satisfaction"]["avg"] == 4 and rep["remarks"]["total"] >= 2
    assert a.put("/api/pilot/config", 404, node_id="00000000-0000-0000-0000-000000000000")["code"] == "pilot.node_not_found"
