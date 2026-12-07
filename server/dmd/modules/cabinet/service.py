"""Кабинет пациента (этап 3): вход и регистрация вымышленного пациента в испытательном контуре, запись, результаты, рецепты, уведомления.

Кабинет — «окно» пациента: он сам ничего не хранит о визитах, а собирает данные модулей через их контракты.
"""
import re
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from dmd.core import clock, events
from dmd.core.db import new_id
from dmd.core.errors import Conflict, DomainError, Forbidden, Unauthorized
from dmd.modules.forms import contract as forms
from dmd.modules.identity import contract as identity
from dmd.modules.org import contract as org
from dmd.modules.patients import contract as patients
from dmd.modules.registry import contract as registry

from . import telegram
from .models import Notice, PatientAccount

CLINIC_TYPES = ["clinic1", "clinic2", "branch"]


def config(db: Session) -> dict:
    on = identity.patient_cabinet_enabled(db)
    return {"enabled": on, "orgs": org.nodes_of_type(db, CLINIC_TYPES) if on else []}


def _require_on(db: Session) -> None:
    if not identity.patient_cabinet_enabled(db):
        raise Forbidden("cabinet.off", "Кабинет пациента не включён: его включает администратор Платформы в разделе «Kirish sozlamalari».")


def _birth(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise DomainError("cabinet.bad_birth", "Дата рождения указана неверно. Нужен вид 1990-05-17.")


def register(db: Session, ip: str | None, data: dict) -> str:
    """Регистрация вымышленного пациента. Настоящие данные в испытательный контур не допускаются: ПИНФЛ начинается с 9."""
    _require_on(db)
    pinfl = (data.get("pinfl") or "").strip()
    if not (pinfl.isdigit() and len(pinfl) == 14 and pinfl[0] == "9"):
        raise DomainError("cabinet.bad_pinfl", "ПИНФЛ вымышленного пациента — 14 цифр, начинается с 9. Настоящий ПИНФЛ вводить нельзя.")
    fam, ism = (data.get("fam") or "").strip(), (data.get("ism") or "").strip()
    if not fam or not ism:
        raise DomainError("cabinet.name_required", "Укажите фамилию и имя.")
    birth = _birth(data.get("birth") or "")
    if birth > clock.now().date():
        raise DomainError("cabinet.bad_birth", "Дата рождения не может быть в будущем.")
    if data.get("sex") not in ("f", "m"):
        raise DomainError("cabinet.bad_sex", "Укажите пол.")
    node = next((o for o in org.nodes_of_type(db, CLINIC_TYPES) if o["id"] == data.get("node_id")), None)
    if not node:
        raise DomainError("cabinet.bad_node", "Выберите поликлинику прикрепления.")
    if patients.by_pinfl(db, pinfl) or db.scalar(select(PatientAccount.account_id).where(PatientAccount.pinfl == pinfl)):
        raise Conflict("cabinet.exists", "Пациент с таким ПИНФЛ уже есть. Войдите.")
    system = events.Actor.system()
    full = " ".join(x for x in (fam, ism, (data.get("sharif") or "").strip()) if x)
    p = patients.create_sandbox(db, system, full_name=full, sex=data["sex"], birth_date=birth, node_id=node["id"], pinfl=pinfl)
    account_id = identity.create_patient_account(db, system, patient_id=p["id"], display_name=full, node_id=node["id"], login_hint=f"p{pinfl[-8:]}")
    db.add(PatientAccount(account_id=account_id, patient_id=p["id"], pinfl=pinfl, birth_date=birth, phone=(data.get("phone") or "").strip()[:30], lang="uz", created_at=clock.now()))
    db.flush()
    events.publish(db, events.Event("cabinet.registered", {}, node["id"], f"patient:{p['id']}"), events.Actor(account_id, ip))
    return identity.open_session(db, account_id=account_id, ip=ip)


def login(db: Session, ip: str | None, pinfl: str, birth: str) -> str:
    """Вход: ПИНФЛ и дата рождения (в испытательном контуре — имитация подтверждения личности через MyID)."""
    _require_on(db)
    a = db.scalar(select(PatientAccount).where(PatientAccount.pinfl == (pinfl or "").strip()))
    if not a or a.birth_date != _birth(birth or ""):
        raise Unauthorized("cabinet.bad_credentials", "ПИНФЛ или дата рождения не совпали. Проверьте ввод или зарегистрируйтесь.")
    return identity.open_session(db, account_id=a.account_id, ip=ip)


def telegram_login(db: Session, ip: str | None, init_data: str) -> str:
    """Вход из Telegram: кабинет открыт кнопкой бота, подпись WebApp верна, чат уже привязан к кабинету — без ПИНФЛ."""
    _require_on(db)
    data = telegram.verify_init_data(init_data, telegram.token())
    if not data or "user" not in data:
        raise Unauthorized("cabinet.tg_bad_signature", "Telegram не подтвердил запрос. Откройте кабинет из бота.")
    a = db.scalar(select(PatientAccount).where(PatientAccount.tg_chat_id == str(data["user"]["id"])))
    if not a:
        raise Unauthorized("cabinet.tg_not_linked", "Этот Telegram ещё не привязан к кабинету: войдите один раз по ПИНФЛ.")
    return identity.open_session(db, account_id=a.account_id, ip=ip)


def account_of(db: Session, account_id: str) -> PatientAccount:
    a = db.get(PatientAccount, account_id)
    if not a:
        raise Forbidden("cabinet.not_patient", "Это кабинет пациента: войдите как пациент.")
    return a


def me(db: Session, a: PatientAccount) -> dict:
    p = patients.info(db, a.patient_id)
    unread = len(list(db.scalars(select(Notice.id).where(Notice.patient_id == a.patient_id, Notice.read.is_(False)))))
    return {"patient": {k: p[k] for k in ("id", "full_name", "sex", "age", "birth_date", "node_id", "allergies")}, "pinfl": a.pinfl, "lang": a.lang, "unread": unread,
            "telegram": bool(a.tg_chat_id), "telegram_available": bool(telegram.token()), "node": org.node_info(db, p["node_id"])["name"]}


def set_lang(db: Session, a: PatientAccount, lang: str) -> None:
    if lang not in ("uz", "ru"):
        raise DomainError("cabinet.bad_lang", "Язык: uz или ru.")
    a.lang = lang
    db.flush()


def link_telegram(db: Session, a: PatientAccount, init_data: str) -> None:
    """Привязка чата Telegram: подпись WebApp проверяется токеном бота."""
    data = telegram.verify_init_data(init_data, telegram.token())
    if not data or "user" not in data:
        raise DomainError("cabinet.tg_bad_signature", "Telegram не подтвердил запрос. Откройте кабинет из бота.")
    for other in db.scalars(select(PatientAccount).where(PatientAccount.tg_chat_id == str(data["user"]["id"]), PatientAccount.account_id != a.account_id)):
        other.tg_chat_id = None                 # один чат — один кабинет
    a.tg_chat_id = str(data["user"]["id"])
    db.flush()
    events.publish(db, events.Event("cabinet.telegram_linked", {}, None, f"patient:{a.patient_id}"), events.Actor(a.account_id, None))


# ── Уведомления ──

def notices(db: Session, a: PatientAccount, limit: int = 50) -> list[dict]:
    return [{"id": n.id, "at": n.at.isoformat(), "kind": n.kind, "text": n.text, "read": n.read}
            for n in db.scalars(select(Notice).where(Notice.patient_id == a.patient_id).order_by(Notice.at.desc(), Notice.id).limit(limit))]


def mark_read(db: Session, a: PatientAccount) -> None:
    for n in db.scalars(select(Notice).where(Notice.patient_id == a.patient_id, Notice.read.is_(False))):
        n.read = True
    db.flush()


def notify(db: Session, patient_id: str, kind: str, ru: str, uz: str, channels: tuple[str, ...] = ("cabinet", "telegram")) -> None:
    a = db.scalar(select(PatientAccount).where(PatientAccount.patient_id == patient_id))
    if not a:
        return
    if "cabinet" in channels:
        db.add(Notice(id=new_id(), patient_id=patient_id, at=clock.now(), kind=kind, text={"ru": ru, "uz": uz}, read=False))
        db.flush()
    if a.tg_chat_id and "telegram" in channels:
        telegram.send(a.tg_chat_id, uz if a.lang == "uz" else ru)


@events.sink
def _by_descriptions(db: Session, e: events.Event, actor: events.Actor) -> None:
    """Уведомления — данные (ТЗ 6.2.7): описания «ntf.*» говорят, на какое событие, при каком условии, по каким каналам и каким текстом."""
    pid = e.payload.get("patient_id") if isinstance(e.payload, dict) else None
    if not pid:
        return
    node = patients.info(db, pid)["node_id"]
    for n0 in registry.published_of_kind(db, "notice"):
        if n0["event"] != e.type:
            continue
        n = registry.resolved(db, n0["code"], node)          # текст может быть переопределён учреждением пациента (ТЗ 6.6)
        if ("when" in n and not forms.evaluate(n["when"], e.payload, None)):
            continue
        notify(db, pid, n.get("kind", "visit"), registry.fill(n["text"].get("ru") or n["text"].get("uz", ""), e.payload), registry.fill(n["text"].get("uz") or n["text"].get("ru", ""), e.payload), tuple(n["channels"]))
