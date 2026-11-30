"""Контракт модуля «Кабинет пациента», версия 1.

Слушает: bookings.created / cancelled / no_show, visits.stage_changed, orders.reviewed / rejected, pharmacy.rx_dispensed (в событиях есть patient_id) —
создаёт уведомления пациентам, у которых есть кабинет. События: cabinet.registered, cabinet.telegram_linked.
"""
CONTRACT_VERSION = 1
