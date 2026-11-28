"""Миграции Alembic. Адрес базы — из окружения (DMD_DATABASE_URL), как у приложения."""
from alembic import context
from sqlalchemy import text

import dmd.main  # noqa: F401  регистрирует модели всех модулей
from dmd.core.db import SCHEMAS, Base, engine

target_metadata = Base.metadata


def run() -> None:
    with engine.connect() as conn:
        for name in SCHEMAS:
            conn.execute(text(f"CREATE SCHEMA IF NOT EXISTS {name}"))
        conn.commit()
        context.configure(connection=conn, target_metadata=target_metadata, include_schemas=True, version_table_schema="registry",
                          include_name=lambda name, type_, parent: type_ != "schema" or name in SCHEMAS)
        with context.begin_transaction():
            context.run_migrations()


run()
