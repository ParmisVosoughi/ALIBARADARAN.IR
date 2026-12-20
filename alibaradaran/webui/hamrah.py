"""«همراه»: consultation sessions + reports, counselor analytics, student
sessions page and the institute-level counselor performance panel.

All access goes through the existing scopes (``student_scope_for``,
``students_by_counselor_bulk`` ...); nothing here widens a permission.
"""
from __future__ import annotations

import csv
import datetime as _dt

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from platform_core.audit import audit, security_event
from platform_core.models import (
    ConsultationSession, StudentProfile, StudyPlanItem, SupervisorCounselorRelation, User, UserProfile,
)
from platform_core.permissions import plan_disabled_for, student_scope_for, students_by_counselor_bulk

from . import hamrah_metrics as hm
from .notifications import notify
from .study_plan_stats import plan_progress
from .templatetags.jalali_tags import parse_jalali_date
from .views import _parse_plan_time, _plan_local_today, _require_plan_enabled, _require_role

TEXT_MAX = 3000
PAGE_SIZE = 20
PERIODS = (7, 30, 90)
ADMIN_ROLES = (User.Role.SUPERVISOR, User.Role.SUPERVISOR_MANAGER)
TEXT_FIELDS = ("summary", "strengths", "challenges", "next_goals", "follow_up_actions", "private_note")


# ----------------------------------------------------------------- helpers
def _aware(day: _dt.date, at: _dt.time):
    return timezone.make_aware(_dt.datetime.combine(day, at))


def _parse_when(post, prefix="session"):
    """(datetime | None, errors) from a Jalali date field + HH:MM field."""
    errors = []
    day = parse_jalali_date(post.get(f"{prefix}_date", ""))
    if day is None:
        errors.append("تاریخ جلسه معتبر نیست (نمونه: ۱۴۰۵/۰۷/۲۵).")
    at = _parse_plan_time(post.get(f"{prefix}_time", ""), "ساعت جلسه", errors)
    if at is None and not any("ساعت جلسه" in e for e in errors):
        errors.append("ساعت جلسه را وارد کنید (نمونه: 16:30).")
    if errors:
        return None, errors
    return _aware(day, at), []


def _parse_duration(raw, errors):
    raw = str(raw or "45").strip().translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
    if not raw.isdigit() or not (10 <= int(raw) <= 240):
        errors.append("مدت جلسه باید بین ۱۰ تا ۲۴۰ دقیقه باشد.")
        return 45
    return int(raw)


def _scoped_sessions(user):
    return ConsultationSession.objects.filter(student__in=student_scope_for(user)).select_related("student__user")


def _page(request, rows):
    try:
        number = int(request.GET.get("page", "1"))
    except ValueError:
        number = 1
    return Paginator(rows, PAGE_SIZE).get_page(number)


def _qs(request, **override):
    params = {k: v for k, v in request.GET.items() if k != "page" and v}
    params.update({k: v for k, v in override.items() if v not in (None, "")})
    from urllib.parse import urlencode
    return urlencode(params)


# ---------------------------------------------------- counselor: sessions
@login_required
def counselor_sessions(request: HttpRequest):
    _require_role(request, User.Role.COUNSELOR)
    _require_plan_enabled(request)
    students = list(student_scope_for(request.user).select_related("user").order_by("user__name"))
    now = timezone.now()
    sessions = list(_scoped_sessions(request.user))
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    if q:
        sessions = [s for s in sessions if q in s.student.user.name]
    if status in dict(ConsultationSession.Status.choices):
        sessions = [s for s in sessions if s.status == status]
    upcoming = sorted((s for s in sessions if s.status == "SCHEDULED" and s.scheduled_at >= now), key=lambda s: s.scheduled_at)
    pending = sorted((s for s in sessions if hm.needs_report(s, now)), key=lambda s: s.scheduled_at)
    pending_ids = {s.id for s in pending}
    history = [s for s in sessions if s not in upcoming and s.id not in pending_ids]
    return render(request, "webui/hamrah_sessions.html", {
        "students": students, "upcoming": upcoming, "pending": pending,
        "history_page": _page(request, history), "q": q, "status": status,
        "status_choices": ConsultationSession.Status.choices, "qs": _qs(request),
    })


@require_POST
@login_required
def counselor_session_create(request: HttpRequest):
    _require_role(request, User.Role.COUNSELOR)
    _require_plan_enabled(request)
    student = get_object_or_404(student_scope_for(request.user).select_related("user"), pk=request.POST.get("student_id") or 0)
    when, errors = _parse_when(request.POST)
    duration = _parse_duration(request.POST.get("duration_minutes"), errors)
    if errors:
        for e in errors:
            messages.error(request, e)
        return redirect("hamrah_sessions")
    session = ConsultationSession.objects.create(
        organization=student.organization, student=student, counselor=request.user,
        scheduled_at=when, duration_minutes=duration,
    )
    audit(request, "consultation.create", "ConsultationSession", session)
    notify(organization=student.organization, recipient=student.user, kind="SESSION_SCHEDULED",
           title="جلسهٔ مشاورهٔ جدید برای شما ثبت شد", body="زمان جلسه را در صفحهٔ «جلسات مشاوره» ببینید.")
    messages.success(request, "جلسه ثبت شد.")
    return redirect("hamrah_sessions")


@require_POST
@login_required
def counselor_session_instant(request: HttpRequest):
    """«جلسه فوری»: opens a session that starts right now for one student and
    goes straight to its page so the counselor can write the report."""
    _require_role(request, User.Role.COUNSELOR)
    _require_plan_enabled(request)
    student = get_object_or_404(student_scope_for(request.user).select_related("user"), pk=request.POST.get("student_id") or 0)
    session = ConsultationSession.objects.create(
        organization=student.organization, student=student, counselor=request.user,
        scheduled_at=timezone.now(), duration_minutes=45,
    )
    audit(request, "consultation.create", "ConsultationSession", session)
    notify(organization=student.organization, recipient=student.user, kind="SESSION_SCHEDULED",
           title="مشاورت یک جلسهٔ فوری برایت ثبت کرد", body="جزئیات را در صفحهٔ «جلسات مشاوره» ببین.")
    messages.success(request, f"جلسهٔ فوری برای {student.user.name} ثبت شد.")
    return redirect("hamrah_session_edit", session_id=session.id)


@login_required
def counselor_session_edit(request: HttpRequest, session_id: int):
    _require_role(request, User.Role.COUNSELOR)
    _require_plan_enabled(request)
    session = get_object_or_404(_scoped_sessions(request.user), pk=session_id)
    if request.method == "POST":
        errors = []
        status = request.POST.get("status", session.status)
        if status not in dict(ConsultationSession.Status.choices):
            errors.append("وضعیت جلسه معتبر نیست.")
        values = {}
        for field in TEXT_FIELDS:
            text = request.POST.get(field, "").strip()
            if len(text) > TEXT_MAX:
                errors.append(f"هر بخش گزارش نباید بیشتر از {hm.fa(TEXT_MAX)} کاراکتر باشد.")
            values[field] = text
        when = session.scheduled_at
        if request.POST.get("session_date") or request.POST.get("session_time"):
            parsed, when_errors = _parse_when(request.POST)
            errors += when_errors
            if parsed:
                when = parsed
        duration = _parse_duration(request.POST.get("duration_minutes") or session.duration_minutes, errors)
        if status == "HELD" and when > timezone.now():
            errors.append("جلسهٔ آینده را نمی‌توان «برگزار شد» ثبت کرد.")
        if errors:
            for e in errors:
                messages.error(request, e)
            return redirect("hamrah_session_edit", session_id=session.id)
        was_shared = session.share_with_student
        session.status, session.scheduled_at, session.duration_minutes = status, when, duration
        for field, text in values.items():
            setattr(session, field, text)
        session.share_with_student = request.POST.get("share_with_student") == "on"
        if session.reported_at is None and status == "HELD" and values["summary"]:
            session.reported_at = timezone.now()
        session.save()
        audit(request, "consultation.update", "ConsultationSession", session, metadata={"status": status})
        if session.share_with_student and not was_shared and session.has_report:
            notify(organization=session.organization, recipient=session.student.user, kind="SESSION_REPORT_SHARED",
                   title="گزارش یک جلسهٔ مشاوره برای شما ثبت شد", body="در صفحهٔ «جلسات مشاوره» ببینید.")
        messages.success(request, "جلسه ذخیره شد.")
        return redirect("hamrah_sessions")
    local = timezone.localtime(session.scheduled_at)
    from .templatetags.jalali_tags import to_jalali
    return render(request, "webui/hamrah_session_edit.html", {
        "session": session, "status_choices": ConsultationSession.Status.choices,
        "date_value": to_jalali(local), "time_value": local.strftime("%H:%M"), "text_max": TEXT_MAX,
    })


@require_POST
@login_required
def counselor_session_delete(request: HttpRequest, session_id: int):
    _require_role(request, User.Role.COUNSELOR)
    _require_plan_enabled(request)
    session = get_object_or_404(_scoped_sessions(request.user), pk=session_id)
    audit(request, "consultation.delete", "ConsultationSession", session)
    session.delete()
    messages.success(request, "جلسه حذف شد.")
    return redirect("hamrah_sessions")


# ---------------------------------------------------- counselor: analytics
SORTS = {
    "name": lambda r: r["student"].user.name,
    "execution": lambda r: (r["execution"] is None, r["execution"] or 0),
    "last": lambda r: (r["last_activity"] is None, -(r["last_activity"].timestamp() if r["last_activity"] else 0)),
}


@login_required
def counselor_analytics(request: HttpRequest):
    _require_role(request, User.Role.COUNSELOR)
    _require_plan_enabled(request)
    today, now = _plan_local_today(), timezone.now()
    students = list(student_scope_for(request.user).select_related("user").order_by("user__name"))
    ids = [s.id for s in students]
    items_by, sess_by = {i: [] for i in ids}, {i: [] for i in ids}
    all_items = list(StudyPlanItem.objects.filter(student_id__in=ids))
    all_sessions = list(ConsultationSession.objects.filter(student_id__in=ids))
    for it in all_items:
        items_by[it.student_id].append(it)
    for s in all_sessions:
        sess_by[s.student_id].append(s)
    rows = [hm.student_row(st, items_by[st.id], sess_by[st.id], today, now) for st in students]
    followups = hm.counselor_followups(rows, all_sessions, today, now)
    names = {s.id: s for s in students}
    for s in followups["today_sessions"] + followups["pending_reports"]:
        s.student = names.get(s.student_id, s.student)

    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    shown = rows
    if q:
        shown = [r for r in shown if q in r["student"].user.name]
    if status in hm.STATUS_LABELS:
        shown = [r for r in shown if r["status"] == status]
    sort = request.GET.get("sort", "name")
    sort = sort if sort in SORTS else "name"
    shown = sorted(shown, key=SORTS[sort])
    metrics = hm.counselor_metrics(request.user, students, all_items, all_sessions, today, 30, now)
    return render(request, "webui/hamrah_analytics.html", {
        "page": _page(request, shown), "total_students": len(rows), "followups": followups, "metrics": metrics,
        "trend": hm.weekly_trend(all_items, all_sessions, today), "q": q, "status": status, "sort": sort,
        "status_labels": hm.STATUS_LABELS, "qs": _qs(request),
    })


# ------------------------------------------------------------ student side
@login_required
def student_sessions(request: HttpRequest):
    _require_role(request, User.Role.STUDENT)
    _require_plan_enabled(request)
    profile = get_object_or_404(StudentProfile, user=request.user)
    now = timezone.now()
    sessions = list(ConsultationSession.objects.filter(student=profile))
    upcoming = sorted((s for s in sessions if s.status == "SCHEDULED" and s.scheduled_at >= now), key=lambda s: s.scheduled_at)
    # Only reports the counselor chose to share; the private note is never sent.
    reports = [s for s in sessions if s.status == "HELD" and s.share_with_student and s.has_report]
    reports.sort(key=lambda s: s.scheduled_at, reverse=True)
    items = list(profile.study_plan_items.all())
    return render(request, "webui/hamrah_student_sessions.html", {
        "upcoming": upcoming, "next_session": upcoming[0] if upcoming else None,
        "reports_page": _page(request, reports), "progress": plan_progress(items, _plan_local_today()),
        "latest_goals": reports[0].next_goals if reports else "", "qs": _qs(request),
    })


# ------------------------------------------------------------- admin panel
def _admin_counselors(user):
    base = User.objects.filter(role=User.Role.COUNSELOR, organization=user.organization, is_disabled=False)
    if user.role == User.Role.SUPERVISOR_MANAGER:
        return base
    return base.filter(
        supervisor_relations__organization=user.organization, supervisor_relations__supervisor=user,
        supervisor_relations__status="ACTIVE", supervisor_relations__valid_to__isnull=True,
    ).distinct()


def _period(request) -> int:
    try:
        days = int(request.GET.get("days", "30"))
    except ValueError:
        days = 30
    return days if days in PERIODS else 30


def _bundle(counselors, org, days, today, now):
    """{counselor_id: (metrics, students, items, sessions)} in a handful of queries."""
    by_counselor = students_by_counselor_bulk(counselors, org)
    student_owner = {st.id: cid for cid, sts in by_counselor.items() for st in sts}
    start = today - _dt.timedelta(days=max(days, 56) - 1)
    items = StudyPlanItem.objects.filter(student_id__in=student_owner, plan_date__gte=start, plan_date__lte=today)
    sessions = ConsultationSession.objects.filter(student_id__in=student_owner, scheduled_at__gte=_aware(start, _dt.time.min))
    items_by, sess_by = {c.id: [] for c in counselors}, {c.id: [] for c in counselors}
    for it in items:
        items_by[student_owner[it.student_id]].append(it)
    for s in sessions:
        sess_by[student_owner[s.student_id]].append(s)
    plan_off = set(UserProfile.objects.filter(user__in=counselors, plan_disabled=True).values_list("user_id", flat=True))
    return {
        c.id: (hm.counselor_metrics(c, by_counselor[c.id], items_by[c.id], sess_by[c.id], today, days, now, c.id in plan_off),
               by_counselor[c.id], items_by[c.id], sess_by[c.id])
        for c in counselors
    }


ADMIN_SORTS = {
    "name": lambda m: m["counselor"].name,
    "students": lambda m: m["student_count"],
    "timely": lambda m: (m["timely_plan"] is None, m["timely_plan"] or 0),
    "reports": lambda m: (m["report_rate"] is None, m["report_rate"] or 0),
    "progress": lambda m: (m["progress"] is None, m["progress"] or 0),
    "score": lambda m: (m["score"] is None, m["score"] or 0),
}


def _admin_rows(request):
    _require_role(request, *ADMIN_ROLES)
    today, now, days = _plan_local_today(), timezone.now(), _period(request)
    counselors = list(_admin_counselors(request.user).order_by("name"))
    data = _bundle(counselors, request.user.organization, days, today, now)
    rows = [v[0] for v in data.values()]
    q = request.GET.get("q", "").strip()
    level = request.GET.get("level", "")
    if q:
        rows = [r for r in rows if q in r["counselor"].name]
    if level in hm.SCORE_LABELS:
        rows = [r for r in rows if r["level"] == level]
    sort = request.GET.get("sort", "name")
    sort = sort if sort in ADMIN_SORTS else "name"
    rows = sorted(rows, key=ADMIN_SORTS[sort], reverse=request.GET.get("dir") == "desc")
    return rows, [v[0] for v in data.values()], days, sort, q, level


@login_required
def performance_panel(request: HttpRequest):
    rows, everyone, days, sort, q, level = _admin_rows(request)
    t = hm.thresholds()
    summary = {
        "counselors": len(everyone),
        "students": sum(r["student_count"] for r in everyone),
        "sessions": sum(r["session_count"] for r in everyone),
        "reported": sum(r["reported_count"] for r in everyone),
        "attention": sum(1 for r in everyone if r["level"] == "attention"),
        "late_reports": [r for r in everyone if r["late_reports"]],
        "low_timely": [r for r in everyone if r["low_timely"]],
        "inactive": [r for r in everyone if r["inactive"]],
        "distribution": [{"key": k, "label": hm.SCORE_LABELS[k], "count": sum(1 for r in everyone if r["level"] == k)} for k in ("excellent", "good", "attention", "none")],
    }
    return render(request, "webui/hamrah_performance.html", {
        "page": _page(request, rows), "summary": summary, "days": days, "periods": PERIODS, "sort": sort, "q": q,
        "level": level, "level_labels": hm.SCORE_LABELS, "t": t, "qs": _qs(request), "desc": request.GET.get("dir") == "desc",
    })


def _csv_safe(value):
    text = str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


@login_required
def performance_export(request: HttpRequest):
    rows, _all, days, *_ = _admin_rows(request)
    audit(request, "performance.export", "User", metadata={"days": days, "rows": len(rows)})
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="counselor-performance-{days}d.csv"'
    response["Cache-Control"] = "no-store, private"
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(["مشاور", "تعداد دانش‌آموز", "ثبت به‌موقع برنامه ٪", "ثبت گزارش جلسات ٪", "ثبت به‌موقع گزارش ٪", "پیشرفت دانش‌آموزان ٪", "امتیاز کل", "وضعیت", "گزارش‌های معوق"])
    for r in rows:
        writer.writerow([_csv_safe(r["counselor"].name), r["student_count"], *("" if r[k] is None else r[k] for k in ("timely_plan", "report_rate", "report_timely", "progress", "score")), r["level_label"], r["late_reports"]])
    return response


@login_required
def performance_detail(request: HttpRequest, counselor_id: int):
    _require_role(request, *ADMIN_ROLES)
    counselor = _admin_counselors(request.user).filter(pk=counselor_id).first()
    if counselor is None:
        security_event(request, "IDOR_COUNSELOR_PERFORMANCE")
        raise PermissionDenied("Access denied")
    today, now, days = _plan_local_today(), timezone.now(), _period(request)
    metrics, students, items, sessions = _bundle([counselor], request.user.organization, days, today, now)[counselor.id]
    items_by, sess_by = {s.id: [] for s in students}, {s.id: [] for s in students}
    for it in items:
        items_by[it.student_id].append(it)
    for s in sessions:
        sess_by[s.student_id].append(s)
    rows = [hm.student_row(st, items_by[st.id], sess_by[st.id], today, now) for st in students]
    by_id = {s.id: s for s in students}
    grace = hm.thresholds()["report_grace_hours"]
    history = []
    for s in sorted(sessions, key=lambda x: x.scheduled_at, reverse=True)[:30]:
        late = hm.needs_report(s, now, grace) or (s.reported_at is not None and s.reported_at > s.scheduled_at + _dt.timedelta(hours=grace))
        history.append({"session": s, "student": by_id.get(s.student_id), "late": late})
    return render(request, "webui/hamrah_performance_detail.html", {
        "counselor": counselor, "metrics": metrics, "rows": rows, "history": history, "days": days, "periods": PERIODS,
        "trend": hm.weekly_trend(items, sessions, today, now=now),
    })
