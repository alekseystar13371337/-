import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(os.getenv("SPORTADMIN_ENV_FILE") or BASE_DIR.parent / ".env")


def flag(name, default=False):
    return os.getenv(name, str(int(default))) == "1"


def env_list(name, default=""):
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


DEMO = flag("SPORTADMIN_DEMO", True)
DEBUG = flag("DJANGO_DEBUG", DEMO)
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "demo-local-only-not-for-production" if DEMO else "")
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1" if DEMO else "")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000" if DEMO else "")
ROOT_URLCONF = "sportadmin.urls"
WSGI_APPLICATION = "sportadmin.wsgi.application"
INSTALLED_APPS = ["django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions", "club"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "club.http.PrivateApiMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
CSRF_FAILURE_VIEW = "club.http.csrf_failed"
LANGUAGE_CODE = "ru"
TIME_ZONE = "Europe/Moscow"
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = not DEMO
SESSION_COOKIE_AGE = 12 * 60 * 60
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
if not DEMO:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 31536000

postgres = None if DEMO and flag("SPORTADMIN_DEMO_SQLITE") else os.getenv("POSTGRES_HOST")
if postgres:
    ssl_mode = os.getenv("POSTGRES_SSLMODE", "disable" if DEMO else "verify-full")
    options = {"sslmode": ssl_mode}
    if os.getenv("POSTGRES_SSLROOTCERT"):
        options["sslrootcert"] = os.environ["POSTGRES_SSLROOTCERT"]
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": postgres,
        "PORT": os.getenv("POSTGRES_PORT", "5432"),
        "NAME": os.getenv("POSTGRES_DB", "sportadmin"),
        "USER": os.getenv("POSTGRES_USER", "sportadmin"),
        "PASSWORD": os.getenv("POSTGRES_PASSWORD", ""),
        "OPTIONS": options,
    }}
else:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "demo.sqlite3", "OPTIONS": {"timeout": 15, "transaction_mode": "IMMEDIATE"}}}

DOCUMENTS_ENABLED = flag("DOCUMENTS_ENABLED", DEMO)
MEDICAL_ENABLED = flag("MEDICAL_ENABLED")
CLAMAV_HOST = os.getenv("CLAMAV_HOST", "")
CLAMAV_PORT = int(os.getenv("CLAMAV_PORT", "3310"))
DATA_KEYS = env_list("SPORTADMIN_DATA_KEYS")
PUBLIC_LEADS_ENABLED = flag("PUBLIC_LEADS_ENABLED", DEMO)
PUBLIC_CLIENT_SIGNUP_ENABLED = flag("PUBLIC_CLIENT_SIGNUP_ENABLED", DEMO)
PUBLIC_ANALYTICS_ENABLED = flag("PUBLIC_ANALYTICS_ENABLED", DEMO)
POLICY_VERSION = os.getenv("CONSENT_VERSION", "demo-1" if DEMO else "")
POLICY_URL = os.getenv("PRIVACY_POLICY_URL", "")
CLIENT_CONSENT_URL = os.getenv("CLIENT_CONSENT_URL", "")
CONSENT_URL = os.getenv("LEAD_CONSENT_URL", "")
METRIKA_TOKEN = os.getenv("YANDEX_METRIKA_TOKEN", "")
DIRECT_TOKEN = os.getenv("YANDEX_DIRECT_TOKEN", "")
MAX_UPLOAD_BYTES = 8 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = MAX_UPLOAD_BYTES + 1024 ** 2
FILE_UPLOAD_MAX_MEMORY_SIZE = DATA_UPLOAD_MAX_MEMORY_SIZE

if not DEMO:
    if DEBUG or len(SECRET_KEY) < 50 or not ALLOWED_HOSTS or not CSRF_TRUSTED_ORIGINS:
        raise ImproperlyConfigured("Укажите параметры HTTPS и секрет Django для эксплуатации.")
    if not postgres or not DATABASES["default"]["PASSWORD"] or ssl_mode != "verify-full":
        raise ImproperlyConfigured("Для эксплуатации нужна PostgreSQL-совместимая БД с проверяемым TLS.")
    if not DATA_KEYS or (DOCUMENTS_ENABLED and not CLAMAV_HOST):
        raise ImproperlyConfigured("Укажите ключ данных и, для загрузки файлов, адрес локального антивируса.")
    def local_path(path):
        return path.startswith("/") and not path.startswith(("//", "/\\"))

    if PUBLIC_LEADS_ENABLED and not (POLICY_VERSION and local_path(POLICY_URL) and local_path(CONSENT_URL)):
        raise ImproperlyConfigured("Для приёма заявок опубликуйте документы оператора и задайте версию согласия.")
    if PUBLIC_CLIENT_SIGNUP_ENABLED and not (POLICY_VERSION and local_path(POLICY_URL) and local_path(CLIENT_CONSENT_URL)):
        raise ImproperlyConfigured("Для регистрации клиентов опубликуйте политику и отдельное согласие.")
    if PUBLIC_ANALYTICS_ENABLED and not local_path(POLICY_URL):
        raise ImproperlyConfigured("Для публичной аналитики опубликуйте политику оператора.")
