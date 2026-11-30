"""Контракт модуля «Сеть», версия 1. Направления между учреждениями: консультация, госпитализация и выписка (ТЗ раздел 4, «Сеть»).

События: network.referral_sent {referral, kind, from_node, to_node, patient_id}; network.referral_moved {referral, kind, from, to, patient_id};
network.card_requested {referral, patient_id, documents}. Соседям функций не отдаёт.
"""
CONTRACT_VERSION = 1
