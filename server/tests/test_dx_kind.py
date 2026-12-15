"""Вид диагноза: основной один; врач может поменять."""
import sys
sys.path.insert(0, "tests/acceptance")
import pytest
from _acc import *  # noqa: F401,F403
from _acc import _clock_at_t0, clinic, fresh_db  # noqa: F401

pytestmark = pytest.mark.real_descriptions


def test_the_doctor_changes_which_diagnosis_is_the_main_one(clinic):
    p, vid = to_doctor(clinic)
    a = clinic["doctor"].post(f"/api/visits/{vid}/dx", 201, code="I10")
    b = clinic["doctor"].post(f"/api/visits/{vid}/dx", 201, code="E11.9")
    assert (a["kind"], b["kind"]) == ("main", "concomitant")
    assert clinic["doctor"].put(f"/api/visits/{vid}/dx/E11.9/kind", kind="main")["kind"] == "main"
    kinds = {d["code"]: d["kind"] for d in clinic["doctor"].get(f"/api/visits/{vid}/card")["dx"]}
    assert kinds == {"I10": "concomitant", "E11.9": "main"}
    assert clinic["doctor"].put(f"/api/visits/{vid}/dx/I10/kind", 400, kind="other")["code"] == "visits.dx_bad_kind"


def test_full_icd_registry_search_and_suspected_diagnosis(clinic):
    """Реестр DMED: 14,5 тыс. кодов. Ищем по коду без точки, латинице с любым апострофом, кириллице; подрубрика выше рубрики;
    подозрение («?») сохраняется и попадает в запись визита."""
    p, vid = to_doctor(clinic)
    d = clinic["doctor"]
    assert d.get(f"/api/visits/{vid}/dx/search?q=j069")[0]["code"] == "J06.9"
    cyr = d.get(f"/api/visits/{vid}/dx/search?q=" + "ўткир аппендицит")
    lat = d.get(f"/api/visits/{vid}/dx/search?q=o'tkir appenditsit")
    assert {x["code"] for x in cyr} == {x["code"] for x in lat} and "K35.2" in {x["code"] for x in lat}
    k35 = [x["code"] for x in lat]
    assert k35.index("K35.2") < k35.index("K35")                                     # уточнённый код выше рубрики с подрубриками
    assert next(x for x in lat if x["code"] == "K35")["group"] is True
    assert next(x for x in lat if x["code"] == "K35.2")["dmed"] is False             # обновление ВОЗ — в перечне DMED его нет
    c151 = d.get(f"/api/visits/{vid}/dx/search?q=C15.1")[0]
    assert c151["title"]["uz"].startswith("Qiziloʻngach xavfli oʻsmasi: ") and c151["parent"] is None   # подрубрика-продолжение — с рубрикой
    assert d.get(f"/api/visits/{vid}/dx/search?q=U07.1")[0]["code"] == "U07.1"          # класс XXII (COVID-19)
    a = d.post(f"/api/visits/{vid}/dx", 201, code="A01.0", suspected=True)
    assert a["suspected"] is True and a["title"]["uz"]
    assert d.put(f"/api/visits/{vid}/dx/A01.0/suspected", suspected=False)["suspected"] is False
    d.put(f"/api/visits/{vid}/dx/A01.0/suspected", suspected=True)
    assert [x["suspected"] for x in d.get(f"/api/visits/{vid}/card")["dx"]] == [True]


def _variants_subset(tmp_path, codes):
    """Кусок настоящего файла формулировок (только нужные коды, тексты перенумерованы) — загрузка за доли секунды."""
    import gzip
    import json
    from pathlib import Path
    src = Path(__file__).resolve().parents[2] / "descriptions" / "data" / "icd10.variants.jsonl.gz"
    with gzip.open(src, "rt", encoding="utf-8") as f:
        meta, strings = json.loads(f.readline()), json.loads(f.readline())["strings"]
        recs = [json.loads(line) for line in f if line[9:9 + 8].split('"')[0] in codes]
    used = sorted({i for r in recs for b, s, *_ in r["rows"] for i in (b, *s)})
    new = {old: k for k, old in enumerate(used)}
    for r in recs:
        r["rows"] = [[new[b], [new[x] for x in s], rt, q] for b, s, rt, q in r["rows"]]
        r["axes"] = {str(new[int(k)]): v for k, v in r["axes"].items() if int(k) in new}
    (tmp_path / "data").mkdir()
    with gzip.open(tmp_path / "data" / "icd10.variants.jsonl.gz", "wt", encoding="utf-8") as f:
        f.write(json.dumps(meta, ensure_ascii=False) + "\n")
        f.write(json.dumps({"strings": [strings[i] for i in used]}, ensure_ascii=False) + "\n")
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return tmp_path


def test_clinical_formulation_is_composed_from_the_registry(clinic, tmp_path):
    """Сборщик: основа → признаки, которые встречаются вместе в реестре; сохраняется только строка реестра; поля [ҳафта] — ввод."""
    from dmd.core.db import session_scope
    from dmd.modules.visits import icd_variants
    root = _variants_subset(tmp_path, {"J18.9", "O10.0"})
    with session_scope() as db:
        assert icd_variants.load(db, root).endswith("2 кодов")
        assert icd_variants.load(db, root) is None                                   # тот же файл — без перезагрузки
    p, vid = to_doctor(clinic)
    d = clinic["doctor"]
    d.post(f"/api/visits/{vid}/dx", 201, code="J18.9")
    b = d.get(f"/api/visits/{vid}/dx/J18.9/variants")
    assert {x["cyr"] for x in b["bases"]} >= {"Пневмония", "Шифохонадан ташқари пневмония"} and "Ogʻirlik / daraja" in b["axes"]
    cap = next(x for x in b["bases"] if x["cyr"] == "Шифохонадан ташқари пневмония")
    assert cap["uz"] == "Shifoxonadan tashqari pnevmoniya"
    r = d.get(f"/api/visits/{vid}/dx/J18.9/variants?base={cap['id']}")
    byname = {t["cyr"]: int(i) for i, t in r["texts"].items()}
    heavy, light = byname["оғир кечиши"], byname["енгил кечиши"]
    assert not any(heavy in s and light in s for s, _ in r["rows"])                 # несовместимое в реестре не встречается вместе
    assert r["axis"][str(heavy)] == 4                                                  # ось «тяжесть»
    bad = d.put(f"/api/visits/{vid}/dx/J18.9/clinical", 400, base=cap["id"], segs=[heavy, light])
    assert bad["code"] == "visits.dx_variant_unknown"
    seg = next(s for s, _ in r["rows"] if heavy in s and len(s) == 2)
    got = d.put(f"/api/visits/{vid}/dx/J18.9/clinical", base=cap["id"], segs=list(reversed(seg)))["clinical"]
    assert got["cyr"].startswith("Шифохонадан ташқари пневмония, ") and "оғир кечиши" in got["cyr"] and got["segs"] == seg   # порядок — как в реестре
    assert got["uz"].startswith("Shifoxonadan tashqari pnevmoniya, ")
    assert d.get(f"/api/visits/{vid}/card")["dx"][0]["clinical"]["cyr"] == got["cyr"]
    assert d.put(f"/api/visits/{vid}/dx/J18.9/clinical", base=None)["clinical"] is None          # убрать формулировку
    d.post(f"/api/visits/{vid}/dx", 201, code="O10.0")
    ob = d.get(f"/api/visits/{vid}/dx/O10.0/variants")["bases"]
    preg = next(x for x in ob if x["cyr"] == "Ҳомиладорлик [№]")
    pr = d.get(f"/api/visits/{vid}/dx/O10.0/variants?base={preg['id']}")
    assert {"[№]", "[ҳафта]"} <= set(pr["fields"])
    segs = next(s for s, _ in pr["rows"] if any("[ҳафта]" in pr["texts"][str(i)]["cyr"] for i in s))
    assert d.put(f"/api/visits/{vid}/dx/O10.0/clinical", 400, base=preg["id"], segs=segs, values={"[№]": "2", "[ҳафта]": "50"})["code"] == "visits.dx_field_bad"
    c = d.put(f"/api/visits/{vid}/dx/O10.0/clinical", base=preg["id"], segs=segs, values={"[№]": "2", "[ҳафта]": "32"})["clinical"]
    assert c["cyr"].startswith("Ҳомиладорлик 2") and "32 ҳафта" in c["cyr"] and "[" not in c["uz"] and "32 hafta" in c["uz"]


def test_route_hint_is_a_draft_from_the_registry(clinic, tmp_path):
    """Маршрут — подсказка по реестру DMED (не утверждён): по коду — общее для всех строк и зависящее от формулировки;
    «?» меняет маршрут (подозрение — семейный врач); с формулировкой — ровно её строка."""
    from dmd.core.db import session_scope
    from dmd.modules.visits import icd_variants
    root = _variants_subset(tmp_path, {"I10"})
    with session_scope() as db:
        icd_variants.load(db, root)
    p, vid = to_doctor(clinic)
    d = clinic["doctor"]
    d.post(f"/api/visits/{vid}/dx", 201, code="I10")
    r = d.get(f"/api/visits/{vid}/dx/I10/route")["route"]
    assert r["approved"] is False and r["basis"] == "code" and r["by_suspicion"] is True and r["variants"] > 1
    assert {"dx_family", "dx_district"} <= set(r["sometimes"]) and r["always"] == []
    d.put(f"/api/visits/{vid}/dx/I10/suspected", suspected=True)
    s = d.get(f"/api/visits/{vid}/dx/I10/route")["route"]
    assert s["variants"] == 1 and set(s["always"]) == {"103", "dx_family", "tx_family"} and s["sometimes"] == []
    d.put(f"/api/visits/{vid}/dx/I10/suspected", suspected=False)
    b = d.get(f"/api/visits/{vid}/dx/I10/variants")["bases"]
    gk = next(x for x in b if x["cyr"] == "Гипертония касаллиги")
    rows = d.get(f"/api/visits/{vid}/dx/I10/variants?base={gk['id']}")["rows"]
    d.put(f"/api/visits/{vid}/dx/I10/clinical", base=gk["id"], segs=rows[0][0])
    f = d.get(f"/api/visits/{vid}/dx/I10/route")["route"]
    assert f["basis"] == "formulation" and f["always"] and f["sometimes"] == []
    assert d.get(f"/api/visits/{vid}/dx/N40/route", 404)["code"] == "visits.dx_not_chosen"
