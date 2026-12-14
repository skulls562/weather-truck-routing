"""Request validation for the public API."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from rest_framework import serializers

from core.geo import LatLon
from core.models import Location, PlanRequest
from core.sampling import VALID_INTERVALS_MI

MAX_LOAD_LB = 200_000
MAX_DEPARTURE_PAST = timedelta(hours=24)
MAX_DEPARTURE_AHEAD = timedelta(days=14)
MAX_PATH_POINTS = 120


class CoordinateSerializer(serializers.Serializer[Any]):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)
    label = serializers.CharField(required=False, allow_blank=True, max_length=300)


class LocationField(serializers.Field[Any, Any, Any, Any]):
    """A location given either as ``{lat, lon, label?}`` or as free text to geocode."""

    def to_internal_value(self, data: Any) -> Location | str:
        if isinstance(data, str):
            text = " ".join(data.split())
            if len(text) < 3:
                raise serializers.ValidationError("Enter at least 3 characters")
            return text
        if isinstance(data, dict):
            ser = CoordinateSerializer(data=data)
            ser.is_valid(raise_exception=True)
            v = ser.validated_data
            return Location(v["lat"], v["lon"], v.get("label") or f"{v['lat']:.4f}, {v['lon']:.4f}")
        raise serializers.ValidationError("Expected text or an object with lat and lon")

    def to_representation(self, value: Any) -> Any:  # pragma: no cover - input only
        return value


class PlanRequestSerializer(serializers.Serializer[Any]):
    origin = LocationField()
    destination = LocationField()
    departure = serializers.DateTimeField()
    load_lb = serializers.IntegerField(min_value=0, max_value=MAX_LOAD_LB)
    interval_mi = serializers.ChoiceField(choices=VALID_INTERVALS_MI, default=25)

    def validate_departure(self, value: datetime) -> datetime:
        now = datetime.now(UTC)
        if value < now - MAX_DEPARTURE_PAST:
            raise serializers.ValidationError("Departure cannot be more than 24 hours in the past")
        if value > now + MAX_DEPARTURE_AHEAD:
            raise serializers.ValidationError("Departure must be within the next 14 days")
        return value

    def to_request(self) -> PlanRequest:
        v = self.validated_data
        return PlanRequest(
            origin=v["origin"],
            destination=v["destination"],
            departure=v["departure"],
            load_lb=v["load_lb"],
            interval_mi=int(v["interval_mi"]),
        )


class GeocodeQuerySerializer(serializers.Serializer[Any]):
    q = serializers.CharField(min_length=3, max_length=200)


class HeatmapQuerySerializer(serializers.Serializer[Any]):
    path = serializers.CharField(max_length=4000, help_text="lat,lon;lat,lon;...")
    start = serializers.DateTimeField(required=False)
    hour = serializers.IntegerField(required=False, min_value=0, max_value=48)
    width_mi = serializers.FloatField(required=False, min_value=5, max_value=150, default=40)

    def validate_path(self, value: str) -> list[LatLon]:
        try:
            points = [
                (float(a), float(b)) for a, b in (pair.split(",") for pair in value.split(";"))
            ]
        except ValueError as exc:
            raise serializers.ValidationError("Use the format lat,lon;lat,lon") from exc
        if not 2 <= len(points) <= MAX_PATH_POINTS:
            raise serializers.ValidationError(f"Provide 2 to {MAX_PATH_POINTS} points")
        if any(not (-90 <= la <= 90 and -180 <= lo <= 180) for la, lo in points):
            raise serializers.ValidationError("Coordinates out of range")
        return points
