"""Turn domain objects into the JSON the frontend consumes."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from core.models import CheckpointResult, Location, RiskSegment, RouteResult
from core.recommend import Recommendation
from core.risk import RiskLevel
from services.planner import Plan


def iso(when: datetime) -> str:
    return when.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _location(loc: Location) -> dict[str, Any]:
    return {"lat": loc.lat, "lon": loc.lon, "label": loc.label}


def _level(level: RiskLevel) -> dict[str, Any]:
    return {"value": int(level), "label": level.label}


def _checkpoint(cp: CheckpointResult) -> dict[str, Any]:
    return {
        "index": cp.index,
        "distance_mi": round(cp.distance_mi, 1),
        "lat": round(cp.lat, 5),
        "lon": round(cp.lon, 5),
        "eta": iso(cp.eta),
        "wind_mph": cp.weather.wind_mph,
        "rain_in_hr": cp.weather.rain_in_hr,
        "snow_in_hr": cp.weather.snow_in_hr,
        "risk": _level(cp.risk.level),
        "wind_risk": _level(cp.risk.wind),
        "rain_risk": _level(cp.risk.rain),
        "snow_risk": _level(cp.risk.snow),
        "driver": cp.risk.driver,
        "load_rule": cp.risk.load_rule,
    }


def _segment(seg: RiskSegment) -> dict[str, Any]:
    return {
        "level": seg.level,
        "start_mi": round(seg.start_mi, 1),
        "end_mi": round(seg.end_mi, 1),
        "path": [[round(lat, 5), round(lon, 5)] for lat, lon in seg.path],
    }


def _route(route: RouteResult) -> dict[str, Any]:
    m = route.metrics
    return {
        "id": route.route_id,
        "label": route.label,
        "source": route.source,
        "distance_mi": round(route.distance_mi, 1),
        "duration_min": round(route.duration_min, 1),
        "arrival": iso(route.arrival),
        "viable": m.viable,
        "summary": {
            "miles_by_level": {
                level.label: round(m.miles_by_level[level], 1) for level in RiskLevel
            },
            "avg_risk": round(m.avg_risk, 2),
            "max_risk": _level(max(cp.risk.level for cp in route.checkpoints)),
        },
        "notes": list(route.notes),
        "checkpoints": [_checkpoint(cp) for cp in route.checkpoints],
        "segments": [_segment(s) for s in route.segments],
    }


def _recommendation(rec: Recommendation) -> dict[str, Any]:
    return {
        "route_id": rec.recommended_id,
        "decided_by": rec.decided_by,
        "reasons": list(rec.reasons),
        "ranking": [
            {"route_id": r.route_id, "rank": r.rank, "viable": r.viable} for r in rec.ranking
        ],
    }


def present_plan(plan: Plan) -> dict[str, Any]:
    req = plan.request
    return {
        "request": {
            "origin": _location(plan.origin),
            "destination": _location(plan.destination),
            "departure": iso(req.departure),
            "load_lb": req.load_lb,
            "interval_mi": req.interval_mi,
        },
        "routes": [_route(r) for r in plan.routes],
        "recommendation": _recommendation(plan.recommendation),
        "warnings": list(plan.warnings),
    }
