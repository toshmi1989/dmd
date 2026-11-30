from datetime import datetime

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from dmd.core.db import Base

S = {"schema": "integrations"}


class Outbox(Base):
    """Исходящее сообщение внешней системе. Живёт, пока не доставлено; после нескольких неудач требует ручного повтора."""
    __tablename__ = "outbox"
    __table_args__ = S
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    adapter: Mapped[str] = mapped_column(String(20), index=True)
    kind: Mapped[str] = mapped_column(String(40))
    obj: Mapped[str] = mapped_column(String(80), index=True)           # к чему относится: document:…, referral:…
    node_id: Mapped[str | None] = mapped_column(String(36), index=True)
    payload: Mapped[dict] = mapped_column(JSONB)
    state: Mapped[str] = mapped_column(String(8), index=True)           # queued / sent / dead
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    last_error: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Setting(Base):
    """Доступность адаптера (для имитации внешней системы): online = False — адаптер «не отвечает»."""
    __tablename__ = "setting"
    __table_args__ = S
    adapter: Mapped[str] = mapped_column(String(20), primary_key=True)
    online: Mapped[bool] = mapped_column(default=True)
