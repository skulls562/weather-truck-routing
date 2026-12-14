"""Checkpoint placement along a route and arrival-time estimation (pure)."""

from __future__ import annotations

import math
from datetime import datetime, timedelta

VALID_INTERVALS_MI = (10, 25, 50)


def checkpoint_distances(total_mi: float, interval_mi: float) -> list[float]:
    """Distances (miles from origin) of checkpoints: origin, every interval, destination."""
    if total_mi <= 0:
        return [0.0]
    steps = math.floor(total_mi / interval_mi)
    distances = [i * interval_mi for i in range(steps + 1)]
    if total_mi - distances[-1] > 1e-6:
        distances.append(total_mi)
    else:
        distances[-1] = total_mi
    return distances


def coverage_spans(distances: list[float], total_mi: float) -> list[tuple[float, float]]:
    """Stretch of road each checkpoint represents.

    A checkpoint covers from the midpoint with the previous one to the midpoint with
    the next one (the origin starts at 0, the destination ends at the route length), so
    the spans tile the route exactly and their lengths sum to ``total_mi``.
    """
    spans: list[tuple[float, float]] = []
    for i, d in enumerate(distances):
        start = 0.0 if i == 0 else (distances[i - 1] + d) / 2
        end = total_mi if i == len(distances) - 1 else (d + distances[i + 1]) / 2
        spans.append((start, end))
    return spans


def eta_at(departure: datetime, duration_s: float, distance_mi: float, total_mi: float) -> datetime:
    """Arrival time at `distance_mi`, assuming constant speed over the whole route."""
    fraction = 0.0 if total_mi <= 0 else min(1.0, max(0.0, distance_mi / total_mi))
    return departure + timedelta(seconds=duration_s * fraction)
