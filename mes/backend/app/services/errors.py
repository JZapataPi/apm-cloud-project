"""Domain errors raised by the service layer, mapped to HTTP responses in app.main."""

from __future__ import annotations


class DomainError(Exception):
    """Business rule violation with a Spanish, user-facing message."""

    status_code = 400

    def __init__(self, detail: str, status_code: int | None = None) -> None:
        super().__init__(detail)
        self.detail = detail
        if status_code is not None:
            self.status_code = status_code


class NotFoundError(DomainError):
    status_code = 404


class ConflictError(DomainError):
    status_code = 409
