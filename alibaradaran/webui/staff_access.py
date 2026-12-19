"""«مدیریت مشاوران»: همهٔ دسترسی‌های مشاور / مشاور ناظر / مدیر ناظر یک‌جا (فقط مدیر فنی).

هر دسترسی همان فیلد قبلی UserProfile است؛ منطق دسترسی‌ها (permissions.py) بدون تغییر می‌ماند.
"""
from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from platform_core.audit import audit, security_event
from platform_core.models import User, UserProfile
from platform_core.permissions import SMS_APPROVER_PANEL

from . import profile as profile_tools

STAFF_ROLES = (User.Role.COUNSELOR, User.Role.SUPERVISOR, User.Role.SUPERVISOR_MANAGER)

# کلید فرم، عنوان، توضیح، نقش‌هایی که این دسترسی برایشان معنا دارد
PERMISSIONS = (
    ("assessment_builder_access", "ساخت آزمون روان‌شناختی",
     "آزمون بسازد و ویرایش کند، و خودش منتشر کند. آزمون‌های منتشرشده در بانک آزمون برای همه دیده می‌شود.",
     STAFF_ROLES),
    ("seminar_access", "فرم‌ها و سمینارها",
     "فرم/سمینار بسازد، منتشر کند و ثبت‌نام‌ها را ببیند.",
     (User.Role.COUNSELOR, User.Role.SUPERVISOR)),
    ("scanner_creator_access", "ساخت اکانت اسکنر",
     "فقط بتواند اکانت «اسکنر» همایش بسازد (دسترسی به ثبت‌نامی‌ها، اسکن QR و خروجی)؛ هیچ نقش دیگری نه.",
     (User.Role.COUNSELOR, User.Role.SUPERVISOR)),
    ("sms_access", "پنل پیامک",
     "برای دانش‌آموزان خودش پیامک بفرستد.",
     (User.Role.COUNSELOR, User.Role.SUPERVISOR)),
    ("sms_approver", "تأییدکنندهٔ پیامک",
     "پیامک‌های سایر مشاوران را تأیید یا رد کند (به «پنل ویژه» منتقل می‌شود).",
     (User.Role.COUNSELOR,)),
    ("plan_disabled", "حذف برنامهٔ مطالعاتی",
     "بخش برنامه برای این مشاور و دانش‌آموزانش برداشته شود (فقط آزمون‌ها بماند).",
     (User.Role.COUNSELOR,)),
)


def _require_admin(request):
    if request.user.role != User.Role.TECH_ADMIN or request.user.is_disabled:
        security_event(request, "ROLE_ACCESS_DENIED")
        raise PermissionDenied("Access denied")


def _state(extra: UserProfile | None) -> dict[str, bool]:
    return {
        "assessment_builder_access": bool(extra and extra.assessment_builder_access),
        "seminar_access": bool(extra and extra.seminar_access),
        "scanner_creator_access": bool(extra and extra.scanner_creator_access),
        "sms_access": bool(extra and extra.sms_access),
        "sms_approver": bool(extra and extra.panel == SMS_APPROVER_PANEL),
        "plan_disabled": bool(extra and extra.plan_disabled),
    }


@login_required
def staff_access(request):
    _require_admin(request)
    staff = list(User.objects.filter(role__in=STAFF_ROLES, is_disabled=False).order_by("role", "name", "email"))
    extras = {e.user_id: e for e in UserProfile.objects.filter(user_id__in=[u.id for u in staff])}
    rows = []
    for user in staff:
        state = _state(extras.get(user.id))
        perms = [
            {"key": key, "label": label, "help": help_, "on": state[key]}
            for key, label, help_, roles in PERMISSIONS if user.role in roles
        ]
        rows.append({"user": user, "perms": perms, "on_count": sum(1 for p in perms if p["on"])})
    summary = [
        {"label": label, "count": sum(1 for r in rows for p in r["perms"] if p["key"] == key and p["on"])}
        for key, label, _h, _r in PERMISSIONS
    ]
    role_counts = {row["role"]: row["n"] for row in User.objects.filter(role__in=STAFF_ROLES, is_disabled=False).values("role").annotate(n=Count("id"))}
    return render(request, "webui/staff_access.html", {
        "rows": rows, "summary": summary, "active": "staff_access",
        "counselor_count": role_counts.get(User.Role.COUNSELOR, 0),
    })


@require_POST
@login_required
def staff_access_save(request, user_id: int):
    _require_admin(request)
    target = get_object_or_404(User, pk=user_id, role__in=STAFF_ROLES, is_disabled=False)
    extra = profile_tools.get_extra(target)
    before = _state(extra)
    changed = []
    for key, _label, _help, roles in PERMISSIONS:
        if target.role not in roles:
            continue
        value = request.POST.get(key) == "on"
        if value == before[key]:
            continue
        if key == "sms_approver":
            extra.panel = SMS_APPROVER_PANEL if value else ""
        else:
            setattr(extra, key, value)
        changed.append((key, value))
    if changed:
        extra.save()
        audit(request, "user.staff_access_changed", "User", target, metadata={k: v for k, v in changed})
        messages.success(request, f"دسترسی‌های «{target.name or target.email}» ذخیره شد.")
    else:
        messages.info(request, f"تغییری برای «{target.name or target.email}» ثبت نشد.")
    return redirect("staff_access")
