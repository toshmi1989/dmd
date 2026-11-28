from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from dmd.core.db import Base


class Node(Base):
    """Узел структуры: регион → район → учреждение → подразделение → кабинет / участок / бригада (ТЗ 5.3). Удаления нет — только архив."""
    __tablename__ = "node"
    __table_args__ = {"schema": "org"}
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    parent_id: Mapped[str | None] = mapped_column(ForeignKey("org.node.id"), index=True)
    type: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(12), default="active")   # active / suspended / archived
    params: Mapped[dict] = mapped_column(JSONB, default=dict)             # население, койки, оборудование, площадь, аренда (ТЗ 5.4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
