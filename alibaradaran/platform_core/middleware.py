import logging
import os
import time

from django.db import connection
from django.middleware.csrf import CsrfViewMiddleware
from django.middleware.gzip import GZipMiddleware
from django.utils import timezone

logger = logging.getLogger(__name__)


_GZIP_ENABLED = os.getenv("DJANGO_GZIP", "1").strip().lower() not in {"0", "false", "no", "off"}
_GZIP_TYPES = ("text/", "application/json", "application/javascript", "application/xml", "image/svg+xml")


class TextGZipMiddleware(GZipMiddleware):
    """GZip فقط برای پاسخ‌های متنی (HTML/JSON/XML/متن) که هنوز فشرده نشده‌اند.

    * فایل‌های دانلودی (پیوست)، استریم (ویدیو/PDF/فایل‌های بزرگ) و تصاویر دست‌نخورده می‌مانند.
    * فایل‌های ثابت را WhiteNoise خودش از پیش فشرده می‌دهد و اینجا نمی‌رسند.
    * اگر پروکسی جلوی برنامه (مثلاً Caddy) فشرده‌سازی می‌کند، چون سرآیند Content-Encoding
      موجود است، دوباره فشرده نمی‌شود. برای خاموش‌کردن: DJANGO_GZIP=0
    """

    def process_response(self, request, response):
        if not _GZIP_ENABLED:
            return response
        if getattr(response, "streaming", False) or response.has_header("Content-Disposition"):
            return response
        content_type = (response.get("Content-Type") or "").lower()
        if not content_type.startswith(_GZIP_TYPES):
            return response
        return super().process_response(request, response)


class LegacyCsrfViewMiddleware(CsrfViewMiddleware):
    """Accept the frozen form field name `csrf_token` without changing DOM contracts."""

    def process_view(self, request, callback, callback_args, callback_kwargs):
        if request.method == "POST" and "csrf_token" in request.POST and "csrfmiddlewaretoken" not in request.POST:
            data = request.POST.copy()
            data["csrfmiddlewaretoken"] = data.get("csrf_token", "")
            request._post = data
        return super().process_view(request, callback, callback_args, callback_kwargs)



# The only two paths worth letting search engines index are "/" (which just
# redirects) and "/login" -- everything else is a private, authenticated
# student/counselor screen with no business being in a search index. This is
# a defence-in-depth pair with robots.txt's Disallow rules, applied here so
# it automatically covers every current and future private route without
# needing per-template <meta name="robots"> tags.
_SEO_PUBLIC_RE = __import__("re").compile(r"^/seminars/\d+/(register|poster)$")
_SEO_PUBLIC_PATHS = {"/", "/login", "/seminar", "/about", "/counselors", "/honorees", "/faq", "/contact", "/robots.txt", "/sitemap.xml"}


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.headers.setdefault("Content-Security-Policy", "default-src 'self'; style-src 'self'; img-src 'self' data:; form-action 'self'; frame-ancestors 'none'; base-uri 'self'")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if request.user.is_authenticated:
            # Private app pages must never be reused as an old browser/proxy
            # snapshot after a deployment or an admin setting change.
            response.headers.setdefault("Cache-Control", "private, no-store, no-cache, must-revalidate, max-age=0")
            response.headers.setdefault("Pragma", "no-cache")
            response.headers.setdefault("Expires", "0")
        else:
            response.headers.setdefault("Cache-Control", "no-cache, must-revalidate")
        if request.path not in _SEO_PUBLIC_PATHS and not _SEO_PUBLIC_RE.match(request.path) and not request.path.startswith("/static/"):
            response.headers.setdefault("X-Robots-Tag", "noindex, nofollow")
        return response


class LastSeenMiddleware:
    """Update User.last_seen on every authenticated request (throttled to once per minute)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated and not getattr(user, "is_disabled", False):
            now = timezone.now()
            if user.last_seen is None or (now - user.last_seen).total_seconds() > 60:
                from .models import User
                User.objects.filter(pk=user.pk).update(last_seen=now)
        return response


class DisabledAccountMiddleware:
    """Immediately terminate sessions for accounts disabled after login."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated and (not user.is_active or getattr(user, "is_disabled", False)):
            from django.contrib.auth import logout
            from django.http import JsonResponse

            logout(request)
            if request.path.startswith("/api/"):
                return JsonResponse({"detail": "Access denied"}, status=403)
        return self.get_response(request)


# Paths that must keep working even while maintenance mode is on: the login
# screen (so a technical administrator can still sign in), the maintenance
# notice page itself (so redirecting to it doesn't loop), static assets,
# Django's own admin site, basic monitoring endpoints, and
# the support chat widget (so people can still report the outage itself).
_MAINTENANCE_EXEMPT_PATHS = {
    "/", "/login", "/seminar", "/about", "/counselors", "/honorees", "/faq", "/contact", "/logout", "/health", "/heartbeat",
    "/robots.txt", "/sitemap.xml", "/favicon.ico", "/maintenance-notice", "/offline", "/sw.js",
    "/support/send", "/support/thread", "/support/reset",
}
_MAINTENANCE_EXEMPT_PREFIXES = ("/static/", "/admin/", "/support/bale-webhook/")


class MaintenanceModeMiddleware:
    """When maintenance mode is on, show every other user a simple "system is
    updating" page instead of the app, while technical administrators (and
    Django superusers) keep full access so they can finish the update and
    turn it back off."""

    def __init__(self, get_response):
        self.get_response = get_response

    def _bypasses(self, user) -> bool:
        return bool(
            user is not None
            and user.is_authenticated
            and not getattr(user, "is_disabled", False)
            and (user.is_superuser or getattr(user, "role", None) == "TECH_ADMIN")
        )

    def __call__(self, request):
        if request.path in _MAINTENANCE_EXEMPT_PATHS or request.path.startswith(_MAINTENANCE_EXEMPT_PREFIXES):
            return self.get_response(request)

        user = getattr(request, "user", None)
        if self._bypasses(user):
            return self.get_response(request)

        # A DB hiccup here (dropped connection, table briefly locked, etc.)
        # must never take the whole site down -- if we can't even find out
        # whether maintenance mode is on, assume it is NOT and let the
        # request through normally rather than raising a 500.
        try:
            from .models import PlatformSettings

            settings_row = PlatformSettings.objects.filter(pk=1).values("maintenance_mode", "maintenance_message").first()
        except Exception:
            logger.exception("MaintenanceModeMiddleware: failed to read PlatformSettings; letting request through")
            return self.get_response(request)

        if not settings_row or not settings_row["maintenance_mode"]:
            return self.get_response(request)

        message = settings_row["maintenance_message"] or "سامانه در حال بروزرسانی است. لطفاً کمی بعد دوباره تلاش کنید."

        if request.path.startswith("/api/"):
            from django.http import JsonResponse

            response = JsonResponse({"detail": message}, status=503)
            response.headers["Retry-After"] = "300"
            return response

        # Send the browser to a dedicated, always-200-OK page instead of
        # rendering the message directly on top of whatever URL the visitor
        # requested. Some hosting panels / CDNs / reverse proxies rewrite or
        # swallow non-200 responses and show their own generic error page --
        # a plain redirect followed by a normal 200 page sidesteps that
        # entirely and guarantees the actual message is what people see.
        from django.http import HttpResponseRedirect

        return HttpResponseRedirect("/maintenance-notice")


class SlowRequestLogMiddleware:
    """درخواست‌های کند را با تعداد و زمان کوئری‌های دیتابیس در لاگ (stderr.log) می‌نویسد.

    آستانه با متغیر محیطی SLOW_REQUEST_SECONDS (پیش‌فرض ۱٫۵ ثانیه) تنظیم می‌شود؛ برای خاموش‌کردن
    مقدار 0 بگذارید. فقط شمارنده و مسیر ثبت می‌شود، نه محتوای کوئری یا اطلاعات کاربر.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        try:
            self.threshold = float(os.getenv("SLOW_REQUEST_SECONDS", "1.5"))
        except ValueError:
            self.threshold = 1.5

    def __call__(self, request):
        if self.threshold <= 0:
            return self.get_response(request)
        stats = {"n": 0, "t": 0.0}

        def wrapper(execute, sql, params, many, context):
            started = time.perf_counter()
            try:
                return execute(sql, params, many, context)
            finally:
                stats["n"] += 1
                stats["t"] += time.perf_counter() - started

        began = time.perf_counter()
        with connection.execute_wrapper(wrapper):
            response = self.get_response(request)
        total = time.perf_counter() - began
        if total >= self.threshold:
            logger.warning(
                "SLOW %s %s -> %s in %.2fs (db: %d queries, %.2fs)",
                request.method, request.path, getattr(response, "status_code", "?"), total, stats["n"], stats["t"],
            )
        return response
