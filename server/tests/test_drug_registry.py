"""Госреестр ЛС → справочник МНН: сопоставление по ATC и названию, регистрация как проверка рецепта."""
from dmd.modules.visits import drug_registry

INN = {"code": "dict.inn", "version": 1, "title": {"ru": "МНН"}, "basis": {"note": "Основа."}, "items": [
    {"code": "omep", "title": {"ru": "омепразол"}, "latin": "Omeprazolum", "atc": "A02BC01", "doses": ["20 mg"]},
    {"code": "asa", "title": {"ru": "ацетилсалициловая кислота"}, "latin": "Acidum acetylsalicylicum", "atc": "B01AC06", "doses": ["75 mg"]},
    {"code": "gone", "title": {"ru": "старый"}, "latin": "Vetus", "atc": "Z99ZZ99", "doses": ["1 mg"]}]}


def rec(trade, inn, atc, until="2030-01-01", forever=False):
    return {"trade_name": trade, "inn": inn, "atc_code": atc, "certificate_expiry_date": until, "certificate_indefinitely": forever, "is_active": True}


def test_enrich_matches_by_atc_and_name_and_lists_the_rest():
    recs = [rec("ОМЕЗ®", "омепразол", "A02BC01"), rec("ОМЕПРАЗОЛ", "омепразол", "A02BC01", forever=True),
            rec("ОРНИЗОЛ", "орнидазол", "A02BC01"),                                  # ошибка кода в реестре — не к омепразолу
            rec("Аспирин Кардио", "Отсутствует утверждённое МНН", "B01AC06", "2031-05-01"),
            rec("Левоф", "левофлоксацин", "J01MA12"), rec("Левоф-2", "левофлоксацин", "J01MA12"), rec("Без кода", "что-то", "")]
    out, rep = drug_registry.enrich(INN, recs, {"title": "Reyestr", "url": "https://x", "date": "2026-12-07", "records": len(recs)})
    by = {i["code"]: i for i in out["items"]}
    assert out["version"] == 2 and out["registry"]["date"] == "2026-12-07" and "import-drug-registry" in out["basis"]["note"]
    assert by["omep"]["reg"] == {"n": 2, "until": None, "trade": ["ОМЕЗ", "ОМЕПРАЗОЛ"]}           # бессрочное — until None; ® убран
    assert by["asa"]["reg"]["n"] == 1 and by["asa"]["reg"]["until"] == "2031-05-01"           # без утверждённого МНН — по ATC
    assert by["gone"]["reg"]["n"] == 0 and rep["not_registered"][0]["code"] == "gone" and rep["no_atc"] == 1
    assert [(u["ru"], u["n"]) for u in out["unlisted"]] == [("левофлоксацин", 2), ("орнидазол", 1)]
    again, _ = drug_registry.enrich(out, recs, out["registry"])                               # повторный импорт не дублирует пояснение
    assert again["basis"]["note"].count("import-drug-registry") == 1


def test_check_warns_without_a_valid_registration():
    assert drug_registry.check({}, "2026-12-09") == []                                       # реестр не загружен — молчим
    assert drug_registry.check({"reg": {"n": 3, "until": None}}, "2026-12-09") == []
    assert drug_registry.check({"reg": {"n": 0, "until": None}}, "2026-12-09")[0]["kind"] == "registry"
    old = drug_registry.check({"reg": {"n": 1, "until": "2026-01-01"}}, "2026-12-09")
    assert old[0]["level"] == "warn" and "2026-01-01" in old[0]["text"]["ru"]
