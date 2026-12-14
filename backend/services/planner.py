"""Plan a trip: routes -> checkpoints -> ETAs -> weather -> risk -> recommendation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from core import sampling
from core.geo import (
    LatLon,
    cumulative_miles,
    decimate,
    point_at,
    scale_to_total,
    slice_path,
)
from core.models import (
    CheckpointResult,
    Location,
    PlanRequest,
    RawRoute,
    RiskSegment,
    RouteResult,
)
from core.recommend import LEVEL_COUNT, Recommendation, RouteMetrics, rank_routes
from core.risk import RiskLevel, assess
from services import alternatives, geocoding, routing, weather

ROUTE_LABELS = ("Route A", "Route B", "Route C")
DISPLAY_SPACING_MI = 0.4  # vertex thinning for the polylines sent to the browser


@dataclass(frozen=True)
class Plan:
    origin: Location
    destination: Location
    request: PlanRequest
    routes: tuple[RouteResult, ...]
    recommendation: Recommendation
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class _Draft:
    """A route with its checkpoint geometry, before weather is known."""

    route: RawRoute
    path: tuple[LatLon, ...]
    cum: list[float]
    distances: list[float]
    points: list[LatLon]
    etas: list[datetime]
    spans: list[tuple[float, float]]


def _draft(route: RawRoute, req: PlanRequest) -> _Draft:
    cum = scale_to_total(cumulative_miles(route.path), route.distance_mi)
    distances = sampling.checkpoint_distances(route.distance_mi, req.interval_mi)
    return _Draft(
        route=route,
        path=route.path,
        cum=cum,
        distances=distances,
        points=[point_at(route.path, cum, d) for d in distances],
        etas=[
            sampling.eta_at(req.departure, route.duration_s, d, route.distance_mi)
            for d in distances
        ],
        spans=sampling.coverage_spans(distances, route.distance_mi),
    )


def _miles_by_level(checkpoints: list[CheckpointResult]) -> tuple[float, ...]:
    totals = [0.0] * LEVEL_COUNT
    for cp in checkpoints:
        totals[cp.risk.level] += cp.span_mi[1] - cp.span_mi[0]
    return tuple(totals)


def _segments(draft: _Draft, checkpoints: list[CheckpointResult]) -> list[RiskSegment]:
    """Merge consecutive same-level checkpoint spans into drawable polylines."""
    merged: list[tuple[int, float, float]] = []
    for cp in checkpoints:
        level, (start, end) = int(cp.risk.level), cp.span_mi
        if merged and merged[-1][0] == level:
            merged[-1] = (level, merged[-1][1], end)
        else:
            merged.append((level, start, end))
    return [
        RiskSegment(
            level=level,
            start_mi=start,
            end_mi=end,
            path=tuple(decimate(slice_path(draft.path, draft.cum, start, end), DISPLAY_SPACING_MI)),
        )
        for level, start, end in merged
    ]


def _assess_route(
    draft: _Draft,
    series: dict[weather.GridKey, weather.HourlySeries],
    load_lb: int,
    route_id: str,
    label: str,
) -> RouteResult:
    checkpoints = []
    for i, (dist, point, eta, span) in enumerate(
        zip(draft.distances, draft.points, draft.etas, draft.spans, strict=True)
    ):
        wx = series[weather.grid_key(point)].at(eta)
        checkpoints.append(
            CheckpointResult(
                index=i,
                distance_mi=dist,
                lat=point[0],
                lon=point[1],
                eta=eta,
                span_mi=span,
                weather=wx,
                risk=assess(wx, load_lb),
            )
        )
    metrics = RouteMetrics(
        route_id=route_id,
        label=label,
        miles_by_level=_miles_by_level(checkpoints),
        duration_min=draft.route.duration_s / 60,
    )
    notes = _route_notes(draft.route, metrics)
    return RouteResult(
        route_id=route_id,
        label=label,
        source=draft.route.source,
        distance_mi=draft.route.distance_mi,
        duration_min=metrics.duration_min,
        arrival=draft.etas[-1],
        checkpoints=tuple(checkpoints),
        segments=tuple(_segments(draft, checkpoints)),
        metrics=metrics,
        notes=notes,
    )


def _route_notes(route: RawRoute, metrics: RouteMetrics) -> tuple[str, ...]:
    notes = []
    if route.source == "via_variant":
        notes.append("Built through an offset via point because OSRM offered too few alternatives.")
    if not metrics.viable:
        notes.append(
            f"{metrics.no_travel_miles:.1f} mi under {RiskLevel.NO_TRAVEL.label} conditions: "
            "not travelable."
        )
    return tuple(notes)


def plan_trip(req: PlanRequest) -> Plan:
    origin = geocoding.resolve(req.origin)
    destination = geocoding.resolve(req.destination)
    found = routing.fetch_routes([origin.point, destination.point])
    raw_routes, warnings = alternatives.complete_routes(origin.point, destination.point, found)
    raw_routes.sort(key=lambda r: r.duration_s)
    drafts = [_draft(r, req) for r in raw_routes]
    start, end = weather.date_window(t for d in drafts for t in d.etas)
    series = weather.fetch_series((p for d in drafts for p in d.points), start, end)
    results = tuple(
        _assess_route(d, series, req.load_lb, f"r{i + 1}", ROUTE_LABELS[i])
        for i, d in enumerate(drafts)
    )
    recommendation = rank_routes([r.metrics for r in results])
    return Plan(origin, destination, req, results, recommendation, tuple(warnings))
