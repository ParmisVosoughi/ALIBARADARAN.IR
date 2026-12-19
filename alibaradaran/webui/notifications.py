"""اعلان‌های پنل کشویی (زنگوله) برای همهٔ نقش‌ها؛ فقط هفتهٔ اخیر.

دو منبع دارد:
  * ردیف‌های ذخیره‌شدهٔ ``Notification`` (واگذاری آزمون، اجازهٔ تلاش مجدد، ...)
  * برای مشاور: رویدادهای دانش‌آموزان خودش (گزارش برنامه، آزمون تکمیل‌شده)

خروجی هر دو یک قالب یکسان است تا پنل دسکتاپ، زنگولهٔ موبایل و صفحهٔ
«مشاهده همه» همگی از یک فهرست استفاده کنند.
"""
from __future__ import annotations

from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from platform_core.models import Notification, StudyPlanItem, TestAttempt, User
from platform_core.permissions import student_scope_for

# kind -> (tone, icon, url)
_STORED_META = {
    "ASSESSMENT_ASSIGNED": ("violet", "doc", "/student"),
    "RETAKE_GRANTED": ("green", "refresh", "/student"),
    "ATTEMPT_SUBMITTED": ("blue", "doc", "/counselor"),
    "SUPERVISOR_REREVIEW": ("orange", "chart", "/counselor"),
    "PLAN_ITEM_ADDED": ("green", "calendar", "/student/plan"),
    "PLAN_FEEDBACK": ("orange", "chat", "/counselor/home"),
    "PLAN_FEEDBACK_ACK": ("green", "check", "/supervisor"),
    "SESSION_SCHEDULED": ("blue", "calendar", "/student/sessions"),
    "SESSION_REPORT_SHARED": ("green", "chat", "/student/sessions"),
    "UPLOADED_EXAM": ("violet", "doc", "/student/quizzes"),
    "SMS_APPROVAL": ("orange", "chat", "/sms/approvals"),
    "SMS_DECISION": ("green", "check", "/sms/history"),
    "PLAN_ITEM_ADDED_SUPERVISOR": ("blue", "calendar", "/supervisor#sup-plans"),
}
_DEFAULT_META = ("violet", "bell", "")

# اعلان‌ها فقط یک هفته نمایش داده می‌شوند و بعد از آن برای همیشه پاک می‌شوند.
RETENTION_DAYS = 7


def _cutoff():
    return timezone.now() - timedelta(days=RETENTION_DAYS)


def purge_expired(user: User | None = None) -> int:
    """Delete stored notifications older than a week (for one user, or all)."""
    qs = Notification.objects.filter(created_at__lt=_cutoff())
    if user is not None:
        qs = qs.filter(recipient=user)
    deleted, _ = qs.delete()
    return deleted


def _stored_items(user: User, limit: int) -> list[dict]:
    rows = Notification.objects.filter(recipient=user, created_at__gte=_cutoff()).order_by("-created_at", "-id")[:limit]
    items = []
    for row in rows:
        tone, icon, url = _STORED_META.get(row.kind, _DEFAULT_META)
        items.append({
            "tone": tone, "icon": icon, "title": row.title, "subtitle": row.body,
            "at": row.created_at, "url": url, "unread": row.read_at is None, "stored_id": row.id,
        })
    return items


def _counselor_items(user: User, limit: int) -> list[dict]:
    student_ids = list(student_scope_for(user).values_list("id", flat=True))
    if not student_ids:
        return []
    from platform_core.permissions import plan_disabled_for
    plan_events = [] if plan_disabled_for(user) else (
        StudyPlanItem.objects.filter(student_id__in=student_ids, updated_at__gte=_cutoff())
        .filter(Q(is_done=True) | ~Q(student_report=""))
        .select_related("student__user").order_by("-updated_at")[:limit]
    )
    attempts = (
        TestAttempt.objects.filter(assignment__student_id__in=student_ids, submitted_at__isnull=False, submitted_at__gte=_cutoff())
        .select_related("assignment__student__user", "assignment__test_version__test")
        .order_by("-submitted_at")[:limit]
    )
    items = []
    for item in plan_events:
        reported = bool(item.student_report)
        name = item.student.user.name
        if reported:
            detail = item.student_report if len(item.student_report) <= 60 else item.student_report[:59] + "…"
            title, subtitle = f"{name} گزارش نوشت", f"{item.subject}: {detail}"
        else:
            title, subtitle = f"{name} مورد را انجام داد", item.subject
        items.append({
            "tone": "violet" if reported else "green", "icon": "chat" if reported else "calendar",
            "title": title, "subtitle": subtitle,
            "at": item.updated_at, "url": f"/students/{item.student_id}#ws-plan", "unread": False,
        })
    for attempt in attempts:
        student = attempt.assignment.student
        items.append({
            "tone": "blue", "icon": "doc",
            "title": f"آزمون تکمیل شد: {attempt.assignment.test_version.test.title}",
            "subtitle": f"دانش‌آموز: {student.user.name}",
            "at": attempt.submitted_at, "url": f"/attempts/{attempt.id}", "unread": False,
        })
    return items


def notifications_for(user: User, limit: int = 20) -> list[dict]:
    """Newest-first notifications for any role (empty list when none)."""
    if not getattr(user, "is_authenticated", False):
        return []
    from django.core.cache import cache
    if cache.add(f"notif:purged:{user.pk}", 1, 600):  # حذف اعلان‌های قدیمی لازم نیست روی هر صفحه اجرا شود
        purge_expired(user)
    items = _stored_items(user, limit)
    if user.role == User.Role.COUNSELOR:
        items += _counselor_items(user, limit)
    items.sort(key=lambda n: n["at"], reverse=True)
    return items[:limit]


def unread_count(user: User) -> int:
    if not getattr(user, "is_authenticated", False):
        return 0
    return Notification.objects.filter(recipient=user, read_at__isnull=True, created_at__gte=_cutoff()).count()


def mark_all_read(user: User) -> None:
    Notification.objects.filter(recipient=user, read_at__isnull=True).update(read_at=timezone.now())


def notify(*, organization, recipient, kind: str, title: str, body: str = "") -> None:
    """Create a stored notification (never put answers/scores/notes in it)."""
    if recipient is None:
        return
    Notification.objects.create(organization=organization, recipient=recipient, kind=kind, title=title, body=body)
