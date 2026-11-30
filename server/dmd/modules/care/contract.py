"""Контракт модуля «Сопровождение» (care), версия 1: графики и учёт наблюдения во времени — патронаж, диспансерный учёт, беременные, прививки, выезды.

События: care.event_done {kind, code, risk, patient_id}; care.patronage_high_risk {patient_id, code}; care.dispensary_enrolled / care.dispensary_exited {patient_id, icd};
care.pregnancy_registered {patient_id, weeks, late}; care.pregnancy_delivered {patient_id}; care.vaccination_recorded {patient_id, vaccine, state}; care.outreach_done {node_id}.
Соседям функций не отдаёт.
"""
CONTRACT_VERSION = 1
