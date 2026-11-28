"""Оргструктура и расчёт штата (ТЗ 5.2–5.4, Приложение Е)."""
import json

import pytest
from conftest import PERSON

from dmd.core.config import settings
from dmd.modules.staff import norms

NORMS = json.loads((settings.descriptions_dir / "dict" / "dict.staff.norms.json").read_text(encoding="utf-8"))


def rates(node_type, params, occupied=None):
    return {r["post"]: r["rates"] for r in norms.calculate(NORMS, node_type, params, occupied)["rows"]}


def test_clinic2_norms_from_appendix_e1():
    r = rates("clinic2", {"population": 24000, "equipment": {"us": 1, "ecg": 3, "xray": 2}, "beds": {"day": 35}, "area_m2": 900})
    assert (r["head"], r["head_nurse"]) == (1, 1)
    assert (r["family_doctor"], r["practice_nurse"], r["family_nurse"]) == (8, 8, 24)     # 1 на 3 000; 1 на 3 000; 1 на 1 000
    assert (r["obgyn"], r["pediatrician"]) == (2, 3)                                    # 1 на 12 000; 1 на 9 000 (2,67 → 3)
    assert (r["us_doctor"], r["radiologist"], r["ecg_nurse"]) == (1, 1, 2)              # на оборудование, с верхней границей
    assert (r["registry_nurse"], r["lab_tech"], r["day_hospital_doctor"], r["junior"]) == (1, 1, 1, 3)
    assert r["building_staff"] is None                                                    # в ТЗ чисел нет — вводит руководитель


@pytest.mark.parametrize("population,expected", [(3000, 1), (3900, 1), (3990, 2), (31000, 11), (30900, 10)])
def test_rounding_rule_033(population, expected):
    """Меньше 0,33 ставки отбрасывается, от 0,33 — единица (ТЗ 5.4)."""
    assert rates("clinic2", {"population": population})["family_doctor"] == expected


def test_attached_population_counts_for_specialists():
    assert rates("clinic2", {"population": 24000, "attached_population": 12000})["obgyn"] == 3
    assert rates("clinic2", {"population": 24000, "attached_population": 12000})["family_doctor"] == 8


def test_upper_limits_and_dependent_posts():
    r = rates("clinic2", {"population": 96000, "equipment": {"us": 5}}, {"obgyn": 2, "pediatrician": 1, "radiologist": 1})
    assert (r["registry_nurse"], r["lab_tech"], r["us_doctor"]) == (3, 2, 2)
    assert (r["specialist_nurse"], r["xray_tech"]) == (3, 1)        # по занятой ставке врача


def test_clinic1_and_branch_from_appendix_e2():
    small, big = rates("clinic1", {"population": 5000}), rates("clinic1", {"population": 9000})
    assert (small["family_doctor"], small["family_nurse"], small["midwife"]) == (2, 5, 0)
    assert (big["midwife"], big["registry_nurse"], big["physio_nurse"]) == (1, 1, 1)   # при населении более 6 000
    b = rates("branch", {"population": 400})
    assert (b["family_doctor"], b["family_nurse"], b["junior"]) == (1, 1, 1)             # семейная медсестра — не менее 1
    assert rates("branch", {"population": 400, "rented": True})["junior"] == 0           # только при наличии здания


def test_hospital_rule_types_work_on_synthetic_norms():
    """Нормативы больницы в ТЗ не приведены; проверяется исполнитель видов правил (Е.3) на условных числах."""
    synth = {"rounding": {"hospital": {"mode": "step", "step": 0.25}}, "sets": {"hospital": {"rounding": "hospital", "posts": [
        {"post": "surgeon", "title": {"ru": "x"}, "rule": {"type": "per_beds", "profile": "surgery", "per": 20}},
        {"post": "cardiologist_cdo", "title": {"ru": "x"}, "rule": {"type": "per_10000", "rate": 0.3, "min": 1}},
        {"post": "post_nurse", "title": {"ru": "x"}, "rule": {"type": "round_the_clock", "rates": 4.75}}]}}}
    r = {x["post"]: x["rates"] for x in norms.calculate(synth, "hospital", {"population": 120000, "beds": {"surgery": 45}})["rows"]}
    assert r == {"surgeon": 2.25, "cardiologist_cdo": 3.5, "post_nurse": 4.75}       # 3,6 → шаг 0,25 → 3,5
    assert norms.calculate(synth, "team", {})["supported"] is False


def test_structure_rules(district):
    head, d = district["head"], district["district"]
    assert head.post("/api/org/nodes", 400, parent_id=d["id"], type="team", name="1-brigada")["code"] == "org.node.wrong_parent"
    clinic = head.post("/api/org/nodes", 201, parent_id=d["id"], type="clinic2", name="1-son oilaviy poliklinika", params={"population": 24000})
    team = head.post("/api/org/nodes", 201, parent_id=clinic["id"], type="team", name="1-brigada")
    # Порог типа: предупреждение руководителю, тип не меняется сам.
    out = head.patch(f"/api/org/nodes/{clinic['id']}", params={"population": 9000})
    assert out["type"] == "clinic2" and out["warnings"][0]["suggested_type"] == "clinic1"
    # Архивация: сначала видно, что опирается на узел.
    assert head.get(f"/api/org/nodes/{clinic['id']}/dependents") == {"staff": 0, "children": 1}
    assert head.post(f"/api/org/nodes/{clinic['id']}/status", 409, status="archived")["code"] == "org.node.has_dependents"
    head.post(f"/api/org/nodes/{team['id']}/status", status="archived")
    assert head.post(f"/api/org/nodes/{clinic['id']}/status", status="archived")["status"] == "archived"
    assert head.patch(f"/api/org/nodes/{clinic['id']}", 409, name="x")["code"] == "org.node.archived"
    assert clinic["id"] in [n["id"] for n in head.get("/api/org/tree")]                   # удаления нет: узел остаётся читаемым


def test_staff_plan_versions_deviations_and_whole_rates(district):
    head, hr, admin = district["head"], district["hr"], district["admin"]
    clinic = head.post("/api/org/nodes", 201, parent_id=district["district"]["id"], type="clinic2", name="P", params={"population": 24000})
    url = f"/api/staff/nodes/{clinic['id']}"
    assert head.put(url + "/positions", 400, positions=[{"post": "family_doctor", "rates": 7.5}])["code"] == "staff.whole_rates_only"
    assert head.put(url + "/positions", positions=[{"post": "family_doctor", "rates": 8}])["version"] == 1
    # Руководитель вправе отступить от норматива — отступление журналируется.
    assert head.put(url + "/positions", positions=[{"post": "family_doctor", "rates": 7}, {"post": "obgyn", "rates": 2}])["version"] == 2
    saved = [e for e in admin.get("/api/audit?type=staff.plan.saved")]
    assert saved[0]["payload"]["deviations"] == [{"post": "family_doctor", "norm": 8.0, "set": 7.0}]
    assert [v["number"] for v in head.get(url)["versions"]] == [2, 1]
    # Нельзя утвердить меньше, чем занято.
    fam = next(p for p in head.get(url)["positions"] if p["post"] == "family_doctor")
    person = hr.post("/api/staff/persons", 201, **PERSON("Aliyev Bobur", "30505800000003"))
    req = hr.post("/api/staff/assignments", 201, position_id=fam["id"], person_id=person["id"], start_date="2026-12-01")
    head.post(f"/api/staff/assignments/{req['id']}/approve")
    assert head.put(url + "/positions", 409, positions=[{"post": "obgyn", "rates": 2}])["code"] == "staff.remove_occupied"
    assert head.get(url)["proposal"]["teams"]["count"] == 8
