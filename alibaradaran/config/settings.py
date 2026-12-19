"""Django settings for the frozen-frontend psychometric platform."""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "unsafe-development-key-change-me")  # nosec B105: local fallback; deployment check requires override
DEBUG = os.getenv("DJANGO_DEBUG", "0") == "1"
ALLOWED_HOSTS = [h.strip() for h in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",") if h.strip()]
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]
TRUST_PROXY_HEADERS = os.getenv("TRUST_PROXY_HEADERS", "0") == "1"

# Support chat widget -> Bale relay (فقط «بله»؛ تلگرام فعلاً حذف شده تا ارسال/دریافت سریع‌تر شود).
# متغیرهای محیطی: BALE_BOT_TOKEN, BALE_SUPPORT_CHAT_ID, BALE_WEBHOOK_SECRET (اختیاری، فقط برای webhook)
SUPPORT_BOT_PROVIDER = "bale"
SUPPORT_BALE_TOKEN = os.getenv("BALE_BOT_TOKEN", "")
SUPPORT_BALE_CHAT_ID = os.getenv("BALE_SUPPORT_CHAT_ID", "")
SUPPORT_BALE_WEBHOOK_SECRET = os.getenv("BALE_WEBHOOK_SECRET", "")


# --- quiz24.ir (آزمون‌های درسی): بانک سوال و برگزاری آزمون ---
QUIZ24_API_KEY = os.getenv("QUIZ24_API_KEY", "").strip()
QUIZ24_SCHOOL_ID = os.getenv("QUIZ24_SCHOOL_ID", "").strip()   # «شناسه مدرسه» (userId) در پنل quiz24
QUIZ24_BASE_URL = os.getenv("QUIZ24_BASE_URL", "https://www.quiz24.ir/api/v1").rstrip("/")
QUIZ24_TIMEOUT_SECONDS = int(os.getenv("QUIZ24_TIMEOUT_SECONDS", "20"))

# پنل پیامک (ارسال پیامک به دانش‌آموزان). SMS_PROVIDER خالی = غیرفعال.
# مقدارهای ممکن: console (آزمایشی، چیزی ارسال نمی‌شود) | kavenegar | smsir | melipayamak | parsian | parsian_url
SMS_PROVIDER = os.getenv("SMS_PROVIDER", "").strip().lower()
SMS_API_KEY = os.getenv("SMS_API_KEY", "")
SMS_SENDER = os.getenv("SMS_SENDER", "")          # شمارهٔ خط ارسال (برای sms.ir و ملی‌پیامک الزامی)
SMS_USERNAME = os.getenv("SMS_USERNAME", "")      # فقط ملی‌پیامک
SMS_PASSWORD = os.getenv("SMS_PASSWORD", "")      # ملی‌پیامک و پارسیان پیامک
SMS_API_URL = os.getenv("SMS_API_URL", "").strip()  # فقط parsian: آدرس کامل متد SendSMS وبسرویس
SMS_PARSIAN_USER_KEY = os.getenv("SMS_PARSIAN_USER_KEY", "").strip()  # خالی = خودکار: uname برای آدرس getData.php، وگرنه user
SMS_URL_OK_PATTERN = os.getenv("SMS_URL_OK_PATTERN", "").strip()  # فقط parsian_url: عبارت منظمِ پاسخ موفق (خالی = هر HTTP 200 غیرخالی)
SMS_TIMEOUT_SECONDS = int(os.getenv("SMS_TIMEOUT_SECONDS", "10"))
SMS_MAX_LENGTH = int(os.getenv("SMS_MAX_LENGTH", "500"))                    # حداکثر کاراکتر متن
SMS_MAX_RECIPIENTS_PER_SEND = int(os.getenv("SMS_MAX_RECIPIENTS_PER_SEND", "1000"))
SMS_MAX_SENDS_PER_HOUR = int(os.getenv("SMS_MAX_SENDS_PER_HOUR", "20"))     # برای هر کاربر

# Student result visibility. By default a student NEVER sees any result (the
# platform is counselor-only). The tests listed here are the only exception:
# their score/interpretation page is shown to the student who took them.
# Values are matched against Test.code (case-insensitive, whitespace-trimmed).
# To expose another test to students, add its code here -- nothing else.
STUDENT_RESULT_VISIBLE_TEST_CODES = frozenset({
    "HOLLAND_TEST",
    "MBTI",
    "MULTIPLE_INTELLIGENCES",
    "DISC",
    "LOWRY_COLORS",
})

# نقشهٔ راه روانشناختی: صفحهٔ دانش‌آموز (بدون عدد و برچسب بالینی) فقط وقتی مشاور آن را منتشر کند دیده می‌شود.
# برای خاموش‌کردن کامل نسخهٔ دانش‌آموز: PSYCH_ROADMAP_STUDENT_VIEW=0
# اگر 1 باشد، دانش‌آموز فقط پس از «انتشار» توسط مشاور مسیرش را می‌بیند (پیش‌فرض: همیشه نمایش)
PSYCH_ROADMAP_REQUIRE_RELEASE = os.getenv("PSYCH_ROADMAP_REQUIRE_RELEASE", "0").strip().lower() in {"1", "true", "yes", "on"}
PSYCH_ROADMAP_STUDENT_VIEW = os.getenv("PSYCH_ROADMAP_STUDENT_VIEW", "1").strip().lower() not in {"0", "false", "no", "off"}

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "platform_core",
    "webui",
    "conference",
    "api",
]

MIDDLEWARE = [
    "platform_core.middleware.SlowRequestLogMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "platform_core.middleware.TextGZipMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.http.ConditionalGetMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "platform_core.middleware.LegacyCsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "platform_core.middleware.LastSeenMiddleware",
    "platform_core.middleware.DisabledAccountMiddleware",
    "platform_core.middleware.MaintenanceModeMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "platform_core.middleware.SecurityHeadersMiddleware",
]

ROOT_URLCONF = "config.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "webui" / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "platform_core.context_processors.legacy_csrf",
                "platform_core.context_processors.notifications_bell",
                "platform_core.context_processors.seo",
            ],
        },
    },
]
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASE_URL = os.getenv("DATABASE_URL", "")
if DATABASE_URL.startswith("postgres"):
    from urllib.parse import urlparse

    parsed = urlparse(DATABASE_URL)
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": parsed.path.lstrip("/"),
            "USER": parsed.username,
            "PASSWORD": parsed.password,
            "HOST": parsed.hostname,
            "PORT": parsed.port or 5432,
            "CONN_MAX_AGE": 120,
            "CONN_HEALTH_CHECKS": True,
            "OPTIONS": {"sslmode": os.getenv("POSTGRES_SSLMODE", "prefer")},
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / os.getenv("SQLITE_NAME", "db.sqlite3"),
        }
    }

AUTH_USER_MODEL = "platform_core.User"
AUTHENTICATION_BACKENDS = ["platform_core.backends.EmailBackend"]

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.filebased.FileBasedCache",
        "LOCATION": os.getenv("DJANGO_CACHE_LOCATION", "/tmp/psychometric-django-cache"),
        "TIMEOUT": 900,
        "OPTIONS": {"MAX_ENTRIES": 10000},
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
]

LANGUAGE_CODE = "fa-ir"
TIME_ZONE = os.getenv("DJANGO_TIME_ZONE", "Asia/Tehran")
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    # Keep the non-manifest backend so a deployment cannot fail with a 500
    # merely because collectstatic/manifest generation was skipped or stale.
    # Same compressed WhiteNoise storage as before, plus "?v=<content hash>" on the
    # CSS/JS/JSON URLs rendered by {% static %}. No manifest, no collectstatic
    # dependency: if a hash cannot be computed the plain URL is used (see
    # platform_core/staticstorage.py).
    "staticfiles": {"BACKEND": "platform_core.staticstorage.VersionedStaticFilesStorage"},
}
# Static files keep their stable names on disk. Files that are not covered by the
# content-hash URLs below keep revalidating on every request (max-age 0), which
# is what prevents stale CSS/JS after a deployment.
WHITENOISE_MAX_AGE = int(os.getenv("WHITENOISE_MAX_AGE", "0"))
# فایل‌های CSS/JS مستقیم از پوشهٔ static پروژه سرو شوند تا اگر روی هاست فراموش شد
# `collectstatic` اجرا شود (یا staticfiles قدیمی ماند)، سایت بدون استایل/اسکریپت نماند.
WHITENOISE_USE_FINDERS = True


# کش بلندمدت برای فایل‌های ثابت. آدرس CSS/JS/JSON با «?v=<هش محتوا>» ساخته می‌شود
# (platform_core/staticstorage.py)، پس با هر تغییر فایل آدرس عوض می‌شود و مرورگر
# فایل جدید را می‌گیرد. برای برگرداندن به رفتار قبلی: STATIC_LONG_CACHE=0
STATIC_LONG_CACHE = os.getenv("STATIC_LONG_CACHE", "1").strip().lower() not in {"0", "false", "no", "off"}
_IMMUTABLE_EXTENSIONS = (".css", ".js", ".json", ".woff2")
# فایل‌های بستهٔ شخص ثالث (ادمین جنگو و DRF) با آدرس بدون نسخه هم لود می‌شوند؛ کش بلند نمی‌گیرند.
_NO_LONG_CACHE_PREFIXES = ("/static/admin/", "/static/rest_framework/")


def _whitenoise_headers(headers, path, url):
    """عکس‌های ثابت (لوگو، عکس مشاوران، بنر) را یک ماه کش کن؛ CSS/JS/فونت با آدرس نسخه‌دار را یک سال."""
    clean = url.replace("\\", "/")
    if "/img/" in clean:
        headers["Cache-Control"] = "public, max-age=2592000"
    elif STATIC_LONG_CACHE and clean.lower().endswith(_IMMUTABLE_EXTENSIONS) and not clean.startswith(_NO_LONG_CACHE_PREFIXES):
        headers["Cache-Control"] = "public, max-age=31536000, immutable"


WHITENOISE_ADD_HEADERS_FUNCTION = _whitenoise_headers

# --- سئو -------------------------------------------------------------
# آدرس اصلی سایت، مثلاً https://example.ir  (بدون اسلش آخر). اگر خالی باشد از خود درخواست ساخته می‌شود.
SITE_URL = os.getenv("SITE_URL", "").strip().rstrip("/")
# کد تأیید مالکیت Google Search Console و Bing Webmaster (فقط مقدار content)
GOOGLE_SITE_VERIFICATION = os.getenv("GOOGLE_SITE_VERIFICATION", "").strip()
BING_SITE_VERIFICATION = os.getenv("BING_SITE_VERIFICATION", "").strip()
MEDIA_URL = "/media/"
# Uploaded files (avatars, course covers/videos, seminar posters ...). Keep this
# OUTSIDE the project folder (or on a persistent Docker volume) so that deploying
# a new version of the project never deletes the uploads, e.g. MEDIA_ROOT=/var/lib/academy-media
MEDIA_ROOT = Path(os.getenv("MEDIA_ROOT", "").strip() or (BASE_DIR / "media"))
# Bulky, fast-growing data (direct chats, support tickets, audit/security logs ...) is kept as
# JSON / JSONL files here instead of in the database. Like MEDIA_ROOT, put it on a persistent
# volume / outside the project folder, e.g. DATA_ROOT=/var/lib/academy-data
DATA_ROOT = Path(os.getenv("DATA_ROOT", "").strip() or (BASE_DIR / "datastore"))

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_URL = "/login"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = os.getenv("DJANGO_SECURE_COOKIES", "0") == "1"
SESSION_COOKIE_AGE = int(os.getenv("SESSION_COOKIE_AGE", "28800"))
SESSION_SAVE_EVERY_REQUEST = False  # نشست ۸ ساعته؛ نوشتن در دیتابیس با هر درخواست سایت را کند می‌کرد
SESSION_EXPIRE_AT_BROWSER_CLOSE = False  # مرورگر موبایل با حذف تب/کوکی نشست، کاربر را وسط آزمون بیرون نمی‌اندازد
CSRF_COOKIE_AGE = 60 * 60 * 24 * 30
CSRF_FAILURE_VIEW = "platform_core.csrf_views.csrf_failure"
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_HSTS_SECONDS = int(os.getenv("SECURE_HSTS_SECONDS", "0"))
SECURE_HSTS_INCLUDE_SUBDOMAINS = SECURE_HSTS_SECONDS > 0
if TRUST_PROXY_HEADERS:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
X_FRAME_OPTIONS = "DENY"
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
# فرم پنل پیامک برای هر دانش‌آموزِ انتخاب‌شده یک فیلد می‌فرستد (پیش‌فرض جنگو ۱۰۰۰ است).
DATA_UPLOAD_MAX_NUMBER_FIELDS = 5000
FILE_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024

EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "noreply@example.invalid")

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "EXCEPTION_HANDLER": "api.exceptions.safe_exception_handler",
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.UserRateThrottle", "rest_framework.throttling.AnonRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {"user": "120/min", "anon": "20/min"},
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"json": {"format": "%(levelname)s %(name)s %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "json"}},
    "root": {"handlers": ["console"], "level": os.getenv("LOG_LEVEL", "INFO")},
    "loggers": {
        "django.security": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        "platform_core": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}
