from __future__ import annotations

from datetime import UTC, datetime

from django.http import HttpRequest, JsonResponse
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from api.presenters import present_plan
from api.serializers import GeocodeQuerySerializer, HeatmapQuerySerializer, PlanRequestSerializer
from services import geocoding, heatmap
from services.planner import plan_trip


def health(_request: HttpRequest) -> JsonResponse:
    return JsonResponse({"status": "ok"})


class GeocodeView(APIView):
    def get(self, request: Request) -> Response:
        query = GeocodeQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        places = geocoding.search(query.validated_data["q"])
        return Response(
            {"results": [{"label": p.label, "lat": p.lat, "lon": p.lon} for p in places]}
        )


class PlanView(APIView):
    def post(self, request: Request) -> Response:
        body = PlanRequestSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        return Response(present_plan(plan_trip(body.to_request())))


class HeatmapView(APIView):
    def get(self, request: Request) -> Response:
        query = HeatmapQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        v = query.validated_data
        data = heatmap.build_heatmap(v["path"], v.get("start") or datetime.now(UTC), v["width_mi"])
        hour = v.get("hour")
        if hour is not None:
            data = {**data, "hour": hour, "frames": [data["frames"][hour]]}
        return Response(data)
