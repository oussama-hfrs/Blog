from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BASE_DIR.parent

env = environ.Env(DEBUG=(bool, False))
environ.Env.read_env(PROJECT_ROOT / ".env")

SECRET_KEY = env("SECRET_KEY")
DEBUG = env.bool("DEBUG", default=False)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=[])
SITE_URL = env("SITE_URL", default="http://localhost:8000").rstrip("/")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sitemaps",
    "posts.apps.PostsConfig",
    "accounts.apps.AccountsConfig",
    "comments.apps.CommentsConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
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
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "django.template.context_processors.i18n",
                "accounts.context_processors.unread_notification_count",
                "posts.context_processors.language_alternates",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    "default": env.db(
        "DATABASE_URL",
        default="sqlite:///" + str(BASE_DIR / "db.sqlite3"),
    ),
}

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": (
            "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"
        ),
    },
    {
        "NAME": ("django.contrib.auth.password_validation.MinimumLengthValidator"),
    },
    {
        "NAME": ("django.contrib.auth.password_validation.CommonPasswordValidator"),
    },
    {
        "NAME": ("django.contrib.auth.password_validation.NumericPasswordValidator"),
    },
]

LANGUAGE_CODE = "en"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
LANGUAGES = [
    ("en", "English"),
    ("fr", "Français"),
    ("ar", "العربية"),
]
LOCALE_PATHS = [BASE_DIR / "locale"]

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
EMAIL_BACKEND = env(
    "EMAIL_BACKEND",
    default=env(
        "MAILER_BACKEND",
        default="django.core.mail.backends.console.EmailBackend",
    ),
)

X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SESSION_COOKIE_HTTPONLY = True
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "accounts:dashboard"
LOGOUT_REDIRECT_URL = "posts:home"
REQUIRE_VERIFIED_EMAIL_TO_PUBLISH = env.bool(
    "REQUIRE_VERIFIED_EMAIL_TO_PUBLISH",
    default=False,
)
REPORT_AUTO_HIDE_THRESHOLD = env.int("REPORT_AUTO_HIDE_THRESHOLD", default=3)
COMMENT_TRUSTED_THRESHOLD = env.int("COMMENT_TRUSTED_THRESHOLD", default=3)

# Daily article image generation
DAILY_ARTICLE_IMAGE_MODE = env(
    "DAILY_ARTICLE_IMAGE_MODE",
    default="auto",
)
DAILY_ARTICLE_IMAGE_MAX_BYTES = env.int(
    "DAILY_ARTICLE_IMAGE_MAX_BYTES",
    default=8 * 1024 * 1024,
)
DAILY_ARTICLE_IMAGE_ALLOWED_HOSTS = env.list(
    "DAILY_ARTICLE_IMAGE_ALLOWED_HOSTS",
    default=["images.unsplash.com", "api.unsplash.com"],
)
DAILY_ARTICLE_IMAGE_REQUIRED = env.bool(
    "DAILY_ARTICLE_IMAGE_REQUIRED",
    default=False,
)
DAILY_ARTICLE_LANGUAGES = env.list(
    "DAILY_ARTICLE_LANGUAGES",
    default=["en"],
)
UNSPLASH_ACCESS_KEY = env(
    "UNSPLASH_ACCESS_KEY",
    default="",
)
