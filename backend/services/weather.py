"""Hourly weather from Open-Meteo (no API key), batched, parallel and cached."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from django.conf import settings
from django.core.cache import cache

from core.geo import LatLon
from core.risk import Weather
from services.errors import ExternalServiceError, UnprocessableRequestError
from services.http import get_json

SERVICE = "Open-Meteo"
CACHE_TTL_S = 1800
BATCH_SIZE = 100
MAX_WORKERS = 3
MM_PER_INCH = 25.4
CM_PER_INCH = 2.54
COORD_DECIMALS = 2  # ~1 km, finer than the forecast model grid
HOURLY_VARS = "wind_speed_10m,rain,showers,snowfall"

GridKey = tuple[float, float]


@dataclass(frozen=True)
class HourlySeries:
    """Hourly UTC series starting at `start`; one Weather per hour."""

    start: datetime
    hours: tuple[Weather, ...]

    def at(self, when: datetime) -> Weather:
        """Weather of the hour closest to `when`."""
        offset_h = (when.astimezone(UTC) - self.start).total_seconds() / 3600
        index = round(offset_h)
        if not 0 <= index < len(self.hours):
            raise UnprocessableRequestError(
                "The forecast does not cover the estimated arrival time", service=SERVICE
            )
        return self.hours[index]


def grid_key(point: LatLon) -> GridKey:
    return (round(point[0], COORD_DECIMALS), round(point[1], COORD_DECIMALS))


def _number(raw: Any, name: str) -> float:
    if raw is None:
        raise ExternalServiceError(f"Open-Meteo returned incomplete '{name}' data", service=SERVICE)
    return float(raw)


def _parse_series(entry: dict[str, Any]) -> HourlySeries:
    """Convert one Open-Meteo location block into a series in mph and inches per hour."""
    try:
        hourly = entry["hourly"]
        start = datetime.fromisoformat(hourly["time"][0]).replace(tzinfo=UTC)
        hours = tuple(
            Weather(
                wind_mph=round(_number(wind, "wind"), 1),
                rain_in_hr=round(
                    (_number(rain, "rain") + _number(shw, "showers")) / MM_PER_INCH, 3
                ),
                snow_in_hr=round(_number(snow, "snowfall") / CM_PER_INCH, 3),
            )
            for wind, rain, shw, snow in zip(
                hourly["wind_speed_10m"],
                hourly["rain"],
                hourly["showers"],
                hourly["snowfall"],
                strict=True,
            )
        )
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise ExternalServiceError(
            "Open-Meteo returned an unexpected format", service=SERVICE
        ) from exc
    return HourlySeries(start=start, hours=hours)


def _fetch_batch(points: Sequence[GridKey], start: date, end: date) -> list[HourlySeries]:
    params = {
        "latitude": ",".join(f"{lat:.2f}" for lat, _ in points),
        "longitude": ",".join(f"{lon:.2f}" for _, lon in points),
        "hourly": HOURLY_VARS,
        "wind_speed_unit": "mph",
        "timezone": "UTC",
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
    }
    body = get_json(
        SERVICE, f"{settings.OPEN_METEO_URL}/v1/forecast", params, ok_statuses=(200, 400)
    )
    if isinstance(body, dict) and body.get("error"):
        reason = body.get("reason", "request rejected")
        raise UnprocessableRequestError(f"Weather forecast unavailable: {reason}", service=SERVICE)
    entries = body if isinstance(body, list) else [body]
    if len(entries) != len(points):
        raise ExternalServiceError(
            "Open-Meteo returned the wrong number of locations", service=SERVICE
        )
    return [_parse_series(e) for e in entries]


def _chunks(items: list[GridKey], size: int) -> Iterable[list[GridKey]]:
    for i in range(0, len(items), size):
        yield items[i : i + size]


def fetch_series(points: Iterable[LatLon], start: date, end: date) -> dict[GridKey, HourlySeries]:
    """Hourly series for every distinct (rounded) point covering [start, end] UTC dates."""
    keys = sorted({grid_key(p) for p in points})
    cache_keys = {k: f"om:{k[0]}:{k[1]}:{start}:{end}" for k in keys}
    found: dict[GridKey, HourlySeries] = {}
    for key, cache_key in cache_keys.items():
        hit = cache.get(cache_key)
        if hit is not None:
            found[key] = hit
    missing = [k for k in keys if k not in found]
    if missing:
        batches = list(_chunks(missing, BATCH_SIZE))
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            results = list(pool.map(lambda b: _fetch_batch(b, start, end), batches))
        for batch, series_list in zip(batches, results, strict=True):
            for key, series in zip(batch, series_list, strict=True):
                found[key] = series
                cache.set(cache_keys[key], series, CACHE_TTL_S)
    return found


def date_window(times: Iterable[datetime]) -> tuple[date, date]:
    """Inclusive UTC date range that contains all `times`."""
    utc = [t.astimezone(UTC) for t in times]
    return min(utc).date(), max(utc).date()
