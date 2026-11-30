"""Контракт модуля «Заказы и результаты», версия 1.

Слушает: visits.orders_issued {visit_id, patient_id, orders: [{kind, code, reason}]} — создаёт назначения к исполнению.
События: orders.created, orders.collected, orders.resulted, orders.confirmed, orders.reviewed.
"""
CONTRACT_VERSION = 1
