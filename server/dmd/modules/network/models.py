from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, Identity, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from dmd.core.db import Base

S = {"schema": "network"}


class Referral(Base):
    """Направление между учреждениями. Состояния и переходы заданы маршрутом «route.net.*» (данные), здесь — только текущее состояние и снимки."""
    __tablename__ = "referral"
    __table_args__ = S
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    kind: Mapped[str] = mapped_column(String(10), index=True)               # consult / hosp
    route_code: Mapped[str] = mapped_column(String(80))
    route_version: Mapped[int] = mapped_column(Integer)                      # начатое направление дорабатывается по своей версии маршрута
    patient_id: Mapped[str] = mapped_column(String(36), index=True)
    from_node_id: Mapped[str] = mapped_column(String(36), index=True)
    to_node_id: Mapped[str] = mapped_column(String(36), index=True)
    state: Mapped[str] = mapped_column(String(20), index=True)
    urgent: Mapped[bool] = mapped_column(Boolean, default=False)
    reason: Mapped[str] = mapped_column(String(1000))
    package: Mapped[dict] = mapped_column(JSONB)                             # пакет из карты на момент направления
    conclusion: Mapped[dict | None] = mapped_column(JSONB)                   # заключение консультанта
    decline: Mapped[dict | None] = mapped_column(JSONB)
    epicrisis: Mapped[dict | None] = mapped_column(JSONB)                    # выписной эпикриз
    plan: Mapped[dict | None] = mapped_column(JSONB)                         # индивидуальный план дневного стационара и причина прерывания курса
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)   # срок текущего этапа (SLA маршрута)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str | None] = mapped_column(String(36))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Step(Base):
    """История переходов: кто, когда, из какого состояния в какое."""
    __tablename__ = "step"
    __table_args__ = S
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    seq: Mapped[int] = mapped_column(BigInteger, Identity(), unique=True)     # порядок записи: у шагов одной минуты время совпадает
    referral_id: Mapped[str] = mapped_column(String(36), index=True)
    frm: Mapped[str | None] = mapped_column(String(20))
    to: Mapped[str] = mapped_column(String(20))
    by: Mapped[str | None] = mapped_column(String(36))
    role_code: Mapped[str | None] = mapped_column(String(60))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CardAccess(Base):
    """Журнал запросов карты пациента принимающей стороной: кто, когда, по какому направлению (ТЗ: «карта по журналируемому запросу»)."""
    __tablename__ = "card_access"
    __table_args__ = S
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    referral_id: Mapped[str] = mapped_column(String(36), index=True)
    patient_id: Mapped[str] = mapped_column(String(36), index=True)
    account_id: Mapped[str | None] = mapped_column(String(36))
    node_id: Mapped[str] = mapped_column(String(36))
    documents: Mapped[int] = mapped_column(Integer)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
