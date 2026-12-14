"""MET Norway parsing and the Open-Meteo -> MET Norway fallback (network mocked)."""

from datetime import UTC, date, datetime, timedelta

import pytest
import responses
from django.core.cache import cache

from services import weather, weather_metno

MET = "https://api.met.no/weatherapi/locationforecast/2.0/compact"
OPEN_METEO = "https://api.open-meteo.com/v1/forecast"
T0 = datetime(2026, 12, 15, 6, tzinfo=UTC)


def entry(when: datetime, *, wind_ms=10.0, temp=5.0, precip_mm=2.54, hourly=True):
    data = {"instant": {"details": {"wind_speed": wind_ms, "air_temperature": temp}}}
    if hourly:
        data["next_1_hours"] = {"details": {"precipitation_amount": precip_mm}}
    return {"time": when.strftime("%Y-%m-%dT%H:%M:%SZ"), "data": data}


def body(entries):
    return {"properties": {"timeseries": entries}}


@responses.activate
def test_rain_is_converted_to_mph_and_inches():
    responses.add(responses.GET, MET, json=body([entry(T0, wind_ms=10, temp=5, precip_mm=2.54)]))
    first, hours = weather_metno.fetch_point(41.88, -87.63)
    assert first == T0
    assert hours[0].wind_mph == pytest.approx(22.4, abs=0.05)
    assert hours[0].rain_in_hr == pytest.approx(0.1)
    assert hours[0].snow_in_hr == 0.0


@responses.activate
def test_cold_precipitation_becomes_snow_at_ten_to_one():
    responses.add(responses.GET, MET, json=body([entry(T0, temp=-3, precip_mm=2.54)]))
    _, hours = weather_metno.fetch_point(45.0, -93.0)
    assert hours[0].rain_in_hr == 0.0
    assert hours[0].snow_in_hr == pytest.approx(1.0)


@responses.activate
def test_series_stops_at_the_first_non_hourly_step():
    entries = [
        entry(T0),
        entry(T0 + timedelta(hours=1)),
        entry(T0 + timedelta(hours=7), hourly=False),
        entry(T0 + timedelta(hours=8)),
    ]
    responses.add(responses.GET, MET, json=body(entries))
    _, hours = weather_metno.fetch_point(41.0, -87.0)
    assert len(hours) == 2


@responses.activate
def test_open_meteo_failure_falls_back_and_is_remembered():
    cache.clear()
    responses.add(responses.GET, OPEN_METEO, status=429)
    responses.add(responses.GET, MET, json=body([entry(T0 + timedelta(hours=h)) for h in range(5)]))
    day = date(2026, 12, 15)
    first = weather.fetch_series([(41.88, -87.63)], day, day)
    series = first[weather.grid_key((41.88, -87.63))]
    assert series.start == T0 and len(series.hours) == 5
    open_meteo_calls = sum(1 for c in responses.calls if "open-meteo" in c.request.url)
    # a different point is fetched straight from MET Norway: Open-Meteo is skipped for a while
    weather.fetch_series([(40.0, -88.0)], day, day)
    assert sum(1 for c in responses.calls if "open-meteo" in c.request.url) == open_meteo_calls


@responses.activate
def test_unexpected_met_format_is_an_upstream_error():
    responses.add(responses.GET, MET, json={"properties": {}})
    with pytest.raises(Exception, match="unexpected format"):
        weather_metno.fetch_point(41.0, -87.0)


@responses.activate
def test_a_flaky_met_point_is_retried_before_giving_up():
    cache.clear()
    responses.add(responses.GET, OPEN_METEO, status=429)
    responses.add(responses.GET, MET, status=503)
    responses.add(responses.GET, MET, json=body([entry(T0 + timedelta(hours=h)) for h in range(3)]))
    day = date(2026, 12, 15)
    series = weather.fetch_series([(41.5, -87.5)], day, day)
    assert len(series[weather.grid_key((41.5, -87.5))].hours) == 3
    assert sum(1 for c in responses.calls if "api.met.no" in c.request.url) == 2
