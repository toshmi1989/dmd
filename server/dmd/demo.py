"""Демонстрационные данные для испытаний: структура, штат, роли, пациенты, очередь и история карт.

Всё создаётся теми же сервисами, что и в работе (цепочка 5.1: кадры предлагают — руководитель подтверждает), поэтому роли в списке входа —
настоящие назначения, а история карт — настоящие подписанные визиты. Все люди вымышленные; пациенты помечены как тестовые (песочница, ТЗ 6.5).
Загрузка добавляет отдельный регион «Sinov viloyati» и ничего чужого не трогает; повторно не загружается.
"""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from dmd.core import clock
from dmd.core.errors import Conflict, DomainError
from dmd.core.events import Actor
from dmd.modules.identity import service as identity
from dmd.modules.identity.models import Account
from dmd.modules.org import service as org
from dmd.modules.org.models import Node
from dmd.modules.forms import contract as forms_contract
from dmd.modules.patients import contract as patients_contract
from dmd.modules.patients import service as patients
from dmd.modules.registry import contract as registry
from dmd.modules.staff import service as staff
from dmd.modules.pharmacy import service as pharmacy
from dmd.modules.pharmacy.models import Batch
from dmd.modules.visits import bookings
from dmd.modules.visits import service as visits

REGION = "Sinov viloyati"
SYSTEM = Actor.system()

SURNAMES_M = ["Aliyev", "Karimov", "Yusupov", "Rahimov", "Tursunov", "Saidov", "Nazarov", "Ergashev", "Hamidov", "Ismoilov", "Qodirov", "Mirzayev", "Abdullayev", "Normatov"]
SURNAMES_F = ["Aliyeva", "Karimova", "Yusupova", "Rahimova", "Tursunova", "Saidova", "Nazarova", "Ergasheva", "Hamidova", "Ismoilova", "Qodirova", "Mirzayeva", "Abdullayeva", "Normatova"]
NAMES_M = ["Bobur", "Jasur", "Otabek", "Sardor", "Anvar", "Rustam", "Ilhom", "Nodir", "Farhod", "Dilshod", "Akmal", "Timur"]
NAMES_F = ["Dilnoza", "Malika", "Zilola", "Nargiza", "Gulnora", "Nodira", "Sevara", "Madina", "Feruza", "Shahnoza", "Kamola", "Lola"]
PATRONYM_M = ["Rustamovich", "Anvarovich", "Bahodirovich", "Ilhomovich", "Nodirovich", "Sardorovich"]
PATRONYM_F = ["Rustamovna", "Anvarovna", "Bahodirovna", "Ilhomovna", "Nodirovna", "Saidovna"]

# post → роль в системе берётся из норматива (dict.staff.norms); здесь только кто сколько человек занят в учреждении
STAFFING = {
    "clinic1a": {"head": 1, "head_nurse": 1, "family_doctor": 2, "practice_nurse": 2, "family_nurse": 2, "obgyn": 1, "pediatrician": 1, "us_doctor": 1, "fd_doctor": 1, "radiologist": 1, "registry_nurse": 1, "lab_tech": 1},
    "clinic3": {"head_nurse": 1, "family_doctor": 1, "practice_nurse": 1, "registry_nurse": 1, "lab_tech": 1},
    "branch": {"family_doctor": 1, "practice_nurse": 1},
    "clinic5": {"family_doctor": 1, "practice_nurse": 1, "registry_nurse": 1, "lab_tech": 1},
}


class _Names:
    """Вымышленные имена по кругу; ПИНФЛ — вымышленные 14 цифр."""

    def __init__(self) -> None:
        self.i = 0

    def person(self, female: bool | None = None) -> tuple[str, str]:
        self.i += 1
        f = (self.i % 2 == 0) if female is None else female
        s, n, p = (SURNAMES_F, NAMES_F, PATRONYM_F) if f else (SURNAMES_M, NAMES_M, PATRONYM_M)
        return f"{s[self.i % len(s)]} {n[(self.i * 5) % len(n)]} {p[(self.i * 3) % len(p)]}", f"7{self.i:013d}"


def _account_of(db: Session, person_id: str) -> Account:
    return db.scalars(select(Account).where(Account.person_id == person_id)).one()


def _staff_node(db: Session, names: _Names, node: Node, plan: dict[str, int], hr: Actor, head: Actor) -> list[tuple[str, Account, str]]:
    """Штат по нормативу и назначения по цепочке 5.1; возвращает [(должность, учётная запись, ФИО)]."""
    rows = [r for r in staff.proposal(db, node.id)["rows"] if r["rates"]]
    staff.save_positions(db, head, node.id, [{"post": r["post"], "rates": r["rates"]} for r in rows])
    pos = {p.post: p for p in staff.positions(db, node.id)}
    out = []
    for post, count in plan.items():
        if post not in pos or not pos[post].role_code:
            continue
        for _ in range(count):
            name, ident = names.person()
            person = staff.create_person(db, hr, full_name=name, ident=ident, specialty=pos[post].title.get("uz") or pos[post].title.get("ru"))
            req = staff.propose(db, hr, position_id=pos[post].id, person_id=person.id, start_date=date(2026, 9, 1))
            staff.approve(db, head, req.id)
            out.append((post, _account_of(db, person.id), name))
    return out


# ── Автозаполнение карточки: нормальные ответы там, где они заданы, правдоподобные значения измерений ──

def _vitals(age: int) -> dict:
    if age < 13:
        return {"sys": 100, "dia": 60, "hr": 90, "rr": 22, "temp": 36.6, "spo2": 98}
    return {"sys": 124, "dia": 78, "hr": 72, "rr": 16, "temp": 36.6, "spo2": 98}


def _body(age: int, sex: str) -> dict:
    if age < 18:
        return {"height": 75 + age * 6, "weight": 9 + age * 2.4}
    return {"height": 172, "weight": 78, "waist": 88, "hips": 100} if sex == "m" else {"height": 160, "weight": 66, "waist": 80, "hips": 99}


def _answer(field: dict, over: dict):
    if field["code"] in over:
        return over[field["code"]]
    t = field["type"]
    if t == "yesno":
        return field.get("normal", "no")
    if t == "choice":
        return field.get("normal") or field["options"][0]["code"]
    if t == "multi":
        return [field["options"][0]["code"]]
    if t == "number":
        lo, hi = field.get("min", 1), field.get("max", 100)
        return round((lo + hi) / 2) if hi - lo >= 2 else lo
    if t == "date":
        return "2026-11-01"
    return "matn"


SKIP_SCR = "__skip_scr__"        # демо: визит без опросников скрининга — у участка есть кому положен скрининг (ТЗ 7.3)


def _fill(db: Session, actor: Actor, v, role: str, over_by_form: dict) -> None:
    """Заполняет и закрывает все формы карточки этой роли, которые ей положены."""
    card = visits.card_of(db, v)
    for step in visits.compose(db, v, card):
        for item in step["forms"]:
            if item["readonly"] or step["readonly"]:
                continue
            if over_by_form.get(SKIP_SCR) and item["code"].startswith("scr."):
                visits.save_form(db, actor, v, role, item["code"], {}, refused=True)      # опросник не задан: скрининг по участку не выполнен
                continue
            fields = {f["code"]: f for f in item["form"]["fields"]}
            over, answers = over_by_form.get(item["code"], {}), dict(item["answers"])
            # ответы подбираются без записи (движок форм — чистая функция), затем одна запись с закрытием формы
            ctx, pat = visits.values(db, v), patients_contract.info(db, v.patient_id)
            for _ in range(40):
                run = forms_contract.run(item["form"], answers, pat, item.get("as_role") or role, ctx)
                if run["complete"]:
                    break
                for code in run["missing"] + run["invalid"]:
                    answers[code] = _answer(fields[code], over)
            try:
                visits.save_form(db, actor, v, role, item["code"], answers, finish=True)
                continue
            except DomainError:
                pass
            for _ in range(40):
                run = visits.save_form(db, actor, v, role, item["code"], answers)["run"]
                if run["complete"]:
                    break
                for code in run["missing"]:
                    answers[code] = _answer(fields[code], over)
            visits.save_form(db, actor, v, role, item["code"], answers, finish=True)


def _walk(db: Session, actors: dict, patient_id: str, when: datetime | None, *, purpose: str, dx: str | None, stop_at_doctor: bool = False, age: int, sex: str, overrides: dict | None = None, orders: list | None = None, rx: list | None = None):
    """Один визит: запись → медсестра → врач → подпись (или остановка у врача, или у медсестры при dx=None и stop_at_doctor=False/..)."""
    ctx = clock.override(when) if when else None
    if ctx:
        ctx.__enter__()
    try:
        v = visits.create(db, actors["reg"], "role.registry", patient_id=patient_id, purpose=purpose)
        if dx == "__nurse__":                                  # оставить в очереди медсестры
            return v
        over = {"form.nurse.vitals": _vitals(age), "form.nurse.anthropometry": _body(age, sex), "form.nurse.glucose": {"gst": "done", "glu": 5.2}, **(overrides or {})}
        _fill(db, actors["nurse"], v, "role.nurse", over)
        visits.move(db, actors["nurse"], v, "role.nurse", "doctor")
        if stop_at_doctor:
            return v
        visits.set_kind(db, v, visits.kind_out(db, v)["suggested"])
        _fill(db, actors["doctor"], v, "role.family_doctor", {SKIP_SCR: True} if (overrides or {}).get(SKIP_SCR) else {})
        h = visits.history(db, v)
        if h["required"] and not h["seen"]:
            visits.mark_history_seen(db, actors["doctor"], v)
        visits.dx_add(db, actors["doctor"], v, dx or "Z00.0")
        if rx:
            visits.set_rx(db, actors["doctor"], v, rx)
        if orders:
            visits.set_orders(db, actors["doctor"], v, [{"kind": k, "code": c} for k, c in orders])
        for it in visits.review(db, v):        # проверка карты перед подписью: демо-врач подтверждает отмеченное (docs/24)
            visits.review_confirm(db, actors["doctor"], v, "role.family_doctor", it["code"], True)
        visits.sign(db, actors["doctor"], v, "role.family_doctor", "Shifokor")
        return v
    finally:
        if ctx:
            ctx.__exit__(None, None, None)


PLANS = [("Shimoliy tuman", [("clinic1a", "clinic2", "1-son oilaviy poliklinika", {"population": 24000, "equipment": {"us": 1, "echo": 1, "ecg": 1, "xray": 1}}),
                             ("clinic3", "clinic1", "3-son oilaviy poliklinika", {"population": 8000}),
                             ("branch", "branch", "Qoʻrgʻon filiali", {"population": 2400}),
                             (None, "hospital", "Markaziy shifoxona", {})]),
         ("Janubiy tuman", [("clinic5", "clinic2", "5-son oilaviy poliklinika", {"population": 15000, "equipment": {"ecg": 1}})])]


def exists(db: Session) -> bool:
    return db.scalar(select(Node.id).where(Node.name == REGION)) is not None


def top_up(db: Session) -> dict:
    """Намуна-данные уже загружены более старой версией: дозаполнить то, что появилось позже (оборудование и сотрудники из STAFFING,
    например рентгенолог и врач ФД), не трогая остальное. Пациенты, визиты и прежние сотрудники остаются."""
    region = db.scalar(select(Node).where(Node.name == REGION, Node.parent_id.is_(None)))
    names = _Names()
    names.i = 1000 + (db.scalar(select(__import__("sqlalchemy").func.count()).select_from(staff.Person)) or 0)   # новые вымышленные ПИНФЛ не совпадут с прежними
    added: list[str] = []
    for dname, inst in PLANS:
        d = db.scalar(select(Node).where(Node.parent_id == region.id, Node.name == dname))
        if not d:
            continue
        for key, _ntype, name, params in inst:
            node = db.scalar(select(Node).where(Node.parent_id == d.id, Node.name == name))
            if not node or not key:
                continue
            eq = {**(node.params or {}).get("equipment", {}), **params.get("equipment", {})}
            if eq != (node.params or {}).get("equipment", {}):
                org.update(db, SYSTEM, node.id, params={**(node.params or {}), "equipment": eq})
            have = {p.post: p for p in staff.positions(db, node.id)}
            rows = {r["post"]: r for r in staff.proposal(db, node.id)["rows"] if r["rates"]}
            items = {post: float(p.rates) for post, p in have.items()}
            for post, r in rows.items():
                if post not in items or r["rates"] > items[post]:
                    items[post] = r["rates"]
            if items != {post: float(p.rates) for post, p in have.items()}:
                staff.save_positions(db, SYSTEM, node.id, [{"post": k, "rates": v} for k, v in items.items()])
            pos = {p.post: p for p in staff.positions(db, node.id)}
            for post, count in STAFFING[key].items():
                if post not in pos or not pos[post].role_code:
                    continue
                busy = db.scalar(select(__import__("sqlalchemy").func.count()).select_from(staff.Assignment).where(staff.Assignment.position_id == pos[post].id, staff.Assignment.status.in_(("approved", "end_proposed")))) or 0
                for _ in range(count - busy):
                    pname, ident = names.person()
                    person = staff.create_person(db, SYSTEM, full_name=pname, ident=ident, specialty=pos[post].title.get("uz") or pos[post].title.get("ru"))
                    req = staff.propose(db, SYSTEM, position_id=pos[post].id, person_id=person.id, start_date=date(2026, 9, 1))
                    staff.approve(db, SYSTEM, req.id)
                    added.append(f"{name}: {pos[post].title.get('uz') or post} — {pname}")
    return {"region": REGION, "topped_up": added}


def load(db: Session) -> dict:
    if db.scalar(select(Node.id).where(Node.name == REGION)):
        raise Conflict("demo.exists", f"Намуна-данные уже загружены: регион «{REGION}» есть в структуре.")
    names = _Names()
    region = org.create(db, SYSTEM, parent_id=None, type="region", name=REGION)
    summary = {"region": REGION, "districts": [], "roles": 0, "patients": 0, "visits_open": 0, "visits_signed": 0, "bookings": 0}
    clinics: dict[str, Node] = {}
    places: dict[str, Node] = {}      # больница и район, где работают центральная лаборатория и курьер
    accounts: dict[str, dict] = {}
    plans = PLANS
    for dname, inst in plans:
        d = org.create(db, SYSTEM, parent_id=region.id, type="district", name=dname)
        if dname == "Shimoliy tuman":
            places["district"] = d
        officials = {}
        for kind, post, title, role in (("head", "dept_head", {"ru": "Начальник отдела здравоохранения", "uz": "Sogʻliqni saqlash boʻlimi boshligʻi"}, "role.dept_head"),
                                        ("hr", "hr_officer", {"ru": "Специалист службы управления персоналом", "uz": "Kadrlar xizmati mutaxassisi"}, "role.hr")):
            name, ident = names.person(female=(kind == "hr"))
            person = staff.create_person(db, SYSTEM, full_name=name, ident=ident)
            staff.appoint_direct(db, SYSTEM, node_id=d.id, post=post, title=title, role_code=role, person_id=person.id, start_date=date(2026, 9, 1))
            officials[kind] = Actor(_account_of(db, person.id).id, None)
        summary["districts"].append(dname)
        for key, ntype, name, params in inst:
            node = org.create(db, SYSTEM, parent_id=d.id, type=ntype, name=name, params=params)
            if ntype == "hospital" and dname == "Shimoliy tuman":
                places["hospital"] = node
            if key:
                clinics[key] = node
                accounts[key] = {}
                for post, acc, person_name in _staff_node(db, names, node, STAFFING[key], officials["hr"], officials["head"]):
                    accounts[key].setdefault(post, (acc, person_name))
    # Служебные роли: методист и аудитор — на всю платформу; администратор учреждения — в 1-й поликлинике.
    for role, node, label in (("role.methodist", None, "Metodist"), ("role.auditor", None, "Auditor"), ("role.inst_admin", clinics["clinic1a"].id, "Muassasa administratori"),
                              ("role.pharmacist", clinics["clinic1a"].id, "Dorixonachi"), ("role.lab", places["hospital"].id, "Markaziy laborant"), ("role.lab_head", places["hospital"].id, "Laboratoriya mudiri"), ("role.specialist", places["hospital"].id, "Markaziy maslahatchi"), ("role.hospital_doctor", places["hospital"].id, "Statsionar shifokori"), ("role.day_hospital_doctor", places["hospital"].id, "Kunduzgi statsionar shifokori"), ("role.courier", places["district"].id, "Kuryer")):
        name, _ = names.person()
        acc = identity.ensure_account(db, person_id=None, display_name=f"{name} ({label})", login_hint=name)
        identity.grant(db, SYSTEM, acc, role, node, "service", None)
    summary["roles"] = db.scalar(select(__import__("sqlalchemy").func.count()).select_from(__import__("dmd.modules.identity.models", fromlist=["Grant"]).Grant).where(__import__("dmd.modules.identity.models", fromlist=["Grant"]).Grant.active.is_(True)))

    # Пациенты (тестовые) и визиты — в 1-й поликлинике и в 3-й.
    c1, c3 = clinics["clinic1a"], clinics["clinic3"]
    people = [  # (имя, пол, рождение, беременна, хронические, аллергии, поликлиника)
        ("Karimova Dilnoza Rustamovna", "f", date(1968, 5, 10), False, ["I10"], ["Penitsillin"], c1),
        ("Yusupov Bahodir Anvarovich", "m", date(1981, 3, 2), False, [], [], c1),
        ("Nazarova Gulnora Saidovna", "f", date(1981, 11, 20), False, [], [], c1),
        ("Rahimov Sardor Ilhomovich", "m", date(1964, 8, 15), False, ["I10", "E11.9"], [], c1),
        ("Tosheva Malika Olimovna", "f", date(2019, 6, 1), False, [], [], c1),
        ("Ergashev Jasur Nodirovich", "m", date(2023, 5, 10), False, [], [], c1),
        ("Hamidova Zilola Bahodirovna", "f", date(1998, 2, 14), True, [], [], c1),
        ("Mirzayev Otabek Farhodovich", "m", date(1987, 12, 30), False, [], [], c1),
        ("Abdullayeva Sevara Anvarovna", "f", date(1955, 9, 9), False, ["I10"], [], c1),
        ("Normatov Timur Dilshodovich", "m", date(2008, 4, 4), False, [], [], c1),
        ("Qodirova Kamola Ilhomovna", "f", date(1975, 7, 21), False, [], [], c3),
        ("Saidov Akmal Rustamovich", "m", date(1990, 10, 3), False, [], [], c3),
        ("Aliyeva Feruza Nodirovna", "f", date(2016, 1, 25), False, [], [], c3),
        ("Tursunov Nodir Sardorovich", "m", date(1958, 6, 18), False, ["I10"], [], c3),
    ]
    made = []
    for i, (name, sex, born, preg, chronic, allergies, clinic) in enumerate(people, 1):
        p = patients.create(db, SYSTEM, full_name=name, sex=sex, birth_date=born, node_id=clinic.id, pinfl=f"9{i:013d}", allergies=allergies, chronic=chronic, pregnant=preg, sandbox=True)
        made.append((p, born, sex, clinic, chronic))
    summary["patients"] = len(made)

    def actors(key: str) -> dict:
        a = accounts[key]
        return {"reg": Actor(a["registry_nurse"][0].id, None), "nurse": Actor(a["practice_nurse"][0].id, None), "doctor": Actor(a["family_doctor"][0].id, None)}

    A1, A3 = actors("clinic1a"), actors("clinic3")
    age_on = lambda born: (date(2026, 11, 30) - born).days // 365
    pat = {p.full_name.split()[0]: (p, born, sex, c, chronic) for p, born, sex, c, chronic in made}
    # История карт: у Karimova — шесть подписанных визитов (три последних целиком, три прежних — сгруппированы), у Rahimov — два, у Abdullayeva — один.
    history = [("Karimova", "2026-05-12", "I10"), ("Karimova", "2026-06-10", "I10"), ("Karimova", "2026-07-14", "J06.9"), ("Karimova", "2026-08-11", "I10"),
               ("Karimova", "2026-09-15", "I10"), ("Karimova", "2026-10-13", "I10"), ("Rahimov", "2026-03-17", "E11.9"), ("Rahimov", "2026-09-22", "I10"), ("Abdullayeva", "2026-10-06", "I10")]
    for key, day, dx in history:
        p, born, sex, c, chronic = pat[key]
        when = datetime(*map(int, day.split("-")), 10, 0, tzinfo=timezone.utc)
        _walk(db, A1, p.id, when, purpose="Navbatdagi koʻrik", dx=dx, age=age_on(born), sex=sex,
              orders=[("lab", "oak"), ("lab", "lip"), ("lab", "creat"), ("fd", "ecg"), ("referral", "endo")] if key == "Abdullayeva"
              else [("lab", "lc_psa")] if (key, day) == ("Rahimov", "2026-09-22") else None,
              rx=[{"code": "enal", "dose": "10 mg", "freq": 2, "days": 30}, {"code": "amlo", "dose": "5 mg", "freq": 1, "days": 30}] if key == "Abdullayeva" else None)       # ПСА делается в центральной лаборатории: пункт сбора → курьер → больница       # анализы ждут лабораторию
        summary["visits_signed"] += 1
    # Очередь на сегодня: двое у врача (с историей — Karimova и Rahimov), трое у медсестры в 1-й поликлинике, двое у медсестры в 3-й.
    for key in ("Karimova", "Rahimov"):
        p, born, sex, c, chronic = pat[key]
        _walk(db, A1, p.id, None, purpose="Bosh ogʻrigʻi, bosh aylanishi" if key == "Karimova" else "Qand diabeti boʻyicha nazorat", dx=None, stop_at_doctor=True, age=age_on(born), sex=sex)
        summary["visits_open"] += 1
    for key, A in (("Yusupov", A1), ("Nazarova", A1), ("Tosheva", A1), ("Qodirova", A3), ("Saidov", A3)):
        p, born, sex, c, chronic = pat[key]
        _walk(db, A, p.id, None, purpose="Profilaktik koʻrik", dx="__nurse__", age=age_on(born), sex=sex)
        summary["visits_open"] += 1
    # Аптека 1-й поликлиники: остатки по партиям (часть ниже минимума, одна партия просрочена, одна скоро истекает) — для испытаний отпуска, списания, заявок.
    today = bookings.today()
    for code, it in {i["code"]: i for i in __import__("dmd.modules.registry.contract", fromlist=["published"]).published(db, "dict.pharmacy.catalog")["items"]}.items():
        qty = {"empa": 3, "osel": 2}.get(code, max(it["min_packs"] * 3, 20))
        pharmacy.receive(db, SYSTEM, c1.id, code, qty, today + timedelta(days=45 if code == "ator" else 500), f"D{code[:4].upper()}1")
    db.add(Batch(id=__import__("dmd.core.db", fromlist=["new_id"]).new_id(), node_id=c1.id, drug="alc", batch="OLD-ALC", qty=12, expiry=today - timedelta(days=20), received_at=clock.now()))
    # Онлайн-записи на сегодня (пациент записался сам): регистратура их видит, принимает медсестра. Берутся ближайшие свободные времена; если день кончился — записей нет.
    free = [x["time"] for x in bookings.slots(db, c1.id, bookings.today()) if x["free"]]
    for (key, app), when in zip((("Mirzayev", {"problem": "Uchinchi kundan beri tomogʻim ogʻriyapti, harorat 38", "complaints": ["throat", "fever"], "duration": "d3", "height": 176, "weight": 82,
                                                 "sys": 128, "dia": 82, "meds": "paratsetamol", "smoke": "never", "flags": {"chest": "no", "dysp": "no"}}),
                                  ("Normatov", {"problem": "Ikki kundan beri yoʻtal", "complaints": ["cough"], "duration": "d3", "flags": {"dysp": "yes"}})), free[1::2]):
        bookings.create(db, A1["reg"], patient_id=pat[key][0].id, day=bookings.today(), time=when, source="online", application=app)
        summary["bookings"] += 1
    return summary



# ── Участки: контингент семейного врача и семейной медсестры (приказ № 175, прил. 1, 2, 6, 8) ──
# Каждой паре «врач + семейная медсестра» 1-й поликлиники — свой участок из ~20 вымышленных жителей разного возраста и состояния:
# младенцы с патронажем, беременные (вовремя и поздно взятые на учёт), Д-учёт с просроченным осмотром, хронические без учёта,
# давно не приходившие взрослые, отказ от прививки и медотвод. У каждого — подписанные визиты в прошлом (история амбулаторной карты).

PANEL_PINFL = "6"
# (пол, возраст: годы или («d»|«m», дни|месяцы), хронические, группа риска, давность визитов в днях, диагноз визитов, сценарий)
PANEL = [
    ("f", ("d", 10), [], None, [7], "Z00.0", {"infant": True}),
    ("m", ("m", 2), [], None, [32], "Z00.0", {"infant": True}),
    ("f", ("m", 7), [], None, [120], "Z00.0", {"infant": True, "miss_last": True, "vac_gap": ("Penta-3", "OPV-3", "IPV-1", "Rota-3")}),
    ("m", 2, [], None, [400, 60], "Z00.0", {"refused": "mmr"}),
    ("f", 4, [], None, [240], "J06.9", {"exempt": "flu"}),
    ("m", 7, ["J45.9"], None, [300, 90], "J45.9", {"disp": ["fd28"], "scr_gap": True}),
    ("f", 12, [], None, [150], "Z00.0", {}),
    ("m", 16, [], None, [430], "J06.9", {"vac_gap": ("ADS-M-6",)}),
    ("f", 26, [], None, [5], "Z00.0", {"preg": {"weeks": 9, "ago": 4, "risk": "low", "factors": []}}),
    ("f", 31, [], None, [40, 10], "D50.9", {"preg": {"weeks": 16, "ago": 42, "risk": "medium", "factors": ["anemia"]}, "scr_gap": True}),
    ("f", 38, ["I10"], 3, [170, 60, 14], "I10", {"preg": {"weeks": 10, "ago": 189, "risk": "high", "factors": ["age_35", "hypertension"]}, "disp": ["fd1"]}),
    ("m", 34, [], 1, [120], "Z00.0", {}),
    ("f", 45, [], 2, [70], "Z00.0", {"scr_gap": True}),
    ("m", 52, ["I10"], 3, [240, 60], "I10", {"disp": ["fd1"]}),
    ("f", 58, ["E11.9", "I10"], 3, [330, 150], "E11.9", {"disp": ["fd8", "fd1"], "overdue": True, "scr_gap": True}),
    ("m", 61, ["I25.9"], 4, [430], "I25.9", {"disp": ["fd2"]}),
    ("f", 67, ["I10"], 3, [35], "I10", {}),
    ("m", 72, ["J44.9"], 3, [200, 45], "J44.9", {"disp": ["fd26"]}),
    ("f", 41, ["K29.5"], 2, [100], "K29.5", {}),
    ("f", 29, [], None, [180], "Z00.0", {}),
]


def _holders(db: Session, node_id: str, role: str) -> list[str]:
    from dmd.modules.identity.models import Grant
    return list(db.scalars(select(Grant.account_id).where(Grant.role_code == role, Grant.node_id == node_id, Grant.active.is_(True)).order_by(Grant.created_at, Grant.account_id)))


def _team(db: Session, node_id: str) -> list[dict]:
    """Бригады учреждения: i-й семейный врач + i-я семейная медсестра + i-я медсестра приёма (если есть) + регистратура."""
    docs, pats, nurses, regs = (_holders(db, node_id, r) for r in ("role.family_doctor", "role.patronage_nurse", "role.nurse", "role.registry"))
    if not docs or not regs or not nurses:
        return []
    return [{"doctor": d, "pnurse": pats[i] if i < len(pats) else None, "actors": {"reg": Actor(regs[0], None), "nurse": Actor(nurses[i % len(nurses)], None), "doctor": Actor(d, None)}}
            for i, d in enumerate(docs)]


def _at(day: date, hour: int = 10) -> datetime:
    return datetime(day.year, day.month, day.day, hour, 0, tzinfo=timezone.utc)


def _history(db: Session, actors: dict, p, days_ago: list[int], dx: str, today: date, skip_scr: bool = False) -> int:
    """Подписанные визиты в прошлом — заполненная амбулаторная карта (все формы медсестры и врача, диагноз, подпись)."""
    from dmd.modules.visits.models import Visit
    n = 0
    age = lambda d: (d - p.birth_date).days // 365
    # сегодняшний открытый визит (пациент в очереди) не мешает дописать прошлое: на время записи истории он «прикрыт» и сразу возвращается
    open_now = list(db.scalars(select(Visit).where(Visit.patient_id == p.id, Visit.closed_at.is_(None))))
    for v in open_now:
        v.closed_at = clock.now()
    db.flush()
    try:
        for k, ago in enumerate(sorted(days_ago, reverse=True)):
            day = today - timedelta(days=ago)
            if day < p.birth_date + timedelta(days=3):
                continue
            _walk(db, actors, p.id, _at(day, 9 + k % 6), purpose="Navbatdagi koʻrik" if dx == "Z00.0" else "Shikoyat bilan murojaat", dx=dx, age=age(day), sex=p.sex, overrides={SKIP_SCR: True} if skip_scr else None)
            n += 1
    finally:
        for v in open_now:
            v.closed_at = None
        db.flush()
    return n


def _close(e, by: str, when: date, state: str = "done", risk: str | None = "none", reason: str | None = None) -> None:
    """Отметить прошедший контакт так, как его отметили бы в срок (без побочных новых контактов — это история)."""
    e.state, e.done_by, e.done_at = state, by, _at(when, 11)
    e.risk = risk if state == "done" and e.kind == "patronage" else None
    e.record = {"notes": "Tashrif oʻtkazildi" if state == "done" else "", **({"reason": reason} if reason else {})}


def districts(db: Session) -> dict:
    """Участки 1-й поликлиники заполняются жителями (один раз); прежние намуна-пациенты прикрепляются к врачам и получают историю визитов."""
    from dmd.modules.care import service as care
    from dmd.modules.care.models import CareEvent, Vaccination
    from dmd.modules.visits.models import Visit
    region = db.scalar(select(Node).where(Node.name == REGION, Node.parent_id.is_(None)))
    if not region:
        return {}
    today = clock.now().date()
    nodes = [n for n in db.scalars(select(Node).where(Node.type.in_(("clinic1", "clinic2", "branch")))) if region.id in org.ancestors(db, n.id)]
    out = {"panel_patients": 0, "visits_signed": 0, "attached": 0, "vaccinations": 0}
    signed = lambda pid: db.scalar(select(Visit.id).where(Visit.patient_id == pid, Visit.document_id.is_not(None)).limit(1)) is not None

    # 1. Прежние намуна-пациенты (ПИНФЛ «9…»): к первой бригаде своего учреждения; у кого нет подписанных визитов — один-два визита в прошлом.
    for p in db.scalars(select(patients.Patient).where(patients.Patient.pinfl.like("9%"), patients.Patient.sandbox.is_(True), patients.Patient.node_id.in_([n.id for n in nodes])).order_by(patients.Patient.pinfl)):
        team = _team(db, p.node_id)
        if not team:
            continue
        if not p.doctor_id:
            p.doctor_id, p.nurse_id = team[0]["doctor"], team[0]["pnurse"]
            out["attached"] += 1
        a = (today - p.birth_date).days // 365
        if p.risk_group is None and a >= 18:
            p.risk_group = 3 if p.chronic else (2 if a >= 40 else 1)
        if a < 18 and not db.scalar(select(Vaccination.id).where(Vaccination.patient_id == p.id).limit(1)):
            out["vaccinations"] += _vaccine_history(db, p, team[0]["pnurse"] or team[0]["doctor"], today)
        if not signed(p.id):
            dx = (p.chronic or ["Z00.0"])[0]
            out["visits_signed"] += _history(db, team[0]["actors"], p, [200, 45] if p.chronic else [150], dx, today)
        for c in p.chronic or []:
            code = {"I10": "fd1", "E11.9": "fd8"}.get(c)
            # Karimova и Rahimov — на учёте; остальные с I10 остаются «без Д-учёта» для проверки сегмента
            if code and p.pinfl in ("90000000000001", "90000000000004") and not db.scalar(select(care.Dispensary.id).where(care.Dispensary.patient_id == p.id, care.Dispensary.nosology == code)):
                with clock.override(_at(today - timedelta(days=300))):
                    care.enrol(db, Actor(p.doctor_id, None), p.id, code, f"{c}: tashxis tasdiqlangan, shifokor qarori", None)
                _close_past(db, p.id, p.doctor_id, today, care, CareEvent)

    # 2. Жители участков (ПИНФЛ «6…») — один раз.
    # ПИНФЛ на «6» бывает и у настоящих людей (первая цифра — век и пол): признак засева — песочница и узлы намуна-региона
    if db.scalar(select(patients.Patient.id).where(patients.Patient.pinfl.like(f"{PANEL_PINFL}%"), patients.Patient.sandbox.is_(True), patients.Patient.node_id.in_([n.id for n in nodes])).limit(1)):
        db.flush()
        return out
    names = _Names()
    for ci, node in enumerate(sorted(nodes, key=lambda n: n.name)):
        for ti, team in enumerate(_team(db, node.id)):
            rows = PANEL if node.name == "1-son oilaviy poliklinika" else PANEL[::4]       # в остальных учреждениях — небольшой участок
            for j, (sex, age, chronic, rg, days_ago, dx, sc) in enumerate(rows):
                names.i = 300 + ci * 97 + ti * 31 + j * 2 + (1 if sex == "f" else 0)
                full, _ = names.person(female=(sex == "f"))
                if isinstance(age, tuple):
                    born = today - timedelta(days=age[1]) if age[0] == "d" else care.add_months(today, -age[1]) - timedelta(days=4 + j)
                else:
                    born = date(today.year - age, 1 + (j * 5 + ti) % 12, 1 + (j * 7 + ci) % 27)
                    if born > care.add_months(today, -12 * age):
                        born = date(born.year - 1, born.month, born.day)
                preg = "preg" in sc
                p = patients.create(db, SYSTEM, full_name=full, sex=sex, birth_date=born, node_id=node.id, pinfl=f"{PANEL_PINFL}{ci:03d}{ti:02d}{j:08d}",
                                    allergies=["Penitsillin"] if j % 7 == 3 else [], chronic=chronic, pregnant=preg, sandbox=True,
                                    phone="" if j % 3 == 2 else f"+99890{ci:02d}{ti:01d}{j:04d}")      # у каждого третьего телефона нет — канал «на дому» (ТЗ 7.3)
                if j % 4 == 1:          # у каждого четвёртого — кабинет пациента: канал «приложение»
                    from dmd.modules.cabinet import contract as cabinet
                    cabinet.open_demo(db, patient_id=p.id, full_name=p.full_name, node_id=p.node_id, pinfl=p.pinfl, birth_date=p.birth_date, phone=p.phone)
                p.doctor_id, p.nurse_id, p.risk_group = team["doctor"], team["pnurse"], rg if (today - born).days >= 18 * 365 else None
                out["panel_patients"] += 1
                doc, by = Actor(team["doctor"], None), team["pnurse"] or team["doctor"]
                # беременность: взята на учёт ago дней назад на сроке weeks
                if preg:
                    g = sc["preg"]
                    with clock.override(_at(today - timedelta(days=g["ago"]))):
                        care.register_pregnancy(db, doc, p.id, edd=None, weeks=g["weeks"], risk=g["risk"], factors=g["factors"])
                # История приёмов — до взятия на учёт в коде (по времени она позже): подписанный хронический приём закрывает
                # плановый Д-осмотр, и у «overdue» не осталось бы пропущенного. Какие осмотры прошли — решает _close_past ниже.
                out["visits_signed"] += _history(db, team["actors"], p, days_ago, dx, today, skip_scr=sc.get("scr_gap", False))
                # Д-учёт: взят год назад (или раньше первого визита); прошедшие осмотры проведены, у «overdue» — последний пропущен
                for code in sc.get("disp", []):
                    start = today - timedelta(days=max(days_ago) + 10)
                    with clock.override(_at(start)):
                        care.enrol(db, doc, p.id, code, f"{(chronic or [dx])[0]}: tashxis tasdiqlangan, shifokor qarori", start)
                _close_past(db, p.id, by, today, care, CareEvent, keep_last=sc.get("overdue", False))
                # младенец: универсальный патронаж с рождения; прошедшие визиты проведены, у «miss_last» последний не состоялся
                if sc.get("infant"):
                    with clock.override(_at(born)):
                        care.child_schedule(db, p.id, node.id, born)
                    past = list(db.scalars(select(CareEvent).where(CareEvent.patient_id == p.id, CareEvent.kind == "patronage", CareEvent.state == "planned", CareEvent.due_date < today).order_by(CareEvent.due_date)))
                    for k, e in enumerate(past):
                        if sc.get("miss_last") and k == len(past) - 1:
                            _close(e, by, e.due_date + timedelta(days=2), "missed", None, "unreachable")
                        else:
                            _close(e, by, e.due_date, risk="medium" if k == 1 and j == 1 else "none")
                if "refused" in sc:
                    with clock.override(_at(today - timedelta(days=60))):
                        care.vaccinate(db, Actor(by, None), p.id, vaccine=sc["refused"], state="refused", dose_no=1, given_on=None, series="", expiry=None, site="", route="",
                                       reaction="", reason="Ota-ona yozma ravishda rad etdi", review_on=None, consent=False)
                if "exempt" in sc:
                    with clock.override(_at(today - timedelta(days=20))):
                        care.vaccinate(db, doc, p.id, vaccine=sc["exempt"], state="exempt", dose_no=1, given_on=None, series="", expiry=None, site="", route="",
                                       reaction="", reason="Oʻtkir respirator kasallik", review_on=today + timedelta(days=6), consent=False)
                if (today - born).days < 18 * 365:
                    out["vaccinations"] += _vaccine_history(db, p, by, today, sc.get("vac_gap", ()))
    db.flush()
    return out


def _vaccine_history(db: Session, p, by: str | None, today: date, gaps: tuple = ()) -> int:
    """Прививки, сделанные в срок по календарю (черновик dict.vaccines), — кроме намеренно пропущенных доз gaps (для сегмента «срок прошёл»)."""
    from dmd.core.db import new_id
    from dmd.modules.care import service as care
    from dmd.modules.care.models import Vaccination
    cal = care.vaccine_calendar(db)
    have = list(db.scalars(select(Vaccination).where(Vaccination.patient_id == p.id)))
    n = 0
    for x in care.vaccine_plan({"birth_date": p.birth_date, "sex": p.sex}, have, cal, today):
        if x["state"] != "overdue" or x["label"] in gaps:
            continue
        given = min(date.fromisoformat(x["due"]) + timedelta(days=3), today)
        db.add(Vaccination(id=new_id(), patient_id=p.id, node_id=p.node_id, vaccine=x["vaccine"], dose_no=x["dose_no"], state="done", given_on=given,
                           series=f"D{x['vaccine'].upper()}{given:%y%m}", expiry=given + timedelta(days=300), site="", route="", reaction="", reason="", review_on=None,
                           consent=True, performer=by, created_at=_at(given)))
        n += 1
    db.flush()
    return n


def _close_past(db: Session, pid: str, by: str, today: date, care, CareEvent, keep_last: bool = False) -> None:
    past = list(db.scalars(select(CareEvent).where(CareEvent.patient_id == pid, CareEvent.kind == "dispensary", CareEvent.state == "planned", CareEvent.due_date < today).order_by(CareEvent.due_date)))
    for k, e in enumerate(past):
        if keep_last and k == len(past) - 1:
            continue                    # срок прошёл, осмотра не было — «Д-осмотр просрочен»
        _close(e, by, e.due_date, risk=None)


# ── Демо-очередь «передвижение карт»: в регистратуре каждого учреждения ждут вымышленные пациенты ──
# Их ПИНФЛ начинается с «8» (у намуна-исследований диагноста — тоже): «Сбросить» удаляет всё, что с ними случилось, и ставит очередь заново.

DEMO_PINFL = "8"
QUEUE = [  # (пол, возраст, беременна, хронические, аллергии, с чем пришёл, срочно)
    ("f", 58, False, ["I10"], ["Penitsillin"], "Bosh ogʻrigʻi, bosim koʻtarildi", False),
    ("m", 6, False, [], [], "Yoʻtal va isitma 3 kundan beri", False),
    ("f", 26, True, [], [], "Homiladorlik boʻyicha roʻyxatga olish", False),
    ("m", 47, False, ["E11.9"], [], "Qand diabeti boʻyicha nazorat, tahlillar", False),
    ("m", 63, False, ["I10"], [], "Koʻkrakda ogʻriq va hansirash", True),
]


def _registry_nodes(db: Session) -> list[Node]:
    from dmd.modules.identity.models import Grant
    ids = set(db.scalars(select(Grant.node_id).where(Grant.role_code == "role.registry", Grant.active.is_(True), Grant.node_id.is_not(None))))
    return sorted((n for n in (db.get(Node, i) for i in ids) if n), key=lambda n: n.name)


def seed_queue(db: Session) -> dict:
    """В каждое учреждение с регистратурой — пять пациентов на сегодня (запись через регистратуру): регистратура направляет к медсестре,
    дальше карта идёт по ролям как в работе. Время — по сетке записи, даже если оно уже прошло: направить можно весь день.
    Пациент заводится один раз: прикрепляется к первой бригаде учреждения и получает историю — подписанный визит в прошлом
    (у хронических — два); после «Сбросить» он снова ждёт в регистратуре, история остаётся."""
    from dmd.core.db import new_id
    from dmd.modules.visits.models import Booking, Visit
    today = bookings.today()
    times = bookings.grid(db)
    names = _Names()
    made = queued = 0
    for k, node in enumerate(_registry_nodes(db)):
        team = _team(db, node.id)
        for j, (sex, age, preg, chronic, allergies, problem, urgent) in enumerate(QUEUE):
            names.i = k * 7 + j + (1 if sex == "f" else 0)
            full, _ = names.person(female=(sex == "f"))
            pinfl = f"{DEMO_PINFL}0{k:08d}{j:04d}"
            p = db.scalar(select(patients.Patient).where(patients.Patient.pinfl == pinfl))
            if not p:
                p = patients.create(db, SYSTEM, full_name=full, sex=sex, birth_date=date(today.year - age, 1 + (k + j) % 12, 1 + (k * 3 + j) % 27), node_id=node.id, pinfl=pinfl,
                                    allergies=allergies, chronic=chronic, pregnant=preg, sandbox=True)
                made += 1
            if team and not p.doctor_id:          # и новые, и заведённые прежней версией (без истории и участка)
                p.doctor_id, p.nurse_id = team[0]["doctor"], team[0]["pnurse"]
                p.risk_group = (3 if chronic else 2 if age >= 40 else 1) if age >= 18 else None
                if age < 18:
                    _vaccine_history(db, p, team[0]["pnurse"] or team[0]["doctor"], today)
                if not db.scalar(select(Visit.id).where(Visit.patient_id == p.id, Visit.document_id.is_not(None)).limit(1)):
                    _history(db, team[0]["actors"], p, [210, 75] if chronic else [120], chronic[0] if chronic else "Z00.0" if age < 18 or preg else "J06.9", today)
            if db.scalar(select(Booking.id).where(Booking.patient_id == p.id, Booking.day == today, Booking.state == "waiting")):
                continue
            db.add(Booking(id=new_id(), patient_id=p.id, node_id=node.id, day=today, time=times[min(j * 2, len(times) - 1)], source="registry", state="waiting",
                           application={"problem": problem}, urgent=urgent, created_at=clock.now(), created_by=None))
            queued += 1
    db.flush()
    return {"clinics": len(_registry_nodes(db)), "patients": made, "queued": queued}


def reset_queue(db: Session) -> dict:
    """Сбросить все демо-передвижения (только песочница, ПИНФЛ на «8»): у пациентов очереди удаляется всё незавершённое — открытые визиты
    с их формами, назначениями, направлениями и рецептами, записи; подписанные карты остаются в истории (их не изменить — ТЗ, принцип 4).
    Намуна-исследования диагноста (ПИНФЛ «89…») удаляются целиком. Затем очередь в регистратуру ставится заново."""
    from sqlalchemy import delete, or_

    from dmd.core.db import Base
    tables = {t.fullname: t for t in Base.metadata.sorted_tables}
    visit, order, signed = tables["visits.visit"], tables["orders.order"], tables["documents.signed"]
    demo = select(patients.Patient.id).where(patients.Patient.pinfl.like(f"{DEMO_PINFL}%"), patients.Patient.sandbox.is_(True))
    pids = list(db.scalars(demo))
    fd = list(db.scalars(demo.where(patients.Patient.pinfl.like(f"{DEMO_PINFL}9%"))))       # намуна-исследования диагноста: пациент только ради них
    removed = 0
    if pids:
        vids = list(db.scalars(select(visit.c.id).where(visit.c.patient_id.in_(pids), or_(visit.c.document_id.is_(None), visit.c.patient_id.in_(fd)))))
        oids = list(db.scalars(select(order.c.id).where(order.c.patient_id.in_(pids), or_(order.c.visit_id.in_(vids), order.c.patient_id.in_(fd)))))
        # направления и сопровождение (беременность, Д-учёт, патронаж, прививки) у пациентов очереди при посеве не создаются — всё это демо-действия
        rids = list(db.scalars(select(tables["network.referral"].c.id).where(tables["network.referral"].c.patient_id.in_(pids)))) if "network.referral" in tables else []
        removed = len(vids)
        keep = set(db.scalars(select(signed.c.patient_id).where(signed.c.patient_id.in_(fd))))
        for t in reversed(Base.metadata.sorted_tables):
            if t is signed:      # подписанный документ неизменяем (триггер в базе)
                continue
            for col, ids in (("order_id", oids), ("referral_id", rids), ("visit_id", vids)):
                if col in t.c and ids:
                    db.execute(delete(t).where(t.c[col].in_(ids)))
            if t.fullname == "visits.booking" or (t.schema == "care" and "patient_id" in t.c):
                db.execute(delete(t).where(t.c.patient_id.in_(pids)))
            elif "patient_id" in t.c and fd and t.fullname != "patients.patient":
                db.execute(delete(t).where(t.c.patient_id.in_(fd)))
        for t, col, ids in ((order, "id", oids), (visit, "id", vids)):
            if ids:
                db.execute(delete(t).where(t.c[col].in_(ids)))
        if "network.referral" in tables and rids:
            db.execute(delete(tables["network.referral"]).where(tables["network.referral"].c.id.in_(rids)))
        db.execute(delete(patients.Patient).where(patients.Patient.id.in_([i for i in fd if i not in keep])))
        if keep:
            db.execute(patients.Patient.__table__.update().where(patients.Patient.id.in_(keep)).values(pinfl=None))
        db.flush()
    return {"removed": removed, **seed_queue(db)}


def waiting(db: Session) -> dict[str, int]:
    """Сколько пациентов ждёт каждую роль (по назначениям): для мигающих карточек на экране выбора роли."""
    from dmd.modules.identity.models import Grant
    from dmd.modules.orders import service as orders
    from dmd.modules.visits.models import Booking
    card_roles = visits.CARD_ROLES(db)
    cab = {"role.fd_doctor": "fd", "role.us_doctor": "us", "role.radiologist": "xray"}
    today = bookings.today()
    cache: dict[tuple[str, str], int] = {}
    out: dict[str, int] = {}
    for g in db.scalars(select(Grant).where(Grant.active.is_(True), Grant.node_id.is_not(None))):
        key = (g.role_code, g.node_id)
        if key not in cache:
            n = 0
            if g.role_code == "role.registry":
                n = db.scalar(select(__import__("sqlalchemy").func.count()).select_from(Booking).where(Booking.node_id == g.node_id, Booking.day == today, Booking.state == "waiting", Booking.source == "registry")) or 0
            elif g.role_code in card_roles:
                # визиты на этапе этой роли; онлайн-запись (stage «booked») принимает медсестра — у врача её не считаем, чтобы не мигали двое
                n = sum(1 for x in visits.queue(db, [g.node_id], [g.role_code]) if "stage" in x and not x.get("can_take") and (x["stage"] != "booked" or g.role_code == "role.nurse"))
            elif g.role_code in cab:
                n = len(orders.fd_worklist(db, [g.node_id], "fd", {cab[g.role_code]: None}))
            elif g.role_code == "role.lab":
                n = len([o for o in orders.worklist(db, [g.node_id]) if o["state"] in ("ordered", "collected", "received")])
            elif g.role_code == "role.lab_head":
                n = len([o for o in orders.worklist(db, [g.node_id]) if o["state"] == "resulted"])
            cache[key] = n
        if cache[key]:
            out[g.id] = cache[key]
    return out
