"""Shared HTTP session with retries, timeouts and uniform error mapping."""

from __future__ import annotations

from typing import Any

import requests
from django.conf import settings
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from services.errors import ExternalServiceError

# 429 is not retried: waiting out a rate limit is slower than using the fallback weather provider.
_RETRY_STATUSES = (500, 502, 503, 504)


def _build_session(retries: int) -> requests.Session:
    retry = Retry(
        total=retries,
        backoff_factor=0.6,
        status_forcelist=_RETRY_STATUSES,
        allowed_methods=("GET",),
        respect_retry_after_header=True,
        raise_on_status=False,
    )
    session = requests.Session()
    session.headers["User-Agent"] = settings.HTTP_USER_AGENT
    adapter = HTTPAdapter(max_retries=retry, pool_maxsize=8)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


_session = _build_session(settings.HTTP_RETRIES)
_session_fail_fast = _build_session(0)  # for a primary provider that has a fallback


def get_json(
    service: str,
    url: str,
    params: dict[str, Any] | None = None,
    *,
    ok_statuses: tuple[int, ...] = (200,),
    fail_fast: bool = False,
    timeout_s: float | None = None,
) -> Any:
    """GET `url` and decode JSON, raising ExternalServiceError on any failure.

    Statuses listed in `ok_statuses` are decoded and returned so that callers can read
    a service-specific error body (e.g. OSRM answers 400 with a ``NoRoute`` code).
    `fail_fast` skips network retries and `timeout_s` overrides the default timeout; both are for
    callers that have a fallback and would rather switch than wait.
    """
    session = _session_fail_fast if fail_fast else _session
    try:
        response = session.get(url, params=params, timeout=timeout_s or settings.HTTP_TIMEOUT_S)
    except requests.Timeout as exc:
        raise ExternalServiceError(f"{service} timed out", service=service) from exc
    except requests.RequestException as exc:
        raise ExternalServiceError(f"{service} is unreachable", service=service) from exc
    if response.status_code not in ok_statuses:
        detail = (
            "rate limit reached" if response.status_code == 429 else f"HTTP {response.status_code}"
        )
        raise ExternalServiceError(f"{service} request failed ({detail})", service=service)
    try:
        return response.json()
    except ValueError as exc:
        raise ExternalServiceError(f"{service} returned invalid JSON", service=service) from exc
