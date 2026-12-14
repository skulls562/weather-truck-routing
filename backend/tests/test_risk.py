import pytest

from core.risk import (
    RiskLevel,
    Weather,
    assess,
    rain_level,
    snow_level,
    weather_intensity,
    wind_level,
)

L, M, H, S, N = (
    RiskLevel.LOW,
    RiskLevel.MODERATE,
    RiskLevel.HIGH,
    RiskLevel.SEVERE,
    RiskLevel.NO_TRAVEL,
)


@pytest.mark.parametrize(
    ("mph", "expected"),
    [
        (0, L),
        (24.9, L),
        (25, M),
        (34, M),
        (34.9, M),
        (35, H),
        (44, H),
        (44.9, H),
        (45, S),
        (54, S),
        (54.9, S),
        (55, N),
        (80, N),
    ],
)
def test_wind_bands_and_exact_boundaries(mph, expected):
    assert wind_level(mph) == expected


@pytest.mark.parametrize(
    ("rate", "expected"),
    [
        (0, L),
        (0.099, L),
        (0.10, M),
        (0.24, M),
        (0.25, H),
        (0.49, H),
        (0.50, S),
        (1.00, S),
        (1.001, N),
        (3, N),
    ],
)
def test_rain_bands_and_exact_boundaries(rate, expected):
    assert rain_level(rate) == expected


@pytest.mark.parametrize(
    ("rate", "expected"),
    [
        (0, L),
        (0.49, L),
        (0.5, M),
        (0.99, M),
        (1.0, H),
        (1.99, H),
        (2.0, S),
        (3.0, S),
        (3.01, N),
        (6, N),
    ],
)
def test_snow_bands_and_exact_boundaries(rate, expected):
    assert snow_level(rate) == expected


def calm(**kw):
    return Weather(**{"wind_mph": 0.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0, **kw})


def test_all_clear_is_low_without_driver():
    risk = assess(calm(), 80_000)
    assert risk.level == L
    assert risk.driver is None
    assert risk.load_rule is None


def test_checkpoint_risk_is_the_worst_of_the_three_hazards():
    risk = assess(calm(wind_mph=26, rain_in_hr=0.3, snow_in_hr=2.5), 10_000)
    assert (risk.wind, risk.rain, risk.snow) == (M, H, S)
    assert risk.level == S
    assert risk.driver == "snow"


@pytest.mark.parametrize("load", [0, 10_000, 80_000])
def test_wind_55_is_no_travel_for_any_load(load):
    risk = assess(calm(wind_mph=55), load)
    assert risk.level == N
    assert risk.load_rule is None  # the band alone already gives No Travel


@pytest.mark.parametrize(
    ("load", "expected"),
    [(29_999, S), (30_000, S), (30_001, N), (80_000, N)],
)
def test_wind_45_to_54_with_load_over_30000_is_no_travel(load, expected):
    risk = assess(calm(wind_mph=50), load)
    assert risk.level == expected
    assert (risk.load_rule is not None) == (expected == N)


@pytest.mark.parametrize(
    ("load", "expected"),
    [(20_000, H), (40_000, H), (40_001, S), (80_000, S)],
)
def test_wind_35_to_44_with_load_over_40000_is_severe(load, expected):
    risk = assess(calm(wind_mph=40), load)
    assert risk.level == expected
    assert risk.driver == "wind"
    assert (risk.load_rule is not None) == (expected == S)


def test_load_rules_apply_on_the_exact_wind_boundaries():
    assert assess(calm(wind_mph=35), 41_000).level == S
    assert assess(calm(wind_mph=45), 31_000).level == N
    assert assess(calm(wind_mph=34.9), 80_000).level == M  # below every load rule


def test_load_rule_never_lowers_a_worse_rain_level():
    risk = assess(calm(wind_mph=40, rain_in_hr=1.5), 50_000)
    assert risk.level == N
    assert risk.driver == "rain"


def test_light_load_in_wind_keeps_the_plain_band():
    assert assess(calm(wind_mph=48), 20_000).level == S


def test_intensity_is_monotonic_and_bounded():
    values = [weather_intensity(calm(wind_mph=w)) for w in range(0, 70, 5)]
    assert values == sorted(values)
    assert values[0] == 0.0
    assert values[-1] == 1.0


def test_intensity_matches_level_edges():
    assert weather_intensity(calm(wind_mph=25)) == pytest.approx(0.25)
    assert weather_intensity(calm(rain_in_hr=0.5)) == pytest.approx(0.75)
    assert weather_intensity(calm(snow_in_hr=1.0)) == pytest.approx(0.5)
