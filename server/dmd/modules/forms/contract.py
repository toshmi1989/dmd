"""Контракт модуля «Исполнитель форм», версия 1: чистые функции evaluate, applies, run; шкалы FINDRISC, SCORE2, CRB-65, Centor/McIsaac (score_facts и по функции на шкалу)."""
from .engine import applies, calc_fields, evaluate, run
from .scores import centor, crb65, facts as score_facts, findrisc, score2

CONTRACT_VERSION = 1
__all__ = ["applies", "calc_fields", "evaluate", "run", "score_facts", "findrisc", "score2", "crb65", "centor"]
