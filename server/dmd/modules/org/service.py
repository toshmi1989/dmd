"""Оргструктура (ТЗ 5.2, 5.3). Какие узлы допустимы под какими — справочник dict.org.node_types из реестра описаний, не код."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from dmd.core import clock, events
from dmd.core.db import new_id
from dmd.core.errors import Conflict, DomainError, NotFound
from dmd.modules.registry.contract import published

from .models import Node


def get(db: Session, node_id: str) -> Node:
    node = db.get(Node, node_id)
    if not node:
        raise NotFound("org.node.not_found", "Узел структуры не найден")
    return node


def ancestors(db: Session, node_id: str) -> list[str]:
    """Сам узел и все его предки, от узла к корню."""
    out, cur = [], db.get(Node, node_id)
    while cur:
        out.append(cur.id)
        cur = db.get(Node, cur.parent_id) if cur.parent_id else None
    return out


def subtree(db: Session, node_id: str) -> list[str]:
    out, queue = [], [node_id]
    while queue:
        cur = queue.pop()
        out.append(cur)
        queue.extend(db.scalars(select(Node.id).where(Node.parent_id == cur)))
    return out


def node_types(db: Session) -> dict:
    return published(db, "dict.org.node_types")["types"]


def models(db: Session) -> dict:
    """Модели учреждения ПМСП («amaldagi» / «yangi», единый стандарт 2026): флаги, зависящие от модели."""
    try:
        d = published(db, "dict.org.models")
    except NotFound:       # справочник не загружен (например, минимальный реестр в тестах): платформа строилась под новую модель
        return {"default": "new", "items": {"new": {"title": {"ru": "Новая модель"}, "type_by_population": True, "whole_rates_only": True, "teams": True}}}
    return {"default": d["default"], "items": d["items"]}


def model_of(db: Session, node) -> dict:
    """Модель узла и её флаги. Узлы без признака считаются новой моделью (так платформа строилась); филиал и подразделения наследуют модель родителя."""
    m = models(db)
    cur = node
    while cur is not None:
        code = (cur.params or {}).get("model")
        if code in m["items"]:
            return {"code": code, **m["items"][code]}
        cur = get(db, cur.parent_id) if cur.parent_id else None
    return {"code": m["default"], **m["items"][m["default"]]}


def population_type(db: Session, population: int) -> str | None:
    """Тип поликлиники по числу прикреплённых (ТЗ 5.2): Платформа предлагает сама."""
    for code, t in node_types(db).items():
        lo, hi = t.get("population_min"), t.get("population_max")
        if lo is not None and lo <= population <= (hi if hi is not None else population):
            return code
    return None


def _check_parent(db: Session, node_type: str, parent: Node | None) -> None:
    types = node_types(db)
    if node_type not in types:
        raise DomainError("org.node.unknown_type", f"Неизвестный тип узла «{node_type}». Допустимые типы — в справочнике типов узлов.")
    allowed = types[node_type].get("parents", [])
    parent_type = parent.type if parent else None
    if parent_type not in allowed:
        raise DomainError("org.node.wrong_parent", f"Узел типа «{types[node_type]['title']['ru']}» нельзя создать здесь. Выберите другой родительский узел.",
                          allowed_parents=allowed)
    if parent and parent.status == "archived":
        raise Conflict("org.node.parent_archived", "Родительский узел в архиве. Создавать в нём нельзя.")


def create(db: Session, actor: events.Actor, *, parent_id: str | None, type: str, name: str, params: dict | None = None) -> Node:
    parent = get(db, parent_id) if parent_id else None
    _check_parent(db, type, parent)
    node = Node(id=new_id(), parent_id=parent_id, type=type, name=name.strip(), params=params or {}, created_at=clock.now())
    db.add(node)
    db.flush()
    events.publish(db, events.Event("org.node.created", {"type": type, "name": node.name, "parent_id": parent_id}, node.id, f"node:{node.id}"), actor)
    return node


def update(db: Session, actor: events.Actor, node_id: str, *, name: str | None = None, params: dict | None = None, parent_id: str | None = None) -> tuple[Node, list[dict]]:
    node, warnings, changed = get(db, node_id), [], {}
    if node.status == "archived":
        raise Conflict("org.node.archived", "Узел в архиве. Изменять его нельзя.")
    if name is not None and name.strip() != node.name:
        changed["name"] = [node.name, name.strip()]
        node.name = name.strip()
    if parent_id is not None and parent_id != node.parent_id:
        if parent_id in subtree(db, node.id):
            raise DomainError("org.node.move_into_self", "Узел нельзя перенести внутрь самого себя.")
        _check_parent(db, node.type, get(db, parent_id))
        changed["parent_id"] = [node.parent_id, parent_id]
        node.parent_id = parent_id
    if params is not None:
        if params.get("model") is not None and params["model"] not in models(db)["items"]:
            raise DomainError("org.node.unknown_model", "Неизвестная модель учреждения. Допустимо: действующая или новая.")
        merged = {**node.params, **params}
        if merged != node.params:
            changed["params"] = [node.params, merged]
            node.params = merged
        pop = merged.get("population")
        if pop is not None and "population_min" in node_types(db).get(node.type, {}) and model_of(db, node)["type_by_population"]:
            fit = population_type(db, int(pop))
            if fit and fit != node.type:   # порог перейдён — предупреждение руководителю (ТЗ 5.2)
                warnings.append({"code": "org.node.type_threshold", "suggested_type": fit,
                                 "message": f"При таком населении учреждению соответствует тип «{node_types(db)[fit]['title']['ru']}». Смена типа — решение руководителя."})
    if changed:
        db.flush()
        events.publish(db, events.Event("org.node.updated", {"changed": changed}, node.id, f"node:{node.id}"), actor)
    return node, warnings


def set_status(db: Session, actor: events.Actor, node_id: str, status: str, dependents: dict) -> Node:
    """Приостановить / вернуть / архивировать. Перед архивацией вызывающий показывает, что опирается на узел (ТЗ 5.3)."""
    node = get(db, node_id)
    if status == "archived" and any(dependents.values()):
        raise Conflict("org.node.has_dependents", "На узел опираются сотрудники или дочерние узлы. Сначала переведите их или архивируйте.", dependents=dependents)
    if node.status != status:
        old, node.status = node.status, status
        db.flush()
        events.publish(db, events.Event("org.node." + status, {"from": old}, node.id, f"node:{node.id}"), actor)
    return node


def children_active(db: Session, node_id: str) -> int:
    return len(list(db.scalars(select(Node.id).where(Node.parent_id == node_id, Node.status != "archived"))))


def tree(db: Session, ids: list[str] | None = None) -> list[Node]:
    q = select(Node).order_by(Node.created_at, Node.id)
    if ids is not None:
        q = q.where(Node.id.in_(ids))
    return list(db.scalars(q))
