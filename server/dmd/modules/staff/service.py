"""Штат и назначения (ТЗ 5.4, 5.5). Цепочка полномочий 5.1: кадры предлагают — руководитель подтверждает — учётная запись включается."""
from datetime import date
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from dmd.core import clock, events
from dmd.core.db import new_id
from dmd.core.errors import Conflict, DomainError, Forbidden, NotFound
from dmd.modules.org import contract as org
from dmd.modules.registry import contract as registry
from dmd.modules.registry.contract import published

from . import norms
from .models import Assignment, Person, Position, StaffVersion

OCCUPYING = ("approved", "end_proposed")
# Администратор Платформы назначает напрямую только руководителя отдела и его службу персонала (ТЗ 5.1, 5.6).
DIRECT_ROLES = ("role.dept_head", "role.hr")


def occupied(db: Session, position_id: str) -> Decimal:
    return db.scalar(select(func.coalesce(func.sum(Assignment.rate), 0)).where(Assignment.position_id == position_id, Assignment.status.in_(OCCUPYING), Assignment.kind == "main")) or Decimal(0)


def proposed_count(db: Session, position_id: str) -> int:
    return db.scalar(select(func.count()).select_from(Assignment).where(Assignment.position_id == position_id, Assignment.status == "proposed")) or 0


def positions(db: Session, node_id: str) -> list[Position]:
    return list(db.scalars(select(Position).where(Position.node_id == node_id).order_by(Position.post)))


def occupied_by_post(db: Session, node_id: str) -> dict[str, float]:
    return {p.post: float(occupied(db, p.id)) for p in positions(db, node_id)}


def proposal(db: Session, node_id: str) -> dict:
    """Что предлагает расчёт по нормативам для параметров узла."""
    node = org.node_info(db, node_id)
    out = norms.calculate(published(db, "dict.staff.norms"), node["type"], node["params"], occupied_by_post(db, node_id), org.model_info(db, node_id)["code"])
    return {"node": node, **out}


def save_positions(db: Session, actor: events.Actor, node_id: str, items: list[dict], effective_from: date | None = None) -> StaffVersion:
    """Сохраняет штат узла новой версией. Руководитель вправе отступать от норматива — отступление журналируется (ТЗ 5.4, Е.4)."""
    node = org.node_info(db, node_id)
    if node["status"] != "active":
        raise Conflict("staff.node_inactive", "Узел приостановлен или в архиве. Менять его штат нельзя.")
    whole_only = org.node_type_info(db, node["type"]).get("whole_rates_only", False) and org.model_info(db, node_id)["whole_rates_only"]
    prop = {r["post"]: r for r in proposal(db, node_id)["rows"]}
    existing = {p.post: p for p in positions(db, node_id)}
    seen, deviations = set(), []
    for it in items:
        post, rates = it["post"], Decimal(str(it["rates"]))
        if post in seen:
            raise DomainError("staff.duplicate_post", f"Должность «{post}» указана дважды.")
        seen.add(post)
        if rates < 0:
            raise DomainError("staff.negative_rates", "Число ставок не может быть отрицательным.")
        if whole_only and rates != rates.to_integral_value():
            raise DomainError("staff.whole_rates_only", "В семейной поликлинике ставки только полные. Укажите целое число.", post=post)   # PF-88, п. 3 б IX
        norm = prop.get(post)
        title = it.get("title") or (norm and norm["title"]) or (existing.get(post) and existing[post].title)
        if not title:
            raise DomainError("staff.title_required", f"У должности «{post}» нет названия. Укажите его: должности нет в нормативах.")
        pos = existing.get(post) or Position(id=new_id(), node_id=node_id, post=post)
        busy = occupied(db, pos.id) if post in existing else Decimal(0)
        if rates < busy:
            raise Conflict("staff.below_occupied", f"На должности занято {busy} ставок — утвердить меньше нельзя. Сначала оформите перевод или увольнение.", post=post)
        norm_rates = None if not norm or norm["rates"] is None else Decimal(str(norm["rates"]))
        if norm_rates is not None and norm_rates != rates:
            deviations.append({"post": post, "norm": float(norm_rates), "set": float(rates)})
        pos.title, pos.rates, pos.norm_rates = title, rates, norm_rates
        pos.role_code = it.get("role_code") or (norm and norm["role_code"]) or pos.role_code
        pos.basis = it.get("basis") or (norm and norm["basis"]) or pos.basis
        db.add(pos)
    for post, pos in existing.items():
        if post not in seen:
            if occupied(db, pos.id) > 0 or proposed_count(db, pos.id):
                raise Conflict("staff.remove_occupied", "Должность занята или на неё есть заявка — убрать её из штата нельзя.", post=post)
            pos.rates = Decimal(0)
    db.flush()
    number = (db.scalar(select(func.max(StaffVersion.number)).where(StaffVersion.node_id == node_id)) or 0) + 1
    snapshot = {"params": node["params"], "positions": [{"post": p.post, "rates": float(p.rates), "norm_rates": None if p.norm_rates is None else float(p.norm_rates), "role_code": p.role_code} for p in positions(db, node_id)]}
    ver = StaffVersion(id=new_id(), node_id=node_id, number=number, effective_from=effective_from or clock.now().date(), author_account_id=actor.account_id, created_at=clock.now(), snapshot=snapshot)
    db.add(ver)
    db.flush()
    events.publish(db, events.Event("staff.plan.saved", {"version": number, "deviations": deviations, "positions": len(snapshot["positions"])}, node_id, f"staff_plan:{node_id}"), actor)
    return ver


def create_person(db: Session, actor: events.Actor, *, full_name: str, ident: str, specialty: str | None = None, category: str | None = None, category_until: date | None = None) -> Person:
    ident = ident.strip()
    if not (ident.isdigit() and len(ident) == 14):
        raise DomainError("staff.bad_ident", "Идентификатор работника (ПИНФЛ) — ровно 14 цифр. Проверьте ввод.")
    if db.scalar(select(Person.id).where(Person.ident == ident)):
        raise Conflict("staff.person_exists", "Работник с таким идентификатором уже внесён. Найдите его в списке.")
    person = Person(id=new_id(), full_name=full_name.strip(), ident=ident, specialty=specialty, category=category, category_until=category_until, created_at=clock.now(), created_by=actor.account_id)
    db.add(person)
    db.flush()
    events.publish(db, events.Event("staff.person.created", {"full_name": person.full_name}, None, f"person:{person.id}"), actor)
    return person


def _position(db: Session, position_id: str) -> Position:
    pos = db.get(Position, position_id)
    if not pos:
        raise NotFound("staff.position_not_found", "Должность не найдена.")
    return pos


def _assignment(db: Session, assignment_id: str) -> Assignment:
    a = db.get(Assignment, assignment_id)
    if not a:
        raise NotFound("staff.assignment_not_found", "Заявка на назначение не найдена.")
    return a


def _check_free(db: Session, pos: Position, rate: Decimal, kind: str) -> None:
    if kind != "main":
        return
    busy = occupied(db, pos.id) + proposed_count(db, pos.id)   # предложенный кандидат держит ставку до решения
    if busy + rate > pos.rates:
        raise Conflict("staff.no_free_rate", "Свободной ставки на этой должности нет: все заняты или на них уже предложены кандидаты.", rates=float(pos.rates), busy=float(busy))


def propose(db: Session, actor: events.Actor, *, position_id: str, person_id: str, start_date: date, kind: str = "main", rate: Decimal = Decimal(1)) -> Assignment:
    """Шаг 1 (ТЗ 5.5): служба персонала вносит работника на свободную ставку. Заявка уходит руководителю."""
    pos = _position(db, position_id)
    if not db.get(Person, person_id):
        raise NotFound("staff.person_not_found", "Работник не найден. Сначала внесите его карточку.")
    node = org.node_info(db, pos.node_id)
    if node["status"] != "active":
        raise Conflict("staff.node_inactive", "Узел приостановлен или в архиве. Назначать в него нельзя.")
    if org.node_type_info(db, node["type"]).get("whole_rates_only") and org.model_info(db, pos.node_id)["whole_rates_only"] and rate != 1:
        raise DomainError("staff.whole_rates_only", "В семейной поликлинике назначают только на полную ставку.")
    if kind not in ("main", "substitute"):
        raise DomainError("staff.bad_kind", "Вид назначения — основная ставка или замещение.")
    if db.scalar(select(Assignment.id).where(Assignment.position_id == position_id, Assignment.person_id == person_id, Assignment.status.in_(("proposed", *OCCUPYING)))):
        raise Conflict("staff.already_assigned", "Этот работник уже назначен или предложен на эту должность.")
    _check_free(db, pos, rate, kind)
    a = Assignment(id=new_id(), position_id=position_id, person_id=person_id, kind=kind, rate=rate, status="proposed", start_date=start_date,
                   proposed_by=actor.account_id, proposed_at=clock.now())
    db.add(a)
    db.flush()
    events.publish(db, events.Event("staff.assignment.proposed", {"position_id": position_id, "post": pos.post, "person_id": person_id}, pos.node_id, f"assignment:{a.id}"), actor)
    return a


def _approve(db: Session, actor: events.Actor, a: Assignment, pos: Position) -> None:
    person = db.get(Person, a.person_id)
    a.status, a.decided_by, a.decided_at = "approved", actor.account_id, clock.now()
    db.flush()
    events.publish(db, events.Event("staff.assignment.approved", {
        "assignment_id": a.id, "person_id": person.id, "person_name": person.full_name, "login_hint": person.full_name,
        "post": pos.post, "role_code": pos.role_code, "scope_node_id": pos.node_id}, pos.node_id, f"assignment:{a.id}"), actor)


def approve(db: Session, actor: events.Actor, assignment_id: str) -> Assignment:
    """Шаг 3 (ТЗ 5.5): руководитель подтвердил — работник в штате, учётная запись включается с ролью должности."""
    a = _assignment(db, assignment_id)
    if a.status != "proposed":
        raise Conflict("staff.not_pending", "Заявка уже рассмотрена.")
    if a.proposed_by and a.proposed_by == actor.account_id:
        raise Forbidden("staff.own_request", "Подтверждать собственную заявку нельзя. Её рассматривает руководитель.")   # ТЗ 5.6
    _approve(db, actor, a, _position(db, a.position_id))
    return a


def reject(db: Session, actor: events.Actor, assignment_id: str, reason: str) -> Assignment:
    a = _assignment(db, assignment_id)
    if a.status != "proposed":
        raise Conflict("staff.not_pending", "Заявка уже рассмотрена.")
    if not reason.strip():
        raise DomainError("staff.reason_required", "Укажите причину отклонения — её увидит служба персонала.")
    a.status, a.decided_by, a.decided_at, a.reason = "rejected", actor.account_id, clock.now(), reason.strip()
    db.flush()
    events.publish(db, events.Event("staff.assignment.rejected", {"reason": a.reason}, _position(db, a.position_id).node_id, f"assignment:{a.id}"), actor)
    return a


def appoint_direct(db: Session, actor: events.Actor, *, node_id: str, post: str, title: dict, role_code: str, person_id: str, start_date: date) -> Assignment:
    """Администратор Платформы создаёт руководителя отдела и его службу персонала (ТЗ 5.1). Рядовых сотрудников так назначить нельзя."""
    if role_code not in DIRECT_ROLES:
        raise Forbidden("staff.direct_not_allowed", "Напрямую администратор назначает только руководителя отдела и службу управления персоналом. Остальных — через заявку и подтверждение руководителя.")
    pos = db.scalar(select(Position).where(Position.node_id == node_id, Position.post == post))
    if not pos:
        pos = Position(id=new_id(), node_id=node_id, post=post, title=title, rates=Decimal(0), role_code=role_code, basis="ТЗ 5.1; PQ-185, прил. 1")
        db.add(pos)
    pos.rates += 1
    db.flush()
    a = Assignment(id=new_id(), position_id=pos.id, person_id=person_id, kind="main", rate=Decimal(1), status="proposed", start_date=start_date, proposed_by=None, proposed_at=clock.now())
    db.add(a)
    db.flush()
    _approve(db, actor, a, pos)
    return a


def propose_end(db: Session, actor: events.Actor, assignment_id: str, end_date: date, reason: str) -> Assignment:
    """Увольнение и перевод — тем же путём: кадры предлагают, руководитель подтверждает (ТЗ 5.5, п. 4)."""
    a = _assignment(db, assignment_id)
    if a.status != "approved":
        raise Conflict("staff.not_active", "Окончить можно только действующее назначение.")
    if not reason.strip():
        raise DomainError("staff.reason_required", "Укажите основание окончания назначения.")
    a.status, a.end_date, a.end_proposed_by, a.end_reason = "end_proposed", end_date, actor.account_id, reason.strip()
    db.flush()
    events.publish(db, events.Event("staff.assignment.end_proposed", {"end_date": end_date.isoformat(), "reason": a.end_reason}, _position(db, a.position_id).node_id, f"assignment:{a.id}"), actor)
    return a


def approve_end(db: Session, actor: events.Actor, assignment_id: str) -> Assignment:
    a = _assignment(db, assignment_id)
    if a.status != "end_proposed":
        raise Conflict("staff.not_pending", "По этому назначению нет заявки на окончание.")
    if a.end_proposed_by == actor.account_id:
        raise Forbidden("staff.own_request", "Подтверждать собственную заявку нельзя. Её рассматривает руководитель.")
    a.status, a.decided_by, a.decided_at = "ended", actor.account_id, clock.now()
    db.flush()
    events.publish(db, events.Event("staff.assignment.ended", {"assignment_id": a.id, "person_id": a.person_id, "end_date": a.end_date.isoformat()}, _position(db, a.position_id).node_id, f"assignment:{a.id}"), actor)
    return a


def assignments(db: Session, node_ids: list[str] | None, status: str | None = None) -> list[tuple[Assignment, Position, Person]]:
    q = select(Assignment, Position, Person).join(Position, Position.id == Assignment.position_id).join(Person, Person.id == Assignment.person_id).order_by(Assignment.proposed_at.desc())
    if node_ids is not None:
        q = q.where(Position.node_id.in_(node_ids))
    if status:
        q = q.where(Assignment.status == status)
    return [tuple(r) for r in db.execute(q)]


def persons(db: Session, node_ids: list[str] | None, account_id: str, q: str = "") -> list[Person]:
    """Работники в пределах области: назначенные или предложенные в её узлы и внесённые самим пользователем (ТЗ 4.2)."""
    query = select(Person).where(Person.full_name.ilike(f"%{q}%")).order_by(Person.full_name).limit(51)
    if node_ids is not None:
        in_scope = select(Assignment.person_id).join(Position, Position.id == Assignment.position_id).where(Position.node_id.in_(node_ids))
        query = query.where(or_(Person.created_by == account_id, Person.id.in_(in_scope)))
    return list(db.scalars(query))


NORMS = "dict.staff.norms"


def norms_diff(old: dict, new: dict) -> list[dict]:
    """Что изменилось между двумя версиями нормативов — показывается до публикации и пишется в журнал."""
    out = []
    for key in ("rounding", "team"):
        if old.get(key) != new.get(key):
            out.append({"set": None, "post": key, "kind": "changed"})
    for name in sorted(set(old.get("sets", {})) | set(new.get("sets", {}))):
        a = {p["post"]: p for p in old.get("sets", {}).get(name, {}).get("posts", [])}
        b = {p["post"]: p for p in new.get("sets", {}).get(name, {}).get("posts", [])}
        out += [{"set": name, "post": k, "kind": "added"} for k in b if k not in a]
        out += [{"set": name, "post": k, "kind": "removed"} for k in a if k not in b]
        out += [{"set": name, "post": k, "kind": "changed", "from": a[k]["rule"], "to": b[k]["rule"]} for k in b if k in a and a[k] != b[k]]
        if name in old.get("sets", {}) and name in new.get("sets", {}) and old["sets"][name].get("rounding") != new["sets"][name].get("rounding"):
            out.append({"set": name, "post": "rounding", "kind": "changed"})
    return out


def norms_check(db: Session, content: dict, role_exists) -> list[str]:
    """Проверка связок нормативов (ТЗ, принцип 3): схема, типы узлов, округление, роли, зависимые должности, пробный расчёт."""
    errs = list(registry.validate(content))
    if errs:
        return errs
    types = org.node_types(db)
    for name, cfg in content["sets"].items():
        where = f"набор «{name}»"
        if name not in types:
            errs.append(f"{where}: такого типа узла нет в справочнике типов")
        if cfg["rounding"] not in content["rounding"]:
            errs.append(f"{where}: правило округления «{cfg['rounding']}» не описано")
        posts = [p["post"] for p in cfg["posts"]]
        if len(posts) != len(set(posts)):
            errs.append(f"{where}: коды должностей повторяются")
        for p in cfg["posts"]:
            if p.get("role") and not role_exists(p["role"]):
                errs.append(f"{where}, должность «{p['post']}»: роли «{p['role']}» нет")
            for dep in p["rule"].get("of", []) + ([p["combined_with"]] if p.get("combined_with") else []):
                if dep not in posts:
                    errs.append(f"{where}, должность «{p['post']}»: ссылается на должность «{dep}», которой нет в наборе")
            if "min" in p["rule"] and "max" in p["rule"] and p["rule"]["min"] > p["rule"]["max"]:
                errs.append(f"{where}, должность «{p['post']}»: минимум больше максимума")
        if not errs and cfg["rounding"] in content["rounding"]:
            norms.calculate(content, name, {"population": 10000, "attached_population": 0, "equipment": {}, "beds": {}, "area_m2": 0})
    if content.get("team") is None and any(c.get("teams") for c in content["sets"].values()):
        errs.append("у набора включён расчёт бригад, но раздел team не задан")
    return errs


def norms_publish(db: Session, actor: events.Actor, content: dict, comment: str, role_exists, source: str = "admin-panel") -> dict:
    """Публикация новой версии нормативов из админ-панели. Действующий штат учреждений не меняется: меняется только предложение расчёта."""
    if not comment.strip():
        raise DomainError("staff.norms.comment_required", "Укажите основание изменения — акт или решение. Оно записывается в журнал.")
    current = published(db, NORMS)
    content = {**content, "code": NORMS, "version": current["version"] + 1}
    errs = norms_check(db, content, role_exists)
    if errs:
        raise DomainError("staff.norms.invalid", "Нормативы не прошли проверку: " + "; ".join(errs), errors=errs)
    diff = norms_diff(current, content)
    if not diff and {k: v for k, v in current.items() if k != "version"} == {k: v for k, v in content.items() if k != "version"}:
        raise Conflict("staff.norms.no_changes", "Изменений нет — публиковать нечего.")
    version = registry.publish(db, actor, content, source)
    events.publish(db, events.Event("staff.norms.published", {"version": version, "comment": comment.strip(), "changes": diff}, None, f"description:{NORMS}"), actor)
    return {"version": version, "changes": diff}


def norms_rollback(db: Session, actor: events.Actor, to_version: int, comment: str, role_exists) -> dict:
    """Откат: содержимое прежней версии публикуется новой версией. История не переписывается."""
    return norms_publish(db, actor, registry.version(db, NORMS, to_version), comment or f"Откат к версии {to_version}", role_exists, source=f"rollback:{to_version}")


def dependents(db: Session, node_id: str) -> dict:
    """Что опирается на узел — показывается перед архивацией (ТЗ 5.3)."""
    ids = [p.id for p in positions(db, node_id)]
    staff_n = db.scalar(select(func.count()).select_from(Assignment).where(Assignment.position_id.in_(ids), Assignment.status.in_(("proposed", *OCCUPYING)))) if ids else 0
    return {"staff": staff_n or 0}


def versions(db: Session, node_id: str) -> list[StaffVersion]:
    return list(db.scalars(select(StaffVersion).where(StaffVersion.node_id == node_id).order_by(StaffVersion.number.desc())))


def resync_roles(db: Session, actor: events.Actor) -> list[dict]:
    """Роль должности — из норматива (dict.staff.norms). Если норматив сменил роль поста, должность и доступы работников на ней
    переводятся на новую роль (без этого после обновления врач УЗИ остался бы в чужом кабинете). Только если новая роль уже есть."""
    from dmd.modules.identity import contract as identity
    if not registry.exists(db, NORMS):
        return []
    want: dict[str, str] = {}
    for st in published(db, NORMS)["sets"].values():
        for p in st["posts"]:
            if p.get("role"):
                want.setdefault(p["post"], p["role"])
    out = []
    for pos in db.scalars(select(Position).where(Position.role_code.is_not(None))):
        new = want.get(pos.post)
        if not new or new == pos.role_code or not identity.role_exists(db, new):
            continue
        old, pos.role_code = pos.role_code, new
        ids = list(db.scalars(select(Assignment.id).where(Assignment.position_id == pos.id, Assignment.status.in_(("approved", "end_proposed")))))
        events.publish(db, events.Event("staff.position.role_changed", {"position_id": pos.id, "post": pos.post, "old": old, "new": new, "assignment_ids": ids}, pos.node_id, f"position:{pos.id}"), actor)
        out.append({"post": pos.post, "node_id": pos.node_id, "from": old, "to": new, "assignments": len(ids)})
    db.flush()
    return out


@events.subscribe("registry.description.published")
def _on_norms_published(db: Session, e: events.Event, actor: events.Actor) -> None:
    if e.payload.get("code") in (NORMS,) or str(e.payload.get("code", "")).startswith("role."):
        resync_roles(db, actor)
