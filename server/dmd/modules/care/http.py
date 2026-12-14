from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from dmd.core.db import get_db
from dmd.core.errors import NotFound
from dmd.modules.identity.contract import Principal, actor, auth, can, require, scope_nodes
from dmd.modules.patients import contract as patients
from dmd.modules.registry import contract as registry

from . import service
from .models import CareEvent, Dispensary, Outreach, Pregnancy, Vaccination

router = APIRouter(prefix="/api/care", tags=["care"])
WORK, DISP, VAC, OUT = "care.work", "care.dispensary", "care.vaccinate", "care.outreach"


def _pnode(db: Session, patient_id: str) -> str:
    return patients.info(db, patient_id)["node_id"]


@router.get("/worklist")
def worklist(kind: str | None = None, days: int = 14, state: str = "planned", p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.worklist(db, scope_nodes(db, p, WORK), kind, min(max(days, 0), 365), state)


class DoneIn(BaseModel):
    risk: str | None = None
    notes: str = ""
    next_on: date | None = None
    record: dict[str, Any] | None = None


def _event(db: Session, p: Principal, event_id: str) -> CareEvent:
    e = db.get(CareEvent, event_id)
    if not e:
        raise NotFound("care.event_not_found", "Контакт не найден.")
    require(db, p, WORK, e.node_id)
    return e


@router.post("/events/{event_id}/done")
def done(event_id: str, body: DoneIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.out(db, service.complete(db, actor(request, p), _event(db, p, event_id), risk=body.risk, notes=body.notes, next_on=body.next_on, record=body.record))


class MissIn(BaseModel):
    reason: str
    notes: str = ""


@router.post("/events/{event_id}/miss")
def miss(event_id: str, body: MissIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.out(db, service.miss(db, actor(request, p), _event(db, p, event_id), body.reason, body.notes))


@router.get("/patient/{patient_id}")
def patient_card(patient_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, WORK, _pnode(db, patient_id))
    evs = db.scalars(select(CareEvent).where(CareEvent.patient_id == patient_id).order_by(CareEvent.due_date))
    preg = db.scalars(select(Pregnancy).where(Pregnancy.patient_id == patient_id).order_by(Pregnancy.registered_on.desc()))
    pat = patients.info(db, patient_id)
    cal = service.vaccine_calendar(db)
    recs = list(db.scalars(select(Vaccination).where(Vaccination.patient_id == patient_id)))
    return {"patient": pat, "events": [service.out(db, e, False) for e in evs], "pregnancies": [service.pregnancy_out(db, g) for g in preg],
            "dispensary": service.dispensary_of(db, patient_id), "vaccinations": service.vaccinations_of(db, patient_id),
            "vac_plan": service.vaccine_plan(pat, recs, cal, service.today()) if pat["age"] < 18 else [],
            "vac_calendar": {"draft": cal["draft"], "basis": cal["basis"], "source_url": cal["source_url"]}}


@router.post("/patient/{patient_id}/child-plan", status_code=201)
def child_plan(patient_id: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """График универсального патронажа ребёнка по дате рождения (дети до 5 лет)."""
    info = patients.info(db, patient_id)
    require(db, p, WORK, info["node_id"])
    from datetime import date as d
    return {"created": service.child_schedule(db, patient_id, info["node_id"], d.fromisoformat(info["birth_date"]))}


class PregnancyIn(BaseModel):
    edd: date | None = None
    weeks: int | None = None
    risk: str = "low"
    factors: list[str] = []


@router.post("/patient/{patient_id}/pregnancy", status_code=201)
def pregnancy(patient_id: str, body: PregnancyIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, WORK, _pnode(db, patient_id))
    return service.pregnancy_out(db, service.register_pregnancy(db, actor(request, p), patient_id, edd=body.edd, weeks=body.weeks, risk=body.risk, factors=body.factors))


class DeliverIn(BaseModel):
    on: date
    discharge_on: date | None = None
    outcome: str = ""
    child_name: str | None = None
    child_sex: str | None = None


@router.post("/pregnancy/{pregnancy_id}/deliver")
def deliver(pregnancy_id: str, body: DeliverIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    g = db.get(Pregnancy, pregnancy_id)
    if not g:
        raise NotFound("care.pregnancy_not_found", "Беременность не найдена.")
    require(db, p, WORK, g.node_id)
    child = {"full_name": body.child_name, "sex": body.child_sex} if body.child_name and body.child_sex else None
    return service.pregnancy_out(db, service.deliver(db, actor(request, p), g, on=body.on, discharge_on=body.discharge_on, outcome=body.outcome, child=child))


@router.get("/dispensary/registry")
def registry_list(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    scope_nodes(db, p, WORK)
    d = registry.published(db, "dict.dispensary.registry")
    return {"items": [{"code": i["code"], "no": i["no"], "icd": i["icd"], "title": i["title"], "min_per_year": i["min_per_year"], "duration": i["duration"]} for i in d["items"]], "multimorbidity_min": d["multimorbidity_min"]}


class EnrolIn(BaseModel):
    nosology: str
    basis: str
    started_on: date | None = None


@router.post("/patient/{patient_id}/dispensary", status_code=201)
def enrol(patient_id: str, body: EnrolIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, DISP, _pnode(db, patient_id))
    service.enrol(db, actor(request, p), patient_id, body.nosology, body.basis, body.started_on)
    return service.dispensary_of(db, patient_id)


class ExitIn(BaseModel):
    reason: str
    on: date | None = None


@router.post("/dispensary/{dispensary_id}/exit")
def exit_(dispensary_id: str, body: ExitIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    d = db.get(Dispensary, dispensary_id)
    if not d:
        raise NotFound("care.dispensary_not_found", "Запись диспансерного учёта не найдена.")
    require(db, p, DISP, d.node_id)
    service.exit_dispensary(db, actor(request, p), d, body.reason, body.on)
    return service.dispensary_of(db, d.patient_id)


class VaccinationIn(BaseModel):
    vaccine: str
    state: str = "done"
    dose_no: int = 1
    given_on: date | None = None
    series: str = ""
    expiry: date | None = None
    site: str = ""
    route: str = ""
    reaction: str = ""
    reason: str = ""
    review_on: date | None = None
    consent: bool = False


@router.post("/patient/{patient_id}/vaccination", status_code=201)
def vaccination(patient_id: str, body: VaccinationIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, VAC, _pnode(db, patient_id))
    service.vaccinate(db, actor(request, p), patient_id, **body.model_dump())
    return service.vaccinations_of(db, patient_id)


@router.get("/vaccines")
def vaccines(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    scope_nodes(db, p, WORK)
    return registry.published(db, "dict.vaccines")["items"]


class OutreachIn(BaseModel):
    node_id: str
    day: date
    mahalla: str
    time_from: str = ""
    time_to: str = ""
    staff: list[str] = []
    services: list[str] = []
    reason: str = "distance"
    order_no: str = ""


@router.post("/outreach", status_code=201)
def outreach_plan(body: OutreachIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, OUT, body.node_id)
    service.outreach_plan(db, actor(request, p), **body.model_dump())
    return service.outreach_month(db, [body.node_id], body.day.strftime("%Y-%m"))


class ReportIn(BaseModel):
    served: int
    services: dict[str, int] = {}
    diseases: str = ""
    plans: str = ""
    referrals: int = 0


@router.post("/outreach/{outreach_id}/report")
def outreach_report(outreach_id: str, body: ReportIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    o = db.get(Outreach, outreach_id)
    if not o:
        raise NotFound("care.outreach_not_found", "Выезд не найден.")
    require(db, p, OUT, o.node_id)
    service.outreach_report(db, actor(request, p), o, body.model_dump())
    return service.outreach_month(db, [o.node_id], o.day.strftime("%Y-%m"))


@router.get("/outreach/month")
def outreach_month(month: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    return service.outreach_month(db, scope_nodes(db, p, OUT), month)


def _my_panel(db: Session, p: Principal, who: str) -> list[dict]:
    """Контингент, прикреплённый ко мне как к семейному врачу (who=doctor) или семейной медсестре (who=nurse)."""
    from dmd.core.errors import DomainError
    if who not in ("doctor", "nurse"):
        raise DomainError("care.bad_who", "who: doctor или nurse.")
    pats = patients.panel(db, **({"doctor_id": p.actor_id} if who == "doctor" else {"nurse_id": p.actor_id}))
    for node in {x["node_id"] for x in pats}:
        require(db, p, WORK, node)
    if not scope_nodes(db, p, WORK) and scope_nodes(db, p, WORK) is not None:
        require(db, p, WORK, None)
    return pats


@router.get("/district")
def district(who: str = "doctor", p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """«Mening uchastkam»: контингент участка, планы и показатели."""
    from . import district as dash
    return dash.build(db, _my_panel(db, p, who), who)


def _patient_here(db: Session, p: Principal, patient_id: str) -> dict:
    pat = patients.info(db, patient_id)
    require(db, p, WORK, pat["node_id"])
    return pat


@router.post("/screening/remote/{patient_id}/tg-link")
def screening_tg_link(patient_id: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Пилот голосового помощника (ТЗ 7.3, шаг 4): одноразовая ссылка привязки Telegram пациента к его карте."""
    from . import survey
    _patient_here(db, p, patient_id)
    return survey.link_code(db, actor(request, p), patient_id)


@router.post("/screening/remote/{patient_id}/survey", status_code=201)
def screening_survey_start(patient_id: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Запустить опрос ботом в личке Telegram: опросники программ, положенных пациенту сейчас."""
    from . import remote, survey
    pat = _patient_here(db, p, patient_id)
    row = patients.panel_row(db, patient_id)
    due = next((i["programs"] for i in remote.build(db, [row])["items"]), [])
    return survey.out(survey.start(db, actor(request, p), pat["id"], due))


@router.get("/screening/surveys")
def screening_surveys(who: str = "nurse", p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Опросы по моему участку: состояние, итог, тревога."""
    from . import survey
    from .models import RemoteSurvey
    pats = {x["id"]: x for x in _my_panel(db, p, who)}
    rows = db.scalars(select(RemoteSurvey).where(RemoteSurvey.patient_id.in_(list(pats))).order_by(RemoteSurvey.created_at.desc()).limit(200)) if pats else []
    return [{**survey.out(r), "full_name": pats[r.patient_id]["full_name"], "age": pats[r.patient_id]["age"]} for r in rows]


@router.get("/screening/surveys/{survey_id}")
def screening_survey(survey_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Разговор целиком: что спросили, что услышали, как поняли — медсестра проверяет перед подтверждением на визите."""
    from . import survey
    from .models import RemoteSurvey
    r = db.get(RemoteSurvey, survey_id)
    if not r:
        raise NotFound("care.survey_not_found", "Опрос не найден.")
    require(db, p, WORK, r.node_id)
    return survey.out(r, full=True)


@router.post("/tg/webhook")
async def tg_webhook(request: Request):
    """Вебхук Telegram (вместо длинного опроса). Секрет — заголовок X-Telegram-Bot-Api-Secret-Token; задаёт администратор."""
    import hmac

    from fastapi.concurrency import run_in_threadpool

    from dmd.core.db import session_scope
    from dmd.core.errors import Forbidden
    from dmd.modules.cabinet import contract as cabinet

    from . import survey, voice_config  # noqa: F401 — survey регистрирует обработчик

    def _secret() -> str:
        with session_scope() as db:
            return voice_config.load(db)["telegram"]["webhook_secret"]
    secret = await run_in_threadpool(_secret)
    if not secret or not hmac.compare_digest(request.headers.get("X-Telegram-Bot-Api-Secret-Token", ""), secret):
        raise Forbidden("care.tg_secret", "Неверный секрет вебхука.")
    await run_in_threadpool(cabinet.bot_dispatch, await request.json())
    return {"ok": True}


# ── Опрос скрининга в кабинете пациента (WebView бота или браузер) ──

def _my_due(db: Session, p: Principal) -> tuple[str, list[dict]]:
    from dmd.modules.cabinet import contract as cabinet

    from . import remote
    pid = cabinet.patient_of(db, p.account.id)
    return pid, next((i["programs"] for i in remote.build(db, [patients.panel_row(db, pid)])["items"]), [])


@router.get("/m/screening")
def cabinet_screening(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Пациенту: положенные опросники скрининга (только вопросы, на которые можно ответить дома) и его последний опрос."""
    from . import survey
    pid, due = _my_due(db, p)
    return survey.cabinet_view(db, pid, due)


class CabScreeningIn(BaseModel):
    answers: dict[str, dict[str, Any]] = {}
    finish: bool = False


@router.put("/m/screening")
def cabinet_screening_save(body: CabScreeningIn, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Сохранить ответы; finish — отправить: итог опросников, тревога медсестре, неотвеченное — ей же."""
    from . import survey
    pid, due = _my_due(db, p)
    survey.cabinet_save(db, p.account.id, pid, due, body.answers, body.finish)
    return survey.cabinet_view(db, pid, due)


# ── Голосовой помощник: настройки (администратор) и имитация звонка (врач, медсестра) ──

VOICE_MANAGE = "integrations.manage"


@router.get("/voice/settings")
def voice_settings(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Настройки бота Telegram и речи. Секреты — маской."""
    from . import voice_config
    require(db, p, VOICE_MANAGE, None)
    return voice_config.public(voice_config.load(db), voice_config.saved(db))


@router.put("/voice/settings")
def voice_settings_save(body: dict[str, Any], request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    from dmd.core import events

    from . import voice_config
    require(db, p, VOICE_MANAGE, None)
    a = actor(request, p)
    d = voice_config.save(db, a.account_id, body)
    # В журнал — что поменялось по разделам, без значений: там секреты.
    events.publish(db, events.Event("care.voice_settings_saved", {"groups": sorted(k for k in body if k in voice_config.DEFAULTS)}, None, "voice:settings"), a)
    if "speech" in body:
        _prepare_in_background(db)
    if "telegram" in body and d["telegram"]["token"] and d["telegram"].get("cabinet_url"):
        import threading

        from dmd.modules.cabinet import contract as cabinet
        threading.Thread(target=cabinet.bot_set_menu, args=(d["telegram"]["cabinet_url"], "Kabinet"), daemon=True).start()
    return voice_config.public(d, True)


def _prepare_in_background(db: Session) -> None:
    """Выбран нейроголос — сразу отдать сервису все фразы на подготовку (иначе первые звонки звучат временным голосом)."""
    import threading

    from . import speech, survey, voice_config
    try:
        voice_config.get(db)                    # кеш настроек — из этой же сессии: новые значения ещё не зафиксированы
        if not speech.prepared("uz") and not speech.prepared("ru"):
            return
        phrases = survey.all_phrases(db)
    except Exception:  # noqa: BLE001 — сервис недоступен: администратор нажмёт «Ovozlarni tayyorlash» позже
        return
    threading.Thread(target=speech.prepare, args=(phrases,), name="tts-prepare", daemon=True).start()


@router.post("/voice/prepare")
def voice_prepare(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """«Ovozlarni tayyorlash»: все фразы робота — сервису на озвучку заранее (для нейроголоса; для быстрых движков — просто кеш)."""
    require(db, p, VOICE_MANAGE, None)
    from . import speech, survey
    phrases = survey.all_phrases(db)
    return {**speech.prepare(phrases), "phrases": sum(len(v) for v in phrases.values()), "prepared": {l: speech.prepared(l) for l in ("uz", "ru")}}


@router.get("/voice/prepare")
def voice_prepare_status(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    require(db, p, VOICE_MANAGE, None)
    from . import speech
    return speech.prepare_status()


@router.post("/voice/ai-check")
def voice_ai_check(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """«Tekshirish» в разделе ИИ: ключ, сеть и понимание — пробный ответ «yoʻq, umuman ichmayman»."""
    require(db, p, VOICE_MANAGE, None)
    from . import ai, voice_config
    voice_config.get(db)
    return ai.check()


# ── Фразы робота живым голосом («Ovozlarni yozib olish») ──

@router.get("/voice/recordings")
def voice_recordings(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Все фразы робота: записана живым голосом или нет; записи фраз, которых робот больше не говорит."""
    require(db, p, VOICE_MANAGE, None)
    from . import recordings, survey
    return recordings.listing(db, survey.all_phrases(db))


class RecordingIn(BaseModel):
    text: str
    lang: str
    audio: str                       # WAV в base64 (запись из браузера)


@router.put("/voice/recordings")
def voice_recording_save(body: RecordingIn, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    import base64
    import binascii

    from dmd.core import events
    from dmd.core.errors import DomainError

    from . import recordings
    require(db, p, VOICE_MANAGE, None)
    try:
        audio = base64.b64decode(body.audio, validate=True)
    except (binascii.Error, ValueError) as e:
        raise DomainError("care.rec_bad_audio", "Запись повреждена.") from e
    a = actor(request, p)
    r = recordings.save(db, a.account_id, body.text, body.lang, audio)
    events.publish(db, events.Event("care.voice_recorded", {"lang": r["lang"], "seconds": r["seconds"]}, None, f"voice:rec:{r['id']}"), a)
    return r


@router.get("/voice/recordings/{rec_id}/audio")
def voice_recording_audio(rec_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    from fastapi import Response

    from . import recordings
    require(db, p, VOICE_MANAGE, None)
    return Response(content=recordings.audio_of(db, rec_id), media_type="audio/wav", headers={"Cache-Control": "no-store"})


@router.delete("/voice/recordings/{rec_id}", status_code=204)
def voice_recording_delete(rec_id: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    from fastapi import Response

    from dmd.core import events

    from . import recordings
    require(db, p, VOICE_MANAGE, None)
    recordings.delete(db, rec_id)
    events.publish(db, events.Event("care.voice_recording_deleted", {}, None, f"voice:rec:{rec_id}"), actor(request, p))
    return Response(status_code=204)


@router.post("/voice/tg-check")
def voice_tg_check(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """«Botni tekshirish»: токен, вебхук, опрос — почему бот молчит, понятным кодом причины."""
    require(db, p, VOICE_MANAGE, None)
    from dmd.modules.cabinet import contract as cabinet

    from . import voice_config
    tg = voice_config.get(db)["telegram"]
    out = cabinet.bot_check(tg["bot_name"], bool(tg["polling"]))
    if out.get("username") and not tg.get("cabinet_url"):
        out["problems"].append("no_cabinet")         # бот отвечает, но кабинет из него не открыть
        out["ok"] = False
    return out


@router.get("/voice/engines")
def voice_engines(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Какие модели есть у подключённого сервиса речи (Ovoz) — для выбора на экране настроек. Не Ovoz или недоступен — ok=false."""
    require(db, p, VOICE_MANAGE, None)
    from . import speech
    return speech.engines()


@router.post("/voice/check")
def voice_check(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Проверка сервиса речи на экране настроек: синтез тестовой фразы и распознавание её же; ошибки — текстом."""
    require(db, p, VOICE_MANAGE, None)
    from . import speech, voice_config
    lang = voice_config.get(db)["assistant"]["lang"]
    return speech.check("Assalomu alaykum! Boʻyingiz necha santimetr?" if lang == "uz" else "Здравствуйте! Сколько вам лет?", lang)


@router.get("/voice/status")
def voice_status(p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Что умеет помощник сейчас — для экрана звонка: где синтез и распознавание (браузер / сервис / нет), язык, пауза между звонками."""
    from . import voice_config
    d = voice_config.get(db)
    return {**voice_config.status(d), "lang": d["assistant"]["lang"], "pause": d["assistant"]["pause"], "tries": d["assistant"]["tries"]}


class TtsIn(BaseModel):
    text: str
    lang: str = "uz"


@router.post("/voice/tts")
def voice_tts(body: TtsIn, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Озвучить реплику робота сервисом синтеза (режим «http»). Нет сервиса или сбой — 204: браузер скажет сам или покажет текст."""
    from fastapi import Response

    from . import speech
    if not can(db, p, VOICE_MANAGE, None) and not scope_nodes(db, p, WORK) and scope_nodes(db, p, WORK) is not None:
        require(db, p, WORK, None)          # администратор проверяет голос сервиса на экране настроек — ему тоже можно
    lang = body.lang if body.lang in ("uz", "ru") else "uz"
    got = speech.tts(body.text[:1000], lang)
    if not got:
        import urllib.parse
        why = speech.LAST.get("tts", "")          # причина сбоя сервиса — ведущему звонка (иначе молча звучит голос браузера)
        return Response(status_code=204, headers={"X-Voice-Error": urllib.parse.quote(why[:300])} if why else {})
    stopgap = {} if speech.cached(body.text[:1000], lang) else {"X-Fallback": "1"}     # временный голос — браузер не запоминает
    return Response(content=got[0], media_type=got[1], headers=stopgap)


@router.get("/screening/calls")
def screening_calls(who: str = "doctor", p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """План обзвона: группы контингента (пол и набор опросников), у кого известен телефон."""
    from . import remote
    return remote.call_groups(remote.build(db, _my_panel(db, p, who)))


class CallIn(BaseModel):
    lang: str | None = None


def _call_out(s) -> dict:
    from . import survey
    return {"survey": survey.out(s, full=True), "said": survey.said(s.id), "open": s.state in survey.OPEN}


@router.post("/screening/calls/{patient_id}", status_code=201)
def screening_call(patient_id: str, request: Request, body: CallIn | None = None, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Имитация звонка голосовым помощником: робот здоровается, называет поликлинику и врача, спрашивает согласие."""
    from . import remote, survey
    pat = _patient_here(db, p, patient_id)
    due = next((i["programs"] for i in remote.build(db, [patients.panel_row(db, patient_id)])["items"]), [])
    from . import speech
    s = survey.start(db, actor(request, p), pat["id"], due, channel=survey.SIM, lang=body.lang if body else None)
    speech.warm(survey.call_phrases(db, s), s.lang)       # вопросы звучат без паузы на синтез: озвучиваются, пока идёт приветствие
    return {**_call_out(s), "voice_prep": speech.pending(s.lang)}


def _my_call(db: Session, p: Principal, survey_id: str):
    from . import survey
    from .models import RemoteSurvey
    s = db.get(RemoteSurvey, survey_id)
    if not s or s.channel != survey.SIM:
        raise NotFound("care.survey_not_found", "Опрос не найден.")
    require(db, p, WORK, s.node_id)
    return s


class SayIn(BaseModel):
    text: str
    via: str = "voice"              # voice — распознал браузер; text — ведущий набрал
    conf: float | None = None       # уверенность распознавания браузера, если он её дал


@router.post("/screening/calls/s/{survey_id}/answer")
def screening_call_answer(survey_id: str, body: SayIn, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Ответ «пациента» в имитации звонка: распознанная браузером речь или набранный текст."""
    from . import survey
    s = _my_call(db, p, survey_id)
    if s.state in survey.OPEN:
        text = body.text.strip()[:500]
        if body.via == "voice":
            survey.respond(db, s, heard=(text, body.conf))
        else:
            survey.respond(db, s, text=text, via="text")
    return _call_out(s)


@router.post("/screening/calls/s/{survey_id}/audio")
async def screening_call_audio(survey_id: str, request: Request, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Ответ голосом, распознаёт сервис (режим «http»): тело — запись из браузера (audio/webm, audio/ogg)."""
    from fastapi.concurrency import run_in_threadpool

    from . import speech, survey
    s = _my_call(db, p, survey_id)
    audio = await request.body()
    mime = request.headers.get("content-type", "audio/webm").split(";")[0]
    if s.state in survey.OPEN:
        heard = await run_in_threadpool(speech.stt, audio[:5_000_000], mime, s.lang, survey.hints(db, s)) if audio else None
        if heard:
            survey.respond(db, s, heard=heard)
        else:
            survey.respond(db, s, failed_voice="browser")
    return _call_out(s)


@router.post("/screening/calls/s/{survey_id}/live")
def screening_call_live(survey_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Потоковое распознавание ответа (ElevenLabs realtime): одноразовый токен и адрес для браузера. Не вышло — браузер записывает
    ответ и отправляет его целиком (…/audio)."""
    from . import speech, survey
    s = _my_call(db, p, survey_id)
    return speech.live_session(s.lang, survey.hints(db, s) if s.state in survey.OPEN else [])


@router.post("/screening/calls/s/{survey_id}/hangup")
def screening_call_hangup(survey_id: str, p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    from . import survey
    s = _my_call(db, p, survey_id)
    survey.hang_up(db, s)
    return _call_out(s)


@router.get("/screening/remote")
def screening_remote(who: str = "nurse", p: Principal = Depends(auth), db: Session = Depends(get_db, scope="function")):
    """Плановый дистанционный скрининг, шаг 1 (ТЗ 7.3): кому положен дистанционный опрос, какие опросники, каким каналом."""
    from . import remote
    return remote.build(db, _my_panel(db, p, who))
