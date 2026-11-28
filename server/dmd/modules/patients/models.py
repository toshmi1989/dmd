from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from dmd.core.db import Base


class Patient(Base):
    """Карта пациента: идентификация, прикрепление, аллергии, хронические диагнозы (ТЗ, раздел 7)."""
    __tablename__ = "patient"
    __table_args__ = {"schema": "patients"}
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    pinfl: Mapped[str | None] = mapped_column(String(14), unique=True)
    full_name: Mapped[str] = mapped_column(String(200), index=True)
    sex: Mapped[str] = mapped_column(String(1))                       # f / m
    birth_date: Mapped[date] = mapped_column(Date)
    node_id: Mapped[str] = mapped_column(String(36), index=True)      # учреждение прикрепления
    allergies: Mapped[list] = mapped_column(JSONB, default=list)
    chronic: Mapped[list] = mapped_column(JSONB, default=list)        # диагнозы на учёте: коды МКБ
    pregnant: Mapped[bool] = mapped_column(Boolean, default=False)
    risk_group: Mapped[int | None] = mapped_column(Integer)
    sandbox: Mapped[bool] = mapped_column(Boolean, default=False)     # тестовый пациент песочницы (ТЗ 6.5)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
