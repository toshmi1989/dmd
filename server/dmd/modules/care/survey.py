"""Голосовой помощник дистанционного скрининга (ТЗ 7.3, шаг 4). Два канала одного сценария:

- «sim_call» — имитация звонка на экране семейного врача и медсестры: робот говорит (синтез в браузере или сервисом), ведущий отвечает
  голосом за пациента (распознавание в браузере или сервисом) или текстом. Массовый обзвон — по группам контингента (пол, возраст, опросники).
- «tg_voice» — разговор в личке бота Telegram: вопрос текстом с кнопками (голосом — только если администратор включил), ответ кнопкой,
  текстом или голосом. Бот Telegram звонить не может: в Bot API звонков нет.

Настройки (порог понимания, число переспросов, язык, речь, бот) — у администратора, care/voice_config.py. Голос распознаётся, ответ понимается жёстким сценарием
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

from . import ai, recordings, speech, talk, voice_config
from .models import RemoteSurvey
from .understand import UNKNOWN, understand
from .understand import forms as understand_forms

BOT = cabinet.Bot()            # в тестах подменяется записывающим двойником
SIM, TG, CAB = "sim_call", "tg_voice", "cabinet"           # CAB — пациент сам заполняет в кабинете (WebView в Telegram или браузер)
_said: dict[str, list[dict]] = {}      # имитация звонка: что робот сказал за этот запрос (id опроса → реплики); забирает HTTP-обработчик
ASKED = ("yesno", "choice", "number")       # голосом задаются только закрытые вопросы и числа; свободный текст — медсестре
OPEN = ("consent", "active")
IDLE_HOURS = 24                 # молчит дольше — опрос прерван, не ответившее — медсестре (по умолчанию; меняет администратор)
LANG_WORDS = ("rus", "ruscha", "русск", "по-русски", "rusch")
UZ_WORDS = ("oʻzbek", "ozbek", "uzbek", "узбек", "ўзбек")
LATER_WORDS = ("keyin", "позже", "potom", "потом", "band", "занят")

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
    "welcome": {"uz": "Assalomu alaykum! Bu DMED bemor kabineti (sinov, oʻylab topilgan maʼlumotlar). Kabinetda: qabulga yozilish, "
                       "tashrif bosqichlari haqida xabarlar, tahlil natijalari, retseptlar va skrining soʻrovnomasi.",
                "ru": "Здравствуйте! Это кабинет пациента DMED (прототип, вымышленные данные). В кабинете: запись на приём, уведомления "
                      "о каждом этапе визита, результаты анализов, рецепты и опрос скрининга."},
    "open_cabinet": {"uz": "Kabinetni ochish", "ru": "Открыть кабинет"},
    "linked": {"uz": "Telegram {name} kartasiga ulandi. Endi poliklinika sizga skrining savollarini shu yerda yuborishi mumkin.",
               "ru": "Telegram привязан к карте пациента {name}. Теперь поликлиника может присылать сюда вопросы скрининга."},
    "bad_code": {"uz": "Havola eskirgan yoki notoʻgʻri. Hamshiradan yangisini soʻrang.", "ru": "Ссылка устарела или неверна. Попросите у медсестры новую."},
    "call_hi": {"uz": "Assalomu alaykum, {name}!", "ru": "Здравствуйте, {name}!"},
    "call_hello": {"uz": "Bu {clinic}dan qoʻngʻiroq. Oilaviy shifokoringiz — {doctor}. Rejali skrining uchun {n} ta qisqa savol bermoqchimiz, "
                         "taxminan {min} daqiqa. Javoblaringizni faqat shifokoringiz koʻradi. Davom etamizmi? Ha yoki yoʻq deb ayting. Rus tilida gaplashish uchun «ruscha» deng.",
                   "ru": "Вам звонят из {clinic}. Ваш семейный врач — {doctor}. Для планового скрининга хотим задать {n} коротких вопросов, "
                         "около {min} минут. Ответы увидит только ваш врач. Продолжим? Скажите «да» или «нет». Чтобы говорить по-узбекски, скажите «узбекский»."},
    # Нейроголос говорит только заранее подготовленное — приветствие без имён пациента и врача и без числа вопросов
    "call_hi_plain": {"uz": "Assalomu alaykum!", "ru": "Здравствуйте!"},
    "call_hello_plain": {"uz": "Bu {clinic}dan qoʻngʻiroq. Rejali skrining uchun bir nechta qisqa savol bermoqchimiz. Javoblaringizni faqat "
                               "shifokoringiz koʻradi. Davom etamizmi? Ha yoki yoʻq deb ayting. Rus tilida gaplashish uchun «ruscha» deng.",
                         "ru": "Вам звонят из {clinic}. Для планового скрининга хотим задать несколько коротких вопросов. Ответы увидит только "
                               "ваш врач. Продолжим? Скажите «да» или «нет». Чтобы говорить по-узбекски, скажите «узбекский»."},
    "options": {"uz": "Variantlar: {opts}.", "ru": "Варианты: {opts}."},
    "or": {"uz": "yoki", "ru": "или"},
    "say_num": {"uz": "Raqam bilan ayting.", "ru": "Назовите числом."},
    "yes_no": {"uz": "Ha yoki yoʻq deb javob bering.", "ru": "Ответьте «да» или «нет»."},
    "bye": {"uz": "Salomat boʻling!", "ru": "Будьте здоровы!"},
    "call_later": {"uz": "Yaxshi, keyinroq qoʻngʻiroq qilamiz. Salomat boʻling!", "ru": "Хорошо, перезвоним позже. Будьте здоровы!"},
    "hung_up": {"uz": "Qoʻngʻiroq uzildi.", "ru": "Звонок прерван."},
    "idle": {"uz": "Yozuv, xabarlar, natijalar va skrining soʻrovnomasi — kabinetda.", "ru": "Запись, уведомления, результаты и опрос скрининга — в кабинете."},
}


def _t(key: str, lang: str, **kw) -> str:
    return S[key][lang].format(**kw)


def _label(x: dict, lang: str) -> str:
    return x.get(lang) or x.get("uz") or x.get("ru") or ""


def _cfg() -> dict:
    return voice_config.get()["assistant"]


def _say(s: RemoteSurvey, text: str, buttons: list | None = None, kind: str = "say") -> bool:
    """Реплика робота. Звонок — в очередь ответа HTTP (говорит браузер или сервис синтеза); Telegram — текст с кнопками,
    голосом — только если администратор включил. Возвращает, озвучена ли реплика."""
    if s.channel == SIM:
        _said.setdefault(s.id, []).append({"kind": kind, "text": text, "lang": s.lang, "rec": bool(recordings.get(text, s.lang))})
        return True
    if s.channel == CAB:
        return False                    # кабинет — форма на экране, роботу говорить некуда
    voiced = False
    if voice_config.get()["telegram"]["voice"]:
        audio = speech.tts(text, s.lang)
        if audio:
            BOT.voice(s.chat_id, *audio)
            voiced = True
    BOT.text(s.chat_id, text, buttons)
    return voiced


def said(survey_id: str) -> list[dict]:
    return _said.pop(survey_id, [])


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


HINTS = {"consent": {"uz": ["Ha", "Ha mayli", "Yoʻq", "Keyinroq", "Hozir bandman", "Ruscha"], "ru": ["Да", "Да конечно", "Нет", "Позже", "Я занят", "По-узбекски"]},
         "yesno": {"uz": ["Ha", "Yoʻq", "Albatta", "Hech qachon", "Bilmayman"], "ru": ["Да", "Нет", "Конечно", "Никогда", "Не знаю"]},
         "dk": {"uz": ["Bilmayman", "Bilmadim"], "ru": ["Не знаю", "Не помню"]}}


def hints(db: Session, s: RemoteSurvey) -> list[str]:
    """Что пациент, скорее всего, ответит сейчас — подсказка распознаванию (сервис Ovoz сначала ищет среди них).
    Числа и свободные ответы — без подсказок: их распознают целиком."""
    lang = s.lang if s.lang in ("uz", "ru") else "uz"
    if s.state == "consent":
        return HINTS["consent"][lang]
    if s.state != "active":
        return []
    nxt = _next(db, s, patients.info(db, s.patient_id))
    if not nxt:
        return []
    f = nxt[1]
    if f["type"] == "yesno":         # и глаголом вопроса: «Ichdingizmi?» — «ichmadim», «ichganman»
        return HINTS["yesno"][lang] + (understand_forms(_label(f.get("say") or f["label"], lang)) if lang == "uz" else [])
    if f["type"] == "choice":
        return [_label(o.get("say") or o["label"], lang) for o in f["options"]][:40] + HINTS["dk"][lang]
    return []


def call_phrases(db: Session, s: RemoteSurvey) -> list[str]:
    """Что робот скажет в этом звонке, кроме обращения по имени: вопросы, переспросы, ответы. Сервис синтеза озвучивает их заранее,
    пока идёт приветствие, — тогда вопрос звучит сразу, без паузы на синтез."""
    lang = s.lang
    pat = patients.info(db, s.patient_id)
    out: list[str] = []
    for form in _forms(db, s):
        visible = set(forms.run(form, s.answers.get(form["code"], {}), pat)["visible"]) | {f["code"] for f in form["fields"]}
        for f in form["fields"]:
            if f["code"] in visible and f["type"] in ASKED and f.get("remote", True) and not f.get("retired"):
                out += _field_phrases(f, lang)
    return list(dict.fromkeys(out + _static_phrases(lang)))


def _static_phrases(lang: str) -> list[str]:
    out = [_t(k, lang) for k in ("yes_no", "declined", "call_later", "hung_up", "call_hi_plain", "again", "skip")] + talk.phrases(lang)
    return out + [_t("thanks", lang) + " " + _t("bye", lang), _t("thanks", lang) + "\n\n" + _t("alarm", lang) + " " + _t("bye", lang)]


def _field_phrases(f: dict, lang: str) -> list[str]:
    return [question(f, lang, spoken=True)]


def all_phrases(db: Session) -> dict[str, list[str]]:
    """Всё, что робот может сказать в любом звонке, — для озвучки нейроголосом заранее («Ovozlarni tayyorlash»): вопросы всех
    действующих опросников скрининга с переспросами, приветствие для каждого учреждения прикрепления, ответы робота."""
    clinics = [org.node_info(db, n)["name"] for n in patients.attach_nodes(db)]
    out: dict[str, list[str]] = {}
    for lang in ("uz", "ru"):
        got: list[str] = []
        for form in registry.published_by_prefix(db, "scr."):
            for f in form["fields"]:
                if f["type"] in ASKED and f.get("remote", True) and not f.get("retired"):
                    got += _field_phrases(f, lang)
        got += [_t("call_hello_plain", lang, clinic=c) for c in sorted(set(clinics))]
        out[lang] = list(dict.fromkeys(got + _static_phrases(lang)))
    return out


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
    q = question(f, s.lang, spoken=s.channel == SIM)
    if s.channel == SIM:                  # вступление — отдельной репликой: вопрос озвучен заранее один раз, без вариантов с приставками
        if prefix:
            _say(s, prefix, kind="ask")
        voiced = _say(s, q, kind="ask")
    else:
        tail = _t("num", s.lang) if f["type"] == "number" else (_t("voice_or_button", s.lang) if speech.enabled()["stt"] else "")
        voiced = _say(s, "\n".join(x for x in (prefix, q, tail) if x), _buttons(f, s.lang), kind="ask")
    s.log = s.log + [{"at": clock.now().isoformat(), "kind": "ask", "form": form["code"], "field": f["code"], "text": q, "voice": voiced}]


def question(f: dict, lang: str, spoken: bool = False) -> str:
    """Текст вопроса. По телефону кнопок нет: варианты выбора зачитываются, к числу — «назовите числом».
    «say» у поля — как спросить вслух, если подпись поля короткая («Boʻy» → «Boʻyingiz necha santimetr?»)."""
    if not spoken:
        q = _label(f["label"], lang)
        return q + (f" ({_label(f['hint'], lang)})" if f.get("hint") else "")
    q = _label(f.get("say") or f["label"], lang).rstrip()
    if f["type"] == "choice":
        labels = [_label(o.get("say") or o["label"], lang) for o in f["options"]]
        opts = ", ".join(labels[:-1]) + f" {_t('or', lang)} " + labels[-1] if len(labels) > 1 else labels[0]
        return f"{q} {_t('options', lang, opts=opts)}"
    if f["type"] == "number":
        if not f.get("say"):
            q = q if q.endswith("?") else f"{q}{(', ' + f['unit']) if f.get('unit') else ''}?"
        return f"{q} {_t('say_num', lang)}"
    return q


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
    _say(s, _t("thanks", s.lang) + ("\n\n" + _t("alarm", s.lang) if s.alarm else "") + (" " + _t("bye", s.lang) if s.channel == SIM else ""), kind="done")
    s.log = s.log + [{"at": clock.now().isoformat(), "kind": "done", "alarm": s.alarm}]
    events.publish(db, events.Event("care.survey_done", {"alarm": s.alarm, "forms": len(res)}, s.node_id, f"patient:{s.patient_id}"), events.Actor.system())


# ── Запуск медсестрой ──

def start(db: Session, actor: events.Actor, patient_id: str, due: list[dict], channel: str = TG, lang: str | None = None) -> RemoteSurvey:
    """due — программы из remote.build для этого пациента (что положено и какие опросники). channel — Telegram или имитация звонка."""
    chat = cabinet.chat_of(db, patient_id) if channel == TG else "sim"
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
    lang = lang or (cabinet.lang_of(db, patient_id) if channel == TG else _cfg()["lang"])
    s = RemoteSurvey(id=new_id(), patient_id=patient_id, node_id=pat["node_id"], channel=channel, chat_id=chat, lang=lang if lang in ("uz", "ru") else "uz",
                     state="consent", programs=[p["code"] for p in due], forms=[{"code": f["code"], "version": f["version"]} for f in fs], pos={}, answers={},
                     skipped=[], log=[], result={}, alarm=False, created_by=actor.account_id, created_at=now, updated_at=now)
    db.add(s)
    db.flush()
    _hello(db, s, pat)
    events.publish(db, events.Event("care.survey_started", {"forms": codes, "channel": channel}, s.node_id, f"patient:{patient_id}"), actor)
    return s


def _hello(db: Session, s: RemoteSurvey, pat: dict) -> None:
    n = _count(db, _forms(db, s), pat)
    doc = identity.account_labels(db, [pat["doctor_id"]]).get(pat["doctor_id"], {}).get("display_name") if pat.get("doctor_id") else None
    first = pat["full_name"].split()[1] if len(pat["full_name"].split()) > 1 else pat["full_name"]
    text = _t("call_hello" if s.channel == SIM else "hello", s.lang, name=first, clinic=org.node_info(db, s.node_id)["name"], doctor=doc or "—", n=n, min=max(1, round(n * 20 / 60)))
    if s.channel == SIM and (speech.prepared(s.lang) or recordings.count(s.lang)):     # нейроголос или живые записи: только заранее известные фразы, без имён
        hi, rest = _t("call_hi_plain", s.lang), _t("call_hello_plain", s.lang, clinic=org.node_info(db, s.node_id)["name"])
        _say(s, hi, kind="hello")
        voiced = _say(s, rest, kind="hello")
        s.log = s.log + [{"at": clock.now().isoformat(), "kind": "hello", "text": f"{hi} {rest}", "voice": voiced}]
        return
    if s.channel == SIM:
        hi = _t("call_hi", s.lang, name=first)
        _say(s, hi, kind="hello")
        text = f"{hi} {text}"
        voiced = _say(s, text[len(hi) + 1:], kind="hello")
        s.log = s.log + [{"at": clock.now().isoformat(), "kind": "hello", "text": text, "voice": voiced}]
        return
    voiced = _say(s, text, [[(_t("yes", s.lang), "c:yes"), (_t("later", s.lang), "c:later"), (_t("no", s.lang), "c:no")], [(_t("other_lang", s.lang), "c:lang")]], kind="hello")
    s.log = s.log + [{"at": clock.now().isoformat(), "kind": "hello", "text": text, "voice": voiced}]


# ── Ответы пациента (обновления Telegram) ──

def handle(db: Session, chat_id: str, *, data: str | None = None, text: str | None = None, voice: dict | None = None) -> None:
    """Обновление из Telegram: привязка по /start, иначе — ответ в открытом опросе этого чата."""
    chat_id = str(chat_id)
    if text and text.startswith("/start"):
        code = text.split(maxsplit=1)[1].strip() if len(text.split()) > 1 else ""
        if code:
            _link(db, chat_id, code)
        _welcome(chat_id, bool(code))
        return
    s = db.scalar(select(RemoteSurvey).where(RemoteSurvey.chat_id == chat_id, RemoteSurvey.channel == TG, RemoteSurvey.state.in_(OPEN))
                  .order_by(RemoteSurvey.created_at.desc()))
    if not s:
        _welcome(chat_id, True)
        return
    heard = None
    if voice:
        audio = BOT.file(voice["file_id"])
        heard = speech.stt(audio, voice.get("mime_type") or "audio/ogg", s.lang, hints(db, s)) if audio else None
        if not heard:
            respond(db, s, failed_voice=voice["file_id"])
            return
    respond(db, s, data=data, text=text, heard=heard, audio_ref=voice["file_id"] if voice else None)


def _consent_of(text: str, lang: str) -> str | None:
    """Согласие словами (по телефону кнопок нет): да / нет / позже / смена языка."""
    from .understand import norm, yesno
    n = norm(text)
    if any(w in n for w in (LANG_WORDS if lang == "uz" else UZ_WORDS)):
        return "c:lang"
    if any(w in n for w in LATER_WORDS):
        return "c:later"
    v, _ = yesno(text)
    return {"yes": "c:yes", "no": "c:no"}.get(v) if v else None


def respond(db: Session, s: RemoteSurvey, *, data: str | None = None, text: str | None = None, heard: tuple[str, float | None] | None = None,
            via: str | None = None, audio_ref: str | None = None, failed_voice: str | None = None) -> None:
    """Ответ пациента на текущую реплику. data — кнопка («c:…», «a:…»); text — набранный текст; heard — распознанный голос (текст, уверенность).
    via — откуда ответ при звонке («voice» — распознан, «text» — набран ведущим)."""
    pat = patients.info(db, s.patient_id)
    cfg = _cfg()
    s.updated_at = clock.now()
    if text and text.strip().lower() in ("/stop", "stop", "стоп"):
        data = "c:no"
    spoken = heard[0] if heard else None
    if s.state == "consent":
        if not data and (spoken or text):
            data = _consent_of(spoken or text or "", s.lang)
        if data == "c:lang":
            s.lang = "ru" if s.lang == "uz" else "uz"
            _hello(db, s, pat)
        elif data == "c:yes":
            s.state = "active"
            s.log = s.log + [{"at": clock.now().isoformat(), "kind": "consent", "value": "yes", "heard": spoken or text}]
            _ask(db, s, pat)
        elif data in ("c:no", "c:later"):
            s.state = "declined" if data == "c:no" else "abandoned"
            s.log = s.log + [{"at": clock.now().isoformat(), "kind": "consent", "value": data[2:], "heard": spoken or text}]
            key = "declined" if data == "c:no" else ("call_later" if s.channel == SIM else "later_ok")
            _say(s, _t(key, s.lang), kind="done")
        else:
            said_text = spoken or text or ""
            if said_text and _free(db, s, pat, CONSENT_FIELD, said_text, float(cfg["threshold"]), consent=True):
                return
            _say(s, _t("yes_no" if s.channel == SIM else "voice_or_button", s.lang), kind="again")
        return
    if data == "c:no":
        s.state = "declined"
        _say(s, _t("declined", s.lang), kind="done")
        return
    form = next((f for f in _forms(db, s) if f["code"] == s.pos.get("form")), None)
    field = next((f for f in form["fields"] if f["code"] == s.pos.get("field")), None) if form else None
    if not field:
        _ask(db, s, pat)
        return
    if failed_voice:
        _say(s, _t("no_voice", s.lang), _buttons(field, s.lang), kind="again")
        s.log = s.log + [{"at": clock.now().isoformat(), "kind": "answer", "form": form["code"], "field": field["code"], "via": "voice", "heard": None,
                          "value": None, "conf": 0, "audio": failed_voice}]
        return
    threshold = float(cfg["threshold"])
    said_text = None
    if data and data.startswith("a:"):
        value, conf, via = data[2:], 1.0, "button"
        if field["type"] == "number" and value != UNKNOWN:
            value, conf = None, 0.0
    elif heard:
        said_text, stt_conf = heard
        value, conf = understand(field, said_text, s.lang, threshold)
        if stt_conf is not None:
            conf = min(conf, stt_conf)
            value = value if conf >= threshold else None
        via = "voice"
    else:
        said_text = text or ""
        value, conf = understand(field, said_text, s.lang, threshold)
        via = via or "text"
    by_ai = False
    if value is None and said_text:            # правила не поняли: может, это не ответ, а «кто это?», «повторите»; иначе — ИИ (облако)
        got = _free(db, s, pat, field, said_text, threshold)
        if got is True:
            return
        if got:
            value, conf, by_ai = got["answer"], got["conf"], True       # понятое ИИ помечено для медсестры
    s.log = s.log + [{"at": clock.now().isoformat(), "kind": "answer", "form": form["code"], "field": field["code"], "via": via, "heard": said_text,
                      "value": value, "label": _value_label(field, value, s.lang), "conf": round(conf, 2), "audio": audio_ref, **({"ai": True} if by_ai else {})}]
    if value == UNKNOWN:
        s.skipped = s.skipped + [{"form": form["code"], "field": field["code"], "why": "dont_know"}]
        _ask(db, s, pat)
        return
    if value is None:
        tries = s.pos.get("tries", 0) + 1
        if tries >= int(cfg["tries"]):
            s.skipped = s.skipped + [{"form": form["code"], "field": field["code"], "why": "not_understood"}]
            _ask(db, s, pat, _t("skip", s.lang))
        else:
            s.pos = {**s.pos, "tries": tries}
            q = question(field, s.lang, spoken=s.channel == SIM)
            if s.channel == SIM:
                _say(s, _t("again", s.lang), kind="again")
                _say(s, q, kind="again")
            else:
                _say(s, f"{_t('again', s.lang)}\n{q}" + (f"\n{_t('num', s.lang)}" if field["type"] == "number" else ""), _buttons(field, s.lang), kind="again")
        return
    s.answers = {**s.answers, form["code"]: {**s.answers.get(form["code"], {}), field["code"]: value}}
    if field["type"] == "choice" and any(o["code"] == value and o.get("level") == "danger" for o in field["options"]):
        s.alarm = True
    _ask(db, s, pat)


CONSENT_FIELD = {"code": "consent", "type": "yesno", "say": {"uz": "Skrining savollariga javob berasizmi?", "ru": "Ответите на вопросы скрининга?"},
                 "label": {"uz": "Rozilik", "ru": "Согласие"}}


def _free(db: Session, s: RemoteSurvey, pat: dict, field: dict, said_text: str, threshold: float, consent: bool = False):
    """Не понятый правилами ответ. True — это была реплика («кто это?», «перезвоните»), робот ответил; dict — ИИ понял ответ
    ({"answer", "conf"}); None — не понято (переспросить)."""
    intent, note, by_ai = talk.detect(said_text), "", False
    if not intent and ai.enabled():
        got = ai.interpret(field, said_text, threshold)
        if got and "answer" in got:
            if not consent:
                return got
            if got["answer"] in ("yes", "no"):
                respond(db, s, data=f"c:{got['answer']}", text=said_text)
                return True
            return None
        if got:
            intent, note, by_ai = got["talk"], got["note"], True
    if not intent:
        return None
    talks = s.pos.get("talks", 0) + 1 if not consent else 0
    if intent in talk.CONTINUE and talks > talk.MAX_TALK:
        return None                                   # разговор по кругу — как «не понял»
    s.log = s.log + [{"at": clock.now().isoformat(), "kind": "talk", "intent": intent, "heard": said_text, **({"note": note} if note else {}),
                      **({"form": s.pos.get("form"), "field": s.pos.get("field")} if not consent else {}), **({"ai": True} if by_ai else {})}]
    if intent in ("later", "stop", "human"):
        if consent:
            s.log = s.log + [{"at": clock.now().isoformat(), "kind": "consent", "value": "no" if intent == "stop" else "later", "heard": said_text}]
        s.state = "declined" if intent == "stop" else "abandoned"
        if s.state == "abandoned" and not consent:
            hang_up_result(db, s, pat)
        key = {"stop": _t("declined", s.lang), "later": _t("call_later" if s.channel == SIM else "later_ok", s.lang), "human": talk.reply("human", s.lang)}[intent]
        _say(s, key, kind="done")
        return True
    if not consent:
        s.pos = {**s.pos, "talks": talks}
    rep = talk.reply(intent, s.lang)
    if consent:
        if intent == "repeat":
            _hello(db, s, pat)
            return True
        q = _t("yes_no" if s.channel == SIM else "voice_or_button", s.lang)
        if s.channel == SIM:
            _say(s, rep)
            _say(s, q, kind="again")
        else:
            _say(s, f"{rep}\n{q}", [[(_t("yes", s.lang), "c:yes"), (_t("later", s.lang), "c:later"), (_t("no", s.lang), "c:no")]], kind="again")
        return True
    q = question(field, s.lang, spoken=s.channel == SIM)
    if s.channel == SIM:
        _say(s, rep)
        _say(s, q, kind="again")
    else:
        _say(s, f"{rep}\n{q}", _buttons(field, s.lang), kind="again")
    return True


def hang_up_result(db: Session, s: RemoteSurvey, pat: dict) -> None:
    """Итог по уже полученным ответам (опрос прерван)."""
    s.result = {f["code"]: e for f in _forms(db, s) for e in [evaluate(f, s.answers.get(f["code"], {}), pat)] if e}
    s.alarm = s.alarm or any(e["level"] == "bad" for e in s.result.values())


def _value_label(f: dict, value, lang: str) -> str | None:
    """Как понят ответ — словами, для расшифровки разговора."""
    if value is None or value == UNKNOWN:
        return None
    if f["type"] == "yesno":
        return _t("yes" if value == "yes" else "no", lang)
    if f["type"] == "choice":
        return next((_label(o["label"], lang) for o in f["options"] if o["code"] == value), str(value))
    return f"{value} {f.get('unit', '')}".strip()


def hang_up(db: Session, s: RemoteSurvey) -> None:
    """Звонок прерван ведущим (или пациент положил трубку): отвеченное остаётся, итог — по имеющимся ответам."""
    if s.state not in OPEN:
        return
    pat = patients.info(db, s.patient_id)
    s.result = {f["code"]: e for f in _forms(db, s) for e in [evaluate(f, s.answers.get(f["code"], {}), pat)] if e}
    s.alarm = s.alarm or any(e["level"] == "bad" for e in s.result.values())
    s.state, s.updated_at = "abandoned", clock.now()
    s.log = s.log + [{"at": clock.now().isoformat(), "kind": "done", "alarm": s.alarm, "hung_up": True}]


def _welcome(chat_id: str, short: bool = False) -> None:
    """Кнопка, открывающая кабинет пациента в Telegram (WebApp). Адрес кабинета не задан — только текст."""
    url = voice_config.get()["telegram"].get("cabinet_url", "")
    text = (_t("idle", "uz") + "\n" + _t("idle", "ru")) if short else (_t("welcome", "uz") + "\n\n" + _t("welcome", "ru"))
    if url:
        BOT.webapp(chat_id, text, f"{_t('open_cabinet', 'uz')} / {_t('open_cabinet', 'ru')}", url)
    else:
        BOT.text(chat_id, text)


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
    """Одноразовый код привязки (3 дня). Ссылка t.me/<бот>?start=<код> — если администратор задал имя бота."""
    import secrets

    from .models import TgLink
    code = secrets.token_hex(4).upper()
    db.add(TgLink(code=code, patient_id=patient_id, created_by=actor.account_id, created_at=clock.now()))
    db.flush()
    bot = voice_config.get(db)["telegram"]["bot_name"].strip().lstrip("@")
    return {"code": code, "link": f"https://t.me/{bot}?start={code}" if bot else None, "command": f"/start {code}", "bot": bot or None,
            "telegram": bool(cabinet.bot_token())}


def sweep(db: Session) -> int:
    """Молчит больше суток — опрос прерван; отвеченное остаётся, остальное спросит медсестра."""
    n = 0
    for s in db.scalars(select(RemoteSurvey).where(RemoteSurvey.state.in_(OPEN), RemoteSurvey.channel != CAB, RemoteSurvey.updated_at < clock.now() - timedelta(hours=float(_cfg().get("idle_hours", IDLE_HOURS))))):
        pat = patients.info(db, s.patient_id)
        s.result = {f["code"]: e for f in _forms(db, s) for e in [evaluate(f, s.answers.get(f["code"], {}), pat)] if e}
        s.alarm = s.alarm or any(e["level"] == "bad" for e in s.result.values())
        s.state = "abandoned"
        n += 1
    return n


# ── Кабинет пациента: тот же опрос формой на экране ──

CAB_TEXT = {"done": {"uz": "Skrining soʻrovnomasi qabul qilindi. Javoblaringizni shifokoringiz koʻradi.",
                     "ru": "Опрос скрининга принят. Ваши ответы увидит ваш врач."},
            "alarm": {"uz": "Javoblaringizga koʻra shifokorga koʻrinish kerak. Hamshirangiz siz bilan bogʻlanadi.",
                      "ru": "По вашим ответам нужно показаться врачу. Медсестра свяжется с вами."}}


CAB_KEEP_DAYS = 30                 # столько дней кабинет показывает итог законченного опроса, а не новый пустой


def _cab_field(f: dict) -> bool:
    return f["type"] in ASKED and f.get("remote", True) and not f.get("retired")


def cabinet_view(db: Session, patient_id: str, due: list[dict]) -> dict:
    """Что пациенту заполнить: последний опрос кабинета (открытый — продолжить) или положенные опросники. Поля — только дистанционные,
    вопрос — разговорной формулировкой («say»), если она есть."""
    s = db.scalar(select(RemoteSurvey).where(RemoteSurvey.patient_id == patient_id, RemoteSurvey.channel == CAB).order_by(RemoteSurvey.created_at.desc()))
    if s and s.state not in OPEN and (s.state != "done" or clock.now() - s.updated_at > timedelta(days=CAB_KEEP_DAYS)):
        s = None                        # прерван или давно закончен — заполнять заново, если положено
    fs = _forms(db, s) if s else [registry.published(db, c) for c in dict.fromkeys(f["code"] for p in due for f in p["forms"])]
    forms_out = [{**f, "fields": [{**x, "label": x.get("say") or x["label"]} if _cab_field(x) else {**x, "remote": False} for x in f["fields"]]} for f in fs]
    return {"due": [{"code": p["code"], "title": p["title"]} for p in due], "forms": forms_out,
            "survey": {**out(s), "answers": s.answers} if s else None}


def cabinet_save(db: Session, account_id: str, patient_id: str, due: list[dict], answers: dict, finish: bool) -> RemoteSurvey:
    """Ответы из кабинета. Проверяются по описанию поля (да/нет, вариант из списка, число в пределах); finish — итог как у опроса
    ботом: результат опросников, тревога, неотвеченное — медсестре. Начатый медсестрой опрос ботом или звонком прерывается."""
    s = db.scalar(select(RemoteSurvey).where(RemoteSurvey.patient_id == patient_id, RemoteSurvey.channel == CAB, RemoteSurvey.state.in_(OPEN)))
    pat = patients.info(db, patient_id)
    if not s:
        if not due:
            raise DomainError("care.nothing_due", "Сейчас вам не положен опрос скрининга.")
        for old in db.scalars(select(RemoteSurvey).where(RemoteSurvey.patient_id == patient_id, RemoteSurvey.state.in_(OPEN))):
            old.state = "abandoned"
        codes = list(dict.fromkeys(f["code"] for p in due for f in p["forms"]))
        fs = [registry.published(db, c) for c in codes]
        now = clock.now()
        s = RemoteSurvey(id=new_id(), patient_id=patient_id, node_id=pat["node_id"], channel=CAB, chat_id="cabinet", lang=cabinet.lang_of(db, patient_id) or "uz",
                         state="active", programs=[p["code"] for p in due], forms=[{"code": f["code"], "version": f["version"]} for f in fs], pos={}, answers={},
                         skipped=[], log=[], result={}, alarm=False, created_by=account_id, created_at=now, updated_at=now)
        db.add(s)
        db.flush()
        events.publish(db, events.Event("care.survey_started", {"forms": codes, "channel": CAB}, s.node_id, f"patient:{patient_id}"), events.Actor(account_id, None))
    new = {k: dict(v) for k, v in s.answers.items()}
    for form in _forms(db, s):
        got = answers.get(form["code"]) or {}
        fields = {f["code"]: f for f in form["fields"] if _cab_field(f)}
        for code, v in got.items():
            f = fields.get(code)
            if f is None:
                continue
            if v is None or v == "":
                new.setdefault(form["code"], {}).pop(code, None)
                continue
            if f["type"] == "yesno" and v not in ("yes", "no") or f["type"] == "choice" and v not in {o["code"] for o in f["options"]}:
                raise DomainError("care.bad_answer", f"Ответ на «{_label(f['label'], 'ru')}» не из списка.")
            if f["type"] == "number":
                try:
                    v = float(v)
                except (TypeError, ValueError):
                    raise DomainError("care.bad_answer", f"«{_label(f['label'], 'ru')}»: нужно число.") from None
                if v < f.get("min", v) or v > f.get("max", v):
                    raise DomainError("care.bad_answer", f"«{_label(f['label'], 'ru')}»: от {f.get('min')} до {f.get('max')}.")
                v = int(v) if v.is_integer() else v
            new.setdefault(form["code"], {})[code] = v
        # скрытые новыми ответами вопросы не храним
        if form["code"] in new:
            visible = set(forms.run(form, new[form["code"]], pat)["visible"])
            new[form["code"]] = {k: v for k, v in new[form["code"]].items() if k in visible}
    s.answers, s.updated_at = new, clock.now()
    if finish:
        left = [{"form": form["code"], "field": f["code"], "why": "not_answered"} for form in _forms(db, s)
                for f in form["fields"] if _cab_field(f) and f["code"] in forms.run(form, new.get(form["code"], {}), pat)["visible"] and f["code"] not in new.get(form["code"], {})]
        s.skipped = left
        rows = []
        for form in _forms(db, s):                       # в журнал — вопрос и ответ, как у бота: медсестра видит, что ответил пациент
            for f in form["fields"]:
                if f["code"] in new.get(form["code"], {}) and _cab_field(f):
                    v = new[form["code"]][f["code"]]
                    shown = next((_label(o["label"], s.lang) for o in f.get("options", []) if o["code"] == v), None) if f["type"] == "choice" \
                        else _t("yes" if v == "yes" else "no", s.lang) if f["type"] == "yesno" else str(v)
                    rows.append({"at": clock.now().isoformat(), "kind": "answer", "field": f["code"], "via": "form", "value": v,
                                 "label": f"{_label(f.get('say') or f['label'], s.lang)} — {shown}"})
        s.log = s.log + rows
        _finish(db, s, pat)
        lang_text = lambda k: (CAB_TEXT[k]["ru"], CAB_TEXT[k]["uz"])
        cabinet.notify(db, patient_id, "screening", *lang_text("alarm" if s.alarm else "done"), channels=("cabinet", "telegram"))
    db.flush()
    return s


def out(s: RemoteSurvey, full: bool = False) -> dict:
    o = {"id": s.id, "patient_id": s.patient_id, "via": s.channel, "state": s.state, "channel": s.channel, "lang": s.lang, "programs": s.programs, "forms": [f["code"] for f in s.forms],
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


voice_config_token = lambda: voice_config.get()["telegram"]["token"]      # noqa: E731
cabinet.set_bot_token_source(voice_config_token)
