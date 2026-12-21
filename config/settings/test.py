import tempfile

from .base import *  # noqa: F403

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
REST_FRAMEWORK = {**REST_FRAMEWORK, "DEFAULT_THROTTLE_CLASSES": []}  # noqa
AXES_FAILURE_LIMIT = 3          # small, so lockout tests are quick
AXES_COOLOFF_TIME = 1
BACKUP_KEY = ""                 # tests set their own key
DATA_DIR = Path(tempfile.mkdtemp(prefix="todo-test-"))  # noqa: F405
BACKUP_DIR = DATA_DIR / "backups"
OTP_TOTP_THROTTLE_FACTOR = 0     # no sleep between wrong TOTP tries in tests
