"""Тип обращения: острое / хроническое / профилактика. Определяется у медсестры (система предлагает), врач получает короткий путь.

Инвариант безопасности: тип меняет только глубину опроса; тревожные признаки, скрининг, осмотр, диагноз, план, рецепты и подпись — при любом типе.
"""
import copy
import json

import pytest
from conftest import REAL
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
