"""Geocoding through Nominatim (OpenStreetMap), cached and rate-limited to 1 req/s."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from hashlib import sha256

from django.conf import settings
from django.core.cache import cache

from core.models import Location
from services.errors import UnprocessableRequestError
from services.http import get_json

SERVICE = "Nominatim"
CACHE_TTL_S = 24 * 3600
_throttle_lock = threading.Lock()
_last_call = 0.0


@dataclass(frozen=True)
class Place:
    label: str
    lat: float
    lon: float


def _wait_for_slot() -> None:
    """Block until at least NOMINATIM_MIN_INTERVAL_S has passed since the last call."""
    global _last_call  # noqa: PLW0603 - process-wide throttle state
    with _throttle_lock:
        delay = _last_call + settings.NOMINATIM_MIN_INTERVAL_S - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        _last_call = time.monotonic()


def _parse(items: list[dict[str, str]]) -> list[Place]:
    return [Place(i["display_name"], float(i["lat"]), float(i["lon"])) for i in items]


def search(query: str, limit: int = 5) -> list[Place]:
    """Places matching `query` (cached by normalized text)."""
    text = " ".join(query.split())
    key = (
        "geocode:"
        + sha256(f"{settings.GEOCODE_COUNTRIES}|{limit}|{text.lower()}".encode()).hexdigest()
    )
    cached: list[Place] | None = cache.get(key)
    if cached is not None:
        return cached
    _wait_for_slot()
    params = {"q": text, "format": "jsonv2", "limit": limit, "addressdetails": 0}
    if settings.GEOCODE_COUNTRIES:
        params["countrycodes"] = settings.GEOCODE_COUNTRIES
    items = get_json(SERVICE, f"{settings.NOMINATIM_URL}/search", params)
    places = _parse(items)
    cache.set(key, places, CACHE_TTL_S)
    return places


def resolve(value: Location | str) -> Location:
    """Turn a free-text place name into a Location (coordinates pass through)."""
    if isinstance(value, Location):
        return value
    places = search(value, limit=1)
    if not places:
        raise UnprocessableRequestError(f"Could not find a location for '{value}'")
    first = places[0]
    return Location(first.lat, first.lon, first.label)
