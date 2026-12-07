"""Плановый дистанционный скрининг, шаг 1 (ТЗ 7.3): кому из участка положен дистанционный опрос, какие опросники и через какой канал.

Положено — программа подходит по полу и возрасту, срок прошёл, у программы есть опросник, который можно задать дистанционно
(`remote_forms` в dict.screening.programs), и человек не на Д-учёте по нозологии программы (`exclude_dispensary`).
Канал: приложение (есть кабинет пациента) → звонок (известен телефон) → на дому (приказ № 175, прил. 1, гл. 4, п. 8 «в»).
Дистанционный ответ выполнением скрининга не считается: оценка по анкетам — в кабинете доврачебного осмотра (прил. 6, п. 27).
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from dmd.modules.cabinet import contract as cabinet
from dmd.modules.registry import contract as registry
from dmd.modules.visits import contract as visits

from .district import T, excluded_by, program_done
from .models import Dispensary
from .service import today

CHANNELS = ("app", "call", "home")
CHANNEL_TITLE = {"app": T("Ilova orqali", "Через приложение"), "call": T("Qoʻngʻiroq orqali", "Звонком"), "home": T("Uyda (xatlov paytida)", "На дому (при подворном обходе)")}
ASKED = ("yesno", "choice", "multi", "number", "date", "text")       # note, section, calc — не вопросы


def questions(form: dict) -> int:
    """Сколько вопросов задаётся дистанционно: без пояснений, вычисляемых полей и вопросов, требующих осмотра (remote=false)."""
    return sum(1 for f in form["fields"] if f["type"] in ASKED and f.get("remote", True) and not f.get("retired"))


def channel(p: dict, ch: dict | None) -> str:
    if ch:
        return "app"
    return "call" if p.get("phone") else "home"


def build(db: Session, pats: list[dict]) -> dict:
    d = today()
    ids = [p["id"] for p in pats]
    progs = [x for x in (registry.published(db, "dict.screening.programs")["items"] if registry.exists(db, "dict.screening.programs") else []) if x.get("remote_forms")]
    forms = {c: registry.published(db, c) for prog in progs for c in prog["remote_forms"] if registry.exists(db, c)}
    facts = visits.panel_facts(db, ids)
    reg: dict[str, set[str]] = {}
    for x in db.scalars(select(Dispensary).where(Dispensary.patient_id.in_(ids), Dispensary.state == "active")) if ids else []:
        reg.setdefault(x.patient_id, set()).add(x.nosology)
    chans = cabinet.channels(db, ids)

    items, excluded = [], []
    for p in pats:
        due = []
        for prog in progs:
            if not visits.program_applies(prog, p):
                continue
            why = excluded_by(prog, reg.get(p["id"], set()))
            if why:
                excluded.append({"id": p["id"], "full_name": p["full_name"], "last_visit": facts[p["id"]]["last"].isoformat() if facts[p["id"]]["last"] else None, "program": prog["code"], "title": prog["title"], "nosology": why})
                continue
            ok, last = program_done(prog, p, facts[p["id"]], d)
            if ok:
                continue
            fs = [{"code": c, "title": forms[c]["title"], "questions": questions(forms[c])} for c in prog["remote_forms"] if c in forms]
            if fs:
                due.append({"code": prog["code"], "title": prog["title"], "forms": fs, "in_person": prog.get("what"), "last": last.isoformat() if last else None})
        if due:
            c = chans.get(p["id"])
            items.append({"id": p["id"], "full_name": p["full_name"], "sex": p["sex"], "age": p["age"], "age_months": p["age_months"],
                          "last_visit": facts[p["id"]]["last"].isoformat() if facts[p["id"]]["last"] else None, "channel": channel(p, c), "telegram": bool(c and c["telegram"]), "phone_known": bool(p.get("phone") or (c and c["phone"])),
                          "programs": due, "questions": sum({f["code"]: f["questions"] for x in due for f in x["forms"]}.values())})
    return {"date": d.isoformat(), "total": len(pats), "items": items, "excluded": excluded,
            "by_channel": {k: sum(1 for i in items if i["channel"] == k) for k in CHANNELS},
            "by_program": [{"code": x["code"], "title": x["title"], "count": sum(1 for i in items if any(y["code"] == x["code"] for y in i["programs"]))} for x in progs]}


def segments(r: dict, pats: list[dict]) -> list[dict]:
    """Тот же список — сегментами экрана «Mening uchastkam» (вкладка «Masofaviy skrining»): по каналам, по программам, исключённые."""
    mem = lambda i, why: {"id": i["id"], "full_name": i["full_name"], "sex": i["sex"], "age": i["age"], "age_months": i["age_months"], "why": why, "last": i.get("last_visit")}
    names = lambda i: ", ".join(x["title"]["uz"] for x in i["programs"])
    out = [{"id": f"rm_{k}", "section": "remote", "title": CHANNEL_TITLE[k], "of": None, "tone": "",
            "members": [mem(i, f"{names(i)} · {i['questions']} savol") for i in r["items"] if i["channel"] == k]} for k in CHANNELS]
    for prog in r["by_program"]:
        out.append({"id": f"rm_p_{prog['code']}", "section": "remote", "title": prog["title"], "of": None, "tone": "",
                    "members": [mem(i, CHANNEL_TITLE[i["channel"]]["uz"]) for i in r["items"] if any(x["code"] == prog["code"] for x in i["programs"])]})
    by: dict[str, dict] = {}
    for e in r["excluded"]:
        by.setdefault(e["id"], {"why": [], "last_visit": e["last_visit"]})["why"].append(e["title"]["uz"])
    who = {p["id"]: p for p in pats}
    out.append({"id": "rm_excluded", "section": "remote", "title": T("Dispanser hisobida — skriningdan chiqarilgan", "На Д-учёте — исключены из скрининга"), "of": None, "tone": "",
                "members": [mem({**who[k], "last_visit": v["last_visit"]}, ", ".join(v["why"])) for k, v in by.items()]})
    for s in out:
        s["count"] = len(s["members"])
    return out


SEX_TITLE = {"f": T("Ayollar", "Женщины"), "m": T("Erkaklar", "Мужчины")}


def call_groups(r: dict) -> dict:
    """Плановый обзвон голосовым помощником (ТЗ 7.3, шаг 4): кому положен опрос — группами контингента.
    Группа — пол и одинаковый набор опросников (он зависит от пола и возраста): один сценарий вопросов на всю группу.
    В группе и те, чей телефон неизвестен (phone=false): имитации звонка номер не нужен, а настоящий обзвон их пропустит."""
    groups: dict[tuple, dict] = {}
    no_phone = 0
    for i in r["items"]:
        no_phone += not i["phone_known"]
        fs = {f["code"]: f for p in i["programs"] for f in p["forms"]}
        key = (i["sex"], tuple(sorted(fs)))
        g = groups.setdefault(key, {"key": f"{i['sex']}:{'+'.join(sorted(fs))}", "sex": i["sex"], "forms": list(fs.values()),
                                    "programs": {}, "members": []})
        for p in i["programs"]:
            g["programs"][p["code"]] = p["title"]
        g["members"].append({"id": i["id"], "full_name": i["full_name"], "age": i["age"], "channel": i["channel"], "questions": i["questions"],
                             "phone": i["phone_known"]})
    out = []
    for g in groups.values():
        ages = [m["age"] for m in g["members"] if m["age"] is not None]
        lo, hi = (min(ages), max(ages)) if ages else (None, None)
        span = f"{lo}–{hi}" if lo != hi else f"{lo}"
        g.update(age_min=lo, age_max=hi, count=len(g["members"]), no_phone=sum(not m["phone"] for m in g["members"]), questions=max(m["questions"] for m in g["members"]),
                 title=T(f"{SEX_TITLE[g['sex']]['uz']}, {span} yosh", f"{SEX_TITLE[g['sex']]['ru']}, {span} лет"),
                 programs=[{"code": k, "title": v} for k, v in g["programs"].items()])
        g["members"].sort(key=lambda m: (m["age"] or 0, m["full_name"]))
        out.append(g)
    out.sort(key=lambda g: (g["sex"], g["age_min"] or 0, g["key"]))
    return {"date": r["date"], "groups": out, "no_phone": no_phone}
