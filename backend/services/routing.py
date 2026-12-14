"""Road routing through the public OSRM demo server (cached)."""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.core.cache import cache

from core.geo import LatLon
from core.models import RawRoute
from services.errors import ExternalServiceError, UnprocessableRequestError
from services.http import get_json

SERVICE = "OSRM"
METERS_PER_MILE = 1609.344
CACHE_TTL_S = 3600
MAX_ALTERNATIVES = 3


def _coords_param(points: list[LatLon]) -> str:
    return ";".join(f"{lon:.5f},{lat:.5f}" for lat, lon in points)


def _parse_route(item: dict[str, Any], source: str) -> RawRoute:
    try:
        path = tuple((lat, lon) for lon, lat in item["geometry"]["coordinates"])
        return RawRoute(
            distance_mi=float(item["distance"]) / METERS_PER_MILE,
            duration_s=float(item["duration"]),
            path=path,
            source=source,
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ExternalServiceError(
            "OSRM returned an unexpected route format", service=SERVICE
        ) from exc


def fetch_routes(points: list[LatLon], alternatives: int = MAX_ALTERNATIVES) -> list[RawRoute]:
    """Routes through `points` in order; the first is OSRM's preferred one.

    Extra entries are OSRM's own alternatives (only returned when the network offers
    them). Results are cached because the demo server is rate limited.
    """
    key = f"osrm:{alternatives}:{_coords_param(points)}"
    cached: list[RawRoute] | None = cache.get(key)
    if cached is not None:
        return cached
    url = f"{settings.OSRM_URL}/route/v1/driving/{_coords_param(points)}"
    params = {
        "alternatives": alternatives,
        "overview": "full",
        "geometries": "geojson",
        "steps": "false",
    }
    body = get_json(SERVICE, url, params, ok_statuses=(200, 400))
    code = body.get("code")
    if code in ("NoRoute", "NoSegment"):
        raise UnprocessableRequestError(
            "No drivable route was found between those locations", service=SERVICE
        )
    if code != "Ok" or not body.get("routes"):
        raise ExternalServiceError(
            f"OSRM could not compute the route ({code or 'unknown error'})", service=SERVICE
        )
    routes = [_parse_route(item, "osrm") for item in body["routes"]]
    cache.set(key, routes, CACHE_TTL_S)
    return routes
