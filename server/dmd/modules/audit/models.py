from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Identity, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from dmd.core.db import Base


class AuditEvent(Base):
    """Журнал событий: кто, что, когда, откуда (ТЗ 3.3). Только дополняется — см. триггер в core/db.py."""
    __tablename__ = "event"
    __table_args__ = {"schema": "audit"}
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    seq: Mapped[int] = mapped_column(BigInteger, Identity(), unique=True)   # порядок записи: у событий одной транзакции время совпадает
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    type: Mapped[str] = mapped_column(String(80), index=True)
    actor_account_id: Mapped[str | None] = mapped_column(String(36), index=True)
    actor_ip: Mapped[str | None] = mapped_column(String(64))
    node_id: Mapped[str | None] = mapped_column(String(36), index=True)
    obj: Mapped[str | None] = mapped_column(String(120), index=True)
    payload: Mapped[dict] = mapped_column(JSONB, default=dict)
