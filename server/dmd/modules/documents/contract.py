"""Контракт модуля «Документы и подписи», версия 1. Событие: documents.signed {kind, sha256, provider, trial}."""
from sqlalchemy.orm import Session

from . import service

CONTRACT_VERSION = 1


def _out(d) -> dict:
    return {"id": d.id, "kind": d.kind, "patient_id": d.patient_id, "visit_id": d.visit_id, "node_id": d.node_id, "content": d.content,
            "sha256": d.sha256, "signature": d.signature, "signed_at": d.signed_at.isoformat(), "intact": service.verify(d)}


def sign(db: Session, actor, *, kind: str, patient_id: str, visit_id: str | None, node_id: str, content: dict, signer_name: str) -> dict:
    return _out(service.sign(db, actor, kind=kind, patient_id=patient_id, visit_id=visit_id, node_id=node_id, content=content, signer_name=signer_name))


def get(db: Session, document_id: str) -> dict | None:
    from .models import Signed
    d = db.get(Signed, document_id)
    return _out(d) if d else None


def recent(db: Session, limit: int = 20) -> list[dict]:
    """Последние подписанные записи визита — тестовые документы для предпросмотра печатных форм."""
    from sqlalchemy import select

    from .models import Signed
    return [_out(d) for d in db.scalars(select(Signed).where(Signed.kind == "visit_record").order_by(Signed.signed_at.desc()).limit(limit))]


def of_patient(db: Session, patient_id: str) -> list[dict]:
    return [_out(d) for d in service.of_patient(db, patient_id)]
