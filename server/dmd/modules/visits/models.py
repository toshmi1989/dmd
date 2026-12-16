from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint, false as sa_false
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from dmd.core.db import Base

S = {"schema": "visits"}


class Visit(Base):
    """Визит: движется по этапам маршрута; у каждой роли — своя очередь (ТЗ, раздел 7)."""
    __tablename__ = "visit"
    __table_args__ = S
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    patient_id: Mapped[str] = mapped_column(String(36), index=True)
    node_id: Mapped[str] = mapped_column(String(36), index=True)
    route_code: Mapped[str] = mapped_column(String(80))
    route_version: Mapped[int] = mapped_column(Integer)        # начатый визит дорабатывается по своей версии маршрута и форм (ТЗ 6.3)
    stage: Mapped[str] = mapped_column(String(40), index=True)
    stage_since: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    urgent: Mapped[bool] = mapped_column(Boolean, default=False)
    purpose: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str | None] = mapped_column(String(36))
    history_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    history_seen_by: Mapped[str | None] = mapped_column(String(36))
    risk_group: Mapped[int | None] = mapped_column(Integer)                 # подтверждённая врачом группа риска этого визита
    document_id: Mapped[str | None] = mapped_column(String(36))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    took: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")     # врач принял пациента сам: доврачебный осмотр заполняет он
    kind: Mapped[str | None] = mapped_column(String(10))                    # first / repeated — выбирает врач; система только предлагает
    track: Mapped[str | None] = mapped_column(String(10))                   # acute / chronic / prevent — тип обращения; пусто — действует подсказка системы
    booking_id: Mapped[str | None] = mapped_column(String(36))              # запись на время, с которой начат визит
    application: Mapped[dict | None] = mapped_column(JSONB)                  # заявка пациента: то, что он написал сам (для просмотра медсестрой)
    review_ok: Mapped[dict | None] = mapped_column(JSONB)                    # проверка карты перед подписью: подтверждённые врачом пункты {код: отпечаток данных}


class Booking(Base):
    """Запись на приём на дату и время. Онлайн-запись регистратура только видит: пациента принимает медсестра (ТЗ, раздел 7)."""
    __tablename__ = "booking"
    __table_args__ = S
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    patient_id: Mapped[str] = mapped_column(String(36), index=True)
    node_id: Mapped[str] = mapped_column(String(36), index=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    time: Mapped[str] = mapped_column(String(5))                            # «10:30», время поликлиники
    source: Mapped[str] = mapped_column(String(12))                         # online / registry
    state: Mapped[str] = mapped_column(String(12), index=True)             # waiting / taken / cancelled / no_show
    application: Mapped[dict | None] = mapped_column(JSONB)
    urgent: Mapped[bool] = mapped_column(Boolean, default=False)
    visit_id: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str | None] = mapped_column(String(36))


class ReferralBooking(Base):
    """Запись к специалисту по направлению: специалист, кабинет, дата и время (ТЗ, Б.2, строка 31)."""
    __tablename__ = "referral_booking"
    __table_args__ = (UniqueConstraint("visit_id", "code"), S)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    visit_id: Mapped[str] = mapped_column(ForeignKey("visits.visit.id"), index=True)
    patient_id: Mapped[str] = mapped_column(String(36), index=True)
    code: Mapped[str] = mapped_column(String(60))                          # профиль специалиста, как в направлении
    doctor_id: Mapped[str] = mapped_column(String(60), index=True)
    doctor_name: Mapped[dict] = mapped_column(JSONB)
    room: Mapped[str] = mapped_column(String(20))
    day: Mapped[date] = mapped_column(Date, index=True)
    time: Mapped[str] = mapped_column(String(5))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class VisitForm(Base):
    """Ответы одной формы в визите. Хранит версию формы, по которой заполнена."""
    __tablename__ = "visit_form"
    __table_args__ = (UniqueConstraint("visit_id", "form_code"), S)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    visit_id: Mapped[str] = mapped_column(ForeignKey("visits.visit.id"), index=True)
    patient_id: Mapped[str] = mapped_column(String(36), index=True)
    form_code: Mapped[str] = mapped_column(String(120), index=True)
    form_version: Mapped[int] = mapped_column(Integer)
    answers: Mapped[dict] = mapped_column(JSONB, default=dict)
    state: Mapped[str] = mapped_column(String(10))             # draft / done / refused / carried / prefilled
    source: Mapped[str | None] = mapped_column(String(12))     # patient — внесено со слов пациента, ждёт подтверждения медсестры
    carried_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))   # подставлено из прошлого визита — дата того ответа
    role_code: Mapped[str | None] = mapped_column(String(60))
    filled_by: Mapped[str | None] = mapped_column(String(36))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class VisitDx(Base):
    __tablename__ = "visit_dx"
    __table_args__ = (UniqueConstraint("visit_id", "code"), S)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    visit_id: Mapped[str] = mapped_column(ForeignKey("visits.visit.id"), index=True)
    code: Mapped[str] = mapped_column(String(12))
    title: Mapped[dict] = mapped_column(JSONB)
    position: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(12), default="main", server_default="main")      # main — основной, concomitant — сопутствующий
    suspected: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())   # подозрение («?»): от него зависит маршрут по реестру DMED
    clinical: Mapped[dict | None] = mapped_column(JSONB, nullable=True)   # клиническая формулировка реестра DMED: {uz, cyr, base, segs, values, route}


class VisitRx(Base):
    """Рецепт по МНН: препарат → доза → раз в день → дней; строка на фармацевтической латыни (ТЗ, Б.2, строка 32)."""
    __tablename__ = "visit_rx"
    __table_args__ = (UniqueConstraint("visit_id", "code"), S)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    visit_id: Mapped[str] = mapped_column(ForeignKey("visits.visit.id"), index=True)
    patient_id: Mapped[str] = mapped_column(String(36), index=True)
    code: Mapped[str] = mapped_column(String(60))
    dose: Mapped[str] = mapped_column(String(40))              # жидкая форма — концентрация: 250 mg/5 ml
    amount: Mapped[float | None] = mapped_column(Float)        # жидкая форма — объём на приём (мл или капли); таблетки — None
    freq: Mapped[int] = mapped_column(Integer)                 # раз в день; 0 — по требованию
    days: Mapped[int] = mapped_column(Integer)                 # 0 — длительно
    line: Mapped[str] = mapped_column(String(300))             # Rp.: Tab. Enalaprili 0,01 N. 60 D.S. …
    signa: Mapped[dict] = mapped_column(JSONB)                 # способ применения на языках интерфейса
    reason: Mapped[dict | None] = mapped_column(JSONB)         # обоснование: текст рекомендации, правило, страница протокола
    position: Mapped[int] = mapped_column(Integer)


class VisitOrder(Base):
    """Назначенное исследование или направление. Исполнение — этап 3."""
    __tablename__ = "visit_order"
    __table_args__ = (UniqueConstraint("visit_id", "kind", "code"), S)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    visit_id: Mapped[str] = mapped_column(ForeignKey("visits.visit.id"), index=True)
    patient_id: Mapped[str] = mapped_column(String(36), index=True)
    kind: Mapped[str] = mapped_column(String(12))              # lab / fd / referral
    code: Mapped[str] = mapped_column(String(60))
    reason: Mapped[dict | None] = mapped_column(JSONB)         # почему предложено: {kind, text, basis} — предложение всегда с причиной
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str | None] = mapped_column(String(36))


class IcdText(Base):
    """Тексты клинических формулировок реестра DMED (основы и признаки): кириллица источника и латиница."""
    __tablename__ = "icd_text"
    __table_args__ = (S,)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    cyr: Mapped[str] = mapped_column(String)
    uz: Mapped[str] = mapped_column(String)


class IcdVariant(Base):
    """Формулировки одного кода: строки [основа, [признаки], маршрут-биты, «?»] и ось каждого признака."""
    __tablename__ = "icd_variant"
    __table_args__ = (S,)
    code: Mapped[str] = mapped_column(String(12), primary_key=True)
    data: Mapped[dict] = mapped_column(JSONB)


class IcdVariantMeta(Base):
    """Что загружено: хэш файла и справка (оси, колонки маршрута, поля для ввода) — перезагрузка только при смене файла."""
    __tablename__ = "icd_variant_meta"
    __table_args__ = (S,)
    key: Mapped[str] = mapped_column(String(20), primary_key=True)
    value: Mapped[dict] = mapped_column(JSONB)
