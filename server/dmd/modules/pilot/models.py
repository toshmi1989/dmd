from datetime import date, datetime

from sqlalchemy import Date, DateTime, Float, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from dmd.core.db import Base

S = {"schema": "pilot"}


class Config(Base):
    """Настройка пилота (одна строка): учреждение, начало, замеры «до пилота» и порог времени на перенос (ТЗ 14.1–14.2)."""
    __tablename__ = "config"
    __table_args__ = S
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    node_id: Mapped[str | None] = mapped_column(String(36))
    started_on: Mapped[date | None] = mapped_column(Date)
    baseline_nurse_min: Mapped[float | None] = mapped_column(Float)      # замер до пилота: доврачебный осмотр, минут
    baseline_doctor_min: Mapped[float | None] = mapped_column(Float)     # замер до пилота: приём врача, минут
    transfer_limit_s: Mapped[int] = mapped_column(Integer, default=60)   # согласованный порог переноса записи в государственную систему
    freeze_until: Mapped[date | None] = mapped_column(Date)              # заморозка изменений: до этой даты — только исправления
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Remark(Base):
    """Замечание сотрудника: быстрый канал обратной связи с рабочего места."""
    __tablename__ = "remark"
    __table_args__ = S
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    account_id: Mapped[str | None] = mapped_column(String(36), index=True)
    node_id: Mapped[str | None] = mapped_column(String(36), index=True)
    role_code: Mapped[str | None] = mapped_column(String(60))
    kind: Mapped[str] = mapped_column(String(10))            # bug / wish / question
    severity: Mapped[str] = mapped_column(String(10))        # critical / major / minor
    text: Mapped[str] = mapped_column(String(2000))
    where: Mapped[str] = mapped_column(String(200), default="")     # раздел, где возникло
    data_loss: Mapped[bool] = mapped_column(default=False, server_default="false")     # «введённые данные пропали» — по критерию пилота их быть не должно
    status: Mapped[str] = mapped_column(String(10), index=True, default="new")   # new / in_work / closed
    resolution: Mapped[str] = mapped_column(String(500), default="")
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Survey(Base):
    """Короткий опрос удовлетворённости персонала — раз в неделю."""
    __tablename__ = "survey"
    __table_args__ = (UniqueConstraint("account_id", "week"), S)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    account_id: Mapped[str] = mapped_column(String(36), index=True)
    node_id: Mapped[str | None] = mapped_column(String(36), index=True)
    week: Mapped[str] = mapped_column(String(8))              # 2026-W48
    score: Mapped[int] = mapped_column(Integer)               # 1–5
    comment: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Transfer(Base):
    """Замер переноса записи визита в государственную систему: от «скопировал» до «перенёс»."""
    __tablename__ = "transfer"
    __table_args__ = S
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    visit_id: Mapped[str] = mapped_column(String(36), index=True)
    account_id: Mapped[str | None] = mapped_column(String(36))
    node_id: Mapped[str | None] = mapped_column(String(36), index=True)
    seconds: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
