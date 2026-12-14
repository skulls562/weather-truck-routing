"""Settings for the test suite: no real waiting, no throttling, no network."""

import os

os.environ.setdefault("DJANGO_SECRET_KEY", "test-secret-key")

from config.settings import *  # noqa: E402, F401, F403

NOMINATIM_MIN_INTERVAL_S = 0.0
HTTP_RETRIES = 0
REST_FRAMEWORK = {  # noqa: F405
    **REST_FRAMEWORK,  # noqa: F405
    "DEFAULT_THROTTLE_CLASSES": [],
}
GEOCODERS = ["nominatim"]  # tests that need Photon override this setting
