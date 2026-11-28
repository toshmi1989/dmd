from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from dmd.core.db import Base

S = {"schema": "staff"}


class Person(Base):
    """Карточка работника (ТЗ 5.5, п. 7)."""
    __tablename__ = "person"
    __table_args__ = S
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    full_name: Mapped[str] = mapped_column(String(200))
    ident: Mapped[str] = mapped_column(String(40), unique=True)      # идентификатор работника (ПИНФЛ)
    specialty: Mapped[str | None] = mapped_column(String(200))
    category: Mapped[str | None] = mapped_column(String(60))
    category_until: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str | None] = mapped_column(String(36))


class Position(Base):
    """Должность в узле структуры: название, число ставок, роль в системе, основание (ТЗ 5.4)."""
    __tablename__ = "position"
    __table_args__ = (UniqueConstraint("node_id", "post"), S)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    node_id: Mapped[str] = mapped_column(String(36), index=True)       # узел модуля «Оргструктура»; без внешнего ключа — чужая таблица
    post: Mapped[str] = mapped_column(String(60))
    title: Mapped[dict] = mapped_column(JSONB)
    rates: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    norm_rates: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))  # сколько предложил расчёт; отличие от rates — отступление
    role_code: Mapped[str | None] = mapped_column(String(60))
    basis: Mapped[str | None] = mapped_column(String(300))


class StaffVersion(Base):
    """Изменение штата — версия с датой действия и автором (ТЗ 5.4). Хранит снимок должностей и параметров расчёта."""
    __tablename__ = "staff_version"
    __table_args__ = (UniqueConstraint("node_id", "number"), S)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    node_id: Mapped[str] = mapped_column(String(36), index=True)
    number: Mapped[int] = mapped_column(Integer)
    effective_from: Mapped[date] = mapped_column(Date)
    author_account_id: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    snapshot: Mapped[dict] = mapped_column(JSONB)


class Assignment(Base):
    """Назначение работника на ставку: кадры предлагают, руководитель подтверждает (ТЗ 5.5). История не удаляется."""
    __tablename__ = "assignment"
    __table_args__ = S
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    position_id: Mapped[str] = mapped_column(ForeignKey("staff.position.id"), index=True)
    person_id: Mapped[str] = mapped_column(ForeignKey("staff.person.id"), index=True)
    kind: Mapped[str] = mapped_column(String(12))                      # main / substitute
    rate: Mapped[Decimal] = mapped_column(Numeric(4, 2))
    status: Mapped[str] = mapped_column(String(14), index=True)        # proposed / approved / rejected / end_proposed / ended
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    proposed_by: Mapped[str | None] = mapped_column(String(36))
    proposed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[str | None] = mapped_column(String(36))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str | None] = mapped_column(String(500))
    end_proposed_by: Mapped[str | None] = mapped_column(String(36))
    end_reason: Mapped[str | None] = mapped_column(String(500))
