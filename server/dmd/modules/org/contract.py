"""Контракт модуля «Оргструктура», версия 1. Соседи видят только это.

События: org.node.created, org.node.updated, org.node.suspended, org.node.active, org.node.archived.
"""
from sqlalchemy.orm import Session

from . import service

CONTRACT_VERSION = 1


def ancestors(db: Session, node_id: str) -> list[str]:
    return service.ancestors(db, node_id)


def subtree(db: Session, node_id: str) -> list[str]:
    return service.subtree(db, node_id)


def node_info(db: Session, node_id: str) -> dict:
    n = service.get(db, node_id)
    return {"id": n.id, "type": n.type, "name": n.name, "status": n.status, "params": dict(n.params), "parent_id": n.parent_id}


def model_info(db: Session, node_id: str) -> dict:
    """Модель узла (code) и флаги: type_by_population, whole_rates_only, teams."""
    return service.model_of(db, service.get(db, node_id))


def node_types(db: Session) -> dict:
    return service.node_types(db)


def node_type_info(db: Session, node_type: str) -> dict:
    return service.node_types(db).get(node_type, {})


def nodes_of_type(db: Session, types: list[str]) -> list[dict]:
    """Активные узлы нужных типов (например, поликлиники) с путём до корня — для выбора учреждения прикрепления."""
    from sqlalchemy import select

    from .models import Node
    out = []
    for n in db.scalars(select(Node).where(Node.type.in_(types), Node.status == "active").order_by(Node.name)):
        out.append({"id": n.id, "name": n.name, "type": n.type, "path": [service.get(db, a).name for a in reversed(service.ancestors(db, n.id)[1:])]})
    return out
