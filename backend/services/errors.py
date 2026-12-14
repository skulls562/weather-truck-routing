"""Errors raised by the service layer and mapped to JSON responses by the API."""

from __future__ import annotations


class ServiceError(Exception):
    """Base class: carries a stable `code`, an HTTP status and a user-facing message."""

    status_code = 500
    code = "internal_error"

    def __init__(self, message: str, *, service: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.service = service


class ExternalServiceError(ServiceError):
    """A third-party API (routing, geocoding, weather) failed or answered unusably."""

    status_code = 502
    code = "upstream_error"


class UnprocessableRequestError(ServiceError):
    """The request is well-formed but cannot be satisfied (no route, no forecast...)."""

    status_code = 422
    code = "unprocessable"
