"""Feature flags: settings.FEATURE_<NAME> (bool) or env FEATURE_<NAME>=1; default off."""
import os

from django.conf import settings

_TRUE = {"1", "true", "yes", "on"}


def is_enabled(name: str) -> bool:
    key = f"FEATURE_{name.upper()}"
    if hasattr(settings, key):
        return bool(getattr(settings, key))
    return os.environ.get(key, "").strip().lower() in _TRUE
