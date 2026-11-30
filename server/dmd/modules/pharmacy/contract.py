"""Контракт модуля «Аптека», версия 1.

Слушает: visits.rx_issued {visit_id, patient_id, rx: [{code, dose, line, freq, days}]} — создаёт электронные рецепты к отпуску.
События: pharmacy.rx_dispensed, pharmacy.received, pharmacy.written_off, pharmacy.requisition.created / approved / rejected / issued.
"""
CONTRACT_VERSION = 1
