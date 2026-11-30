"""Вход и доступ (ТЗ, раздел 4)."""
from datetime import timedelta

import pyotp
from conftest import ADMIN_PASSWORD, T0, Api, require_2fa, totp_now

from dmd.core import clock
from dmd.core.config import settings


def test_no_second_factor_by_default(district):
    """Решение заказчика (30.11.2026): вход — логин и пароль, кодов аутентификатора нет ни у администратора, ни у руководителя."""
    api = Api()
    assert api.login("admin", ADMIN_PASSWORD)["status"] == "ok"
    assert api.get("/api/auth/me")["pending"] is None
    head = Api()
    assert head.login(district["head_login"], "Yangi-parol-2026")["status"] == "ok"


def test_login_requires_right_password_and_logs_attempts(admin):
    api = Api()
    assert api.login("admin", "wrong-password-1", 401)["code"] == "auth.invalid"
    assert api.login("nobody", "wrong-password-1", 401)["code"] == "auth.invalid"      # не раскрываем, есть ли такой логин
    log = admin.get("/api/login-log")
    assert {(r["login"], r["reason"]) for r in log if not r["ok"]} == {("nobody", "unknown_login"), ("admin", "bad_password")}
    assert all(r["ip"] and r["ts"] for r in log)


def test_second_factor_is_mandatory_for_admin_when_the_role_asks_for_it(admin):
    """Возможность сохранена как свойство роли: включается в конструкторе новой версией роли, без правки кода."""
    require_2fa("role.platform_admin")
    admin.post("/api/auth/logout")
    api = Api()
    out = api.login("admin", ADMIN_PASSWORD)
    assert out["status"] == "enroll_2fa"
    api.post("/api/auth/2fa/confirm", code=pyotp.TOTP(out["totp_secret"]).at(clock.now()))
    api = Api()
    assert api.login("admin", ADMIN_PASSWORD, 401)["code"] == "auth.totp_required"
    assert api.login("admin", ADMIN_PASSWORD, 401, code="000000")["code"] == "auth.totp_invalid"
    assert api.login("admin", ADMIN_PASSWORD, code=totp_now("admin"))["status"] == "ok"
    assert api.get("/api/org/tree") == []


def test_session_without_confirmed_second_factor_is_limited(admin):
    require_2fa("role.platform_admin")
    api = Api()
    assert api.login("admin", ADMIN_PASSWORD)["status"] == "enroll_2fa"
    assert api.get("/api/auth/me")["pending"] == "enroll_2fa"
    assert api.get("/api/org/tree", 403)["code"] == "auth.2fa_enroll_required"


def test_lock_after_failed_attempts(admin):
    api = Api()
    for _ in range(settings.lock_after_failures):
        api.login("admin", "wrong-password-1", 401)
    assert api.login("admin", ADMIN_PASSWORD, 401)["code"] == "auth.locked"
    clock.set_now(T0 + timedelta(minutes=settings.lock_minutes + 1))
    assert api.login("admin", ADMIN_PASSWORD)["status"] == "ok"


def test_idle_session_ends(district):
    head = district["head"]
    clock.set_now(T0 + timedelta(minutes=settings.session_idle_minutes - 1))
    head.get("/api/auth/me")
    clock.set_now(clock.now() + timedelta(minutes=settings.session_idle_minutes + 1))
    assert head.get("/api/auth/me", 401)["code"] == "auth.session_expired"


def test_remember_me_survives_idle(district):
    api = Api()
    api.login(district["hr_login"], "Yangi-parol-2026", remember=True)
    clock.set_now(T0 + timedelta(days=2))
    assert api.get("/api/auth/me")["account"]["login"] == district["hr_login"]
    clock.set_now(T0 + timedelta(days=settings.session_remember_days + 1))
    api.get("/api/auth/me", 401)


def test_second_factor_can_be_required_for_the_department_head(district):
    require_2fa("role.dept_head")
    api = Api()
    out = api.login(district["head_login"], "Yangi-parol-2026")
    assert out["status"] == "enroll_2fa"
    api.post("/api/auth/2fa/confirm", code=pyotp.TOTP(out["totp_secret"]).at(clock.now()))
    api = Api()
    assert api.login(district["head_login"], "Yangi-parol-2026", 401)["code"] == "auth.totp_required"
    assert api.login(district["head_login"], "Yangi-parol-2026", code=totp_now(district["head_login"]))["status"] == "ok"


def test_logout_and_requests_without_session():
    assert Api().get("/api/auth/me", 401)["code"] == "auth.required"


def test_logout(district):
    head = district["head"]
    head.post("/api/auth/logout")
    head.get("/api/auth/me", 401)


def test_changing_request_needs_service_header(district):
    r = district["head"].c.post("/api/auth/logout", headers={"x-requested-with": ""})
    assert r.status_code == 401 and r.json()["code"] == "auth.csrf"


def test_password_policy_and_temporary_password(district):
    admin = district["admin"]
    me = district["hr"].get("/api/auth/me")["account"]
    temp = admin.post(f"/api/accounts/{me['id']}/reset-password")
    district["hr"].get("/api/auth/me", 401)                                  # сброс завершает старые сессии
    api = Api()
    assert api.login(temp["login"], temp["temporary_password"])["status"] == "change_password"
    assert api.get("/api/org/tree", 403)["code"] == "auth.password_change_required"
    assert api.post("/api/auth/password", 400, old=temp["temporary_password"], new="short1")["code"] == "password.weak"
    api.post("/api/auth/password", old=temp["temporary_password"], new="Boshqa-parol-77")
    assert api.get("/api/auth/me")["pending"] is None


def test_password_reset_only_inside_own_scope(district):
    admin_id = district["admin"].get("/api/auth/me")["account"]["id"]
    district["head"].post(f"/api/accounts/{admin_id}/reset-password", 403)
    hr_id = district["hr"].get("/api/auth/me")["account"]["id"]
    district["hr"].post(f"/api/accounts/{hr_id}/reset-password", 403)       # у кадров такого права нет
    assert "temporary_password" in district["head"].post(f"/api/accounts/{hr_id}/reset-password")
