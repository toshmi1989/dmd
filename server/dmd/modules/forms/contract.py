"""Контракт модуля «Исполнитель форм», версия 1: чистые функции evaluate, applies, run; шкалы риска FINDRISC и SCORE2 (score_facts, findrisc, score2)."""
from .engine import applies, calc_fields, evaluate, run
from .scores import facts as score_facts, findrisc, score2

CONTRACT_VERSION = 1
__all__ = ["applies", "calc_fields", "evaluate", "run", "score_facts", "findrisc", "score2"]
