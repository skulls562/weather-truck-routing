"""Pure geographic helpers: distances, interpolation along a path, slicing."""

from __future__ import annotations

import math
from bisect import bisect_left, bisect_right
from collections.abc import Sequence

EARTH_RADIUS_MI = 3958.7613

LatLon = tuple[float, float]


def haversine_mi(a: LatLon, b: LatLon) -> float:
    """Great-circle distance in miles between two (lat, lon) points."""
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_MI * math.asin(min(1.0, math.sqrt(h)))


def cumulative_miles(path: Sequence[LatLon]) -> list[float]:
    """Cumulative haversine distance at every vertex (first value is 0)."""
    cum = [0.0]
    for prev, cur in zip(path, path[1:], strict=False):
        cum.append(cum[-1] + haversine_mi(prev, cur))
    return cum


def scale_to_total(cum: Sequence[float], total_mi: float) -> list[float]:
    """Rescale cumulative distances so the last vertex equals `total_mi`.

    The routing engine reports its own road distance; scaling keeps checkpoint
    spacing consistent with it while preserving the shape of the geometry.
    """
    if not cum or cum[-1] <= 0:
        return list(cum)
    factor = total_mi / cum[-1]
    return [c * factor for c in cum]


def _lerp(a: LatLon, b: LatLon, t: float) -> LatLon:
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def point_at(path: Sequence[LatLon], cum: Sequence[float], target_mi: float) -> LatLon:
    """Interpolate the position `target_mi` miles along the path (clamped to its ends)."""
    if target_mi <= 0:
        return path[0]
    if target_mi >= cum[-1]:
        return path[-1]
    i = bisect_right(cum, target_mi) - 1
    span = cum[i + 1] - cum[i]
    if span <= 0:
        return path[i]
    return _lerp(path[i], path[i + 1], (target_mi - cum[i]) / span)


def slice_path(
    path: Sequence[LatLon], cum: Sequence[float], start_mi: float, end_mi: float
) -> list[LatLon]:
    """Sub-path between two distances along the route, with interpolated end points."""
    lo = bisect_right(cum, start_mi)
    hi = bisect_left(cum, end_mi)
    inner = list(path[lo:hi]) if hi > lo else []
    return [point_at(path, cum, start_mi), *inner, point_at(path, cum, end_mi)]


def decimate(points: Sequence[LatLon], min_spacing_mi: float) -> list[LatLon]:
    """Drop vertices closer than `min_spacing_mi` to the previous kept one (ends are kept)."""
    if len(points) <= 2:
        return list(points)
    kept = [points[0]]
    for p in points[1:-1]:
        if haversine_mi(kept[-1], p) >= min_spacing_mi:
            kept.append(p)
    kept.append(points[-1])
    return kept


def bearing_deg(a: LatLon, b: LatLon) -> float:
    """Initial bearing from a to b in degrees (0 = north, clockwise)."""
    lat1, lat2 = math.radians(a[0]), math.radians(b[0])
    dlon = math.radians(b[1] - a[1])
    y = math.sin(dlon) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def offset_point(origin: LatLon, bearing: float, miles: float) -> LatLon:
    """Point reached travelling `miles` from `origin` along `bearing` degrees."""
    ang = miles / EARTH_RADIUS_MI
    brg = math.radians(bearing)
    lat1, lon1 = math.radians(origin[0]), math.radians(origin[1])
    lat2 = math.asin(
        math.sin(lat1) * math.cos(ang) + math.cos(lat1) * math.sin(ang) * math.cos(brg)
    )
    lon2 = lon1 + math.atan2(
        math.sin(brg) * math.sin(ang) * math.cos(lat1),
        math.cos(ang) - math.sin(lat1) * math.sin(lat2),
    )
    return (math.degrees(lat2), (math.degrees(lon2) + 540) % 360 - 180)


def sample_every(path: Sequence[LatLon], cum: Sequence[float], step_mi: float) -> list[LatLon]:
    """Points taken every `step_mi` miles along the path, always including both ends."""
    total = cum[-1]
    count = max(1, math.ceil(total / step_mi))
    return [point_at(path, cum, total * i / count) for i in range(count + 1)]


def overlap_fraction(
    candidate: Sequence[LatLon], reference: Sequence[LatLon], tolerance_mi: float
) -> float:
    """Share of `candidate` points lying within `tolerance_mi` of any `reference` point.

    Both inputs are expected to be coarse samples of a route (see `sample_every`).
    """
    if not candidate:
        return 0.0
    near = sum(1 for p in candidate if any(haversine_mi(p, q) <= tolerance_mi for q in reference))
    return near / len(candidate)
