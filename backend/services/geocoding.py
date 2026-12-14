"""Geocoding with Photon first and Nominatim (OpenStreetMap) as fallback, cached.

Nominatim blocks many shared cloud IPs, so Photon (also OpenStreetMap data, no key) is tried first.
Nominatim calls stay rate-limited to 1 req/s.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from hashlib import sha256
from typing import Any

from django.conf import settings
from django.core.cache import cache

from core.models import Location
from services.errors import ExternalServiceError, UnprocessableRequestError
from services.http import get_json

SERVICE = "Nominatim"
PHOTON_SERVICE = "Photon"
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


def _parse_photon(payload: Any, countries: str) -> list[Place]:
    allowed = {c.strip().upper() for c in countries.split(",") if c.strip()}
    places: list[Place] = []
    for feature in payload.get("features", []):
        props = feature["properties"]
        if allowed and str(props.get("countrycode", "")).upper() not in allowed:
            continue
        lon, lat = feature["geometry"]["coordinates"]
        label = ", ".join(str(props[k]) for k in ("name", "state", "country") if props.get(k))
        if label:
            places.append(Place(label, float(lat), float(lon)))
    return places


def _search_photon(text: str, limit: int) -> list[Place]:
    params: dict[str, str | int] = {"q": text, "limit": limit * 3, "lang": "en"}
    payload = get_json(PHOTON_SERVICE, f"{settings.PHOTON_URL}/api/", params)
    return _parse_photon(payload, settings.GEOCODE_COUNTRIES)[:limit]


def _search_nominatim(text: str, limit: int) -> list[Place]:
    _wait_for_slot()
    params = {"q": text, "format": "jsonv2", "limit": limit, "addressdetails": 0}
    if settings.GEOCODE_COUNTRIES:
        params["countrycodes"] = settings.GEOCODE_COUNTRIES
    return _parse(get_json(SERVICE, f"{settings.NOMINATIM_URL}/search", params))


_PROVIDERS = {"photon": _search_photon, "nominatim": _search_nominatim}


def search(query: str, limit: int = 5) -> list[Place]:
    """Places matching `query` (cached by normalized text); providers are tried in order."""
    text = " ".join(query.split())
    key = (
        "geocode:"
        + sha256(f"{settings.GEOCODE_COUNTRIES}|{limit}|{text.lower()}".encode()).hexdigest()
    )
    cached: list[Place] | None = cache.get(key)
    if cached is not None:
        return cached
    failures: list[str] = []
    for name in settings.GEOCODERS:
        try:
            places = _PROVIDERS[name](text, limit)
        except ExternalServiceError as exc:
            failures.append(exc.message)
            continue
        if places:
            cache.set(key, places, CACHE_TTL_S)
            return places
        failures.append(f"{name}: no results")
    if all("no results" in f for f in failures):
        return []
    raise ExternalServiceError("Geocoding failed. " + "; ".join(failures), service="Geocoding")


def resolve(value: Location | str) -> Location:
    """Turn a free-text place name into a Location (coordinates pass through)."""
    if isinstance(value, Location):
        return value
    places = search(value, limit=1)
    if not places:
        raise UnprocessableRequestError(f"Could not find a location for '{value}'")
    first = places[0]
    return Location(first.lat, first.lon, first.label)
