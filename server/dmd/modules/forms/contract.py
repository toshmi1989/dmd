"""Контракт модуля «Исполнитель форм», версия 1: чистые функции evaluate, applies, run."""
from .engine import applies, calc_fields, evaluate, run

CONTRACT_VERSION = 1
__all__ = ["applies", "calc_fields", "evaluate", "run"]
