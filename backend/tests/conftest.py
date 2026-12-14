"""Fake OSRM, Open-Meteo and Nominatim servers built on `responses` (no network)."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse, urlsplit

import pytest
import responses
from django.core.cache import cache
from rest_framework.test import APIClient

from core.geo import LatLon, haversine_mi

OSRM_RE = re.compile(r"https://router\.project-osrm\.org/route/v1/driving/.*")
METEO_RE = re.compile(r"https://api\.open-meteo\.com/v1/forecast.*")
NOMINATIM_RE = re.compile(r"https://nominatim\.openstreetmap\.org/search.*")
METERS_PER_MILE = 1609.344

WeatherFn = Callable[[float, float, datetime], tuple[float, float, float, float]]


def calm(_lat: float, _lon: float, _when: datetime) -> tuple[float, float, float, float]:
    """(wind mph, rain mm, showers mm, snow cm) for a quiet day."""
    return (5.0, 0.0, 0.0, 0.0)


def line(lat: float, lon_from: float, lon_to: float, steps: int = 60) -> list[LatLon]:
    return [(lat, lon_from + (lon_to - lon_from) * i / steps) for i in range(steps + 1)]


def segment(a: LatLon, b: LatLon, steps: int = 30) -> list[LatLon]:
    return [
        (a[0] + (b[0] - a[0]) * i / steps, a[1] + (b[1] - a[1]) * i / steps)
        for i in range(steps + 1)
    ]


def osrm_route(path: list[LatLon], speed_mph: float = 55.0) -> dict[str, Any]:
    miles = sum(haversine_mi(a, b) for a, b in zip(path, path[1:], strict=False))
    return {
        "distance": miles * METERS_PER_MILE,
        "duration": miles / speed_mph * 3600,
        "geometry": {"type": "LineString", "coordinates": [[lon, lat] for lat, lon in path]},
    }


class FakeWorld:
    """Mutable description of what the fake external services answer."""

    def __init__(self) -> None:
        self.routes: list[list[LatLon]] = [line(41.0, -90.0, -84.0)]
        self.weather: WeatherFn = calm
        self.via_enabled = True
        self.places: list[dict[str, str]] = [
            {"display_name": "Chicago, Illinois, United States", "lat": "41.8", "lon": "-87.6"}
        ]
        self.osrm_status = 200
        self.osrm_code = "Ok"
        self.meteo_status = 200
        self.meteo_error: dict[str, Any] | None = None

    # -- OSRM -----------------------------------------------------------------
    def osrm(self, request: Any) -> tuple[int, dict[str, str], str]:
        waypoints = unquote(urlsplit(request.url).path).split("/driving/")[1].split(";")
        if self.osrm_status != 200 or self.osrm_code != "Ok":
            body = {"code": self.osrm_code, "message": "fake"}
            return self.osrm_status, {}, json.dumps(body)
        if len(waypoints) == 3:  # a via-point request
            if not self.via_enabled:
                return 400, {}, json.dumps({"code": "NoRoute"})
            lon_v, lat_v = (float(x) for x in waypoints[1].split(","))
            first = self.routes[0]
            path = segment(first[0], (lat_v, lon_v)) + segment((lat_v, lon_v), first[-1])
            return 200, {}, json.dumps({"code": "Ok", "routes": [osrm_route(path)]})
        routes = [osrm_route(p) for p in self.routes]
        return 200, {}, json.dumps({"code": "Ok", "routes": routes})

    # -- Open-Meteo -----------------------------------------------------------
    def meteo(self, request: Any) -> tuple[int, dict[str, str], str]:
        if self.meteo_error:
            return 400, {}, json.dumps(self.meteo_error)
        q = parse_qs(urlparse(request.url).query)
        lats = [float(x) for x in q["latitude"][0].split(",")]
        lons = [float(x) for x in q["longitude"][0].split(",")]
        start = date.fromisoformat(q["start_date"][0])
        end = date.fromisoformat(q["end_date"][0])
        first = datetime(start.year, start.month, start.day, tzinfo=UTC)
        count = ((end - start).days + 1) * 24
        times = [first + timedelta(hours=h) for h in range(count)]
        blocks = []
        for lat, lon in zip(lats, lons, strict=True):
            vals = [self.weather(lat, lon, t) for t in times]
            blocks.append(
                {
                    "latitude": lat,
                    "longitude": lon,
                    "hourly": {
                        "time": [t.strftime("%Y-%m-%dT%H:%M") for t in times],
                        "wind_speed_10m": [v[0] for v in vals],
                        "rain": [v[1] for v in vals],
                        "showers": [v[2] for v in vals],
                        "snowfall": [v[3] for v in vals],
                    },
                }
            )
        body: Any = blocks if len(blocks) > 1 else blocks[0]
        return self.meteo_status, {}, json.dumps(body)

    def nominatim(self, _request: Any) -> tuple[int, dict[str, str], str]:
        return 200, {}, json.dumps(self.places)


@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    cache.clear()


@pytest.fixture
def world():
    fake = FakeWorld()
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        mock.add_callback(responses.GET, OSRM_RE, callback=fake.osrm)
        mock.add_callback(responses.GET, METEO_RE, callback=fake.meteo)
        mock.add_callback(responses.GET, NOMINATIM_RE, callback=fake.nominatim)
        fake.mock = mock  # type: ignore[attr-defined]
        yield fake


@pytest.fixture
def client() -> APIClient:
    return APIClient()


def calls_to(world: FakeWorld, host: str) -> int:
    return sum(1 for c in world.mock.calls if host in c.request.url)  # type: ignore[attr-defined]
