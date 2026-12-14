"""Weather heat map along a trip corridor, for every forecast hour in one response."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from core.geo import (
    LatLon,
    bearing_deg,
    cumulative_miles,
    offset_point,
    point_at,
)
from core.risk import weather_intensity
from services import weather
from services.errors import UnprocessableRequestError

FORECAST_HOURS = 48  # slider range 0..48 inclusive
MAX_PATH_POINTS = 120
ALONG_TRACK_STEP_MI = 25.0
MAX_ALONG_TRACK_SAMPLES = 40
LATERAL_FRACTIONS = (-1.0, -0.5, 0.0, 0.5, 1.0)  # multiples of the corridor half-width
MIN_INTENSITY = 0.02  # keeps clear-sky points faintly visible


def floor_hour(when: datetime) -> datetime:
    return when.astimezone(UTC).replace(minute=0, second=0, microsecond=0)


def corridor_points(path: list[LatLon], half_width_mi: float) -> list[LatLon]:
    """Grid of points along `path` and to both sides of it (the heat-map sample sites)."""
    cum = cumulative_miles(path)
    total = cum[-1]
    count = min(MAX_ALONG_TRACK_SAMPLES, max(1, round(total / ALONG_TRACK_STEP_MI)))
    points: list[LatLon] = []
    for i in range(count + 1):
        here = point_at(path, cum, total * i / count)
        ahead = point_at(path, cum, min(total, total * i / count + 1.0))
        behind = point_at(path, cum, max(0.0, total * i / count - 1.0))
        heading = bearing_deg(behind, ahead)
        for fraction in LATERAL_FRACTIONS:
            if fraction == 0:
                points.append(here)
            else:
                side = 90 if fraction > 0 else 270
                points.append(
                    offset_point(here, (heading + side) % 360, abs(fraction) * half_width_mi)
                )
    return points


def build_heatmap(path: list[LatLon], start: datetime, half_width_mi: float) -> dict[str, Any]:
    """Intensity (0-1) per sample site for hours 0..48 after `start` (rounded down to the hour)."""
    if len(path) < 2 or len(path) > MAX_PATH_POINTS:
        raise UnprocessableRequestError(f"'path' needs between 2 and {MAX_PATH_POINTS} points")
    base = floor_hour(start)
    last = base + timedelta(hours=FORECAST_HOURS)
    sites = corridor_points(path, half_width_mi)
    series = weather.fetch_series(sites, base.date(), last.date())
    columns = [series[weather.grid_key(p)] for p in sites]
    frames = [
        [
            round(max(MIN_INTENSITY, weather_intensity(col.at(base + timedelta(hours=h)))), 3)
            for col in columns
        ]
        for h in range(FORECAST_HOURS + 1)
    ]
    return {
        "start": base.isoformat().replace("+00:00", "Z"),
        "hours": FORECAST_HOURS,
        "points": [[round(lat, 4), round(lon, 4)] for lat, lon in sites],
        "frames": frames,
    }
