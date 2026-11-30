from datetime import date, datetime

from sqlalchemy import BigInteger, Boolean, Date, DateTime, Float, Identity, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from dmd.core.db import Base

S = {"schema": "orders"}


class Order(Base):
    """Назначение к исполнению: исследование, направление. Создаётся при подписании визита и проходит свои состояния до «просмотрено врачом».

    ordered → collected → resulted → confirmed → reviewed (лаборатория); пациент видит результат только после «reviewed».
    """
    __tablename__ = "order"
    __table_args__ = (UniqueConstraint("visit_id", "kind", "code", "attempt"), S)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    visit_id: Mapped[str] = mapped_column(String(36), index=True)           # без внешнего ключа — чужая схема
    patient_id: Mapped[str] = mapped_column(String(36), index=True)
    node_id: Mapped[str] = mapped_column(String(36), index=True)            # где назначено
    kind: Mapped[str] = mapped_column(String(12), index=True)               # lab / fd / referral
    code: Mapped[str] = mapped_column(String(60))
    state: Mapped[str] = mapped_column(String(12), index=True)
    attempt: Mapped[int] = mapped_column(Integer, default=1, server_default="1")      # повторное направление после отказа в анализе — следующая попытка
    redirect_of: Mapped[str | None] = mapped_column(String(36))
    perform_node_id: Mapped[str | None] = mapped_column(String(36), index=True)      # где делается анализ: на месте или в центральной лаборатории
    barcode: Mapped[str | None] = mapped_column(String(20), unique=True)
    rejection: Mapped[dict | None] = mapped_column(JSONB)
    reason: Mapped[dict | None] = mapped_column(JSONB)
    urgent: Mapped[bool] = mapped_column(Boolean, default=False)
    context: Mapped[dict | None] = mapped_column(JSONB)                      # контекст направления: показание, диагнозы, жалобы, измерения — снимок на момент подписи
    result: Mapped[dict | None] = mapped_column(JSONB)                       # значения, расчёты, флаги — снимок результата
    ordered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ordered_by: Mapped[str | None] = mapped_column(String(36))
    collected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    collected_by: Mapped[str | None] = mapped_column(String(36))
    resulted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resulted_by: Mapped[str | None] = mapped_column(String(36))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_by: Mapped[str | None] = mapped_column(String(36))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by: Mapped[str | None] = mapped_column(String(36))


class SampleEvent(Base):
    """Прослеживаемость пробы: каждый этап — со временем и исполнителем (приказ № 197)."""
    __tablename__ = "sample_event"
    __table_args__ = S
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    seq: Mapped[int] = mapped_column(BigInteger, Identity(), unique=True)           # порядок этапов, даже если время совпало
    order_id: Mapped[str] = mapped_column(String(36), index=True)
    step: Mapped[str] = mapped_column(String(20))       # collected / centrifuged / handed_over / received / rejected / resulted / confirmed
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    by: Mapped[str | None] = mapped_column(String(36))
    node_id: Mapped[str | None] = mapped_column(String(36))
    data: Mapped[dict | None] = mapped_column(JSONB)


class Transfer(Base):
    """Лист сопровождения: курьер везёт пробы из пункта сбора в центральную лабораторию; температура при отправке и приёме."""
    __tablename__ = "transfer"
    __table_args__ = S
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    from_node_id: Mapped[str] = mapped_column(String(36), index=True)
    to_node_id: Mapped[str] = mapped_column(String(36), index=True)
    courier_id: Mapped[str | None] = mapped_column(String(36))
    order_ids: Mapped[list] = mapped_column(JSONB)
    urgent: Mapped[bool] = mapped_column(Boolean, default=False)
    temp_sent: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    received_by: Mapped[str | None] = mapped_column(String(36))
    temp_received: Mapped[float | None] = mapped_column(Float)


class QcRecord(Base):
    """Ежедневный внутренний контроль качества и еженедельная калибровка — с записью (приказ № 197, пп. 57, 58)."""
    __tablename__ = "qc_record"
    __table_args__ = S
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    node_id: Mapped[str] = mapped_column(String(36), index=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    kind: Mapped[str] = mapped_column(String(12))       # daily / calibration
    ok: Mapped[bool] = mapped_column(Boolean)
    note: Mapped[str] = mapped_column(String(300), default="")
    by: Mapped[str | None] = mapped_column(String(36))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
