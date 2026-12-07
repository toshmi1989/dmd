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
    priority: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")     # приоритет в очереди: инвалидность, подвижность, цифровая помощь (единый стандарт, прил. 13)
    sandbox: Mapped[bool] = mapped_column(Boolean, default=False)     # тестовый пациент песочницы (ТЗ 6.5)
    # Участок внутри учреждения: бригада семейного врача и участок семейной медсестры (приказ № 175, прил. 1; № 352, п. 3) — учётные записи
    doctor_id: Mapped[str | None] = mapped_column(String(36), index=True)
    nurse_id: Mapped[str | None] = mapped_column(String(36), index=True)
    phone: Mapped[str] = mapped_column(String(30), default="", server_default="")    # для плановых звонков скрининга (ТЗ 7.3); вносит регистратура
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Attachment(Base):
    """Заявление на смену прикрепления к поликлинике (ТЗ, Д.1: п. 4–6): рассмотрение 3 рабочих дня, мотивированный отказ, лимит смен, несовершеннолетние не переводятся."""
    __tablename__ = "attachment"
    __table_args__ = {"schema": "patients"}
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    patient_id: Mapped[str] = mapped_column(String(36), index=True)
    from_node_id: Mapped[str] = mapped_column(String(36))
    to_node_id: Mapped[str] = mapped_column(String(36), index=True)
    state: Mapped[str] = mapped_column(String(10), index=True)       # pending / approved / rejected
    reason: Mapped[str] = mapped_column(String(500), default="")
    decision: Mapped[str] = mapped_column(String(500), default="")
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str | None] = mapped_column(String(36))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[str | None] = mapped_column(String(36))
