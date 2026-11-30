"""Telegram: проверка подписи WebApp (initData) и отправка уведомлений ботом.

Токен бота — только из окружения (DMD_TG_BOT_TOKEN); без него привязка и отправка выключены, остальное работает. Подпись проверяется по документации Telegram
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


def token() -> str:
    return os.environ.get("DMD_TG_BOT_TOKEN", "").strip()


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
