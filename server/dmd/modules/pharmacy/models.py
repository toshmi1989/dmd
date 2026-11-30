from datetime import date, datetime

from sqlalchemy import BigInteger, Boolean, Date, DateTime, Identity, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from dmd.core.db import Base

S = {"schema": "pharmacy"}


class Batch(Base):
    """Партия на складе аптеки: остаток в упаковках и срок годности. Отпускается то, что истекает раньше (FEFO)."""
    __tablename__ = "batch"
    __table_args__ = S
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    node_id: Mapped[str] = mapped_column(String(36), index=True)             # аптека (учреждение)
    drug: Mapped[str] = mapped_column(String(40), index=True)
    batch: Mapped[str] = mapped_column(String(40))
    qty: Mapped[int] = mapped_column(Integer)
    expiry: Mapped[date] = mapped_column(Date)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Move(Base):
    """Журнал движения: приход, отпуск по рецепту, выдача по заявке, списание."""
    __tablename__ = "move"
    __table_args__ = S
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    node_id: Mapped[str] = mapped_column(String(36), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    kind: Mapped[str] = mapped_column(String(12))                          # receipt / rx / issue / writeoff
    drug: Mapped[str] = mapped_column(String(40))
    batch: Mapped[str] = mapped_column(String(40), default="")
    qty: Mapped[int] = mapped_column(Integer)                              # приход +, расход −
    ref: Mapped[str] = mapped_column(String(40), default="")
    by: Mapped[str | None] = mapped_column(String(36))
    reimb: Mapped[bool] = mapped_column(Boolean, default=False)
    amount: Mapped[int] = mapped_column(Integer, default=0)                # сумма, сум
    note: Mapped[str] = mapped_column(String(200), default="")


class Rx(Base):
    """Электронный рецепт к отпуску: создаётся при подписании визита; врач видит «отпущен» или «отпущен частично»."""
    __tablename__ = "rx"
    __table_args__ = S
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    visit_id: Mapped[str] = mapped_column(String(36), index=True)
    patient_id: Mapped[str] = mapped_column(String(36), index=True)
    node_id: Mapped[str] = mapped_column(String(36), index=True)
    drug: Mapped[str] = mapped_column(String(40), index=True)
    line: Mapped[str] = mapped_column(String(300))
    dose: Mapped[str] = mapped_column(String(40), default="")
    packs_needed: Mapped[int] = mapped_column(Integer)
    packs_given: Mapped[int] = mapped_column(Integer, default=0)
    state: Mapped[str] = mapped_column(String(12), index=True)             # issued / partial / dispensed
    reimb: Mapped[bool] = mapped_column(Boolean, default=False)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    dispensed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dispensed_by: Mapped[str | None] = mapped_column(String(36))


class Requisition(Base):
    """Заявка кабинета на расходные материалы и лекарства: медсестра подаёт → главная медсестра утверждает → аптека выдаёт."""
    __tablename__ = "requisition"
    __table_args__ = S
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    node_id: Mapped[str] = mapped_column(String(36), index=True)
    cabinet: Mapped[str] = mapped_column(String(80))
    items: Mapped[list] = mapped_column(JSONB)                             # [{drug, qty}]
    state: Mapped[str] = mapped_column(String(12), index=True)             # sent / approved / rejected / issued
    note: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str | None] = mapped_column(String(36))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[str | None] = mapped_column(String(36))
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    issued_by: Mapped[str | None] = mapped_column(String(36))
