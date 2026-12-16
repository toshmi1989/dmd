"""Аптека (этап 3): электронный рецепт к отпуску, остатки по партиям (FEFO), частичный отпуск, списание, реимбурсация, заявки кабинетов."""
import sys
sys.path.insert(0, "tests/acceptance")
from datetime import date, timedelta

import pytest
from _acc import *  # noqa: F401,F403
from _acc import _clock_at_t0, clinic, fresh_db  # noqa: F401
from conftest import Api, confirm_review

from dmd.core import clock
from dmd.core.db import new_id, session_scope
from dmd.modules.identity import service as identity
from dmd.modules.identity.models import Account

pytestmark = pytest.mark.real_descriptions
PW = "Dorixona-parol-2026"
SOON, LATER = (date(2026, 11, 28) + timedelta(days=60)).isoformat(), (date(2026, 11, 28) + timedelta(days=400)).isoformat()


@pytest.fixture(scope="module")
def pharm(clinic):
    with session_scope() as db:
        acc = Account(id=new_id(), login="ph.test", display_name="Dorixonachi", password_hash=identity._hasher.hash(PW), enabled=True, must_change_password=False, created_at=clock.now())
        db.add(acc)
        db.flush()
        identity.grant(db, Actor.system(), acc, "role.pharmacist", clinic["clinic"]["id"], "service", None)
    api = Api()
    api.login("ph.test", PW)
    return api


def _signed_with_rx(clinic, drug="enal", freq=2, days=30, dose="10 mg", **pk):
    p, vid = to_doctor(clinic, new_patient(clinic, "f", 55, **pk))
    doctor_fill(clinic, vid)
    clinic["doctor"].post(f"/api/visits/{vid}/dx", 201, code="I10")
    clinic["doctor"].put(f"/api/visits/{vid}/rx", items=[{"code": drug, "dose": dose, "freq": freq, "days": days}])
    confirm_review(clinic["doctor"], vid)
    clinic["doctor"].post(f"/api/visits/{vid}/sign")
    return p, vid


def _rx(pharm, vid):
    return next(r for r in pharm.get("/api/pharmacy/rx") if r["visit_id"] == vid)


def test_a_signed_prescription_waits_in_the_pharmacy_with_the_packs_it_needs(clinic, pharm):
    p, vid = _signed_with_rx(clinic)
    r = _rx(pharm, vid)
    assert r["drug"] == "enal" and r["state"] == "issued" and r["reimb"] is True and r["packs_needed"] == 3 and r["line"].startswith("Rp.")      # 60 таблеток по 20 в упаковке


def test_dispensing_takes_the_batch_that_expires_first_and_never_an_expired_one(clinic, pharm):
    p, vid = _signed_with_rx(clinic, "lisin", 1, 30)                                                                                       # 30 таблеток = 1 упаковка (№30)
    pharm.post("/api/pharmacy/receive", 201, drug="lisin", qty=5, expiry=LATER, batch="LATE")
    pharm.post("/api/pharmacy/receive", 201, drug="lisin", qty=5, expiry=SOON, batch="SOON")
    assert pharm.post("/api/pharmacy/receive", 400, drug="lisin", qty=5, expiry="2020-01-01")["code"] == "pharmacy.expired_receipt"
    out = pharm.post(f"/api/pharmacy/rx/{_rx(pharm, vid)['id']}/dispense")
    assert out["state"] == "dispensed"
    batches = {b["batch"]: b["qty"] for s in pharm.get("/api/pharmacy/stock") if s["drug"] == "lisin" for b in s["batches"]}
    assert batches == {"SOON": 4, "LATE": 5}                                                                                               # первой ушла партия с ближайшим сроком


def test_partial_dispensing_and_no_stock(clinic, pharm):
    p, vid = _signed_with_rx(clinic, "metf", 2, 60, "500 mg")                                                                                          # 120 таблеток = 2 упаковки по №60
    rid = _rx(pharm, vid)["id"]
    assert pharm.post(f"/api/pharmacy/rx/{rid}/dispense", 409)["code"] == "pharmacy.no_stock"
    pharm.post("/api/pharmacy/receive", 201, drug="metf", qty=1, expiry=LATER)
    part = pharm.post(f"/api/pharmacy/rx/{rid}/dispense")
    assert part["state"] == "partial" and part["packs_given"] == 1 and part["packs_needed"] == 2
    assert [x["state"] for x in clinic["doctor"].get(f"/api/pharmacy/prescriptions?visit_id={vid}")] == ["partial"]                         # врач видит «отпущен частично»
    pharm.post("/api/pharmacy/receive", 201, drug="metf", qty=3, expiry=LATER)
    assert pharm.post(f"/api/pharmacy/rx/{rid}/dispense")["state"] == "dispensed"
    assert pharm.post(f"/api/pharmacy/rx/{rid}/dispense", 409)["code"] == "pharmacy.already_dispensed"


def test_expired_batches_are_written_off_and_the_journal_keeps_every_movement(clinic, pharm):
    with session_scope() as db:                                                                                                              # просроченная партия, внесённая «в прошлом»
        from dmd.modules.pharmacy.models import Batch
        db.add(Batch(id=new_id(), node_id=clinic["clinic"]["id"], drug="para", batch="OLD", qty=7, expiry=date(2026, 11, 1), received_at=clock.now()))
    st = next(s for s in pharm.get("/api/pharmacy/stock") if s["drug"] == "para")
    assert st["expired"] == 7 and st["qty"] == 0 and st["below_min"] is True
    assert pharm.post("/api/pharmacy/writeoff")["batches"] >= 1
    kinds = {m["kind"] for m in pharm.get("/api/pharmacy/moves")}
    assert {"receipt", "rx", "writeoff"} <= kinds


def test_reimbursement_counts_free_dispensing_of_the_month(clinic, pharm):
    p, vid = _signed_with_rx(clinic, "amlo", 1, 30)
    pharm.post("/api/pharmacy/receive", 201, drug="amlo", qty=2, expiry=LATER)
    pharm.post(f"/api/pharmacy/rx/{_rx(pharm, vid)['id']}/dispense")
    rep = pharm.get("/api/pharmacy/reimbursement?month=2026-11")
    row = next(r for r in rep["by_drug"] if r["drug"] == "amlo")
    assert row["packs"] == 1 and row["sum"] == 12000 and rep["sum"] >= 12000


def test_a_cabinet_requisition_goes_nurse_head_nurse_pharmacy_and_lowers_the_stock(clinic, pharm):
    pharm.post("/api/pharmacy/receive", 201, drug="syr5", qty=100, expiry=LATER)
    r = clinic["nurse"].post("/api/requisitions", 201, cabinet="Процедурный кабинет", items=[{"drug": "syr5", "qty": 40}], note="на неделю")
    assert r["state"] == "sent"
    assert clinic["nurse"].post(f"/api/requisitions/{r['id']}/approve", 403)["code"] == "access.denied"           # утверждает главная медсестра
    assert pharm.post(f"/api/requisitions/{r['id']}/issue", 409)["code"] == "pharmacy.req_state"               # неутверждённое не выдаётся
    assert clinic["hnurse"].post(f"/api/requisitions/{r['id']}/approve")["state"] == "approved"
    before = next(s for s in pharm.get("/api/pharmacy/stock") if s["drug"] == "syr5")["qty"]
    assert pharm.post(f"/api/requisitions/{r['id']}/issue")["state"] == "issued"
    assert next(s for s in pharm.get("/api/pharmacy/stock") if s["drug"] == "syr5")["qty"] == before - 40
    assert [x["state"] for x in clinic["nurse"].get("/api/requisitions") if x["id"] == r["id"]] == ["issued"]    # медсестра видит «выдана»


def test_a_requisition_that_the_stock_cannot_cover_is_not_issued_halfway(clinic, pharm):
    r = clinic["nurse"].post("/api/requisitions", 201, cabinet="Прививочный кабинет", items=[{"drug": "mask", "qty": 100000}])
    clinic["hnurse"].post(f"/api/requisitions/{r['id']}/approve")
    err = pharm.post(f"/api/requisitions/{r['id']}/issue", 409)
    assert err["code"] == "pharmacy.req_short" and err["details"]["short"][0]["drug"] == "mask"


def test_only_the_pharmacist_works_the_stock(clinic, pharm):
    assert clinic["nurse"].get("/api/pharmacy/stock", 403)["code"] == "access.denied"
    assert clinic["doctor"].post("/api/pharmacy/receive", 403, drug="enal", qty=1, expiry=LATER)["code"] == "access.denied"


def test_allergy_is_shown_to_the_doctor_and_blocks_dispensing_until_a_reason_is_written(clinic, pharm):
    pharm.post("/api/pharmacy/receive", 201, drug="amox", qty=5, expiry=LATER)
    p, vid = to_doctor(clinic, new_patient(clinic, "f", 55, allergies=["Penitsillin"]))
    doctor_fill(clinic, vid)
    clinic["doctor"].post(f"/api/visits/{vid}/dx", 201, code="J06.9")
    put = clinic["doctor"].put(f"/api/visits/{vid}/rx", items=[{"code": "amox", "dose": "500 mg", "freq": 3, "days": 7}])
    assert (put["items"] if isinstance(put, dict) else put)[0]["allergy"] == "Penitsillin"              # врач видит предупреждение у назначения
    confirm_review(clinic["doctor"], vid)
    clinic["doctor"].post(f"/api/visits/{vid}/sign")
    r = _rx(pharm, vid)
    assert r["allergy"] == "Penitsillin"
    err = pharm.post(f"/api/pharmacy/rx/{r['id']}/dispense", 409)
    assert err["code"] == "pharmacy.allergy" and err["details"]["allergy"] == "Penitsillin"
    assert pharm.post(f"/api/pharmacy/rx/{r['id']}/dispense", 409, allergy_reason="нет")["code"] == "pharmacy.allergy"      # причина должна быть содержательной
    assert pharm.post(f"/api/pharmacy/rx/{r['id']}/dispense", allergy_reason="Согласовано с врачом по телефону")["state"] in ("dispensed", "partial")


def test_reimbursement_follows_the_list_in_force_on_the_prescribing_date_and_ignores_a_list_without_text(clinic, pharm):
    from datetime import date
    from dmd.core.db import session_scope
    from dmd.modules.pharmacy import service as ph
    with session_scope() as db:
        assert ph.reimbursed(db, "enal", date(2026, 12, 1), {"reimbursed": True}) is True
        assert ph.reimbursed(db, "ibu", date(2026, 12, 1), {"reimbursed": False}) is False
        assert ph.reimbursed(db, "enal", date(2027, 6, 1), {"reimbursed": True}) is True           # перечень приказа № 18 без текста не применяется — действует прежний
