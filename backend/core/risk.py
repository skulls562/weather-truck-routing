"""Weather risk rules for a single checkpoint (pure, no Django).

Bands are half-open ``[low, high)``: a value sitting exactly on a shared boundary
(e.g. 25 mph, 0.25 in/hr) takes the *higher* level, the conservative reading of the
published ranges. The top cut-off follows the statement literally: wind >= 55 mph is
No Travel, while rain > 1.00 in/hr and snow > 3.0 in/hr are No Travel (the values 1.00
and 3.0 themselves are still Severe).
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from enum import IntEnum


class RiskLevel(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return _LABELS[self]


_LABELS = {
    RiskLevel.LOW: "Low",
    RiskLevel.MODERATE: "Moderate",
    RiskLevel.HIGH: "High",
    RiskLevel.SEVERE: "Severe",
    RiskLevel.NO_TRAVEL: "No Travel",
}

# Lower bounds of Moderate, High and Severe; then the No Travel cut-off.
WIND_CUTS_MPH = (25.0, 35.0, 45.0)
WIND_NO_TRAVEL_MPH = 55.0  # inclusive
RAIN_CUTS_IN_HR = (0.10, 0.25, 0.50)
RAIN_NO_TRAVEL_IN_HR = 1.00  # exclusive
SNOW_CUTS_IN_HR = (0.5, 1.0, 2.0)
SNOW_NO_TRAVEL_IN_HR = 3.0  # exclusive

SEVERE_WIND_MPH = 45.0
HEAVY_LOAD_LB = 30_000
VERY_HEAVY_LOAD_LB = 40_000
MODERATE_WIND_LOAD_RULE_MPH = 35.0


@dataclass(frozen=True)
class Weather:
    wind_mph: float
    rain_in_hr: float
    snow_in_hr: float


@dataclass(frozen=True)
class CheckpointRisk:
    level: RiskLevel
    wind: RiskLevel
    rain: RiskLevel
    snow: RiskLevel
    load_rule: str | None  # explanation when a cargo-weight rule raised the wind level
    driver: str | None  # "wind" | "rain" | "snow" | None when everything is Low


def wind_level(mph: float) -> RiskLevel:
    if mph >= WIND_NO_TRAVEL_MPH:
        return RiskLevel.NO_TRAVEL
    return RiskLevel(bisect_right(WIND_CUTS_MPH, mph))


def rain_level(in_per_hr: float) -> RiskLevel:
    if in_per_hr > RAIN_NO_TRAVEL_IN_HR:
        return RiskLevel.NO_TRAVEL
    return RiskLevel(bisect_right(RAIN_CUTS_IN_HR, in_per_hr))


def snow_level(in_per_hr: float) -> RiskLevel:
    if in_per_hr > SNOW_NO_TRAVEL_IN_HR:
        return RiskLevel.NO_TRAVEL
    return RiskLevel(bisect_right(SNOW_CUTS_IN_HR, in_per_hr))


def load_rule(mph: float, load_lb: float) -> tuple[RiskLevel, str] | None:
    """Cargo-weight rule for the wind level, if one applies."""
    if mph >= WIND_NO_TRAVEL_MPH:
        return RiskLevel.NO_TRAVEL, "Wind of 55 mph or more: no travel with any load"
    if mph >= SEVERE_WIND_MPH and load_lb > HEAVY_LOAD_LB:
        return (
            RiskLevel.NO_TRAVEL,
            f"Wind 45-54 mph with a load over {HEAVY_LOAD_LB:,} lb: no travel",
        )
    if mph >= MODERATE_WIND_LOAD_RULE_MPH and load_lb > VERY_HEAVY_LOAD_LB:
        return (
            RiskLevel.SEVERE,
            f"Wind 35-44 mph with a load over {VERY_HEAVY_LOAD_LB:,} lb: severe",
        )
    return None


def assess(weather: Weather, load_lb: float) -> CheckpointRisk:
    """Risk of a checkpoint: the worst of wind, rain and snow after the load rules."""
    base_wind = wind_level(weather.wind_mph)
    rule = load_rule(weather.wind_mph, load_lb)
    wind = max(base_wind, rule[0]) if rule else base_wind
    applied = rule[1] if rule and rule[0] > base_wind else None
    rain = rain_level(weather.rain_in_hr)
    snow = snow_level(weather.snow_in_hr)
    level = max(wind, rain, snow)
    driver = next(
        (name for name, lv in (("wind", wind), ("rain", rain), ("snow", snow)) if lv == level),
        None,
    )
    return CheckpointRisk(
        level=level,
        wind=wind,
        rain=rain,
        snow=snow,
        load_rule=applied,
        driver=driver if level > RiskLevel.LOW else None,
    )


def _continuous(value: float, cuts: tuple[float, ...], top: float) -> float:
    """Piecewise-linear position of `value` on the 0-4 risk scale (no load rules)."""
    edges = (0.0, *cuts, top)
    if value >= top:
        return float(RiskLevel.NO_TRAVEL)
    for i in range(len(edges) - 1):
        if value < edges[i + 1]:
            return i + (value - edges[i]) / (edges[i + 1] - edges[i])
    return float(RiskLevel.NO_TRAVEL)


def weather_intensity(weather: Weather) -> float:
    """Smooth 0-1 severity used by the heat map (cargo-independent)."""
    scale = float(RiskLevel.NO_TRAVEL)
    return (
        max(
            _continuous(weather.wind_mph, WIND_CUTS_MPH, WIND_NO_TRAVEL_MPH),
            _continuous(weather.rain_in_hr, RAIN_CUTS_IN_HR, RAIN_NO_TRAVEL_IN_HR),
            _continuous(weather.snow_in_hr, SNOW_CUTS_IN_HR, SNOW_NO_TRAVEL_IN_HR),
        )
        / scale
    )
