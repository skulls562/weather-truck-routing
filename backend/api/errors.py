"""Uniform JSON error envelope: ``{"error": {"code", "message", ...}}``."""

from __future__ import annotations

import logging
from typing import Any

from rest_framework import exceptions
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from services.errors import ServiceError

logger = logging.getLogger(__name__)


def _flatten(detail: Any, prefix: str = "") -> dict[str, str]:
    """Flatten DRF validation detail into ``{"origin.lat": "message"}``."""
    if isinstance(detail, dict):
        out: dict[str, str] = {}
        for key, value in detail.items():
            out.update(_flatten(value, f"{prefix}.{key}" if prefix else str(key)))
        return out
    if isinstance(detail, list):
        text = " ".join(str(d) if not isinstance(d, dict | list) else "invalid" for d in detail)
        return {prefix or "non_field_errors": text}
    return {prefix or "non_field_errors": str(detail)}


def exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    if isinstance(exc, ServiceError):
        if exc.status_code >= 500:
            logger.warning("%s failed: %s", exc.service or "service", exc.message)
        body: dict[str, Any] = {"code": exc.code, "message": exc.message}
        if exc.service:
            body["service"] = exc.service
        return Response({"error": body}, status=exc.status_code)
    if isinstance(exc, exceptions.ValidationError):
        fields = _flatten(exc.detail)
        return Response(
            {"error": {"code": "invalid_request", "message": "Invalid request", "fields": fields}},
            status=400,
        )
    response = drf_exception_handler(exc, context)
    if response is not None:
        message = str(response.data.get("detail", "Request failed"))
        response.data = {"error": {"code": exc.__class__.__name__.lower(), "message": message}}
    return response
