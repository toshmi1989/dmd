"""Обоснование элементов интерфейса (значок «i»): собственное поле basis, требования реестра актов, штатный норматив."""
import pytest
from conftest import Api

pytestmark = pytest.mark.real_descriptions


def test_basis_map_collects_own_basis_acts_and_staff_norms(admin):
    items = Api().get("/api/descriptions/-/basis")["items"]                   # без входа: экран выбора роли тоже показывает
    assert items["role.hr"]["ref"].startswith("PQ-185")
    assert any("186" in p["basis"] for p in items["role.family_doctor"]["posts"])               # штатный норматив
    assert items["role.registry"]["reqs"] and all(r["no"] for r in items["role.registry"]["reqs"])  # реестр актов (covered_by)
    assert items["wp.xray"]["state"] == "institution_decision" and "03.12.2026" in items["wp.xray"]["note"]
    assert items["route.clinic.visit"]["state"] == "institution_decision"
    assert "dict.acts" not in items and all(v["reqs"] or v["posts"] or v.get("state") or v.get("act") or v.get("ref") or v.get("note") for v in items.values())
