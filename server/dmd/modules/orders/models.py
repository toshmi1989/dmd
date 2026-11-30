from datetime import datetime

from sqlalchemy import Boolean, DateTime, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from dmd.core.db import Base

S = {"schema": "orders"}


class Order(Base):
    """Назначение к исполнению: исследование, направление. Создаётся при подписании визита и проходит свои состояния до «просмотрено врачом».

    ordered → collected → resulted → confirmed → reviewed (лаборатория); пациент видит результат только после «reviewed».
    """
    __tablename__ = "order"
    __table_args__ = (UniqueConstraint("visit_id", "kind", "code"), S)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    visit_id: Mapped[str] = mapped_column(String(36), index=True)           # без внешнего ключа — чужая схема
    patient_id: Mapped[str] = mapped_column(String(36), index=True)
    node_id: Mapped[str] = mapped_column(String(36), index=True)            # где назначено
    kind: Mapped[str] = mapped_column(String(12), index=True)               # lab / fd / referral
    code: Mapped[str] = mapped_column(String(60))
    state: Mapped[str] = mapped_column(String(12), index=True)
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
