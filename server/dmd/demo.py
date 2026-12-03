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
from dmd.core.errors import Conflict
from dmd.core.events import Actor
from dmd.modules.identity import service as identity
from dmd.modules.identity.models import Account
from dmd.modules.org import service as org
from dmd.modules.org.models import Node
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


def _fill(db: Session, actor: Actor, v, role: str, over_by_form: dict) -> None:
    """Заполняет и закрывает все формы карточки этой роли, которые ей положены."""
    card = visits.card_of(db, v)
    for step in visits.compose(db, v, card):
        for item in step["forms"]:
            if item["readonly"] or step["readonly"]:
                continue
            fields = {f["code"]: f for f in item["form"]["fields"]}
            over, answers = over_by_form.get(item["code"], {}), dict(item["answers"])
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
        _fill(db, actors["doctor"], v, "role.family_doctor", {})
        h = visits.history(db, v)
        if h["required"] and not h["seen"]:
            visits.mark_history_seen(db, actors["doctor"], v)
        visits.dx_add(db, actors["doctor"], v, dx or "Z00.0")
        if rx:
            visits.set_rx(db, actors["doctor"], v, rx)
        if orders:
            visits.set_orders(db, actors["doctor"], v, [{"kind": k, "code": c} for k, c in orders])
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
    дальше карта идёт по ролям как в работе. Время — по сетке записи, даже если оно уже прошло: направить можно весь день."""
    from dmd.core.db import new_id
    from dmd.modules.visits.models import Booking
    today = bookings.today()
    times = bookings.grid(db)
    names = _Names()
    made = 0
    for k, node in enumerate(_registry_nodes(db)):
        for j, (sex, age, preg, chronic, allergies, problem, urgent) in enumerate(QUEUE):
            names.i = k * 7 + j + (1 if sex == "f" else 0)
            full, _ = names.person(female=(sex == "f"))
            pinfl = f"{DEMO_PINFL}0{k:08d}{j:04d}"
            if db.scalar(select(patients.Patient.id).where(patients.Patient.pinfl == pinfl)):
                continue
            p = patients.create(db, SYSTEM, full_name=full, sex=sex, birth_date=date(today.year - age, 1 + (k + j) % 12, 1 + (k * 3 + j) % 27), node_id=node.id, pinfl=pinfl,
                                allergies=allergies, chronic=chronic, pregnant=preg, sandbox=True)
            db.add(Booking(id=new_id(), patient_id=p.id, node_id=node.id, day=today, time=times[min(j * 2, len(times) - 1)], source="registry", state="waiting",
                           application={"problem": problem}, urgent=urgent, created_at=clock.now(), created_by=None))
            made += 1
    db.flush()
    return {"clinics": len(_registry_nodes(db)), "patients": made}


def reset_queue(db: Session) -> dict:
    """Сбросить все демо-передвижения: удалить демо-пациентов (ПИНФЛ на «8», только песочница) со всеми их визитами, записями, направлениями,
    документами и рецептами — и поставить очередь в регистратуру заново."""
    from sqlalchemy import delete
    from dmd.core.db import Base
    pids = list(db.scalars(select(patients.Patient.id).where(patients.Patient.pinfl.like(f"{DEMO_PINFL}%"), patients.Patient.sandbox.is_(True))))
    removed = len(pids)
    if pids:
        tables = {t.fullname: t for t in Base.metadata.sorted_tables}
        vids = list(db.scalars(select(tables["visits.visit"].c.id).where(tables["visits.visit"].c.patient_id.in_(pids))))
        oids = list(db.scalars(select(tables["orders.order"].c.id).where(tables["orders.order"].c.patient_id.in_(pids))))
        rids = list(db.scalars(select(tables["network.referral"].c.id).where(tables["network.referral"].c.patient_id.in_(pids)))) if "network.referral" in tables else []
        signed = tables["documents.signed"]
        keep = set(db.scalars(select(signed.c.patient_id).where(signed.c.patient_id.in_(pids))))
        for t in reversed(Base.metadata.sorted_tables):
            if t is signed:      # подписанный документ неизменяем (ТЗ, принцип 4; триггер в базе) — подписанные демо-карты остаются в архиве пациента
                continue
            for col, ids in (("order_id", oids), ("referral_id", rids), ("visit_id", vids), ("patient_id", pids)):
                if col in t.c and ids:
                    db.execute(delete(t).where(t.c[col].in_(ids)))
        db.execute(delete(patients.Patient).where(patients.Patient.id.in_([i for i in pids if i not in keep])))
        if keep:                 # у кого есть подписанная карта — пациент остаётся (без ПИНФЛ, чтобы очередь встала заново с новыми)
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
