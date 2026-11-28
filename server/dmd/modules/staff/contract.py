"""Контракт модуля «Штат», версия 1.

События: staff.plan.saved; staff.person.created;
  staff.assignment.proposed, .rejected, .end_proposed;
  staff.assignment.approved {assignment_id, person_id, person_name, login_hint, post, role_code, scope_node_id};
  staff.assignment.ended {assignment_id, person_id, end_date}.
"""
from sqlalchemy.orm import Session

from . import service

CONTRACT_VERSION = 1


def dependents(db: Session, node_id: str) -> dict:
    return service.dependents(db, node_id)
