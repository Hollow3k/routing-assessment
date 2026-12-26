import os
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR.parent / ".env")


def env_bool(name, default):
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes"}


def env_list(name, default=""):
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


DEBUG = env_bool("DEBUG", False)
SECRET_KEY = os.getenv("SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("Set SECRET_KEY, or DEBUG=true for local development.")
    SECRET_KEY = "local-development-only"

ON_VERCEL = bool(os.getenv("VERCEL"))
ALLOWED_HOSTS = env_list(
    "ALLOWED_HOSTS", ".vercel.app" if ON_VERCEL else "localhost,127.0.0.1"
)
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "http://localhost:5173")

INSTALLED_APPS = ["corsheaders", "rest_framework", "trips"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

DATABASE_URL = os.getenv("DATABASE_URL", "")
if ON_VERCEL and not DATABASE_URL:
    # Vercel does not keep local files, so SQLite would lose every planned trip.
    raise ImproperlyConfigured("Connect a Postgres database, which sets DATABASE_URL.")
if DATABASE_URL:
    DATABASES = {
        "default": dj_database_url.parse(DATABASE_URL, conn_max_age=60, conn_health_checks=True)
    }
else:
    DATABASES = {
        "default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}
    }
CACHES = {
    # Many small, short-lived weather entries: memory is much faster than the database.
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "OPTIONS": {"MAX_ENTRIES": 20000},
    },
    # Planned trips and TomTom responses survive a restart. Needs `manage.py createcachetable`.
    "trips": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "trip_cache",
        "OPTIONS": {"MAX_ENTRIES": 200},
    },
}

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.ScopedRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {"plan": "15/min", "geocode": "90/min"},
    "EXCEPTION_HANDLER": "trips.errors.api_exception_handler",
    # Set to 1 behind a hosting proxy so rate limits see the visitor's own address.
    "NUM_PROXIES": int(os.getenv("NUM_PROXIES", "1" if ON_VERCEL else "0")),
}

USE_TZ = True
TIME_ZONE = "UTC"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

TOMTOM_API_KEY = os.getenv("TOMTOM_API_KEY", "")

# Open-Meteo's free tier allows about 600 locations a minute, so one trip and its heatmap stay below that.
MAX_WEATHER_POINTS = 330
MAX_HEATMAP_POINTS = 250
