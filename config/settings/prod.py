from .base import *  # noqa: F403
from .base import env

if not env("DJANGO_SECRET_KEY", default=""):
    raise RuntimeError("DJANGO_SECRET_KEY zorunlu")
DEBUG = False
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
