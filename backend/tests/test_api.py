from datetime import UTC, datetime, timedelta

import pytest

from tests.conftest import calls_to, line

ORIGIN = {"lat": 41.0, "lon": -90.0, "label": "Start"}
DESTINATION = {"lat": 41.0, "lon": -84.0, "label": "End"}


def payload(**overrides):
    departure = (datetime.now(UTC) + timedelta(hours=2)).isoformat()
    body = {
        "origin": ORIGIN,
        "destination": DESTINATION,
        "departure": departure,
        "load_lb": 20_000,
        "interval_mi": 25,
    }
    return {**body, **overrides}


def three_routes(world):
    world.routes = [line(41.0, -90.0, -84.0), line(41.6, -90.0, -84.0), line(40.4, -90.0, -84.0)]


def test_plan_returns_three_routes_with_checkpoints_and_recommendation(client, world):
    three_routes(world)
    res = client.post("/api/plan", payload(), format="json")
    assert res.status_code == 200
    data = res.json()
    assert [r["id"] for r in data["routes"]] == ["r1", "r2", "r3"]
    route = data["routes"][0]
    dist = route["distance_mi"]
    expected_points = int(dist // 25) + 1 + (1 if dist % 25 else 0)
    assert len(route["checkpoints"]) == expected_points
    first, last = route["checkpoints"][0], route["checkpoints"][-1]
    assert first["distance_mi"] == 0
    assert last["distance_mi"] == dist
    assert first["eta"] < last["eta"] == route["arrival"]
    assert first["risk"] == {"value": 0, "label": "Low"}
    assert sum(route["summary"]["miles_by_level"].values()) == pytest.approx(dist, abs=0.2)
    assert data["recommendation"]["route_id"] in {"r1", "r2", "r3"}
    assert data["warnings"] == []
    assert all(seg["path"] for seg in route["segments"])


def test_weather_is_sampled_at_the_eta_hour_of_each_checkpoint(client, world):
    three_routes(world)
    dep = datetime.now(UTC) + timedelta(hours=1)
    # Wind picks up exactly 4 hours after departure: later checkpoints must see it.
    cutoff = dep.replace(minute=0, second=0, microsecond=0) + timedelta(hours=4)
    world.weather = lambda _la, _lo, t: (40.0 if t >= cutoff else 5.0, 0.0, 0.0, 0.0)
    world.routes = [line(41.0, -90.0, -84.0)]
    res = client.post("/api/plan", payload(departure=dep.isoformat()), format="json")
    cps = res.json()["routes"][0]["checkpoints"]
    windy = [c for c in cps if c["wind_mph"] == 40.0]
    calm_ = [c for c in cps if c["wind_mph"] == 5.0]
    assert windy
    assert calm_
    assert max(c["eta"] for c in calm_) < min(c["eta"] for c in windy)


def test_no_travel_route_is_not_recommended_and_is_explained(client, world):
    three_routes(world)
    world.weather = lambda lat, _lo, _t: (60.0 if lat > 41.3 else 5.0, 0.0, 0.0, 0.0)
    data = client.post("/api/plan", payload(), format="json").json()
    by_id = {r["id"]: r for r in data["routes"]}
    blocked = [r for r in data["routes"] if not r["viable"]]
    assert blocked
    assert all(r["summary"]["miles_by_level"]["No Travel"] > 0 for r in blocked)
    assert data["recommendation"]["route_id"] not in {r["id"] for r in blocked}
    assert by_id[data["recommendation"]["route_id"]]["viable"]
    assert any("not travelable" in reason for reason in data["recommendation"]["reasons"])


def test_all_routes_blocked_gives_no_recommendation(client, world):
    three_routes(world)
    world.weather = lambda _la, _lo, _t: (70.0, 0.0, 0.0, 0.0)
    data = client.post("/api/plan", payload(), format="json").json()
    assert data["recommendation"]["route_id"] is None
    assert data["recommendation"]["decided_by"] == "none_viable"


def test_cargo_weight_changes_the_risk(client, world):
    world.weather = lambda _la, _lo, _t: (48.0, 0.0, 0.0, 0.0)
    light = client.post("/api/plan", payload(load_lb=25_000), format="json").json()
    heavy = client.post("/api/plan", payload(load_lb=45_000), format="json").json()
    assert light["routes"][0]["viable"]
    assert not heavy["routes"][0]["viable"]
    rule = heavy["routes"][0]["checkpoints"][0]["load_rule"]
    assert "45-54 mph" in rule


def test_rain_and_snow_are_converted_to_inches_per_hour(client, world):
    world.weather = lambda _la, _lo, _t: (0.0, 2.54, 2.54, 5.08)  # 0.2 in rain, 2.0 in snow
    cp = client.post("/api/plan", payload(), format="json").json()["routes"][0]["checkpoints"][0]
    assert cp["rain_in_hr"] == pytest.approx(0.2)
    assert cp["snow_in_hr"] == pytest.approx(2.0)
    assert cp["risk"]["label"] == "Severe"
    assert cp["driver"] == "snow"


def test_missing_alternatives_are_completed_with_via_variants(client, world):
    data = client.post("/api/plan", payload(), format="json").json()
    assert len(data["routes"]) == 3
    assert sorted(r["source"] for r in data["routes"]).count("via_variant") == 2
    assert any("extra route" in w for w in data["warnings"])


def test_warns_when_fewer_than_three_routes_exist(client, world):
    world.via_enabled = False
    data = client.post("/api/plan", payload(), format="json").json()
    assert len(data["routes"]) == 1
    assert any("Only 1 distinct route" in w for w in data["warnings"])


def test_interval_changes_the_number_of_checkpoints(client, world):
    counts = {}
    for interval in (10, 25, 50):
        world.routes = [line(41.0, -90.0, -84.0)]
        r = client.post("/api/plan", payload(interval_mi=interval), format="json").json()
        counts[interval] = len(r["routes"][0]["checkpoints"])
    assert counts[10] > counts[25] > counts[50]


def test_text_locations_are_geocoded(client, world):
    res = client.post("/api/plan", payload(origin="Chicago, IL"), format="json")
    assert res.status_code == 200
    assert res.json()["request"]["origin"]["label"].startswith("Chicago")


def test_weather_responses_are_cached_between_requests(client, world):
    client.post("/api/plan", payload(), format="json")
    first = calls_to(world, "open-meteo")
    client.post("/api/plan", payload(), format="json")
    assert calls_to(world, "open-meteo") == first


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("interval_mi", 30),
        ("load_lb", -1),
        ("load_lb", 500_000),
        ("departure", "not-a-date"),
        ("departure", (datetime.now(UTC) - timedelta(days=3)).isoformat()),
        ("departure", (datetime.now(UTC) + timedelta(days=30)).isoformat()),
        ("origin", "ab"),
        ("origin", {"lat": 120, "lon": 0}),
    ],
)
def test_invalid_input_returns_400_with_field_errors(client, world, field, value):
    res = client.post("/api/plan", payload(**{field: value}), format="json")
    assert res.status_code == 400
    error = res.json()["error"]
    assert error["code"] == "invalid_request"
    assert field in " ".join(error["fields"])


def test_missing_fields_are_reported(client, world):
    res = client.post("/api/plan", {}, format="json")
    assert res.status_code == 400
    assert {"origin", "destination", "departure", "load_lb"} <= set(res.json()["error"]["fields"])


def test_osrm_no_route_is_a_422(client, world):
    world.osrm_status, world.osrm_code = 400, "NoRoute"
    res = client.post("/api/plan", payload(), format="json")
    assert res.status_code == 422
    assert res.json()["error"]["service"] == "OSRM"


def test_osrm_outage_is_a_502_with_service_name(client, world):
    world.osrm_status = 503
    res = client.post("/api/plan", payload(), format="json")
    assert res.status_code == 502
    assert res.json()["error"] == {
        "code": "upstream_error",
        "message": "OSRM request failed (HTTP 503)",
        "service": "OSRM",
    }


def test_open_meteo_rate_limit_is_reported(client, world):
    world.meteo_status = 429
    res = client.post("/api/plan", payload(), format="json")
    assert res.status_code == 502
    message = res.json()["error"]["message"]
    assert "rate limit" in message
    assert "MET Norway" in message  # the fallback was tried and also failed


def test_open_meteo_rejection_is_a_422(client, world):
    world.meteo_error = {"error": True, "reason": "Date is out of allowed range"}
    res = client.post("/api/plan", payload(), format="json")
    assert res.status_code == 422
    assert "out of allowed range" in res.json()["error"]["message"]


def test_unknown_place_is_a_422(client, world):
    world.places = []
    res = client.post("/api/plan", payload(origin="Nowhereville"), format="json")
    assert res.status_code == 422


def test_geocode_endpoint_and_cache(client, world):
    first = client.get("/api/geocode", {"q": "Chicago"}).json()["results"]
    assert first == [{"label": "Chicago, Illinois, United States", "lat": 41.8, "lon": -87.6}]
    client.get("/api/geocode", {"q": "chicago "})
    assert calls_to(world, "nominatim") == 1


def test_geocode_requires_a_query(client, world):
    assert client.get("/api/geocode", {"q": "a"}).status_code == 400


def path_param():
    return "41.0,-90.0;41.0,-87.0;41.0,-84.0"


def test_heatmap_returns_every_forecast_hour_once(client, world):
    start = datetime.now(UTC).replace(microsecond=0).isoformat()
    res = client.get("/api/heatmap", {"path": path_param(), "start": start})
    assert res.status_code == 200
    data = res.json()
    assert data["hours"] == 48
    assert len(data["frames"]) == 49
    assert all(len(f) == len(data["points"]) for f in data["frames"])
    assert all(0 <= v <= 1 for f in data["frames"] for v in f)
    assert calls_to(world, "open-meteo") <= 3  # one batch, not one request per hour


def test_heatmap_intensity_follows_the_weather_in_time(client, world):
    start = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    stormy_from = start + timedelta(hours=10)
    world.weather = lambda _la, _lo, t: (50.0 if t >= stormy_from else 3.0, 0.0, 0.0, 0.0)
    data = client.get("/api/heatmap", {"path": path_param(), "start": start.isoformat()}).json()
    assert max(data["frames"][9]) < 0.1
    assert min(data["frames"][11]) > 0.75


def test_heatmap_single_hour(client, world):
    res = client.get("/api/heatmap", {"path": path_param(), "hour": 5})
    assert res.status_code == 200
    assert len(res.json()["frames"]) == 1
    assert res.json()["hour"] == 5


@pytest.mark.parametrize("bad", ["", "1,2", "a,b;c,d", "95,0;10,10", "41,-90;41,-84;"])
def test_heatmap_validates_path(client, world, bad):
    assert client.get("/api/heatmap", {"path": bad}).status_code == 400


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_referrer_policy_lets_openstreetmap_tiles_see_the_origin(client, world):
    res = client.get("/api/health")
    assert res.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
