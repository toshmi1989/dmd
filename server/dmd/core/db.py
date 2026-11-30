"""База данных. У каждого модуля своя схема PostgreSQL (ТЗ 3.2, п. 1): таблицы модуля лежат только в ней."""
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings

SCHEMAS = ("identity", "org", "staff", "audit", "registry", "patients", "visits", "documents", "orders", "pharmacy", "cabinet", "pilot", "network", "integrations", "care")


class Base(DeclarativeBase):
    pass


engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def new_id() -> str:
    return str(uuid.uuid4())


def get_db() -> Iterator[Session]:
    """Одна транзакция на запрос: данные и событие аудита записываются вместе или не записываются вовсе.

    Подключается как Depends(get_db, scope="function"): транзакция фиксируется ДО отправки ответа.
    Иначе клиент получает «готово» раньше фиксации, и его следующий запрос не видит только что записанное."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


# Журнал событий только дополняется (ТЗ 3.3): изменение и удаление строк запрещены на уровне базы.
AUDIT_GUARD = """
CREATE OR REPLACE FUNCTION audit.forbid_change() RETURNS trigger AS $$
BEGIN RAISE EXCEPTION 'audit.event is append-only'; END; $$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS event_append_only ON audit.event;
CREATE TRIGGER event_append_only BEFORE UPDATE OR DELETE ON audit.event FOR EACH ROW EXECUTE FUNCTION audit.forbid_change();
DROP TRIGGER IF EXISTS event_no_truncate ON audit.event;
CREATE TRIGGER event_no_truncate BEFORE TRUNCATE ON audit.event FOR EACH STATEMENT EXECUTE FUNCTION audit.forbid_change();
"""


# Подписанный документ неизменяем (ТЗ, принцип 4).
DOCUMENT_GUARD = """
CREATE OR REPLACE FUNCTION documents.forbid_change() RETURNS trigger AS $$
BEGIN RAISE EXCEPTION 'documents.signed is immutable'; END; $$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS signed_immutable ON documents.signed;
CREATE TRIGGER signed_immutable BEFORE UPDATE OR DELETE ON documents.signed FOR EACH ROW EXECUTE FUNCTION documents.forbid_change();
DROP TRIGGER IF EXISTS signed_no_truncate ON documents.signed;
CREATE TRIGGER signed_no_truncate BEFORE TRUNCATE ON documents.signed FOR EACH STATEMENT EXECUTE FUNCTION documents.forbid_change();
"""


def create_schema(bind=None) -> None:
    """Создаёт схемы и таблицы. Для тестов и первого запуска; дальше изменения идут миграциями Alembic."""
    bind = bind or engine
    with bind.begin() as conn:
        for name in SCHEMAS:
            conn.execute(text(f"CREATE SCHEMA IF NOT EXISTS {name}"))
    Base.metadata.create_all(bind)
    with bind.begin() as conn:
        conn.execute(text(AUDIT_GUARD))
        conn.execute(text(DOCUMENT_GUARD))
