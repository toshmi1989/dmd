from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from dmd.core.db import Base

S = {"schema": "cabinet"}


class PatientAccount(Base):
    """Кабинет пациента: связь учётной записи с картой пациента. В испытательном контуре — вымышленный человек (ПИНФЛ начинается с 9)."""
    __tablename__ = "patient_account"
    __table_args__ = S
    account_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    patient_id: Mapped[str] = mapped_column(String(36), unique=True)
    pinfl: Mapped[str] = mapped_column(String(14), unique=True)
    birth_date: Mapped[date] = mapped_column(Date)
    phone: Mapped[str] = mapped_column(String(30), default="")
    lang: Mapped[str] = mapped_column(String(2), default="uz")
    tg_chat_id: Mapped[str | None] = mapped_column(String(30))              # чат Telegram, куда идут уведомления (после привязки)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Notice(Base):
    """Уведомление пациенту: запись, движение карты, результат, рецепт. Показывается в кабинете и уходит в Telegram, если привязан."""
    __tablename__ = "notice"
    __table_args__ = S
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    patient_id: Mapped[str] = mapped_column(String(36), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    text: Mapped[dict] = mapped_column(JSONB)
    read: Mapped[bool] = mapped_column(Boolean, default=False)
