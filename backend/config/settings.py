"""Django settings. Every value has a default so `docker compose up` works without a .env."""
import os

env = os.environ.get

SECRET_KEY = env("DJANGO_SECRET_KEY", "dev-insecure-key")
DEBUG = False  # DEBUG keeps every SQL query in memory -> leaks over 60k inserts
ALLOWED_HOSTS = env("ALLOWED_HOSTS", "*").split(",")
CORS_ALLOW_ORIGIN = env("CORS_ALLOW_ORIGIN", "*")

INSTALLED_APPS = ["mall.store"]
# No CSRF/session/auth: there is no login, and CSRF would reject the harness's POSTs.
MIDDLEWARE = ["mall.api.middleware.CorsMiddleware"]
ROOT_URLCONF = "config.urls"
APPEND_SLASH = False
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("POSTGRES_DB", "mall"),
        "USER": env("POSTGRES_USER", "mall"),
        "PASSWORD": env("POSTGRES_PASSWORD", "mall"),
        "HOST": env("POSTGRES_HOST", "localhost"),
        "PORT": env("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": 600,
        "CONN_HEALTH_CHECKS": True,
    }
}

DATA_UPLOAD_MAX_MEMORY_SIZE = 64 * 1024 * 1024  # load bodies are up to 25 MB
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}

# Domain knobs (not item data: items always come from the load payload).
MALL_POLICY = env("POLICY", "dp_optimal")
LEDGER_BATCH = 1000
SERIES_POINTS = 500
RING_SIZE = 50
MAX_EVENTS = 200_000
DP_MAX_CELLS = 1_000_000_000
