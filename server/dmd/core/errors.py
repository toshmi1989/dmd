"""Ошибки предметной логики. Сообщение говорит, что случилось и что делать (ТЗ 8.2а); code — постоянный, для клиента и перевода."""


class DomainError(Exception):
    status = 400

    def __init__(self, code: str, message: str, **details):
        super().__init__(message)
        self.code, self.message, self.details = code, message, details


class NotFound(DomainError):
    status = 404


class Forbidden(DomainError):
    status = 403


class Unauthorized(DomainError):
    status = 401


class Conflict(DomainError):
    status = 409
