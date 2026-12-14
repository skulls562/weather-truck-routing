"""Hourly weather from MET Norway (api.met.no), used when Open-Meteo refuses us.

MET Norway gives one location per request, hourly for roughly the next 60 hours. Two
differences from Open-Meteo, both explicit approximations:
- no snowfall field: precipitation at or below ``SNOW_MAX_TEMP_C`` is treated as snow with a 10:1
  snow-to-liquid ratio, and above it as rain;
- the series stops at the first non-hourly step (the model switches to 6-hourly after ~60 h).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from django.conf import settings

from core.risk import Weather
from services.errors import ExternalServiceError
from services.http import get_json

SERVICE = "MET Norway"
MPS_TO_MPH = 2.23694
MM_PER_INCH = 25.4
SNOW_TO_LIQUID = 10.0
SNOW_MAX_TEMP_C = 0.5


def _hour(entry: dict[str, Any]) -> tuple[datetime, Weather]:
    data = entry["data"]
    details = data["instant"]["details"]
    liquid_mm = float(data["next_1_hours"]["details"]["precipitation_amount"])
    liquid_in = liquid_mm / MM_PER_INCH
    is_snow = float(details["air_temperature"]) <= SNOW_MAX_TEMP_C
    when = datetime.fromisoformat(entry["time"].replace("Z", "+00:00")).astimezone(UTC)
    weather = Weather(
        wind_mph=round(float(details["wind_speed"]) * MPS_TO_MPH, 1),
        rain_in_hr=0.0 if is_snow else round(liquid_in, 3),
        snow_in_hr=round(liquid_in * SNOW_TO_LIQUID, 3) if is_snow else 0.0,
    )
    return when, weather


def fetch_point(lat: float, lon: float) -> tuple[datetime, tuple[Weather, ...]]:
    """Consecutive hourly weather for one point, starting at the first hour MET returns."""
    params = {"lat": f"{lat:.4f}", "lon": f"{lon:.4f}"}
    body = get_json(
        SERVICE, f"{settings.METNO_URL}/weatherapi/locationforecast/2.0/compact", params
    )
    try:
        entries = body["properties"]["timeseries"]
        first, hours = None, []
        for entry in entries:
            if "next_1_hours" not in entry["data"]:
                break
            when, weather = _hour(entry)
            if first is None:
                first = when
            elif when != first + timedelta(hours=len(hours)):
                break
            hours.append(weather)
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise ExternalServiceError(
            "MET Norway returned an unexpected format", service=SERVICE
        ) from exc
    if first is None:
        raise ExternalServiceError("MET Norway returned no hourly data", service=SERVICE)
    return first, tuple(hours)
