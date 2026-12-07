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
    bot = FakeBot()
    monkeypatch.setattr(survey, "BOT", bot)
    monkeypatch.setattr(speech, "stt", lambda audio, mime, lang: ("ha, ichganman", 0.93))     # распознавание голоса — двойник
    admin.post("/api/demo/load")
    admin.put("/api/care/voice/settings", telegram={"webhook_secret": "s3cret"}, assistant={"threshold": 0.6, "tries": 2})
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


def test_voice_settings_are_admins_and_secrets_stay_masked(admin):
    """Настройки бота и речи — у администратора, в базе; секрет наружу только маской; пустое поле секрета не стирает его."""
    from dmd.modules.care import voice_config
    s = admin.get("/api/care/voice/settings")
    assert s["speech"]["tts"] in ("browser", "http", "off") and s["telegram"]["voice"] is False
    out = admin.put("/api/care/voice/settings", telegram={"token": "123456:ABCDEFGHIJKL", "bot_name": "@platforma_test_bot", "polling": True},
                    speech={"tts": "browser", "stt": "browser"}, assistant={"threshold": 0.7, "tries": 3})
    assert out["telegram"]["token"] == "" and out["telegram"]["token_set"] and out["telegram"]["token_mask"].endswith("IJKL")
    assert out["telegram"]["bot_name"] == "platforma_test_bot" and out["source"] == "db" and out["status"]["polling"]
    out = admin.put("/api/care/voice/settings", telegram={"token": ""}, assistant={"threshold": 0.6, "tries": 2})
    assert out["telegram"]["token_set"], "пустое поле секрета оставляет прежний"
    assert voice_config.get()["telegram"]["token"] == "123456:ABCDEFGHIJKL"
    admin.put("/api/care/voice/settings", 400, speech={"tts": "http", "tts_url": ""})          # сервис без адреса — нельзя
    admin.put("/api/care/voice/settings", 400, assistant={"threshold": 5})
    out = admin.put("/api/care/voice/settings", clear=["telegram.token"], telegram={"polling": False})
    assert not out["telegram"]["token_set"]


def test_simulated_call_by_contingent_group(admin):
    """Имитация звонка: группы обзвона по полу и набору опросников; робот зачитывает варианты, согласие — словами,
    непонятое переспрашивается, «не знаю» — медсестре; звонок можно прервать — отвеченное остаётся."""
    admin.post("/api/demo/load")
    admin.put("/api/care/voice/settings", assistant={"threshold": 0.6, "tries": 2, "lang": "uz"})
    items = Api().get("/api/auth/test-roles")["items"]
    doc = _enter(items, "role.family_doctor")
    plan = doc.get("/api/care/screening/calls?who=doctor")
    assert plan["groups"], "в демо есть кому звонить"
    for g in plan["groups"]:
        assert g["count"] == len(g["members"]) and all(m["age"] is not None for m in g["members"])
        assert {m["id"] for m in g["members"]}.isdisjoint({m["id"] for h in plan["groups"] if h is not g for m in h["members"]}), "человек — в одной группе"
    g = next((g for g in plan["groups"] if any(f["code"] == "scr.findrisc" for f in g["forms"])), plan["groups"][0])
    st = doc.get("/api/care/voice/status")
    assert st["tts"] in ("browser", "http", "off") and st["lang"] == "uz"

    c = doc.post(f"/api/care/screening/calls/{g['members'][0]['id']}", 201)
    assert c["survey"]["via"] == "sim_call" and c["said"][0]["kind"] == "hello" and "qoʻngʻiroq" in c["said"][0]["text"]
    sid = c["survey"]["id"]
    say = lambda text, via="voice": doc.post(f"/api/care/screening/calls/s/{sid}/answer", text=text, via=via)
    c = say("ruscha")
    assert "Здравствуйте" in c["said"][0]["text"]
    c = say("узбекский")
    c = say("havo yaxshi")                              # не да и не нет — просит ответить «ha» или «yoʻq»
    assert c["said"][0]["kind"] == "again" and c["survey"]["state"] == "consent"
    c = say("ha, mayli")
    assert c["survey"]["state"] == "active" and c["said"][-1]["kind"] == "ask"
    garbled = dunno = False
    for _ in range(80):
        if not c["open"]:
            break
        ask = [x for x in c["survey"]["log"] if x["kind"] == "ask"][-1]
        text = c["said"][-1]["text"]
        if "Variantlar:" in text:
            c = say(text.split("Variantlar:")[1].split(",")[0].split(" yoki ")[0].strip(" ."))      # первый вариант — его же словами
        elif "Raqam" in text or ask["field"] in NUM:
            if not dunno:
                dunno = True
                c = say("bilmayman")
            else:
                c = say(NUM.get(ask["field"], "5"), via="text")
        elif not garbled:
            garbled = True
            c = say("ertaga yomgʻir yogʻadi")
            assert c["said"][0]["kind"] == "again" and "tushunmadim" in c["said"][0]["text"]
            c = say("yoʻq")
        else:
            c = say("yoʻq")
    s = c["survey"]
    assert s["state"] == "done" and "Rahmat" in c["said"][-1]["text"] and "Salomat" in c["said"][-1]["text"]
    assert any(x["why"] == "dont_know" for x in s["skipped"])
    assert any(x["kind"] == "answer" and x["via"] == "voice" and x["value"] is None for x in s["log"]), "непонятое записано в расшифровку"

    # Второй звонок — прерван на первом вопросе: отвеченное остаётся, опрос — «прерван».
    m2 = g["members"][1]["id"] if len(g["members"]) > 1 else g["members"][0]["id"]
    c = doc.post(f"/api/care/screening/calls/{m2}", 201)
    sid = c["survey"]["id"]
    say("ha")
    c = doc.post(f"/api/care/screening/calls/s/{sid}/hangup")
    assert c["survey"]["state"] == "abandoned" and not c["open"]
    lst = doc.get("/api/care/screening/surveys?who=doctor")
    assert {x["via"] for x in lst} >= {"sim_call"}
