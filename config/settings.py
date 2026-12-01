import os
from datetime import timedelta
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")

# Середовище запуску
DJANGO_ENV = os.getenv("DJANGO_ENV", "development").lower()

if DJANGO_ENV not in ("development", "production"):
    raise ImproperlyConfigured("DJANGO_ENV має бути development або production.")

# Секретний ключ
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY")

if not SECRET_KEY or SECRET_KEY == "your-secret-key-here":
    raise ImproperlyConfigured(
        "Вкажіть DJANGO_SECRET_KEY у файлі .env або змінних оточення."
    )

# Налаштування dev / prod
DEBUG = os.getenv(
    "DJANGO_DEBUG",
    "true" if DJANGO_ENV == "development" else "false",
).lower() in ("true", "1", "yes")

if DJANGO_ENV == "production" and DEBUG:
    raise ImproperlyConfigured("У production DJANGO_DEBUG повинен бути False.")

ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv(
        "DJANGO_ALLOWED_HOSTS",
        "127.0.0.1,localhost" if DJANGO_ENV == "development" else "",
    ).split(",")
    if host.strip()
]

if DJANGO_ENV == "production" and (not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS):
    raise ImproperlyConfigured(
        "У production необхідно вказати конкретні DJANGO_ALLOWED_HOSTS."
    )


INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "drf_spectacular",
    "django_filters",
    "corsheaders",
    "learning",
]


MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "learning.middleware.RequestSizeLimitMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]


ROOT_URLCONF = "config.urls"


TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]


WSGI_APPLICATION = "config.wsgi.application"


DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}


AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


LANGUAGE_CODE = "uk"

TIME_ZONE = "Europe/Kyiv"

USE_I18N = True

USE_TZ = True


STATIC_URL = "static/"

STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 5,
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "EXCEPTION_HANDLER": "learning.exceptions.custom_exception_handler",
}


# JWT-автентифікація
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "ALGORITHM": "HS256",
    "SIGNING_KEY": SECRET_KEY,
    "AUTH_TOKEN_CLASSES": ("rest_framework_simplejwt.tokens.AccessToken",),
}


SPECTACULAR_SETTINGS = {
    "TITLE": "Online Learning Platform API",
    "DESCRIPTION": (
        "API платформи онлайн-навчання з JWT-автентифікацією, "
        "рольовою авторизацією RBAC та налаштуваннями безпеки."
    ),
    "VERSION": "1.0.0",
    "COMPONENT_SPLIT_REQUEST": True,
    "SWAGGER_UI_SETTINGS": {
        "persistAuthorization": False,
    },
}


MEDIA_URL = "/media/"

MEDIA_ROOT = BASE_DIR / "media"

MAX_UPLOAD_SIZE = 5 * 1024 * 1024


# Кешування зовнішніх REST-запитів
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "online-learning-cache",
        "TIMEOUT": 300,
    }
}


# Зовнішній REST-сервіс
EXTERNAL_API_URL = os.getenv(
    "EXTERNAL_API_URL",
    "https://jsonplaceholder.typicode.com",
)

EXTERNAL_API_TIMEOUT = float(os.getenv("EXTERNAL_API_TIMEOUT", "5"))

EXTERNAL_API_CACHE_TIMEOUT = int(os.getenv("EXTERNAL_API_CACHE_TIMEOUT", "300"))


# CORS — дозволені адреси клієнта
CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "DJANGO_CORS_ALLOWED_ORIGINS",
        (
            (
                "http://localhost:3000,"
                "http://127.0.0.1:3000,"
                "http://localhost:5173,"
                "http://127.0.0.1:5173"
            )
            if DJANGO_ENV == "development"
            else ""
        ),
    ).split(",")
    if origin.strip()
]

CORS_ALLOW_ALL_ORIGINS = False

CORS_ALLOW_CREDENTIALS = False

CORS_URLS_REGEX = r"^/api/.*$"

CORS_PREFLIGHT_MAX_AGE = 600

if DJANGO_ENV == "production" and any(
    not origin.startswith("https://") for origin in CORS_ALLOWED_ORIGINS
):
    raise ImproperlyConfigured("У production дозволені лише HTTPS-адреси клієнта.")


# CSRF — захист сесій та адміністративної панелі
CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin.strip()
]

CSRF_COOKIE_SAMESITE = "Lax"

SESSION_COOKIE_SAMESITE = "Lax"

SESSION_COOKIE_HTTPONLY = True


# Захисні HTTP-заголовки
SECURE_CONTENT_TYPE_NOSNIFF = True

X_FRAME_OPTIONS = "DENY"

SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"

SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"


# HTTPS та TLS
IS_PRODUCTION = DJANGO_ENV == "production"

SESSION_COOKIE_SECURE = IS_PRODUCTION

CSRF_COOKIE_SECURE = IS_PRODUCTION

SECURE_SSL_REDIRECT = IS_PRODUCTION and os.getenv(
    "DJANGO_SECURE_SSL_REDIRECT", "true"
).lower() in ("true", "1", "yes")

SECURE_HSTS_SECONDS = (
    int(os.getenv("DJANGO_HSTS_SECONDS", "3600")) if IS_PRODUCTION else 0
)

SECURE_HSTS_INCLUDE_SUBDOMAINS = False

SECURE_HSTS_PRELOAD = False


# GitHub OAuth configuration
GITHUB_CLIENT_ID = os.getenv("GITHUB_CLIENT_ID", "").strip()

GITHUB_CLIENT_SECRET = os.getenv("GITHUB_CLIENT_SECRET", "").strip()

GITHUB_REDIRECT_URI = os.getenv(
    "GITHUB_REDIRECT_URI",
    "" if IS_PRODUCTION else "http://127.0.0.1:8000/api/auth/github/callback/",
).strip()

GITHUB_OAUTH_TIMEOUT = 10

GITHUB_OAUTH_STATE_TTL = 600


# Stage 7 — Request validation and upload limits

MAX_JSON_REQUEST_SIZE = 1 * 1024 * 1024

MAX_MULTIPART_REQUEST_SIZE = 6 * 1024 * 1024

DATA_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024

FILE_UPLOAD_MAX_MEMORY_SIZE = 1 * 1024 * 1024

DATA_UPLOAD_MAX_NUMBER_FIELDS = 100

DATA_UPLOAD_MAX_NUMBER_FILES = 1

MAX_COURSE_DESCRIPTION_LENGTH = 10000

MAX_LESSON_CONTENT_LENGTH = 50000


# Stage 7 — Secure OAuth logging

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "hide_oauth_secrets": {
            "()": "learning.logging_filters.OAuthSecretFilter",
        },
    },
    "formatters": {
        "django_server": {
            "()": "django.utils.log.ServerFormatter",
            "format": "[{server_time}] {message}",
            "style": "{",
        },
    },
    "handlers": {
        "secure_server": {
            "class": "logging.StreamHandler",
            "level": "INFO",
            "filters": ["hide_oauth_secrets"],
            "formatter": "django_server",
        },
    },
    "loggers": {
        "django.server": {
            "handlers": ["secure_server"],
            "level": "INFO",
            "propagate": False,
        },
    },
}
