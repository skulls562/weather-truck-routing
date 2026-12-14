"""Route ranking and recommendation (pure, no Django).

Preference order, as required: 1) fewest Severe miles, 2) fewest High miles,
3) lowest average risk, 4) shortest travel time. Any route with No Travel miles is not
viable and always ranks below every viable one.
"""

from __future__ import annotations

from dataclasses import dataclass

from core.risk import RiskLevel

LEVEL_COUNT = len(RiskLevel)
CRITERIA = ("no_travel", "severe_miles", "high_miles", "avg_risk", "duration")
MILES_PRECISION = 1  # miles compared at 0.1 mi
AVG_PRECISION = 3
MINUTES_PRECISION = 1


@dataclass(frozen=True)
class RouteMetrics:
    route_id: str
    label: str
    miles_by_level: tuple[float, ...]  # indexed by RiskLevel, length 5
    duration_min: float

    @property
    def total_miles(self) -> float:
        return sum(self.miles_by_level)

    @property
    def severe_miles(self) -> float:
        return self.miles_by_level[RiskLevel.SEVERE]

    @property
    def high_miles(self) -> float:
        return self.miles_by_level[RiskLevel.HIGH]

    @property
    def no_travel_miles(self) -> float:
        return self.miles_by_level[RiskLevel.NO_TRAVEL]

    @property
    def viable(self) -> bool:
        return self.no_travel_miles <= 0

    @property
    def avg_risk(self) -> float:
        """Mileage-weighted mean risk level on the 0-4 scale."""
        total = self.total_miles
        if total <= 0:
            return 0.0
        return sum(level * miles for level, miles in enumerate(self.miles_by_level)) / total


@dataclass(frozen=True)
class RankedRoute:
    route_id: str
    rank: int
    viable: bool


@dataclass(frozen=True)
class Recommendation:
    recommended_id: str | None
    ranking: tuple[RankedRoute, ...]
    decided_by: str  # one of CRITERIA, "only_viable", "tie" or "none_viable"
    reasons: tuple[str, ...]


def sort_key(m: RouteMetrics) -> tuple[float, ...]:
    """Lexicographic key (smaller is better), rounded so float noise cannot decide."""
    return (
        0.0 if m.viable else 1.0,
        round(m.no_travel_miles, MILES_PRECISION),
        round(m.severe_miles, MILES_PRECISION),
        round(m.high_miles, MILES_PRECISION),
        round(m.avg_risk, AVG_PRECISION),
        round(m.duration_min, MINUTES_PRECISION),
    )


def _decisive_criterion(best: RouteMetrics, other: RouteMetrics) -> str:
    """First criterion (in preference order) where `best` beats `other`."""
    kb, ko = sort_key(best)[1:], sort_key(other)[1:]
    for name, b, o in zip(CRITERIA, kb, ko, strict=True):
        if b != o:
            return name
    return "tie"


def _fmt_value(criterion: str, m: RouteMetrics) -> str:
    return {
        "severe_miles": f"{m.severe_miles:.1f} mi Severe",
        "high_miles": f"{m.high_miles:.1f} mi High",
        "avg_risk": f"average risk {m.avg_risk:.2f}",
        "duration": f"{m.duration_min:.1f} min",
    }.get(criterion, "")


def _explain_winner(winner: RouteMetrics, runner_up: RouteMetrics | None) -> tuple[str, str]:
    if runner_up is None:
        return "only_viable", f"{winner.label} is the only route available."
    if not runner_up.viable:
        return (
            "only_viable",
            f"{winner.label} is the only route without No Travel conditions.",
        )
    criterion = _decisive_criterion(winner, runner_up)
    if criterion == "tie":
        return "tie", f"{winner.label} ties with {runner_up.label} on every criterion."
    names = {
        "severe_miles": "fewest Severe miles",
        "high_miles": "fewest High miles",
        "avg_risk": "lowest average risk",
        "duration": "shortest travel time among equally safe routes",
    }
    return criterion, (
        f"{winner.label} has the {names[criterion]} "
        f"({_fmt_value(criterion, winner)} vs {_fmt_value(criterion, runner_up)} "
        f"for {runner_up.label})."
    )


def _exclusion_reasons(metrics: list[RouteMetrics]) -> list[str]:
    return [
        f"{m.label} is not travelable: {m.no_travel_miles:.1f} mi of No Travel conditions."
        for m in metrics
        if not m.viable
    ]


def rank_routes(metrics: list[RouteMetrics]) -> Recommendation:
    """Rank routes best-first and explain the pick. Input order breaks exact ties."""
    if not metrics:
        raise ValueError("at least one route is required")
    ordered = sorted(metrics, key=sort_key)
    ranking = tuple(
        RankedRoute(route_id=m.route_id, rank=i + 1, viable=m.viable) for i, m in enumerate(ordered)
    )
    exclusions = _exclusion_reasons(ordered)
    best = ordered[0]
    if not best.viable:
        return Recommendation(
            recommended_id=None,
            ranking=ranking,
            decided_by="none_viable",
            reasons=(
                "Every route crosses No Travel conditions; none can be recommended.",
                *exclusions,
                f"Least affected: {best.label} ({best.no_travel_miles:.1f} mi No Travel).",
            ),
        )
    runner_up = ordered[1] if len(ordered) > 1 else None
    decided_by, headline = _explain_winner(best, runner_up)
    return Recommendation(
        recommended_id=best.route_id,
        ranking=ranking,
        decided_by=decided_by,
        reasons=(headline, *exclusions),
    )
