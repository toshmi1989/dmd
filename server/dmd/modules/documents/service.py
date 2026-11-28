"""Документы и подписи (ТЗ 3.3). Подпись — ЭЦП; на первом этапе симулируется (решение заказчика).

Поставщик подписи заменяем: `simulated` сейчас, настоящая ЭЦП позже — остальной код не меняется.
Правила симуляции: документ всё равно фиксируется хэшем и неизменяем; подпись хранит признак «пробная»;
после подключения настоящей ЭЦП пробные подписи настоящими не становятся.
"""
import hashlib
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from dmd.core import clock, events
from dmd.core.db import new_id

from .models import Signed


class SimulatedSigner:
    code = "simulated"

    def sign(self, digest: str, signer_id: str, signer_name: str) -> dict:
        return {"provider": self.code, "trial": True, "signer_account_id": signer_id, "signer_name": signer_name, "digest": digest,
                "note": {"ru": "Пробная подпись, юридической силы не имеет", "uz": "Sinov imzosi — yuridik kuchga ega emas"}}


SIGNER = SimulatedSigner()


def fingerprint(content: dict) -> str:
    return hashlib.sha256(json.dumps(content, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()


def sign(db: Session, actor: events.Actor, *, kind: str, patient_id: str, visit_id: str | None, node_id: str, content: dict, signer_name: str) -> Signed:
    digest = fingerprint(content)
    doc = Signed(id=new_id(), kind=kind, patient_id=patient_id, visit_id=visit_id, node_id=node_id, content=content, sha256=digest,
                 signature=SIGNER.sign(digest, actor.account_id, signer_name), signed_by=actor.account_id, signed_at=clock.now())
    db.add(doc)
    db.flush()
    events.publish(db, events.Event("documents.signed", {"kind": kind, "sha256": digest, "provider": SIGNER.code, "trial": True}, node_id, f"document:{doc.id}"), actor)
    return doc


def of_patient(db: Session, patient_id: str, kind: str = "visit_record") -> list[Signed]:
    """От старого к новому: так врач листает историю (ТЗ 7.1 А)."""
    return list(db.scalars(select(Signed).where(Signed.patient_id == patient_id, Signed.kind == kind).order_by(Signed.signed_at, Signed.id)))


def verify(doc: Signed) -> bool:
    return fingerprint(doc.content) == doc.sha256
