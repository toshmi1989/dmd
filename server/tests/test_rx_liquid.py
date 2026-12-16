"""Детские жидкие формы: объём на приём по весу и возрасту, рецепт с концентрацией и числом флаконов, проверки дозы на килограмм."""
import pytest
from conftest import confirm_review
from test_real_descriptions import doctor_fill, to_doctor
from test_visit import clinic, patient  # noqa: F401

from dmd.modules.visits import liquid

pytestmark = pytest.mark.real_descriptions

AMOX = {"code": "amox_s", "form": "Susp.", "doses": ["250 mg/5 ml"], "volume_ml": 100, "kg": {"mg_day": [40, 90], "target": 50, "max_mg_day": 3000}}
PARA = {"code": "para_s", "form": "Sir.", "volume_ml": 100, "prn_freq": 4, "kg": {"mg_dose": [10, 15], "target_dose": 15, "mg_day": [30, 60], "max_mg_day": 4000}}
IBU = {"code": "ibu_s", "form": "Susp.", "kg": {"mg_dose": [5, 10], "mg_day": [15, 30], "max_mg_day": 1200}, "age": {"min_months": 3}}
DESLO = {"code": "deslo_s", "form": "Sir.", "age": {"min_months": 12, "bands": [{"lt_months": 72, "max_day": 1.25}, {"lt_months": 144, "max_day": 2.5}, {"lt_months": 2400, "max_day": 5}]}}
VITD = {"code": "vitd_g", "form": "Gtt.", "volume_ml": 10, "age": {"bands": [{"lt_months": 12, "max_day": 1000, "day": 500, "level": "warn"}]}}


def test_concentration_parsing_and_latin():
    assert liquid.conc("250 mg/5 ml") == (250, "mg", 5, "ml")
    assert liquid.conc("250/62,5 mg/5 ml") == (250, "mg", 5, "ml")                 # комбинация — по основному веществу
    assert liquid.conc("500 IU/gtt") == (500, "IU", 1, "gtt")
    assert liquid.conc("500 mg") is None
    assert [liquid._conc_latin(x) for x in ("250 mg/5 ml", "250/62,5 mg/5 ml", "2,5 mg/5 ml", "500 IU/gtt")] == ["0,25/5 ml", "0,25/0,0625/5 ml", "0,0025/5 ml", "500 IU/gtt"]


def test_suggested_amount_by_weight_age_and_maximum():
    assert liquid.suggest(AMOX, "250 mg/5 ml", 2, 15) == 7.5                       # 50 мг/кг/сут × 15 кг / 2 = 375 мг = 7,5 мл
    assert liquid.suggest(AMOX, "250 mg/5 ml", 2, 80) == 30                        # не больше 3000 мг/сут
    assert liquid.suggest(PARA, "120 mg/5 ml", 0, 12) == 7.5                       # 15 мг/кг на приём = 180 мг = 7,5 мл
    assert liquid.suggest(AMOX, "250 mg/5 ml", 2, None) is None
    assert liquid.suggest(DESLO, "2,5 mg/5 ml", 1, None, 40) == 2.5 and liquid.suggest(DESLO, "2,5 mg/5 ml", 1, None, 100) == 5
    assert liquid.suggest(VITD, "500 IU/gtt", 1, None, 6) == 1
    assert liquid.default_amount(AMOX, "250 mg/5 ml", 2, None) == 5


def test_checks_per_kilogram_age_and_missing_weight():
    lvl = lambda *a: [(c["kind"], c["level"]) for c in liquid.checks(*a)]
    assert lvl(AMOX, "250 mg/5 ml", 7.5, 2, 15, 42) == [("kg", "info")]
    assert lvl(AMOX, "250 mg/5 ml", 20, 2, 15, 42) == [("kg", "danger")]           # 133 мг/кг/сут
    assert lvl(AMOX, "250 mg/5 ml", 2, 2, 15, 42) == [("kg", "warn")]              # 13 мг/кг/сут
    assert lvl(AMOX, "250 mg/5 ml", 5, 2, None, 42) == [("kg", "warn")]            # нет свежего веса у ребёнка
    assert lvl(AMOX, "250 mg/5 ml", 5, 2, None, 400) == []                         # взрослому без веса — молча
    assert ("age", "danger") in lvl(IBU, "100 mg/5 ml", 2, 3, 5, 2)
    assert lvl(DESLO, "2,5 mg/5 ml", 5, 1, None, 40) == [("age", "danger")]        # 2,5 мг в 3 года — вдвое выше предела
    assert lvl(VITD, "500 IU/gtt", 4, 1, None, 6) == [("age", "warn")]
    c = liquid.checks(AMOX, "250 mg/5 ml", 7.5, 2, 15, 42)[0]["text"]["ru"]
    assert c == "15 кг: 25 мг/кг на приём, 50 мг/кг/сут (рекомендуется 40–90)"
    old = liquid.checks(AMOX, "250 mg/5 ml", 7.5, 2, 15, 42, "2026-10-01")[0]["text"]["ru"]
    assert old.startswith("15 кг (01.10.2026): ")                                 # вес с прошлого взвешивания — с датой


def test_prescription_line_with_bottles():
    text, signa = liquid.line(AMOX, "Amoxicillini", "250 mg/5 ml", 7.5, 2, 7)
    assert text == "Rp.: Susp. Amoxicillini 0,25/5 ml — 100 ml N. 2 D.S." and signa["ru"] == "По 7,5 мл 2 раз в день, 7 дн."
    text, signa = liquid.line(VITD, "Colecalciferoli", "500 IU/gtt", 2, 1, 0)
    assert text == "Rp.: Gtt. Colecalciferoli 500 IU/gtt — 10 ml D.S." and signa["uz"] == "2 tomchi dan kuniga 1 marta, uzoq muddat"
    assert liquid.bottles(PARA, 5, 0, 3) == 1


def test_child_prescription_by_the_visit_weight(clinic):  # noqa: F811
    """Ребёнок 3,5 лет, 15 кг по антропометрии визита: объём предлагается по весу, перебор блокирует подпись."""
    d = clinic["doctor"]
    p = patient(clinic, name="Bola Suyuqlik", sex="m", birth="2023-06-01")
    vid = to_doctor(clinic, p, {"form.nurse.anthropometry": {"height": 100, "weight": 15}})
    cat = {i["code"]: i for i in d.get(f"/api/visits/{vid}/rx/catalog")["items"]}
    assert cat["amox_s"]["form"] == "Susp." and cat["amox_s"]["reg"]["n"] > 0
    rx = {r["code"]: r for r in d.put(f"/api/visits/{vid}/rx", items=[{"code": "amox_s", "dose": "250 mg/5 ml", "freq": 2, "days": 7},
                                                                        {"code": "deslo_s"}, {"code": "vitd_g"}])}
    a = rx["amox_s"]
    assert (a["amount"], a["unit"], a["suggest_amount"], a["packs"]) == (7.5, "ml", 7.5, 2)
    assert a["line"] == "Rp.: Susp. Amoxicillini 0,25/5 ml — 100 ml N. 2 D.S." and a["signa"]["ru"] == "По 7,5 мл 2 раз в день, 7 дн."
    assert [c["level"] for c in a["checks"] if c["kind"] == "kg"] == ["info"]
    assert rx["deslo_s"]["amount"] == 2.5 and rx["vitd_g"]["amount"] == 2 and rx["vitd_g"]["unit"] == "gtt"
    assert d.put(f"/api/visits/{vid}/rx", 400, items=[{"code": "amox_s", "amount": 0}])["code"] == "visits.rx_bad_amount"
    assert d.put(f"/api/visits/{vid}/rx", 400, items=[{"code": "amox_s", "amount": 80}])["code"] == "visits.rx_bad_amount"
    over = d.put(f"/api/visits/{vid}/rx", items=[{"code": "amox_s", "dose": "250 mg/5 ml", "freq": 2, "days": 7, "amount": 20}])[0]
    assert over["amount"] == 20 and over["checks"][0]["level"] == "danger" and over["checks"][0]["text"]["ru"].startswith("Доза выше")
    d.post(f"/api/visits/{vid}/dx", 201, code="J02.9")
    doctor_fill(clinic, vid, {})
    d.put(f"/api/visits/{vid}/kind", value="first")
    err = d.post(f"/api/visits/{vid}/sign", 400)
    assert err["code"] == "visits.rx_danger" and err["details"]["rx"] == ["amox_s"]
    d.put(f"/api/visits/{vid}/rx", items=[{"code": "amox_s", "dose": "250 mg/5 ml", "freq": 2, "days": 7, "amount": 7.5}])
    confirm_review(d, vid)
    d.post(f"/api/visits/{vid}/sign")


def test_infant_below_the_minimum_age(clinic):  # noqa: F811
    d = clinic["doctor"]
    p = patient(clinic, name="Chaqaloq Suyuqlik", sex="f", birth="2026-10-20")
    vid = to_doctor(clinic, p, {"form.nurse.anthropometry": {"height": 56, "weight": 5}})
    r = d.put(f"/api/visits/{vid}/rx", items=[{"code": "ibu_s"}])[0]
    assert any(c["kind"] == "age" and c["level"] == "danger" for c in r["checks"]), r["checks"]


def test_two_saves_at_once_do_not_collide(clinic):  # noqa: F811
    """Двойное сохранение рецепта (Enter и уход с поля) раньше падало на уникальном ключе: теперь сохранения идут по очереди."""
    from concurrent.futures import ThreadPoolExecutor
    d = clinic["doctor"]
    p = patient(clinic, name="Bola Ikki Saqlash", sex="m", birth="2023-06-01")
    vid = to_doctor(clinic, p, {"form.nurse.anthropometry": {"height": 100, "weight": 15}})
    body = [{"code": "amox_s", "dose": "250 mg/5 ml", "freq": 2, "days": 7, "amount": 20}]
    for _ in range(3):
        with ThreadPoolExecutor(4) as ex:
            res = list(ex.map(lambda _: d.put(f"/api/visits/{vid}/rx", items=body), range(4)))
        assert all(r[0]["amount"] == 20 for r in res)
    assert [r["code"] for r in d.get(f"/api/visits/{vid}/card")["rx"]] == ["amox_s"]


def test_weight_from_the_last_weighing_within_the_schedule(clinic):  # noqa: F811
    """Ребёнка 3–7 лет взвешивают раз в 6 месяцев (dict.anthropometry.schedule): во втором визите без антропометрии
    доза считается по весу из прошлой подписанной карты, а в тексте проверки — дата взвешивания."""
    d = clinic["doctor"]
    p = patient(clinic, name="Bola Grafik", sex="m", birth="2023-06-01")
    vid = to_doctor(clinic, p, {"form.nurse.anthropometry": {"height": 100, "weight": 15}})
    d.post(f"/api/visits/{vid}/dx", 201, code="J02.9")
    doctor_fill(clinic, vid, {})
    d.put(f"/api/visits/{vid}/kind", value="first")
    confirm_review(d, vid)
    d.post(f"/api/visits/{vid}/sign")
    vid2 = to_doctor(clinic, p, {"form.nurse.anthropometry": {"height": None, "weight": None}})
    r = d.put(f"/api/visits/{vid2}/rx", items=[{"code": "amox_s", "dose": "250 mg/5 ml", "freq": 2, "days": 7}])[0]
    assert r["amount"] == 7.5 and r["suggest_amount"] == 7.5
    kg = [c for c in r["checks"] if c["kind"] == "kg"]
    assert kg[0]["level"] == "info" and kg[0]["text"]["ru"].startswith("15 кг (")
