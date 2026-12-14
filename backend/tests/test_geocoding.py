"""Photon-first geocoding with Nominatim fallback (network mocked)."""

import json

import pytest
import responses
from django.test import override_settings

from services import geocoding
from services.errors import ExternalServiceError

PHOTON = "https://photon.komoot.io/api/"
NOMINATIM = "https://nominatim.openstreetmap.org/search"

PHOTON_BODY = {
    "features": [
        {
            "geometry": {"coordinates": [-87.62, 41.87]},
            "properties": {
                "name": "Chicago",
                "state": "Illinois",
                "country": "United States",
                "countrycode": "US",
            },
        },
        {
            "geometry": {"coordinates": [2.35, 48.85]},
            "properties": {
                "name": "Chicago",
                "state": "Paris",
                "country": "France",
                "countrycode": "FR",
            },
        },
    ]
}
NOMINATIM_BODY = [
    {"display_name": "Chicago, Illinois, United States", "lat": "41.8", "lon": "-87.6"}
]


@override_settings(GEOCODERS=["photon", "nominatim"])
@responses.activate
def test_photon_result_is_used_and_filtered_by_country():
    responses.add(responses.GET, PHOTON, json=PHOTON_BODY)
    places = geocoding.search("Chicago, IL")
    assert [(p.label, p.lat, p.lon) for p in places] == [
        ("Chicago, Illinois, United States", 41.87, -87.62)
    ]
    assert len(responses.calls) == 1  # Nominatim never called


@override_settings(GEOCODERS=["photon", "nominatim"])
@responses.activate
def test_falls_back_to_nominatim_when_photon_fails():
    responses.add(responses.GET, PHOTON, status=503)
    responses.add(responses.GET, NOMINATIM, body=json.dumps(NOMINATIM_BODY))
    places = geocoding.search("Chicago")
    assert places[0].label == "Chicago, Illinois, United States"


@override_settings(GEOCODERS=["photon", "nominatim"])
@responses.activate
def test_error_is_raised_when_every_provider_fails():
    responses.add(responses.GET, PHOTON, status=503)
    responses.add(responses.GET, NOMINATIM, status=629)
    with pytest.raises(ExternalServiceError):
        geocoding.search("Chicago")


@override_settings(GEOCODERS=["photon", "nominatim"])
@responses.activate
def test_empty_photon_answer_tries_the_next_provider():
    responses.add(responses.GET, PHOTON, json={"features": []})
    responses.add(responses.GET, NOMINATIM, body=json.dumps(NOMINATIM_BODY))
    assert geocoding.search("Chicago")[0].lat == 41.8
