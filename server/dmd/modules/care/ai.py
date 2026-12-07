"""Понимание свободного ответа ИИ (облако: OpenAI или Claude — по имени модели) — запасной путь, когда правила (understand.py) ответ не поняли.

Правила понимают «ha», «yoʻq», числа, варианты и ответ глаголом вопроса. ИИ нужен для свободной речи: «bayramlarda ozgina»,
«ilgari chekardim, tashladim». Включает администратор (раздел «Sunʼiy intellekt», ключ API — там же, наружу только маской).

Что уходит в облако: текст вопроса, варианты ответа и распознанный текст ответа. Без имени, ПИНФЛ, телефона, возраста.
Для пилота с настоящими пациентами это всё равно данные о здоровье за пределами страны — решение заказчика (закон о персональных данных).

Правило безопасности: неуверенный или неразборчивый ответ — «unclear» (переспросить, потом медсестре). Ответ, понятый ИИ,
помечается в журнале («ai»), медсестра видит это в расшифровке. Сеть недоступна, ключ неверен, отказ модели — молча None:
опрос идёт как без ИИ.
"""
import json
import logging

from . import voice_config

log = logging.getLogger(__name__)

MODEL = "gpt-6-luna"                 # по умолчанию — дешёвая модель OpenAI; «claude-…» — Anthropic
TIMEOUT = 15.0
CONF = {"high": 0.9, "medium": 0.7}

SYSTEM = """You interpret one answer of a patient in an automated screening survey run by a polyclinic in Uzbekistan (phone call or Telegram).
The patient speaks Uzbek (Latin or Cyrillic script) or Russian. Spoken answers come from speech recognition and may contain recognition errors.

Map the answer to one allowed answer only when its meaning is clear:
- yes/no questions: Uzbek speakers often answer with the verb of the question ("ichmadim", "chekmayman", "boʻlgan"), with "-ma-" or "emas" meaning no.
- choice questions: pick the option code whose meaning matches.
- number questions: return the number in digits, within the allowed range; convert spoken numerals.
If the patient says they do not know or do not remember, return result "dont_know".
If the patient does not answer but says something else, return what they want instead (value empty):
- "repeat": asks to repeat, did not hear or did not understand the question;
- "who": asks who is calling or from where, or whether this is a robot;
- "why": asks why these questions are needed or who will see the answers;
- "how_long": asks how long it takes or how many questions are left;
- "later": busy now, asks to call back later;
- "stop": refuses the survey or asks not to call;
- "human": wants to talk to a nurse, doctor or a person;
- "question": asks any other question (put the question, shortened, in "note"); the robot does not answer it, a nurse will call back.
If the text is garbled, unrelated, contradictory or could match more than one answer, return result "unclear": a nurse will ask again,
and a wrong answer in a medical screening is worse than no answer. Never guess.
confidence: "high" when the meaning is unambiguous, "medium" when it is very likely, otherwise use result "unclear"."""

SCHEMA = {
    "type": "object",
    "properties": {
        "result": {"type": "string", "enum": ["answer", "dont_know", "unclear", "repeat", "who", "why", "how_long", "later", "stop", "human", "question"]},
        "value": {"type": "string", "description": "yes/no, the option code, or the number in digits; empty unless result is answer"},
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
        "note": {"type": "string", "description": "for result question: the patient's question, shortened; otherwise empty"},
    },
    "required": ["result", "value", "confidence", "note"],
    "additionalProperties": False,
}


def settings() -> dict:
    return voice_config.get()["ai"]


def enabled() -> bool:
    a = settings()
    return bool(a.get("enabled") and a.get("api_key"))


def _anthropic(model: str) -> bool:
    return (model or MODEL).startswith("claude-")


def _sdk(model: str):
    """Модуль SDK поставщика: у обоих одинаковые классы ошибок (AuthenticationError, NotFoundError, APIStatusError, APIConnectionError)."""
    if _anthropic(model):
        import anthropic
        return anthropic
    import openai
    return openai


def _question(field: dict) -> dict:
    lab = lambda x: {k: v for k, v in (x or {}).items() if k in ("uz", "ru") and v}
    q = {"type": field["type"], "question": lab(field.get("say") or field.get("label")), "label": lab(field.get("label"))}
    if field["type"] == "yesno":
        q["allowed"] = ["yes", "no"]
    elif field["type"] == "choice":
        q["allowed"] = [{"code": o["code"], "label": lab(o.get("label")), "spoken": lab(o.get("say"))} for o in field.get("options", [])]
    elif field["type"] == "number":
        q["range"] = [field.get("min"), field.get("max")]
        if field.get("unit"):
            q["unit"] = field["unit"]
    return q


def _user(field: dict, text: str) -> str:
    return json.dumps({"field": _question(field), "answer": text.strip()[:500]}, ensure_ascii=False)


def _parse(raw: str | None) -> dict | None:
    try:
        return json.loads(raw or "")
    except ValueError:
        return None


def _call(key: str, model: str, field: dict, text: str) -> dict | None:
    """Один запрос к модели; ошибки сети и сервиса — исключениями SDK. Отказ модели или не JSON — None."""
    model = model or MODEL
    if _anthropic(model):
        import anthropic
        r = anthropic.Anthropic(api_key=key, timeout=TIMEOUT, max_retries=1).beta.messages.create(
            model=model,
            max_tokens=4000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",                       # отказ модели по политике — тот же запрос на другой модели
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
            system=SYSTEM,
            messages=[{"role": "user", "content": _user(field, text)}],
        )
        if r.stop_reason == "refusal":
            return None
        return _parse(next((b.text for b in r.content if b.type == "text"), ""))
    import openai
    r = openai.OpenAI(api_key=key, timeout=TIMEOUT, max_retries=1).chat.completions.create(
        model=model,
        messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": _user(field, text)}],
        response_format={"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": SCHEMA}},
    )
    msg = r.choices[0].message
    return None if getattr(msg, "refusal", None) else _parse(msg.content)


def ask(field: dict, text: str) -> dict | None:
    """Ответ модели {result, value, confidence} или None (выключено, сбой, отказ) — опрос идёт как без ИИ."""
    a = settings()
    if not (a.get("enabled") and a.get("api_key")) or not (text or "").strip() or field["type"] not in ("yesno", "choice", "number"):
        return None
    sdk = _sdk(a.get("model"))
    try:
        return _call(a["api_key"], a.get("model"), field, text)
    except sdk.AuthenticationError:
        log.warning("ИИ: неверный ключ API")
    except sdk.APIStatusError as e:
        log.warning("ИИ: ошибка сервиса %s", e.status_code)
    except sdk.APIConnectionError:
        log.warning("ИИ: сервис недоступен")
    return None


def interpret(field: dict, text: str, threshold: float) -> dict | None:
    """Ответ на вопрос {"answer": значение, "conf"} или реплика {"talk": намерение, "note"}; None — ИИ не помог.
    Значение проверяется: только допустимые коды и числа в пределах. Реплика — только уверенная."""
    from .talk import INTENTS
    from .understand import UNKNOWN
    got = ask(field, text)
    if not got:
        return None
    r = got.get("result")
    conf = CONF.get(got.get("confidence"), 0.0)
    if r == "dont_know":
        return {"answer": UNKNOWN, "conf": 0.9}
    if r in INTENTS:
        return {"talk": r, "note": str(got.get("note") or "")[:300]} if conf >= threshold else None
    if r != "answer" or conf < threshold:
        return None
    v = str(got.get("value") or "").strip()
    if field["type"] == "yesno":
        return {"answer": v, "conf": conf} if v in ("yes", "no") else None
    if field["type"] == "choice":
        return {"answer": v, "conf": conf} if v in {o["code"] for o in field.get("options", [])} else None
    try:
        n = float(v.replace(",", "."))
    except ValueError:
        return None
    if n < field.get("min", n) or n > field.get("max", n):
        return None
    return {"answer": int(n) if n.is_integer() else n, "conf": conf}


def check() -> dict:
    """Кнопка «Tekshirish»: пробный ответ «yoʻq, umuman ichmayman» на вопрос об алкоголе — ключ, сеть и понимание разом."""
    a = settings()
    if not a.get("api_key"):
        return {"ok": False, "error": "no_key"}
    field = {"type": "yesno", "say": {"uz": "Oxirgi bir oyda spirtli ichimlik ichdingizmi?"}, "label": {"uz": "Spirtli ichimlik"}}
    sdk = _sdk(a.get("model"))
    try:
        got = _call(a["api_key"], a.get("model"), field, "yoʻq, umuman ichmayman")
    except sdk.AuthenticationError:
        return {"ok": False, "error": "bad_key"}
    except sdk.NotFoundError:
        return {"ok": False, "error": "bad_model"}
    except sdk.APIStatusError as e:
        return {"ok": False, "error": f"http_{e.status_code}"}
    except sdk.APIConnectionError:
        return {"ok": False, "error": "unreachable"}
    if not got:
        return {"ok": False, "error": "no_answer"}
    return {"ok": got.get("result") == "answer" and got.get("value") == "no", "enabled": bool(a.get("enabled")), "got": got}
