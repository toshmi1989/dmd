"""Фразы робота живым голосом (ТЗ 7.3, шаг 4): экран «Ovozlarni yozib olish».

Все реплики робота — постоянные тексты (survey.all_phrases). Если фраза записана, она звучит вместо синтеза везде: в имитации звонка
и в голосе бота Telegram. Ударение и паузы — как у живого человека, ответ мгновенный, сервис синтеза не нужен.
Пока записана хотя бы одна фраза языка, приветствие в звонке — без имён (их не записать заранее; склейка двух голосов звучит хуже).

Звук — WAV из браузера (16 кГц, моно, 16 бит), не больше MAX_SECONDS. Память: последние прочитанные записи держим в процессе,
сохранение и удаление сбрасывают кеш (несколько процессов сервера увидят новую запись не позже чем через TTL секунд).
"""
import hashlib
import io
import threading
import time
import wave

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dmd.core import clock
from dmd.core.db import new_id
from dmd.core.errors import DomainError, NotFound

from .models import VoiceRecording

MAX_SECONDS = 30
MAX_BYTES = 2_000_000
TTL = 30.0
_lock = threading.Lock()
_mem: dict[tuple[str, str], tuple[float, bytes | None]] = {}
_counts: dict = {"at": 0.0, "data": {}}


def key(text: str) -> str:
    return hashlib.sha1(text.strip().encode()).hexdigest()


def _reset() -> None:
    with _lock:
        _mem.clear()
        _counts.update(at=0.0, data={})


def _wav_seconds(data: bytes) -> float:
    try:
        with wave.open(io.BytesIO(data)) as w:
            if w.getnchannels() != 1 or w.getsampwidth() != 2:
                raise DomainError("care.rec_bad_audio", "Запись должна быть WAV, моно, 16 бит.")
            return w.getnframes() / float(w.getframerate())
    except (wave.Error, EOFError) as e:
        raise DomainError("care.rec_bad_audio", "Не удалось прочитать запись (нужен WAV).") from e


def save(db: Session, account_id: str | None, text: str, lang: str, audio: bytes) -> dict:
    text = (text or "").strip()
    if lang not in ("uz", "ru") or not text:
        raise DomainError("care.rec_bad_audio", "Нужны текст фразы и язык uz или ru.")
    if len(audio) > MAX_BYTES:
        raise DomainError("care.rec_bad_audio", "Запись слишком длинная.")
    secs = _wav_seconds(audio)
    if not 0.3 <= secs <= MAX_SECONDS:
        raise DomainError("care.rec_bad_audio", f"Длина записи — от 0,3 до {MAX_SECONDS} секунд.")
    row = db.scalar(select(VoiceRecording).where(VoiceRecording.lang == lang, VoiceRecording.key == key(text)))
    if row is None:
        row = VoiceRecording(id=new_id(), lang=lang, key=key(text), text=text[:1000], audio=audio, seconds=round(secs, 2), created_by=account_id, updated_at=clock.now())
        db.add(row)
    else:
        row.audio, row.seconds, row.created_by, row.updated_at = audio, round(secs, 2), account_id, clock.now()
    db.flush()
    _reset()
    return out(row)


def delete(db: Session, rec_id: str) -> None:
    row = db.get(VoiceRecording, rec_id)
    if not row:
        raise NotFound("care.rec_not_found", "Запись не найдена.")
    db.delete(row)
    db.flush()
    _reset()


def audio_of(db: Session, rec_id: str) -> bytes:
    row = db.get(VoiceRecording, rec_id)
    if not row:
        raise NotFound("care.rec_not_found", "Запись не найдена.")
    return row.audio


def out(r: VoiceRecording) -> dict:
    return {"id": r.id, "lang": r.lang, "text": r.text, "seconds": r.seconds, "by": r.created_by, "at": r.updated_at.isoformat()}


def listing(db: Session, phrases: dict[str, list[str]]) -> dict:
    """Все фразы робота по языкам — записана или нет; и записи фраз, которых робот больше не говорит (текст анкеты поменялся)."""
    rows = {(r.lang, r.key): r for r in db.scalars(select(VoiceRecording))}
    items, used = [], set()
    for lang, texts in phrases.items():
        for t in texts:
            r = rows.get((lang, key(t)))
            used.add((lang, key(t)))
            items.append({"lang": lang, "text": t, "rec": out(r) if r else None})
    stale = [out(r) for k, r in rows.items() if k not in used]
    return {"items": items, "stale": stale, "done": {l: sum(1 for i in items if i["lang"] == l and i["rec"]) for l in phrases},
            "total": {l: len(ts) for l, ts in phrases.items()}}


# ── Для синтеза: вне запроса, своей сессией ──

def get(text: str, lang: str) -> bytes | None:
    """Запись фразы или None. Держим в памяти TTL секунд (и отсутствие тоже — чтобы каждая реплика не ходила в базу)."""
    k = (lang, key(text))
    now = time.monotonic()
    hit = _mem.get(k)
    if hit and now - hit[0] < TTL:
        return hit[1]
    try:
        from dmd.core.db import session_scope
        with session_scope() as db:
            data = db.scalar(select(VoiceRecording.audio).where(VoiceRecording.lang == lang, VoiceRecording.key == k[1]))
    except Exception:  # noqa: BLE001 — база недоступна (запуск, тесты без базы): синтез
        return None
    with _lock:
        _mem[k] = (now, data)
    return data


def count(lang: str) -> int:
    """Сколько фраз языка записано (кеш TTL)."""
    now = time.monotonic()
    if now - _counts["at"] > TTL:
        try:
            from dmd.core.db import session_scope
            with session_scope() as db:
                data = dict(db.execute(select(VoiceRecording.lang, func.count()).group_by(VoiceRecording.lang)).all())
        except Exception:  # noqa: BLE001
            data = {}
        with _lock:
            _counts.update(at=now, data=data)
    return int(_counts["data"].get(lang, 0))
