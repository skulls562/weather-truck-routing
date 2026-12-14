"""Geocoding with Open-Meteo first, then Photon, then Nominatim (OpenStreetMap), cached.

Nominatim and Photon were unreachable or blocked from a shared cloud IP (Render), while the
Open-Meteo geocoder answers, so it goes first. Nominatim calls stay rate-limited to 1 req/s.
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
OPEN_METEO_SERVICE = "Open-Meteo geocoding"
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


US_STATES = {
    "AL": "Alabama",
    "AK": "Alaska",
    "AZ": "Arizona",
    "AR": "Arkansas",
    "CA": "California",
    "CO": "Colorado",
    "CT": "Connecticut",
    "DE": "Delaware",
    "FL": "Florida",
    "GA": "Georgia",
    "HI": "Hawaii",
    "ID": "Idaho",
    "IL": "Illinois",
    "IN": "Indiana",
    "IA": "Iowa",
    "KS": "Kansas",
    "KY": "Kentucky",
    "LA": "Louisiana",
    "ME": "Maine",
    "MD": "Maryland",
    "MA": "Massachusetts",
    "MI": "Michigan",
    "MN": "Minnesota",
    "MS": "Mississippi",
    "MO": "Missouri",
    "MT": "Montana",
    "NE": "Nebraska",
    "NV": "Nevada",
    "NH": "New Hampshire",
    "NJ": "New Jersey",
    "NM": "New Mexico",
    "NY": "New York",
    "NC": "North Carolina",
    "ND": "North Dakota",
    "OH": "Ohio",
    "OK": "Oklahoma",
    "OR": "Oregon",
    "PA": "Pennsylvania",
    "RI": "Rhode Island",
    "SC": "South Carolina",
    "SD": "South Dakota",
    "TN": "Tennessee",
    "TX": "Texas",
    "UT": "Utah",
    "VT": "Vermont",
    "VA": "Virginia",
    "WA": "Washington",
    "WV": "West Virginia",
    "WI": "Wisconsin",
    "WY": "Wyoming",
    "DC": "District of Columbia",
}


def _matches_region(result: dict[str, Any], region: str) -> bool:
    admin = str(result.get("admin1", "")).lower()
    wanted = US_STATES.get(region.upper(), region).lower()
    return admin == wanted


def _search_open_meteo(text: str, limit: int) -> list[Place]:
    """Search by place name only: "Chicago, IL" is split into a name and a region."""
    name, _, region = (part.strip() for part in text.partition(","))
    params: dict[str, str | int] = {"name": name, "count": 10, "language": "en", "format": "json"}
    countries = [c for c in settings.GEOCODE_COUNTRIES.split(",") if c.strip()]
    if len(countries) == 1:
        params["countryCode"] = countries[0].strip().upper()
    payload = get_json(OPEN_METEO_SERVICE, f"{settings.OPEN_METEO_GEOCODING_URL}/v1/search", params)
    results: list[dict[str, Any]] = payload.get("results", [])
    if region:
        results = [r for r in results if _matches_region(r, region)] or results
    places = []
    for r in results[:limit]:
        label = ", ".join(str(r[k]) for k in ("name", "admin1", "country") if r.get(k))
        places.append(Place(label, float(r["latitude"]), float(r["longitude"])))
    return places


_PROVIDERS = {
    "open_meteo": _search_open_meteo,
    "photon": _search_photon,
    "nominatim": _search_nominatim,
}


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
