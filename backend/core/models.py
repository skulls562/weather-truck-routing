"""Plain data types shared by the planner and the API layer."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from core.geo import LatLon
from core.recommend import RouteMetrics
from core.risk import CheckpointRisk, Weather


@dataclass(frozen=True)
class Location:
    lat: float
    lon: float
    label: str

    @property
    def point(self) -> LatLon:
        return (self.lat, self.lon)


@dataclass(frozen=True)
class PlanRequest:
    origin: Location | str  # a bare string is geocoded server-side
    destination: Location | str
    departure: datetime
    load_lb: int
    interval_mi: int


@dataclass(frozen=True)
class RawRoute:
    """A route as returned by the routing engine."""

    distance_mi: float
    duration_s: float
    path: tuple[LatLon, ...]
    source: str  # "osrm" | "via_variant"


@dataclass(frozen=True)
class CheckpointResult:
    index: int
    distance_mi: float
    lat: float
    lon: float
    eta: datetime
    span_mi: tuple[float, float]
    weather: Weather
    risk: CheckpointRisk


@dataclass(frozen=True)
class RiskSegment:
    """Consecutive stretch of road sharing one risk level (drawn as one polyline)."""

    level: int
    start_mi: float
    end_mi: float
    path: tuple[LatLon, ...]


@dataclass(frozen=True)
class RouteResult:
    route_id: str
    label: str
    source: str
    distance_mi: float
    duration_min: float
    arrival: datetime
    checkpoints: tuple[CheckpointResult, ...]
    segments: tuple[RiskSegment, ...]
    metrics: RouteMetrics
    notes: tuple[str, ...]
