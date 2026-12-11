"""Контракт модуля «Сопровождение» (care), версия 1: графики и учёт наблюдения во времени — патронаж, диспансерный учёт, беременные, прививки, выезды.

События: care.event_done {kind, code, risk, patient_id}; care.patronage_high_risk {patient_id, code}; care.dispensary_enrolled / care.dispensary_exited {patient_id, icd};
care.pregnancy_registered {patient_id, weeks, late}; care.pregnancy_delivered {patient_id}; care.vaccination_recorded {patient_id, vaccine, state}; care.outreach_done {node_id}.
Функции: dispensary_of(db, patient_id) — действующий диспансерный учёт пациента.
"""
CONTRACT_VERSION = 1


def dispensary_of(db, patient_id: str) -> list[dict]:
    """Действующий диспансерный учёт пациента: по каким заболеваниям он наблюдается (для подсказки типа обращения)."""
    from sqlalchemy import select
    from .models import Dispensary
    return [{"icd": d.icd, "nosology": d.nosology} for d in db.scalars(select(Dispensary).where(Dispensary.patient_id == patient_id, Dispensary.state == "active"))]
