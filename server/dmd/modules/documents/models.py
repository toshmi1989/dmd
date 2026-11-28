from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from dmd.core.db import Base


class Signed(Base):
    """Подписанный документ: снимок данных + снимок форм + отпечаток + подпись (ТЗ 3.3). Неизменяем — триггер базы."""
    __tablename__ = "signed"
    __table_args__ = {"schema": "documents"}
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    kind: Mapped[str] = mapped_column(String(40))                       # visit_record
    patient_id: Mapped[str] = mapped_column(String(36), index=True)
    visit_id: Mapped[str | None] = mapped_column(String(36), index=True)
    node_id: Mapped[str] = mapped_column(String(36), index=True)
    content: Mapped[dict] = mapped_column(JSONB)
    sha256: Mapped[str] = mapped_column(String(64))
    signature: Mapped[dict] = mapped_column(JSONB)                      # {provider, trial, signer_account_id, signer_name, …}
    signed_by: Mapped[str] = mapped_column(String(36))
    signed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
