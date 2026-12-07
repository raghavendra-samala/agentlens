import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("AGENTLENS_DATA", BASE_DIR / ".local"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
SECRET_KEY = os.environ.get("SECRET_KEY", "")
if not SECRET_KEY:
    secret_path = DATA_DIR / ".secret"
    try:
        with secret_path.open("x") as handle:
            handle.write(secrets.token_urlsafe(56))
    except FileExistsError:
        pass
    SECRET_KEY = secret_path.read_text()

DEBUG = False
STATIC_URL = "/static/"
ALLOWED_HOSTS = os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1,[::1]").split(",")
INSTALLED_APPS = ["django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions", "lab"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "lab.middleware.RequestGuard",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "console.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": ["django.template.context_processors.request"]},
    }
]
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": DATA_DIR / "agentlens.sqlite3",
        "TEST": {"NAME": DATA_DIR / f"test-{secrets.token_hex(8)}.sqlite3"},
        "OPTIONS": {"timeout": 20, "transaction_mode": "IMMEDIATE"},
    }
}
if os.environ.get("POSTGRES_HOST"):
    DATABASES["default"] = {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": os.environ["POSTGRES_HOST"],
        "NAME": "agentlens",
        "USER": "agentlens",
        "PASSWORD": (
            Path(os.environ["POSTGRES_PASSWORD_FILE"]).read_text().strip()
            if os.getenv("POSTGRES_PASSWORD_FILE")
            else os.environ["POSTGRES_PASSWORD"]
        ),
        "OPTIONS": {"pool": {"min_size": 1, "max_size": 8}},
    }
USE_TZ = True
TIME_ZONE = "UTC"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = os.getenv("HTTPS_ONLY") == "1"
SESSION_COOKIE_AGE = 86400
DATA_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}}
]
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {
        "agentlens": {
            "handlers": ["console"],
            "level": os.getenv("AGENTLENS_LOG_LEVEL", "INFO"),
            "propagate": False,
        }
    },
}
CAPTURE_PAYLOADS = os.getenv("CAPTURE_PAYLOADS", "0") == "1"
