"""کمک‌تابع sitemap: سمینارهای منتشرشده و دارای ظرفیت."""


def published_seminars_for_sitemap():
    from platform_core.models import Seminar
    from .seminar_views import _closed_reason
    out = []
    for s in Seminar.objects.filter(status=Seminar.Status.PUBLISHED).order_by("-created_at", "-id")[:200]:
        if not _closed_reason(s):
            out.append((s.id, s.updated_at))
    return out
