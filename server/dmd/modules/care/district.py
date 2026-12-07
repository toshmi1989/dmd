"""Дашборд участка: контингент семейного врача (бригады) и семейной медсестры, планы и показатели.

Обязанности — docs/19-district.md: врач ведёт «профиль здоровья» прикреплённой территории, таблицу населения по возрастам и годовой план
(приказ № 175, прил. 1 и 6), группы риска 1–4 и диспансерный учёт (прил. 6 и 8), беременных до 12 недель (прил. 1); медсестра — свой участок,
план патронажа на месяц, неделю и день (прил. 1, 2). Показатели и пороги — прил. 12 (критерии оценки).
Каждая цифра — это список людей: сегмент {id, section, title, count, of, members}.
Чего нет в данных, не выдумывается: календарь прививок — черновик из вторичного источника; по нему строится план, охват (прил. 12) не считается.
"""
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from dmd.modules.registry import contract as registry
from dmd.modules.visits import contract as visits

from .models import CareEvent, Dispensary, Pregnancy, Vaccination
from .service import today, vaccine_calendar, vaccine_plan

T = lambda uz, ru: {"uz": uz, "ru": ru}

# Программы скрининга без своих форм и исследований в справочнике: чем подтверждается выполнение (рабочее правило Платформы).
PROGRAM_EVIDENCE = {"diabetes": {"forms": ["scr.findrisc", "form.nurse.glucose"], "orders": ["glu"]}}
# Профосмотр детей: сколько раз в год — dict.screening.programs (child.checkup.visits_per_year); выполнен, если последний визит не старше 12/N мес.
KPI = {   # приказ № 175, прил. 12, п. 1.2 (врач) и 1.3 (семейная медсестра); low — что ниже нижнего порога: штраф (penalty) или ноль баллов (zero)
    "screening": {"title": T("Kattalar skriningi (reja boʻyicha)", "Скрининг взрослых по плану"), "target": 90, "penalty": 79, "low": "zero",
                  "ref": "Приказ № 175, прил. 12, п. 1.2 и 1.3, стр. 1: ≥90 % — 30 баллов, 80–89 % — 15, ≤79 % — 0"},
    "children": {"title": T("Bolalar skriningi va koʻriklari (0–17)", "Скрининг и осмотры детей до 18 лет"), "target": 90, "penalty": 79, "low": "zero",
                 "ref": "Приказ № 175, прил. 12, п. 1.2 и 1.3, стр. 2: ≥90 % — 30 баллов, 80–89 % — 15, ≤79 % — 0"},
    "pregnancy12": {"title": T("Homiladorlar 12 haftagacha hisobga olingan", "Беременные на учёте до 12 недель"), "target": 95, "penalty": 89, "low": "penalty",
                    "ref": "Приказ № 175, прил. 12: ≤89 % — минус 20 (врач, п. 1.2 стр. 4) / минус 30 (медсестра, п. 1.3 стр. 5); 90–94 % — минус 10 / минус 15"},
    "patronage": {"title": T("Patronaj rejasi bajarilishi", "Выполнение плана патронажа"), "target": 95, "penalty": 89, "low": "penalty",
                  "ref": "Приказ № 175, прил. 12, п. 1.3 стр. 4 (медсестра): патронаж детей 0–18 ≤89 % — минус 30, 90–94 % — минус 15"},
    "dispensary": {"title": T("Dispanser koʻriklari oʻz vaqtida", "Д-осмотры в срок"), "target": 90, "penalty": None, "low": None,
                   "ref": "Приказ № 175, прил. 8: наблюдение не реже кратности нозологии; в прил. 12 показателя нет — порог Платформы рабочий"},
}


def icd_in(code: str, spec: str) -> bool:
    """Код МКБ попадает в строку справочника: «I10–I15» (диапазон рубрик), «K29.4», «E11» (рубрика с подрубриками)."""
    code = code.upper()
    if "–" in spec:
        lo, hi = spec.split("–")
        return lo[:3] <= code[:3] <= hi[:3] if len(lo) <= 3 else lo <= code <= hi
    return code == spec or code.startswith(spec + ".") or (len(spec) == 3 and code[:3] == spec)


def excluded_by(prog: dict, nosologies: set[str]) -> list[str]:
    """Строки Д-учёта, по которым человек исключён из программы (ТЗ Ж.3: «система исключает состоящих на учёте по этой нозологии»)."""
    return sorted(set(prog.get("exclude_dispensary", [])) & nosologies)


def program_done(prog: dict, p: dict, f: dict, d: date) -> tuple[bool, date | None]:
    """Выполнена ли программа в срок и когда последний раз. f — panel_facts пациента: даты закрытых форм и назначений подписанных визитов."""
    code, m = prog["code"], p["age_months"]
    if code in ("child.checkup", "child.deep"):
        per = 12
        if code == "child.checkup":
            for row in prog.get("visits_per_year", []):
                lo = row.get("age_months_from", row.get("age_from", 0) * 12)
                hi = row.get("age_months_to", (row.get("age_to", 200) + 1) * 12)
                if lo <= m < hi:
                    per = max(1, round(12 / row["count"]))
        done_on = f["last"]
        return done_on is not None and (d - done_on).days <= per * 30.44 + 7, done_on
    # общие формы медсестры (рост, давление) заполняются на каждом визите: скрининг подтверждает его собственная форма или исследование
    own = [c for c in prog.get("forms", []) if not c.startswith("form.nurse.")] or prog.get("forms", [])
    ev = PROGRAM_EVIDENCE.get(code, {"forms": own, "orders": prog.get("orders", [])})
    dates = [f["forms"][c] for c in ev["forms"] if c in f["forms"]] + [f["orders"][c] for c in ev["orders"] if c in f["orders"]]
    done_on = max(dates) if dates else None
    return done_on is not None and (d - done_on).days <= (prog.get("period_months") or 12) * 30.44, done_on


def _weeks_now(g: Pregnancy, d: date) -> int:
    return max(0, 40 - (g.edd - d).days // 7)


def build(db: Session, pats: list[dict], who: str) -> dict:
    """who: doctor / nurse — от этого зависят показатели в шапке (у медсестры — патронаж)."""
    d = today()
    ids = [p["id"] for p in pats]
    facts = visits.panel_facts(db, ids)
    progs = registry.published(db, "dict.screening.programs")["items"] if registry.exists(db, "dict.screening.programs") else []
    preg = {g.patient_id: g for g in db.scalars(select(Pregnancy).where(Pregnancy.patient_id.in_(ids), Pregnancy.state == "active"))} if ids else {}
    disp: dict[str, list[Dispensary]] = {}
    for x in db.scalars(select(Dispensary).where(Dispensary.patient_id.in_(ids), Dispensary.state == "active")) if ids else []:
        disp.setdefault(x.patient_id, []).append(x)
    evs: dict[str, list[CareEvent]] = {}
    for e in db.scalars(select(CareEvent).where(CareEvent.patient_id.in_(ids), CareEvent.due_date >= d - timedelta(days=365), CareEvent.due_date <= d + timedelta(days=60))) if ids else []:
        evs.setdefault(e.patient_id, []).append(e)
    vacc = {}
    for v in db.scalars(select(Vaccination).where(Vaccination.patient_id.in_(ids))) if ids else []:
        vacc.setdefault(v.patient_id, []).append(v)
    nos = registry.published(db, "dict.dispensary.registry")["items"] if registry.exists(db, "dict.dispensary.registry") else []
    nos_by_code = {i["code"]: i["icd"] for i in nos}
    nos_specs = [sp for i in nos for sp in i["icd"]]
    cal = vaccine_calendar(db)          # черновик календаря даёт план; охват (прил. 12) — только по утверждённому

    segs: dict[str, dict] = {}

    def seg(sid: str, sec: str, title: dict, of: str | None = None, tone: str = "") -> dict:
        segs[sid] = {"id": sid, "section": sec, "title": title, "of": of, "tone": tone, "members": []}
        return segs[sid]

    def add(sid: str, p: dict, why: str = "") -> None:
        segs[sid]["members"].append({"id": p["id"], "full_name": p["full_name"], "sex": p["sex"], "age": p["age"], "age_months": p["age_months"], "why": why,
                                     "last": facts[p["id"]]["last"].isoformat() if facts[p["id"]]["last"] else None})

    # ── Контингент: таблица населения по возрастам (прил. 6) ──
    for sid, title in (("all", T("Barcha biriktirilganlar", "Все прикреплённые")), ("kids", T("Bolalar 0–17", "Дети 0–17")), ("inf", T("1 yoshgacha", "До 1 года")),
                       ("u5", T("5 yoshgacha", "До 5 лет")), ("adults", T("Kattalar 18+", "Взрослые 18+")), ("a65", T("65 va undan katta", "65 и старше")),
                       ("w1549", T("Ayollar 15–49 (fertil yosh)", "Женщины 15–49 (фертильный возраст)"))):
        seg(sid, "base", title)
    for g in (1, 2, 3, 4):
        seg(f"rg{g}", "risk", T(f"{g}-xavf guruhi", f"Группа риска {g}"), "adults")
    seg("rg0", "risk", T("Guruh belgilanmagan (18+)", "Группа не определена (18+)"), "adults", "warn")
    # ── Беременные (прил. 1, 2) ──
    seg("pg_all", "preg", T("Homiladorlar", "Беременные"))
    seg("pg_t1", "preg", T("I trimestr (14 haftagacha)", "I триместр (до 14 нед.)"), "pg_all")
    seg("pg_t2", "preg", T("II trimestr (14–27)", "II триместр (14–27)"), "pg_all")
    seg("pg_t3", "preg", T("III trimestr (28+)", "III триместр (28+)"), "pg_all")
    seg("pg_late", "preg", T("12 haftadan keyin hisobga olingan", "Поставлены после 12 недель"), "pg_all", "bad")
    seg("pg_risk", "preg", T("Oʻrta va yuqori xavf", "Средний и высокий риск"), "pg_all", "warn")
    seg("pg_edd", "preg", T("30 kun ichida tugʻruq muddati", "Срок родов в ближайшие 30 дней"), "pg_all")
    # ── Диспансерный учёт (прил. 8) ──
    seg("d_reg", "disp", T("Dispanser hisobida", "На Д-учёте"))
    seg("d_over", "disp", T("Dispanser koʻrigi muddati oʻtgan", "Д-осмотр просрочен"), "d_reg", "bad")
    seg("d_soon", "disp", T("30 kun ichida dispanser koʻrigi", "Д-осмотр в ближайшие 30 дней"), "d_reg")
    seg("d_gap", "disp", T("Surunkali kasallik, dispanser hisobisiz", "Хроническое заболевание без Д-учёта"), None, "warn")
    # ── Скрининг (прил. 6) ──
    seg("scr_any", "scr", T("Kamida bitta skrining yoki koʻrik muddati oʻtgan", "Просрочен хотя бы один скрининг или осмотр"), None, "bad")
    for prog in progs:
        if prog["code"] == "tb":
            continue                    # группы риска ТБ — по анкете и решению врача; по возрасту и полу не вычисляются
        seg(f"scr_{prog['code']}", "scr", prog["title"], None, "warn")
    # ── Патронаж и план (прил. 2) ──
    seg("ev_over", "plan", T("Rejadagi tashrif oʻtkazib yuborilgan", "Плановый контакт пропущен или просрочен"), None, "bad")
    seg("ev_today", "plan", T("Bugun", "Сегодня"))
    seg("ev_week", "plan", T("Shu hafta (7 kun)", "На этой неделе (7 дней)"))
    seg("ev_month", "plan", T("30 kun ichida", "В ближайшие 30 дней"))
    seg("inf_nov", "work", T("1 yoshgacha: 30 kundan ortiq koʻrilmagan", "До 1 года: не видели больше 30 дней"), "inf", "bad")
    seg("novisit", "work", T("Kattalar: 12 oydan ortiq tashrif yoʻq", "Взрослые: нет визита больше 12 месяцев"), "adults", "warn")
    seg("vac_soon", "vac", T("30 kun ichida emlash muddati", "Прививка в ближайшие 30 дней"))
    seg("vac_over", "vac", T("Muddati oʻtgan, emlash qayd etilmagan", "Срок прошёл, прививка не записана"), None, "bad")
    seg("vac_review", "vac", T("Tibbiy chetlatishni qayta koʻrish", "Пересмотр медотвода"), None, "warn")
    seg("vac_refused", "vac", T("Emlashdan bosh tortgan", "Отказ от прививки"), None, "warn")

    kpi = {k: [0, 0] for k in KPI}      # [выполнено, подлежит]
    kpi_vac = [0, 0]
    per_week = [{"week": w + 1, "patronage": 0, "dispensary": 0, "vaccination": 0} for w in range(4)]
    for p in pats:
        a, m, f = p["age"], p["age_months"], facts[p["id"]]
        add("all", p)
        if a < 18:
            add("kids", p)
        if m < 12:
            add("inf", p)
            seen = f["last"] is not None and (d - f["last"]).days <= 30
            if not seen and not any(e.state == "done" and e.kind == "patronage" and e.done_at and (d - e.done_at.date()).days <= 30 for e in evs.get(p["id"], [])):
                add("inf_nov", p, f"oxirgi tashrif: {f['last'] or '—'}")
        if m < 60:
            add("u5", p)
        if a >= 18:
            add("adults", p)
            add(f"rg{p['risk_group']}" if p.get("risk_group") in (1, 2, 3, 4) else "rg0", p)
            if f["last"] is None or (d - f["last"]).days > 365:
                add("novisit", p, f"oxirgi tashrif: {f['last'] or '—'}")
        if a >= 65:
            add("a65", p)
        if p["sex"] == "f" and 15 <= a <= 49:
            add("w1549", p)
        # беременность
        g = preg.get(p["id"])
        if g:
            w = _weeks_now(g, d)
            add("pg_all", p, f"{w} hafta")
            add("pg_t1" if w < 14 else "pg_t2" if w < 28 else "pg_t3", p, f"{w} hafta")
            if g.late:
                add("pg_late", p, f"{g.weeks_at_reg} haftada hisobga olingan")
            if g.risk in ("medium", "high"):
                add("pg_risk", p, ", ".join(g.factors) or g.risk)
            if 0 <= (g.edd - d).days <= 30:
                add("pg_edd", p, g.edd.isoformat())
            if g.registered_on.year == d.year or (d - g.registered_on).days <= 365:
                kpi["pregnancy12"][1] += 1
                kpi["pregnancy12"][0] += not g.late
        # диспансерный учёт
        mine = disp.get(p["id"], [])
        if mine:
            add("d_reg", p, ", ".join(x.icd for x in mine))
        dev = [e for e in evs.get(p["id"], []) if e.kind == "dispensary"]
        over = [e for e in dev if (e.state == "planned" and e.due_date < d) or e.state == "missed"]
        if over:
            add("d_over", p, ", ".join(e.label for e in over[:2]))
        if mine:
            kpi["dispensary"][1] += 1
            kpi["dispensary"][0] += not over
        if any(e.state == "planned" and d <= e.due_date <= d + timedelta(days=30) for e in dev):
            add("d_soon", p, ", ".join(e.label for e in dev if e.state == "planned" and d <= e.due_date <= d + timedelta(days=30)))
        # хроническое заболевание из перечня Д-наблюдения (прил. 8), а пациент по нему не на учёте
        gap = sorted(c for c in (p.get("chronic") or []) if any(icd_in(c, sp) for sp in nos_specs) and not any(icd_in(c, sp) for x in mine for sp in nos_by_code.get(x.nosology, [x.icd])))
        if gap:
            add("d_gap", p, ", ".join(gap))
        # скрининг
        due_any, applies_any = [], False
        on_reg = {x.nosology for x in mine}
        for prog in progs:
            code = prog["code"]
            if code == "tb" or not visits.program_applies(prog, p) or excluded_by(prog, on_reg):
                continue
            ok, done_on = program_done(prog, p, f, d)
            applies_any = True
            if not ok:
                add(f"scr_{code}", p, f"oxirgi: {done_on}" if done_on else "oʻtmagan")
                due_any.append(code)
        if due_any:
            add("scr_any", p, ", ".join(due_any))
        if applies_any:             # прил. 12: взрослые и дети до 18 лет — отдельные показатели; человек выполнен, если ни одна его программа не просрочена
            k = "children" if a < 18 else "screening"
            kpi[k][1] += 1
            kpi[k][0] += not due_any
        # план: патронаж, Д-осмотры, медотводы
        for e in evs.get(p["id"], []):
            if e.state == "planned":
                delta = (e.due_date - d).days
                if delta < 0:
                    add("ev_over", p, f"{e.label} · {e.due_date.isoformat()}")
                elif delta == 0:
                    add("ev_today", p, e.label)
                if 0 <= delta < 7:
                    add("ev_week", p, f"{e.label} · {e.due_date.isoformat()}")
                if 0 <= delta <= 30:
                    add("ev_month", p, f"{e.label} · {e.due_date.isoformat()}")
                if 0 <= delta < 28 and e.kind in per_week[0]:
                    per_week[delta // 7][e.kind] += 1
                if e.kind == "vaccination" and delta <= 30:
                    add("vac_review", p, e.label)
            elif e.state == "missed" and (d - e.due_date).days <= 90:
                add("ev_over", p, f"{e.label} · {e.due_date.isoformat()} (oʻtkazib yuborilgan)")
            if e.kind == "patronage" and e.due_date <= d and (d - e.due_date).days <= 365 and e.state in ("done", "missed", "planned"):
                if e.state == "planned" and (d - e.due_date).days <= 14:
                    continue            # срок ещё в пределах допуска — не считается ни выполнением, ни пропуском
                kpi["patronage"][1] += 1
                kpi["patronage"][0] += e.state == "done"
        # план прививок ребёнка по календарю: что подходит, что просрочено (записи нет); нагрузка по неделям
        if a < 18 and cal["items"]:
            plan = vaccine_plan(p, vacc.get(p["id"], []), cal, d)
            soon = [x for x in plan if x["state"] == "soon"]
            over = [x for x in plan if x["state"] == "overdue"]
            if soon:
                add("vac_soon", p, ", ".join(f"{x['label']} · {x['due']}" for x in soon))
            if over:
                add("vac_over", p, ", ".join(x["label"] for x in over[:6]) + (f" (+{len(over) - 6})" if len(over) > 6 else ""))
            for x in plan:
                delta = (date.fromisoformat(x["due"]) - d).days
                if x["state"] in ("soon", "planned") and 0 <= delta < 28:
                    per_week[delta // 7]["vaccination"] += 1
            if not cal["draft"]:
                due = [x for x in plan if x["state"] != "planned" and x["state"] != "soon"]
                kpi_vac[0] += sum(1 for x in due if x["state"] == "done")
                kpi_vac[1] += len(due)
        if any(v.state == "refused" for v in vacc.get(p["id"], [])):
            add("vac_refused", p, ", ".join(v.vaccine for v in vacc[p["id"]] if v.state == "refused"))

    order = ["patronage", "pregnancy12", "screening", "children", "dispensary"] if who == "nurse" else ["screening", "children", "pregnancy12", "dispensary", "patronage"]
    kpis = []
    for k in order:
        done, of = kpi[k]
        pct = round(done * 100 / of) if of else None
        state = "none" if pct is None else "ok" if pct >= KPI[k]["target"] else "bad" if KPI[k]["penalty"] is not None and pct <= KPI[k]["penalty"] else "warn"
        kpis.append({"code": k, **KPI[k], "done": done, "of": of, "pct": pct, "state": state})
    vdone, vof = kpi_vac
    vpct = round(vdone * 100 / vof) if vof and not cal["draft"] else None
    vstate = ("no_calendar" if not cal["items"] else "draft" if cal["draft"] else "none" if vpct is None else "ok" if vpct >= 95 else "bad" if vpct <= 89 else "warn")
    kpis.append({"code": "vaccination", "title": T("Emlash (milliy kalendar)", "Прививки по нацкалендарю"), "target": 95, "penalty": 89, "low": "penalty", "done": vdone, "of": vof, "pct": vpct,
                 "state": vstate, "ref": "Приказ № 175, прил. 12: 95–100 % — 40 баллов, ≤89 % — минус 20 (врач). Календарь — черновик из вторичного источника: план строится, охват не считается"
                 if cal["draft"] else "Приказ № 175, прил. 12: 95–100 % — 40 баллов, 90–94 % — 20, ≤89 % — минус 20 (врач)"})
    for s in segs.values():
        s["count"] = len(s["members"])
    from .remote import build as remote_build, segments as remote_segments      # ТЗ 7.3, шаг 1: кому положен дистанционный опрос
    rsegs = remote_segments(remote_build(db, pats), pats)
    return {"date": d.isoformat(), "who": who, "total": len(pats), "kpis": kpis, "weeks": per_week, "segments": list(segs.values()) + rsegs}
