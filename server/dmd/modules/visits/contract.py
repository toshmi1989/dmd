"""Контракт модуля «Визит», версия 1.

События: visits.created; visits.stage_changed {from, to, branched, notify}; visits.form_done, visits.form_refused {form, version};
visits.history_seen {cards}. Подписание публикует documents.signed модуля «Документы».
"""
CONTRACT_VERSION = 1
