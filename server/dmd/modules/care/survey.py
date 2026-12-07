"""Голосовой помощник дистанционного скрининга — пилот в Telegram (ТЗ 7.3, шаг 4).

Бот не может звонить: в Bot API звонков нет. Пилот — разговор в личке: бот присылает вопрос голосом (если настроен синтез, care/speech.py)
и текстом с кнопками; пациент отвечает кнопкой, текстом или голосом. Голос распознаётся, ответ понимается жёстким сценарием
(care/understand.py). Не понято дважды или «не знаю» — вопрос остаётся медсестре. Вопросы осмотра (remote=false) не задаются.

Порядок: медсестра запускает опрос → согласие (поликлиника и участковый врач названы) → вопросы опросников положенных программ →
итог по каждому опроснику (предварительный, если остались вопросы для очного визита) → «плохо» = тревога: медсестре позвонить сегодня.
Пациенту результат не показывается: результат виден после просмотра врачом (ТЗ 7, сквозные требования).
Ответы — слова пациента: в карту и показатели не идут до подтверждения на очном визите (прил. 6, п. 27).
"""
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from dmd.core import clock, events
from dmd.core.db import new_id
from dmd.core.errors import Conflict, DomainError
from dmd.modules.cabinet import contract as cabinet
from dmd.modules.forms import contract as forms
from dmd.modules.identity import contract as identity
from dmd.modules.org import contract as org
from dmd.modules.patients import contract as patients
from dmd.modules.registry import contract as registry

from . import speech
from .models import RemoteSurvey
from .understand import UNKNOWN, understand

BOT = cabinet.Bot()            # в тестах подменяется записывающим двойником
ASKED = ("yesno", "choice", "number")       # голосом задаются только закрытые вопросы и числа; свободный текст — медсестре
OPEN = ("consent", "active")
IDLE_HOURS = 24                 # молчит дольше — опрос прерван, не ответившее — медсестре

S = {
    "hello": {"uz": "Assalomu alaykum, {name}! Bu {clinic}. Oilaviy shifokoringiz — {doctor}.\nRejali skrining uchun {n} ta qisqa savol bermoqchimiz (taxminan {min} daqiqa). "
                    "Javoblaringiz faqat shifokoringizga yuboriladi.\nDavom etamizmi?",
              "ru": "Здравствуйте, {name}! Это {clinic}. Ваш семейный врач — {doctor}.\nДля планового скрининга хотим задать {n} коротких вопросов (около {min} мин). "
                    "Ответы увидит только ваш врач.\nПродолжим?"},
    "yes": {"uz": "Ha", "ru": "Да"}, "no": {"uz": "Yoʻq", "ru": "Нет"}, "later": {"uz": "Keyinroq", "ru": "Позже"},
    "dk": {"uz": "Bilmayman", "ru": "Не знаю"}, "other_lang": {"uz": "Русский", "ru": "Oʻzbekcha"},
    "num": {"uz": "Raqam bilan yozing yoki ovozli xabar bilan ayting.", "ru": "Напишите числом или скажите голосовым сообщением."},
    "voice_or_button": {"uz": "Tugmani bosing yoki ovozli xabar bilan javob bering.", "ru": "Нажмите кнопку или ответьте голосовым сообщением."},
    "again": {"uz": "Kechirasiz, tushunmadim. Iltimos, yana bir bor javob bering:", "ru": "Извините, не понял. Ответьте, пожалуйста, ещё раз:"},
    "skip": {"uz": "Bu savolni hamshira tashrifda aniqlaydi. Keyingi savol.", "ru": "Этот вопрос уточнит медсестра на приёме. Следующий вопрос."},
    "no_voice": {"uz": "Ovozli javobni hozircha tushuna olmayman — iltimos, tugmani bosing yoki yozib yuboring.",
                 "ru": "Голосовой ответ пока не могу разобрать — нажмите кнопку или напишите."},
    "thanks": {"uz": "Rahmat! Javoblaringiz oilaviy shifokoringizga yuborildi. Tahlil va tekshiruv uchun sizni poliklinikaga taklif qilamiz.",
               "ru": "Спасибо! Ответы переданы вашему семейному врачу. Для анализов и обследования мы пригласим вас в поликлинику."},
    "alarm": {"uz": "Javoblaringizga koʻra shifokorga koʻrinish kerak. Hamshirangiz bugun siz bilan bogʻlanadi.",
              "ru": "По вашим ответам нужно показаться врачу. Медсестра свяжется с вами сегодня."},
    "declined": {"uz": "Yaxshi. Savollarni hamshira qoʻngʻiroq qilib yoki tashrifda beradi. Salomat boʻling!",
                 "ru": "Хорошо. Вопросы задаст медсестра по телефону или на приёме. Будьте здоровы!"},
    "later_ok": {"uz": "Yaxshi, keyinroq yozamiz.", "ru": "Хорошо, напишем позже."},
    "linked": {"uz": "Telegram {name} kartasiga ulandi. Endi poliklinika sizga skrining savollarini shu yerda yuborishi mumkin.",
               "ru": "Telegram привязан к карте пациента {name}. Теперь поликлиника может присылать сюда вопросы скрининга."},
    "bad_code": {"uz": "Havola eskirgan yoki notoʻgʻri. Hamshiradan yangisini soʻrang.", "ru": "Ссылка устарела или неверна. Попросите у медсестры новую."},
    "idle": {"uz": "Hozircha savol yoʻq. Poliklinika skrining savollarini shu yerga yuboradi.", "ru": "Сейчас вопросов нет. Поликлиника пришлёт вопросы скрининга сюда."},
}


def _t(key: str, lang: str, **kw) -> str:
    return S[key][lang].format(**kw)


def _label(x: dict, lang: str) -> str:
    return x.get(lang) or x.get("uz") or x.get("ru") or ""


# ── Что спрашивать ──

def _forms(db: Session, s: RemoteSurvey) -> list[dict]:
    return [registry.version(db, f["code"], f["version"]) for f in s.forms]


def _next(db: Session, s: RemoteSurvey, pat: dict) -> tuple[dict, dict] | None:
    """Следующий незаданный вопрос: видимый при текущих ответах, задаётся дистанционно, ещё не отвечен и не отложен."""
    skipped = {(x["form"], x["field"]) for x in s.skipped}
    for form in _forms(db, s):
        ans = s.answers.get(form["code"], {})
        visible = set(forms.run(form, ans, pat)["visible"])
        for f in form["fields"]:
            if f["code"] in visible and f["type"] in ASKED and f.get("remote", True) and f["code"] not in ans and (form["code"], f["code"]) not in skipped:
                return form, f
    return None


def _count(db: Session, survey_forms: list[dict], pat: dict) -> int:
    return sum(1 for form in survey_forms for f in form["fields"]
               if f["type"] in ASKED and f.get("remote", True) and not f.get("retired") and f["code"] in forms.run(form, {}, pat)["visible"])


def _buttons(f: dict, lang: str) -> list[list[tuple[str, str]]]:
    dk = (_t("dk", lang), f"a:{UNKNOWN}")
    if f["type"] == "yesno":
        return [[(_t("yes", lang), "a:yes"), (_t("no", lang), "a:no")], [dk]]
    if f["type"] == "choice":
        return [[(_label(o["label"], lang)[:60], f"a:{o['code']}")] for o in f["options"]] + [[dk]]
    return [[dk]]


def _ask(db: Session, s: RemoteSurvey, pat: dict, prefix: str = "") -> None:
    nxt = _next(db, s, pat)
    if not nxt:
        _finish(db, s, pat)
        return
    form, f = nxt
    s.pos = {"form": form["code"], "field": f["code"], "tries": s.pos.get("tries", 0) if s.pos.get("field") == f["code"] else 0}
    q = _label(f["label"], s.lang)
    if f.get("hint"):
        q += f" ({_label(f['hint'], s.lang)})"
    audio = speech.tts(q, s.lang)
    if audio:
        BOT.voice(s.chat_id, *audio)
    tail = _t("num", s.lang) if f["type"] == "number" else (_t("voice_or_button", s.lang) if speech.enabled()["stt"] else "")
    BOT.text(s.chat_id, "\n".join(x for x in (prefix, q, tail) if x), _buttons(f, s.lang))
    s.log = s.log + [{"at": clock.now().isoformat(), "kind": "ask", "form": form["code"], "field": f["code"], "text": q, "voice": bool(audio)}]


# ── Итог ──

def evaluate(form: dict, answers: dict, pat: dict) -> dict | None:
    """Результат опросника по дистанционным ответам. Остались вопросы для очного визита — правила результата проверяются
    на имеющихся ответах, итог помечается «предварительный» (баллы — нижняя граница)."""
    r = forms.run(form, answers, pat)
    if r["results"] and r["results"][0]["level"] != "wait":
        return {"level": r["results"][0]["level"], "text": r["results"][0]["text"], "calc": r["calc"], "preliminary": False, "missing": []}
    values = {k: v for k, v in answers.items() if k in r["visible"]}
    values.update(r["calc"])
    for rule in form.get("result", []):
        if forms.evaluate(rule["when"], values, pat):
            return {"level": rule["level"], "text": rule["text"], "calc": r["calc"], "preliminary": True, "missing": r["missing"]}
    return {"level": None, "text": None, "calc": r["calc"], "preliminary": True, "missing": r["missing"]} if r["calc"] or answers else None


def _finish(db: Session, s: RemoteSurvey, pat: dict) -> None:
    res = {}
    for form in _forms(db, s):
        e = evaluate(form, s.answers.get(form["code"], {}), pat)
        if e:
            res[form["code"]] = e
    s.result, s.state, s.pos = res, "done", {}
    s.alarm = s.alarm or any(e["level"] == "bad" for e in res.values())
    BOT.text(s.chat_id, _t("thanks", s.lang) + ("\n\n" + _t("alarm", s.lang) if s.alarm else ""))
    s.log = s.log + [{"at": clock.now().isoformat(), "kind": "done", "alarm": s.alarm}]
    events.publish(db, events.Event("care.survey_done", {"alarm": s.alarm, "forms": len(res)}, s.node_id, f"patient:{s.patient_id}"), events.Actor.system())


# ── Запуск медсестрой ──

def start(db: Session, actor: events.Actor, patient_id: str, due: list[dict]) -> RemoteSurvey:
    """due — программы из remote.build для этого пациента (что положено и какие опросники)."""
    chat = cabinet.chat_of(db, patient_id)
    if not chat:
        raise Conflict("care.no_telegram", "Telegram пациента не привязан: выдайте ссылку привязки и попросите нажать Start.")
    if not due:
        raise DomainError("care.nothing_due", "Пациенту сейчас не положен дистанционный опрос.")
    for old in db.scalars(select(RemoteSurvey).where(RemoteSurvey.patient_id == patient_id, RemoteSurvey.state.in_(OPEN))):
        old.state = "abandoned"
    pat = patients.info(db, patient_id)
    codes = list(dict.fromkeys(f["code"] for p in due for f in p["forms"]))
    fs = [registry.published(db, c) for c in codes]
    now = clock.now()
    s = RemoteSurvey(id=new_id(), patient_id=patient_id, node_id=pat["node_id"], channel="tg_voice", chat_id=chat, lang=cabinet.lang_of(db, patient_id),
                     state="consent", programs=[p["code"] for p in due], forms=[{"code": f["code"], "version": f["version"]} for f in fs], pos={}, answers={},
                     skipped=[], log=[], result={}, alarm=False, created_by=actor.account_id, created_at=now, updated_at=now)
    db.add(s)
    db.flush()
    _hello(db, s, pat)
    events.publish(db, events.Event("care.survey_started", {"forms": codes}, s.node_id, f"patient:{patient_id}"), actor)
    return s


def _hello(db: Session, s: RemoteSurvey, pat: dict) -> None:
    n = _count(db, _forms(db, s), pat)
    doc = identity.account_labels(db, [pat["doctor_id"]]).get(pat["doctor_id"], {}).get("display_name") if pat.get("doctor_id") else None
    first = pat["full_name"].split()[1] if len(pat["full_name"].split()) > 1 else pat["full_name"]
    text = _t("hello", s.lang, name=first, clinic=org.node_info(db, s.node_id)["name"], doctor=doc or "—", n=n, min=max(1, round(n * 20 / 60)))
    audio = speech.tts(text, s.lang)
    if audio:
        BOT.voice(s.chat_id, *audio)
    BOT.text(s.chat_id, text, [[(_t("yes", s.lang), "c:yes"), (_t("later", s.lang), "c:later"), (_t("no", s.lang), "c:no")], [(_t("other_lang", s.lang), "c:lang")]])
    s.log = s.log + [{"at": clock.now().isoformat(), "kind": "hello", "text": text, "voice": bool(audio)}]


# ── Ответы пациента (обновления Telegram) ──

def handle(db: Session, chat_id: str, *, data: str | None = None, text: str | None = None, voice: dict | None = None) -> None:
    chat_id = str(chat_id)
    if text and text.startswith("/start"):
        _link(db, chat_id, text.split(maxsplit=1)[1].strip() if len(text.split()) > 1 else "")
        return
    s = db.scalar(select(RemoteSurvey).where(RemoteSurvey.chat_id == chat_id, RemoteSurvey.state.in_(OPEN)).order_by(RemoteSurvey.created_at.desc()))
    if not s:
        BOT.text(chat_id, _t("idle", "uz") + "\n" + _t("idle", "ru"))
        return
    pat = patients.info(db, s.patient_id)
    s.updated_at = clock.now()
    if text and text.strip().lower() in ("/stop", "stop", "стоп"):
        data = "c:no"
    if s.state == "consent":
        if data == "c:lang":
            s.lang = "ru" if s.lang == "uz" else "uz"
            _hello(db, s, pat)
        elif data == "c:yes":
            s.state = "active"
            s.log = s.log + [{"at": clock.now().isoformat(), "kind": "consent", "value": "yes"}]
            _ask(db, s, pat)
        elif data in ("c:no", "c:later"):
            s.state = "declined" if data == "c:no" else "abandoned"
            s.log = s.log + [{"at": clock.now().isoformat(), "kind": "consent", "value": data[2:]}]
            BOT.text(chat_id, _t("declined" if data == "c:no" else "later_ok", s.lang))
        else:
            BOT.text(chat_id, _t("voice_or_button", s.lang))
        return
    if data == "c:no":
        s.state = "declined"
        BOT.text(chat_id, _t("declined", s.lang))
        return
    form = next((f for f in _forms(db, s) if f["code"] == s.pos.get("form")), None)
    field = next((f for f in form["fields"] if f["code"] == s.pos.get("field")), None) if form else None
    if not field:
        _ask(db, s, pat)
        return
    heard, via, stt_conf = None, None, None
    if data and data.startswith("a:"):
        value, conf, via = data[2:], 1.0, "button"
        if field["type"] == "number" and value != UNKNOWN:
            value, conf = None, 0.0
    elif voice:
        audio = BOT.file(voice["file_id"])
        got = speech.stt(audio, voice.get("mime_type") or "audio/ogg", s.lang) if audio else None
        if not got:
            BOT.text(chat_id, _t("no_voice", s.lang), _buttons(field, s.lang))
            s.log = s.log + [{"at": clock.now().isoformat(), "kind": "answer", "form": form["code"], "field": field["code"], "via": "voice", "heard": None,
                              "value": None, "conf": 0, "audio": voice["file_id"]}]
            return
        heard, stt_conf = got
        value, conf = understand(field, heard, s.lang)
        if stt_conf is not None:
            conf = min(conf, stt_conf)
            value = value if conf >= 0.6 else None
        via = "voice"
    else:
        heard = text or ""
        value, conf = understand(field, heard, s.lang)
        via = "text"
    s.log = s.log + [{"at": clock.now().isoformat(), "kind": "answer", "form": form["code"], "field": field["code"], "via": via, "heard": heard,
                      "value": value, "conf": round(conf, 2), "audio": voice["file_id"] if voice else None}]
    if value == UNKNOWN:
        s.skipped = s.skipped + [{"form": form["code"], "field": field["code"], "why": "dont_know"}]
        _ask(db, s, pat)
        return
    if value is None:
        tries = s.pos.get("tries", 0) + 1
        if tries >= 2:
            s.skipped = s.skipped + [{"form": form["code"], "field": field["code"], "why": "not_understood"}]
            _ask(db, s, pat, _t("skip", s.lang))
        else:
            s.pos = {**s.pos, "tries": tries}
            q = _label(field["label"], s.lang)
            BOT.text(chat_id, f"{_t('again', s.lang)}\n{q}" + (f"\n{_t('num', s.lang)}" if field["type"] == "number" else ""), _buttons(field, s.lang))
        return
    s.answers = {**s.answers, form["code"]: {**s.answers.get(form["code"], {}), field["code"]: value}}
    if field["type"] == "choice" and any(o["code"] == value and o.get("level") == "danger" for o in field["options"]):
        s.alarm = True
    _ask(db, s, pat)


def _link(db: Session, chat_id: str, code: str) -> None:
    from .models import TgLink
    row = db.get(TgLink, code.upper()) if code else None
    if not row or row.used_at or clock.now() - row.created_at > timedelta(days=3):
        BOT.text(chat_id, _t("bad_code", "uz") + "\n" + _t("bad_code", "ru"))
        return
    pat = patients.info(db, row.patient_id)
    if not cabinet.link_chat(db, pat, chat_id):
        BOT.text(chat_id, _t("bad_code", "uz") + "\n" + _t("bad_code", "ru"))
        return
    row.used_at = clock.now()
    first = pat["full_name"].split()[1] if len(pat["full_name"].split()) > 1 else pat["full_name"]
    BOT.text(chat_id, _t("linked", "uz", name=first) + "\n\n" + _t("linked", "ru", name=first))
    events.publish(db, events.Event("care.telegram_linked", {}, pat["node_id"], f"patient:{pat['id']}"), events.Actor.system())


def link_code(db: Session, actor: events.Actor, patient_id: str) -> dict:
    """Одноразовый код привязки (3 дня). Ссылка t.me/<бот>?start=<код> — если задано имя бота (DMD_TG_BOT_NAME)."""
    import os
    import secrets

    from .models import TgLink
    code = secrets.token_hex(4).upper()
    db.add(TgLink(code=code, patient_id=patient_id, created_by=actor.account_id, created_at=clock.now()))
    db.flush()
    bot = os.environ.get("DMD_TG_BOT_NAME", "").strip().lstrip("@")
    return {"code": code, "link": f"https://t.me/{bot}?start={code}" if bot else None, "command": f"/start {code}", "bot": bot or None,
            "telegram": bool(cabinet.bot_token())}


def sweep(db: Session) -> int:
    """Молчит больше суток — опрос прерван; отвеченное остаётся, остальное спросит медсестра."""
    n = 0
    for s in db.scalars(select(RemoteSurvey).where(RemoteSurvey.state.in_(OPEN), RemoteSurvey.updated_at < clock.now() - timedelta(hours=IDLE_HOURS))):
        pat = patients.info(db, s.patient_id)
        s.result = {f["code"]: e for f in _forms(db, s) for e in [evaluate(f, s.answers.get(f["code"], {}), pat)] if e}
        s.alarm = s.alarm or any(e["level"] == "bad" for e in s.result.values())
        s.state = "abandoned"
        n += 1
    return n


def out(s: RemoteSurvey, full: bool = False) -> dict:
    o = {"id": s.id, "patient_id": s.patient_id, "state": s.state, "channel": s.channel, "lang": s.lang, "programs": s.programs, "forms": [f["code"] for f in s.forms],
         "answered": sum(len(v) for v in s.answers.values()), "skipped": s.skipped, "alarm": s.alarm, "result": s.result,
         "created_at": s.created_at.isoformat(), "updated_at": s.updated_at.isoformat()}
    if full:
        o.update({"answers": s.answers, "log": s.log})
    return o


def on_update(update: dict) -> None:
    """Обработчик обновлений Telegram: своя сессия базы на каждое обновление."""
    from dmd.core.db import session_scope
    if "callback_query" in update:
        cq = update["callback_query"]
        BOT.ack(cq["id"])
        chat, kw = cq["message"]["chat"]["id"], {"data": cq.get("data")}
    elif "message" in update:
        m = update["message"]
        if m.get("chat", {}).get("type") != "private":
            return
        chat = m["chat"]["id"]
        kw = {"voice": m["voice"]} if "voice" in m else {"text": m.get("text", "")}
    else:
        return
    with session_scope() as db:
        handle(db, str(chat), **kw)


if on_update not in cabinet.bot_handlers:
    cabinet.bot_handlers.append(on_update)
