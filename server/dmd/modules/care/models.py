from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, Integer, LargeBinary, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from dmd.core.db import Base

S = {"schema": "care"}


class CareEvent(Base):
    """Запланированный контакт: патронажный визит, диспансерный осмотр, пересмотр медотвода. Общий рабочий список медсестры и врача."""
    __tablename__ = "event"
    __table_args__ = (UniqueConstraint("patient_id", "kind", "code", "due_date"), S)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    patient_id: Mapped[str] = mapped_column(String(36), index=True)
    node_id: Mapped[str] = mapped_column(String(36), index=True)
    kind: Mapped[str] = mapped_column(String(14), index=True)            # patronage / dispensary / vaccination
    code: Mapped[str] = mapped_column(String(40))                         # preg_w12, child_m3, disp:fd1, exempt_review:bcg …
    label: Mapped[str] = mapped_column(String(160), default="")
    due_date: Mapped[date] = mapped_column(Date, index=True)
    state: Mapped[str] = mapped_column(String(10), index=True)            # planned / done / missed / cancelled
    source_id: Mapped[str | None] = mapped_column(String(36), index=True)
    risk: Mapped[str | None] = mapped_column(String(8))                   # none / medium / high — по результату патронажного визита
    record: Mapped[dict | None] = mapped_column(JSONB)                    # что сделано: заметки, измерения, причина неисполнения
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    done_by: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Pregnancy(Base):
    __tablename__ = "pregnancy"
    __table_args__ = S
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    patient_id: Mapped[str] = mapped_column(String(36), index=True)
    node_id: Mapped[str] = mapped_column(String(36), index=True)
    registered_on: Mapped[date] = mapped_column(Date)
    edd: Mapped[date] = mapped_column(Date)                                # предполагаемая дата родов
    weeks_at_reg: Mapped[int] = mapped_column(Integer)
    late: Mapped[bool] = mapped_column(Boolean, default=False)            # поставлена позже 12 недель (показатель рейтинга)
    risk: Mapped[str] = mapped_column(String(8), default="low")           # low / medium / high
    factors: Mapped[list] = mapped_column(JSONB, default=list)
    state: Mapped[str] = mapped_column(String(10), index=True)            # active / delivered / ended
    ended_on: Mapped[date | None] = mapped_column(Date)
    outcome: Mapped[str] = mapped_column(String(200), default="")
    child_patient_id: Mapped[str | None] = mapped_column(String(36))
    created_by: Mapped[str | None] = mapped_column(String(36))


class Dispensary(Base):
    """Диспансерный учёт по заболеванию. Берёт на учёт и снимает только врач; единый индивидуальный план у пациента с двумя и более."""
    __tablename__ = "dispensary"
    __table_args__ = S
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    patient_id: Mapped[str] = mapped_column(String(36), index=True)
    node_id: Mapped[str] = mapped_column(String(36), index=True)
    nosology: Mapped[str] = mapped_column(String(20))                     # код строки справочника: fd1…fd34
    icd: Mapped[str] = mapped_column(String(12))
    per_year: Mapped[int] = mapped_column(Integer)
    started_on: Mapped[date] = mapped_column(Date)
    basis: Mapped[str] = mapped_column(String(300), default="")           # основание: решение врача, диагноз
    state: Mapped[str] = mapped_column(String(8), index=True)             # active / exited
    exited_on: Mapped[date | None] = mapped_column(Date)
    exit_reason: Mapped[str] = mapped_column(String(300), default="")
    owner: Mapped[str | None] = mapped_column(String(36))                 # ответственный за актуальность плана
    created_by: Mapped[str | None] = mapped_column(String(36))


class Vaccination(Base):
    __tablename__ = "vaccination"
    __table_args__ = S
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    patient_id: Mapped[str] = mapped_column(String(36), index=True)
    node_id: Mapped[str] = mapped_column(String(36), index=True)
    vaccine: Mapped[str] = mapped_column(String(20), index=True)
    dose_no: Mapped[int] = mapped_column(Integer, default=1)
    state: Mapped[str] = mapped_column(String(8), index=True)             # done / refused / exempt
    given_on: Mapped[date | None] = mapped_column(Date)
    series: Mapped[str] = mapped_column(String(40), default="")
    expiry: Mapped[date | None] = mapped_column(Date)
    site: Mapped[str] = mapped_column(String(40), default="")
    route: Mapped[str] = mapped_column(String(40), default="")
    reaction: Mapped[str] = mapped_column(String(300), default="")
    reason: Mapped[str] = mapped_column(String(300), default="")          # отказ или медотвод
    review_on: Mapped[date | None] = mapped_column(Date)                  # обязательная повторная оценка медотвода
    consent: Mapped[bool] = mapped_column(Boolean, default=False)
    performer: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Outreach(Base):
    """Выезд выездной службы: план-график и отчёт по каждому выезду (ТЗ Ж.8, прил. 11; единый стандарт, прил. 36)."""
    __tablename__ = "outreach"
    __table_args__ = S
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    node_id: Mapped[str] = mapped_column(String(36), index=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    mahalla: Mapped[str] = mapped_column(String(120))
    time_from: Mapped[str] = mapped_column(String(5), default="")
    time_to: Mapped[str] = mapped_column(String(5), default="")
    staff: Mapped[list] = mapped_column(JSONB, default=list)
    services: Mapped[list] = mapped_column(JSONB, default=list)
    reason: Mapped[str] = mapped_column(String(20), default="distance")   # distance (дальше 10 км) / vacancy (вакансия врача больше месяца)
    order_no: Mapped[str] = mapped_column(String(60), default="")         # приказ начальника отдела
    state: Mapped[str] = mapped_column(String(10), index=True)            # planned / done / cancelled
    report: Mapped[dict | None] = mapped_column(JSONB)
    created_by: Mapped[str | None] = mapped_column(String(36))


class RemoteSurvey(Base):
    """Дистанционный опрос планового скрининга (ТЗ 7.3): одна сессия — один пациент, опросники положенных программ.

    Ответы — слова пациента: в амбулаторную карту и показатели не идут, пока медсестра не подтвердит их на очном визите (прил. 6, п. 27).
    log — разговор по шагам: что спросили, что услышали (текст распознавания), как поняли, уверенность, чем ответил (кнопка, голос, текст)."""
    __tablename__ = "remote_survey"
    __table_args__ = S
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    patient_id: Mapped[str] = mapped_column(String(36), index=True)
    node_id: Mapped[str] = mapped_column(String(36), index=True)
    channel: Mapped[str] = mapped_column(String(12))                      # tg_voice — бот в личке Telegram (пилот голосового помощника)
    chat_id: Mapped[str] = mapped_column(String(30), index=True)
    lang: Mapped[str] = mapped_column(String(2), default="uz")
    state: Mapped[str] = mapped_column(String(10), index=True)            # consent / active / done / declined / abandoned
    programs: Mapped[list] = mapped_column(JSONB, default=list)
    forms: Mapped[list] = mapped_column(JSONB, default=list)               # коды и версии опросников [{code, version}]
    pos: Mapped[dict] = mapped_column(JSONB, default=dict)                 # текущий вопрос {form, field, tries}
    answers: Mapped[dict] = mapped_column(JSONB, default=dict)             # {form: {field: value}}
    skipped: Mapped[list] = mapped_column(JSONB, default=list)             # не понято или «не знаю» — спросит медсестра: [{form, field, why}]
    log: Mapped[list] = mapped_column(JSONB, default=list)
    result: Mapped[dict] = mapped_column(JSONB, default=dict)              # {form: {level, text, calc, preliminary}}
    alarm: Mapped[bool] = mapped_column(Boolean, default=False)            # итог «плохо» — медсестре позвонить сегодня
    created_by: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class TgLink(Base):
    """Одноразовый код привязки Telegram к пациенту для пилота: медсестра выдаёт ссылку t.me/<бот>?start=<код>, пациент нажимает Start."""
    __tablename__ = "tg_link"
    __table_args__ = S
    code: Mapped[str] = mapped_column(String(16), primary_key=True)
    patient_id: Mapped[str] = mapped_column(String(36), index=True)
    created_by: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class VoiceSetting(Base):
    """Настройки голосового помощника и бота Telegram (ТЗ 7.3, шаг 4): одна строка «main», правит администратор платформы.
    Секреты (токен бота, ключ речевого сервиса) хранятся здесь же и наружу отдаются только маской."""
    __tablename__ = "voice_setting"
    __table_args__ = S
    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    data: Mapped[dict] = mapped_column(JSONB)
    updated_by: Mapped[str | None] = mapped_column(String(36))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class VoiceRecording(Base):
    """Фраза робота, записанная живым голосом (экран «Ovozlarni yozib olish»). Есть запись — она звучит вместо синтеза:
    правильное ударение, без лишних пауз, мгновенно. Ключ — язык и точный текст фразы (sha1)."""
    __tablename__ = "voice_recording"
    __table_args__ = (UniqueConstraint("lang", "key"), S)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    lang: Mapped[str] = mapped_column(String(4))
    key: Mapped[str] = mapped_column(String(40))
    text: Mapped[str] = mapped_column(String(1000))
    audio: Mapped[bytes] = mapped_column(LargeBinary)
    seconds: Mapped[float] = mapped_column(Float)
    created_by: Mapped[str | None] = mapped_column(String(36))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
