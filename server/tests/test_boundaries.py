"""Правила модульности проверяются автоматически (ТЗ 3.2)."""
import importlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULES = ("identity", "org", "staff", "audit", "registry", "forms", "routes")


def test_modules_import_only_contracts_of_each_other():
    r = subprocess.run([sys.executable, "-m", "importlinter.cli", "lint-imports"] if False else ["lint-imports"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-1500:]


def test_every_module_declares_a_versioned_contract():
    for m in MODULES:
        assert isinstance(importlib.import_module(f"dmd.modules.{m}.contract").CONTRACT_VERSION, int)


def test_tables_live_in_the_schema_of_their_module():
    from dmd.core.db import Base
    import dmd.main  # noqa: F401
    for table in Base.metadata.tables.values():
        owner = sys.modules[next(c.class_.__module__ for c in Base.registry.mappers if c.local_table is table)].__name__.split(".")[2]
        assert table.schema == owner, f"{table.name}: схема {table.schema}, модуль {owner}"
        for fk in table.foreign_keys:
            assert fk.column.table.schema == table.schema, f"{table.name}: внешний ключ в чужую схему {fk.column.table.schema}"
