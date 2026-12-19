"""«آزمون درسی»: ساخت آزمون جدید از این پس فقط از مسیر داخلی «آزمون از روی فایل / متن»
(webui/upload_quiz.py) انجام می‌شود و به هیچ API بیرونی وابسته نیست.

این ماژول فقط آزمون‌های قدیمیِ ساخته‌شده روی quiz24.ir را نگه می‌دارد: کارنامه‌های ذخیره‌شده
همچنان دیده می‌شوند، ولی شروع آزمون/به‌روزرسانی نتایج فقط وقتی کار می‌کند که کلید quiz24
در تنظیمات سرور باشد؛ در غیر این صورت پیام روشن نمایش داده می‌شود (نه خطا).

دسترسی‌ها فقط از مسیر scopeهای موجود (``student_scope_for``) می‌گذرد.
"""
from __future__ import annotations

import datetime as _dt
import re

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from platform_core.audit import audit, security_event
from platform_core.models import AcademicQuiz, AcademicQuizAssignment, StudentProfile, UploadedExam, UploadedExamAssignment, User
from platform_core.permissions import student_scope_for

from . import quiz24
from .notifications import notify
from .templatetags.jalali_tags import parse_jalali_date
from .views import PHONE_RE, _parse_plan_time, _require_role

IDS_RE = re.compile(r"^\d+(,\d+)*$")
FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
MAX_QUESTIONS = 200
SYNC_LIMIT = 80


# ----------------------------------------------------------------- helpers
def _abs(request: HttpRequest, path: str) -> str:
    base = settings.SITE_URL or f"{request.scheme}://{request.get_host()}"
    return f"{base}{path}"


def _int(raw, default=0) -> int:
    raw = str(raw or "").strip().translate(FA_DIGITS)
    return int(raw) if raw.isdigit() else default


def _ids(raw) -> str:
    raw = str(raw or "").strip().translate(FA_DIGITS).replace(" ", "")
    return raw if IDS_RE.match(raw) else ""


def _when(post, prefix, label, errors):
    date_raw = post.get(f"{prefix}_date", "").strip()
    time_raw = post.get(f"{prefix}_time", "").strip()
    if not date_raw and not time_raw:
        return None
    day = parse_jalali_date(date_raw)
    at = _parse_plan_time(time_raw or "00:00", label, errors)
    if day is None:
        errors.append(f"تاریخ {label} معتبر نیست (نمونه: ۱۴۰۵/۰۲/۰۵).")
    if day is None or at is None:
        return None
    return timezone.make_aware(_dt.datetime.combine(day, at))


def _counselor_quizzes(user):
    return AcademicQuiz.objects.filter(organization=user.organization, counselor=user)


def _json_error(exc):
    return JsonResponse({"ok": False, "error": getattr(exc, "message", str(exc))}, status=200)


def _avail(avail, key) -> int:
    """Available questions for a level; quiz24 spells the keys inconsistently."""
    if not isinstance(avail, dict):
        return 0
    want = key.replace("_", "").lower() + "count"
    for k, v in avail.items():
        if str(k).lower() == want:
            return _int(v)
    return 0


def _course_rows(res):
    """Per-course rows of the karname (list of dicts that carry a 'Course' key)."""
    if not isinstance(res, dict):
        return []
    for v in res.values():
        if isinstance(v, list) and v and isinstance(v[0], dict) and "Course" in v[0]:
            return v
    return []


def _phone(student: StudentProfile) -> str:
    return student.user.email if PHONE_RE.match(student.user.email or "") else ""


def _sync(assignment: AcademicQuizAssignment) -> bool:
    """Pull the karname for one student from quiz24. Returns True when stored."""
    phone = _phone(assignment.student)
    if not phone or not quiz24.is_configured():
        return False
    try:
        data = quiz24.exam_result(phone, assignment.quiz.exam_code)
    except quiz24.Quiz24Error:
        return False
    if not isinstance(data, dict):
        return False
    now = timezone.now()
    assignment.result = data
    try:
        assignment.score = float(data.get("Score")) if data.get("Score") is not None else None
    except (TypeError, ValueError):
        assignment.score = None
    assignment.status = AcademicQuizAssignment.Status.COMPLETED
    assignment.completed_at = assignment.completed_at or now
    assignment.synced_at = now
    assignment.save(update_fields=["result", "score", "status", "completed_at", "synced_at", "updated_at"])
    return True


# ------------------------------------------------------------- counselor UI
@login_required
def counselor_quizzes(request: HttpRequest):
    _require_role(request, User.Role.COUNSELOR)
    quizzes = list(_counselor_quizzes(request.user).prefetch_related("assignments"))
    for q in quizzes:
        rows = list(q.assignments.all())
        q.total = len(rows)
        q.done = sum(1 for a in rows if a.status == "COMPLETED")
        scores = [a.score for a in rows if a.score is not None]
        q.avg = round(sum(scores) / len(scores), 1) if scores else None
        q.window = q.window_state()
    upload_exams = list(UploadedExam.objects.filter(organization=request.user.organization, counselor=request.user).prefetch_related("assignments"))
    for e in upload_exams:
        rows = list(e.assignments.all())
        e.total = len(rows)
        e.done = sum(1 for a in rows if a.status == "COMPLETED")
        e.window = e.window_state()
    return render(request, "webui/quiz_counselor.html", {"quizzes": quizzes, "configured": quiz24.is_configured(), "upload_exams": upload_exams})


@login_required
def counselor_quiz_new(request: HttpRequest):
    """ساخت آزمون جدید = مسیر داخلی آزمون از روی فایل/متن (بدون API بیرونی)."""
    _require_role(request, User.Role.COUNSELOR)
    return redirect("/counselor/quizzes/upload")


@login_required
def counselor_quiz_catalog(request: HttpRequest, kind: str):
    """بانک سوال quiz24 دیگر استفاده نمی‌شود؛ مسیر برای سازگاری باقی مانده است."""
    _require_role(request, User.Role.COUNSELOR)
    return JsonResponse({"ok": False, "error": "بانک سوال بیرونی غیرفعال است؛ آزمون را از روی فایل یا متن بسازید."}, status=410)


@login_required
def counselor_quiz_detail(request: HttpRequest, quiz_id: int):
    _require_role(request, User.Role.COUNSELOR)
    quiz = get_object_or_404(_counselor_quizzes(request.user), pk=quiz_id)
    rows = list(quiz.assignments.select_related("student__user").order_by("student__user__name"))
    scores = [a.score for a in rows if a.score is not None]
    return render(request, "webui/quiz_detail.html", {
        "quiz": quiz, "rows": rows, "window": quiz.window_state(),
        "done": sum(1 for a in rows if a.status == "COMPLETED"),
        "started": sum(1 for a in rows if a.status == "STARTED"),
        "avg": round(sum(scores) / len(scores), 1) if scores else None,
        "best": max(scores) if scores else None,
        "configured": quiz24.is_configured(),
    })


@require_POST
@login_required
def counselor_quiz_sync(request: HttpRequest, quiz_id: int):
    _require_role(request, User.Role.COUNSELOR)
    quiz = get_object_or_404(_counselor_quizzes(request.user), pk=quiz_id)
    if not quiz24.is_configured():
        messages.info(request, "به‌روزرسانی از سرویس قدیمی آزمون غیرفعال است؛ نتایج ذخیره‌شدهٔ قبلی همچنان نمایش داده می‌شود.")
        return redirect(f"/counselor/quizzes/{quiz.id}")
    rows = list(quiz.assignments.select_related("student__user"))
    try:
        flags = {}
        for page in range(1, 6):
            chunk = quiz24.exam_participants(quiz.exam_code, page)
            if not chunk:
                break
            flags.update({str(p.get("userName")): p for p in chunk})
    except quiz24.Quiz24Error as exc:
        messages.error(request, exc.message)
        return redirect(f"/counselor/quizzes/{quiz.id}")
    updated = 0
    for a in rows[:SYNC_LIMIT]:
        info = flags.get(_phone(a.student)) or flags.get(_phone(a.student).lstrip("0"))
        if not info or a.status == "COMPLETED" and a.result:
            continue
        if info.get("isComplete"):
            updated += int(_sync(a))
        elif info.get("isStarted") and a.status == "ASSIGNED":
            a.status, a.started_at = "STARTED", a.started_at or timezone.now()
            a.save(update_fields=["status", "started_at", "updated_at"])
            updated += 1
    messages.success(request, f"نتایج به‌روز شد ({updated} مورد).")
    return redirect(f"/counselor/quizzes/{quiz.id}")


@require_POST
@login_required
def counselor_quiz_archive(request: HttpRequest, quiz_id: int):
    _require_role(request, User.Role.COUNSELOR)
    quiz = get_object_or_404(_counselor_quizzes(request.user), pk=quiz_id)
    quiz.status = "ACTIVE" if quiz.status == "ARCHIVED" else "ARCHIVED"
    quiz.save(update_fields=["status", "updated_at"])
    audit(request, "ACADEMIC_QUIZ_STATUS", "AcademicQuiz", quiz, {"status": quiz.status})
    return redirect("/counselor/quizzes")


# ---------------------------------------------------------------- student UI
def _my_assignment(request, assignment_id):
    _require_role(request, User.Role.STUDENT)
    return get_object_or_404(
        AcademicQuizAssignment.objects.select_related("quiz", "student__user"),
        pk=assignment_id, student__user=request.user, quiz__status="ACTIVE",
    )


@login_required
def student_quizzes(request: HttpRequest):
    _require_role(request, User.Role.STUDENT)
    rows = list(AcademicQuizAssignment.objects.filter(student__user=request.user, quiz__status="ACTIVE").select_related("quiz"))
    now = timezone.now()
    for a in rows:
        a.window = a.quiz.window_state(now)
        a.legacy_off = not quiz24.is_configured() and a.status != "COMPLETED"
        a.can_start = a.window == "open" and a.status != "COMPLETED" and not a.legacy_off
    open_rows = [a for a in rows if a.status != "COMPLETED"]
    done_rows = [a for a in rows if a.status == "COMPLETED"]
    scores = [a.score for a in done_rows if a.score is not None]
    up_rows = list(UploadedExamAssignment.objects.filter(student__user=request.user, exam__status="ACTIVE").select_related("exam"))
    for a in up_rows:
        a.window = a.exam.window_state(now)
        a.can_start = a.window == "open" and a.status != "COMPLETED" or a.status == "STARTED"
    return render(request, "webui/student_quizzes.html", {
        "up_open": [a for a in up_rows if a.status != "COMPLETED"], "up_done": [a for a in up_rows if a.status == "COMPLETED"],
        "open_rows": open_rows, "done_rows": done_rows,
        "avg": round(sum(scores) / len(scores), 1) if scores else None,
    })


@require_POST
@login_required
def student_quiz_start(request: HttpRequest, assignment_id: int):
    a = _my_assignment(request, assignment_id)
    if a.status == "COMPLETED":
        return redirect(f"/student/quizzes/{a.id}/result")
    if not quiz24.is_configured():
        messages.error(request, "این آزمون روی سرویس قدیمی آزمون ساخته شده و دیگر در دسترس نیست؛ از مشاور خود بخواهید آزمون جدیدی برایتان تعیین کند.")
        return redirect("/student/quizzes")
    if a.quiz.window_state() != "open":
        security_event(request, "ACADEMIC_QUIZ_OUT_OF_WINDOW")
        messages.error(request, "الان زمان برگزاری این آزمون نیست.")
        return redirect("/student/quizzes")
    phone = _phone(a.student)
    if not phone:
        messages.error(request, "شمارهٔ موبایل حساب شما برای آزمون معتبر نیست؛ به مشاور خود اطلاع دهید.")
        return redirect("/student/quizzes")
    try:
        quiz24.ensure_student(phone, request.user.name)
        link = quiz24.participation_link(phone, a.quiz.exam_code, _abs(request, f"/student/quizzes/{a.id}/done"))
    except quiz24.Quiz24Error as exc:
        messages.error(request, exc.message)
        return redirect("/student/quizzes")
    if a.status == "ASSIGNED":
        a.status, a.started_at = "STARTED", timezone.now()
        a.save(update_fields=["status", "started_at", "updated_at"])
    return redirect(link)


@login_required
def student_quiz_done(request: HttpRequest, assignment_id: int):
    """Landing page quiz24 redirects to after the exam; pulls the karname."""
    a = _my_assignment(request, assignment_id)
    _sync(a)
    return redirect(f"/student/quizzes/{a.id}/result")


def _leaderboard(quiz, me_id):
    """رتبه‌بندی دانش‌آموزانی که این آزمون را تمام کرده‌اند (بر اساس نمره، نزولی)."""
    rows = list(quiz.assignments.filter(status=AcademicQuizAssignment.Status.COMPLETED, score__isnull=False)
                .select_related("student__user").order_by("-score", "completed_at", "id"))
    board, prev, rank = [], None, 0
    for i, r in enumerate(rows, start=1):
        if r.score != prev:
            rank, prev = i, r.score
        board.append({"rank": rank, "name": r.student.user.name, "score": r.score, "me": r.student_id == me_id})
    return board


@login_required
def student_quiz_result(request: HttpRequest, assignment_id: int):
    a = _my_assignment(request, assignment_id)
    if not a.result:
        _sync(a)
    full_link = ""
    if a.result and quiz24.is_configured():
        try:
            full_link = quiz24.result_link(_phone(a.student), a.quiz.exam_code, _abs(request, "/student/quizzes"))
        except quiz24.Quiz24Error:
            full_link = ""
    res = a.result if isinstance(a.result, dict) else {}
    return render(request, "webui/student_quiz_result.html", {
        "a": a, "res": res, "courses": _course_rows(res), "full_link": full_link,
        "board": _leaderboard(a.quiz, a.student_id),
    })
