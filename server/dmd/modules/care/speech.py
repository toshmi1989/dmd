"""Речь для голосового помощника (ТЗ 7.3, шаг 4): синтез вопроса и распознавание ответа на узбекском и русском — через сервис по HTTP.

Провайдер не зашит: адрес, имена полей и ключ задаёт администратор на экране «Ovozli yordamchi» (care/voice_config.py), чтобы подключить
узбекский сервис (Muxlisa — UZINFOCOM, Aisha и др.) или свой сервер в Узбекистане без правки кода (ТЗ 9.1).
Режим «browser» здесь не участвует: синтез и распознавание делает браузер ведущего имитацию звонка.

  stt_url        POST multipart: поле stt_field (audio) — файл ответа, поле stt_lang_field (language) — uz/ru
  stt_text_key   путь к тексту в ответе JSON через точку (text; например result.text)
  stt_conf_key   путь к уверенности 0–1, если сервис её даёт
  tts_url        POST JSON {tts_text_field: текст, tts_lang_field: язык}; ответ — аудио или JSON со ссылкой по пути tts_audio_key
  auth           заголовок авторизации целиком: «X-Api-Key: …» или «Authorization: Bearer …»
Сетевые вызовы к конкретным сервисам в среде разработки не проверялись: доступа к ним нет. Формат сверить с документацией сервиса.
"""
import hashlib
import json
import logging
import re
import threading
import urllib.request
import uuid

log = logging.getLogger("dmd.speech")
_tts_cache: dict[str, tuple[bytes, str]] = {}


KEYS = {"DMD_STT_URL": "stt_url", "DMD_STT_FIELD": "stt_field", "DMD_STT_LANG_FIELD": "stt_lang_field", "DMD_STT_TEXT_KEY": "stt_text_key",
        "DMD_STT_CONF_KEY": "stt_conf_key", "DMD_TTS_URL": "tts_url", "DMD_TTS_TEXT_FIELD": "tts_text_field", "DMD_TTS_LANG_FIELD": "tts_lang_field",
        "DMD_TTS_AUDIO_KEY": "tts_audio_key", "DMD_SPEECH_AUTH": "auth"}


def _cfg() -> dict:
    from .voice_config import get
    return get()["speech"]


def _env(k: str, default: str = "") -> str:
    """Значение настройки речи (имя — как у прежней переменной окружения). Адрес действует, только если режим — «http»."""
    c = _cfg()
    v = str(c.get(KEYS[k]) or "").strip()
    if k == "DMD_STT_URL" and c["stt"] != "http" or k == "DMD_TTS_URL" and c["tts"] != "http":
        return ""
    return v or default


def _headers() -> dict:
    a = _env("DMD_SPEECH_AUTH")
    if ":" in a:
        k, v = a.split(":", 1)
        return {k.strip(): v.strip()}
    return {"X-Api-Key": a} if a else {}          # вставили один ключ без имени заголовка — так ждёт Ovoz


def _dig(obj, path: str):
    for k in path.split("."):
        if isinstance(obj, list) and k.isdigit():
            obj = obj[int(k)] if int(k) < len(obj) else None
        elif isinstance(obj, dict):
            obj = obj.get(k)
        else:
            return None
    return obj


def engines() -> dict:
    """Каталог моделей сервиса речи (Ovoz: GET <адрес>/engines) — для выбора в настройках администратора. Без сервиса — пусто."""
    c = _cfg()
    base = next((re.sub(r"/(tts|stt)/?$", "", str(c.get(k) or "").strip()) for k in ("tts_url", "stt_url") if str(c.get(k) or "").strip()), "")
    if not base:
        return {"ok": False, "error": "no_url", "engines": []}
    try:
        req = urllib.request.Request(base.rstrip("/") + "/engines", headers=_headers())
        with urllib.request.urlopen(req, timeout=5) as r:      # noqa: S310 — адрес из настроек администратора
            j = json.loads(r.read())
        return {"ok": True, "base": base, "device": j.get("device"), "cuda": j.get("cuda"), "default": j.get("default") or {},
                "engines": [e for e in j.get("engines") or [] if isinstance(e, dict) and e.get("id")]}
    except Exception as e:  # noqa: BLE001 — не Ovoz или недоступен: админ вводит имя модели вручную
        log.info("engines: %s", e)
        return {"ok": False, "error": "unreachable", "base": base, "engines": []}


def enabled() -> dict:
    return {"stt": bool(_env("DMD_STT_URL")), "tts": bool(_env("DMD_TTS_URL"))}


LAST: dict = {}
_inflight: dict[str, threading.Lock] = {}
_inflight_lock = threading.Lock()


def warm(texts: list[str], lang: str, delay: float = 2.0) -> threading.Thread | None:
    """Озвучить фразы заранее в фоне (кеш платформы и диск сервиса). Пауза — чтобы первая реплика звонка не ждала очереди."""
    if not _env("DMD_TTS_URL") or not texts:
        return None

    def run():
        import time
        time.sleep(delay)
        for t in texts:
            tts(t, lang)
    th = threading.Thread(target=run, name="tts-warm", daemon=True)
    th.start()
    return th       # последняя ошибка сервиса по виду — для проверки на экране администратора


def _why(e: Exception) -> str:
    import urllib.error
    if isinstance(e, urllib.error.HTTPError):
        try:
            body = e.read()[:300].decode(errors="replace")
        except Exception:  # noqa: BLE001
            body = ""
        return f"HTTP {e.code} {e.reason}: {body}".strip()
    return f"{type(e).__name__}: {e}"[:300]


def tts(text: str, lang: str, fresh: bool = False) -> tuple[bytes, str] | None:
    """Аудио вопроса (байты, mime). Одинаковые вопросы не синтезируются повторно (fresh — мимо кеша, для проверки)."""
    url = _env("DMD_TTS_URL")
    if not url or not text:
        return None
    engine = str(_cfg().get("tts_engine") or "")
    key = hashlib.sha1(f"{engine}:{lang}:{text}".encode()).hexdigest()       # сменили модель — старый звук не годится
    if key in _tts_cache and not fresh:
        return _tts_cache[key]
    with _inflight_lock:
        lock = _inflight.setdefault(key, threading.Lock())
    with lock:                                  # ту же фразу уже синтезирует озвучка заранее — дождаться её, а не синтезировать дважды
        if key in _tts_cache and not fresh:
            return _tts_cache[key]
        return _tts_fetch(url, text, lang, engine, key)


def _tts_fetch(url: str, text: str, lang: str, engine: str, key: str) -> tuple[bytes, str] | None:
    try:
        payload = {_env("DMD_TTS_TEXT_FIELD", "text"): text, _env("DMD_TTS_LANG_FIELD", "language"): lang}
        if engine:
            payload["engine"] = engine
        body = json.dumps(payload).encode()
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json", **_headers()})
        with urllib.request.urlopen(req, timeout=30) as r:      # noqa: S310 — адрес из настроек администратора
            ctype, raw = r.headers.get("Content-Type", ""), r.read()
        if "json" in ctype:
            link = _dig(json.loads(raw), _env("DMD_TTS_AUDIO_KEY", "audio_url"))
            if not link:
                return None
            with urllib.request.urlopen(link, timeout=30) as r:      # noqa: S310
                ctype, raw = r.headers.get("Content-Type", "audio/mpeg"), r.read()
        if not raw:
            raise ValueError("сервис вернул пустой ответ")
        out = (raw, ctype.split(";")[0] or "audio/mpeg")
        if len(_tts_cache) < 500:
            _tts_cache[key] = out
        LAST.pop("tts", None)
        return out
    except Exception as e:  # noqa: BLE001
        LAST["tts"] = _why(e)
        log.warning("tts: %s", LAST["tts"])
        return None


def _field(b: str, name: str, value: str) -> bytes:
    return f'--{b}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()


def stt(audio: bytes, mime: str, lang: str, hints: list[str] | None = None) -> tuple[str, float | None] | None:
    """Текст голосового ответа и уверенность сервиса (если есть). Сбой — None: бот попросит ответить кнопкой.
    hints — ожидаемые ответы на текущий вопрос (сервис Ovoz сначала ищет среди них)."""
    url = _env("DMD_STT_URL")
    if not url or not audio:
        return None
    try:
        b = uuid.uuid4().hex
        field, lf = _env("DMD_STT_FIELD", "audio"), _env("DMD_STT_LANG_FIELD", "language")
        c = _cfg()
        body = _field(b, lf, lang)
        if c.get("stt_engine"):
            body += _field(b, "engine", str(c["stt_engine"]))
        if hints and c.get("hints", True):
            body += _field(b, "hints", json.dumps(hints, ensure_ascii=False))
        body = (body
                + f'--{b}\r\nContent-Disposition: form-data; name="{field}"; filename="answer.ogg"\r\nContent-Type: {mime}\r\n\r\n'.encode()
                + audio + f"\r\n--{b}--\r\n".encode())
        req = urllib.request.Request(url, data=body, headers={"Content-Type": f"multipart/form-data; boundary={b}", **_headers()})
        with urllib.request.urlopen(req, timeout=60) as r:      # noqa: S310
            out = json.loads(r.read())
        text = _dig(out, _env("DMD_STT_TEXT_KEY", "text"))
        conf = _dig(out, _env("DMD_STT_CONF_KEY")) if _env("DMD_STT_CONF_KEY") else None
        LAST.pop("stt", None)
        if not text:
            LAST["stt"] = "сервис ответил пустым текстом: " + json.dumps(out, ensure_ascii=False)[:200]
        return (str(text), float(conf) if isinstance(conf, (int, float)) else None) if text else None
    except Exception as e:  # noqa: BLE001
        LAST["stt"] = _why(e)
        log.warning("stt: %s", LAST["stt"])
        return None


def check(text: str, lang: str) -> dict:
    """Проверка сервиса речи с сервера платформы: синтез фразы, затем распознавание этого же звука. Ошибка — как есть, чтобы
    администратор видел причину (адрес, ключ, туннель), а не молчание."""
    import time
    out: dict = {"tts": None, "stt": None}
    if _env("DMD_TTS_URL"):
        t0 = time.monotonic()
        got = tts(text, lang, fresh=True)
        out["tts"] = ({"ok": True, "ms": int((time.monotonic() - t0) * 1000), "bytes": len(got[0]), "type": got[1]} if got
                      else {"ok": False, "ms": int((time.monotonic() - t0) * 1000), "error": LAST.get("tts", "")})
        if got and _env("DMD_STT_URL"):
            t0 = time.monotonic()
            heard = stt(got[0], got[1], lang)
            out["stt"] = ({"ok": True, "ms": int((time.monotonic() - t0) * 1000), "text": heard[0], "conf": heard[1]} if heard
                          else {"ok": False, "ms": int((time.monotonic() - t0) * 1000), "error": LAST.get("stt", "")})
    return out
