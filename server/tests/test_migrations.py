"""Миграции и модели не расходятся: пустая база после миграций совпадает с тем, что описано в коде."""
import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]


def test_migrations_build_the_same_schema_as_models():
    url = os.environ["DMD_DATABASE_URL"]
    eng = create_engine(url)
    with eng.begin() as conn:      # чистая база: фикстура уже создала таблицы напрямую — убираем их
        for s in ("identity", "org", "staff", "audit", "registry", "patients", "visits", "documents", "orders", "pharmacy", "cabinet", "pilot", "network", "integrations", "care"):
            conn.execute(text(f"DROP SCHEMA IF EXISTS {s} CASCADE"))
    env = {**os.environ, "DMD_DATABASE_URL": url}
    up = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, env=env, capture_output=True, text=True)
    assert up.returncode == 0, up.stderr[-1500:]
    check = subprocess.run([sys.executable, "-m", "alembic", "check"], cwd=ROOT, env=env, capture_output=True, text=True)
    assert check.returncode == 0, (check.stdout + check.stderr)[-1500:]
    with eng.begin() as conn:
        assert conn.execute(text("select count(*) from pg_trigger where tgname = 'event_append_only'")).scalar() == 1
