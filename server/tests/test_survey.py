"""ТЗ 7.3, шаг 4 — пилот голосового помощника в Telegram: привязка по ссылке, согласие, вопросы опросников положенных программ,
ответ кнопкой, текстом и голосом, переспрос и «не знаю» → медсестре, итог FINDRISC по баллам, тревога; понимание ответов."""
import pytest
from conftest import Api

from dmd.modules.care import speech, survey
from dmd.modules.care.understand import UNKNOWN, choice, number, understand, yesno

pytestmark = pytest.mark.real_descriptions


def test_understanding_yes_no_numbers_and_options():
    assert yesno("Ha")[0] == "yes" and yesno("xa, bor")[0] == "yes" and yesno("yoʻq")[0] == "no" and yesno("Yo'q")[0] == "no"
    assert yesno("йўқ")[0] == "no" and yesno("ҳа")[0] == "yes" and yesno("Да, конечно")[0] == "yes" and yesno("нет")[0] == "no"
    assert yesno("ha yoʻq")[0] is None and yesno("bugun havo yaxshi")[0] is None          # противоречие и не ответ — переспросить
    assert yesno("bilmayman")[0] == UNKNOWN and yesno("не знаю")[0] == UNKNOWN
    assert number("170")[0] == 170 and number("boʻyim 165 sm")[0] == 165 and number("besh")[0] == 5 and number("yigirma besh")[0] == 25
    assert number("пять")[0] == 5 and number("150, yoʻq 160")[0] is None and number("bilmadim")[0] == UNKNOWN
    opts = [{"code": "no", "label": {"ru": "нет", "uz": "yoʻq"}}, {"code": "second", "label": {"ru": "дедушка, бабушка", "uz": "buva, buvi, xola"}},
            {"code": "first", "label": {"ru": "родители, брат, сестра, дети", "uz": "ota-ona, aka-uka, opa-singil, farzandlar"}}]
    assert choice("onamda bor, ota-ona", opts)[0] == "first" and choice("buvimda", opts)[0] is None and choice("buvi", opts)[0] == "second"
    assert choice("yoʻq", opts)[0] == "no"
    f = {"type": "number", "min": 100, "max": 230}
    assert understand(f, "50") == (None, 0.0) and understand(f, "172")[0] == 172


class FakeBot:
    def __init__(self):
        self.sent = []

    def text(self, chat_id, text, buttons=None):
        self.sent.append({"chat": chat_id, "text": text, "buttons": [d for row in (buttons or []) for _, d in row]})

    def voice(self, chat_id, audio, mime):
        self.sent.append({"chat": chat_id, "voice": mime})

    def ack(self, _):
        pass

    def file(self, file_id):
        return b"OggS-fake"


def _enter(items, role, nth=0):
    it = [i for i in items if i["role_code"] == role and i["path"] and i["path"][-1]["name"] == "1-son oilaviy poliklinika"][nth]
    api = Api()
    api.post("/api/auth/test-login", account_id=it["account_id"])
    return api


NUM = {"height": "boʻyim 168", "weight": "92", "fv": "uch", "pa_days": "2", "sit": "8"}


def test_bot_links_asks_understands_and_scores(admin, monkeypatch):
    monkeypatch.setenv("DMD_TG_WEBHOOK_SECRET", "s3cret")
    bot = FakeBot()
    monkeypatch.setattr(survey, "BOT", bot)
    monkeypatch.setattr(speech, "stt", lambda audio, mime, lang: ("ha, ichganman", 0.93))     # распознавание голоса — двойник
    admin.post("/api/demo/load")
    items = Api().get("/api/auth/test-roles")["items"]
    nurse = _enter(items, "role.patronage_nurse")
    r = nurse.get("/api/care/screening/remote?who=nurse")
    who = next(i for i in r["items"] if any(x["code"] == "diabetes" for x in i["programs"]))
    def _hook(upd, code=200):
        res = Api().c.post("/api/care/tg/webhook", json=upd, headers={"X-Telegram-Bot-Api-Secret-Token": "s3cret"})
        assert res.status_code == code, res.text

    n = [0]

    def msg(**kw):
        n[0] += 1
        return {"update_id": n[0], "message": {"message_id": n[0], "chat": {"id": 777, "type": "private"}, **kw}}

    def press(data):
        n[0] += 1
        return {"update_id": n[0], "callback_query": {"id": str(n[0]), "data": data, "message": {"chat": {"id": 777, "type": "private"}}}}

    # Без привязки опрос не запускается; вебхук без секрета — отказ
    nurse.post(f"/api/care/screening/remote/{who['id']}/survey", 409)
    assert Api().c.post("/api/care/tg/webhook", json=msg(text="hi")).status_code == 403
    link = nurse.post(f"/api/care/screening/remote/{who['id']}/tg-link")
    assert link["command"].startswith("/start ") and len(link["code"]) == 8
    _hook(msg(text="/start NOTACODE"))
    assert "eskirgan" in bot.sent[-1]["text"]
    _hook(msg(text=link["command"]))
    assert "ulandi" in bot.sent[-1]["text"]
    _hook(msg(text=link["command"]))                    # код одноразовый
    assert "eskirgan" in bot.sent[-1]["text"]

    s = nurse.post(f"/api/care/screening/remote/{who['id']}/survey", 201)
    assert s["state"] == "consent" and "scr.findrisc" in s["forms"]
    hello = bot.sent[-1]
    assert "1-son oilaviy poliklinika" in hello["text"] and set(hello["buttons"]) >= {"c:yes", "c:no", "c:later", "c:lang"}
    _hook(press("c:lang"))
    assert "Здравствуйте" in bot.sent[-1]["text"]
    _hook(press("c:lang"))
    _hook(press("c:yes"))

    full = lambda: nurse.get(f"/api/care/screening/surveys/{s['id']}")
    voiced, garbled, dunno = False, False, False
    for _ in range(80):
        cur = full()
        if cur["state"] != "active":
            break
        ask = [x for x in cur["log"] if x["kind"] == "ask"][-1]
        assert ask["field"] not in ("waist_m", "waist_f"), "окружность талии — только очно"
        last = bot.sent[-1]
        if ask["field"] in NUM:
            if ask["field"] == "fv" and not garbled:
                garbled = True
                _hook(msg(text="bilmadim qancha, koʻp"))      # «не знаю» → медсестре
                continue
            _hook(msg(text=NUM[ask["field"]]))
        elif "a:yes" in last["buttons"]:
            if not voiced:
                voiced = True
                _hook(msg(voice={"file_id": "F1", "mime_type": "audio/ogg", "duration": 2}))     # голосом: «ha, ichganman» → да
            elif not dunno:
                dunno = True
                _hook(msg(text="havo yaxshi"))             # не ответ → переспрос
                assert "tushunmadim" in bot.sent[-1]["text"]
                _hook(press("a:no"))
            else:
                _hook(press("a:no"))
        else:
            _hook(press(next(b for b in last["buttons"] if b.startswith("a:") and b != f"a:{UNKNOWN}")))
    done = full()
    assert done["state"] == "done" and "Rahmat" in bot.sent[-1]["text"]
    assert any(x["kind"] == "answer" and x["via"] == "voice" and x["heard"] == "ha, ichganman" and x["value"] == "yes" for x in done["log"])
    fr = done["result"]["scr.findrisc"]
    assert fr["preliminary"] and fr["calc"]["score"] >= 2 and ({"waist_m", "waist_f"} & set(fr["missing"]))       # талия — на визите: итог предварительный
    assert any(x["field"] == "fv" and x["why"] == "dont_know" for x in done["skipped"]) or "scr.lifestyle" not in done["forms"]
    lst = nurse.get("/api/care/screening/surveys?who=nurse")
    assert lst[0]["id"] == s["id"] and lst[0]["full_name"] == who["full_name"] and lst[0]["answered"] >= 5
