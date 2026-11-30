from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from dmd.core.db import Base

S = {"schema": "identity"}


class Role(Base):
    """Роль = набор прав (ТЗ 4.2). Заполняется из описаний role.* реестра."""
    __tablename__ = "role"
    __table_args__ = S
    code: Mapped[str] = mapped_column(String(60), primary_key=True)
    title: Mapped[dict] = mapped_column(JSONB)
    permissions: Mapped[list] = mapped_column(JSONB)
    requires_2fa: Mapped[bool] = mapped_column(Boolean, default=False)
    idle_minutes: Mapped[int | None] = mapped_column(Integer)
    workplace: Mapped[str | None] = mapped_column(String(60))
    service: Mapped[bool] = mapped_column(Boolean, default=False)
    requires_password: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")    # такая роль никогда не входит без пароля
    version: Mapped[int] = mapped_column(Integer)


class Account(Base):
    __tablename__ = "account"
    __table_args__ = S
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    login: Mapped[str] = mapped_column(String(80), unique=True)
    display_name: Mapped[str] = mapped_column(String(200))
    person_id: Mapped[str | None] = mapped_column(String(36), index=True)   # работник модуля «Штат»; без внешнего ключа — чужая таблица
    password_hash: Mapped[str | None] = mapped_column(String(200))          # только стойкий хэш (ТЗ 4.1)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=True)
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    totp_secret: Mapped[str | None] = mapped_column(String(64))
    totp_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Grant(Base):
    """Роль учётной записи в области (узел структуры и всё под ним). Роль человек получает от должности, а не лично (ТЗ 5.1):
    source='position' — выдана подтверждённым назначением и отзывается вместе с ним; 'service' — служебная роль."""
    __tablename__ = "grant"
    __table_args__ = S
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("identity.account.id"), index=True)
    role_code: Mapped[str] = mapped_column(ForeignKey("identity.role.code"))
    node_id: Mapped[str | None] = mapped_column(String(36))                 # None — вся платформа
    source: Mapped[str] = mapped_column(String(12))
    source_id: Mapped[str | None] = mapped_column(String(36), index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SessionRow(Base):
    __tablename__ = "session"
    __table_args__ = S
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("identity.account.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    remember: Mapped[bool] = mapped_column(Boolean, default=False)
    twofa_ok: Mapped[bool] = mapped_column(Boolean, default=True)
    test_login: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")             # сессия открыта выбором роли, без пароля
    ip: Mapped[str | None] = mapped_column(String(64))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Setting(Base):
    """Настройки доступа, которые админ меняет в панели (а не переменными окружения): ключ → значение."""
    __tablename__ = "setting"
    __table_args__ = S
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[dict] = mapped_column(JSONB)
    updated_by: Mapped[str | None] = mapped_column(String(36))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LoginLog(Base):
    """Журнал входов: кто, когда, откуда, успешно или нет (ТЗ 4.1)."""
    __tablename__ = "login_log"
    __table_args__ = S
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    login: Mapped[str] = mapped_column(String(80))
    account_id: Mapped[str | None] = mapped_column(String(36))
    ip: Mapped[str | None] = mapped_column(String(64))
    ok: Mapped[bool] = mapped_column(Boolean)
    reason: Mapped[str] = mapped_column(String(40))
