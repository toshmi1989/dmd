"""Telegram: проверка подписи WebApp (initData) и отправка уведомлений ботом.

Токен бота — из настроек администратора (через set_token_source), иначе из окружения (DMD_TG_BOT_TOKEN); без него привязка и отправка выключены, остальное работает. Подпись проверяется по документации Telegram
(secret = HMAC_SHA256("WebAppData", token); hash = HMAC_SHA256(secret, отсортированные пары key=value через перевод строки)).
Сетевой вызов к api.telegram.org в этой среде не проверялся: сеть закрыта.
"""
import hashlib
import hmac
import json
import logging
import os
import threading
import urllib.parse
import urllib.request

log = logging.getLogger("dmd.tg")


SOURCE: dict = {"token": None}       # откуда брать токен: модуль care ставит чтение из настроек администратора (care/voice_config.py)


def token() -> str:
    if SOURCE["token"]:
        try:
            return (SOURCE["token"]() or "").strip()
        except Exception:  # noqa: BLE001
            log.warning("telegram token source failed")
    return os.environ.get("DMD_TG_BOT_TOKEN", "").strip()


def set_token_source(fn) -> None:
    SOURCE["token"] = fn


def verify_init_data(init_data: str, bot_token: str) -> dict | None:
    """Разобранные данные WebApp, если подпись верна; иначе None."""
    pairs = dict(urllib.parse.parse_qsl(init_data, keep_blank_values=True))
    got = pairs.pop("hash", "")
    if not got or not bot_token:
        return None
    check = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    if not hmac.compare_digest(hmac.new(secret, check.encode(), hashlib.sha256).hexdigest(), got):
        return None
    if "user" in pairs:
        pairs["user"] = json.loads(pairs["user"])
    return pairs


def send(chat_id: str, text: str) -> None:
    """Отправка в фоне: сбой Telegram не должен ронять запрос пациента."""
    t = token()
    if not t or not chat_id:
        return

    def go() -> None:
        try:
            body = urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode()
            urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{t}/sendMessage", data=body), timeout=8).read()
        except Exception as e:  # noqa: BLE001
            log.warning("telegram: %s", e)
    threading.Thread(target=go, daemon=True).start()


# ── Бот как собеседник (ТЗ 7.3, пилот голосового помощника): кнопки, голосовые сообщения, приём ответов ──
# Звонок ботом в Telegram невозможен: в Bot API нет звонков (только у пользовательских аккаунтов через MTProto).
# Поэтому пилот — голосовые сообщения в личке: бот присылает вопрос голосом и текстом, пациент отвечает кнопкой, текстом или голосом.

HANDLERS: list = []         # обработчики обновлений: модуль care регистрирует свой при импорте


def call(method: str, data: dict | None = None, files: dict | None = None, timeout: int = 15) -> dict | None:
    """Синхронный вызов Bot API. Без токена — None. files: {поле: (имя, байты, mime)} → multipart."""
    t = token()
    if not t:
        return None
    url = f"https://api.telegram.org/bot{t}/{method}"
    if files:
        import uuid
        b = uuid.uuid4().hex
        parts = []
        for k, v in (data or {}).items():
            parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        for k, (name, content, mime) in files.items():
            parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"; filename="{name}"\r\nContent-Type: {mime}\r\n\r\n'.encode() + content + b"\r\n")
        body, ctype = b"".join(parts) + f"--{b}--\r\n".encode(), f"multipart/form-data; boundary={b}"
    else:
        body, ctype = json.dumps(data or {}).encode(), "application/json"
    req = urllib.request.Request(url, data=body, headers={"Content-Type": ctype})
    with urllib.request.urlopen(req, timeout=timeout) as r:      # noqa: S310 — адрес фиксирован
        out = json.loads(r.read())
    return out.get("result") if out.get("ok") else None


class Bot:
    """Отправка в чат. В тестах подменяется записывающим двойником (care.survey.BOT)."""

    def text(self, chat_id: str, text: str, buttons: list[list[tuple[str, str]]] | None = None) -> None:
        data: dict = {"chat_id": chat_id, "text": text}
        if buttons:
            data["reply_markup"] = {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in row] for row in buttons]}
        self._safe("sendMessage", data)

    def voice(self, chat_id: str, audio: bytes, mime: str) -> None:
        """OGG/Opus — голосовое сообщение; другой формат (mp3, wav) — аудиофайл."""
        if "ogg" in mime or "opus" in mime:
            self._safe("sendVoice", {"chat_id": chat_id}, {"voice": ("q.ogg", audio, mime)})
        else:
            self._safe("sendAudio", {"chat_id": chat_id}, {"audio": ("q." + mime.split("/")[-1].replace("mpeg", "mp3"), audio, mime)})

    def webapp(self, chat_id: str, text: str, label: str, url: str) -> None:
        """Сообщение с кнопкой, открывающей кабинет пациента внутри Telegram (WebApp)."""
        self._safe("sendMessage", {"chat_id": chat_id, "text": text, "reply_markup": {"inline_keyboard": [[{"text": label, "web_app": {"url": url}}]]}})

    def ack(self, callback_id: str) -> None:
        self._safe("answerCallbackQuery", {"callback_query_id": callback_id})

    def file(self, file_id: str) -> bytes | None:
        """Голосовое сообщение пациента (OGG/Opus) — для распознавания."""
        info = self._safe("getFile", {"file_id": file_id})
        if not info or not info.get("file_path"):
            return None
        try:
            with urllib.request.urlopen(f"https://api.telegram.org/file/bot{token()}/{info['file_path']}", timeout=20) as r:      # noqa: S310
                return r.read()
        except Exception as e:  # noqa: BLE001
            log.warning("telegram file: %s", e)
            return None

    def _safe(self, method: str, data: dict, files: dict | None = None):
        try:
            return call(method, data, files)
        except Exception as e:  # noqa: BLE001
            log.warning("telegram %s: %s", method, e)
            return None


def set_menu(url: str, label: str) -> bool:
    """Кнопка меню чата у всех пользователей бота — открывает кабинет (как в прототипе DMED: «/start» и меню)."""
    try:
        return bool(call("setChatMenuButton", {"menu_button": {"type": "web_app", "text": label, "web_app": {"url": url}}}))
    except Exception as e:  # noqa: BLE001
        log.warning("telegram menu: %s", _err(e))
        return False


def dispatch(update: dict) -> None:
    """Обновление Telegram (из опроса getUpdates или вебхука) — каждому зарегистрированному обработчику."""
    for h in HANDLERS:
        try:
            h(update)
        except Exception:  # noqa: BLE001
            log.exception("telegram handler")


POLL: dict = {"ok_at": None, "error": "", "updates": 0}       # для проверки бота на экране администратора


def _err(e: Exception) -> str:
    import urllib.error
    if isinstance(e, urllib.error.HTTPError):
        try:
            return f"HTTP {e.code}: {json.loads(e.read()).get('description', '')}"[:300]
        except Exception:  # noqa: BLE001
            return f"HTTP {e.code} {e.reason}"
    return f"{type(e).__name__}: {e}"[:300]


def poll_forever(stop, enabled=lambda: True) -> None:
    """Длинный опрос getUpdates: серверу не нужен открытый адрес для вебхука. stop — threading.Event;
    enabled() — включён ли опрос сейчас (администратор может включить и выключить без перезапуска).
    Если у бота остался вебхук (Telegram отвечает 409 на getUpdates), снимаем его: администратор выбрал опрос."""
    import time
    import urllib.error
    offset = 0
    while not stop.is_set():
        if not enabled() or not token():
            stop.wait(15)
            continue
        try:
            ups = call("getUpdates", {"offset": offset, "timeout": 25, "allowed_updates": ["message", "callback_query"]}, timeout=35) or []
            POLL.update(ok_at=time.time(), error="")
        except urllib.error.HTTPError as e:
            POLL["error"] = _err(e)
            if e.code == 409:
                log.warning("telegram poll: у бота вебхук — снимаю, чтобы работал опрос")
                try:
                    call("deleteWebhook", {"drop_pending_updates": False})
                except Exception as e2:  # noqa: BLE001
                    POLL["error"] = _err(e2)
            log.warning("telegram poll: %s", POLL["error"])
            stop.wait(5)
            continue
        except Exception as e:  # noqa: BLE001
            POLL["error"] = _err(e)
            log.warning("telegram poll: %s", POLL["error"])
            stop.wait(5)
            continue
        POLL["updates"] += len(ups)
        for u in ups:
            offset = max(offset, u["update_id"] + 1)
            dispatch(u)


def check(bot_name: str, polling: bool) -> dict:
    """Проверка бота для администратора: токен (getMe), вебхук (getWebhookInfo), опрос — и что из этого следует, понятными кодами."""
    import time
    out: dict = {"ok": False, "problems": []}
    if not token():
        out["problems"].append("no_token")
        return out
    try:
        me = call("getMe") or {}
    except Exception as e:  # noqa: BLE001
        out.update(error=_err(e))
        out["problems"].append("bad_token" if "401" in out["error"] or "404" in out["error"] else "unreachable")
        return out
    out["username"] = me.get("username")
    if bot_name and me.get("username") and bot_name.lstrip("@").lower() != me["username"].lower():
        out["problems"].append("name_mismatch")
    try:
        wh = call("getWebhookInfo") or {}
    except Exception as e:  # noqa: BLE001
        wh = {"last_error_message": _err(e)}
    out["webhook"] = {"url": wh.get("url") or "", "pending": wh.get("pending_update_count", 0), "error": wh.get("last_error_message") or ""}
    if polling:
        fresh = POLL["ok_at"] and time.time() - POLL["ok_at"] < 90
        out["poll"] = {"ok": bool(fresh), "error": POLL["error"], "updates": POLL["updates"]}
        if not fresh:
            out["problems"].append("poll_failing" if POLL["error"] else "poll_starting")
    elif not out["webhook"]["url"]:
        out["problems"].append("nothing_receives")
    elif out["webhook"]["error"]:
        out["problems"].append("webhook_error")
    out["ok"] = not out["problems"]
    return out
