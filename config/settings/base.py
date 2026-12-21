from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent
env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("DJANGO_SECRET_KEY", default="dev-insecure-key")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["127.0.0.1", "localhost", "10.0.2.2"])

INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "rest_framework", "drf_spectacular",
    "apps.core", "apps.projects", "apps.labels", "apps.tasks", "apps.filters",
    "apps.api", "apps.ui",
    "django_q",
    "django_otp", "django_otp.plugins.otp_totp", "django_otp.plugins.otp_static",
    "axes",
    "apps.activity", "apps.reminders", "apps.calendars", "apps.notes", "apps.dashboard",
    "apps.capture", "apps.push", "apps.ocr", "apps.accounts", "apps.ops", "apps.meetings",
    "apps.sync",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "config.middleware.ContentSecurityPolicyMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django_otp.middleware.OTPMiddleware",
    "apps.accounts.middleware.UserPreferencesMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "axes.middleware.AxesMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"], "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages"]},
}]
WSGI_APPLICATION = "config.wsgi.application"
DATABASES = {"default": env.db("DATABASE_URL", default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}")}
LANGUAGE_CODE = "tr"
LANGUAGES = [("tr", "Türkçe"), ("en", "English"), ("ru", "Русский")]
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_URL = "/giris/"
LOGIN_REDIRECT_URL = "/"
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication",
                                       "rest_framework.authentication.BasicAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.UserRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {"user": "600/hour"},
}
SPECTACULAR_SETTINGS = {"TITLE": "Todo API", "VERSION": "1.0.0"}

Q_CLUSTER = {"name": "todo", "orm": "default", "workers": 2, "timeout": 120, "retry": 180, "queue_limit": 50}

# ---- Authentication hardening (django-axes, django-otp) -------------------------------
AUTHENTICATION_BACKENDS = ["axes.backends.AxesStandaloneBackend",
                           "django.contrib.auth.backends.ModelBackend"]
AXES_FAILURE_LIMIT = env.int("AXES_FAILURE_LIMIT", default=5)
AXES_COOLOFF_TIME = env.int("AXES_COOLOFF_HOURS", default=1)  # hours
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
AXES_RESET_ON_SUCCESS = True
AXES_HTTP_RESPONSE_CODE = 429
AXES_LOCKOUT_TEMPLATE = "accounts/lockout.html"
OTP_TOTP_ISSUER = "Todo"

# ---- Data, secrets (env only) ---------------------------------------------------------
DATA_DIR = Path(env("TODO_DATA_DIR", default=str(BASE_DIR / "data")))
BACKUP_KEY = env("TODO_BACKUP_KEY", default="")          # Fernet key (see `yedek_anahtar_uret`)
BACKUP_KEY_FILE = env("TODO_BACKUP_KEY_FILE", default="")
BACKUP_DIR = Path(env("TODO_BACKUP_DIR", default=str(DATA_DIR / "backups")))
BACKUP_KEEP = env.int("TODO_BACKUP_KEEP", default=14)
OCR_MAX_UPLOAD_BYTES = env.int("OCR_MAX_UPLOAD_BYTES", default=15 * 1024 * 1024)
TESSERACT_CMD = env("TESSERACT_CMD", default="tesseract")
OCR_LANGS = "tur+rus+eng"
VAPID_PRIVATE_KEY = env("VAPID_PRIVATE_KEY", default="")  # PEM or path to PEM file
VAPID_PUBLIC_KEY = env("VAPID_PUBLIC_KEY", default="")    # base64url (applicationServerKey)
VAPID_CONTACT = env("VAPID_CONTACT", default="mailto:admin@localhost")
MAIL_INGEST_ENABLED = env.bool("MAIL_INGEST_ENABLED", default=False)
MAIL_IMAP_HOST = env("MAIL_IMAP_HOST", default="")
MAIL_IMAP_PORT = env.int("MAIL_IMAP_PORT", default=993)
MAIL_IMAP_USER = env("MAIL_IMAP_USER", default="")
MAIL_IMAP_PASSWORD = env("MAIL_IMAP_PASSWORD", default="")
MAIL_IMAP_FOLDER = env("MAIL_IMAP_FOLDER", default="INBOX")
MAIL_ALLOWED_SENDERS = [a.lower() for a in env.list("MAIL_ALLOWED_SENDERS", default=[])]
MAIL_OWNER_USERNAME = env("MAIL_OWNER_USERNAME", default="")  # who receives mailed tasks
