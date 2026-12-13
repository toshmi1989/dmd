"""Настройки голосового помощника и бота Telegram (ТЗ 7.3, шаг 4). Правит администратор платформы на экране «Ovozli yordamchi».

Хранятся в базе (care.voice_setting, строка «main»). Пока администратор ничего не сохранял, берутся из окружения (DMD_TG_*, DMD_STT_*,
DMD_TTS_*, DMD_SPEECH_AUTH) — так старые установки не ломаются. Секреты наружу отдаются только маской; пустое значение при сохранении
оставляет прежний секрет.

Речь: «browser» — синтез и распознавание в браузере того, кто проводит имитацию звонка (Web Speech API; голос и качество зависят от браузера),
«http» — свой сервис по адресу (свой сервис Ovoz на ПК, Muxlisa, Aisha или сервер в Узбекистане — ТЗ 9.1), «elevenlabs» — облако ElevenLabs
(ключ, голос, модели — здесь же; для испытаний: звук и распознанные ответы уходят за рубеж, см. speech.py), «off» — без речи (только текст).
У сервиса Ovoz модель выбирается здесь же: tts_engine / stt_engine уходят в каждом запросе полем «engine» (пусто — модель сервиса по умолчанию),
а распознаванию — подсказки «hints» (варианты ответа на текущий вопрос): маленькие модели без них путают «ha» и «yoʻq».
"""
import copy
import os
import re
import threading
import time

from sqlalchemy.orm import Session

from dmd.core import clock

DEFAULTS: dict = {
    "telegram": {"token": "", "bot_name": "", "polling": False, "webhook_secret": "", "voice": False, "cabinet_url": ""},
    "speech": {"tts": "browser", "stt": "browser",
               "stt_url": "", "stt_field": "audio", "stt_lang_field": "language", "stt_text_key": "text", "stt_conf_key": "confidence",
               "tts_url": "", "tts_text_field": "text", "tts_lang_field": "language", "tts_audio_key": "audio_url", "auth": "",
               "tts_engine": "", "stt_engine": "", "hints": True,
               "el_key": "", "el_voice": "", "el_tts_model": "eleven_v3", "el_stt_model": "scribe_v2", "el_base": "https://api.elevenlabs.io",
               "el_live": True, "el_live_model": "scribe_v2_realtime", "el_live_silence": 0.8},
    "ai": {"enabled": False, "api_key": "", "model": "gpt-6-luna"},
    "assistant": {"lang": "uz", "threshold": 0.6, "tries": 2, "pause": 3, "idle_hours": 24},
}
SECRETS = {("telegram", "token"), ("telegram", "webhook_secret"), ("speech", "auth"), ("speech", "el_key"), ("ai", "api_key")}
ENV = {("telegram", "token"): "DMD_TG_BOT_TOKEN", ("telegram", "bot_name"): "DMD_TG_BOT_NAME", ("telegram", "webhook_secret"): "DMD_TG_WEBHOOK_SECRET",
       ("speech", "stt_url"): "DMD_STT_URL", ("speech", "stt_field"): "DMD_STT_FIELD", ("speech", "stt_lang_field"): "DMD_STT_LANG_FIELD",
       ("speech", "stt_text_key"): "DMD_STT_TEXT_KEY", ("speech", "stt_conf_key"): "DMD_STT_CONF_KEY", ("speech", "tts_url"): "DMD_TTS_URL",
       ("speech", "tts_text_field"): "DMD_TTS_TEXT_FIELD", ("speech", "tts_lang_field"): "DMD_TTS_LANG_FIELD", ("speech", "tts_audio_key"): "DMD_TTS_AUDIO_KEY",
       ("speech", "auth"): "DMD_SPEECH_AUTH", ("speech", "el_key"): "DMD_ELEVENLABS_KEY", ("ai", "api_key"): "DMD_AI_API_KEY"}
CHOICES = {("speech", "tts"): ("browser", "http", "elevenlabs", "off"), ("speech", "stt"): ("browser", "http", "elevenlabs", "off"), ("assistant", "lang"): ("uz", "ru")}
LIMITS = {("speech", "el_live_silence"): (0.3, 3.0), ("assistant", "threshold"): (0.3, 0.95), ("assistant", "tries"): (1, 4), ("assistant", "pause"): (0, 30), ("assistant", "idle_hours"): (1, 168)}

TTL = 10.0
_lock = threading.Lock()
_cache: dict = {"at": 0.0, "data": None}


def _from_env() -> dict:
    d = copy.deepcopy(DEFAULTS)
    for (g, k), name in ENV.items():
        v = os.environ.get(name, "").strip()
        if v:
            d[g][k] = v.lstrip("@") if k == "bot_name" else v
    if os.environ.get("DMD_TG_POLLING") == "1":
        d["telegram"]["polling"] = True
    if d["speech"]["tts_url"]:
        d["speech"]["tts"] = "http"
    if d["speech"]["stt_url"]:
        d["speech"]["stt"] = "http"
    return d


def _merge(saved: dict) -> dict:
    d = copy.deepcopy(DEFAULTS)
    for g, vals in (saved or {}).items():
        if g in d and isinstance(vals, dict):
            d[g].update({k: v for k, v in vals.items() if k in d[g]})
    return d


def load(db: Session) -> dict:
    from .models import VoiceSetting
    row = db.get(VoiceSetting, "main")
    return _merge(row.data) if row else _from_env()


def get(db: Session | None = None) -> dict:
    """Действующие настройки. Без сессии — из кеша (10 с) или своей сессией: речь и бот вызываются вне запроса."""
    now = time.monotonic()
    if _cache["data"] is not None and now - _cache["at"] < TTL:
        return _cache["data"]
    if db is not None:
        data = load(db)
    else:
        try:
            from dmd.core.db import session_scope
            with session_scope() as s:
                data = load(s)
        except Exception:  # noqa: BLE001 — база недоступна (запуск, тесты без базы): окружение
            data = _from_env()
    with _lock:
        _cache.update(at=now, data=data)
    return data


def reset_cache() -> None:
    _cache.update(at=0.0, data=None)


def _mask(v: str) -> str:
    return "" if not v else ("•" * 6 + v[-4:] if len(v) > 8 else "•" * 6)


def public(d: dict, saved: bool) -> dict:
    """Для экрана администратора: секреты маской, признак «задан»."""
    out = copy.deepcopy(d)
    for g, k in SECRETS:
        out[g][k] = ""
        out[g][f"{k}_set"] = bool(d[g][k])
        out[g][f"{k}_mask"] = _mask(d[g][k])
    out["source"] = "db" if saved else "env"
    out["status"] = status(d)
    return out


def ready(sp: dict, kind: str) -> str:
    """Действующий режим синтеза (kind="tts") или распознавания ("stt"): выбранный, если для него всё задано, иначе «off»."""
    mode = sp[kind]
    if mode == "http" and not sp[f"{kind}_url"]:
        return "off"
    if mode == "elevenlabs" and not (sp["el_key"] and (kind == "stt" or sp["el_voice"])):
        return "off"
    return mode


def status(d: dict) -> dict:
    sp, tg = d["speech"], d["telegram"]
    return {"telegram": bool(tg["token"]), "telegram_link": bool(tg["token"] and tg["bot_name"]), "polling": bool(tg["token"] and tg["polling"]),
            "tts": ready(sp, "tts"), "stt": ready(sp, "stt"), "stt_live": ready(sp, "stt") == "elevenlabs" and bool(sp["el_live"])}


def save(db: Session, account_id: str | None, body: dict) -> dict:
    """Проверяет и сохраняет. Пустой секрет — прежнее значение; secret_clear — стереть."""
    from dmd.core.errors import DomainError

    from .models import VoiceSetting
    cur = load(db)
    new = copy.deepcopy(cur)
    clear = set(body.get("clear") or [])
    for g, k in SECRETS:
        if f"{g}.{k}" in clear:
            new[g][k] = ""
    for g, defaults in DEFAULTS.items():
        for k, dv in defaults.items():
            if g not in body or k not in (body[g] or {}):
                continue
            v = body[g][k]
            if (g, k) in SECRETS:
                if f"{g}.{k}" not in clear and isinstance(v, str) and v.strip():
                    new[g][k] = v.strip()
                continue
            if isinstance(dv, bool):
                v = bool(v)
            elif isinstance(dv, (int, float)):
                try:
                    v = type(dv)(v)
                except (TypeError, ValueError):
                    raise DomainError("care.voice_bad_value", f"{g}.{k}: нужно число") from None
                lo, hi = LIMITS.get((g, k), (v, v))
                if not lo <= v <= hi:
                    raise DomainError("care.voice_bad_value", f"{g}.{k}: от {lo} до {hi}")
            else:
                v = str(v or "").strip()
                if k == "bot_name":
                    v = v.lstrip("@")
                if (g, k) in CHOICES and v not in CHOICES[(g, k)]:
                    raise DomainError("care.voice_bad_value", f"{g}.{k}: одно из {', '.join(CHOICES[(g, k)])}")
                if k == "model" and v and not re.fullmatch(r"(claude|gpt|o\d)[a-z0-9.-]{0,60}", v):
                    raise DomainError("care.voice_bad_value", f"{g}.{k}: имя модели OpenAI (gpt-6-luna) или Claude (claude-haiku-5-5)")
                if k in ("el_voice", "el_tts_model", "el_stt_model", "el_live_model") and v and not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", v):
                    raise DomainError("care.voice_bad_value", f"{g}.{k}: идентификатор — латиница, цифры, «_» и «-»")
                if k == "el_base" and v and not re.fullmatch(r"https://api(\.[a-z]+)*\.elevenlabs\.io", v.rstrip("/")):
                    raise DomainError("care.voice_bad_value", f"{g}.{k}: адрес API ElevenLabs (https://api.elevenlabs.io)")
                if k.endswith("_engine") and v and not re.fullmatch(r"[a-z0-9_-]{1,32}", v):
                    raise DomainError("care.voice_bad_value", f"{g}.{k}: имя движка — латиница и цифры")
                if k == "cabinet_url" and v and not v.startswith("https://"):
                    raise DomainError("care.voice_bad_value", f"{g}.{k}: Telegram открывает кабинет только по https://")
                if k.endswith("_url") and v and not v.startswith(("https://", "http://")):
                    raise DomainError("care.voice_bad_value", f"{g}.{k}: адрес начинается с https://")
            new[g][k] = v
    if new["speech"]["tts"] == "http" and not new["speech"]["tts_url"]:
        raise DomainError("care.voice_bad_value", "speech.tts_url: для синтеза через сервис нужен адрес")
    if new["speech"]["stt"] == "http" and not new["speech"]["stt_url"]:
        raise DomainError("care.voice_bad_value", "speech.stt_url: для распознавания через сервис нужен адрес")
    el = new["speech"]
    if "elevenlabs" in (el["tts"], el["stt"]) and not el["el_key"]:
        raise DomainError("care.voice_el_no_key", "Для ElevenLabs нужен ключ API.")
    if el["tts"] == "elevenlabs" and not el["el_voice"]:
        raise DomainError("care.voice_el_no_voice", "Для синтеза ElevenLabs нужен голос (voice_id).")
    el["el_base"] = (el["el_base"] or DEFAULTS["speech"]["el_base"]).rstrip("/")
    row = db.get(VoiceSetting, "main")
    if row is None:
        row = VoiceSetting(id="main", data=new, updated_by=account_id, updated_at=clock.now())
        db.add(row)
    else:
        row.data, row.updated_by, row.updated_at = new, account_id, clock.now()
    db.flush()
    reset_cache()
    return new


def saved(db: Session) -> bool:
    from .models import VoiceSetting
    return db.get(VoiceSetting, "main") is not None
