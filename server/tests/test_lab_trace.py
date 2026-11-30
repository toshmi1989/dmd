"""Прослеживаемость пробы (приказ № 197): пункт сбора → курьер → центральная лаборатория → утверждение; отказ в анализе; контроль качества."""
import sys
sys.path.insert(0, "tests/acceptance")
from datetime import timedelta

import pytest
from _acc import *  # noqa: F401,F403
from _acc import _clock_at_t0, clinic, fresh_db, travel  # noqa: F401
from conftest import Api, T0

from dmd.core.db import session_scope
from dmd.modules.identity import service as identity
from dmd.modules.identity.models import Account

pytestmark = pytest.mark.real_descriptions
PW = "Laboratoriya-parol-2026"


def _account(login, name, role, node):
    with session_scope() as db:
        acc = Account(id=new_id_(), login=login, display_name=name, password_hash=identity._hasher.hash(PW), enabled=True, must_change_password=False, created_at=clock_now())
        db.add(acc)
        db.flush()
        identity.grant(db, Actor.system(), acc, role, node, "service", None)
    api = Api()
    api.login(login, PW)
    return api


def new_id_():
    from dmd.core.db import new_id
    return new_id()


def clock_now():
    from dmd.core import clock
    return clock.now()


@pytest.fixture(scope="module")
def central(clinic):
    h = clinic["admin"].post("/api/org/nodes", 201, parent_id=clinic["district"]["id"], type="hospital", name="Markaziy shifoxona")
    return {"hospital": h, "lab": _account("cl.lab", "Markaziy laborant", "role.lab", h["id"]), "head": _account("cl.head", "Laboratoriya mudiri", "role.lab_head", h["id"]),
            "courier": _account("cl.courier", "Kuryer", "role.courier", clinic["district"]["id"])}


@pytest.fixture()
def sample(clinic, central):
    p, vid, _ = signed_visit(clinic, new_patient(clinic, "m", 55), orders=[("lab", "lc_psa")])
    o = next(x for x in clinic["lab"].get("/api/lab/worklist") if x["visit_id"] == vid)
    return p, vid, o


def _send(clinic, central, o, temp=5.0):
    clinic["lab"].post(f"/api/lab/orders/{o['id']}/collect")
    return central["courier"].post("/api/logistics/transfers", 201, order_ids=[o["id"]], temp_c=temp)


def test_an_analysis_not_done_at_the_clinic_goes_to_the_central_laboratory(clinic, central, sample):
    _, _, o = sample
    assert o["elsewhere"] is True and o["perform_node_id"] == central["hospital"]["id"]
    assert o["id"] in {x["id"] for x in central["lab"].get("/api/lab/worklist")}


def test_the_sample_gets_a_barcode_and_every_step_is_traced(clinic, central, sample):
    _, _, o = sample
    d = clinic["lab"].post(f"/api/lab/orders/{o['id']}/collect")
    assert len(d["barcode"]) == 11 and [e["step"] for e in d["trace"]] == ["collected"]
    t = central["courier"].post("/api/logistics/transfers", 201, order_ids=[o["id"]], temp_c=5.0, urgent=True)
    assert t["urgent"] is True and t["temp_sent_ok"] is True
    central["lab"].post(f"/api/lab/transfers/{t['id']}/receive", temp_c=6.0)
    steps = [e["step"] for e in central["lab"].get(f"/api/lab/orders/{o['id']}")["trace"]]
    assert steps == ["collected", "handed_over", "received"]


def test_blood_waiting_more_than_45_minutes_must_be_centrifuged_before_the_courier_takes_it(clinic, central, sample):
    _, _, o = sample
    clinic["lab"].post(f"/api/lab/orders/{o['id']}/collect")
    travel(T0 + timedelta(minutes=50))
    pend = [x for x in central["courier"].get("/api/logistics/pending") if x["id"] == o["id"]]
    assert pend and pend[0]["needs_centrifuge"] is True
    assert central["courier"].post("/api/logistics/transfers", 409, order_ids=[o["id"]], temp_c=5.0)["code"] == "orders.centrifuge_required"
    clinic["lab"].post(f"/api/lab/orders/{o['id']}/centrifuge")
    assert central["courier"].post("/api/logistics/transfers", 201, order_ids=[o["id"]], temp_c=5.0)["orders"][0]["id"] == o["id"]


def test_results_are_entered_after_receipt_and_approved_by_the_head_after_quality_control(clinic, central, sample):
    p, vid, o = sample
    t = _send(clinic, central, o)
    assert central["lab"].put(f"/api/lab/orders/{o['id']}/results", 409, values={"psa": {"psa": 2.1}})["code"] == "orders.not_received"
    central["lab"].post(f"/api/lab/transfers/{t['id']}/receive", temp_c=6.0)
    d = central["lab"].put(f"/api/lab/orders/{o['id']}/results", values={"psa": {"psa": 2.1}})
    assert d["state"] == "resulted"
    assert central["lab"].post(f"/api/lab/orders/{o['id']}/confirm", 403)["code"] == "access.denied"          # утверждает заведующий
    assert central["head"].post(f"/api/lab/orders/{o['id']}/confirm", 409)["code"] == "orders.qc_missing"      # без контроля качества нельзя
    central["lab"].post("/api/lab/qc", 201, kind="daily", ok=True, note="Контрольные материалы в норме")
    assert central["head"].post(f"/api/lab/orders/{o['id']}/confirm")["state"] == "confirmed"
    assert clinic["doctor"].post(f"/api/orders/{o['id']}/review")["state"] == "reviewed"


def test_an_old_sample_is_rejected_and_the_patient_is_referred_again(clinic, central, sample):
    p, vid, o = sample
    t = _send(clinic, central, o)
    travel(T0 + timedelta(hours=11))
    t = [x for x in central["lab"].get("/api/lab/incoming") if x["id"] == t["id"]][0]
    assert t["orders"][0]["too_old"] is True
    central["lab"].post(f"/api/lab/transfers/{t['id']}/receive", temp_c=6.0)
    d = central["lab"].post(f"/api/lab/orders/{o['id']}/reject", criterion="older_10h", note="Пробе 11 часов")
    assert d["state"] == "rejected" and d["rejection"]["criterion"] == "older_10h"
    again = [x for x in clinic["lab"].get("/api/lab/worklist") if x["visit_id"] == vid and x["id"] != o["id"] and x["state"] == "ordered"]
    assert len(again) == 1
    report = central["lab"].get("/api/lab/rejections?month=2026-11")
    assert report[0]["criterion"] == "older_10h" and report[0]["n"] == 1


def test_the_courier_sees_only_samples_that_are_collected_and_done_elsewhere(clinic, central, sample):
    _, _, o = sample
    assert o["id"] not in {x["id"] for x in central["courier"].get("/api/logistics/pending")}     # ещё не взята
    clinic["lab"].post(f"/api/lab/orders/{o['id']}/collect")
    assert o["id"] in {x["id"] for x in central["courier"].get("/api/logistics/pending")}
    assert clinic["nurse"].get("/api/logistics/pending", 403)["code"] == "access.denied"


def test_an_unknown_rejection_criterion_is_refused(clinic, central, sample):
    _, _, o = sample
    t = _send(clinic, central, o)
    central["lab"].post(f"/api/lab/transfers/{t['id']}/receive", temp_c=6.0)
    assert central["lab"].post(f"/api/lab/orders/{o['id']}/reject", 400, criterion="nonsense")["code"] == "orders.unknown_criterion"
