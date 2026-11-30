from datetime import datetime

from sqlalchemy import DateTime, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from dmd.core.db import Base


class Description(Base):
    """Версия описания (ТЗ, принцип 1): форма, маршрут, правило, справочник, роль, рабочее место. Версия неизменяема."""
    __tablename__ = "description"
    __table_args__ = (UniqueConstraint("code", "version"), {"schema": "registry"})
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    code: Mapped[str] = mapped_column(String(120), index=True)
    kind: Mapped[str] = mapped_column(String(20), index=True)
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(12))        # published / superseded
    content: Mapped[dict] = mapped_column(JSONB)
    sha256: Mapped[str] = mapped_column(String(64))
    source: Mapped[str] = mapped_column(String(200))        # файл, из которого загружено (до этапа 4 — «конструктор без кнопок»)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    published_by: Mapped[str | None] = mapped_column(String(36))
    package_id: Mapped[str | None] = mapped_column(String(36), index=True)      # пакет изменений конструктора, которым опубликована версия
    comment: Mapped[str] = mapped_column(String(300), default="")               # зачем изменено (обязательно при публикации из конструктора)


class Package(Base):
    """Пакет изменений конструктора: публикуется целиком или не публикуется вовсе (ТЗ 6.3)."""
    __tablename__ = "package"
    __table_args__ = {"schema": "registry"}
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    state: Mapped[str] = mapped_column(String(12), index=True)      # draft / published / rolled_back
    comment: Mapped[str] = mapped_column(String(300), default="")
    created_by: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    published_by: Mapped[str | None] = mapped_column(String(36))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rolled_back_by: Mapped[str | None] = mapped_column(String(36))
    rolled_back_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rollback_of: Mapped[str | None] = mapped_column(String(36))      # откат — тоже пакет: ссылка на откатываемый
    result: Mapped[dict | None] = mapped_column(JSONB)               # что опубликовано: {code: [старая версия, новая версия]}
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)   # публикация по расписанию (ТЗ 6.3)
    scheduled_by: Mapped[str | None] = mapped_column(String(36))
    notice_minutes: Mapped[int] = mapped_column(default=10, server_default="10")                 # за сколько минут предупредить пользователей
    schedule_comment: Mapped[str] = mapped_column(String(300), default="", server_default="")
    fix: Mapped[bool] = mapped_column(default=False, server_default="false")            # исправление ошибки: в период заморозки изменений публикуются только такие пакеты
    schedule_error: Mapped[str] = mapped_column(String(500), default="", server_default="")      # почему назначенная публикация не состоялась


class Override(Base):
    """Переопределение описания на уровне типа учреждения или учреждения (ТЗ 6.6): частичная замена разрешённых ключей. База остаётся сетевой."""
    __tablename__ = "override"
    __table_args__ = (UniqueConstraint("code", "level", "target"), {"schema": "registry"})
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    code: Mapped[str] = mapped_column(String(120), index=True)
    level: Mapped[str] = mapped_column(String(6))               # type / node
    target: Mapped[str] = mapped_column(String(60))             # тип узла или id узла
    patch: Mapped[dict] = mapped_column(JSONB)                  # разрешённый ключ → новое значение
    base_hashes: Mapped[dict] = mapped_column(JSONB)            # отпечаток сетевого значения ключа в момент переопределения: так видно, что сеть потом изменила то же
    acknowledged: Mapped[bool] = mapped_column(default=False, server_default="false")   # администратор учреждения подтвердил изменение сети
    updated_by: Mapped[str | None] = mapped_column(String(36))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Draft(Base):
    """Черновик описания в пакете: рабочим местам не виден, пока пакет не опубликован."""
    __tablename__ = "draft"
    __table_args__ = (UniqueConstraint("package_id", "code"), {"schema": "registry"})
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    package_id: Mapped[str] = mapped_column(String(36), index=True)
    code: Mapped[str] = mapped_column(String(120))
    base_version: Mapped[int | None] = mapped_column(Integer)         # версия, на которой начат черновик; None — новое описание
    content: Mapped[dict] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
