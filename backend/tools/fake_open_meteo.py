"""Synthetic Open-Meteo server for demos: a wind front, snow band and rain area over the US.

Real weather is usually calm, which makes the risk colours hard to show. Point the
backend at this server to see every risk level:

    python tools/fake_open_meteo.py --port 9999
    OPEN_METEO_URL=http://localhost:9999 DJANGO_DEBUG=1 python manage.py runserver

It speaks just enough of the /v1/forecast protocol used by `services/weather.py`.
"""

from __future__ import annotations

import argparse
import json
import math
from datetime import UTC, date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

FRONT_START_LON = -108.0
FRONT_SPEED_DEG_PER_H = 0.55
FRONT_WIDTH_DEG = 2.5
FRONT_PEAK_MPH = 56.0


def conditions(lat: float, lon: float, hours: float) -> tuple[float, float, float, float]:
    """(wind mph, rain mm, showers mm, snow cm) at a place and hour of the window."""
    front_lon = FRONT_START_LON + FRONT_SPEED_DEG_PER_H * hours
    front = math.exp(-(((lon - front_lon) / FRONT_WIDTH_DEG) ** 2))
    stronger_north = min(1.0, max(0.3, (lat - 37) / 6))  # southern routes get a milder front
    wind = 8 + (FRONT_PEAK_MPH - 8) * front * stronger_north
    snow = 3.6 * front if lat > 40.5 else 0.0
    rain = 3.0 * front if lat <= 40.5 else 0.0
    return round(wind, 1), round(rain, 2), 0.0, round(snow, 2)


def block(lat: float, lon: float, start: date, end: date) -> dict[str, Any]:
    first = datetime(start.year, start.month, start.day, tzinfo=UTC)
    count = ((end - start).days + 1) * 24
    times = [first + timedelta(hours=h) for h in range(count)]
    rows = [conditions(lat, lon, h) for h in range(count)]
    return {
        "latitude": lat,
        "longitude": lon,
        "hourly": {
            "time": [t.strftime("%Y-%m-%dT%H:%M") for t in times],
            "wind_speed_10m": [r[0] for r in rows],
            "rain": [r[1] for r in rows],
            "showers": [r[2] for r in rows],
            "snowfall": [r[3] for r in rows],
        },
    }


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802 - http.server API
        query = parse_qs(urlparse(self.path).query)
        lats = [float(x) for x in query["latitude"][0].split(",")]
        lons = [float(x) for x in query["longitude"][0].split(",")]
        start = date.fromisoformat(query["start_date"][0])
        end = date.fromisoformat(query["end_date"][0])
        blocks = [block(la, lo, start, end) for la, lo in zip(lats, lons, strict=True)]
        body = json.dumps(blocks if len(blocks) > 1 else blocks[0]).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=9999)
    args = parser.parse_args()
    HTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
