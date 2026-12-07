"""Речь для голосового помощника (ТЗ 7.3, шаг 4): синтез вопроса и распознавание ответа на узбекском и русском.

Провайдер не зашит: адреса и ключ — в окружении, чтобы подключить узбекский сервис (Muxlisa — UZINFOCOM, Aisha и др.) или свой сервер
в Узбекистане без правки кода. Данные пациента — голос — уходят только туда, куда указывает DMD_STT_URL (ТЗ 9.1: серверы в Узбекистане).
Без настроек речь выключена: бот работает текстом и кнопками, голосовые ответы просит продублировать кнопкой.

Окружение:
  DMD_STT_URL         POST multipart: поле DMD_STT_FIELD (audio) — файл OGG/Opus из Telegram, поле DMD_STT_LANG_FIELD (language) — uz/ru
  DMD_STT_TEXT_KEY    путь к тексту в ответе JSON через точку (text; например result.text)
  DMD_STT_CONF_KEY    путь к уверенности 0–1, если сервис её даёт (иначе уверенность не учитывается)
  DMD_TTS_URL         POST JSON {DMD_TTS_TEXT_FIELD: текст, DMD_TTS_LANG_FIELD: язык}; ответ — аудио (по Content-Type)
                      или JSON со ссылкой на аудио по пути DMD_TTS_AUDIO_KEY
  DMD_SPEECH_AUTH     заголовок авторизации целиком, например «X-Api-Key: …» или «Authorization: Bearer …»
Сетевые вызовы к конкретным сервисам в этой среде не проверялись: доступа к ним нет. Формат запросов сверить с документацией сервиса.
"""
import hashlib
import json
import logging
import os
import urllib.request
import uuid

log = logging.getLogger("dmd.speech")
_tts_cache: dict[str, tuple[bytes, str]] = {}


def _env(k: str, default: str = "") -> str:
    return os.environ.get(k, default).strip()


def _headers() -> dict:
    a = _env("DMD_SPEECH_AUTH")
    if ":" in a:
        k, v = a.split(":", 1)
        return {k.strip(): v.strip()}
    return {}


def _dig(obj, path: str):
    for k in path.split("."):
        if isinstance(obj, list) and k.isdigit():
            obj = obj[int(k)] if int(k) < len(obj) else None
        elif isinstance(obj, dict):
            obj = obj.get(k)
        else:
            return None
    return obj


def enabled() -> dict:
    return {"stt": bool(_env("DMD_STT_URL")), "tts": bool(_env("DMD_TTS_URL"))}


def tts(text: str, lang: str) -> tuple[bytes, str] | None:
    """Аудио вопроса (байты, mime). Одинаковые вопросы не синтезируются повторно."""
    url = _env("DMD_TTS_URL")
    if not url or not text:
        return None
    key = hashlib.sha1(f"{lang}:{text}".encode()).hexdigest()
    if key in _tts_cache:
        return _tts_cache[key]
    try:
        body = json.dumps({_env("DMD_TTS_TEXT_FIELD", "text"): text, _env("DMD_TTS_LANG_FIELD", "language"): lang}).encode()
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json", **_headers()})
        with urllib.request.urlopen(req, timeout=30) as r:      # noqa: S310 — адрес из настроек администратора
            ctype, raw = r.headers.get("Content-Type", ""), r.read()
        if "json" in ctype:
            link = _dig(json.loads(raw), _env("DMD_TTS_AUDIO_KEY", "audio_url"))
            if not link:
                return None
            with urllib.request.urlopen(link, timeout=30) as r:      # noqa: S310
                ctype, raw = r.headers.get("Content-Type", "audio/mpeg"), r.read()
        out = (raw, ctype.split(";")[0] or "audio/mpeg")
        if len(_tts_cache) < 500:
            _tts_cache[key] = out
        return out
    except Exception as e:  # noqa: BLE001
        log.warning("tts: %s", e)
        return None


def stt(audio: bytes, mime: str, lang: str) -> tuple[str, float | None] | None:
    """Текст голосового ответа и уверенность сервиса (если есть). Сбой — None: бот попросит ответить кнопкой."""
    url = _env("DMD_STT_URL")
    if not url or not audio:
        return None
    try:
        b = uuid.uuid4().hex
        field, lf = _env("DMD_STT_FIELD", "audio"), _env("DMD_STT_LANG_FIELD", "language")
        body = (f'--{b}\r\nContent-Disposition: form-data; name="{lf}"\r\n\r\n{lang}\r\n'.encode()
                + f'--{b}\r\nContent-Disposition: form-data; name="{field}"; filename="answer.ogg"\r\nContent-Type: {mime}\r\n\r\n'.encode()
                + audio + f"\r\n--{b}--\r\n".encode())
        req = urllib.request.Request(url, data=body, headers={"Content-Type": f"multipart/form-data; boundary={b}", **_headers()})
        with urllib.request.urlopen(req, timeout=60) as r:      # noqa: S310
            out = json.loads(r.read())
        text = _dig(out, _env("DMD_STT_TEXT_KEY", "text"))
        conf = _dig(out, _env("DMD_STT_CONF_KEY")) if _env("DMD_STT_CONF_KEY") else None
        return (str(text), float(conf) if isinstance(conf, (int, float)) else None) if text else None
    except Exception as e:  # noqa: BLE001
        log.warning("stt: %s", e)
        return None
