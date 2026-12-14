"""Complete the set of candidate routes when OSRM returns fewer than three."""

from __future__ import annotations

import logging

from core.geo import (
    LatLon,
    bearing_deg,
    cumulative_miles,
    offset_point,
    overlap_fraction,
    point_at,
    sample_every,
)
from core.models import RawRoute
from services.errors import ExternalServiceError, UnprocessableRequestError
from services.routing import fetch_routes

logger = logging.getLogger(__name__)

TARGET_ROUTES = 3
OFFSET_FRACTIONS = (0.12, 0.25)  # sideways shift of the via point, as a share of the route
MIN_OFFSET_MI = 2.0
MAX_OFFSET_MI = 90.0
MAX_DISTANCE_RATIO = 1.6  # reject detours longer than 1.6x the primary route
MAX_OVERLAP = 0.85  # reject variants that mostly retrace an existing route
OVERLAP_TOLERANCE_MI = 2.0
SAMPLE_STEP_MI = 5.0


def _samples(route: RawRoute) -> list[LatLon]:
    return sample_every(route.path, cumulative_miles(route.path), SAMPLE_STEP_MI)


def _is_distinct(candidate: RawRoute, existing: list[RawRoute]) -> bool:
    cand = _samples(candidate)
    return all(
        overlap_fraction(cand, _samples(r), OVERLAP_TOLERANCE_MI) < MAX_OVERLAP for r in existing
    )


def _via_candidates(primary: RawRoute) -> list[LatLon]:
    """Via points at the route midpoint, shifted to both sides at two distances."""
    cum = cumulative_miles(primary.path)
    mid = point_at(primary.path, cum, cum[-1] / 2)
    ahead = point_at(primary.path, cum, cum[-1] / 2 + 1.0)
    heading = bearing_deg(mid, ahead)
    vias: list[LatLon] = []
    for fraction in OFFSET_FRACTIONS:
        miles = min(MAX_OFFSET_MI, max(MIN_OFFSET_MI, primary.distance_mi * fraction))
        vias.extend(offset_point(mid, (heading + side) % 360, miles) for side in (90, 270))
    return vias


def _variant(origin: LatLon, destination: LatLon, via: LatLon) -> RawRoute | None:
    try:
        best = fetch_routes([origin, via, destination], alternatives=1)[0]
    except (ExternalServiceError, UnprocessableRequestError) as exc:
        logger.info("Via-point variant skipped: %s", exc.message)
        return None
    return RawRoute(best.distance_mi, best.duration_s, best.path, "via_variant")


def complete_routes(
    origin: LatLon, destination: LatLon, found: list[RawRoute]
) -> tuple[list[RawRoute], list[str]]:
    """Return up to three distinct routes plus warnings about any shortfall."""
    routes = list(found[:TARGET_ROUTES])
    if len(routes) >= TARGET_ROUTES:
        return routes, []
    primary = routes[0]
    for via in _via_candidates(primary):
        if len(routes) >= TARGET_ROUTES:
            break
        variant = _variant(origin, destination, via)
        if (
            variant
            and variant.distance_mi <= primary.distance_mi * MAX_DISTANCE_RATIO
            and _is_distinct(variant, routes)
        ):
            routes.append(variant)
    warnings = []
    if len(found) < TARGET_ROUTES:
        warnings.append(
            f"OSRM returned {len(found)} route(s); "
            f"{len(routes) - len(found)} extra route(s) were built through offset via points."
        )
    if len(routes) < TARGET_ROUTES:
        warnings.append(
            f"Only {len(routes)} distinct route(s) could be found between these locations."
        )
    return routes, warnings
