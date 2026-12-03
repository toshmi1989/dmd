"""Общие средства приёмочных тестов: перенос эталонных сценариев Прототипа (ТЗ, Приложение Б, строки 1–38).

Тесты идут на БОЕВОМ каталоге описаний (`descriptions/`) и только через API сервера.

Отличие от остальных тестов сервера: база и поликлиника поднимаются один раз на файл, а не на каждый тест.
Причина — число проверок: у Прототипа их 327, на каждую свой тест; подъём поликлиники по цепочке 5.1 занимает
около 4 секунд. Поэтому здесь переопределены две фикстуры: `fresh_db` (из `tests/conftest.py`) и `clinic`
(повторяет `tests/test_visit.py::clinic`). Тесты одного файла друг от друга не зависят: каждый заводит своего пациента.

Пометки, по которым собирается матрица `docs/05-acceptance-matrix.md`:
  xfail(strict=True, reason="НЕТ: <функция> — …")      — функции в Платформе ещё нет;
  xfail(strict=True, reason="РАСХОЖДЕНИЕ: …")           — Платформа ведёт себя иначе, чем Прототип, и решения об этом нет;
  строка «Решение: …» в описании теста                  — по решению заказчика иначе, тест проверяет решённое поведение;
  SCREEN_ONLY в файле                                   — проверки экранной механики Прототипа, на сервер не переносятся;
  OUT_OF_SCOPE в файле                                  — проверки строк реестра вне 1–38 и служебные.
"""
import itertools
from datetime import timedelta

import pytest
from conftest import ADMIN_PASSWORD, PERSON, REAL, T0, Api, first_login
from sqlalchemy import text

from dmd.core import clock
from dmd.core.db import SCHEMAS, create_schema, engine, session_scope
from dmd.core.events import Actor
from dmd.modules.identity import service as identity
from dmd.modules.registry import service as registry

import pyotp

_n = itertools.count(1)


@pytest.fixture(scope="module", autouse=True)
def fresh_db():
    """Чистая база с боевым каталогом описаний — одна на файл (см. пояснение в начале модуля)."""
    with engine.begin() as conn:
        for s in SCHEMAS:
            conn.execute(text(f"DROP SCHEMA IF EXISTS {s} CASCADE"))
    create_schema()
    clock.set_now(T0)
    with session_scope() as db:
        registry.load_dir(db, Actor.system(), REAL)
        identity.create_platform_admin(db, "admin", ADMIN_PASSWORD, "Администратор Платформы")
    yield
    clock.set_now(None)


@pytest.fixture(scope="module")
def clinic(fresh_db):
    """Район и поликлиника с регистратурой, медсестрой и врачом — та же цепочка, что в tests/conftest.py::district и tests/test_visit.py::clinic."""
    admin = Api()
    admin.login("admin", ADMIN_PASSWORD)
    region = admin.post("/api/org/nodes", 201, type="region", name="Namuna viloyati")
    d = admin.post("/api/org/nodes", 201, parent_id=region["id"], type="district", name="Namuna tumani")
    c = {"admin": admin, "district": d}
    for kind, name, ident in (("head", "Ismoilov Rustam", "30101900000001"), ("hr", "Qodirova Malika", "40101900000002")):
        r = admin.post("/api/staff/officials", 201, node_id=d["id"], kind=kind, person=PERSON(name, ident), start_date="2026-11-28")
        temp = admin.post(f"/api/accounts/{r['account']['id']}/reset-password")
        c[kind] = first_login(temp["login"], temp["temporary_password"])
    head, hr = c["head"], c["hr"]
    node = head.post("/api/org/nodes", 201, parent_id=d["id"], type="clinic2", name="1-son oilaviy poliklinika", params={"population": 24000, "equipment": {"us": 1, "echo": 1, "xray": 1}})
    prop = head.get(f"/api/staff/nodes/{node['id']}")["proposal"]["rows"]
    head.put(f"/api/staff/nodes/{node['id']}/positions", positions=[{"post": r["post"], "rates": r["rates"]} for r in prop if r["rates"]])
    pos = {p["post"]: p for p in head.get(f"/api/staff/nodes/{node['id']}")["positions"]}
    c["clinic"] = node
    for key, post, name, ident in (("reg", "registry_nurse", "Tosheva Nodira", "40505800000011"), ("nurse", "practice_nurse", "Sodiqova Nargiza", "40505800000012"),
                                   ("doctor", "family_doctor", "Aliyev Bobur", "30505800000013"),
                                   ("lab", "lab_tech", "Qosimova Zulfiya", "40505800000014"),
                                   ("fd", "fd_doctor", "Rahmatov Anvar", "30505800000015"),
                                   ("us", "us_doctor", "Yoqubov Sherzod", "30505800000018"),
                                   ("xray", "radiologist", "Haydarov Olim", "30505800000019"),
                                   ("spec", "obgyn", "Karimova Shahlo", "40505800000016"),
                                   ("hnurse", "head_nurse", "Ergasheva Malika", "40505800000017")):
        person = hr.post("/api/staff/persons", 201, **PERSON(name, ident))
        req = hr.post("/api/staff/assignments", 201, position_id=pos[post]["id"], person_id=person["id"], start_date="2026-11-28")
        acc = head.post(f"/api/staff/assignments/{req['id']}/approve")["account"]
        temp = head.post(f"/api/accounts/{acc['id']}/reset-password")
        c[key] = first_login(temp["login"], temp["temporary_password"])
    return c


@pytest.fixture(autouse=True)
def _clock_at_t0():
    """Каждый тест начинается 28.11.2026 08:00 — как день в тестах Прототипа (driver.js: «the day starts at 08:00»)."""
    travel(T0)
    yield
    travel(T0)


def travel(when) -> None:
    """Переводит часы сервера (карты «в прошлом», визит «через год»). Сеансы работников при этом не должны истечь по простою —
    их отметка активности переводится вместе с часами: тест проверяет визит, а не срок сеанса."""
    clock.set_now(when)
    with engine.begin() as conn:
        conn.execute(text("UPDATE identity.session SET last_seen = :now, expires_at = :exp"), {"now": when, "exp": when + timedelta(hours=12)})


# ── Пациенты: пол и возраст задаются так же, как в тестах Прототипа (женщина 30 лет, мужчина 65 лет …) ──

def born(years: int, months: int = 0, days: int = 0) -> str:
    """Дата рождения человека, которому сегодня (T0) исполнилось столько лет и месяцев."""
    d = T0.date()
    total = d.year * 12 + d.month - 1 - years * 12 - months
    y, m = divmod(total, 12)
    day = min(d.day, 28)
    return (d.replace(year=y, month=m + 1, day=day) - timedelta(days=days)).isoformat()


def new_patient(c, sex="f", age=30, months=0, **kw):
    n = next(_n)
    return c["reg"].post("/api/patients", 201, full_name=f"Bemor {n:03d}", sex=sex, birth_date=kw.pop("birth", None) or born(age, months), node_id=c["clinic"]["id"], **kw)


def steps(card):
    return {s["code"]: s for s in card["steps"]}


def forms_of(card):
    return {f["code"]: f for s in card["steps"] for f in s["forms"]}


def fields_of(item):
    return {f["code"]: f for f in item["form"]["fields"]}


def ru(x):
    return (x or {}).get("ru", "") if isinstance(x, dict) else x


def options(field):
    return [o["code"] for o in field.get("options", [])]


# ── Ответы «как у здорового»: норма, где она задана; иначе первый вариант или допустимое число ──

def _answer(f):
    t = f["type"]
    if t == "yesno":
        return f.get("normal", "no")
    if t == "choice":
        return f.get("normal") or f["options"][0]["code"]
    if t == "multi":
        return [f["options"][0]["code"]]
    if t == "number":
        lo, hi = f.get("min", 1), f.get("max", 100)
        return round((lo + hi) / 2) if (hi - lo) >= 2 else lo
    if t == "date":
        return "2026-11-28"
    return "matn"


def fill(api, vid, item, given=None):
    """Заполняет и закрывает форму как клиент: given — ответы сценария; чего сервер ещё требует — отвечается нормой."""
    fs, answers = fields_of(item), {**item["answers"], **(given or {})}
    for code in item["run"]["missing"]:
        answers.setdefault(code, _answer(fs[code]))
    for _ in range(40):
        r = api.c.request("PUT", f"/api/visits/{vid}/forms/{item['code']}", json={"answers": answers, "finish": True})
        out = r.json()
        if r.status_code == 200:
            return out
        assert r.status_code == 400 and out["code"] == "visits.form_incomplete", f"{item['code']}: {r.status_code} {r.text}"
        for code in out["details"]["fields"]:
            answers[code] = _answer(fs[code])
    raise AssertionError(f"{item['code']}: форма не заполняется")


VITALS_OK = {"sys": 120, "dia": 80, "hr": 72}


def booked(c, p, purpose="Bosh ogʻrigʻi"):
    """Регистратура записала пациента: визит на этапе медсестры."""
    return c["reg"].post("/api/visits", 201, patient_id=p["id"], purpose=purpose)["id"]


def nurse_fill(c, vid, given=None, skip=()):
    """Медсестра заполняет свою карточку; given — {код формы: ответы}. Возвращает {код формы: ответ сервера}."""
    given, out = {"form.nurse.vitals": VITALS_OK, "form.nurse.glucose": {"gst": "no_indication"}, **(given or {})}, {}
    for s in c["nurse"].get(f"/api/visits/{vid}/card")["steps"]:
        for item in s["forms"]:
            if item["code"] in skip or (item["state"] == "carried" and item["code"] not in given):
                continue
            out[item["code"]] = fill(c["nurse"], vid, item, given.get(item["code"]))
    return out


def to_doctor(c, p=None, given=None, purpose="Bosh ogʻrigʻi", **pk):
    """Пациент прошёл медсестру и передан врачу. Возвращает (пациент, id визита)."""
    p = p or new_patient(c, **pk)
    vid = booked(c, p, purpose)
    nurse_fill(c, vid, given)
    out = c["nurse"].post(f"/api/visits/{vid}/move", to="doctor")
    assert out["stage"] == "doctor", out
    h = c["doctor"].get(f"/api/visits/{vid}/history")
    if not h["can_open"]:
        c["doctor"].post(f"/api/visits/{vid}/history/seen")
    return p, vid


def doctor_fill(c, vid, given=None, skip=(), kind="first"):
    given, out = given or {}, {}
    card = c["doctor"].get(f"/api/visits/{vid}/card")
    if kind and card["visit"]["kind"]["value"] is None:       # первичный или повторный выбирает врач; по умолчанию — первичный
        c["doctor"].put(f"/api/visits/{vid}/kind", value="first")
        card = c["doctor"].get(f"/api/visits/{vid}/card")
    for s in card["steps"]:
        for item in [i for i in s["forms"] if not i["readonly"]]:
            if item["code"] not in skip:
                out[item["code"]] = fill(c["doctor"], vid, item, given.get(item["code"]))
    return out


def signed_visit(c, p=None, given=None, dgiven=None, dx="I10", orders=(), purpose="Bosh ogʻrigʻi", **pk):
    """Полный визит до подписи. Возвращает (пациент, id визита, ответ подписи)."""
    p, vid = to_doctor(c, p, given, purpose, **pk)
    doctor_fill(c, vid, dgiven)
    c["doctor"].post(f"/api/visits/{vid}/dx", 201, code=dx)
    if orders:
        c["doctor"].put(f"/api/visits/{vid}/orders", items=[{"kind": k, "code": code} for k, code in orders])
    return p, vid, c["doctor"].post(f"/api/visits/{vid}/sign")


def past_visit(c, p, months_ago: float, given=None, dgiven=None):
    """Подписанный визит, бывший столько месяцев назад (часы сервера переводятся туда и обратно)."""
    travel(T0 - timedelta(days=round(months_ago * 30.44)))
    out = signed_visit(c, p, given=given, dgiven=dgiven)
    travel(T0)
    return out


def record(c, p, vid=None):
    """Подписанная запись визита — последняя в истории пациента. Читается из истории следующего визита."""
    nxt = booked(c, p, "keyingi tashrif")
    nurse_fill(c, nxt)
    c["nurse"].post(f"/api/visits/{nxt}/move", to="doctor")
    return c["doctor"].get(f"/api/visits/{nxt}/history")["items"][-1]["content"]


def record_forms(content):
    return {f["code"]: f for f in content["forms"]}


def sugg(api, vid):
    return {(s["kind"], s["code"]): s for s in api.get(f"/api/visits/{vid}/suggestions")}


def reasons(s):
    return " | ".join(ru(r.get("text")) for r in s["reasons"])


def describe(api, code, expect=200):
    """Описание из реестра — так его получает клиент."""
    out = api.get(f"/api/descriptions/{code}", expect)
    return out.get("content") if expect == 200 else out


def run_form(api, code, answers, sex="f", age=30, role=None, **pat):
    """Исполнитель форм сервера: что видно, чего не хватает, какой результат."""
    return api.post(f"/api/forms/{code}/run", answers=answers, patient={"sex": sex, "age": age, "age_months": age * 12, **pat}, role=role)


NURSE, DOCTOR = "role.nurse", "role.family_doctor"


# ── Пометки матрицы ──

def missing(feature: str, detail: str = ""):
    """Функции в Платформе ещё нет: тест обязан падать; в день, когда функция появится, он станет красным (strict)."""
    return pytest.mark.xfail(strict=True, reason=f"НЕТ: {feature}" + (f" — {detail}" if detail else ""))


def diverges(what: str):
    """Платформа ведёт себя иначе, чем Прототип, и записанного решения об этом нет."""
    return pytest.mark.xfail(strict=True, reason=f"РАСХОЖДЕНИЕ: {what}")


# Названия недостающих функций — одни и те же во всех файлах: по ним в матрице считается, сколько проверок блокирует каждая.
F_ONLINE = "онлайн-запись пациента (роль «Пациент», запись на время, список записей у регистратуры)"
F_APP = "онлайн-заявка пациента (проблема, жалобы, давность, красные флаги, домашние измерения)"
F_PREFILL = "данные заявки в карточке медсестры: пометка «со слов пациента» и подтверждение"
F_REGLIST = "список регистратуры с состоянием визитов"
F_NOSHOW = "неявка и отмена записи"
F_ROUTE_STEP = "шаг медсестры «Итог и маршрутизация» (выбор: к врачу / неотложная / экстренная)"
F_PURPOSE_REQ = "обязательность «хотя бы одно из полей» (цель визита нельзя оставить пустой)"
F_DOC_TAKES = "врач принимает пациента без медсестры и сам заполняет доврачебный осмотр"
F_KIND = "первичный / повторный визит и карточка «Динамика»"
F_DOC_FLAGS = "карточка врача «Тревожные признаки»"
F_ACUTE_Q = "вопросы медсестры для группы риска: частые острые заболевания, сладкое, жирное"
F_TEXT_GROUP = "группа риска в тексте записи визита (название группы)"
F_CVD_RESULT = "результат опросника ССЗ (шкала приказа № 175 не получена, счёт Прототипа не перенесён)"
F_LAB_AUTO = "автоподстановка из лаборатории (дата мазка, последний ПСА)"
F_PERIOD_SAID = "срок действия подставленного значения в карточке (период и дата «не нужно до …»)"
F_GROUNDS = "основания прогноза с фактическими значениями (подстановки в текст)"
F_ATT_ALLERGY = "аллергия пациента в блоке «Обратите внимание»"
F_DX_REFINE = "уточнение стадии и вида диагноза"
F_DX_KIND = "вид диагноза (основной / сопутствующий)"
F_SPEC_BOOK = "запись к специалисту при направлении (врачи, кабинеты, свободное время)"
F_ADVICE = "раздел плана «Советы и режим»"
F_FOLLOWUP = "повторный осмотр в плане (в том числе «по назначению специалиста») и дата по записи к специалисту"
F_OUTCOME = "исход визита выводится из плана"
F_TEXT = "фразы записи визита как в Прототипе (сейчас текст записи: строки «вопрос: ответ»)"
F_CROSS_REQ = "условие по полю другой формы (осмотр системы обязателен при жалобе)"
F_PHYS_LINK = "связь физикального обследования с объективным статусом (находка → «есть изменения»)"
F_NURSE_TO_DOC = "подстановка сегодняшних ответов медсестры в формы врача (общее состояние, анамнез жизни, контакт)"
F_MURMUR_RULE = "правило «шум сердца → ЭхоКГ и кардиолог»"
F_PROTOCOL = "протокольные рекомендации по диагнозу (АГ, СД 2, ОРВИ)"


# ── Предполагаемые контракты недостающих функций. Когда функция появится, тест сводится с настоящим API. ──

def online_booking(c, p, time="10:30", day=None, application=None):
    """Предположение: запись пациента на время — POST /api/bookings; регистратура её только видит."""
    return c["reg"].post("/api/bookings", 201, patient_id=p["id"], date=day or T0.date().isoformat(), time=time, source="online",
                         application=application or {"problem": "Боль в горле, температура"})


def doctor_order(card) -> dict:
    """Место разделов осмотра в карточке врача. Измерения и тревожные признаки — там, где стоят формы медсестры."""
    pos = {}
    for i, s in enumerate(card["steps"]):
        pos[s["code"]] = i
        for f in s["forms"]:
            pos[f["code"]] = i
    return pos

# ── Расхождения, на которые опирается несколько проверок ──
D_ORDER = ("порядок карточки врача: строка 18 и Прототип — тревожные признаки → жалобы → анамнез заболевания → анамнез жизни → эпиданамнез → "
           "измерения → скрининг → объективный статус; в card.doctor измерения и скрининг (блок медсестры) стоят ДО жалоб")
D_SCR_DOC = ("вопросы врача в опросниках скрининга (осмотр, пальпация, гинекология) в Платформе некому задать: шаг «Скрининг» в card.doctor — "
             "только для просмотра (PUT → 403 visits.readonly), подпись визита их не требует")
D_SCR_WAIT = ("результат опросника у медсестры считается без вопросов врача: «Признаков нет» / «Факторов риска меньше трёх» вместо "
              "«Врач дополнит при осмотре» (исполнитель при роли не ждёт ответов другой роли)")
D_ONC_AGES = ("scr.onc по решению (приказ № 175, прил. 6, п. 29) положен детям 3–18 лет только НЕЧЁТНЫХ возрастов; в форме applies = 3–18 без "
              "перечня возрастов (в dict.screening.programs перечень есть) — опросник получают и дети чётных возрастов")
D_USBCA = ("ошибка Прототипа перенесена как есть: при изменениях молочной железы scr.breast предлагает код usbca — это «УЗИ брахиоцефальных "
           "артерий», а не УЗИ молочных желёз (в Прототипе тест называет его «the breast ultrasound»)")
D_GROUP_RULES = ("правила группы риска (dict.risk.groups, rules) — толкование исполнителя, не подтверждённое заказчиком (rules_note), и с calcGroup "
                 "Прототипа расходятся: к группе 2 не отнесены ИМТ < 18,5, низкая активность и наследственность; группа 4 не определяется "
                 "(I50 среди диагнозов дня, N18 в карте, посторонний уход); коды O и Z считаются хроническими заболеваниями; детям "
                 "предлагается взрослая группа")
D_GROUP_GATE = ("подтверждение группы риска врачом необязательно: в Прототипе без него нельзя перейти к плану, в Платформе визит "
                "подписывается с неподтверждённой группой")
D_RX_DAYS = ("в способе применения рецепта срок пишется «30 дн.»; в Прототипе — «30 дней». Двойная точка в тексте записи исправлена")


def group_of(api, vid) -> dict:
    return api.get(f"/api/visits/{vid}/risk-group")


def text_of(content, lang="ru") -> dict:
    """Связный текст записи: {заголовок раздела: строки}."""
    return {s["title"]: s["lines"] for s in content["text"][lang]}
