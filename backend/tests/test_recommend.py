import pytest

from core.recommend import RouteMetrics, rank_routes


def metrics(rid, *, low=100.0, mod=0.0, high=0.0, severe=0.0, nt=0.0, minutes=300.0):
    return RouteMetrics(rid, f"Route {rid}", (low, mod, high, severe, nt), minutes)


def test_fewest_severe_miles_beats_everything_else():
    a = metrics("A", severe=10, minutes=200)
    b = metrics("B", severe=0, high=90, minutes=400)
    rec = rank_routes([a, b])
    assert rec.recommended_id == "B"
    assert rec.decided_by == "severe_miles"


def test_high_miles_decide_when_severe_is_equal():
    a = metrics("A", high=30, minutes=200)
    b = metrics("B", high=10, minutes=500)
    rec = rank_routes([a, b])
    assert (rec.recommended_id, rec.decided_by) == ("B", "high_miles")


def test_average_risk_decides_when_severe_and_high_are_equal():
    a = metrics("A", low=50, mod=50, minutes=200)
    b = metrics("B", low=90, mod=10, minutes=500)
    rec = rank_routes([a, b])
    assert (rec.recommended_id, rec.decided_by) == ("B", "avg_risk")


def test_travel_time_is_the_last_tiebreaker():
    a = metrics("A", minutes=320)
    b = metrics("B", minutes=290)
    rec = rank_routes([a, b])
    assert (rec.recommended_id, rec.decided_by) == ("B", "duration")


def test_exact_tie_keeps_input_order_and_says_so():
    rec = rank_routes([metrics("A"), metrics("B")])
    assert (rec.recommended_id, rec.decided_by) == ("A", "tie")


def test_float_noise_does_not_break_a_tie():
    a = metrics("A", severe=10.00001, minutes=300)
    b = metrics("B", severe=10.0, minutes=250)
    assert rank_routes([a, b]).recommended_id == "B"  # equal severe miles -> faster wins


def test_no_travel_route_is_excluded_even_if_it_is_otherwise_best():
    a = metrics("A", low=90, nt=10, minutes=100)
    b = metrics("B", severe=50, minutes=900)
    rec = rank_routes([a, b])
    assert rec.recommended_id == "B"
    assert rec.decided_by == "only_viable"
    assert rec.ranking[-1].route_id == "A"
    assert not rec.ranking[-1].viable
    assert any("not travelable" in r and "Route A" in r for r in rec.reasons)


def test_no_viable_route_means_no_recommendation():
    a = metrics("A", nt=40)
    b = metrics("B", nt=15)
    rec = rank_routes([a, b])
    assert rec.recommended_id is None
    assert rec.decided_by == "none_viable"
    assert rec.ranking[0].route_id == "B"  # least affected listed first
    assert any("Least affected: Route B" in r for r in rec.reasons)


def test_single_route_is_recommended_when_viable():
    rec = rank_routes([metrics("A")])
    assert (rec.recommended_id, rec.decided_by) == ("A", "only_viable")


def test_three_routes_full_ranking():
    rec = rank_routes(
        [metrics("A", severe=5), metrics("B", high=20), metrics("C", high=20, minutes=250)]
    )
    assert [r.route_id for r in rec.ranking] == ["C", "B", "A"]
    assert [r.rank for r in rec.ranking] == [1, 2, 3]


def test_average_risk_is_mileage_weighted():
    m = metrics("A", low=50, mod=0, high=50)
    assert m.avg_risk == pytest.approx(1.0)


def test_empty_input_is_rejected():
    with pytest.raises(ValueError):
        rank_routes([])
