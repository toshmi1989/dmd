"""ТЗ 7.3, шаг 4 — пилот голосового помощника в Telegram: привязка по ссылке, согласие, вопросы опросников положенных программ,
ответ кнопкой, текстом и голосом, переспрос и «не знаю» → медсестре, итог FINDRISC по баллам, тревога; понимание ответов."""
import json
import urllib.parse
import pytest
from conftest import Api

from dmd.modules.care import speech, survey
from dmd.modules.care.understand import UNKNOWN, choice, number, understand, yesno

pytestmark = pytest.mark.real_descriptions


def test_spoken_questions_are_plain_and_options_understood_by_their_spoken_words():
    """По телефону — разговорная формулировка вопроса и вариантов; ответ узнаётся и по ней, и по подписи."""
    f = {"type": "choice", "label": {"uz": "Hozir chekasizmi (sigaret, kalyan, elektron)?", "ru": "Курите?"}, "say": {"uz": "Chekasizmi?", "ru": "Вы курите?"},
         "options": [{"code": "daily", "label": {"uz": "har kuni", "ru": "ежедневно"}, "say": {"uz": "har kuni", "ru": "каждый день"}},
                     {"code": "no", "label": {"uz": "yoʻq", "ru": "нет"}, "say": {"uz": "chekmayman", "ru": "не курю"}}]}
    q = survey.question(f, "uz", spoken=True)
    assert q == "Chekasizmi? Variantlar: har kuni yoki chekmayman." and "(" not in q
    assert choice("chekmayman", f["options"])[0] == "no" and choice("каждый день", f["options"], "ru")[0] == "daily"
    n = {"type": "number", "label": {"uz": "Boʻy", "ru": "Рост"}, "say": {"uz": "Boʻyingiz necha santimetr?", "ru": "Ваш рост?"}}
    assert survey.question(n, "uz", spoken=True) == "Boʻyingiz necha santimetr? Raqam bilan ayting."


def test_an_answer_with_the_verb_of_the_question_is_understood():
    """По-узбекски на «да/нет» отвечают глаголом вопроса — «ichmadim», «ogʻrimaydi», «homilador emasman»."""
    alc = {"type": "yesno", "label": {"uz": "Spirtli ichimlik", "ru": "Алкоголь"}, "say": {"uz": "Oxirgi bir oyda spirtli ichimlik ichdingizmi?", "ru": "Пили ли вы?"}}
    assert understand(alc, "ichmadim")[0] == "no" and understand(alc, "ha, ichganman")[0] == "yes" and understand(alc, "yoʻq, ichmaganman")[0] == "no"
    assert understand(alc, "ha, ichmadim")[0] is None and understand(alc, "kecha ayt")[0] is None          # противоречие и мусор — переспросить
    pain = {"type": "yesno", "label": {"uz": "Qorin ogʻrigʻi"}, "say": {"uz": "Farzandingizning qorni sababsiz ogʻriydimi?"}}
    assert understand(pain, "ogʻrimaydi")[0] == "no" and understand(pain, "ogriydi")[0] == "yes"
    preg = {"type": "yesno", "label": {"uz": "Hozir homiladormisiz?"}}
    assert understand(preg, "homiladorman")[0] == "yes" and understand(preg, "homilador emasman")[0] == "no"
    assert "ichmadim" in survey.understand_forms(alc["say"]["uz"])          # распознаванию — эти формы в подсказках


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

    def webapp(self, chat_id, text, label, url):
        self.sent.append({"chat": chat_id, "text": text, "webapp": url, "label": label})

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
    monkeypatch.setattr(speech, "stt", lambda audio, mime, lang, hints=None: ("ha, ichganman", 0.93))     # распознавание голоса — двойник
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
    assert "eskirgan" in bot.sent[-2]["text"]            # после ответа на код — кнопка кабинета
    _hook(msg(text=link["command"]))
    assert "ulandi" in bot.sent[-2]["text"]
    _hook(msg(text=link["command"]))                    # код одноразовый
    assert "eskirgan" in bot.sent[-2]["text"]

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
    assert sum(g["count"] for g in plan["groups"]) >= plan["no_phone"], "в имитации — и те, чей телефон неизвестен"
    assert all(g["no_phone"] == sum(not m["phone"] for m in g["members"]) for g in plan["groups"])
    for g in plan["groups"]:
        assert g["count"] == len(g["members"]) and all(m["age"] is not None for m in g["members"])
        assert {m["id"] for m in g["members"]}.isdisjoint({m["id"] for h in plan["groups"] if h is not g for m in h["members"]}), "человек — в одной группе"
    g = next((g for g in plan["groups"] if any(f["code"] == "scr.findrisc" for f in g["forms"])), plan["groups"][0])
    st = doc.get("/api/care/voice/status")
    assert st["tts"] in ("browser", "http", "off") and st["lang"] == "uz"

    c = doc.post(f"/api/care/screening/calls/{g['members'][0]['id']}", 201)
    assert c["survey"]["via"] == "sim_call" and [x["kind"] for x in c["said"]] == ["hello", "hello"], "обращение по имени — отдельной короткой репликой"
    assert c["said"][0]["text"].startswith("Assalomu alaykum") and "qoʻngʻiroq" in c["said"][1]["text"]
    sid = c["survey"]["id"]
    say = lambda text, via="voice": doc.post(f"/api/care/screening/calls/s/{sid}/answer", text=text, via=via)
    c = say("ruscha")
    assert "Здравствуйте" in c["said"][0]["text"] and "звонят" in c["said"][1]["text"]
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


class _FakeOvoz:
    """Сервис речи Ovoz в миниатюре: каталог моделей, синтез и распознавание; запоминает, что прислала платформа."""

    def __init__(self):
        import http.server
        import threading
        self.got: list[dict] = []
        me = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, body, ctype="application/json"):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                import json
                if self.headers.get("X-Api-Key") != "k-123456789":
                    return self._send(401, b"{}")
                if self.path == "/prepare":
                    return self._send(200, json.dumps({"pending": 3, "done": 1, "failed": 0, "eta_s": 75}).encode())
                self._send(200, json.dumps({"device": "cpu", "cuda": False, "default": {"tts": {"uz": "mms"}, "stt": {"uz": "vosk"}}, "engines": [
                    {"id": "mms", "kind": "tts", "title": "MMS", "gpu": "no", "usable": True, "langs": ["uz", "ru"]},
                    {"id": "vosk", "kind": "stt", "title": "Vosk", "gpu": "no", "usable": True, "langs": ["uz", "ru"]},
                    {"id": "cosyvoice", "kind": "tts", "title": "CV", "gpu": "required", "usable": False, "langs": ["uz"]},
                    {"id": "chatterbox", "kind": "tts", "title": "CB", "gpu": "preferred", "usable": True, "langs": ["uz"], "prepare": True}]}).encode())

            def do_POST(self):
                import email.parser
                import json
                raw = self.rfile.read(int(self.headers["Content-Length"]))
                if self.headers.get("X-Api-Key") != "k-123456789":
                    return self._send(401, b'{"detail": "X-Api-Key"}')
                if self.path == "/prepare":
                    me.got.append({"path": "/prepare", **json.loads(raw)})
                    return self._send(200, json.dumps({"total": 9, "ready": 0, "queued": 9, "status": {}}).encode())
                if self.path == "/tts":
                    me.got.append({"path": "/tts", **json.loads(raw)})
                    if json.loads(raw).get("engine") == "chatterbox" and json.loads(raw)["language"] == "uz":
                        self.send_response(200)                 # нейроголос ещё готовит фразу — временный голос
                        self.send_header("Content-Type", "audio/wav")
                        self.send_header("X-Fallback", "chatterbox; preparing")
                        self.end_headers()
                        return self.wfile.write(b"RIFF....WAVEmms")
                    return self._send(200, b"RIFF....WAVEfake", "audio/wav")
                msg = email.parser.BytesParser().parsebytes(b"Content-Type: " + self.headers["Content-Type"].encode() + b"\r\n\r\n" + raw)
                form = {p.get_param("name", header="content-disposition"): p.get_payload(decode=True) for p in msg.get_payload()}
                me.got.append({"path": "/stt", "language": form["language"].decode(), "engine": form.get("engine", b"").decode(),
                               "hints": json.loads(form["hints"]) if "hints" in form else None, "audio": len(form["audio"])})
                self._send(200, json.dumps({"text": "ha", "confidence": 0.93}).encode())

        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()


def test_admin_picks_ovoz_model_and_answers_get_hints(admin):
    """Модель сервиса Ovoz выбирает администратор из списка, который отдаёт сам сервис; модель уходит в каждом запросе,
    а распознаванию — варианты ответа на текущую реплику (маленькие модели без них путают «ha» и «yoʻq»)."""
    ov = _FakeOvoz()
    try:
        assert admin.get("/api/care/voice/engines")["error"] == "no_url"
        out = admin.put("/api/care/voice/settings", speech={"tts": "http", "tts_url": ov.url + "/tts", "stt": "http", "stt_url": ov.url + "/stt",
                                                            "auth": "X-Api-Key: k-123456789"})
        assert out["speech"]["stt_conf_key"] == "confidence" and out["speech"]["hints"] is True and out["speech"]["tts_engine"] == ""
        cat = admin.get("/api/care/voice/engines")
        assert cat["ok"] and cat["device"] == "cpu" and {e["id"] for e in cat["engines"]} == {"mms", "vosk", "cosyvoice", "chatterbox"}
        assert not next(e for e in cat["engines"] if e["id"] == "cosyvoice")["usable"]
        admin.put("/api/care/voice/settings", 400, speech={"tts_engine": "MMS; rm"})
        admin.put("/api/care/voice/settings", speech={"tts_engine": "mms", "stt_engine": "vosk"}, assistant={"lang": "uz"})

        chk = admin.post("/api/care/voice/check")
        assert chk["tts"]["ok"] and chk["stt"]["ok"] and chk["stt"]["text"] == "ha"
        admin.put("/api/care/voice/settings", speech={"auth": "X-Api-Key: wrong-key-000"})
        chk = admin.post("/api/care/voice/check")
        assert not chk["tts"]["ok"] and "HTTP 4" in chk["tts"]["error"], "администратор видит причину, а не тишину"
        admin.put("/api/care/voice/settings", speech={"auth": "X-Api-Key: k-123456789"})
        r = admin.c.post("/api/care/voice/tts", json={"text": "Sinov", "lang": "uz"})
        assert r.status_code == 200 and ov.got[-1]["engine"] == "mms", "кнопка «Robot ovozini sinash» у администратора"
        admin.post("/api/demo/load")
        doc = _enter(Api().get("/api/auth/test-roles")["items"], "role.family_doctor")
        assert doc.get("/api/care/voice/engines", 403)
        r = doc.c.post("/api/care/voice/tts", json={"text": "Salom", "lang": "uz"})
        assert r.status_code == 200 and r.headers["content-type"] == "audio/wav"
        assert ov.got[-1] == {"path": "/tts", "text": "Salom", "language": "uz", "engine": "mms"}

        g = doc.get("/api/care/screening/calls?who=doctor")["groups"][0]
        n0 = len(ov.got)
        c = doc.post(f"/api/care/screening/calls/{g['members'][0]['id']}", 201)
        import time
        for _ in range(60):                       # вопросы звонка озвучиваются заранее в фоне, пока идёт приветствие
            if sum(1 for x in ov.got[n0:] if x["path"] == "/tts" and x["text"].endswith("?")) >= 2:
                break
            time.sleep(0.25)
        warmed = [x["text"] for x in ov.got[n0:] if x["path"] == "/tts"]
        assert sum(t.endswith("?") for t in warmed) >= 2 and not any("Assalomu alaykum," in t for t in warmed), "заранее — без обращения по имени"
        r = doc.c.post(f"/api/care/screening/calls/s/{c['survey']['id']}/audio", content=b"\x1aE\xdf\xa3webm", headers={"Content-Type": "audio/webm;codecs=opus"})
        assert r.status_code == 200, r.text
        stt = [x for x in ov.got if x["path"] == "/stt"][-1]        # фоновая озвучка продолжает слать /tts
        assert stt["path"] == "/stt" and stt["engine"] == "vosk" and stt["language"] == "uz" and "Ha" in stt["hints"] and "Yoʻq" in stt["hints"]
        assert r.json()["survey"]["state"] == "active", "«ha» с уверенностью 0,93 — согласие"
        hints = survey.HINTS
        assert all(h in hints["consent"]["uz"] for h in ("Ha", "Ruscha"))
    finally:
        ov.srv.shutdown()


def test_neural_voice_prepares_every_phrase_and_greets_without_names(admin):
    """Нейроголос (Chatterbox) на процессоре синтезирует фразу ~25 с, поэтому всё озвучивается заранее: при выборе модели и по кнопке
    «Ovozlarni tayyorlash». Имена пациента и врача подготовить нельзя — приветствие без них. Временный голос не запоминается."""
    import time
    from dmd.modules.care import speech
    ov = _FakeOvoz()
    try:
        admin.post("/api/demo/load")
        admin.put("/api/care/voice/settings", speech={"tts": "http", "tts_url": ov.url + "/tts", "stt": "http", "stt_url": ov.url + "/stt",
                                                      "auth": "X-Api-Key: k-123456789", "tts_engine": "chatterbox"}, assistant={"lang": "uz"})
        for _ in range(40):                       # выбрали нейроголос — фразы ушли на подготовку сами
            if any(x["path"] == "/prepare" for x in ov.got):
                break
            time.sleep(0.25)
        sent = next(x for x in ov.got if x["path"] == "/prepare")
        assert sent["engine"] == "chatterbox"
        uz = [i["text"] for i in sent["items"] if i["language"] == "uz"]
        assert any("Chekasizmi?" in t for t in uz) and "Kechirasiz, tushunmadim. Iltimos, yana bir bor javob bering:" in uz
        assert "Assalomu alaykum!" in uz and any(t.startswith("Bu ") and "qoʻngʻiroq" in t for t in uz), "приветствие на каждое учреждение"
        assert not any("Assalomu alaykum," in t for t in uz) and len(uz) == len(set(uz))
        assert any(i["language"] == "ru" for i in sent["items"])

        out = admin.post("/api/care/voice/prepare")
        assert out["ok"] and out["queued"] == 9 and out["phrases"] > 50 and out["prepared"] == {"uz": True, "ru": False}
        assert admin.get("/api/care/voice/prepare")["pending"] == 3

        doc = _enter(Api().get("/api/auth/test-roles")["items"], "role.family_doctor")
        r = doc.c.post("/api/care/voice/tts", json={"text": "Nos otasizmi?", "lang": "uz"})
        assert r.status_code == 200 and r.headers.get("x-fallback") == "1" and not speech.cached("Nos otasizmi?", "uz")
        n = len(ov.got)
        doc.c.post("/api/care/voice/tts", json={"text": "Nos otasizmi?", "lang": "uz"})
        assert len([x for x in ov.got[n:] if x["path"] == "/tts"]) == 1, "временный голос не запомнен — спрашиваем снова"

        g = doc.get("/api/care/screening/calls?who=doctor")["groups"][0]
        m = g["members"][0]
        c = doc.post(f"/api/care/screening/calls/{m['id']}", 201)
        assert c["voice_prep"] == {"pending": 3, "eta_s": 75}, "ведущий видит, что часть фраз прозвучит временным голосом"
        hello = [x["text"] for x in c["said"] if x.get("kind") == "hello"]
        assert hello[0] == "Assalomu alaykum!" and hello[1].startswith("Bu ") and "Oilaviy shifokoringiz" not in hello[1]
        assert hello[1] in uz, "приветствие звонка — из подготовленных фраз"
        first = m["full_name"].split()[1] if len(m["full_name"].split()) > 1 else m["full_name"]
        assert not any(first in h for h in hello)
    finally:
        ov.srv.shutdown()


def test_bot_check_explains_why_the_bot_is_silent(admin, monkeypatch):
    """«Botni tekshirish»: режим «Webhook yoki oʻchiq» без вебхука — бот не получает сообщений; неверный токен; опрос с вебхуком."""
    import io
    import urllib.error
    from dmd.modules.cabinet import telegram as tg
    state = {"webhook": "", "token_ok": True, "deleted": 0}

    def fake(method, data=None, files=None, timeout=15):
        if not state["token_ok"]:
            raise urllib.error.HTTPError("u", 401, "Unauthorized", {}, io.BytesIO(b'{"ok":false,"description":"Unauthorized"}'))
        if method == "getMe":
            return {"username": "dmedprototipbot"}
        if method == "getWebhookInfo":
            return {"url": state["webhook"], "pending_update_count": 4}
        if method == "getUpdates":
            if state["webhook"]:
                raise urllib.error.HTTPError("u", 409, "Conflict", {}, io.BytesIO(b'{"ok":false,"description":"Conflict: can\'t use getUpdates method while webhook is active"}'))
            return []
        if method == "deleteWebhook":
            state["webhook"], state["deleted"] = "", state["deleted"] + 1
            return True
        return None
    monkeypatch.setattr(tg, "call", fake)
    assert admin.post("/api/care/voice/tg-check")["problems"] == ["no_token"]
    admin.put("/api/care/voice/settings", telegram={"token": "123:abc", "bot_name": "dmedprototipbot", "polling": False})
    r = admin.post("/api/care/voice/tg-check")
    assert r["problems"] == ["nothing_receives", "no_cabinet"] and r["username"] == "dmedprototipbot", "как на скриншоте: ни опроса, ни вебхука"
    admin.put("/api/care/voice/settings", telegram={"bot_name": "@other"})
    assert "name_mismatch" in admin.post("/api/care/voice/tg-check")["problems"]
    state["token_ok"] = False
    r = admin.post("/api/care/voice/tg-check")
    assert r["problems"] == ["bad_token"] and "Unauthorized" in r["error"]
    state.update(token_ok=True, webhook="https://old.example/hook")
    import threading
    stop = threading.Event()
    tg.POLL.update(ok_at=None, error="")
    th = threading.Thread(target=tg.poll_forever, args=(stop,), daemon=True)
    th.start()
    for _ in range(100):
        if state["deleted"] and tg.POLL["ok_at"]:
            break
        stop.wait(0.1)
    stop.set()
    assert state["deleted"] == 1 and tg.POLL["ok_at"], "выбрали опрос, а у бота старый вебхук — снят, опрос пошёл"


def test_start_opens_the_patient_cabinet_as_a_webapp(admin, monkeypatch):
    """Как в прототипе DMED: «/start» — приветствие и кнопка, открывающая кабинет пациента внутри Telegram; меню чата — тоже кабинет."""
    from dmd.modules.cabinet import telegram as tg
    bot = FakeBot()
    monkeypatch.setattr(survey, "BOT", bot)
    menus = []
    from dmd.modules.cabinet import contract as cab
    monkeypatch.setattr(cab, "bot_set_menu", lambda url, label: menus.append(url) or True)
    monkeypatch.setattr(tg, "call", lambda *a, **k: {"username": "dmedprototipbot"} if a[0] == "getMe" else {})
    admin.put("/api/care/voice/settings", telegram={"webhook_secret": "s3cret"})
    hook = lambda text: Api().c.post("/api/care/tg/webhook", json={"update_id": 1, "message": {"message_id": 1, "chat": {"id": 901, "type": "private"}, "text": text}},
                                     headers={"X-Telegram-Bot-Api-Secret-Token": "s3cret"})
    hook("/start")
    assert "webapp" not in bot.sent[-1] and "kabineti" in bot.sent[-1]["text"], "адрес кабинета не задан — только текст"
    admin.put("/api/care/voice/settings", 400, telegram={"cabinet_url": "http://dmd.example/m"})
    admin.put("/api/care/voice/settings", telegram={"token": "1:x", "cabinet_url": "https://dmd.example/m"})
    import time
    for _ in range(20):
        if menus:
            break
        time.sleep(0.1)
    assert menus == ["https://dmd.example/m"], "кнопка меню чата открывает кабинет"
    hook("/start")
    assert bot.sent[-1]["webapp"] == "https://dmd.example/m" and "Kabinetni ochish" in bot.sent[-1]["label"]
    hook("salom")                                       # нет открытого опроса — снова кнопка кабинета
    assert bot.sent[-1]["webapp"] == "https://dmd.example/m"
    chk = admin.post("/api/care/voice/tg-check")
    assert "no_cabinet" not in chk["problems"]


def test_patient_fills_screening_in_the_cabinet_and_the_nurse_sees_the_result(admin):
    """Как в прототипе DMED: опрос скрининга — в кабинете (WebView бота), формой; итог и неотвеченное — туда же, где опросы бота."""
    from sqlalchemy import select

    from dmd.core.db import session_scope
    from dmd.modules.cabinet.models import PatientAccount
    admin.post("/api/demo/load")
    nurse = _enter(Api().get("/api/auth/test-roles")["items"], "role.patronage_nurse")
    who = next(i for i in nurse.get("/api/care/screening/remote?who=nurse")["items"] if any(x["code"] == "diabetes" for x in i["programs"]))
    with session_scope() as db:
        from dmd.modules.cabinet import contract as cabinet
        from dmd.modules.patients import contract as patients
        pat = patients.info(db, who["id"])
        a = db.scalar(select(PatientAccount).where(PatientAccount.patient_id == who["id"]))
        if not a:                                    # кабинета у пациента ещё нет — открыт, как при регистрации
            cabinet.open_demo(db, patient_id=pat["id"], full_name=pat["full_name"], node_id=pat["node_id"], pinfl="91234567890123", birth_date=pat["birth_date"])
        pinfl = a.pinfl if a else "91234567890123"
    admin.put("/api/access/patient-cabinet", enabled=True)
    me = Api()
    me.post("/api/m/login", pinfl=pinfl, birth=str(pat["birth_date"])[:10])
    v = me.get("/api/care/m/screening")
    assert v["survey"] is None and any(d["code"] == "diabetes" for d in v["due"])
    f = next(x for x in v["forms"] if x["code"] == "scr.findrisc")
    fields = {x["code"]: x for x in f["fields"]}
    assert fields["waist_m"]["remote"] is False                     # окружность талии — только очно
    assert me.put("/api/care/m/screening", 400, answers={"scr.findrisc": {"height": 20}})["code"] == "care.bad_answer"
    v = me.put("/api/care/m/screening", answers={"scr.findrisc": {"height": 168, "weight": "92"}})
    assert v["survey"]["state"] == "active" and v["survey"]["via"] == "cabinet" and v["survey"]["answers"]["scr.findrisc"] == {"height": 168, "weight": 92}
    pick = {"yesno": "yes", "choice": None, "number": None}
    ans = {}
    for x in f["fields"]:
        if x.get("remote") is False or x["type"] not in pick:
            continue
        ans[x["code"]] = x["options"][-1]["code"] if x["type"] == "choice" else "yes" if x["type"] == "yesno" else NUM.get(x["code"]) and int("".join(c for c in NUM[x["code"]] if c.isdigit()) or 3)
    ans = {k: v for k, v in ans.items() if v is not None}
    v = me.put("/api/care/m/screening", answers={"scr.findrisc": ans}, finish=True)
    assert v["survey"]["state"] == "done" and v["survey"]["result"]["scr.findrisc"]["level"]
    assert me.get("/api/care/m/screening")["survey"]["state"] == "done"          # итог остаётся на экране, не новый пустой опрос
    assert any(n["kind"] == "screening" for n in me.get("/api/m/notices"))
    seen = next(x for x in nurse.get("/api/care/screening/surveys") if x["patient_id"] == who["id"])
    assert seen["via"] == "cabinet" and seen["state"] == "done" and seen["result"]
    log = nurse.get(f"/api/care/screening/surveys/{seen['id']}")["log"]
    assert any(r["kind"] == "answer" and r["field"] == "height" and "168" in r["label"] for r in log)      # что ответил пациент — видно медсестре


def _wav(seconds=1.0, rate=16000):
    import io
    import math
    import struct
    import wave
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(i / 8))) for i in range(int(rate * seconds))))
    return b.getvalue()


def test_a_phrase_recorded_with_a_live_voice_is_played_instead_of_synthesis(admin):
    """«Ovozlarni yozib olish»: фраза робота, записанная живым голосом, звучит вместо синтеза — и без сервиса синтеза;
    пока записи есть, приветствие звонка без имён (их не записать заранее)."""
    import base64
    admin.post("/api/demo/load")
    lst = admin.get("/api/care/voice/recordings")
    uz = [i["text"] for i in lst["items"] if i["lang"] == "uz"]
    assert "Assalomu alaykum!" in uz and lst["done"]["uz"] == 0 and lst["total"]["uz"] == len(uz)
    hi = "Assalomu alaykum!"
    assert admin.put("/api/care/voice/recordings", 400, text=hi, lang="uz", audio=base64.b64encode(b"not a wav").decode())["code"] == "care.rec_bad_audio"
    r = admin.put("/api/care/voice/recordings", text=hi, lang="uz", audio=base64.b64encode(_wav(1.2)).decode())
    assert r["seconds"] == 1.2
    assert admin.get("/api/care/voice/recordings")["done"]["uz"] == 1
    assert admin.c.get(f"/api/care/voice/recordings/{r['id']}/audio").content[:4] == b"RIFF"

    doc = _enter(Api().get("/api/auth/test-roles")["items"], "role.family_doctor")
    t = doc.c.post("/api/care/voice/tts", json={"text": hi, "lang": "uz"})
    assert t.status_code == 200 and t.headers["content-type"] == "audio/wav" and "x-fallback" not in t.headers, "запись — без сервиса синтеза"
    assert doc.c.post("/api/care/voice/tts", json={"text": "Nos otasizmi?", "lang": "uz"}).status_code == 204, "незаписанная — как раньше"
    g = doc.get("/api/care/screening/calls?who=doctor")["groups"][0]
    c = doc.post(f"/api/care/screening/calls/{g['members'][0]['id']}", 201)
    assert c["said"][0] == {"kind": "hello", "text": hi, "lang": "uz", "rec": True} and c["said"][1]["rec"] is False
    assert not any(g["members"][0]["full_name"].split()[1] in x["text"] for x in c["said"]), "с записями — без имён"
    admin.c.delete(f"/api/care/voice/recordings/{r['id']}")
    assert admin.get("/api/care/voice/recordings")["done"]["uz"] == 0


def test_ai_understands_a_free_answer_only_when_rules_fail_and_the_nurse_sees_it(admin, monkeypatch):
    """ИИ (облако) — только когда правила не поняли; в облако уходят вопрос и ответ, без имени; понятое ИИ помечено;
    неуверенный ответ ИИ — переспросить, как без ИИ. Ключ — маской."""
    from dmd.modules.care import ai
    sent = []

    def fake(key, model, field, text):
        sent.append({"key": key, "model": model, "field": field, "text": text, "q": ai._question(field)})
        return {"result": "answer", "value": "yes", "confidence": "high"} if "albatta-da" in text else {"result": "unclear", "value": "", "confidence": "low"}
    monkeypatch.setattr(ai, "_call", fake)
    admin.post("/api/demo/load")
    s = admin.put("/api/care/voice/settings", ai={"enabled": True, "api_key": "sk-ant-test-123456789"}, assistant={"lang": "uz", "threshold": 0.6, "tries": 2})
    assert s["ai"]["api_key"] == "" and s["ai"]["api_key_mask"].endswith("6789") and s["ai"]["model"] == "gpt-6-luna"
    assert admin.put("/api/care/voice/settings", 400, ai={"model": "llama-3"})["code"] == "care.voice_bad_value"
    assert admin.post("/api/care/voice/ai-check")["ok"] is False                       # двойник отвечает «unclear» на пробу

    doc = _enter(Api().get("/api/auth/test-roles")["items"], "role.family_doctor")
    g = next(g for g in doc.get("/api/care/screening/calls?who=doctor")["groups"] if any(f["code"] == "scr.lifestyle" for f in g["forms"]))
    m = g["members"][0]
    c = doc.post(f"/api/care/screening/calls/{m['id']}", 201)
    sid = c["survey"]["id"]
    say = lambda text: doc.post(f"/api/care/screening/calls/s/{sid}/answer", text=text, via="voice")
    c = say("ha, mayli")
    n = len(sent)
    c = say("ha")                                       # правила поняли — в облако ничего не ушло
    assert len(sent) == n
    c = say("albatta-da, nima qilardim")                # правила не поняли — ИИ понял
    full = doc.get(f"/api/care/screening/surveys/{sid}")
    last = [x for x in full["log"] if x["kind"] == "answer"][-1]
    assert last["ai"] is True and last["value"] == "yes" and len(sent) == n + 1
    assert sent[-1]["key"] == "sk-ant-test-123456789" and m["full_name"] not in str(sent[-1]), "в облако — без имени"
    c = say("qor yogʻyapti")                            # ИИ не уверен — переспросить
    assert c["said"][0]["kind"] == "again"


def test_robot_answers_free_phrases_and_keeps_asking(admin, monkeypatch):
    """«Kimsiz?», «повторите», «nega?» — робот отвечает готовой фразой и снова задаёт вопрос; «перезвоните позже» — вежливо прощается.
    Другой вопрос (понял ИИ) — записан для медсестры. Готовые ответы — в списке фраз для записи живым голосом."""
    from dmd.modules.care import ai, talk
    monkeypatch.setattr(ai, "_call", lambda key, model, field, text: {"result": "question", "value": "", "confidence": "high", "note": "qon bosimi dorisini ichsam boʻladimi"}
                        if "dori" in text else {"result": "unclear", "value": "", "confidence": "low", "note": ""})
    admin.post("/api/demo/load")
    admin.put("/api/care/voice/settings", ai={"enabled": True, "api_key": "sk-test-123456789"}, assistant={"lang": "uz", "threshold": 0.6, "tries": 2})
    doc = _enter(Api().get("/api/auth/test-roles")["items"], "role.family_doctor")
    g = next(g for g in doc.get("/api/care/screening/calls?who=doctor")["groups"] if g["members"])
    members = g["members"]
    c = doc.post(f"/api/care/screening/calls/{members[0]['id']}", 201)
    sid = c["survey"]["id"]
    say = lambda text: doc.post(f"/api/care/screening/calls/s/{sid}/answer", text=text, via="voice")
    c = say("kimsiz?")                                   # ещё до согласия
    assert c["said"][0]["text"] == talk.reply("who", "uz") and c["survey"]["state"] == "consent"
    c = say("ha")
    q = c["said"][-1]["text"]
    c = say("takrorlang")
    assert [x["text"] for x in c["said"]] == [talk.reply("repeat", "uz"), q]
    c = say("nega soʻrayapsiz")
    assert c["said"][0]["text"] == talk.reply("why", "uz") and c["said"][1]["text"] == q
    c = say("dori ichsam boʻladimi")                     # вопрос не по анкете — ИИ, записан для медсестры
    assert c["said"][0]["text"] == talk.reply("question", "uz")
    c = say("hozir bandman, keyinroq qoʻngʻiroq qiling")
    assert c["survey"]["state"] == "abandoned" and not c["open"]
    full = doc.get(f"/api/care/screening/surveys/{sid}")
    talks = [x for x in full["log"] if x["kind"] == "talk"]
    assert [x["intent"] for x in talks] == ["who", "repeat", "why", "question", "later"]
    assert talks[3]["ai"] is True and "dori" in talks[3]["note"]
    assert talk.reply("why", "uz") in admin.get("/api/care/voice/recordings")["items"].__str__()


class _FakeElevenLabs:
    """Двойник API ElevenLabs по полям официального SDK: синтез — голос в пути, ключ в xi-api-key; распознавание — multipart с keyterms."""
    def __init__(self):
        import email.parser
        import http.server
        import threading
        me, self.got = self, []

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, body, ctype="application/json"):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                if self.headers.get("xi-api-key") != "el-key-123456789":
                    return self._send(401, b'{"detail":{"status":"invalid_api_key"}}')
                if self.path.startswith("/v1/single-use-token/"):
                    me.got.append({"path": self.path})
                    return self._send(200, b'{"token": "sut-abc"}')
                if self.path.startswith("/v1/text-to-speech/"):
                    me.got.append({"path": self.path, **json.loads(raw)})
                    return self._send(200, b"ID3fake-mp3", "audio/mpeg")
                msg = email.parser.BytesParser().parsebytes(b"Content-Type: " + self.headers["Content-Type"].encode() + b"\r\n\r\n" + raw)
                form: dict = {}
                for p in msg.get_payload():
                    form.setdefault(p.get_param("name", header="content-disposition"), []).append(p.get_payload(decode=True))
                me.got.append({"path": self.path, "model_id": form["model_id"][0].decode(), "language_code": form["language_code"][0].decode(),
                               "keyterms": [k.decode() for k in form.get("keyterms", [])], "file": len(form["file"][0])})
                self._send(200, json.dumps({"language_code": "uzb", "language_probability": 0.98, "text": "ha",
                                            "words": [{"text": "ha", "type": "word", "logprob": -0.05}, {"text": " ", "type": "spacing", "logprob": -3.0}]}).encode())

        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()


def test_elevenlabs_speaks_and_hears_with_the_admins_key(admin, monkeypatch):
    """Облако ElevenLabs вместо своего сервиса (испытания): ключ — секрет с маской, голос и модели — настройки; синтез и распознавание
    через сервер платформы, варианты ответа — подсказками keyterms, уверенность — из logprob слов."""
    from dmd.modules.care import speech
    el = _FakeElevenLabs()
    try:
        monkeypatch.setattr(speech, "_el_url", lambda path: el.url + path)
        assert admin.put("/api/care/voice/settings", 400, speech={"tts": "elevenlabs", "stt": "elevenlabs"})["code"] == "care.voice_el_no_key"   # без ключа
        assert admin.put("/api/care/voice/settings", 400, speech={"tts": "elevenlabs", "el_key": "el-key-123456789"})["code"] == "care.voice_el_no_voice"
        admin.put("/api/care/voice/settings", 400, speech={"el_base": "https://evil.example"})
        out = admin.put("/api/care/voice/settings", speech={"tts": "elevenlabs", "stt": "elevenlabs", "el_key": "el-key-123456789", "el_voice": "dQR1p9Ft6NUixxE7xn1l"},
                        assistant={"lang": "uz"})
        assert out["speech"]["el_key"] == "" and out["speech"]["el_key_set"] and out["speech"]["el_key_mask"].endswith("6789")
        assert out["status"]["tts"] == "elevenlabs" and out["status"]["stt"] == "elevenlabs" and out["speech"]["el_tts_model"] == "eleven_v3"
        chk = admin.post("/api/care/voice/check")
        assert chk["tts"]["ok"] and chk["tts"]["type"] == "audio/mpeg" and chk["stt"]["ok"] and chk["stt"]["text"] == "ha"
        tts = next(g for g in el.got if g["path"].startswith("/v1/text-to-speech/"))
        assert tts["path"] == "/v1/text-to-speech/dQR1p9Ft6NUixxE7xn1l?output_format=mp3_44100_64" and tts["model_id"] == "eleven_v3" and tts["language_code"] == "uz"
        assert speech.stt(b"OggS..", "audio/ogg", "uz", ["ha", "yoʻq", "bilmayman <x>"]) == ("ha", 0.951)                 # пробел в уверенность не входит
        got = el.got[-1]
        assert got["model_id"] == "scribe_v2" and got["language_code"] == "uz" and got["keyterms"] == ["ha", "yoʻq", "bilmayman x"]
        st = admin.get("/api/care/voice/status")
        assert st["stt"] == "elevenlabs" and st["stt_live"] is True                                               # потоковое — по умолчанию
        live = speech.live_session("uz", ["ha", "yoʻq", "bu juda uzun ikki-uch soʻzli javob"])
        assert el.got[-1]["path"] == "/v1/single-use-token/realtime_scribe?max_session_duration_seconds=60"
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(live["url"]).query)
        assert live["url"].startswith("ws://127.0.0.1") and live["rate"] == 16000 and q["token"] == ["sut-abc"]
        assert q["model_id"] == ["scribe_v2_realtime"] and q["audio_format"] == ["pcm_16000"] and q["commit_strategy"] == ["vad"]
        assert q["language_code"] == ["uz"] and q["keyterms"] == ["ha", "yoʻq"] and q["include_timestamps"] == ["true"]     # длиннее 20 знаков — нет
        admin.put("/api/care/voice/settings", speech={"el_live": False})
        assert admin.get("/api/care/voice/status")["stt_live"] is False and speech.live_session("uz", [])["ok"] is False
        admin.put("/api/care/voice/settings", speech={"el_tts_model": "eleven_multilingual_v2"})
        assert speech.tts("Salom!", "uz", fresh=True)
        assert "language_code" not in el.got[-1]                                                                   # multilingual_v2 его не принимает
        admin.put("/api/care/voice/settings", speech={"el_key": "wrong-key-000000"})
        assert speech.tts("Yangi savol", "uz", fresh=True) is None and "HTTP 401" in speech.LAST["tts"]          # причина видна администратору
        r = admin.c.post("/api/care/voice/tts", json={"text": "Boshqa savol", "lang": "uz"})
        assert r.status_code == 204 and "HTTP 401" in urllib.parse.unquote(r.headers["X-Voice-Error"])     # и ведущему звонка — не молчаливый откат
    finally:
        el.srv.shutdown()
        admin.put("/api/care/voice/settings", speech={"tts": "browser", "stt": "browser"}, clear=["speech.el_key"])
