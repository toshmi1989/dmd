"""Идентификация и доступ (ТЗ, раздел 4). Права проверяются на сервере при каждом запросе; скрытие кнопок — удобство, не защита."""
import hashlib
import re
import secrets
from dataclasses import dataclass
from datetime import timedelta

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import select, text, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from dmd.core import clock, events
from dmd.core.config import settings
from dmd.core.db import engine, new_id
from dmd.core.errors import Conflict, DomainError, Forbidden, NotFound, Unauthorized
from dmd.modules.org import contract as org

from .models import Account, Grant, LoginLog, Role, SessionRow, Setting

_hasher = PasswordHasher()
_DUMMY = _hasher.hash("dmd-dummy-password")   # чтобы ответ на неизвестный логин занимал то же время


@dataclass
class Principal:
    account: Account
    session: SessionRow
    grants: list[tuple[Grant, Role]]

    @property
    def actor_id(self) -> str:
        return self.account.id


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def check_password_policy(password: str) -> None:
    if len(password) < settings.password_min_length or not re.search(r"[A-Za-zА-Яа-я]", password) or not re.search(r"\d", password):
        raise DomainError("password.weak", f"Пароль слишком простой. Нужно не меньше {settings.password_min_length} символов, буквы и цифры.", min_length=settings.password_min_length)


def active_grants(db: Session, account_id: str) -> list[tuple[Grant, Role]]:
    rows = db.execute(select(Grant, Role).join(Role, Role.code == Grant.role_code).where(Grant.account_id == account_id, Grant.active.is_(True)).order_by(Grant.created_at))
    return [(g, r) for g, r in rows]


def _log(db: Session, login: str, account_id: str | None, ip: str | None, ok: bool, reason: str) -> None:
    db.add(LoginLog(id=new_id(), ts=clock.now(), login=login[:80], account_id=account_id, ip=ip, ok=ok, reason=reason))


def totp_enrolment(acc: Account) -> dict:
    return {"totp_secret": acc.totp_secret, "totp_uri": pyotp.TOTP(acc.totp_secret).provisioning_uri(name=acc.login, issuer_name="Platforma")}


# ── Настройки доступа (раздел админ-панели «Kirish sozlamalari») ──

def _setting(db: Session, key: str, default):
    row = db.get(Setting, key)
    return row.value["v"] if row else default


def test_login_enabled(db: Session) -> bool:
    """Вход выбором роли. Значение из панели; пока не задано — из переменной окружения DMD_TEST_LOGIN (по умолчанию выключено)."""
    return bool(_setting(db, "test_login", settings.test_login))


def set_test_login(db: Session, actor: events.Actor, enabled: bool) -> None:
    old = test_login_enabled(db)
    row = db.get(Setting, "test_login") or Setting(key="test_login")
    row.value, row.updated_by, row.updated_at = {"v": bool(enabled)}, actor.account_id, clock.now()
    db.add(row)
    db.flush()
    events.publish(db, events.Event("identity.access.changed", {"what": "test_login", "from": old, "to": bool(enabled)}, None, "access:test_login"), actor)


def patient_cabinet_enabled(db: Session) -> bool:
    """Кабинет пациента в испытательном режиме: самостоятельная регистрация вымышленных пациентов. Выключен, пока администратор не включит."""
    return bool(_setting(db, "patient_cabinet", False))


def set_patient_cabinet(db: Session, actor: events.Actor, enabled: bool) -> None:
    old = patient_cabinet_enabled(db)
    row = db.get(Setting, "patient_cabinet") or Setting(key="patient_cabinet")
    row.value, row.updated_by, row.updated_at = {"v": bool(enabled)}, actor.account_id, clock.now()
    db.add(row)
    db.flush()
    events.publish(db, events.Event("identity.access.changed", {"what": "patient_cabinet", "from": old, "to": bool(enabled)}, None, "access:patient_cabinet"), actor)


def create_patient_account(db: Session, actor: events.Actor, *, patient_id: str, display_name: str, node_id: str, login_hint: str) -> Account:
    """Учётная запись пациента: без пароля (вход — через кабинет по подтверждению личности), роль «Пациент» в учреждении прикрепления."""
    acc = Account(id=new_id(), login=_free_login(db, login_hint), display_name=display_name, person_id=None, enabled=False, must_change_password=False, created_at=clock.now())
    db.add(acc)
    db.flush()
    grant(db, actor, acc, "role.patient", node_id, "service", patient_id)
    return acc


def open_session(db: Session, *, account_id: str, ip: str | None) -> str:
    """Сессия пациента после того, как кабинет проверил его личность. Токен — в куку."""
    acc = db.get(Account, account_id)
    if not acc or not acc.enabled:
        raise LoginFailed("auth.inactive", "Учётная запись пациента недоступна.")
    now = clock.now()
    token = secrets.token_urlsafe(32)
    db.add(SessionRow(id=new_id(), token_hash=_token_hash(token), account_id=acc.id, created_at=now, last_seen=now, expires_at=now + timedelta(days=settings.session_remember_days),
                      remember=True, twofa_ok=True, ip=ip, test_login=False))
    _log(db, acc.login, acc.id, ip, True, "patient_cabinet")
    return token


def role_switches(db: Session) -> list[dict]:
    """Роли и их свойства входа: обязательный пароль, обязательный второй фактор."""
    return [{"code": r.code, "title": r.title, "requires_password": r.requires_password, "requires_2fa": r.requires_2fa, "service": r.service, "version": r.version}
            for r in db.scalars(select(Role).order_by(Role.code))]


def picker_roles(db: Session) -> list[dict]:
    """Какие роли есть в какой точке структуры — для входа выбором роли (только в режиме испытаний).

    Учётные записи, у которых есть роль с requires_password (администратор Платформы), в список не попадают.
    """
    protected = set(db.scalars(select(Grant.account_id).join(Role, Role.code == Grant.role_code).where(Grant.active.is_(True), Role.requires_password.is_(True))))
    rows = db.execute(select(Grant, Role, Account).join(Role, Role.code == Grant.role_code).join(Account, Account.id == Grant.account_id)
                      .where(Grant.active.is_(True), Account.enabled.is_(True)).order_by(Grant.created_at)).all()
    paths: dict[str | None, list[dict]] = {}
    out = []
    for g, r, a in rows:
        if a.id in protected:
            continue
        if g.node_id not in paths:
            chain = [org.node_info(db, n) for n in reversed(org.ancestors(db, g.node_id))] if g.node_id else []
            paths[g.node_id] = [{"id": n["id"], "name": n["name"], "type": n["type"]} for n in chain]
        out.append({"grant_id": g.id, "account_id": a.id, "person": a.display_name, "role_code": r.code, "role_title": r.title, "path": paths[g.node_id]})
    return sorted(out, key=lambda x: ([p["name"] for p in x["path"]], x["role_title"].get("ru", ""), x["person"]))


def login_as_role(db: Session, *, account_id: str, ip: str | None) -> str:
    """Сессия без пароля. Возвращает токен. Только при DMD_TEST_LOGIN=1 и только для учётных записей без роли с requires_password."""
    if not test_login_enabled(db):
        raise NotFound("auth.test_login_off", "Вход выбором роли выключен.")
    acc = db.get(Account, account_id)
    grants = active_grants(db, account_id) if acc else []
    if not acc or not acc.enabled or not grants:
        raise LoginFailed("auth.inactive", "У этой учётной записи нет действующей роли.")
    if any(r.requires_password for _, r in grants):
        _log(db, acc.login, acc.id, ip, False, "password_required")
        raise Forbidden("auth.password_required", "Эта роль входит только по логину и паролю.")
    now = clock.now()
    token = secrets.token_urlsafe(32)
    db.add(SessionRow(id=new_id(), token_hash=_token_hash(token), account_id=acc.id, created_at=now, last_seen=now, expires_at=now + timedelta(hours=12),
                      remember=True, twofa_ok=True, ip=ip, test_login=True))
    _log(db, acc.login, acc.id, ip, True, "test_login")
    events.publish(db, events.Event("identity.test_login", {"login": acc.login}, None, f"account:{acc.id}"), events.Actor(acc.id, ip))
    return token


class LoginFailed(Unauthorized):
    """Отказ во входе. Запись в журнале входов должна сохраниться, поэтому обработчик фиксирует транзакцию, а не откатывает."""


def login(db: Session, *, login: str, password: str, code: str | None, remember: bool, ip: str | None) -> tuple[str, dict]:
    """Возвращает (токен сессии, ответ). Причину отказа пользователю не раскрываем подробнее, чем нужно, но в журнал пишем точно."""
    now = clock.now()
    acc = db.scalar(select(Account).where(Account.login == login.strip().lower()))
    if not acc or not acc.password_hash:
        try:
            _hasher.verify(_DUMMY, password)
        except VerifyMismatchError:
            pass
        _log(db, login, None, ip, False, "unknown_login")
        raise LoginFailed("auth.invalid", "Неверный логин или пароль.")
    if acc.locked_until and acc.locked_until > now:
        _log(db, login, acc.id, ip, False, "locked")
        raise LoginFailed("auth.locked", "Слишком много неудачных попыток. Вход закрыт на время; обратитесь к администратору учреждения или повторите позже.",
                          until=acc.locked_until.isoformat())
    try:
        _hasher.verify(acc.password_hash, password)
    except VerifyMismatchError:
        acc.failed_attempts += 1
        if acc.failed_attempts >= settings.lock_after_failures:
            acc.locked_until, acc.failed_attempts = now + timedelta(minutes=settings.lock_minutes), 0
            events.publish(db, events.Event("identity.account.locked", {"login": acc.login}, None, f"account:{acc.id}"), events.Actor(None, ip))
        _log(db, login, acc.id, ip, False, "bad_password")
        raise LoginFailed("auth.invalid", "Неверный логин или пароль.")
    grants = active_grants(db, acc.id)
    if not acc.enabled or not grants:
        # Учётная запись без подтверждённого назначения не работает (ТЗ 5.1).
        _log(db, login, acc.id, ip, False, "inactive")
        raise LoginFailed("auth.inactive", "Учётная запись не активна: нет подтверждённого назначения. Обратитесь в службу управления персоналом.")
    needs_2fa = any(r.requires_2fa for _, r in grants)
    twofa_ok, extra = True, {}
    if needs_2fa and acc.totp_confirmed:
        if not code:
            _log(db, login, acc.id, ip, False, "totp_required")
            raise LoginFailed("auth.totp_required", "Введите код из приложения-аутентификатора.")
        if not pyotp.TOTP(acc.totp_secret).verify(code, valid_window=1, for_time=now):
            _log(db, login, acc.id, ip, False, "bad_totp")
            raise LoginFailed("auth.totp_invalid", "Код не подошёл. Проверьте время на телефоне и введите новый код.")
    elif needs_2fa:
        # Второй фактор обязателен для администраторов и ролей конструктора (ТЗ 4.1): до подключения сессия ограничена.
        if not acc.totp_secret:
            acc.totp_secret = pyotp.random_base32()
        twofa_ok = False
        extra = totp_enrolment(acc)
    acc.failed_attempts, acc.locked_until = 0, None
    token = secrets.token_urlsafe(32)
    lifetime = timedelta(days=settings.session_remember_days) if remember else timedelta(hours=12)
    db.add(SessionRow(id=new_id(), token_hash=_token_hash(token), account_id=acc.id, created_at=now, last_seen=now, expires_at=now + lifetime,
                      remember=remember, twofa_ok=twofa_ok, ip=ip))
    _log(db, login, acc.id, ip, True, "ok")
    status = "enroll_2fa" if not twofa_ok else "change_password" if acc.must_change_password else "ok"
    return token, {"status": status, **extra}


def resolve(db: Session, token: str | None) -> Principal:
    """Сессия по токену. Бездействие дольше срока роли завершает сессию (ТЗ 4.1)."""
    if not token:
        raise Unauthorized("auth.required", "Войдите в систему.")
    now = clock.now()
    s = db.scalar(select(SessionRow).where(SessionRow.token_hash == _token_hash(token)))
    if not s or s.ended_at:
        raise Unauthorized("auth.required", "Войдите в систему.")
    acc = db.get(Account, s.account_id)
    grants = active_grants(db, acc.id)
    idle = min([r.idle_minutes for _, r in grants if r.idle_minutes] or [settings.session_idle_minutes])
    expired = now > s.expires_at or (not s.remember and now - s.last_seen > timedelta(minutes=idle))
    if expired or not acc.enabled or not grants:
        s.ended_at = now
        db.commit()
        raise Unauthorized("auth.session_expired", "Сессия завершена. Войдите снова — незавершённый ввод сохранён.")
    if now - s.last_seen >= TOUCH_EVERY:
        _touch(s.id, now)
    return Principal(acc, s, grants)


TOUCH_EVERY = timedelta(seconds=30)


def _touch(session_id: str, now) -> None:
    """Отметка активности — своей короткой транзакцией, а не транзакцией запроса.

    Иначе долгий запрос (загрузка демо, отчёт) держит строку сессии заблокированной до конца, и все остальные запросы того же
    пользователя ждут его минутами. Строка занята — отметку пропускаем: она нужна только для срока бездействия, а он — минуты.
    """
    try:
        with engine.begin() as cx:
            cx.execute(text("SET LOCAL lock_timeout = '300ms'"))
            cx.execute(update(SessionRow).where(SessionRow.id == session_id, SessionRow.last_seen < now).values(last_seen=now))
    except OperationalError:
        pass


def logout(db: Session, p: Principal) -> None:
    p.session.ended_at = clock.now()


def end_sessions(db: Session, account_id: str) -> None:
    db.execute(update(SessionRow).where(SessionRow.account_id == account_id, SessionRow.ended_at.is_(None)).values(ended_at=clock.now()))


def confirm_2fa(db: Session, p: Principal, code: str) -> None:
    if not p.account.totp_secret or not pyotp.TOTP(p.account.totp_secret).verify(code, valid_window=1, for_time=clock.now()):
        raise DomainError("auth.totp_invalid", "Код не подошёл. Проверьте время на телефоне и введите новый код.")
    p.account.totp_confirmed, p.session.twofa_ok = True, True
    events.publish(db, events.Event("identity.account.2fa_enabled", {}, None, f"account:{p.account.id}"), events.Actor(p.account.id, p.session.ip))


def change_password(db: Session, p: Principal, old: str, new: str) -> None:
    try:
        _hasher.verify(p.account.password_hash, old)
    except VerifyMismatchError:
        raise DomainError("password.wrong_old", "Текущий пароль введён неверно.")
    check_password_policy(new)
    if old == new:
        raise DomainError("password.same", "Новый пароль совпадает со старым. Придумайте другой.")
    p.account.password_hash, p.account.must_change_password = _hasher.hash(new), False
    events.publish(db, events.Event("identity.account.password_changed", {}, None, f"account:{p.account.id}"), events.Actor(p.account.id, p.session.ip))


# ── Права ──

def _has(role: Role, permission: str) -> bool:
    return "*" in role.permissions or permission in role.permissions or permission.split(".")[0] + ".*" in role.permissions


def can(db: Session, p: Principal, permission: str, node_id: str | None) -> bool:
    """Право = действие над объектом в области (ТЗ 4.2). Область — узел, в котором выдана роль, и всё под ним."""
    chain = set(org.ancestors(db, node_id)) if node_id else set()
    return any(_has(r, permission) and (g.node_id is None or g.node_id in chain) for g, r in p.grants)


def require(db: Session, p: Principal, permission: str, node_id: str | None) -> None:
    if not can(db, p, permission, node_id):
        raise Forbidden("access.denied", "У вашей должности нет права на это действие в этом подразделении.", permission=permission)


def scope_nodes(db: Session, p: Principal, permission: str) -> list[str] | None:
    """Узлы, где у пользователя есть право. None — вся платформа. Нет права нигде — ошибка."""
    roots = [g.node_id for g, r in p.grants if _has(r, permission)]
    if not roots:
        raise Forbidden("access.denied", "У вашей должности нет права на это действие.", permission=permission)
    if None in roots:
        return None
    return sorted({n for root in roots for n in org.subtree(db, root)})


# ── Учётные записи и роли ──

_TR = str.maketrans({"ʻ": "", "ʼ": "", "'": "", "‘": "", "’": "", " ": ".", "-": ""})


def _free_login(db: Session, hint: str) -> str:
    base = re.sub(r"[^a-z0-9.]", "", hint.lower().translate(_TR)).strip(".")[:40] or "user"
    login, n = base, 1
    while db.scalar(select(Account.id).where(Account.login == login)):
        n += 1
        login = f"{base}{n}"
    return login


def ensure_account(db: Session, *, person_id: str | None, display_name: str, login_hint: str) -> Account:
    acc = db.scalar(select(Account).where(Account.person_id == person_id)) if person_id else None
    if not acc:
        acc = Account(id=new_id(), login=_free_login(db, login_hint), display_name=display_name, person_id=person_id, enabled=False, created_at=clock.now())
        db.add(acc)
        db.flush()
    return acc


def grant(db: Session, actor: events.Actor, account: Account, role_code: str, node_id: str | None, source: str, source_id: str | None) -> Grant:
    if not db.get(Role, role_code):
        raise DomainError("access.unknown_role", f"Роли «{role_code}» нет. Роли задаются описаниями role.*.")
    g = Grant(id=new_id(), account_id=account.id, role_code=role_code, node_id=node_id, source=source, source_id=source_id, active=True, created_at=clock.now())
    db.add(g)
    account.enabled = True
    db.flush()
    events.publish(db, events.Event("identity.grant.created", {"account_id": account.id, "login": account.login, "role": role_code, "source": source}, node_id, f"account:{account.id}"), actor)
    return g


def revoke_by_source(db: Session, actor: events.Actor, source_id: str) -> None:
    for g in db.scalars(select(Grant).where(Grant.source_id == source_id, Grant.active.is_(True))):
        g.active = False
        db.flush()
        events.publish(db, events.Event("identity.grant.revoked", {"account_id": g.account_id, "role": g.role_code}, g.node_id, f"account:{g.account_id}"), actor)
        if not active_grants(db, g.account_id):
            # Последнее назначение окончено — учётная запись выключается, сессии завершаются (ТЗ 5.5, п. 4).
            db.get(Account, g.account_id).enabled = False
            end_sessions(db, g.account_id)
            events.publish(db, events.Event("identity.account.disabled", {}, g.node_id, f"account:{g.account_id}"), actor)


def reset_password(db: Session, actor: events.Actor, account_id: str) -> tuple[Account, str]:
    """Сброс пароля администратором (ТЗ 4.1): выдаётся временный пароль, при первом входе его обязаны сменить."""
    acc = db.get(Account, account_id)
    if not acc:
        raise NotFound("account.not_found", "Учётная запись не найдена.")
    temp = secrets.token_urlsafe(9) + "7a"
    acc.password_hash, acc.must_change_password, acc.failed_attempts, acc.locked_until = _hasher.hash(temp), True, 0, None
    end_sessions(db, acc.id)
    events.publish(db, events.Event("identity.account.password_reset", {"login": acc.login}, None, f"account:{acc.id}"), actor)
    return acc, temp


def account_labels(db: Session, ids: list[str]) -> dict[str, dict]:
    rows = db.scalars(select(Account).where(Account.id.in_(ids))) if ids else []
    return {a.id: {"login": a.login, "display_name": a.display_name} for a in rows}


def account_nodes(db: Session, account_id: str) -> list[str | None]:
    return [g.node_id for g, _ in active_grants(db, account_id)]


def create_platform_admin(db: Session, login: str, password: str, display_name: str) -> Account:
    """Первый администратор Платформы — единственная учётная запись, которая создаётся не через назначение (ТЗ 5.1)."""
    check_password_policy(password)
    if db.scalar(select(Account.id).where(Account.login == login.lower())):
        raise Conflict("account.exists", f"Учётная запись «{login}» уже есть.")
    acc = Account(id=new_id(), login=login.lower(), display_name=display_name, password_hash=_hasher.hash(password), enabled=True,
                  must_change_password=False, created_at=clock.now())
    db.add(acc)
    db.flush()
    grant(db, events.Actor.system(), acc, "role.platform_admin", None, "service", None)
    return acc


# ── Подписки на события соседей ──

@events.subscribe("registry.description.published")
def _on_description(db: Session, e: events.Event, actor: events.Actor) -> None:
    if e.payload["kind"] != "role":
        return
    c = e.payload["content"]
    role = db.get(Role, c["code"]) or Role(code=c["code"])
    role.title, role.permissions, role.version = c["title"], c["permissions"], c["version"]
    role.requires_2fa, role.idle_minutes = c.get("requires_2fa", False), c.get("idle_minutes")
    role.workplace, role.service = c.get("workplace"), c.get("service", False)
    role.requires_password = c.get("requires_password", False)
    db.add(role)
    db.flush()


@events.subscribe("staff.assignment.approved")
def _on_approved(db: Session, e: events.Event, actor: events.Actor) -> None:
    """Руководитель подтвердил назначение — учётная запись создаётся и включается с ролью должности (ТЗ 5.5, п. 3)."""
    pl = e.payload
    if not pl["role_code"]:      # должность без роли в системе (младший персонал) — учётная запись не нужна
        return
    acc = ensure_account(db, person_id=pl["person_id"], display_name=pl["person_name"], login_hint=pl["login_hint"])
    grant(db, actor, acc, pl["role_code"], pl["scope_node_id"], "position", pl["assignment_id"])


@events.subscribe("staff.assignment.ended")
def _on_ended(db: Session, e: events.Event, actor: events.Actor) -> None:
    revoke_by_source(db, actor, e.payload["assignment_id"])


@events.subscribe("staff.position.role_changed")
def _on_role_changed(db: Session, e: events.Event, actor: events.Actor) -> None:
    """Норматив сменил роль должности (например, «Врач УЗИ»: функциональная диагностика → кабинет УЗИ): действующие доступы
    работников на этой должности получают новую роль. Роль должна уже существовать (описание role.* опубликовано)."""
    pl = e.payload
    if not db.get(Role, pl["new"]):
        return
    for g in db.scalars(select(Grant).where(Grant.source == "position", Grant.source_id.in_(pl["assignment_ids"]), Grant.active.is_(True), Grant.role_code == pl["old"])):
        g.role_code = pl["new"]
        events.publish(db, events.Event("identity.grant.role_changed", {"account_id": g.account_id, "from": pl["old"], "to": pl["new"]}, g.node_id, f"account:{g.account_id}"), actor)
    db.flush()
