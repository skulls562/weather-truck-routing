from datetime import UTC, datetime

import pytest

from core.geo import (
    cumulative_miles,
    decimate,
    haversine_mi,
    offset_point,
    overlap_fraction,
    point_at,
    sample_every,
    scale_to_total,
    slice_path,
)
from core.sampling import checkpoint_distances, coverage_spans, eta_at

DEPARTURE = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)


def test_checkpoints_include_origin_intervals_and_destination():
    assert checkpoint_distances(60, 25) == [0, 25, 50, 60]


def test_checkpoint_on_exact_multiple_is_not_duplicated():
    assert checkpoint_distances(50, 25) == [0, 25, 50]


def test_short_route_has_only_origin_and_destination():
    assert checkpoint_distances(4.2, 10) == [0, 4.2]


@pytest.mark.parametrize("total", [4.2, 50, 61.3, 1000])
def test_coverage_spans_tile_the_route(total):
    distances = checkpoint_distances(total, 25)
    spans = coverage_spans(distances, total)
    assert spans[0][0] == 0
    assert spans[-1][1] == pytest.approx(total)
    assert all(a[1] == pytest.approx(b[0]) for a, b in zip(spans, spans[1:], strict=False))
    assert sum(e - s for s, e in spans) == pytest.approx(total)


def test_eta_is_linear_in_distance():
    eta = eta_at(DEPARTURE, 7200, 50, 100)
    assert eta == datetime(2026, 12, 14, 13, 0, tzinfo=UTC)


def test_eta_clamps_to_route_ends():
    assert eta_at(DEPARTURE, 3600, 0, 100) == DEPARTURE
    assert eta_at(DEPARTURE, 3600, 500, 100) == datetime(2026, 12, 14, 13, 0, tzinfo=UTC)


STRAIGHT = [(40.0, -100.0), (40.0, -99.0), (40.0, -98.0)]


def test_haversine_one_degree_of_longitude_at_40_north():
    assert haversine_mi((40, -100), (40, -99)) == pytest.approx(53.0, abs=0.5)


def test_point_at_interpolates_between_vertices():
    cum = cumulative_miles(STRAIGHT)
    lat, lon = point_at(STRAIGHT, cum, cum[-1] / 4)
    assert lat == pytest.approx(40.0)
    assert lon == pytest.approx(-99.5)


def test_point_at_clamps():
    cum = cumulative_miles(STRAIGHT)
    assert point_at(STRAIGHT, cum, -5) == STRAIGHT[0]
    assert point_at(STRAIGHT, cum, 1e9) == STRAIGHT[-1]


def test_scale_to_total_matches_requested_length():
    cum = scale_to_total(cumulative_miles(STRAIGHT), 200.0)
    assert cum[-1] == pytest.approx(200.0)


def test_slice_path_keeps_inner_vertices_and_interpolated_ends():
    cum = cumulative_miles(STRAIGHT)
    piece = slice_path(STRAIGHT, cum, cum[-1] * 0.25, cum[-1] * 0.75)
    assert piece[0][1] == pytest.approx(-99.5)
    assert piece[1] == (40.0, -99.0)
    assert piece[-1][1] == pytest.approx(-98.5)


def test_decimate_keeps_ends_and_drops_close_points():
    dense = [(40.0, -100.0 + i * 0.001) for i in range(1000)]
    thin = decimate(dense, 5.0)
    assert thin[0] == dense[0]
    assert thin[-1] == dense[-1]
    assert len(thin) < 30


def test_offset_point_moves_the_requested_distance():
    moved = offset_point((40.0, -100.0), 90, 30)
    assert haversine_mi((40.0, -100.0), moved) == pytest.approx(30, abs=0.1)


def test_overlap_fraction_separates_same_and_distant_routes():
    cum = cumulative_miles(STRAIGHT)
    same = sample_every(STRAIGHT, cum, 5)
    shifted = [(la + 0.5, lo) for la, lo in same]
    assert overlap_fraction(same, same, 2) == 1.0
    assert overlap_fraction(shifted, same, 2) == 0.0
