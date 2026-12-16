"""Тип обращения: острое / хроническое / профилактика. Определяется у медсестры (система предлагает), врач получает короткий путь.

Инвариант безопасности: тип меняет только глубину опроса; тревожные признаки, скрининг, осмотр, диагноз, план, рецепты и подпись — при любом типе.
"""
import copy
import json

import pytest
from conftest import REAL, confirm_review
from test_real_descriptions import fill
from test_visit import clinic, patient  # noqa: F401

from dmd.modules.registry import service as registry

pytestmark = pytest.mark.real_descriptions
SAFE = ["attention", "triage", "measure", "screening", "objective", "physical", "dx", "plan", "rx", "outcome", "sign"]


def nurse_to_doctor(c, p, purpose, *, track=None):
    v = c["reg"].post("/api/visits", 201, patient_id=p["id"], purpose="", **({"track": track} if track else {}))
    card = c["nurse"].get(f"/api/visits/{v['id']}/card")
    for s in card["steps"]:
        for item in s["forms"]:
            extra = purpose if item["code"] == "form.nurse.purpose" else {}
            fill(c["nurse"], v["id"], {**item, "answers": {**item["answers"], **extra}})
    return v["id"], c["nurse"].get(f"/api/visits/{v['id']}/card")


def doctor_steps(c, vid):
    card = c["doctor"].get(f"/api/visits/{vid}/card")
    return card, [s["code"] for s in card["steps"]]


def test_acute_from_the_nurse_short_path_and_focus(clinic):  # noqa: F811
    p = patient(clinic, name="Aliyev Sardor", sex="m", birth="1990-03-03")
    vid, ncard = nurse_to_doctor(clinic, p, {"purpose": ["acute"], "complaints": ["cough", "fever"]})
    tr = ncard["visit"]["track"]
    assert tr["value"] is None and tr["suggested"] == "acute" and tr["why"] == "purpose"
    assert clinic["nurse"].put(f"/api/visits/{vid}/track", value="acute")["value"] == "acute"         # медсестра подтверждает
    assert clinic["nurse"].post(f"/api/visits/{vid}/move", to="doctor")["stage"] == "doctor"
    card, st = doctor_steps(clinic, vid)
    assert "vitae" not in st and "epid" in st and "morbi" in st                                   # острой ОРВИ анамнез жизни не нужен
    assert all(s in st for s in SAFE)
    compl = next(i for s in card["steps"] for i in s["forms"] if i["code"] == "form.doctor.complaints")
    assert set(compl["focus"]) == {"sec_gen", "sec_resp", "sec_ent"}                                  # разделы по жалобам медсестры
    d = clinic["doctor"]
    assert d.put(f"/api/visits/{vid}/track", 400, value="whim")["code"] == "visits.bad_track"
    d.post(f"/api/visits/{vid}/dx", 201, code="J06.9")
    for s in card["steps"]:
        for item in [i for i in s["forms"] if not i["readonly"]]:
            fill(d, vid, item)
    d.put(f"/api/visits/{vid}/kind", value="first")
    confirm_review(d, vid)
    done = d.post(f"/api/visits/{vid}/sign")                                                     # пропущенный шаг подписи не мешает
    assert done["text"]["uz"][0] == {"title": "Murojaat turi", "lines": ["oʻtkir kasallik"]}
    assert done["text"]["ru"][0] == {"title": "Тип обращения", "lines": ["острое заболевание"]}


def test_chronic_by_dispensary_and_prevention_each_keep_safety(clinic):  # noqa: F811
    p = patient(clinic, name="Rahimova Gulnora", sex="f", birth="1955-01-01")
    clinic["doctor"].post(f"/api/care/patient/{p['id']}/dispensary", 201, nosology="fd1", basis="АГ 2 степени")
    vid, ncard = nurse_to_doctor(clinic, p, {})
    tr = ncard["visit"]["track"]
    assert tr["suggested"] == "chronic" and tr["why"] == "dispensary" and tr["dispensary"]          # без цели и жалоб — по диспансерному учёту
    clinic["nurse"].post(f"/api/visits/{vid}/move", to="doctor")
    _, st = doctor_steps(clinic, vid)
    assert "epid" not in st and "vitae" in st and "morbi" in st and all(s in st for s in SAFE)
    clinic["doctor"].put(f"/api/visits/{vid}/track", value="prevent")                                 # врач меняет тип: путь перестраивается
    _, st = doctor_steps(clinic, vid)
    assert "epid" not in st and "morbi" not in st and "vitae" in st and all(s in st for s in SAFE)
    clinic["doctor"].put(f"/api/visits/{vid}/track", value=None)                                      # сброс — снова подсказка системы
    assert clinic["doctor"].get(f"/api/visits/{vid}/card")["visit"]["track"]["value"] is None


def test_unknown_track_is_the_full_path_and_the_registry_can_mark_it(clinic):  # noqa: F811
    p = patient(clinic, name="Qodirov Bekzod", sex="m", birth="1985-07-07")
    vid, ncard = nurse_to_doctor(clinic, p, {})
    assert ncard["visit"]["track"]["suggested"] is None
    clinic["nurse"].post(f"/api/visits/{vid}/move", to="doctor")
    _, st = doctor_steps(clinic, vid)
    assert {"morbi", "vitae", "epid"} <= set(st)                                                     # тип не определён — опрос полный
    p2 = patient(clinic, name="Qodirova Malika", sex="f", birth="1987-07-07")
    vid2, ncard2 = nurse_to_doctor(clinic, p2, {}, track="prevent")
    assert ncard2["visit"]["track"]["value"] == "prevent"
    assert clinic["reg"].post("/api/visits", 400, patient_id=patient(clinic, name="Boboyev Aziz", sex="m", birth="1980-01-01")["id"], track="nope")["code"] == "visits.bad_track"


def test_card_schema_forbids_tracks_on_safety_steps(clinic):  # noqa: F811
    card = json.loads((REAL / "cards" / "card.doctor.json").read_text())
    for code in ("triage", "screening", "dx", "sign", "attention"):
        bad = copy.deepcopy(card)
        next(s for s in bad["steps"] if s["code"] == code)["tracks"] = ["acute"]
        assert registry.validate(bad), code                                                    # ошибка схемы — не публикуется
    assert not registry.validate(card)


def sign_simple(c, vid, override=None):
    d = c["doctor"]
    d.post(f"/api/visits/{vid}/dx", 201, code="I10")
    for s in d.get(f"/api/visits/{vid}/card")["steps"]:
        for item in [i for i in s["forms"] if not i["readonly"]]:
            fill(d, vid, {**item, "answers": {**item["answers"], **(override or {}).get(item["code"], {})}})
    d.put(f"/api/visits/{vid}/kind", value="first")
    confirm_review(d, vid)
    return d.post(f"/api/visits/{vid}/sign")


def test_chronic_as_last_time_copies_complaints_not_the_exam(clinic):  # noqa: F811
    p = patient(clinic, name="Ergasheva Zulfiya", sex="f", birth="1960-02-02")
    clinic["doctor"].post(f"/api/care/patient/{p['id']}/dispensary", 201, nosology="fd1", basis="АГ 2 степени")
    vid, _ = nurse_to_doctor(clinic, p, {})
    clinic["nurse"].post(f"/api/visits/{vid}/move", to="doctor")
    first = sign_simple(clinic, vid, {"form.doctor.complaints": {"bphigh": "yes"}})
    assert first["stage"] == "done"
    vid2, _ = nurse_to_doctor(clinic, p, {"purpose": ["disp"]})
    clinic["nurse"].post(f"/api/visits/{vid2}/move", to="doctor")
    d = clinic["doctor"]
    d.post(f"/api/visits/{vid2}/history/seen")                                                         # история прошлых карт — сначала
    items = {i["code"]: i for s in d.get(f"/api/visits/{vid2}/card")["steps"] for i in s["forms"]}
    assert items["form.doctor.complaints"]["last"] and items["form.doctor.morbi"]["last"]
    assert items["form.doctor.objective"].get("last") is None                                         # осмотр не копируется
    out = d.post(f"/api/visits/{vid2}/forms/form.doctor.objective/repeat", 400)
    assert out["code"] == "visits.no_last"
    rep = d.post(f"/api/visits/{vid2}/forms/form.doctor.complaints/repeat")
    assert rep["state"] == "draft" and rep["answers"]["bphigh"] == "yes"                                 # черновик: врач сверяет сам
    d.put(f"/api/visits/{vid2}/forms/form.doctor.complaints", answers={**rep["answers"], "weak": "yes"}, finish=True)
    done = sign_simple(clinic, vid2)
    ru = next(sec for sec in done["text"]["ru"] if sec["title"] == "Жалобы")["lines"]
    assert ru[-1].startswith("по данным визита от ") and ru[-1].endswith("сверено и подтверждено на приёме")


def test_acute_has_no_as_last_time(clinic):  # noqa: F811
    p = patient(clinic, name="Saidov Jasur", sex="m", birth="1992-02-02")
    vid, _ = nurse_to_doctor(clinic, p, {"purpose": ["acute"]})
    clinic["nurse"].post(f"/api/visits/{vid}/move", to="doctor")
    items = [i for s in clinic["doctor"].get(f"/api/visits/{vid}/card")["steps"] for i in s["forms"]]
    assert all(not i.get("last") for i in items)


def test_prevention_checklist_by_sex_and_age(clinic):  # noqa: F811
    p = patient(clinic, name="Nazarova Feruza", sex="f", birth="1976-04-04")         # 50 лет: маммография, шейка матки, ССЗ
    vid, ncard = nurse_to_doctor(clinic, p, {"purpose": ["prof"]})
    assert ncard["visit"]["track"]["suggested"] == "prevent"
    items = {(i["group"], i["code"]): i for i in ncard["checklist"]}
    assert items[("measure", "form.nurse.vitals")]["state"] == "done"                                  # медсестра уже измерила
    assert {"scr.cvd", "scr.findrisc", "scr.breast", "scr.gyn"} <= {c for g, c in items if g == "screen"}
    assert "scr.prostate" not in {c for g, c in items if g == "screen"}                                # не по полу
    assert items[("test", "mammo")]["state"] == "due" and items[("test", "hpv_pcr")]["state"] == "due"
    assert ("test", "usbreast") not in items                                                           # не по возрасту
    assert not [k for k in items if k[0] == "vaccine"]                                                 # детский календарь взрослому не показывается
    clinic["nurse"].post(f"/api/visits/{vid}/move", to="doctor")
    d = clinic["doctor"]
    d.put(f"/api/visits/{vid}/orders", items=[{"kind": "fd", "code": "mammo"}])
    card = d.get(f"/api/visits/{vid}/card")
    assert next(i for i in card["checklist"] if i["code"] == "mammo")["state"] == "ordered"
    d.put(f"/api/visits/{vid}/track", value="acute")
    assert d.get(f"/api/visits/{vid}/card")["checklist"] is None                                       # только при профилактике


def test_prevention_checklist_shows_child_vaccines(clinic):  # noqa: F811
    p = patient(clinic, name="Karimov Temur", sex="m", birth="2025-06-01")
    vid, ncard = nurse_to_doctor(clinic, p, {"purpose": ["prof"]})
    vac = [i for i in ncard["checklist"] if i["group"] == "vaccine"]
    assert vac and all(i["state"] in ("overdue", "soon") for i in vac)


def test_chronic_control_next_booking_closes_the_plan_and_sends_a_memo(clinic):  # noqa: F811
    from datetime import date, timedelta
    p = patient(clinic, name="Yusupov Rustam", sex="m", birth="1962-08-08")
    started = (date.today() - timedelta(days=200)).isoformat()
    clinic["doctor"].post(f"/api/care/patient/{p['id']}/dispensary", 201, nosology="fd1", basis="АГ 2 степени", started_on=started)
    vid, _ = nurse_to_doctor(clinic, p, {"purpose": ["disp"]})
    clinic["nurse"].post(f"/api/visits/{vid}/move", to="doctor")
    d = clinic["doctor"]
    nc = d.get(f"/api/visits/{vid}/next-control")
    assert nc["why"] == "plan" and nc["suggested"] == 365 and nc["regular"] == 365 and nc["times"]       # АГ по приказу — не реже раза в год
    d.put(f"/api/visits/{vid}/rx", items=[{"code": "enal", "dose": "10 mg", "freq": 2, "days": 0, "reason": {"kind": "rule", "source": "doctor", "text": "старт"}}])
    nc = d.get(f"/api/visits/{vid}/next-control")
    assert nc["why"] == "changed" and nc["days"] == 30                                                   # лечение начато — контроль через месяц
    nc90 = d.get(f"/api/visits/{vid}/next-control?days=90")
    assert nc90["days"] == 90 and nc90["day"] > nc["day"]
    booked = d.post(f"/api/visits/{vid}/next-control", 201, day=nc["day"], time=nc["times"][0])
    assert d.post(f"/api/visits/{vid}/next-control", 409, day=nc["day"], time=nc["times"][1])["code"] == "visits.next_booked"
    assert d.get(f"/api/visits/{vid}/next-control")["booked"]["id"] == booked["id"]
    done = sign_simple(clinic, vid)
    m = done["memo"]
    assert "Enalaprilum 10 mg" in m["uz"] and "Keyingi nazorat:" in m["uz"] and "103" in m["uz"]       # лекарства, дата, когда звонить 103
    assert "Следующий контроль:" in m["ru"] and done["memo_to"] is None                                 # кабинета нет — памятку врач отдаёт сам
    evs = [e for e in clinic["doctor"].get(f"/api/care/patient/{p['id']}")["events"] if e["kind"] == "dispensary"]
    assert any(e["state"] == "done" for e in evs) and any(e["state"] == "planned" for e in evs)          # осмотр закрыт, следующий — в плане


def test_no_next_control_without_dispensary(clinic):  # noqa: F811
    p = patient(clinic, name="Olimov Sherzod", sex="m", birth="1995-01-01")
    vid, _ = nurse_to_doctor(clinic, p, {"purpose": ["acute"]})
    clinic["nurse"].post(f"/api/visits/{vid}/move", to="doctor")
    assert clinic["doctor"].get(f"/api/visits/{vid}/next-control") is None


def test_passport_gathers_the_longitudinal_picture(clinic):  # noqa: F811
    """Паспорт пациента: учёт, длительная терапия, динамика давления — из прошлых визитов, без перелистывания карт."""
    young = patient(clinic, name="Tursunov Bekzod", sex="m", birth="2004-05-05")
    v0 = clinic["reg"].post("/api/visits", 201, patient_id=young["id"], purpose="")
    assert clinic["nurse"].get(f"/api/visits/{v0['id']}/card")["passport"] is None                  # первое обращение — показывать нечего
    from datetime import timedelta
    from dmd.core import clock
    p = patient(clinic, name="Karimova Dilnoza", sex="f", birth="1962-04-04")
    started = (clock.now().date() - timedelta(days=200)).isoformat()             # от часов приложения, не от сегодняшней даты: часы в тестах стоят
    clinic["doctor"].post(f"/api/care/patient/{p['id']}/dispensary", 201, nosology="fd1", basis="АГ 2 степени", started_on=started)
    vid, first = nurse_to_doctor(clinic, p, {})
    assert first["passport"]["dispensary"][0]["overdue"] == 1                                       # срок первого осмотра прошёл
    assert first["passport"]["overdue"][0]["kind"] == "dispensary"
    clinic["nurse"].put(f"/api/visits/{vid}/forms/form.nurse.vitals", answers={"sys": 152, "dia": 96, "hr": 80, "rr": 16, "temp": 36.6, "tmeth": "axillary", "spo2": 97}, finish=True)
    clinic["nurse"].post(f"/api/visits/{vid}/move", to="doctor")
    d = clinic["doctor"]
    d.put(f"/api/visits/{vid}/rx", items=[{"code": "enal", "dose": "10 mg", "freq": 2, "days": 0, "reason": {"kind": "rule", "source": "doctor", "text": "старт"}}])
    assert sign_simple(clinic, vid)["stage"] == "done"
    vid2, ncard = nurse_to_doctor(clinic, p, {"purpose": ["disp"]})
    clinic["nurse"].put(f"/api/visits/{vid2}/forms/form.nurse.vitals", answers={"sys": 134, "dia": 84, "hr": 72, "rr": 16, "temp": 36.6, "tmeth": "axillary", "spo2": 98}, finish=True)
    assert ncard["passport"] is not None                                                           # медсестре — тоже
    clinic["nurse"].post(f"/api/visits/{vid2}/move", to="doctor")
    d.post(f"/api/visits/{vid2}/history/seen")
    pp = d.get(f"/api/visits/{vid2}/card")["passport"]
    disp = pp["dispensary"][0]
    assert disp["icd"] == "I10–I15" and disp["since"] and disp["next"] and disp["overdue"] == 0 and disp["title"]["ru"]
    assert disp["last"]                                                                            # хронический приём подписан — осмотр состоялся
    assert [t["code"] for t in pp["therapy"]] == ["enal"] and pp["therapy"][0]["dose"] == "10 mg"
    bp = next(m for m in pp["measures"] if m["key"] == "bp")
    assert [s["values"] for s in bp["series"]][:2] == [[134, 84], [152, 96]]                       # сегодня — первым
    assert pp["visits_year"] == 1 and pp["last_visit"]
    assert not any(c["code"] == "I10" for c in pp["chronic"] + pp["recent"])                     # учёт не повторяется в списке диагнозов
    assert any(o["kind"] == "screening" for o in pp["overdue"])                                    # 64 года: программы скрининга по возрасту


def test_card_review_asks_before_signing_and_records_the_answer(clinic):  # noqa: F811
    """Проверка карты перед подписью (docs/24): не запрет, а вопрос. Диагноз ОРВИ при жалобах без кашля и насморка,
    перинатальный код у взрослого, «как в прошлый раз» без единой правки, дата повторного приёма против записи —
    подпись ждёт, пока врач подтвердит или исправит. Изменились данные — вопрос задаётся снова; подтверждённое — в записи."""
    from datetime import date, timedelta
    p = patient(clinic, name="Karimova Dilnoza", sex="f", birth="1961-06-06")
    clinic["doctor"].post(f"/api/care/patient/{p['id']}/dispensary", 201, nosology="fd1", basis="АГ 2 степени",
                          started_on=(date.today() - timedelta(days=200)).isoformat())
    vid, _ = nurse_to_doctor(clinic, p, {})
    clinic["nurse"].post(f"/api/visits/{vid}/move", to="doctor")
    assert sign_simple(clinic, vid, {"form.doctor.complaints": {"bphigh": "yes"}})["stage"] == "done"
    vid2, _ = nurse_to_doctor(clinic, p, {"purpose": ["disp"]})
    clinic["nurse"].post(f"/api/visits/{vid2}/move", to="doctor")
    d = clinic["doctor"]
    d.post(f"/api/visits/{vid2}/history/seen")
    rep = d.post(f"/api/visits/{vid2}/forms/form.doctor.complaints/repeat")
    d.put(f"/api/visits/{vid2}/forms/form.doctor.complaints", answers=rep["answers"], finish=True)          # ни одной правки
    nc = d.get(f"/api/visits/{vid2}/next-control?days=90")
    d.post(f"/api/visits/{vid2}/next-control", 201, day=nc["day"], time=nc["times"][0])
    d.post(f"/api/visits/{vid2}/dx", 201, code="J06.9")
    hits = [x for x in d.get(f"/api/visits/{vid2}/dx/search?q=P07") if x["code"].startswith("P07")]
    assert hits and hits[0]["age_note"]["ru"].startswith("Состояние перинатального периода")
    for s in d.get(f"/api/visits/{vid2}/card")["steps"]:
        for item in [i for i in s["forms"] if not i["readonly"] and i["code"] not in ("form.doctor.complaints", "form.doctor.outcome")]:
            fill(d, vid2, item)
    out = next(i for s in d.get(f"/api/visits/{vid2}/card")["steps"] for i in s["forms"] if i["code"] == "form.doctor.outcome")
    nxt = (date.fromisoformat(nc["day"]) - timedelta(days=60)).isoformat()                          # «через месяц», а записан через три
    fill(d, vid2, {**out, "answers": {**out["answers"], "next": nxt}})
    d.put(f"/api/visits/{vid2}/kind", value="repeated")
    items = {i["code"]: i for i in d.get(f"/api/visits/{vid2}/review")["items"]}
    assert set(items) == {"resp_no_complaints", "repeat:form.doctor.complaints", "dates"}, items
    assert not any(i["confirmed"] for i in items.values()) and items["resp_no_complaints"]["step"] == "complaints"
    out = d.post(f"/api/visits/{vid2}/sign", 400)
    assert out["code"] == "visits.review_pending" and len(out["details"]["items"]) == 3, out
    d.put(f"/api/visits/{vid2}/review/resp_no_complaints", ok=True)
    assert d.put(f"/api/visits/{vid2}/review/nope", 404, ok=True)["code"] == "visits.review_item"
    # Новый диагноз меняет данные правила — подтверждение не переносится на другие данные; плюс вопрос о возрасте.
    d.post(f"/api/visits/{vid2}/dx", 201, code="P07.3", kind="concomitant")
    items = {i["code"]: i for i in d.get(f"/api/visits/{vid2}/review")["items"]}
    assert "dx_age:P07.3" in items and items["resp_no_complaints"]["confirmed"] is False
    assert sorted(confirm_review(d, vid2)) == sorted(["dx_age:P07.3", "resp_no_complaints", "repeat:form.doctor.complaints", "dates"])
    done = d.post(f"/api/visits/{vid2}/sign")
    sec = next(x for x in done["text"]["ru"] if x["title"] == "Проверка карты")["lines"]
    assert len(sec) == 4 and all(line.endswith("Проверено врачом, подтверждено.") for line in sec)
    assert any(line.startswith("P07.3: Состояние перинатального периода") for line in sec)
    uz = next(x for x in done["text"]["uz"] if x["title"] == "Kartani tekshirish")["lines"]
    assert all(line.endswith("Shifokor tekshirdi va tasdiqladi.") for line in uz)
    assert d.put(f"/api/visits/{vid2}/review/dates", 409, ok=False)["code"] == "visits.signed"


def test_next_visit_date_comes_from_the_control_plan_and_follows_the_booking(clinic):  # noqa: F811
    """Дата повторного приёма подставляется сама: по графику диспансерного наблюдения (АГ — раз в год), после записи
    на контроль — датой записи, если врач её не менял. Вписанную врачом дату система не трогает."""
    from datetime import date, timedelta
    p = patient(clinic, name="Rasulov Anvar", sex="m", birth="1958-03-03")
    clinic["doctor"].post(f"/api/care/patient/{p['id']}/dispensary", 201, nosology="fd1", basis="АГ 2 степени",
                          started_on=(date.today() - timedelta(days=200)).isoformat())
    vid, _ = nurse_to_doctor(clinic, p, {"purpose": ["disp"]})
    clinic["nurse"].post(f"/api/visits/{vid}/move", to="doctor")
    d = clinic["doctor"]
    out = lambda: next(i for s in d.get(f"/api/visits/{vid}/card")["steps"] for i in s["forms"] if i["code"] == "form.doctor.outcome")  # noqa: E731
    o = out()
    assert o["derived"]["next"] == "control" and o["context"]["ctx.control"]["source"] == "plan" and o["context"]["ctx.control"]["days"] == 365
    plan = o["answers"]["next"]
    assert d.get(f"/api/visits/{vid}/control-day")["control"]["day"] == plan                            # то же — при открытии шага исхода
    d.put(f"/api/visits/{vid}/forms/form.doctor.outcome", answers={**o["answers"]})                       # сохранено как подставлено
    nc = d.get(f"/api/visits/{vid}/next-control?days=90")
    booked = d.post(f"/api/visits/{vid}/next-control", 201, day=nc["day"], time=nc["times"][0])
    o = out()
    assert o["answers"]["next"] == booked["day"] != plan and o["context"]["ctx.control"]["source"] == "booked"     # дата пошла за записью
    assert "dates" not in [i["code"] for i in d.get(f"/api/visits/{vid}/review")["items"]]

    # Дату, вписанную врачом, запись не трогает — расхождение спросит проверка карты.
    p2 = patient(clinic, name="Rasulova Nodira", sex="f", birth="1959-04-04")
    clinic["doctor"].post(f"/api/care/patient/{p2['id']}/dispensary", 201, nosology="fd1", basis="АГ 2 степени",
                          started_on=(date.today() - timedelta(days=200)).isoformat())
    vid2, _ = nurse_to_doctor(clinic, p2, {"purpose": ["disp"]})
    clinic["nurse"].post(f"/api/visits/{vid2}/move", to="doctor")
    mine = (date.today() + timedelta(days=10)).isoformat()
    o2 = next(i for s in d.get(f"/api/visits/{vid2}/card")["steps"] for i in s["forms"] if i["code"] == "form.doctor.outcome")
    d.put(f"/api/visits/{vid2}/forms/form.doctor.outcome", answers={**o2["answers"], "next": mine})
    nc = d.get(f"/api/visits/{vid2}/next-control?days=90")
    d.post(f"/api/visits/{vid2}/next-control", 201, day=nc["day"], time=nc["times"][0])
    o2 = next(i for s in d.get(f"/api/visits/{vid2}/card")["steps"] for i in s["forms"] if i["code"] == "form.doctor.outcome")
    assert o2["answers"]["next"] == mine and "next" not in o2["derived"]
    assert "dates" in [i["code"] for i in d.get(f"/api/visits/{vid2}/review")["items"]]


def test_card_review_report_shows_where_doctors_fix_instead_of_confirming(clinic):  # noqa: F811
    """Отчёт rep.card_review: по пункту проверки — доля визитов, где врач исправил данные, а не подтвердил."""
    from datetime import date, timedelta
    d = clinic["doctor"]
    # 1) вопрос «ОРВИ без жалоб» — врач исправил диагноз (убрал J06.9): пункт ушёл до подписи.
    p = patient(clinic, name="Hasanov Ilyos", sex="m", birth="1985-05-05")
    vid, _ = nurse_to_doctor(clinic, p, {})
    clinic["nurse"].post(f"/api/visits/{vid}/move", to="doctor")
    d.post(f"/api/visits/{vid}/dx", 201, code="J06.9")
    for s in d.get(f"/api/visits/{vid}/card")["steps"]:
        for item in [i for i in s["forms"] if not i["readonly"]]:
            fill(d, vid, item)
    d.put(f"/api/visits/{vid}/kind", value="first")
    assert "resp_no_complaints" in [i["code"] for i in d.get(f"/api/visits/{vid}/review")["items"]]      # врач увидел
    d.call("DELETE", f"/api/visits/{vid}/dx/J06.9")
    d.post(f"/api/visits/{vid}/dx", 201, code="Z00.0")
    assert d.post(f"/api/visits/{vid}/sign")["stage"] == "done"
    # 2) тот же вопрос — врач подтвердил.
    p2 = patient(clinic, name="Hasanova Laylo", sex="f", birth="1986-06-06")
    vid2, _ = nurse_to_doctor(clinic, p2, {})
    clinic["nurse"].post(f"/api/visits/{vid2}/move", to="doctor")
    d.post(f"/api/visits/{vid2}/dx", 201, code="J06.9")
    for s in d.get(f"/api/visits/{vid2}/card")["steps"]:
        for item in [i for i in s["forms"] if not i["readonly"]]:
            fill(d, vid2, item)
    d.put(f"/api/visits/{vid2}/kind", value="first")
    assert confirm_review(d, vid2) == ["resp_no_complaints"]
    d.post(f"/api/visits/{vid2}/sign")
    today = date.today()
    rep = clinic["admin"].post("/api/reports/run", code="rep.card_review", since=(today - timedelta(days=400)).isoformat(), until=(today + timedelta(days=400)).isoformat())
    row = next(r for r in rep["rows"] if r["key"] == ["resp_no_complaints"])
    assert row["n"] == 2 and row["hit"] == 1 and row["value"] == 0.5


def test_antibiotic_for_a_viral_infection_without_a_complication_is_asked_with_the_protocol_page(clinic):  # noqa: F811
    """Протокол «Грипп и другие ОРВИ», с. 32 (A1): антибиотик — только при бактериальном осложнении. Врач выписал
    амоксициллин при J06.9 — проверка карты спрашивает со ссылкой на страницу; диагноз осложнения (синусит) снимает вопрос."""
    p = patient(clinic, name="Toshmatov Sanjar", sex="m", birth="1990-07-07")
    vid, _ = nurse_to_doctor(clinic, p, {})
    clinic["nurse"].post(f"/api/visits/{vid}/move", to="doctor")
    d = clinic["doctor"]
    d.post(f"/api/visits/{vid}/dx", 201, code="J06.9")
    d.put(f"/api/visits/{vid}/rx", items=[{"code": "amox", "dose": "500 mg", "freq": 3, "days": 7, "reason": {"kind": "rule", "source": "doctor", "text": "профилактика"}}])
    items = {i["code"]: i for i in d.get(f"/api/visits/{vid}/review")["items"]}
    abx = items["abx_no_complication"]
    assert abx["step"] == "rx" and abx["refs"][0]["page"] == 32 and abx["refs"][0]["url"].endswith("#page=32")
    d.post(f"/api/visits/{vid}/dx", 201, code="J01.9", kind="concomitant")
    assert "abx_no_complication" not in [i["code"] for i in d.get(f"/api/visits/{vid}/review")["items"]]
