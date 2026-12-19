"""صفحه‌های نقشهٔ راه روانشناختی (مشاور/ناظر و دانش‌آموز)."""
from __future__ import annotations

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from platform_core.audit import audit, security_event
from platform_core.models import StudentProfile, User
from platform_core.permissions import student_scope_for

from . import psych_roadmap
from .views import _require_role


def student_view_enabled() -> bool:
    return bool(getattr(settings, "PSYCH_ROADMAP_STUDENT_VIEW", True))


def _scoped_student(request, student_id: int) -> StudentProfile:
    try:
        return student_scope_for(request.user).select_related("user").get(pk=student_id)
    except StudentProfile.DoesNotExist:
        security_event(request, "IDOR_STUDENT")
        raise PermissionDenied("Access denied")


@login_required
def staff_roadmap(request, student_id: int):
    """نقشهٔ راه کامل برای مشاور/ناظر/مدیر فنی (با نمرهٔ هر عامل)."""
    _require_role(request, User.Role.COUNSELOR, User.Role.SUPERVISOR, User.Role.TECH_ADMIN)
    student = _scoped_student(request, student_id)
    audit(request, "roadmap.staff_view", "StudentProfile", student)
    response = render(request, "webui/psych_roadmap.html", {
        "student": student,
        "road": psych_roadmap.build_roadmap(student),
        "released": psych_roadmap.is_released(student.id),
        "can_release": request.user.role == User.Role.COUNSELOR and student_view_enabled(),
        "student_view_enabled": student_view_enabled(),
    })
    response["Cache-Control"] = "no-store, private"
    return response


@require_POST
@login_required
def staff_roadmap_release(request, student_id: int):
    """مشاور نقشهٔ راه را برای دانش‌آموز منتشر یا پنهان می‌کند."""
    _require_role(request, User.Role.COUNSELOR)
    student = _scoped_student(request, student_id)
    if not student_view_enabled():
        raise PermissionDenied("Access denied")
    release = request.POST.get("release") == "1"
    psych_roadmap.set_released(student.id, release)
    audit(request, "roadmap.release" if release else "roadmap.unrelease", "StudentProfile", student)
    messages.success(request, "نقشهٔ راه برای دانش‌آموز منتشر شد." if release else "نقشهٔ راه از دید دانش‌آموز پنهان شد.")
    return redirect("staff_roadmap", student_id=student.id)


@login_required
def student_roadmap(request):
    """نسخهٔ نرم و بدون عدد/برچسب بالینی برای خود دانش‌آموز؛ فقط پس از انتشار توسط مشاور."""
    _require_role(request, User.Role.STUDENT)
    if not student_view_enabled():
        raise PermissionDenied("Access denied")
    student = get_object_or_404(StudentProfile.objects.select_related("user"), user=request.user)
    if getattr(settings, "PSYCH_ROADMAP_REQUIRE_RELEASE", False) and not psych_roadmap.is_released(student.id):
        messages.error(request, "نقشهٔ راه شما هنوز توسط مشاورتان منتشر نشده است.")
        return redirect("student_dashboard")
    road = psych_roadmap.build_roadmap(student)
    audit(request, "roadmap.student_view", "StudentProfile", student)
    response = render(request, "webui/student_roadmap.html", {"student": student, "road": road})
    response["Cache-Control"] = "no-store, private"
    return response
