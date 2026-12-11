"""План без лишних анализов: поглощение (липидный профиль ⊃ холестерин) и свежий результат."""
from types import SimpleNamespace as R

from dmd.modules.visits import service


def _setup(monkeypatch, fresh):
    orders = {"items": [{"code": "lip", "covers": ["lc_chol"]}, {"code": "lc_chol"}, {"code": "glu"}, {"code": "hba1c"}]}
    monkeypatch.setattr(service.registry, "exists", lambda db, code: code == "dict.orders")
    monkeypatch.setattr(service.registry, "published", lambda db, code: orders)
    monkeypatch.setattr(service.lab_orders, "fresh_lab", lambda db, pid, exclude_visit=None: fresh)


def _s(code, src):
    return {"kind": "lab", "code": code, "title": {}, "reasons": [{"kind": "rule", "source": src}]}


def test_cholesterol_folds_into_the_lipid_profile_with_its_reason(monkeypatch):
    _setup(monkeypatch, {})
    out = service._plan_tidy(None, R(id="v", patient_id="p"), [_s("lc_chol", "scr.cvd"), _s("lip", "rule.ag"), _s("glu", "scr.cvd")])
    assert [s["code"] for s in out] == ["lip", "glu"]
    assert [r["source"] for r in out[0]["reasons"]] == ["rule.ag", "scr.cvd"]       # причина скрининга не теряется


def test_fresh_result_marks_the_offer_and_covers_the_smaller_test(monkeypatch):
    _setup(monkeypatch, {"hba1c": {"state": "valid", "date": "2026-11-01", "until": "2027-01-30"}, "lip": {"state": "pending", "date": "2026-12-01"}})
    out = service._plan_tidy(None, R(id="v", patient_id="p"), [_s("hba1c", "rule.dm"), _s("lc_chol", "scr.cvd"), _s("glu", "rule.dm")])
    by = {s["code"]: s for s in out}
    assert by["hba1c"]["fresh"]["state"] == "valid" and by["lc_chol"]["fresh"]["state"] == "pending" and "fresh" not in by["glu"]
