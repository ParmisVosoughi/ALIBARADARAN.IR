from __future__ import annotations

from django.views.decorators.csrf import csrf_exempt
import datetime as _datetime
import re
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.models import Count, Max, Prefetch, Q
from django.http import FileResponse, Http404, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from platform_core.audit import audit, client_ip, security_event
from platform_core.models import (
    AuditEvent, CounselorStudentRelation, Organization, PlatformSettings, RetakeGrant, SecurityEvent, StudentProfile,
    StudyPlanFeedback, StudyPlanItem, SupervisorCounselorRelation,
    InterpretationBand, ScoringRule, Test, TestAssignment, TestAttempt, TestItem, TestOption,
    TestApproval, TestOptionSet, TestSubscale, TestSubscaleItem, TestVersion, User, UserProfile,
)
from platform_core.permissions import (
    active_counselor, active_supervisor, assessment_builder_access_for, assessment_full_access_for, attempt_result_visible_to_student, attempt_scope_for, is_student_visible_test,
    plan_disabled_for, student_scope_for, students_by_counselor_bulk,
)
from platform_core.permissions import ASSESSMENT_GRANTABLE_ROLES
from platform_core.reports import build_exam_results_xlsx
from platform_core.pdf_reports import PdfUnavailable, build_exam_results_pdf
from scoring import score_bounds
from . import panels
from .holland import holland_ranked_rows, is_holland_test_code
from .landing_data import landing_context
from .mbti import build_mbti_result, is_mbti_test_code
from .profile_tests import build_profile_result
from .profile_dashboard import build_profile_dashboard
from .study_catalog import catalog_subjects
from .study_plan_stats import done_minutes, minutes_label, plan_progress, week_start as _stats_week_start
from .templatetags.jalali_tags import (
    _PERSIAN_MONTHS, _to_persian_digits, gregorian_to_jalali, jalali_to_gregorian, parse_jalali_date, to_jalali_day,
)
from platform_core.downloads import download_response
from platform_core.services import (
    assign_test, bulk_assign_test, cancel_assignment, canonical_hash, delete_user_account, grant_retake, rebuild_test_version_definition,
    review_attempt, start_attempt, submit_attempt, supervisor_override_score, transfer_student,
)
from .notifications import mark_all_read, notifications_for, notify
from . import profile as profile_tools
from .day_nav import day_nav
from .forms import (
    AnalysisSettingsForm, AssessmentMetadataForm, InterpretationBandForm, ItemForm,
    NewAssessmentForm, OptionForm, ScoringRuleForm, SubscaleForm, SubscaleItemForm,
    SubscaleItemWeightForm, VersionStatusForm,
)


# دانش‌آموزان با شماره موبایل ثبت‌نام می‌شوند، نه ایمیل. الگوی شماره موبایل ایران.
PHONE_RE = re.compile(r"^09\d{9}$")


def _normalize_student_phone(raw: str) -> str:
    """Normalize a submitted student phone number to canonical 09XXXXXXXXX.

    Accept Persian/Arabic digits too.  Without this translation a visually
    correct number such as ``۰۹۱۲...`` survives ``\\D`` filtering as Unicode
    digits but then fails the ASCII 09 validation, making student creation
    appear broken for users typing with a Persian keyboard.
    """
    translated = (raw or "").translate(str.maketrans(
        "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
        "01234567890123456789",
    ))
    digits = re.sub(r"\D", "", translated)
    if digits.startswith("0098"):
        digits = "0" + digits[4:]
    elif digits.startswith("98"):
        digits = "0" + digits[2:]
    elif digits.startswith("9") and len(digits) == 10:
        digits = "0" + digits
    return digits


def _validate_simple_password(password: str) -> bool:
    """Simple/easy password rule for student accounts.

    Students should be able to use an easy-to-remember password (for example
    a plain numeric code). We only require a minimum length and skip the
    strict staff-grade complexity rules (mixed case, non-numeric, etc.).
    """
    return len(password.strip()) >= 4


# «خانه» (دسکتاپ) فقط ۵ اعلان آخر را نشان می‌دهد؛ بقیه در «مشاهده همه» است.
HOME_NOTIFICATION_LIMIT = 5


def _role_home(user: User) -> str:
    """Every role lands on its own «خانه» after login."""
    if user.role == User.Role.COUNSELOR:
        return "counselor_home"
    if user.role == User.Role.SCANNER:
        return "/conference/panel"
    if user.role in {
        User.Role.STUDENT, User.Role.SUPERVISOR, User.Role.SUPERVISOR_MANAGER,
        User.Role.TECH_ADMIN, User.Role.PSYCHOMETRIC_APPROVER,
    }:
        return "user_home"
    return "login"


def _landing_seminars() -> dict:
    """سمینارهای منتشرشده برای صفحهٔ معرفی (پیش‌نویس نمایش داده نمی‌شود؛ محدودیت زمانی ندارد)."""
    from platform_core.models import Seminar
    items = list(Seminar.objects.filter(status=Seminar.Status.PUBLISHED).order_by("-created_at", "-id")[:12])
    for sem in items:
        sem.grade_names = sem.grade_list
    newest = max(items, key=lambda x: (x.created_at, x.id)) if items else None
    return {"landing_seminars": items, "landing_seminar_new": newest}


def home(request: HttpRequest):
    """«/»: صفحه معرفی برای بازدیدکننده؛ کاربر واردشده مثل قبل به خانه نقش خودش می‌رود."""
    if request.user.is_authenticated:
        return redirect(_role_home(request.user))
    from django.conf import settings as dj_settings
    from platform_core.context_processors import site_base
    ctx = landing_context(site_base(request), dj_settings.STATIC_URL)
    ctx.update(_landing_seminars())
    return render(request, "webui/landing.html", ctx)


_PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩"


def _ascii_digits(raw: str) -> str:
    return (raw or "").translate(str.maketrans(_PERSIAN_DIGITS, "01234567890123456789"))


def _valid_national_id(code: str) -> bool:
    """کدملی ۱۰ رقمی با رقم کنترل استاندارد."""
    if not re.fullmatch(r"\d{10}", code) or len(set(code)) == 1:
        return False
    total = sum(int(d) * (10 - i) for i, d in enumerate(code[:9]))
    rem = total % 11
    check = int(code[9])
    return check == rem if rem < 2 else check == 11 - rem


def _home_links(user: User) -> list[dict]:
    """Shortcut cards on «خانه» for the roles that don't have a richer home."""
    links = {
        User.Role.SUPERVISOR: [
            ("داشبورد ناظر", "/supervisor", "مشاهدهٔ مشاوران و دانش‌آموزان تحت نظارت شما."),
            ("بانک آزمون", "/assessment-library", "فهرست آزمون‌های موجود در سامانه."),
        ],
        User.Role.SUPERVISOR_MANAGER: [
            ("پنل مدیریت ناظر", "/supervisor/manager", "آمار سازمان و ساختار مشاوران و ناظران."),
            ("حساب‌های کاربری", "/supervisor/manager/users", "ساخت و مدیریت حساب‌های کاربری."),
            ("بانک آزمون", "/assessment-library", "فهرست آزمون‌های موجود در سامانه."),
        ],
        User.Role.TECH_ADMIN: [
            ("بانک آزمون", "/assessment-library", "فهرست و مدیریت آزمون‌ها."),
            ("افزودن آزمون", "/assessment-library/new", "ساخت آزمون جدید."),
            ("مدیریت کاربران", "/users", "ساخت، ویرایش و حذف کاربران."),
            ("حالت بروزرسانی", "/system/maintenance", "فعال یا غیرفعال کردن حالت نگهداری."),
        ],
        User.Role.PSYCHOMETRIC_APPROVER: [
            ("بانک آزمون", "/assessment-library", "بررسی و تأیید آزمون‌ها."),
            ("افزودن آزمون", "/assessment-library/new", "ساخت آزمون جدید."),
        ],
    }.get(user.role, [])
    return [{"title": t, "url": u, "text": d} for t, u, d in links]


def _hhmm(minutes: int) -> str:
    """90 -> «۰۱:۳۰» (the clock-style label on the student home cards)."""
    minutes = max(0, int(minutes or 0))
    return _to_persian_digits(f"{minutes // 60:02d}:{minutes % 60:02d}")


def _student_home_dashboard(request: HttpRequest, items: list, today) -> dict:
    """Numbers for the Risman-style student home: today's cards, month / week
    totals and the month calendar. Widths are 5%-step classes (the CSP forbids
    inline styles)."""
    from .templatetags.jalali_tags import pct5

    def tests_done(it) -> int:
        if not it.is_done:
            return 0
        return it.reported_test_count if it.reported_test_count is not None else (it.test_count or 0)

    ty, tm, _td = gregorian_to_jalali(today.year, today.month, today.day)
    month_items = [i for i in items if gregorian_to_jalali(i.plan_date.year, i.plan_date.month, i.plan_date.day)[:2] == (ty, tm)]
    start = _stats_week_start(today)
    end = start + _datetime.timedelta(days=6)
    week_items = [i for i in items if start <= i.plan_date <= end]
    subjects = StudyPlanItem.SUBJECTS
    cards = []
    for it in sorted((i for i in items if i.plan_date == today), key=lambda i: (i.time_from is None, i.time_from or _datetime.time(0), i.id)):
        cards.append({
            "id": it.id, "done": it.is_done, "title": it.subject + (f" · {it.chapter}" if it.chapter else ""),
            "clock": _hhmm(it.duration_minutes), "tests": it.test_count or 0,
            "tests_label": _to_persian_digits(str(it.test_count or 0)),
            "tone": subjects.index(it.subject) % 8 if it.subject in subjects else 7,
        })
    month_planned = sum(i.duration_minutes for i in month_items)
    month_done = sum(done_minutes(i) for i in month_items)
    month_tests_planned = sum(i.test_count or 0 for i in month_items)
    month_tests_done = sum(tests_done(i) for i in month_items)
    week_done = sum(done_minutes(i) for i in week_items)
    week_tests = sum(tests_done(i) for i in week_items)
    done_today = sum(1 for c in cards if c["done"])
    cal = _plan_calendar(request, items, "/home", lambda i: f"/student/plan/{i.id}")
    return {
        "home_cards": cards,
        "home_today_done": _to_persian_digits(str(done_today)),
        "home_today_clock": _hhmm(sum(done_minutes(i) for i in items if i.plan_date == today)),
        "home_stats": {
            "month_tests": _to_persian_digits(str(month_tests_done)),
            "month_tests_cls": pct5(round(100 * month_tests_done / month_tests_planned) if month_tests_planned else 0),
            "month_study": _hhmm(month_done),
            "month_study_cls": pct5(round(100 * month_done / month_planned) if month_planned else 0),
            "week_tests": _to_persian_digits(str(week_tests)),
            "week_study": _hhmm(week_done),
        },
        "cal": cal,
        "home_today_key": today.isoformat(),
        "home_days": _home_day_sheets(items, cal, today),
    }


def _home_day_sheets(items: list, cal: dict, today) -> list[dict]:
    """One popup («برگهٔ روز») per day shown on the student home calendar (plus
    today): the day's plan lines with their status and a link to the report page."""
    shown = {c["key"] for week in cal["weeks"] for c in week} | {today.isoformat()}
    subjects = StudyPlanItem.SUBJECTS
    by_day: dict[str, list] = {}
    for it in items:
        key = it.plan_date.isoformat()
        if key in shown:
            by_day.setdefault(key, []).append(it)
    sheets = []
    for key, day_items in sorted(by_day.items()):
        day_items.sort(key=lambda i: (i.time_from or _datetime.time.min, i.id))
        rows = []
        for it in day_items:
            counts = []
            if it.test_count:
                counts.append(f"{_to_persian_digits(str(it.test_count))} تست")
            if it.essay_count:
                counts.append(f"{_to_persian_digits(str(it.essay_count))} تشریحی")
            rows.append({
                "id": it.id, "title": it.subject, "done": it.is_done,
                "tone": subjects.index(it.subject) % 8 if it.subject in subjects else 7,
                "sub": " · ".join(x for x in (f"فصل {it.chapter}" if it.chapter else "", it.topic) if x),
                "duration": it.duration_label, "time": it.time_range_label, "counts": " · ".join(counts),
                "note": it.note, "quiz": it.kind_label if it.is_night_quiz else "",
            })
        planned = sum(i.duration_minutes for i in day_items)
        done = sum(done_minutes(i) for i in day_items)
        sheets.append({
            "key": key, "label": to_jalali_day(_datetime.date.fromisoformat(key)), "is_today": key == today.isoformat(),
            "rows": rows, "planned": minutes_label(planned), "done": minutes_label(done),
            "done_count": _to_persian_digits(str(sum(1 for r in rows if r["done"]))), "total": _to_persian_digits(str(len(rows))),
        })
    return sheets


@login_required
def user_home(request: HttpRequest):
    """«خانه» for every role. The counselor keeps their own richer home page."""
    if request.user.role == User.Role.COUNSELOR:
        return redirect("counselor_home")
    if request.user.role == User.Role.SCANNER:
        return redirect("/conference/panel")
    context = {
        "links": _home_links(request.user), "is_student": request.user.role == User.Role.STUDENT,
    }
    if context["is_student"]:
        profile = StudentProfile.objects.filter(user=request.user).first()
        context["plan_off"] = plan_disabled_for(request.user)
        if profile is not None and not context["plan_off"]:
            items = list(profile.study_plan_items.all())
            today = _plan_local_today()
            context["progress"] = plan_progress(items, today)
            context["today_items"] = [i for i in items if i.plan_date == today]
            context["today_pending"] = [i for i in context["today_items"] if not i.is_done]
            context.update(_student_home_dashboard(request, items, today))
        if profile is not None:
            context["pending_exams"] = (
                profile.assignments.exclude(status__in=[
                    TestAssignment.Status.CANCELLED, TestAssignment.Status.ARCHIVED, TestAssignment.Status.SUBMITTED,
                ]).count()
            )
    return render(request, "webui/home.html", context)


# Everything past the login screen is private student/counselor data behind
# auth. The public, indexable page is "/" (landing); "/login"
# stays crawlable but carries noindex,follow. robots.txt blocks the private
# areas as a second layer on top of the X-Robots-Tag header that
# SecurityHeadersMiddleware sets for every non-public path.
_ROBOTS_DISALLOW = [
    "/home",
    "/notifications",
    "/profile",
    "/student",
    "/courses",
    "/counselor",
    "/supervisor",
    "/users",
    "/assessment-library",
    "/students/",
    "/attempts/",
    "/impersonation/",
    "/api/",
    "/admin/",
    "/health",
    "/heartbeat",
    "/support/",
    "/logout",
    "/system/",
    "/sms",
    "/chat",
    "/maintenance-notice",
]


def robots_txt(request: HttpRequest) -> HttpResponse:
    from platform_core.context_processors import site_base
    base = site_base(request)
    lines = ["User-agent: *", "Allow: /", "Allow: /login", "Allow: /static/img/"]
    lines += [f"Disallow: {path}" for path in _ROBOTS_DISALLOW]
    lines += ["Disallow: /seminars$", "Disallow: /seminars/new", "Disallow: /seminars/results", "Disallow: /seminars/test",
              "Disallow: /seminars/registrations/", "Disallow: /seminars/*/card", "Disallow: /seminars/*/product/",
              "Disallow: /seminars/*/edit", "Disallow: /seminars/*/delete", "Disallow: /seminars/*/toggle",
              "Disallow: /seminars/*/registrations", "Disallow: /seminars/*/results", "Disallow: /seminars/*/test-toggle",
              "Disallow: /conference/", "Disallow: /login?", "Disallow: /*?next="]
    lines += ["", f"Sitemap: {base}/sitemap.xml"]
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain; charset=utf-8")


def _sitemap_lastmod() -> str:
    """تاریخ آخرین تغییر محتوای صفحه معرفی (از روی فایل‌های سازنده آن)."""
    import datetime
    from pathlib import Path
    here = Path(__file__).resolve().parent
    files = [here / "landing_data.py", here / "templates" / "webui" / "landing.html"]
    ts = max((f.stat().st_mtime for f in files if f.exists()), default=None)
    day = datetime.date.fromtimestamp(ts) if ts else datetime.date.today()
    return day.isoformat()


def sitemap_xml(request: HttpRequest) -> HttpResponse:
    from xml.sax.saxutils import escape
    from django.conf import settings as dj_settings
    from platform_core.context_processors import site_base
    from .landing_data import sitemap_images
    base = site_base(request)
    lastmod = _sitemap_lastmod()
    from .landing_data import PUBLIC_NAV
    extra = "".join(
        f"  <url>\n    <loc>{escape(base + n['path'])}</loc>\n    <lastmod>{lastmod}</lastmod>\n"
        f"    <changefreq>weekly</changefreq>\n    <priority>0.8</priority>\n  </url>\n" for n in PUBLIC_NAV)
    from .models_compat import published_seminars_for_sitemap
    sem = "".join(
        f"  <url>\n    <loc>{escape(base)}/seminars/{sid}/register</loc>\n    <lastmod>{upd.date().isoformat()}</lastmod>\n"
        f"    <changefreq>weekly</changefreq>\n    <priority>0.6</priority>\n  </url>\n"
        for sid, upd in published_seminars_for_sitemap())
    images = "".join(
        f"    <image:image><image:loc>{escape(base + dj_settings.STATIC_URL + path)}</image:loc></image:image>\n"
        for path, _name in sitemap_images()
    )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n'
        f"  <url>\n    <loc>{escape(base)}/</loc>\n    <lastmod>{lastmod}</lastmod>\n"
        f"    <changefreq>weekly</changefreq>\n    <priority>1.0</priority>\n{images}  </url>\n"
        + extra + sem +
        "</urlset>\n"
    )
    return HttpResponse(xml, content_type="application/xml; charset=utf-8")


def _safe_next(request: HttpRequest) -> str:
    """مسیر بازگشت بعد از ورود (مثلاً لینک آزمون)؛ فقط مسیرهای داخلی همین سایت پذیرفته می‌شود."""
    raw = (request.POST.get("next") or request.GET.get("next") or "").strip()
    if raw.startswith("/") and not raw.startswith("//") and url_has_allowed_host_and_scheme(
        raw, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return raw
    return ""


@require_http_methods(["GET", "POST"])
def login_view(request: HttpRequest):
    next_url = _safe_next(request)
    if request.user.is_authenticated:
        return redirect(next_url or _role_home(request.user))
    ctx = {"next": next_url}
    if request.method == "POST":
        email = _ascii_digits(request.POST.get("email", "")).replace(" ", "").strip().lower()
        ctx["email"] = email
        ip_address = client_ip(request)
        key = f"login-fail:{ip_address}:{email}"
        attempts = int(cache.get(key, 0))
        persistent_attempts = SecurityEvent.objects.filter(
            event_type="LOGIN_FAILED",
            ip_address=ip_address,
            created_at__gte=timezone.now() - timedelta(minutes=15),
        ).count()
        if max(attempts, persistent_attempts) >= 8:
            security_event(request, "LOGIN_RATE_LIMIT", metadata={"email_hash_present": bool(email)})
            return render(request, "webui/login.html", {**ctx, "error": "تعداد تلاش‌های ورود بیش از حد مجاز است."}, status=429)
        user = authenticate(request, username=email, password=request.POST.get("password", ""))
        if user is None or user.is_disabled:
            cache.set(key, attempts + 1, timeout=900)
            security_event(request, "LOGIN_FAILED", metadata={"email_hash_present": bool(email)})
            return render(request, "webui/login.html", {**ctx, "error": "ایمیل یا رمز عبور نادرست است."}, status=400)
        cache.delete(key)
        login(request, user)
        audit(request, "login", "User", user)
        return redirect(next_url or _role_home(user))
    return render(request, "webui/login.html", ctx)


@require_POST
@login_required
def logout_view(request: HttpRequest):
    audit(request, "logout", "User", request.user)
    # Clear last_seen immediately so the user shows as offline right away.
    from platform_core.models import User as _User
    _User.objects.filter(pk=request.user.pk).update(last_seen=None)
    logout(request)
    return redirect("login")


def _require_role(request, *roles):
    if request.user.role not in roles or request.user.is_disabled:
        security_event(request, "ROLE_ACCESS_DENIED")
        raise PermissionDenied("Access denied")


def _require_plan_enabled(request):
    """«حذف برنامه»: when the admin removed the study plan for a counselor,
    neither the counselor nor their students may use any plan page/action."""
    if plan_disabled_for(request.user):
        security_event(request, "PLAN_FEATURE_DISABLED")
        raise PermissionDenied("Access denied")


@login_required
def student_dashboard(request: HttpRequest):
    _require_role(request, User.Role.STUDENT)
    profile = get_object_or_404(StudentProfile, user=request.user)
    assignments = (
        profile.assignments.exclude(status__in=[TestAssignment.Status.CANCELLED, TestAssignment.Status.ARCHIVED])
        .select_related("test_version__test")
        .prefetch_related(
            Prefetch(
                "attempts",
                queryset=TestAttempt.objects.select_related("score_result").order_by("-started_at", "-id"),
            )
        )
        .order_by("-assigned_at")
    )
    # Only tests the administrator enabled result-visibility for get a
    # "view result" link; for every other test this stays None and the
    # student sees nothing.
    assignments = list(assignments)
    for assignment in assignments:
        assignment.result_attempt_id = None
        if not is_student_visible_test(assignment.test_version.test):
            continue
        for attempt in assignment.attempts.all():
            if attempt_result_visible_to_student(attempt):
                assignment.result_attempt_id = attempt.id
                break
    # Test versions this student currently holds an unused retake grant for,
    # so a "تلاش دوباره" link only ever appears when it's actually authorized.
    retake_versions = set(
        RetakeGrant.objects.filter(student=profile, used_at__isnull=True).values_list("test_version_id", flat=True)
    )
    from django.conf import settings as _settings
    from . import psych_roadmap as _roadmap
    from .roadmap_views import student_view_enabled as _roadmap_enabled

    return render(request, "webui/student.html", {
        "profile": profile, "assignments": assignments, "retake_versions": retake_versions,
        "roadmap_released": _roadmap_enabled() and (
            not getattr(_settings, "PSYCH_ROADMAP_REQUIRE_RELEASE", False) or _roadmap.is_released(profile.id)
        ),
    })


@csrf_exempt  # ثبت پاسخ‌ها نباید به‌خاطر توکن/نشست قدیمی از بین برود (کوکی SameSite=Lax است)
@require_http_methods(["GET", "POST"])
@login_required
def take_assessment(request: HttpRequest, assignment_id: int):
    _require_role(request, User.Role.STUDENT)
    assignment = get_object_or_404(TestAssignment.objects.select_related("student__user", "test_version__test"), pk=assignment_id)
    if assignment.student.user_id != request.user.id:
        security_event(request, "IDOR_ASSIGNMENT", assignment)
        raise PermissionDenied("Access denied")
    try:
        attempt = start_attempt(assignment=assignment, student_user=request.user)
    except PermissionDenied:
        # Already submitted and no (or no more) retake grant available --
        # this also covers a duplicated/retried request arriving after a
        # successful submission, so it can never create a second attempt.
        messages.error(request, "این آزمون قبلاً ثبت شده است. برای تلاش دوباره باید مجوز از مشاور، مدیر ناظر یا مدیر فنی دریافت کنید.")
        return redirect("student_dashboard")
    definition = attempt.execution_snapshot
    existing_responses = {response.item_number: response.response_value for response in attempt.responses.all()}
    if request.method == "POST":
        responses = {int(key[2:]): value for key, value in request.POST.items() if key.startswith("q_") and key[2:].isdigit()}
        try:
            submit_attempt(attempt=attempt, student_user=request.user, responses=responses)
        except (ValidationError, ValueError) as exc:
            # Preserve exactly what the student had just selected (the
            # failed submission is rolled back entirely, including any
            # autosave, so it must be re-shown from the posted data itself)
            # so they can return and only fill in what's missing.
            existing_responses = {number: str(value) for number, value in responses.items()}
            return render(request, "webui/take_assessment.html", {"assignment": assignment, "attempt": attempt, "definition": definition, "error": str(exc), "existing_responses": existing_responses}, status=400)
        if is_student_visible_test(assignment.test_version.test):
            messages.success(request, "پاسخ‌های شما ثبت شد.")
            return redirect("student_result", attempt_id=attempt.id)
        messages.success(request, "پاسخ‌های شما ثبت شد. نتیجه فقط در اختیار مشاور مجاز قرار می‌گیرد.")
        return redirect("student_dashboard")
    if attempt.immutable:
        return redirect("student_dashboard")
    return render(request, "webui/take_assessment.html", {"assignment": assignment, "attempt": attempt, "definition": definition, "existing_responses": existing_responses})


@login_required
def student_result(request: HttpRequest, attempt_id: int):
    """Result page for the student who took the attempt.

    Only tests whose administrator enabled "student_can_view_result"
    are ever shown. Only the score and interpretation are exposed: never the
    raw responses, counselor/supervisor notes, review status, watcher status
    or the calculation trace."""
    _require_role(request, User.Role.STUDENT)
    try:
        attempt = TestAttempt.objects.select_related(
            "assignment__student__user", "assignment__test_version__test", "score_result"
        ).get(pk=attempt_id, assignment__student__user=request.user)
    except TestAttempt.DoesNotExist:
        security_event(request, "IDOR_ATTEMPT")
        raise PermissionDenied("Access denied")
    if not is_student_visible_test(attempt.assignment.test_version.test):
        security_event(request, "STUDENT_RESULT_DENIED", attempt)
        raise PermissionDenied("Access denied")
    if not attempt_result_visible_to_student(attempt):
        # Whitelisted test but not finished/scored yet (or reopened).
        messages.error(request, "نتیجه این آزمون هنوز آماده نیست.")
        return redirect("student_dashboard")
    audit(request, "result.student_view", "TestAttempt", attempt)
    result = attempt.score_result
    test_title = attempt.execution_snapshot.get("title") or attempt.assignment.test_version.test.title
    bounds = score_bounds(attempt.execution_snapshot)
    subscale_max = (bounds or {}).get("subscales", {})
    subscale_rows = [
        {"name": subscale.name, "score": subscale.score, "max": subscale_max.get(subscale.name)}
        for subscale in result.subscale_results.all()
    ]
    # The Holland types reference table is shown only for HOLLAND_TEST.
    holland_types = None
    if is_holland_test_code(attempt.assignment.test_version.test.code):
        # Highest-scoring type first, in both the score list and the type table.
        subscale_rows.sort(key=lambda r: -(r["score"] if r["score"] is not None else float("-inf")))
        holland_types = holland_ranked_rows(subscale_rows)
    # The personality type + careers view is shown only for the test coded
    # MBTI, and only when its subscales map cleanly onto the four axes;
    # otherwise this stays None and the ordinary score panel is shown.
    mbti = None
    if is_mbti_test_code(attempt.assignment.test_version.test.code):
        mbti = build_mbti_result(attempt.execution_snapshot, subscale_rows)
    # Coloured personalised result, only for the tests coded DISC / LOWRY_COLORS
    # (None for every other test, or when the subscales do not map cleanly).
    profile = build_profile_result(attempt.assignment.test_version.test.code, subscale_rows)
    response = render(
        request,
        "webui/student_result.html",
        {
            "test_title": test_title,
            "result": result,
            "score_max_total": (bounds or {}).get("total"),
            "subscale_rows": subscale_rows,
            "holland_types": holland_types,
            "holland_has_top": any(t["is_top"] for t in holland_types or ()),
            "mbti": mbti,
            "profile": profile,
            "dash": build_profile_dashboard(profile, attempt),
        },
    )
    response["Cache-Control"] = "no-store, private"
    return response


def _folder_url(student, anchor: str = "") -> str:
    """URL of the counselor's single student workspace page (optionally at a section)."""
    url = reverse("student_folder", args=[student.id])
    return f"{url}#{anchor}" if anchor else url


def _exams_url(student, anchor: str = "") -> str:
    """URL of the student's separate exams page (reached from the plan page)."""
    url = reverse("student_exams", args=[student.id])
    return f"{url}#{anchor}" if anchor else url


_PW_FAIL_LIMIT = 5
_PW_FAIL_WINDOW = 15 * 60


def _profile_context(request, user, student, extra, values=None, errors=None):
    values = values or {}
    first, last = profile_tools.split_name(user.name)
    current_grade = (student.grade_level if student else "") or ""
    grades = list(profile_tools.GRADE_CHOICES)
    chosen_grade = values.get("grade_level", current_grade)
    if chosen_grade and chosen_grade not in grades:
        grades.append(chosen_grade)  # keep a legacy free-text value selectable
    return {
        "student": student, "extra": extra, "errors": errors or {},
        "form": {
            "first_name": values.get("first_name", first), "last_name": values.get("last_name", last),
            "grade_level": chosen_grade,
            "field_of_study": values.get("field_of_study", extra.field_of_study if extra else ""),
            "school_or_center": values.get("school_or_center", student.school_or_center if student else ""),
            "goal": values.get("goal", extra.goal if extra else ""),
        },
        "grades": grades, "fields": list(profile_tools.FIELD_CHOICES), "progress": profile_tools.completeness(user, extra, student),
        "avatar_url": profile_tools.avatar_url_for(user),
        "goal_max": profile_tools.GOAL_MAX_LEN, "is_student": student is not None,
        "min_password": 4,
    }


def _save_profile_info(request, user, student, extra):
    post = request.POST
    values = {
        "first_name": profile_tools.clean_text(post.get("first_name", "")),
        "last_name": profile_tools.clean_text(post.get("last_name", "")),
    }
    errors = {}
    if not values["first_name"]:
        errors["first_name"] = "نام را وارد کنید."
    for key in ("first_name", "last_name"):
        if len(values[key]) > profile_tools.NAME_MAX_LEN:
            errors[key] = f"حداکثر {profile_tools.NAME_MAX_LEN} کاراکتر."
    if student is not None:
        values["grade_level"] = profile_tools.clean_text(post.get("grade_level", ""))
        values["school_or_center"] = profile_tools.clean_text(post.get("school_or_center", ""))
        values["goal"] = profile_tools.clean_text(post.get("goal", ""))
        values["field_of_study"] = profile_tools.clean_text(post.get("field_of_study", ""))
        if len(values["field_of_study"]) > 40:
            errors["field_of_study"] = "رشتهٔ تحصیلی خیلی طولانی است."
        if len(values["grade_level"]) > 80:
            errors["grade_level"] = "مقطع تحصیلی خیلی طولانی است."
        if len(values["school_or_center"]) > profile_tools.SCHOOL_MAX_LEN:
            errors["school_or_center"] = f"حداکثر {profile_tools.SCHOOL_MAX_LEN} کاراکتر."
        if len(values["goal"]) > profile_tools.GOAL_MAX_LEN:
            errors["goal"] = f"هدف حداکثر {profile_tools.GOAL_MAX_LEN} کاراکتر باشد."
    if errors:
        return values, errors
    old_name = user.name
    user.name = profile_tools.join_name(values["first_name"], values["last_name"])
    user.save(update_fields=["name", "updated_at"])
    changed = ["name"] if old_name != user.name else []
    if student is not None:
        student.grade_level = values["grade_level"]
        student.school_or_center = values["school_or_center"]
        student.save(update_fields=["grade_level", "school_or_center", "updated_at"])
        extra = profile_tools.get_extra(user)
        extra.goal = values["goal"]
        extra.field_of_study = values["field_of_study"]
        extra.save(update_fields=["goal", "field_of_study", "updated_at"])
        changed += ["grade_level", "field_of_study", "school_or_center", "goal"]
    audit(request, "profile.update", "User", user, metadata={"fields": changed})
    return values, {}


def _change_own_password(request, user):
    post = request.POST
    current, new, confirm = post.get("current_password", ""), post.get("new_password", ""), post.get("confirm_password", "")
    errors = {}
    fail_key = f"pw-change-fail:{user.pk}"
    if int(cache.get(fail_key, 0)) >= _PW_FAIL_LIMIT:
        security_event(request, "PASSWORD_CHANGE_RATE_LIMIT")
        return {"current_password": "تلاش‌های ناموفق زیاد بود؛ ۱۵ دقیقهٔ دیگر دوباره امتحان کنید."}
    if not user.check_password(current):
        cache.set(fail_key, int(cache.get(fail_key, 0)) + 1, _PW_FAIL_WINDOW)
        errors["current_password"] = "رمز فعلی درست نیست."
    if not _validate_simple_password(new):
        errors["new_password"] = "رمز جدید باید حداقل ۴ کاراکتر باشد."
    if "new_password" not in errors and new == current:
        errors["new_password"] = "رمز جدید باید با رمز فعلی فرق داشته باشد."
    if "new_password" not in errors and new != confirm:
        errors["confirm_password"] = "تکرار رمز با رمز جدید یکی نیست."
    if errors:
        return errors
    cache.delete(fail_key)
    user.set_password(new)
    user.plain_password = ""  # a self-chosen password must not stay visible to admins (and the old one is stale)
    user.save(update_fields=["password", "plain_password", "updated_at"])
    update_session_auth_hash(request, user)
    audit(request, "user.password_changed", "User", user, metadata={"changed_by": user.email, "self_service": True})
    return {}


@login_required
@require_http_methods(["GET", "POST"])
def profile_page(request: HttpRequest):
    """«پروفایل من»: photo, name, school info, goal and password for every role."""
    user = request.user
    if user.is_disabled:
        raise PermissionDenied("Access denied")
    student = StudentProfile.objects.filter(user=user).first() if user.role == User.Role.STUDENT else None
    extra = UserProfile.objects.filter(user=user).first()
    values, errors, bad_form = {}, {}, ""

    if request.method == "POST":
        action = request.POST.get("action", "")
        if action == "info":
            values, errors = _save_profile_info(request, user, student, extra)
            if not errors:
                messages.success(request, "اطلاعات پروفایل ذخیره شد.")
                return redirect("profile")
            bad_form = "info"
        elif action == "password":
            errors = _change_own_password(request, user)
            if not errors:
                messages.success(request, "رمز عبور با موفقیت تغییر کرد.")
                return redirect("profile")
            bad_form = "password"
        elif action == "avatar":
            upload = request.FILES.get("avatar")
            if upload is None:
                messages.error(request, "ابتدا یک عکس انتخاب کنید.")
            else:
                try:
                    profile_tools.set_avatar(user, upload)
                    audit(request, "profile.avatar_set", "User", user)
                    messages.success(request, "عکس پروفایل به‌روز شد.")
                except profile_tools.ProfileError as exc:
                    messages.error(request, str(exc))
            return redirect("profile")
        elif action == "avatar_remove":
            if profile_tools.remove_avatar(user):
                audit(request, "profile.avatar_removed", "User", user)
                messages.success(request, "عکس پروفایل حذف شد.")
            return redirect("profile")
        else:
            raise PermissionDenied("Unknown action")
    context = _profile_context(request, user, student, extra, values, errors)
    context["bad_form"] = bad_form
    return render(request, "webui/profile.html", context)


@login_required
def profile_avatar(request: HttpRequest, user_id: int):
    """Authenticated delivery of a stored avatar (never a public /media URL)."""
    owner = get_object_or_404(User, pk=user_id)
    if not profile_tools.can_view_avatar(request.user, owner):
        raise Http404()
    path = profile_tools.avatar_file(UserProfile.objects.filter(user=owner).first())
    if path is None:
        raise Http404()
    response = FileResponse(open(path, "rb"), content_type="image/jpeg")
    response["Cache-Control"] = "private, max-age=86400"
    response["X-Content-Type-Options"] = "nosniff"
    return response


@login_required
def notifications_page(request: HttpRequest):
    """«مشاهده همه»: the full notification list for any role (also the target
    of the mobile bell icon). Visiting it marks stored notifications read."""
    if request.user.is_disabled:
        raise PermissionDenied("Access denied")
    items = notifications_for(request.user, 100)
    mark_all_read(request.user)
    return render(request, "webui/notifications.html", {"notifications": items})


@require_POST
@login_required
def notifications_read(request: HttpRequest):
    """Called when the notification drawer opens: marks everything read."""
    mark_all_read(request.user)
    return JsonResponse({"ok": True})


_CARD_TONES = ("blue", "orange", "green", "pink")


def _student_card_rows(students, progress_by_id=None, feedback_by_id=None):
    """Rows for the shared student card (home + «دانش‌آموزان من»): the student, plan
    progress, photo URL and the «رشته/پایه» label — never the phone number."""
    students = list(students)
    extras = {e.user_id: e for e in UserProfile.objects.filter(user_id__in=[s.user_id for s in students])}
    rows = []
    for index, student in enumerate(students):
        extra = extras.get(student.user_id)
        avatar = ""
        if extra is not None and extra.avatar:
            stamp = int(extra.avatar_updated_at.timestamp()) if extra.avatar_updated_at else 0
            avatar = f"/profile/avatar/{student.user_id}?v={stamp}"
        rows.append({
            "student": student, "progress": (progress_by_id or {}).get(student.id),
            "avatar_url": avatar, "tone": _CARD_TONES[index % len(_CARD_TONES)],
            "label": profile_tools.student_label(student.grade_level, extra.field_of_study if extra else ""),
            "field": extra.field_of_study if extra else "",
            "feedback": (feedback_by_id or {}).get(student.id),
        })
    return rows


def _student_card_context():
    return {"grade_choices": list(profile_tools.GRADE_CHOICES), "field_choices": list(profile_tools.FIELD_CHOICES)}


@login_required
def counselor_home(request: HttpRequest):
    """Counselor's landing page («خانه»): recent activity from their own
    students (plan reports written / items ticked done, exams submitted)
    plus the roster of their students."""
    _require_role(request, User.Role.COUNSELOR)
    students = list(student_scope_for(request.user).select_related("user").order_by("user__name"))
    student_ids = [s.id for s in students]


    pending_feedbacks = [] if plan_disabled_for(request.user) else list(
        StudyPlanFeedback.objects.filter(item__student_id__in=student_ids, acknowledged_at__isnull=True)
        .select_related("item__student__user", "supervisor")
        .order_by("created_at")
    )

    # Dashboard figures for the new home layout (student cards + stat tubes).
    plan_off = plan_disabled_for(request.user)
    rows, stats, top_today = [], None, []
    nav = day_nav(request, _plan_local_today())
    if not plan_off:
        by_student = {student.id: [] for student in students}
        for item in StudyPlanItem.objects.filter(student__in=students):
            by_student[item.student_id].append(item)
        today = _plan_local_today()
        today_rows = [{"student": s, "progress": plan_progress(by_student[s.id], today)} for s in students]
        day_progress = {r["student"].id: r["progress"] for r in today_rows} if nav["is_today"] else {
            s.id: plan_progress(by_student[s.id], nav["day"]) for s in students}
        rows = _student_card_rows(students, day_progress)
        if today_rows:
            def _avg(key):
                return round(sum(r["progress"][key]["percent"] for r in today_rows) / len(today_rows))
            today_done = sum(r["progress"]["today"]["done_minutes"] for r in today_rows)
            today_planned = sum(r["progress"]["today"]["planned_minutes"] for r in today_rows)
            active_today = sum(1 for r in today_rows if r["progress"]["today"]["done_minutes"] > 0)
            top_today = sorted((r for r in today_rows if r["progress"]["today"]["done_minutes"] > 0),
                               key=lambda r: r["progress"]["today"]["done_minutes"], reverse=True)[:3]
            stats = {
                "today_pct": min(100, round(100 * today_done / today_planned)) if today_planned else 0,
                "week_pct": _avg("week"), "overall_pct": _avg("overall"),
                "today_done_label": minutes_label(today_done), "active_today": active_today,
            }
    else:
        rows = _student_card_rows(students)

    return render(request, panels.template_for(request.user, "counselor_home"), {**_student_card_context(), "day_nav": nav,
        "students": students, "rows": rows, "stats": stats, "top_today": top_today, "plan_off": plan_off,
        "pending_feedbacks": pending_feedbacks,
        "ready_versions": TestVersion.objects.filter(status=TestVersion.Status.PUBLISHED).select_related("test").order_by("test__title"),
    })


@login_required
def counselor_dashboard(request: HttpRequest):
    """«دانش‌آموزان من»: the counselor's students with their study hours
    (today / this week / whole plan). «مشاهده پرونده» opens the student's plan
    page; the exams page is reached from there."""
    _require_role(request, User.Role.COUNSELOR)
    students = list(student_scope_for(request.user).select_related("user").order_by("user__name"))
    plan_off = plan_disabled_for(request.user)
    by_student = {student.id: [] for student in students}
    if not plan_off:
        for item in StudyPlanItem.objects.filter(student__in=students):
            by_student[item.student_id].append(item)
    nav = day_nav(request, _plan_local_today())
    rows = _student_card_rows(students, {student.id: plan_progress(by_student[student.id], nav["day"]) for student in students})
    return render(request, "webui/counselor.html", {**_student_card_context(), "day_nav": nav, "rows": rows, "students": students, "plan_off": plan_off})


@require_POST
@login_required
def create_student(request: HttpRequest):
    _require_role(request, User.Role.COUNSELOR)
    name = request.POST.get("name", "").strip()
    # فیلد فرم همچنان "email" نام دارد (برای سازگاری با قرارداد فرانت‌اند)
    # اما دانش‌آموز در این فیلد شماره موبایل خود را وارد می‌کند.
    phone = _normalize_student_phone(request.POST.get("email", ""))
    password = request.POST.get("password", "")
    if not _validate_simple_password(password):
        messages.error(request, "رمز عبور باید حداقل ۴ کاراکتر باشد.")
        return redirect("counselor_dashboard")
    if not name or not PHONE_RE.match(phone):
        messages.error(request, "شماره موبایل نامعتبر است؛ به‌صورت ۰۹xxxxxxxxx وارد کنید.")
        return redirect("counselor_dashboard")
    if User.objects.filter(email=phone).exists():
        messages.error(request, "حسابی با این شماره موبایل قبلاً ثبت شده است.")
        return redirect("counselor_dashboard")
    try:
        with transaction.atomic():
            user = User.objects.create_user(email=phone, password=password, name=name, role=User.Role.STUDENT, organization=request.user.organization)
            user.plain_password = password
            user.save(update_fields=["plain_password"])
            grade = profile_tools.clean_text(request.POST.get("grade_level", ""))[:80]
            field = profile_tools.clean_text(request.POST.get("field_of_study", ""))[:40]
            profile = StudentProfile.objects.create(user=user, organization=request.user.organization, student_code=f"STU-{user.id:05d}", created_by=request.user, grade_level=grade)
            if field:
                extra = profile_tools.get_extra(user)
                extra.field_of_study = field
                extra.save(update_fields=["field_of_study", "updated_at"])
            relation = CounselorStudentRelation(organization=request.user.organization, counselor=request.user, student=profile, created_by=request.user)
            relation.full_clean()
            relation.save()
    except (IntegrityError, ValidationError):
        # Student creation is independent from the counselor's study-plan
        # setting.  Any data/relation validation failure should return a clean
        # form error rather than a 500 response.
        messages.error(request, "ایجاد حساب انجام نشد. اطلاعات را بررسی کنید.")
        return redirect("counselor_dashboard")
    audit(request, "student.create", "StudentProfile", profile)
    messages.success(request, f"حساب دانش‌آموز «{user.name}» با شماره موبایل {phone} ایجاد شد.")
    return redirect("counselor_dashboard")


@require_POST
@login_required
def counselor_student_set_name(request: HttpRequest, student_id: int):
    """Allow counselor to rename one of their students."""
    _require_role(request, User.Role.COUNSELOR)
    from platform_core.permissions import student_scope_for
    student = get_object_or_404(student_scope_for(request.user), pk=student_id)
    new_name = request.POST.get("new_name", "").strip()
    back = redirect(_folder_url(student, "ws-profile")) if request.POST.get("next") == "folder" else redirect("counselor_dashboard")
    if not new_name:
        messages.error(request, "نام نمی‌تواند خالی باشد.")
        return back
    old_name = student.user.name
    student.user.name = new_name
    student.user.save(update_fields=["name"])
    audit(request, "user.name_changed", "User", student.user, metadata={"old": old_name, "new": new_name})
    messages.success(request, f"نام «{old_name or student.user.email}» به «{new_name}» تغییر یافت.")
    return back


@require_POST
@login_required
def counselor_student_set_info(request: HttpRequest, student_id: int):
    """ویرایش نام، پایه و رشتهٔ یکی از دانش‌آموزان مشاور (از منوی ⋮ کارت)."""
    _require_role(request, User.Role.COUNSELOR)
    from platform_core.permissions import student_scope_for
    student = get_object_or_404(student_scope_for(request.user).select_related("user"), pk=student_id)
    back = redirect("counselor_home") if request.POST.get("next") == "home" else redirect("counselor_dashboard")
    name = profile_tools.clean_text(request.POST.get("new_name", ""))
    grade = profile_tools.clean_text(request.POST.get("grade_level", ""))
    field = profile_tools.clean_text(request.POST.get("field_of_study", ""))
    if not name:
        messages.error(request, "نام نمی‌تواند خالی باشد.")
        return back
    if len(name) > 150 or len(grade) > 80 or len(field) > 40:
        messages.error(request, "مقدار واردشده خیلی طولانی است.")
        return back
    old_name = student.user.name
    if name != old_name:
        student.user.name = name
        student.user.save(update_fields=["name"])
    student.grade_level = grade
    student.save(update_fields=["grade_level", "updated_at"])
    extra = profile_tools.get_extra(student.user)
    extra.field_of_study = field
    extra.save(update_fields=["field_of_study", "updated_at"])
    audit(request, "student.info_changed", "StudentProfile", student, metadata={"name": name, "grade": grade, "field": field})
    messages.success(request, f"مشخصات «{name}» ذخیره شد.")
    return back


REACTION_MAX_LENGTH = 200


@require_POST
@login_required
def student_react(request: HttpRequest, student_id: int):
    """«واکنش به عملکرد»: a short message from the counselor (a quick chip or free
    text) that lands in the student's notifications."""
    _require_role(request, User.Role.COUNSELOR)
    student = get_object_or_404(student_scope_for(request.user).select_related("user"), pk=student_id)
    text = (request.POST.get("text") or "").strip()
    if not text:
        messages.error(request, "متن واکنش را بنویسید یا یکی از پیام‌های آماده را انتخاب کنید.")
    elif len(text) > REACTION_MAX_LENGTH:
        messages.error(request, f"واکنش حداکثر {_to_persian_digits(str(REACTION_MAX_LENGTH))} نویسه می‌تواند باشد.")
    else:
        notify(organization=student.organization, recipient=student.user, kind="COUNSELOR_REACTION",
               title=f"پیام از مشاورت، {request.user.name}", body=text)
        audit(request, "student.reaction", "StudentProfile", student)
        messages.success(request, f"پیام برای {student.user.name} ارسال شد.")
    return redirect(request.POST.get("next") if request.POST.get("next") in ("/counselor/home",) else "/counselor/home")


@require_POST
@login_required
def counselor_student_delete(request: HttpRequest, student_id: int):
    """Allow a counselor to permanently delete one of their own students."""
    _require_role(request, User.Role.COUNSELOR)
    from platform_core.permissions import student_scope_for
    student = get_object_or_404(student_scope_for(request.user).select_related("user"), pk=student_id)
    try:
        snapshot = delete_user_account(actor=request.user, target=student.user)
    except PermissionDenied:
        security_event(request, "USER_DELETE_DENIED", student.user)
        raise
    except (ValidationError, IntegrityError) as exc:
        messages.error(request, getattr(exc, "message", None) or "حذف این دانش‌آموز امکان‌پذیر نیست.")
        return redirect("counselor_dashboard")
    audit(request, "user.delete", "User", metadata={"role": snapshot["role"], "by": "counselor"})
    messages.success(request, f"دانش‌آموز «{snapshot['name'] or snapshot['email']}» به‌طور کامل حذف شد.")
    return redirect("counselor_dashboard")



@login_required
@require_http_methods(["GET", "POST"])
def transfer_counselor_supervisor(request: HttpRequest):
    """Transfer an existing supervision relationship within the organization."""
    _require_role(request, User.Role.TECH_ADMIN, User.Role.SUPERVISOR_MANAGER, User.Role.SUPERVISOR)
    organization = request.user.organization
    if organization is None:
        raise PermissionDenied("Organization required")
    if request.method == "POST":
        return_view = ("admin_users" if request.user.role == User.Role.TECH_ADMIN
                       and request.POST.get("return_to") == "admin_users"
                       else "transfer_counselor_supervisor")
        try:
            counselor_id = int(request.POST.get("counselor", ""))
            source_id = int(request.POST.get("source", ""))
            destination_id = int(request.POST.get("destination", ""))
        except (ValueError, TypeError):
            messages.error(request, "اطلاعات انتقال معتبر نیست.")
            return redirect(return_view)
        with transaction.atomic():
            counselor = get_object_or_404(User.objects.select_for_update(), pk=counselor_id,
                organization=organization, role=User.Role.COUNSELOR, is_active=True, is_disabled=False)
            destination = get_object_or_404(User, pk=destination_id, organization=organization,
                role=User.Role.SUPERVISOR, is_active=True, is_disabled=False)
            relation = SupervisorCounselorRelation.objects.select_for_update().filter(
                organization=organization, counselor=counselor, status="ACTIVE", valid_to__isnull=True).first()
            if not relation or relation.supervisor_id != source_id:
                messages.error(request, "ناظر فعلی تغییر کرده است؛ دوباره تلاش کنید.")
                return redirect(return_view)
            if request.user.role == User.Role.SUPERVISOR and relation.supervisor_id != request.user.id:
                raise PermissionDenied("Only your own counselors can be transferred")
            if relation.supervisor_id == destination.id:
                messages.error(request, "ناظر مقصد باید با ناظر فعلی متفاوت باشد.")
                return redirect(return_view)
            now = timezone.now()
            relation.status = SupervisorCounselorRelation.Status.ENDED
            relation.valid_to = now
            relation.save(update_fields=["status", "valid_to", "updated_at"])
            new_relation = SupervisorCounselorRelation.objects.create(
                organization=organization, counselor=counselor, supervisor=destination,
                created_by=request.user, valid_from=now)
            audit(request, "counselor.supervisor_transfer", "SupervisorCounselorRelation", new_relation,
                {"counselor_id": counselor.id, "previous_supervisor_id": source_id, "new_supervisor_id": destination.id})
        messages.success(request, "انتقال مشاور با موفقیت انجام شد.")
        return redirect(return_view)
    relations = SupervisorCounselorRelation.objects.filter(
        organization=organization, status="ACTIVE", valid_to__isnull=True,
        counselor__role=User.Role.COUNSELOR, counselor__is_active=True, counselor__is_disabled=False,
    ).select_related("counselor", "supervisor").order_by("counselor__name")
    if request.user.role == User.Role.SUPERVISOR:
        relations = relations.filter(supervisor=request.user)
    supervisors = User.objects.filter(organization=organization, role=User.Role.SUPERVISOR,
        is_active=True, is_disabled=False).order_by("name", "email")
    return render(request, "webui/transfer_counselor_supervisor.html", {
        "relations": relations, "supervisors": supervisors,
    })


@login_required
def supervisor_dashboard(request: HttpRequest):
    _require_role(request, User.Role.SUPERVISOR)
    relations = SupervisorCounselorRelation.objects.filter(supervisor=request.user, status="ACTIVE", valid_to__isnull=True).select_related("counselor")
    counselors = [relation.counselor for relation in relations]
    students_map = students_by_counselor_bulk(counselors, request.user.organization)
    counselor_data = [(counselor, students_map.get(counselor.id, [])) for counselor in counselors]
    events = AuditEvent.objects.filter(organization=request.user.organization).select_related("actor")[:20]

    # Exams taken by this supervisor's own students only (i.e. students of
    # the counselors under this supervisor) -- never other supervisors'
    # counselors/students, unlike the org-wide list on the Supervisor
    # Manager ("مدیر ناظر") panel.
    own_student_ids = list(student_scope_for(request.user).values_list("id", flat=True))
    published_versions = list(
        TestVersion.objects.filter(status=TestVersion.Status.PUBLISHED).select_related("test").order_by("test__title", "version")
    )
    participant_counts = {
        row["assignment__test_version_id"]: row["participant_count"]
        for row in TestAttempt.objects.filter(
            assignment__test_version_id__in=[v.id for v in published_versions],
            assignment__student_id__in=own_student_ids,
            submitted_at__isnull=False,
        )
        .values("assignment__test_version_id")
        .annotate(participant_count=Count("assignment__student_id", distinct=True))
    }
    exam_versions_overview = [
        {"version": version, "participant_count": participant_counts[version.id]}
        for version in published_versions
        if version.id in participant_counts
    ]

    # Study plans of this supervisor's own students: progress numbers (the
    # charts are on each student's file) + the dated feedback / counselor
    # confirmation trail.
    plan_items_by_student = {sid: [] for sid in own_student_ids}
    for plan_item in StudyPlanItem.objects.filter(student_id__in=own_student_ids):
        plan_items_by_student[plan_item.student_id].append(plan_item)
    feedbacks = list(
        StudyPlanFeedback.objects.filter(item__student_id__in=own_student_ids)
        .select_related("item__student__user", "supervisor", "acknowledged_by")
        .order_by("-created_at")
    )
    feedback_counts = {}
    for fb in feedbacks:
        counts = feedback_counts.setdefault(fb.item.student_id, {"pending": 0, "acknowledged": 0})
        counts["acknowledged" if fb.is_acknowledged else "pending"] += 1
    nav = day_nav(request, _plan_local_today(), "sup-plans")
    plan_groups = [
        {
            "counselor": counselor,
            "rows": _student_card_rows(
                students,
                {student.id: plan_progress(plan_items_by_student.get(student.id, []), nav["day"]) for student in students},
                feedback_counts,
            ),
        }
        for counselor, students in counselor_data
    ]
    counselor_cards = [(counselor, _student_card_rows(students)) for counselor, students in counselor_data]

    return render(request, "webui/supervisor.html", {
        "counselor_data": counselor_data, "counselor_cards": counselor_cards, "day_nav": nav,
        "events": events,
        "exam_versions_overview": exam_versions_overview,
        "plan_groups": plan_groups,
        "feedback_events": feedbacks[:20],
        "feedback_pending_total": sum(1 for fb in feedbacks if not fb.is_acknowledged),
    })


@require_POST
@login_required
def create_counselor(request: HttpRequest):
    _require_role(request, User.Role.SUPERVISOR)
    name, email, password = request.POST.get("name", "").strip(), request.POST.get("email", "").strip().lower(), request.POST.get("password", "")
    try:
        validate_password(password)
    except ValidationError:
        messages.error(request, "اطلاعات حساب کامل نیست یا رمز عبور ایمن نیست.")
        return redirect("supervisor_dashboard")
    if not name or not email or User.objects.filter(email=email).exists():
        messages.error(request, "اطلاعات حساب کامل نیست یا این حساب قابل ایجاد نیست.")
        return redirect("supervisor_dashboard")
    try:
        with transaction.atomic():
            counselor = User.objects.create_user(email=email, password=password, name=name, role=User.Role.COUNSELOR, organization=request.user.organization)
            counselor.plain_password = password
            counselor.save(update_fields=["plain_password"])
            relation = SupervisorCounselorRelation(organization=request.user.organization, supervisor=request.user, counselor=counselor, created_by=request.user)
            relation.full_clean()
            relation.save()
    except IntegrityError:
        messages.error(request, "ایجاد حساب انجام نشد. اطلاعات را بررسی کنید.")
        return redirect("supervisor_dashboard")
    audit(request, "counselor.create", "User", counselor)
    return redirect("supervisor_dashboard")


@login_required
def admin_users(request: HttpRequest):
    """Technical-administrator user management list."""
    _require_role(request, User.Role.TECH_ADMIN)
    users = User.objects.select_related("organization").order_by("role", "name", "email")
    # Build student→counselor map
    student_counselor_map = {}
    from platform_core.models import CounselorStudentRelation
    for rel in CounselorStudentRelation.objects.filter(status="ACTIVE", valid_to__isnull=True).select_related("counselor", "student__user"):
        student_counselor_map[rel.student.user_id] = rel.counselor.name or rel.counselor.email
    # Users overview: active-user counts per role (matches the project's
    # existing is_disabled=False convention for who counts as active).
    role_labels = {
        User.Role.STUDENT: "تعداد دانش‌آموزان",
        User.Role.COUNSELOR: "تعداد مشاوران",
        User.Role.SUPERVISOR: "تعداد مشاوران ناظر",
        User.Role.SUPERVISOR_MANAGER: "تعداد مدیران ناظر",
        User.Role.TECH_ADMIN: "تعداد مدیران",
    }
    active_role_counts = {
        row["role"]: row["total"]
        for row in User.objects.filter(is_disabled=False).values("role").annotate(total=Count("id"))
    }
    role_summary = [
        {"label": role_labels.get(code, f"تعداد {label}"), "count": active_role_counts.get(code, 0)}
        for code, label in User.Role.choices
    ]
    plan_disabled_ids = set(UserProfile.objects.filter(plan_disabled=True).values_list("user_id", flat=True))
    panel_by_user = dict(UserProfile.objects.exclude(panel="").values_list("user_id", "panel"))
    counselors = list(User.objects.filter(role=User.Role.COUNSELOR, is_disabled=False).order_by("name", "email"))
    supervisor_links = SupervisorCounselorRelation.objects.filter(
        organization=request.user.organization, status=SupervisorCounselorRelation.Status.ACTIVE,
        valid_to__isnull=True, counselor__organization=request.user.organization,
        counselor__role=User.Role.COUNSELOR, counselor__is_active=True, counselor__is_disabled=False,
    ).select_related("supervisor") if request.user.organization_id else SupervisorCounselorRelation.objects.none()
    counselor_supervisor_map = {link.counselor_id: link for link in supervisor_links}
    transfer_supervisors = User.objects.filter(
        organization=request.user.organization, role=User.Role.SUPERVISOR,
        is_active=True, is_disabled=False,
    ).order_by("name", "email") if request.user.organization_id else User.objects.none()
    return render(request, "webui/admin_users.html", {
        "users": users, "plan_disabled_ids": plan_disabled_ids, "counselors": counselors,
        "creatable_roles": ADMIN_CREATABLE_ROLES,
        "staff_roles": [(r, r.label) for r in (User.Role.COUNSELOR, User.Role.SUPERVISOR, User.Role.SUPERVISOR_MANAGER)],
        "panel_choices": list(panels.PANELS.items()), "panel_by_user": panel_by_user,
        "student_counselor_map": student_counselor_map,
        "counselor_supervisor_map": counselor_supervisor_map, "transfer_supervisors": transfer_supervisors,
        "role_summary": role_summary,
    })


ADMIN_CREATABLE_ROLES = (
    (User.Role.COUNSELOR, "مشاور"),
    (User.Role.SUPERVISOR, "مشاور ناظر"),
    (User.Role.SUPERVISOR_MANAGER, "مدیر ناظر"),
    (User.Role.STUDENT, "دانش‌آموز"),
    (User.Role.SCANNER, "اسکنر همایش"),
)


@require_POST
@login_required
def admin_user_create(request: HttpRequest):
    """Create a counselor, supervisor, or student account (technical administrator only)."""
    _require_role(request, User.Role.TECH_ADMIN)
    role = request.POST.get("role", "").strip()
    name = request.POST.get("name", "").strip()
    raw_identifier = request.POST.get("email", "").strip().lower()
    password = request.POST.get("password", "")
    valid_roles = {code for code, _ in ADMIN_CREATABLE_ROLES}
    if role not in valid_roles:
        messages.error(request, "نقش انتخاب‌شده مجاز نیست.")
        return redirect("admin_users")
    if role == User.Role.STUDENT:
        # دانش‌آموزان با شماره موبایل ثبت‌نام می‌شوند، نه ایمیل.
        email = _normalize_student_phone(raw_identifier)
        if not PHONE_RE.match(email):
            messages.error(request, "شماره موبایل نامعتبر است؛ به‌صورت ۰۹xxxxxxxxx وارد کنید.")
            return redirect("admin_users")
        if not _validate_simple_password(password):
            messages.error(request, "رمز عبور باید حداقل ۴ کاراکتر باشد.")
            return redirect("admin_users")
    else:
        email = raw_identifier
        try:
            validate_password(password)
        except ValidationError:
            messages.error(request, "اطلاعات حساب کامل نیست یا رمز عبور ایمن نیست.")
            return redirect("admin_users")
    if not name or not email or User.objects.filter(email=email).exists():
        messages.error(request, "اطلاعات حساب کامل نیست یا این حساب قابل ایجاد نیست.")
        return redirect("admin_users")
    try:
        with transaction.atomic():
            user = User.objects.create_user(email=email, password=password, name=name, role=role, organization=request.user.organization)
            user.plain_password = password
            user.save(update_fields=["plain_password"])
            if role == User.Role.STUDENT:
                StudentProfile.objects.create(user=user, organization=request.user.organization, student_code=f"STU-{user.id:05d}", created_by=request.user)
    except IntegrityError:
        messages.error(request, "ایجاد حساب انجام نشد. اطلاعات را بررسی کنید.")
        return redirect("admin_users")
    audit(request, "user.create", "User", user, metadata={"role": role})
    messages.success(request, f"حساب «{user.name}» با نقش {user.get_role_display()} ایجاد شد.")
    return redirect("admin_users")


@require_POST
@login_required
def admin_user_delete(request: HttpRequest, user_id: int):
    """Permanently delete a user account (technical administrator only)."""
    _require_role(request, User.Role.TECH_ADMIN)
    target = get_object_or_404(User, pk=user_id)
    try:
        snapshot = delete_user_account(actor=request.user, target=target)
    except PermissionDenied:
        security_event(request, "USER_DELETE_DENIED", target)
        raise
    except (ValidationError, IntegrityError) as exc:
        messages.error(request, getattr(exc, "message", None) or "حذف این حساب کاربری امکان‌پذیر نیست.")
        return redirect("admin_users")
    audit(request, "user.delete", "User", metadata={"role": snapshot["role"]})
    messages.success(request, f"حساب کاربری «{snapshot['name'] or snapshot['email']}» به‌طور کامل حذف شد.")
    return redirect("admin_users")


@require_POST
@login_required
def admin_user_transfer_counselor(request: HttpRequest, user_id: int):
    """Move a student to another counselor. The old counselor's link is ended
    (so the student disappears from their list and every counselor-scoped
    page) and a new active link is created for the new counselor."""
    _require_role(request, User.Role.TECH_ADMIN)
    student = get_object_or_404(StudentProfile.objects.select_related("user"), user_id=user_id, user__role=User.Role.STUDENT)
    new_counselor = get_object_or_404(User, pk=request.POST.get("new_counselor_id") or 0, role=User.Role.COUNSELOR, is_disabled=False)
    reason = request.POST.get("reason", "").strip() or "انتقال توسط مدیر فنی"
    try:
        transfer_student(actor=request.user, student=student, new_counselor=new_counselor, reason=reason)
    except PermissionDenied:
        security_event(request, "STUDENT_TRANSFER_DENIED", student.user)
        raise
    except ValidationError as exc:
        text = " ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
        if "already assigned" in text:
            text = "این دانش‌آموز هم‌اکنون زیر نظر همین مشاور است."
        else:
            text = "انتقال دانش‌آموز انجام نشد. اطلاعات را بررسی کنید."
        messages.error(request, text)
        return redirect("admin_users")
    messages.success(request, f"«{student.user.name or student.user.email}» به مشاور «{new_counselor.name or new_counselor.email}» منتقل شد و دیگر در فهرست مشاور قبلی نیست.")
    return redirect("admin_users")


@require_POST
@login_required
def admin_user_set_role(request: HttpRequest, user_id: int):
    """مدیر فنی: تغییر نقش مشاور ↔ مشاور ناظر ↔ مدیر ناظر (با انتقال امن دانش‌آموزان)."""
    from platform_core.services import STAFF_ROLES, change_staff_role
    _require_role(request, User.Role.TECH_ADMIN)
    target = get_object_or_404(User, pk=user_id, role__in=STAFF_ROLES)
    new_role = request.POST.get("new_role", "").strip()
    raw_counselor = request.POST.get("new_counselor_id", "").strip()
    new_counselor = User.objects.filter(pk=raw_counselor, role=User.Role.COUNSELOR).first() if raw_counselor.isdigit() else None
    try:
        result = change_staff_role(actor=request.user, target=target, new_role=new_role, new_counselor=new_counselor)
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
        return redirect("admin_users")
    audit(request, "user.role_changed", "User", target, metadata={
        "from": result["old_role"], "to": result["new_role"],
        "students_moved": result["students_moved"], "links_ended": result["links_ended"],
    })
    extra = []
    if result["students_moved"]:
        extra.append(f"{result['students_moved']} دانش‌آموز به «{new_counselor.name or new_counselor.email}» منتقل شد")
    if result["links_ended"]:
        extra.append(f"{result['links_ended']} پیوند مشاور/ناظر پایان یافت")
    messages.success(request, f"نقش «{target.name or target.email}» به «{User.Role(new_role).label}» تغییر کرد." + (" (" + "؛ ".join(extra) + ")" if extra else ""))
    return redirect("admin_users")


@require_POST
@login_required
def admin_user_set_panel(request: HttpRequest, user_id: int):
    """مدیر فنی: انتقال یک مشاور به پنل دیگر (نقش و قابلیت‌ها همان مشاور می‌ماند)."""
    _require_role(request, User.Role.TECH_ADMIN)
    target = get_object_or_404(User, pk=user_id, role=User.Role.COUNSELOR)
    key = request.POST.get("panel", "")
    if key not in panels.PANELS:
        messages.error(request, "پنل انتخاب‌شده معتبر نیست.")
        return redirect("admin_users")
    extra = profile_tools.get_extra(target)
    extra.panel = key
    extra.save(update_fields=["panel", "updated_at"])
    audit(request, "user.panel_changed", "User", target, metadata={"panel": key or "standard"})
    messages.success(request, f"«{target.name or target.email}» به «{panels.PANELS[key]}» منتقل شد.")
    return redirect("staff_access")


@require_POST
@login_required
def admin_user_set_password(request: HttpRequest, user_id: int):
    """Allow admin to set/view a user's password."""
    _require_role(request, User.Role.TECH_ADMIN)
    target = get_object_or_404(User, pk=user_id)
    new_password = request.POST.get("new_password", "").strip()
    if not new_password:
        messages.error(request, "رمز عبور نمی‌تواند خالی باشد.")
        return redirect("admin_users")
    # Minimal validation: student passwords just need 4 chars, others need 8
    if target.role == User.Role.STUDENT:
        if not _validate_simple_password(new_password):
            messages.error(request, "رمز عبور باید حداقل ۴ کاراکتر باشد.")
            return redirect("admin_users")
    else:
        if len(new_password) < 6:
            messages.error(request, "رمز عبور باید حداقل ۶ کاراکتر باشد.")
            return redirect("admin_users")
    target.set_password(new_password)
    target.plain_password = new_password
    target.save(update_fields=["password", "plain_password"])
    audit(request, "user.password_changed", "User", target, metadata={"changed_by": request.user.email})
    messages.success(request, f"رمز عبور «{target.name or target.email}» تغییر کرد.")
    return redirect("admin_users")


@require_POST
@login_required
def admin_user_set_plan_disabled(request: HttpRequest, user_id: int):
    """«حذف برنامه»: remove the study-plan feature (exams only) for one
    counselor and their students. Technical administrator only."""
    _require_role(request, User.Role.TECH_ADMIN)
    target = get_object_or_404(User, pk=user_id, role=User.Role.COUNSELOR)
    disabled = request.POST.get("plan_disabled") == "on"
    extra = profile_tools.get_extra(target)
    extra.plan_disabled = disabled
    extra.save(update_fields=["plan_disabled", "updated_at"])
    audit(request, "user.plan_disabled_changed", "User", target, metadata={"plan_disabled": disabled})
    if disabled:
        messages.success(request, f"برنامه برای «{target.name or target.email}» و دانش‌آموزانش حذف شد؛ فقط آزمون‌ها باقی ماند.")
    else:
        messages.success(request, f"برنامه برای «{target.name or target.email}» و دانش‌آموزانش دوباره فعال شد.")
    return redirect("staff_access")


@require_POST
@login_required
def admin_user_set_assessment_access(request: HttpRequest, user_id: int):
    """مدیر فنی: دادن/گرفتن «دسترسی ساخت آزمون روان‌شناختی» به مشاور، مشاور ناظر یا مدیر ناظر.
    کاربرِ دارای دسترسی فقط آزمون‌های خودش را می‌سازد/ویرایش می‌کند؛ انتشار فقط با مدیر فنی است."""
    _require_role(request, User.Role.TECH_ADMIN)
    target = get_object_or_404(User, pk=user_id, role__in=ASSESSMENT_GRANTABLE_ROLES)
    enabled = request.POST.get("assessment_builder_access") == "on"
    extra = profile_tools.get_extra(target)
    extra.assessment_builder_access = enabled
    extra.save(update_fields=["assessment_builder_access", "updated_at"])
    audit(request, "user.assessment_access_changed", "User", target, metadata={"assessment_builder_access": enabled})
    messages.success(request, f"دسترسی ساخت آزمون روان‌شناختی برای «{target.name or target.email}» {'فعال' if enabled else 'غیرفعال'} شد.")
    return redirect("staff_access")


@require_POST
@login_required
def admin_user_set_name(request: HttpRequest, user_id: int):
    """Allow admin to change a user's display name."""
    _require_role(request, User.Role.TECH_ADMIN)
    target = get_object_or_404(User, pk=user_id)
    new_name = request.POST.get("new_name", "").strip()
    if not new_name:
        messages.error(request, "نام نمی‌تواند خالی باشد.")
        return redirect("admin_users")
    old_name = target.name
    target.name = new_name
    target.save(update_fields=["name"])
    audit(request, "user.name_changed", "User", target, metadata={"old": old_name, "new": new_name})
    messages.success(request, f"نام «{old_name or target.email}» به «{new_name}» تغییر یافت.")
    return redirect("admin_users")


@login_required
def maintenance_settings(request: HttpRequest):
    """Technical-administrator control for site-wide maintenance mode.

    While enabled, every other account sees a plain "system is updating"
    page instead of the app (see MaintenanceModeMiddleware); technical
    administrators and superusers keep working normally.
    """
    _require_role(request, User.Role.TECH_ADMIN)
    settings_row = PlatformSettings.get_solo()
    if request.method == "POST":
        action = request.POST.get("action")
        new_message = request.POST.get("maintenance_message", "").strip()
        if new_message:
            settings_row.maintenance_message = new_message
        if action == "enable":
            settings_row.maintenance_mode = True
            settings_row.maintenance_enabled_at = timezone.now()
            settings_row.maintenance_updated_by = request.user
            settings_row.save()
            audit(request, "system.maintenance_enabled", "PlatformSettings", metadata={"message": settings_row.maintenance_message})
            messages.success(request, "حالت بروزرسانی فعال شد. سایر کاربران با صفحه «در حال بروزرسانی» مواجه می‌شوند.")
        elif action == "disable":
            settings_row.maintenance_mode = False
            settings_row.maintenance_updated_by = request.user
            settings_row.save()
            audit(request, "system.maintenance_disabled", "PlatformSettings")
            messages.success(request, "حالت بروزرسانی غیرفعال شد و سامانه برای همه کاربران در دسترس است.")
        else:
            settings_row.maintenance_updated_by = request.user
            settings_row.save()
            messages.success(request, "پیام بروزرسانی ذخیره شد.")
        return redirect("maintenance_settings")
    return render(request, "webui/maintenance_settings.html", {"settings_row": settings_row})


def maintenance_notice(request: HttpRequest):
    """Public "system is updating" page. MaintenanceModeMiddleware sends every
    blocked visitor here with a normal redirect instead of rendering the
    message directly on their original URL, so hosting panels/CDNs that
    rewrite non-200 responses can no longer swallow the message -- this page
    always answers with a plain 200 OK.

    If maintenance mode has since been turned off, send the visitor back to
    the home page instead of showing a stale message.
    """
    settings_row = PlatformSettings.objects.filter(pk=1).values("maintenance_mode", "maintenance_message").first()
    if not settings_row or not settings_row["maintenance_mode"]:
        return redirect("home")
    message = settings_row["maintenance_message"] or "سامانه در حال بروزرسانی است. لطفاً کمی بعد دوباره تلاش کنید."
    response = render(request, "webui/maintenance.html", {"maintenance_message": message})
    response.headers["Retry-After"] = "300"
    return response


@login_required
def admin_login_as_user(request: HttpRequest, user_id: int):
    """Admin impersonation: log in as another user, preserving admin session."""
    _require_role(request, User.Role.TECH_ADMIN)
    target = get_object_or_404(User, pk=user_id)
    if target.pk == request.user.pk:
        messages.error(request, "نمی‌توانید به‌عنوان خودتان وارد شوید.")
        return redirect("admin_users")
    real_admin_id = request.user.pk
    from django.contrib.auth import login as auth_login
    # The project's AUTHENTICATION_BACKENDS only registers EmailBackend, not
    # Django's default ModelBackend. Django's session-based auth.get_user()
    # only restores the logged-in user if the backend stored in the session
    # is listed in AUTHENTICATION_BACKENDS; otherwise it silently falls back
    # to AnonymousUser on the very next request. Using ModelBackend here was
    # why "Login as User" appeared to log the target in but then bounced
    # straight back to the login page instead of the target's own panel.
    target.backend = "platform_core.backends.EmailBackend"
    auth_login(request, target)
    # Session values must be set *after* login(): Django flushes the session
    # whenever the authenticated user changes, which would silently wipe out
    # anything stored beforehand (this used to drop the impersonation state,
    # so "Login as User" landed the admin back on the login screen instead
    # of the target's own panel).
    request.session["impersonating_as"] = target.pk
    request.session["real_admin_id"] = real_admin_id
    audit(request, "admin.impersonate_start", "User", target, metadata={"admin_id": real_admin_id})
    messages.info(request, f"در حال مشاهده پنل کاربر «{target.name}» هستید.")
    role_map = {
        User.Role.STUDENT: "student_dashboard",
        User.Role.COUNSELOR: "counselor_home",
        User.Role.SUPERVISOR: "supervisor_dashboard",
        User.Role.SUPERVISOR_MANAGER: "supervisor_manager",
    }
    dest = role_map.get(target.role, "home")
    return redirect(dest)


@login_required
def admin_return_from_impersonation(request: HttpRequest):
    """Return the admin or supervisor manager to their own session after impersonation."""
    real_admin_id = request.session.get("real_admin_id")
    if not real_admin_id:
        return redirect("home")
    real_user = get_object_or_404(User, pk=real_admin_id, role__in=[User.Role.TECH_ADMIN, User.Role.SUPERVISOR_MANAGER])
    from django.contrib.auth import login as auth_login
    # Same backend fix as admin_login_as_user / supervisor_manager_login_as_user.
    real_user.backend = "platform_core.backends.EmailBackend"
    auth_login(request, real_user)
    request.session.pop("impersonating_as", None)
    request.session.pop("real_admin_id", None)
    messages.success(request, "به پنل مدیریت بازگشتید.")
    # Land back on whichever page lists user accounts (and thus has the
    # "login as" buttons that started the impersonation), same as the
    # TECH_ADMIN case.
    return redirect("supervisor_manager_users" if real_user.role == User.Role.SUPERVISOR_MANAGER else "admin_users")


# ---------------------------------------------------------------------------
# Supervisor Manager panel ("مدیر ناظر" role — distinct from "مشاور ناظر"/
# SUPERVISOR, which keeps its own separate, unchanged dashboard).
# ---------------------------------------------------------------------------

def _supervisor_manager_role_summary(org):
    """Shared org-scoped role counts, used by both the main dashboard and
    the user-accounts page."""
    role_labels = {
        User.Role.STUDENT: "تعداد دانش‌آموزان",
        User.Role.COUNSELOR: "تعداد مشاوران",
        User.Role.SUPERVISOR: "تعداد مشاوران ناظر",
        User.Role.SUPERVISOR_MANAGER: "تعداد مدیران ناظر",
        User.Role.TECH_ADMIN: "تعداد مدیران",
    }
    active_role_counts = {
        row["role"]: row["total"]
        for row in User.objects.filter(organization=org, is_disabled=False).values("role").annotate(total=Count("id"))
    }
    return [
        {"label": role_labels.get(code, f"تعداد {label}"), "count": active_role_counts.get(code, 0)}
        for code, label in User.Role.choices
    ]


@login_required
def supervisor_manager(request: HttpRequest):
    """Supervisor Manager dashboard: org stats and the counselor/supervisor
    hierarchy overview. User-account management lives on its own page,
    see supervisor_manager_users."""
    _require_role(request, User.Role.SUPERVISOR_MANAGER)
    org = request.user.organization
    role_summary = _supervisor_manager_role_summary(org)

    supervisor_links = SupervisorCounselorRelation.objects.filter(
        organization=org, status="ACTIVE", valid_to__isnull=True
    ).select_related("supervisor", "counselor")
    counselor_supervisor_map = {link.counselor_id: link.supervisor for link in supervisor_links}

    supervisors_overview = []
    for supervisor in User.objects.filter(organization=org, role=User.Role.SUPERVISOR).order_by("name"):
        counselors_here = [link.counselor for link in supervisor_links if link.supervisor_id == supervisor.id]
        supervisors_overview.append({"supervisor": supervisor, "counselors": counselors_here})

    counselors_qs = list(User.objects.filter(organization=org, role=User.Role.COUNSELOR).order_by("name"))
    students_map = students_by_counselor_bulk(counselors_qs, org)
    counselors_overview = []
    for counselor in counselors_qs:
        students = students_map.get(counselor.id, [])
        counselors_overview.append({
            "counselor": counselor,
            "supervisor": counselor_supervisor_map.get(counselor.id),
            "students": students, "cards": _student_card_rows(students),
            "student_count": len(students),
        })

    published_versions = list(
        TestVersion.objects.filter(status=TestVersion.Status.PUBLISHED).select_related("test").order_by("test__title", "version")
    )
    org_assigned_version_ids = set(
        TestAssignment.objects.filter(test_version_id__in=[v.id for v in published_versions], organization=org)
        .values_list("test_version_id", flat=True)
        .distinct()
    )
    participant_counts = {
        row["assignment__test_version_id"]: row["participant_count"]
        for row in TestAttempt.objects.filter(
            assignment__test_version_id__in=org_assigned_version_ids,
            assignment__student__organization=org,
            submitted_at__isnull=False,
        )
        .values("assignment__test_version_id")
        .annotate(participant_count=Count("assignment__student_id", distinct=True))
    }
    exam_versions_overview = [
        {"version": version, "participant_count": participant_counts.get(version.id, 0)}
        for version in published_versions
        if version.id in org_assigned_version_ids
    ]

    return render(request, "webui/supervisor_manager.html", {
        "role_summary": role_summary,
        "counselors_overview": counselors_overview,
        "supervisors_overview": supervisors_overview,
        "exam_versions_overview": exam_versions_overview,
    })


@login_required
def supervisor_manager_users(request: HttpRequest):
    """Dedicated "حساب‌های کاربری" page for the Supervisor Manager: create
    accounts, search/list existing ones, log in as a user, or delete a
    user — split out from the main dashboard onto its own page."""
    _require_role(request, User.Role.SUPERVISOR_MANAGER)
    org = request.user.organization
    users = User.objects.filter(organization=org).order_by("role", "name", "email")

    student_counselor_map = {}
    for rel in CounselorStudentRelation.objects.filter(organization=org, status="ACTIVE", valid_to__isnull=True).select_related("counselor", "student__user"):
        student_counselor_map[rel.student.user_id] = rel.counselor.name or rel.counselor.email

    return render(request, "webui/supervisor_manager_users.html", {
        "users": users,
        "creatable_roles": ADMIN_CREATABLE_ROLES,
        "student_counselor_map": student_counselor_map,
        "role_summary": _supervisor_manager_role_summary(org),
    })


@require_POST
@login_required
def supervisor_manager_user_create(request: HttpRequest):
    """Create a counselor, supervisor, or student account from the Supervisor
    Manager panel (mirrors admin_user_create, scoped to the caller's org)."""
    _require_role(request, User.Role.SUPERVISOR_MANAGER)
    role = request.POST.get("role", "").strip()
    name = request.POST.get("name", "").strip()
    raw_identifier = request.POST.get("email", "").strip().lower()
    password = request.POST.get("password", "")
    valid_roles = {code for code, _ in ADMIN_CREATABLE_ROLES}
    if role not in valid_roles:
        messages.error(request, "نقش انتخاب‌شده مجاز نیست.")
        return redirect("supervisor_manager_users")
    if role == User.Role.STUDENT:
        email = _normalize_student_phone(raw_identifier)
        if not PHONE_RE.match(email):
            messages.error(request, "شماره موبایل نامعتبر است؛ به‌صورت ۰۹xxxxxxxxx وارد کنید.")
            return redirect("supervisor_manager_users")
        if not _validate_simple_password(password):
            messages.error(request, "رمز عبور باید حداقل ۴ کاراکتر باشد.")
            return redirect("supervisor_manager_users")
    else:
        email = raw_identifier
        try:
            validate_password(password)
        except ValidationError:
            messages.error(request, "اطلاعات حساب کامل نیست یا رمز عبور ایمن نیست.")
            return redirect("supervisor_manager_users")
    if not name or not email or User.objects.filter(email=email).exists():
        messages.error(request, "اطلاعات حساب کامل نیست یا این حساب قابل ایجاد نیست.")
        return redirect("supervisor_manager_users")
    try:
        with transaction.atomic():
            user = User.objects.create_user(email=email, password=password, name=name, role=role, organization=request.user.organization)
            user.plain_password = password
            user.save(update_fields=["plain_password"])
            if role == User.Role.STUDENT:
                StudentProfile.objects.create(user=user, organization=request.user.organization, student_code=f"STU-{user.id:05d}", created_by=request.user)
            elif role == User.Role.COUNSELOR:
                relation = SupervisorCounselorRelation(organization=request.user.organization, supervisor=request.user, counselor=user, created_by=request.user)
                relation.full_clean()
                relation.save()
    except IntegrityError:
        messages.error(request, "ایجاد حساب انجام نشد. اطلاعات را بررسی کنید.")
        return redirect("supervisor_manager_users")
    audit(request, "user.create", "User", user, metadata={"role": role})
    messages.success(request, f"حساب «{user.name}» با نقش {user.get_role_display()} ایجاد شد.")
    return redirect("supervisor_manager_users")


@require_POST
@login_required
def supervisor_manager_user_delete(request: HttpRequest, user_id: int):
    """Permanently delete a user account from the Supervisor Manager panel."""
    _require_role(request, User.Role.SUPERVISOR_MANAGER)
    target = get_object_or_404(User, pk=user_id)
    try:
        snapshot = delete_user_account(actor=request.user, target=target)
    except PermissionDenied:
        security_event(request, "USER_DELETE_DENIED", target)
        raise
    except (ValidationError, IntegrityError) as exc:
        messages.error(request, getattr(exc, "message", None) or "حذف این حساب کاربری امکان‌پذیر نیست.")
        return redirect("supervisor_manager_users")
    audit(request, "user.delete", "User", metadata={"role": snapshot["role"]})
    messages.success(request, f"حساب کاربری «{snapshot['name'] or snapshot['email']}» به‌طور کامل حذف شد.")
    return redirect("supervisor_manager_users")


@require_POST
@login_required
def supervisor_manager_user_set_name(request: HttpRequest, user_id: int):
    """Allow supervisor manager to change a user's display name."""
    _require_role(request, User.Role.SUPERVISOR_MANAGER)
    target = get_object_or_404(User, pk=user_id, organization=request.user.organization)
    new_name = request.POST.get("new_name", "").strip()
    if not new_name:
        messages.error(request, "نام نمی‌تواند خالی باشد.")
        return redirect("supervisor_manager_users")
    old_name = target.name
    target.name = new_name
    target.save(update_fields=["name"])
    audit(request, "user.name_changed", "User", target, metadata={"old": old_name, "new": new_name})
    messages.success(request, f"نام «{old_name or target.email}» به «{new_name}» تغییر یافت.")
    return redirect("supervisor_manager_users")


@login_required
def supervisor_manager_login_as_user(request: HttpRequest, user_id: int):
    """Supervisor-manager impersonation: log in directly as another user's
    own panel, preserving the supervisor's session so they can return."""
    _require_role(request, User.Role.SUPERVISOR_MANAGER)
    target = get_object_or_404(User, pk=user_id, organization=request.user.organization)
    if target.pk == request.user.pk:
        messages.error(request, "نمی‌توانید به‌عنوان خودتان وارد شوید.")
        return redirect("supervisor_manager_users")
    real_manager_id = request.user.pk
    from django.contrib.auth import login as auth_login
    # See the note in admin_login_as_user: the project only registers
    # EmailBackend in AUTHENTICATION_BACKENDS, so the backend string stored
    # on the session must match that, not Django's default ModelBackend, or
    # the very next request will be treated as anonymous and bounce to login.
    target.backend = "platform_core.backends.EmailBackend"
    auth_login(request, target)
    # See the note in admin_login_as_user: session values must be set after
    # login(), since login() flushes the session when the user changes.
    request.session["impersonating_as"] = target.pk
    request.session["real_admin_id"] = real_manager_id
    audit(request, "supervisor.impersonate_start", "User", target, metadata={"manager_id": real_manager_id})
    messages.info(request, f"در حال مشاهده پنل کاربر «{target.name}» هستید.")
    role_map = {
        User.Role.STUDENT: "student_dashboard",
        User.Role.COUNSELOR: "counselor_home",
        User.Role.SUPERVISOR: "supervisor_dashboard",
        User.Role.SUPERVISOR_MANAGER: "supervisor_manager",
    }
    dest = role_map.get(target.role, "home")
    return redirect(dest)


def _exam_results_rows(version: TestVersion, org, subscales, sort: str, direction: str, student_ids=None):
    """Shared row builder used by the results page and by the Excel/PDF
    export endpoints, so exports always match exactly what's on screen.

    Every row now always carries the total score *and* every subscale's
    score (there's no more "pick one parameter to see its score" step) so
    the table and the exports can show every column at once.

    ``student_ids``, when given, restricts the rows to that set of
    students (e.g. only the students of a supervisor's own counselors),
    on top of the usual org scoping.
    """
    attempts = (
        TestAttempt.objects.filter(
            assignment__test_version=version,
            assignment__student__organization=org,
            submitted_at__isnull=False, reopened_at__isnull=True,
        )
        .select_related("assignment__student__user", "score_result")
        .prefetch_related("score_result__subscale_results")
    )
    if student_ids is not None:
        attempts = attempts.filter(assignment__student_id__in=student_ids)

    attempts = list(attempts)
    student_ids_in_results = {attempt.assignment.student_id for attempt in attempts}
    counselor_by_student = {
        rel.student_id: rel.counselor
        for rel in CounselorStudentRelation.objects.filter(
            organization=org, student_id__in=student_ids_in_results,
            status="ACTIVE", valid_to__isnull=True,
        ).select_related("counselor")
    }
    rows = []
    for attempt in attempts:
        result = getattr(attempt, "score_result", None)
        if result is None:
            continue
        subscale_results = list(result.subscale_results.all())
        subscale_scores = {}
        for subscale in subscales:
            # Match primarily by code, but fall back to matching by name.
            # Subscale codes are assigned as "S1", "S2", ... based on
            # iteration order at two different points in time (when the
            # TestSubscale rows were built vs. when each attempt's
            # SubscaleResult rows were scored), so an assessment that was
            # edited/republished after attempts already existed can end up
            # with codes that no longer line up even though the subscale
            # itself (identified by its name) is unchanged. Matching by name
            # as a fallback is what keeps the score from wrongly showing as
            # missing ("—") in that case.
            match = next(
                (sr for sr in subscale_results if sr.code == subscale.code or sr.name == subscale.name),
                None,
            )
            subscale_scores[subscale.code] = {
                "score": match.score if match else None,
                # The code to submit back for editing must be the actual
                # SubscaleResult's code (what supervisor_override_score
                # looks up by), not necessarily the current TestSubscale
                # code, in case the two have drifted as described above.
                "edit_code": match.code if match else subscale.code,
            }
        student = attempt.assignment.student
        student_user = student.user
        counselor = counselor_by_student.get(student.id)
        rows.append({
            "attempt": attempt,
            "student_name": student_user.name or student_user.email,
            "student_phone": student_user.email,
            "counselor_name": counselor.name if counselor else "—",
            "submitted_at": attempt.submitted_at,
            "score": result.total_score,
            "subscale_scores": subscale_scores,
        })

    # Deduplicate: keep only the most recent attempt per student
    seen_students: dict = {}
    for row in rows:
        sid = row["attempt"].assignment.student_id
        if sid not in seen_students or row["submitted_at"] > seen_students[sid]["submitted_at"]:
            seen_students[sid] = row
    rows = list(seen_students.values())

    is_desc = direction != "asc"
    subscale_codes = {s.code for s in subscales}
    if sort == "score":
        rows.sort(key=lambda row: (row["score"] is None, row["score"]), reverse=is_desc)
    elif sort == "name":
        rows.sort(key=lambda row: row["student_name"] or "", reverse=is_desc)
    elif sort in subscale_codes:
        rows.sort(
            key=lambda row: (
                row["subscale_scores"].get(sort, {}).get("score") is None,
                row["subscale_scores"].get(sort, {}).get("score"),
            ),
            reverse=is_desc,
        )
    else:
        sort = "date"
        rows.sort(key=lambda row: row["submitted_at"], reverse=is_desc)
    return rows, sort, is_desc


def _exam_results_request_state(request: HttpRequest, version: TestVersion):
    """Parse the sort/dir query params shared by the results page and both
    export endpoints, and resolve this version's subscales."""
    subscales = list(version.subscales.order_by("name"))
    sort = request.GET.get("sort", "date")
    direction = request.GET.get("dir", "desc")
    return subscales, sort, direction


@login_required
def supervisor_exam_results(request: HttpRequest, version_id: int):
    """Read-only exam-bank results view for the Supervisor Manager: who took
    a given exam, their total score *and* every subscale score side by side
    next to their name, with sort, plus the ability to correct a score
    directly."""
    _require_role(request, User.Role.SUPERVISOR_MANAGER)
    version = get_object_or_404(TestVersion.objects.select_related("test"), pk=version_id)
    org = request.user.organization
    subscales, sort, direction = _exam_results_request_state(request, version)

    rows, sort, is_desc = _exam_results_rows(version, org, subscales, sort, direction)

    bounds = score_bounds(version.definition_json) or {}
    total_max = bounds.get("total")
    subscale_max_map = bounds.get("subscales", {})
    # Keyed by subscale code (matching row["subscale_scores"]) so the
    # template can look each one up with the same key.
    subscale_max_by_code = {s.code: subscale_max_map.get(s.name) for s in subscales}

    def _results_url(*, sort_key=None, dir_key=None):
        from urllib.parse import urlencode
        params = {}
        if sort_key:
            params["sort"] = sort_key
        if dir_key:
            params["dir"] = dir_key
        base = reverse("supervisor_exam_results", args=[version.id])
        query = urlencode(params)
        return f"{base}?{query}" if query else base

    resolved_dir = "asc" if not is_desc else "desc"

    # Sort links now cover the total score *and* every subscale, so clicking
    # a column header sorts by that column directly -- there's no separate
    # "select a parameter first" step anymore.
    sort_labels = [("date", "تاریخ ثبت"), ("name", "نام"), ("score", "نمره کل")]
    sort_labels += [(subscale.code, subscale.name) for subscale in subscales]
    sort_links = []
    for key, label in sort_labels:
        next_dir = "asc" if (sort == key and resolved_dir == "desc") else "desc"
        sort_links.append({
            "label": label,
            "key": key,
            "url": _results_url(sort_key=key, dir_key=next_dir),
            "active": sort == key,
            "dir": resolved_dir if sort == key else None,
        })
    # Split out the subscale-specific sort links (one per subscale column) so
    # the template can render them as the actual table headers.
    subscale_sort_links = {link["key"]: link for link in sort_links}

    # Students in this org who never submitted an attempt for this exact
    # version at all (independent of whether an attempt was later scored),
    # shown at the bottom of the page so the supervisor manager can see who
    # still hasn't taken it.
    submitted_student_ids = set(
        TestAttempt.objects.filter(
            assignment__test_version=version,
            assignment__student__organization=org,
            submitted_at__isnull=False,
        ).values_list("assignment__student_id", flat=True)
    )
    missing_students = list(
        StudentProfile.objects.filter(organization=org)
        .exclude(id__in=submitted_student_ids)
        .select_related("user")
        .order_by("user__name", "user__email")
    )

    # Students who already hold an active (unused) retake grant for this
    # exact version, so the "اعطای مجوز تلاش مجدد" action doesn't show up
    # twice for the same student/version.
    granted_student_ids = set(
        RetakeGrant.objects.filter(test_version=version, used_at__isnull=True).values_list("student_id", flat=True)
    )

    export_query = request.GET.urlencode()
    return render(request, "webui/supervisor_exam_results.html", {
        "version": version,
        "subscales": subscales,
        "rows": rows,
        "sort": sort,
        "dir": resolved_dir,
        "total_max": total_max,
        "subscale_max_by_code": subscale_max_by_code,
        "sort_links": sort_links,
        "subscale_sort_links": subscale_sort_links,
        "missing_students": missing_students,
        "export_query": export_query,
        "granted_student_ids": granted_student_ids,
    })


@login_required
def supervisor_exam_results_export_xlsx(request: HttpRequest, version_id: int):
    """Download the currently sorted results table (same rows the supervisor
    manager is looking at) as an Excel workbook.

    Column order: full name, phone number, counselor name, total
    score, then one column per subscale.
    """
    _require_role(request, User.Role.SUPERVISOR_MANAGER)
    version = get_object_or_404(TestVersion.objects.select_related("test"), pk=version_id)
    org = request.user.organization
    subscales, sort, direction = _exam_results_request_state(request, version)
    rows, sort, is_desc = _exam_results_rows(version, org, subscales, sort, direction)

    bounds = score_bounds(version.definition_json) or {}
    total_max = bounds.get("total")
    subscale_max_map = bounds.get("subscales", {})
    subscale_columns = [
        {"code": subscale.code, "label": subscale.name, "max": subscale_max_map.get(subscale.name)}
        for subscale in subscales
    ]

    buffer = build_exam_results_xlsx(
        exam_title=version.test.title,
        total_max=total_max,
        subscale_columns=subscale_columns,
        rows=rows,
    )
    audit(request, "exam_results.export_xlsx", "TestVersion", version)
    filename = f"exam-results-{version.test.code}-v{version.version}.xlsx"
    response = download_response(buffer, filename, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Cache-Control"] = "no-store, private"
    return response


@login_required
def supervisor_own_exam_results_export_xlsx(request: HttpRequest, version_id: int):
    """Download an exam's results as an Excel workbook, for the Supervisor
    ("مشاور ناظر") own dashboard.

    Unlike ``supervisor_exam_results_export_xlsx`` (the Supervisor
    Manager/"مدیر ناظر" export, which covers every counselor in the
    organization), this is scoped to only the students of the counselors
    under *this* supervisor -- never another supervisor's counselors.
    """
    _require_role(request, User.Role.SUPERVISOR)
    version = get_object_or_404(TestVersion.objects.select_related("test"), pk=version_id)
    org = request.user.organization
    own_student_ids = list(student_scope_for(request.user).values_list("id", flat=True))
    subscales, sort, direction = _exam_results_request_state(request, version)
    rows, sort, is_desc = _exam_results_rows(version, org, subscales, sort, direction, student_ids=own_student_ids)

    bounds = score_bounds(version.definition_json) or {}
    total_max = bounds.get("total")
    subscale_max_map = bounds.get("subscales", {})
    subscale_columns = [
        {"code": subscale.code, "label": subscale.name, "max": subscale_max_map.get(subscale.name)}
        for subscale in subscales
    ]

    buffer = build_exam_results_xlsx(
        exam_title=version.test.title,
        total_max=total_max,
        subscale_columns=subscale_columns,
        rows=rows,
    )
    audit(request, "exam_results.export_xlsx", "TestVersion", version)
    filename = f"exam-results-{version.test.code}-v{version.version}.xlsx"
    response = download_response(buffer, filename, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Cache-Control"] = "no-store, private"
    return response


def _exam_results_pdf_response(request: HttpRequest, version: TestVersion, rows, subscales):
    """ساخت پاسخ PDF از همان سطرهای خروجی اکسل (مشترک بین مدیر ناظر و مشاور ناظر)."""
    bounds = score_bounds(version.definition_json) or {}
    subscale_max_map = bounds.get("subscales", {})
    subscale_columns = [
        {"code": subscale.code, "label": subscale.name, "max": subscale_max_map.get(subscale.name)}
        for subscale in subscales
    ]
    try:
        buffer = build_exam_results_pdf(
            exam_title=version.test.title, total_max=bounds.get("total"), subscale_columns=subscale_columns, rows=rows,
        )
    except PdfUnavailable as exc:
        return HttpResponse(str(exc), status=503, content_type="text/plain; charset=utf-8")
    audit(request, "exam_results.export_pdf", "TestVersion", version)
    filename = f"exam-results-{version.test.code}-v{version.version}.pdf"
    response = download_response(buffer, filename, "application/pdf")
    response["Cache-Control"] = "no-store, private"
    return response


@login_required
def supervisor_exam_results_export_pdf(request: HttpRequest, version_id: int):
    """همان جدول نتایج مدیر ناظر (با همان مرتب‌سازی) به‌صورت PDF."""
    _require_role(request, User.Role.SUPERVISOR_MANAGER)
    version = get_object_or_404(TestVersion.objects.select_related("test"), pk=version_id)
    subscales, sort, direction = _exam_results_request_state(request, version)
    rows, sort, is_desc = _exam_results_rows(version, request.user.organization, subscales, sort, direction)
    return _exam_results_pdf_response(request, version, rows, subscales)


@login_required
def supervisor_own_exam_results_export_pdf(request: HttpRequest, version_id: int):
    """نتایج آزمون فقط برای دانش‌آموزانِ مشاوران زیرمجموعهٔ همین مشاور ناظر، به‌صورت PDF."""
    _require_role(request, User.Role.SUPERVISOR)
    version = get_object_or_404(TestVersion.objects.select_related("test"), pk=version_id)
    own_student_ids = list(student_scope_for(request.user).values_list("id", flat=True))
    subscales, sort, direction = _exam_results_request_state(request, version)
    rows, sort, is_desc = _exam_results_rows(
        version, request.user.organization, subscales, sort, direction, student_ids=own_student_ids)
    return _exam_results_pdf_response(request, version, rows, subscales)


@require_POST
@login_required
def supervisor_edit_score(request: HttpRequest, attempt_id: int):
    """Let a supervisor manager correct a student's recorded exam score,
    regardless of the attempt's review status."""
    _require_role(request, User.Role.SUPERVISOR_MANAGER)
    attempt = get_object_or_404(
        TestAttempt.objects.select_related("assignment__student", "assignment__test_version"),
        pk=attempt_id,
        assignment__student__organization=request.user.organization,
    )
    version_id = attempt.assignment.test_version_id
    parameter_code = request.POST.get("parameter", "").strip()
    redirect_url = reverse("supervisor_exam_results", args=[version_id])
    return_query = request.POST.get("return_query", "").strip()
    if return_query:
        redirect_url += f"?{return_query}"
    try:
        new_value = int(request.POST.get("value", "").strip())
    except (TypeError, ValueError):
        messages.error(request, "نمره واردشده معتبر نیست.")
        return redirect(redirect_url)
    try:
        supervisor_override_score(supervisor=request.user, attempt=attempt, parameter_code=parameter_code, new_value=new_value)
    except PermissionDenied:
        security_event(request, "SUPERVISOR_SCORE_EDIT_DENIED", attempt)
        raise
    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc))
        return redirect(redirect_url)
    messages.success(request, "نمره با موفقیت ویرایش شد.")
    return redirect(redirect_url)


@login_required
def assessment_library(request: HttpRequest):
    can_build = assessment_builder_access_for(request.user)
    if not (can_build or request.user.role in (User.Role.SUPERVISOR, User.Role.SUPERVISOR_MANAGER)) or request.user.is_disabled:
        security_event(request, "ROLE_ACCESS_DENIED")
        raise PermissionDenied("Access denied")
    full = assessment_full_access_for(request.user)
    # Participant count = distinct students with at least one submitted attempt
    # for this version's assignments (the project's existing "completed" signal).
    # Annotated once here to avoid an N+1 query per card in the template.
    versions = TestVersion.objects.select_related("test").annotate(
        participant_count=Count(
            "assignments__student",
            filter=Q(assignments__attempts__submitted_at__isnull=False),
            distinct=True,
        )
    ).order_by("test__title", "-created_at")
    if request.user.role == User.Role.COUNSELOR:
        # آزمون‌های منتشرشدهٔ همهٔ مشاورها در بانک مشترک دیده می‌شود؛ پیش‌نویس‌ها فقط برای سازنده‌اش.
        versions = versions.filter(Q(test__created_by=request.user) | Q(status=TestVersion.Status.PUBLISHED))
    versions = list(versions)
    for v in versions:
        v.can_edit = full or (can_build and v.test.created_by_id == request.user.id)
    return render(request, "webui/assessment_library.html", {"versions": versions, "can_create": can_build})


@login_required
def assessment_participants(request: HttpRequest, version_id: int):
    """Admin-only detail list of who has completed a given assessment version."""
    _require_role(request, User.Role.TECH_ADMIN)
    version = get_object_or_404(TestVersion.objects.select_related("test"), pk=version_id)
    student_ids = (
        TestAttempt.objects.filter(assignment__test_version=version, submitted_at__isnull=False)
        .values_list("assignment__student_id", flat=True)
        .distinct()
    )
    students = StudentProfile.objects.filter(id__in=student_ids).select_related("user").order_by("user__name")
    counselor_map = {}
    for rel in CounselorStudentRelation.objects.filter(
        student_id__in=student_ids, status="ACTIVE", valid_to__isnull=True
    ).select_related("counselor"):
        counselor_map[rel.student_id] = rel.counselor.name or rel.counselor.email
    participants = [{"student": profile, "counselor": counselor_map.get(profile.id)} for profile in students]
    return render(request, "webui/assessment_participants.html", {"version": version, "participants": participants})


@require_POST
@login_required
def admin_test_delete(request: HttpRequest, test_id: int):
    """Permanently delete an assessment and every version of it (technical administrator only)."""
    _require_role(request, User.Role.TECH_ADMIN)
    test = get_object_or_404(Test, pk=test_id)
    versions = list(test.versions.all())
    if any(version.has_historical_data for version in versions):
        messages.error(
            request,
            "این آزمون قابل حذف کامل نیست چون برای دانشجویان استفاده شده است؛ به‌جای حذف، نسخه‌های آن را بازنشسته کنید.",
        )
        return redirect("assessment_library")
    with transaction.atomic():
        for version in versions:
            TestSubscaleItem.objects.filter(subscale__test_version=version).delete()
            version.subscales.all().delete()
            version.scoring_rules.all().delete()
            version.interpretation_bands.all().delete()
            version.items.all().delete()
            TestOption.objects.filter(option_set__test_version=version).delete()
            version.option_sets.all().delete()
            version.approvals.all().delete()
            version.delete()
        audit(request, "assessment.test.delete", "Test", metadata={"code": test.code, "title": test.title, "version_count": len(versions)})
        test.delete()
    messages.success(request, f"آزمون «{test.title}» و همه نسخه‌های آن به‌طور کامل حذف شد.")
    return redirect("assessment_library")


ASSESSMENT_BUILDER_ROLES = (User.Role.TECH_ADMIN, User.Role.PSYCHOMETRIC_APPROVER)


OPTION_PRESETS = {
    "frequency5": ("لیکرت ۵ گزینه‌ای (هرگز تا همیشه)", ["هرگز", "به‌ندرت", "گاهی", "اغلب", "همیشه"], 1),
    "agree5": ("لیکرت ۵ گزینه‌ای (کاملاً مخالفم تا کاملاً موافقم)", ["کاملاً مخالفم", "مخالفم", "نظری ندارم", "موافقم", "کاملاً موافقم"], 1),
    "agree4": ("۴ گزینه‌ای (اصلاً تا خیلی زیاد)", ["اصلاً", "کم", "زیاد", "خیلی زیاد"], 1),
    "yesno": ("بله / خیر", ["خیر", "بله"], 0),
}
BULK_MAX_ITEMS = 200
_LEADING_NUMBER_RE = re.compile(r"^\s*[0-9۰-۹٠-٩]+\s*[\.\)\-–:]\s*")


def _require_assessment_builder(request):
    """مدیر فنی و تأییدکنندهٔ روان‌سنجی همیشه؛ مشاور/ناظر/مدیر ناظر فقط با «دسترسی ساخت آزمون»."""
    if not assessment_builder_access_for(request.user):
        security_event(request, "ROLE_ACCESS_DENIED")
        raise PermissionDenied("Access denied")


def _publish_version_directly(request, version: TestVersion) -> None:
    """انتشار مستقیم: هر کسی که اجازهٔ ساخت/ویرایش این آزمون را دارد، بدون نیاز به تأیید نفر دوم منتشر می‌کند.

    فقط یک بررسی حداقلی انجام می‌شود تا آزمونِ خالی منتشر نشود؛ سپس تأیید خودکار ثبت می‌شود."""
    if version.items.count() < 1:
        raise ValidationError("برای انتشار، حداقل یک سؤال اضافه کنید.")
    if sum(s.options.count() for s in version.option_sets.all()) < 2:
        raise ValidationError("برای انتشار، حداقل دو گزینهٔ پاسخ لازم است (مثلاً از «گزینه‌های آماده» استفاده کنید).")
    if not version.approvals.filter(
        decision="PUBLISHED",
        assessment_version_hash=version.definition_hash,
        scoring_rule_hash=version.scoring_hash,
    ).exists():
        TestApproval.objects.create(
            test_version=version,
            approver=request.user,
            approver_role=request.user.role,
            decision="PUBLISHED",
            description="انتشار مستقیم توسط سازندهٔ آزمون",
            source_reference=version.source_pages,
            assessment_version_hash=version.definition_hash,
            scoring_rule_hash=version.scoring_hash,
        )
    version.status = TestVersion.Status.PUBLISHED
    version._skip_approval_check = True
    version.save(update_fields=["status", "published_at", "updated_at"])


def _builder_context(version: TestVersion, *, bound: dict | None = None):
    bound = bound or {}
    definition = version.definition_json or {}
    # Publication is a status, not a database lock: every version is editable.
    editable = True
    option_set = version.option_sets.order_by("id").first()
    metadata_initial = {
        "title": version.test.title,
        "description": version.test.description,
        "version": version.version,
        "source_pages": version.source_pages,
        "instructions": version.instructions,
        "status": version.status,
        "student_can_view_result": version.test.student_can_view_result,
    }
    analysis_initial = {
        "total_mode": definition.get("totalMode", "sum"),
        "scoring_enabled": bool(definition.get("scoringEnabled", False)),
        "publication_eligible": bool(definition.get("publicationEligible", False)),
        "interpretation_text": version.interpretation_text,
    }
    return {
        "version": version,
        "editable": editable,
        "deletable": not version.has_historical_data,
        "test_fully_deletable": not any(v.has_historical_data for v in version.test.versions.all()),
        "test_version_count": version.test.versions.count(),
        "status_form": bound.get("status") or VersionStatusForm(initial={"status": version.status}),
        "metadata_form": bound.get("metadata") or AssessmentMetadataForm(initial=metadata_initial),
        "option_form": bound.get("option") or OptionForm(initial={"order": (option_set.options.count() + 1) if option_set else 1}),
        "item_form": bound.get("item") or ItemForm(initial={"number": version.items.count() + 1, "required": True}),
        "subscale_form": bound.get("subscale") or SubscaleForm(),
        "subscale_item_form": bound.get("subscale_item") or SubscaleItemForm(test_version=version),
        "rule_form": bound.get("rule") or ScoringRuleForm(),
        "band_form": bound.get("band") or InterpretationBandForm(),
        "analysis_form": bound.get("analysis") or AnalysisSettingsForm(initial=analysis_initial),
        "option_set": option_set,
        "options": option_set.options.order_by("order") if option_set else TestOption.objects.none(),
        "items": version.items.prefetch_related("subscale_links__subscale").order_by("number"),
        "subscales": version.subscales.prefetch_related("item_links__item").order_by("name"),
        "rules": version.scoring_rules.order_by("rule_id"),
        "bands": version.interpretation_bands.order_by("min_score"),
        "definition": definition,
        "option_presets": [(k, v[0]) for k, v in OPTION_PRESETS.items()],
    }


@require_http_methods(["GET", "POST"])
@login_required
def assessment_create(request: HttpRequest):
    _require_assessment_builder(request)
    form = NewAssessmentForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        if not data["code"]:  # کد خودکار: کاربر لازم نیست کد فنی بسازد
            import secrets
            data["code"] = next(c for c in (f"T{secrets.token_hex(3).upper()}" for _ in range(50)) if not Test.objects.filter(code=c).exists())
        if Test.objects.filter(code=data["code"]).exists():
            form.add_error("code", "آزمونی با این کد وجود دارد. برای تغییر آزمون منتشرشده باید نسخه جدید ساخته شود.")
        else:
            try:
                with transaction.atomic():
                    test = Test.objects.create(
                        code=data["code"],
                        title=data["title"].strip(),
                        description=data["description"].strip(),
                        student_can_view_result=bool(data.get("student_can_view_result")),
                        created_by=request.user,
                    )
                    empty_definition = {
                        "code": test.code,
                        "title": test.title,
                        "description": test.description,
                        "items": [],
                        "options": [],
                        "directItems": [],
                        "reverseItems": [],
                        "subscales": {},
                        "rules": [],
                        "interpretationBands": [],
                        "totalMode": "sum",
                        "scoringEnabled": False,
                        "publicationEligible": False,
                        "blockingAmbiguities": [],
                        "nonBlockingNotes": [],
                    }
                    version = TestVersion.objects.create(
                        test=test,
                        version=data["version"],
                        status=data["status"],
                        source_pages=data["source_pages"].strip(),
                        instructions=data["instructions"].strip(),
                        interpretation_text="",
                        definition_json=empty_definition,
                        definition_hash=canonical_hash(empty_definition),
                        scoring_hash=canonical_hash({}),
                        created_by=request.user,
                    )
                    option_set = TestOptionSet.objects.create(test_version=version, name="default", created_by=request.user)
                    # ساخت یک‌مرحله‌ای: گزینه‌های آماده + سؤال‌ها (+ انتشار) همان لحظه
                    preset = OPTION_PRESETS.get(data.get("preset") or "")
                    if preset:
                        _t, labels, first_score = preset
                        for n, label in enumerate(labels):
                            TestOption.objects.create(option_set=option_set, created_by=request.user, value=str(first_score + n), label=label, score=first_score + n, order=n + 1)
                    lines = [_LEADING_NUMBER_RE.sub("", ln).strip() for ln in (data.get("bulk_text") or "").splitlines()]
                    lines = [ln for ln in lines if ln]
                    if len(lines) > BULK_MAX_ITEMS:
                        raise ValidationError(f"در هر بار حداکثر {BULK_MAX_ITEMS} سؤال اضافه می‌شود.")
                    if any(len(ln) > 1000 for ln in lines):
                        raise ValidationError("متن هر سؤال حداکثر ۱۰۰۰ نویسه است.")
                    for n, text in enumerate(lines):
                        TestItem.objects.create(test_version=version, option_set=option_set, created_by=request.user, number=n + 1, text=text, required=True, is_reverse=False)
                    rebuild_test_version_definition(test_version=version, actor=request.user)
                    published = False
                    if request.POST.get("publish") == "1":
                        version.refresh_from_db()
                        _publish_version_directly(request, version)
                        published = True
            except (IntegrityError, ValidationError) as exc:
                form.add_error(None, "؛ ".join(exc.messages) if hasattr(exc, "messages") else str(exc))
            else:
                audit(request, "assessment.create", "TestVersion", version, metadata={"code": test.code, "status": version.status, "student_can_view_result": test.student_can_view_result, "published": published})
                if published:
                    messages.success(request, "آزمون ساخته و منتشر شد؛ حالا می‌توانید آن را برای دانش‌آموزان اختصاص دهید.")
                else:
                    messages.success(request, "آزمون ذخیره شد. هر وقت آماده بودید روی «انتشار» بزنید.")
                return redirect("assessment_builder", version_id=version.id)
    return render(request, "webui/assessment_create.html", {"form": form, "option_presets": [(k, v[0], "، ".join(v[1])) for k, v in OPTION_PRESETS.items()]})


def _band_overlaps(version: TestVersion, minimum: int, maximum: int | None, queryset=None) -> bool:
    new_max = float("inf") if maximum is None else maximum
    for band in (version.interpretation_bands.all() if queryset is None else queryset):
        old_max = float("inf") if band.max_score_exclusive is None else band.max_score_exclusive
        if minimum < old_max and band.min_score < new_max:
            return True
    return False


@require_http_methods(["GET", "POST"])
@login_required
def assessment_builder(request: HttpRequest, version_id: int):
    _require_assessment_builder(request)
    version = get_object_or_404(TestVersion.objects.select_related("test"), pk=version_id)
    if not assessment_full_access_for(request.user) and version.test.created_by_id != request.user.id:
        security_event(request, "IDOR_ASSESSMENT", version)  # کاربر دارای دسترسی تفویضی فقط آزمون‌های خودش را می‌بیند
        raise PermissionDenied("Access denied")
    bound: dict = {}
    if request.method == "POST":
        # Authorized assessment administrators may edit any lifecycle status,
        # including PUBLISHED and RETIRED. Role checks above remain the guard.
        action = request.POST.get("action", "")
        try:
            with transaction.atomic():
                if action == "update_metadata":
                    form = AssessmentMetadataForm(request.POST)
                    bound["metadata"] = form
                    if form.is_valid():
                        data = form.cleaned_data
                        if TestVersion.objects.filter(test=version.test, version=data["version"]).exclude(pk=version.pk).exists():
                            form.add_error("version", "این شماره نسخه قبلاً ثبت شده است.")
                        else:
                            version.test.title = data["title"].strip()
                            version.test.description = data["description"].strip()
                            version.test.student_can_view_result = bool(data.get("student_can_view_result"))
                            version.test.save(update_fields=["title", "description", "student_can_view_result", "updated_at"])
                            version.version = data["version"]
                            version.source_pages = data["source_pages"].strip()
                            version.instructions = data["instructions"].strip()
                            requested_status = data["status"]
                            version.status = version.status if requested_status == TestVersion.Status.PUBLISHED else requested_status
                            version.save(update_fields=["version", "source_pages", "instructions", "status", "updated_at"])
                            rebuild_test_version_definition(test_version=version, actor=request.user)
                            if requested_status == TestVersion.Status.PUBLISHED:
                                version.refresh_from_db()
                                _publish_version_directly(request, version)
                            audit(request, "assessment.metadata.update", "TestVersion", version, metadata={"status": version.status, "student_can_view_result": version.test.student_can_view_result})
                            messages.success(request, "مشخصات آزمون ذخیره شد.")
                            return redirect("assessment_builder", version_id=version.id)
                elif action == "apply_option_preset":
                    preset = OPTION_PRESETS.get(request.POST.get("preset", ""))
                    option_set = version.option_sets.order_by("id").first() or TestOptionSet.objects.create(test_version=version, name="default", created_by=request.user)
                    if preset is None:
                        raise ValidationError("گزینهٔ آماده معتبر نیست.")
                    if option_set.options.exists():
                        raise ValidationError("این آزمون از قبل گزینه دارد؛ ابتدا گزینه‌های فعلی را حذف کنید.")
                    _title, labels, first_score = preset
                    for n, label in enumerate(labels):
                        TestOption.objects.create(option_set=option_set, created_by=request.user, value=str(first_score + n), label=label, score=first_score + n, order=n + 1)
                    rebuild_test_version_definition(test_version=version, actor=request.user)
                    audit(request, "assessment.option.preset", "TestVersion", version, metadata={"preset": request.POST.get("preset"), "option_count": len(labels)})
                    messages.success(request, f"{len(labels)} گزینهٔ پاسخ اضافه شد. در صورت نیاز متن یا امتیاز هر گزینه را ویرایش کنید.")
                    return redirect("assessment_builder", version_id=version.id)
                elif action == "bulk_add_items":
                    lines = [_LEADING_NUMBER_RE.sub("", ln).strip() for ln in request.POST.get("bulk_text", "").splitlines()]
                    lines = [ln for ln in lines if ln]
                    if not lines:
                        raise ValidationError("حداقل یک سؤال بنویسید (هر سؤال در یک خط).")
                    if len(lines) > BULK_MAX_ITEMS:
                        raise ValidationError(f"در هر بار حداکثر {BULK_MAX_ITEMS} سؤال اضافه می‌شود.")
                    if any(len(ln) > 1000 for ln in lines):
                        raise ValidationError("متن هر سؤال حداکثر ۱۰۰۰ نویسه است.")
                    option_set = version.option_sets.order_by("id").first() or TestOptionSet.objects.create(test_version=version, name="default", created_by=request.user)
                    start = (version.items.aggregate(m=Max("number"))["m"] or 0) + 1
                    required = request.POST.get("bulk_required", "on") == "on"
                    for n, text in enumerate(lines):
                        TestItem.objects.create(test_version=version, option_set=option_set, created_by=request.user, number=start + n, text=text, required=required, is_reverse=False)
                    rebuild_test_version_definition(test_version=version, actor=request.user)
                    audit(request, "assessment.item.bulk_add", "TestVersion", version, metadata={"added": len(lines), "item_count": version.items.count()})
                    messages.success(request, f"{len(lines)} سؤال اضافه شد (شمارهٔ {start} تا {start + len(lines) - 1}). سؤال‌های معکوس را در جدول سؤال‌ها مشخص کنید.")
                    return redirect("assessment_builder", version_id=version.id)
                elif action == "add_option":
                    form = OptionForm(request.POST)
                    bound["option"] = form
                    if form.is_valid():
                        option_set = version.option_sets.order_by("id").first() or TestOptionSet.objects.create(test_version=version, name="default", created_by=request.user)
                        TestOption.objects.create(option_set=option_set, created_by=request.user, **form.cleaned_data)
                        rebuild_test_version_definition(test_version=version, actor=request.user)
                        audit(request, "assessment.option.add", "TestVersion", version, metadata={"option_count": option_set.options.count()})
                        messages.success(request, "گزینه پاسخ اضافه شد.")
                        return redirect("assessment_builder", version_id=version.id)
                elif action == "delete_option":
                    option = get_object_or_404(TestOption, pk=request.POST.get("object_id"), option_set__test_version=version)
                    option.delete()
                    rebuild_test_version_definition(test_version=version, actor=request.user)
                    audit(request, "assessment.option.delete", "TestVersion", version)
                    messages.success(request, "گزینه حذف شد.")
                    return redirect("assessment_builder", version_id=version.id)
                elif action == "add_item":
                    form = ItemForm(request.POST)
                    bound["item"] = form
                    if form.is_valid():
                        option_set = version.option_sets.order_by("id").first() or TestOptionSet.objects.create(test_version=version, name="default", created_by=request.user)
                        TestItem.objects.create(test_version=version, option_set=option_set, created_by=request.user, **form.cleaned_data)
                        rebuild_test_version_definition(test_version=version, actor=request.user)
                        audit(request, "assessment.item.add", "TestVersion", version, metadata={"item_count": version.items.count()})
                        messages.success(request, "سؤال اضافه شد.")
                        return redirect("assessment_builder", version_id=version.id)
                elif action == "delete_item":
                    item = get_object_or_404(TestItem, pk=request.POST.get("object_id"), test_version=version)
                    item.delete()
                    rebuild_test_version_definition(test_version=version, actor=request.user)
                    audit(request, "assessment.item.delete", "TestVersion", version, metadata={"item_count": version.items.count()})
                    messages.success(request, "سؤال حذف شد.")
                    return redirect("assessment_builder", version_id=version.id)
                elif action == "add_subscale":
                    form = SubscaleForm(request.POST)
                    bound["subscale"] = form
                    if form.is_valid():
                        TestSubscale.objects.create(test_version=version, created_by=request.user, **form.cleaned_data)
                        rebuild_test_version_definition(test_version=version, actor=request.user)
                        audit(request, "assessment.subscale.add", "TestVersion", version, metadata={"subscale_count": version.subscales.count()})
                        messages.success(request, "خرده‌مقیاس اضافه شد.")
                        return redirect("assessment_builder", version_id=version.id)
                elif action == "delete_subscale":
                    subscale = get_object_or_404(TestSubscale, pk=request.POST.get("object_id"), test_version=version)
                    subscale.delete()
                    rebuild_test_version_definition(test_version=version, actor=request.user)
                    audit(request, "assessment.subscale.delete", "TestVersion", version)
                    messages.success(request, "خرده‌مقیاس حذف شد.")
                    return redirect("assessment_builder", version_id=version.id)
                elif action == "link_subscale_item":
                    form = SubscaleItemForm(request.POST, test_version=version)
                    bound["subscale_item"] = form
                    if form.is_valid():
                        linked_count = 0
                        for item in form.cleaned_data["item"]:
                            _, created = TestSubscaleItem.objects.get_or_create(
                                subscale=form.cleaned_data["subscale"],
                                item=item,
                                defaults={"weight": 1, "created_by": request.user},
                            )
                            if created:
                                linked_count += 1
                        rebuild_test_version_definition(test_version=version, actor=request.user)
                        audit(request, "assessment.subscale_item.add", "TestVersion", version, metadata={"linked_count": linked_count})
                        if linked_count:
                            messages.success(request, f"{linked_count} سؤال به خرده‌مقیاس متصل شد.")
                        else:
                            messages.info(request, "سؤال‌های انتخاب‌شده قبلاً به این خرده‌مقیاس متصل بودند.")
                        return redirect("assessment_builder", version_id=version.id)
                elif action == "unlink_subscale_item":
                    link = get_object_or_404(TestSubscaleItem, pk=request.POST.get("object_id"), subscale__test_version=version)
                    link.delete()
                    rebuild_test_version_definition(test_version=version, actor=request.user)
                    audit(request, "assessment.subscale_item.delete", "TestVersion", version)
                    messages.success(request, "اتصال سؤال حذف شد.")
                    return redirect("assessment_builder", version_id=version.id)
                elif action == "add_rule":
                    form = ScoringRuleForm(request.POST)
                    bound["rule"] = form
                    if form.is_valid():
                        data = form.cleaned_data
                        ScoringRule.objects.create(
                            test_version=version,
                            rule_id=data["rule_id"],
                            rule_type="SOURCE_RULE",
                            config={"text": data["text"].strip()},
                            source_page=data["source_page"].strip(),
                            created_by=request.user,
                        )
                        rebuild_test_version_definition(test_version=version, actor=request.user)
                        audit(request, "assessment.rule.add", "TestVersion", version, metadata={"rule_count": version.scoring_rules.count()})
                        messages.success(request, "قانون تحلیل اضافه شد.")
                        return redirect("assessment_builder", version_id=version.id)
                elif action == "delete_rule":
                    rule = get_object_or_404(ScoringRule, pk=request.POST.get("object_id"), test_version=version)
                    rule.delete()
                    rebuild_test_version_definition(test_version=version, actor=request.user)
                    audit(request, "assessment.rule.delete", "TestVersion", version)
                    messages.success(request, "قانون تحلیل حذف شد.")
                    return redirect("assessment_builder", version_id=version.id)
                elif action == "add_band":
                    form = InterpretationBandForm(request.POST)
                    bound["band"] = form
                    if form.is_valid():
                        data = form.cleaned_data
                        if _band_overlaps(version, data["min_score"], data["max_score_exclusive"]):
                            form.add_error(None, "این بازه با یکی از بازه‌های قبلی هم‌پوشانی دارد.")
                        else:
                            InterpretationBand.objects.create(test_version=version, created_by=request.user, **data)
                            rebuild_test_version_definition(test_version=version, actor=request.user)
                            audit(request, "assessment.band.add", "TestVersion", version, metadata={"band_count": version.interpretation_bands.count()})
                            messages.success(request, "بازه تفسیر اضافه شد.")
                            return redirect("assessment_builder", version_id=version.id)
                elif action == "delete_band":
                    band = get_object_or_404(InterpretationBand, pk=request.POST.get("object_id"), test_version=version)
                    band.delete()
                    rebuild_test_version_definition(test_version=version, actor=request.user)
                    audit(request, "assessment.band.delete", "TestVersion", version)
                    messages.success(request, "بازه تفسیر حذف شد.")
                    return redirect("assessment_builder", version_id=version.id)
                elif action == "update_analysis":
                    form = AnalysisSettingsForm(request.POST)
                    bound["analysis"] = form
                    if form.is_valid():
                        rebuild_test_version_definition(test_version=version, actor=request.user, analysis_settings=form.cleaned_data)
                        audit(request, "assessment.analysis.update", "TestVersion", version, metadata={"scoring_enabled": form.cleaned_data["scoring_enabled"], "publication_eligible": form.cleaned_data["publication_eligible"]})
                        messages.success(request, "تنظیمات تحلیل و هش‌های نسخه ذخیره شد.")
                        return redirect("assessment_builder", version_id=version.id)
                elif action == "update_option":
                    option = get_object_or_404(TestOption, pk=request.POST.get("object_id"), option_set__test_version=version)
                    form = OptionForm(request.POST)
                    bound["option"] = form
                    if form.is_valid():
                        for field, value in form.cleaned_data.items():
                            setattr(option, field, value)
                        option.save()
                        rebuild_test_version_definition(test_version=version, actor=request.user)
                        audit(request, "assessment.option.update", "TestVersion", version)
                        messages.success(request, "گزینه پاسخ ویرایش شد.")
                        return redirect("assessment_builder", version_id=version.id)
                elif action == "update_item":
                    item = get_object_or_404(TestItem, pk=request.POST.get("object_id"), test_version=version)
                    form = ItemForm(request.POST)
                    bound["item"] = form
                    if form.is_valid():
                        for field, value in form.cleaned_data.items():
                            setattr(item, field, value)
                        item.save()
                        rebuild_test_version_definition(test_version=version, actor=request.user)
                        audit(request, "assessment.item.update", "TestVersion", version, metadata={"number": item.number})
                        messages.success(request, "سؤال ویرایش شد.")
                        return redirect("assessment_builder", version_id=version.id)
                elif action == "update_subscale":
                    subscale = get_object_or_404(TestSubscale, pk=request.POST.get("object_id"), test_version=version)
                    form = SubscaleForm(request.POST)
                    bound["subscale"] = form
                    if form.is_valid():
                        subscale.name = form.cleaned_data["name"]
                        subscale.code = form.cleaned_data["code"]
                        subscale.save()
                        rebuild_test_version_definition(test_version=version, actor=request.user)
                        audit(request, "assessment.subscale.update", "TestVersion", version)
                        messages.success(request, "خرده‌مقیاس ویرایش شد.")
                        return redirect("assessment_builder", version_id=version.id)
                elif action == "update_subscale_item_weight":
                    link = get_object_or_404(TestSubscaleItem, pk=request.POST.get("object_id"), subscale__test_version=version)
                    form = SubscaleItemWeightForm(request.POST)
                    bound["subscale_item_weight"] = form
                    if form.is_valid():
                        link.weight = form.cleaned_data["weight"]
                        link.reverse_override = form.cleaned_data["reverse_mode"]
                        link.save()
                        rebuild_test_version_definition(test_version=version, actor=request.user)
                        audit(request, "assessment.subscale_item.update", "TestVersion", version, metadata={"reverse_override": link.reverse_override})
                        messages.success(request, "تنظیمات سؤال در خرده‌مقیاس ذخیره شد.")
                        return redirect("assessment_builder", version_id=version.id)
                elif action == "update_rule":
                    rule = get_object_or_404(ScoringRule, pk=request.POST.get("object_id"), test_version=version)
                    form = ScoringRuleForm(request.POST)
                    bound["rule"] = form
                    if form.is_valid():
                        data = form.cleaned_data
                        rule.rule_id = data["rule_id"]
                        rule.config = {"text": data["text"].strip()}
                        rule.source_page = data["source_page"].strip()
                        rule.save()
                        rebuild_test_version_definition(test_version=version, actor=request.user)
                        audit(request, "assessment.rule.update", "TestVersion", version)
                        messages.success(request, "قانون تحلیل ویرایش شد.")
                        return redirect("assessment_builder", version_id=version.id)
                elif action == "update_band":
                    band = get_object_or_404(InterpretationBand, pk=request.POST.get("object_id"), test_version=version)
                    form = InterpretationBandForm(request.POST)
                    bound["band"] = form
                    if form.is_valid():
                        data = form.cleaned_data
                        others = version.interpretation_bands.exclude(pk=band.pk)
                        if _band_overlaps(version, data["min_score"], data["max_score_exclusive"], queryset=others):
                            form.add_error(None, "این بازه با یکی از بازه‌های دیگر هم‌پوشانی دارد.")
                        else:
                            for field, value in data.items():
                                setattr(band, field, value)
                            band.save()
                            rebuild_test_version_definition(test_version=version, actor=request.user)
                            audit(request, "assessment.band.update", "TestVersion", version)
                            messages.success(request, "بازه تفسیر ویرایش شد.")
                            return redirect("assessment_builder", version_id=version.id)
                elif action == "update_status":
                    form = VersionStatusForm(request.POST)
                    bound["status"] = form
                    if form.is_valid():
                        new_status = form.cleaned_data["status"]
                        if new_status == TestVersion.Status.PUBLISHED:
                            _publish_version_directly(request, version)
                        else:
                            version.status = new_status
                            version.save(update_fields=["status", "published_at", "updated_at"])
                        rebuild_test_version_definition(test_version=version, actor=request.user)
                        audit(request, "assessment.status.update", "TestVersion", version, metadata={"status": version.status})
                        messages.success(request, "وضعیت آزمون به‌روزرسانی شد.")
                        return redirect("assessment_builder", version_id=version.id)
                elif action == "publish_now":
                    _publish_version_directly(request, version)
                    audit(request, "assessment.publish.direct", "TestVersion", version, metadata={"hash": version.definition_hash})
                    messages.success(request, "آزمون منتشر شد و هم‌اکنون برای اختصاص به دانش‌آموزان آماده است.")
                    return redirect("assessment_builder", version_id=version.id)
                elif action == "approve_version":
                    TestApproval.objects.create(
                        test_version=version,
                        approver=request.user,
                        approver_role=request.user.role,
                        decision="PUBLISHED",
                        description=request.POST.get("description", "").strip() or "تأیید روان‌سنجی نسخه جاری",
                        source_reference=version.source_pages,
                        assessment_version_hash=version.definition_hash,
                        scoring_rule_hash=version.scoring_hash,
                    )
                    audit(request, "assessment.approval.add", "TestVersion", version, metadata={"hash": version.definition_hash})
                    messages.success(request, "تأیید روان‌سنجی برای وضعیت فعلی تعریف ثبت شد.")
                    return redirect("assessment_builder", version_id=version.id)
                elif action == "delete_version":
                    if version.has_historical_data:
                        raise ValidationError(
                            "این آزمون قابل حذف کامل نیست چون برای دانشجویان استفاده شده است؛ به‌جای حذف، آن را بازنشسته کنید."
                        )
                    audit(request, "assessment.version.delete", "TestVersion", version, metadata={"code": version.test.code, "version": version.version})
                    # Delete normalized children in dependency order: TestItem
                    # protects its option set, so a plain cascade would raise.
                    TestSubscaleItem.objects.filter(subscale__test_version=version).delete()
                    version.subscales.all().delete()
                    version.scoring_rules.all().delete()
                    version.interpretation_bands.all().delete()
                    version.items.all().delete()
                    TestOption.objects.filter(option_set__test_version=version).delete()
                    version.option_sets.all().delete()
                    version.approvals.all().delete()
                    version.delete()
                    messages.success(request, "نسخه آزمون حذف شد.")
                    return redirect("assessment_library")
                else:
                    raise ValidationError("عملیات ناشناخته است.")
        except IntegrityError:
            messages.error(request, "این مقدار تکراری است یا با ساختار آزمون تعارض دارد.")
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc))
    version.refresh_from_db()
    return render(request, "webui/assessment_builder.html", _builder_context(version, bound=bound))


@login_required
def student_folder(request: HttpRequest, student_id: int):
    """The student's file: profile, progress report and study plan.
    The exams live on their own page (student_exams), linked from here."""
    _require_role(request, User.Role.COUNSELOR, User.Role.SUPERVISOR, User.Role.TECH_ADMIN)
    scoped = student_scope_for(request.user)
    try:
        student = scoped.select_related("user").get(pk=student_id)
    except StudentProfile.DoesNotExist:
        security_event(request, "IDOR_STUDENT")
        raise PermissionDenied("Access denied")
    relation = student.counselor_relations.filter(status="ACTIVE", valid_to__isnull=True).select_related("counselor").first()
    plan_off = request.user.role == User.Role.COUNSELOR and plan_disabled_for(request.user)
    if plan_off:
        return render(request, "webui/student_folder.html", {
            "student": student, "relation": relation, "can_edit": True, "plan_off": True,
            "form": None, "upcoming": [], "past": [], "trend": None,
            "back_href": "/counselor" if request.user.role == User.Role.COUNSELOR else "/supervisor",
            "progress": plan_progress([], _plan_local_today()),
        })
    plan_items = list(_plan_items_with_feedback(student))
    upcoming, past = _plan_sections(plan_items)
    y, m, d = gregorian_to_jalali(*_plan_local_today().timetuple()[:3])
    can_edit = request.user.role == User.Role.COUNSELOR
    wk = _plan_week(
        request, plan_items, f"/students/{student.id}", lambda i: f"/students/{student.id}/plan/{i.id}",
        (lambda i: f"/students/{student.id}/plan/{i.id}/delete") if can_edit else None, "#ws-plan",
    )
    return render(request, "webui/student_folder.html", {
        "wk": wk, "student": student, "relation": relation,
        "can_edit": can_edit,
        "upcoming": upcoming, "past": past, "progress": plan_progress(plan_items, _plan_local_today()),
        "trend": _plan_trend(plan_items), "report_data": _plan_report_data(student, plan_items), "back_href": "/counselor" if request.user.role == User.Role.COUNSELOR else "/supervisor",
        **_plan_form_context(), "form": request.session.pop("plan_form", None),
    })


@login_required
def student_exams(request: HttpRequest, student_id: int):
    """The student's exams page (assign / withdraw / retake / results),
    opened from the button on the student's plan page."""
    _require_role(request, User.Role.COUNSELOR, User.Role.SUPERVISOR, User.Role.TECH_ADMIN)
    scoped = student_scope_for(request.user)
    try:
        student = scoped.select_related("user").get(pk=student_id)
    except StudentProfile.DoesNotExist:
        security_event(request, "IDOR_STUDENT")
        raise PermissionDenied("Access denied")
    attempts_qs = TestAttempt.objects.select_related("score_result", "counselor_review").order_by("started_at")
    assignments = (
        student.assignments.exclude(status__in=[TestAssignment.Status.CANCELLED, TestAssignment.Status.ARCHIVED])
        .select_related("test_version__test")
        .prefetch_related(Prefetch("attempts", queryset=attempts_qs))
        .order_by("-assigned_at")
    )
    ready_versions = TestVersion.objects.filter(status=TestVersion.Status.PUBLISHED).select_related("test") if request.user.role == User.Role.COUNSELOR else TestVersion.objects.none()
    # Test versions this student already holds an active (unused) retake
    # grant for, so the "اعطای مجوز تلاش مجدد" action only shows up where a
    # new grant would actually make sense.
    granted_versions = set(
        RetakeGrant.objects.filter(student=student, used_at__isnull=True).values_list("test_version_id", flat=True)
    )
    return render(request, "webui/student_exams.html", {
        "student": student, "assignments": assignments,
        "ready_versions": ready_versions, "granted_versions": granted_versions,
    })


@require_POST
@login_required
def assign_assessment(request: HttpRequest, student_id: int):
    _require_role(request, User.Role.COUNSELOR)
    student = get_object_or_404(student_scope_for(request.user), pk=student_id)
    version = get_object_or_404(TestVersion, pk=request.POST.get("assessment_id"), status=TestVersion.Status.PUBLISHED)
    try:
        assign_test(actor=request.user, student=student, test_version=version)
    except PermissionDenied:
        security_event(request, "ASSIGN_DENIED", student)
        raise
    except ValidationError:
        messages.error(request, "این آزمون هم‌اکنون برای این دانش‌آموز ثبت شده و در انتظار پاسخ یا شروع‌شده است.")
        return redirect(_exams_url(student))
    messages.success(request, "آزمون با موفقیت برای دانش‌آموز اختصاص یافت.")
    return redirect(_exams_url(student))


@require_POST
@login_required
def bulk_assign_assessment(request: HttpRequest):
    """Assign a published assessment to many students at once.

    scope=mine -> counselor, all of their own students.
    scope=all  -> technical admin only, every student in the organization.
    """
    scope = request.POST.get("scope", "")
    if scope == "all":
        _require_role(request, User.Role.TECH_ADMIN)
        back = "assessment_library"
    else:
        scope = "mine"
        _require_role(request, User.Role.COUNSELOR)
        back = "counselor_home"
    version = get_object_or_404(TestVersion, pk=request.POST.get("assessment_id"), status=TestVersion.Status.PUBLISHED)
    try:
        res = bulk_assign_test(actor=request.user, test_version=version, scope=scope)
    except PermissionDenied:
        security_event(request, "BULK_ASSIGN_DENIED", version)
        raise
    except ValidationError:
        messages.error(request, "فقط آزمون منتشرشده قابل اختصاص است.")
        return redirect(back)
    if res["total"] == 0:
        messages.error(request, "دانش‌آموزی برای اختصاص آزمون یافت نشد.")
        return redirect(back)
    parts = [f"آزمون «{version.test.title}» برای {res['assigned']} دانش‌آموز اختصاص یافت."]
    if res["skipped_existing"]:
        parts.append(f"{res['skipped_existing']} نفر قبلاً این آزمون را در انتظار پاسخ داشتند.")
    if res["skipped_no_counselor"]:
        parts.append(f"{res['skipped_no_counselor']} نفر مشاور فعال نداشتند و رد شدند.")
    messages.success(request, " ".join(parts))
    return redirect(back)


@require_POST
@login_required
def cancel_assessment(request: HttpRequest, student_id: int, assignment_id: int):
    """Allow the assigning counselor to withdraw (پس گرفتن) an unstarted assignment."""
    _require_role(request, User.Role.COUNSELOR)
    student = get_object_or_404(student_scope_for(request.user), pk=student_id)
    assignment = get_object_or_404(TestAssignment, pk=assignment_id, student=student)
    try:
        cancel_assignment(actor=request.user, assignment=assignment, reason=request.POST.get("reason", "لغو توسط مشاور"))
    except PermissionDenied:
        security_event(request, "CANCEL_ASSIGNMENT_DENIED", assignment)
        raise
    except ValidationError:
        messages.error(request, "این آزمون شروع یا تکمیل شده و دیگر قابل پس‌گرفتن نیست.")
        return redirect(_exams_url(student))
    messages.success(request, "اختصاص این آزمون با موفقیت پس گرفته شد.")
    return redirect(_exams_url(student))


@require_POST
@login_required
def grant_retake_view(request: HttpRequest, student_id: int, assignment_id: int):
    """Authorize one extra attempt for a student's already-submitted
    assessment. Shared by the Admin/Counselor student-folder page and the
    Supervisor Manager exam-results page -- both just redirect back to
    wherever the request came from."""
    _require_role(request, User.Role.TECH_ADMIN, User.Role.COUNSELOR, User.Role.SUPERVISOR_MANAGER)
    student = get_object_or_404(student_scope_for(request.user).select_related("user"), pk=student_id)
    assignment = get_object_or_404(TestAssignment, pk=assignment_id, student=student)
    referer = request.META.get("HTTP_REFERER") or reverse("student_exams", args=[student.id])
    try:
        grant_retake(actor=request.user, student=student, test_version=assignment.test_version, reason=request.POST.get("reason", ""))
    except PermissionDenied:
        security_event(request, "RETAKE_GRANT_DENIED", assignment)
        raise
    except ValidationError as exc:
        messages.error(request, getattr(exc, "message", None) or "صدور مجوز تلاش مجدد ممکن نشد.")
        return redirect(referer)
    messages.success(request, f"مجوز تلاش مجدد برای «{student.user.name or student.user.email}» صادر شد.")
    return redirect(referer)


# --------------------------------------------------------------------------
# Study plan (برنامه مطالعاتی): counselor writes it, the student ticks items
# off and writes a short report.
# --------------------------------------------------------------------------
PLAN_DURATION_CHOICES = [(minutes, StudyPlanItem(duration_minutes=minutes).duration_label) for minutes in range(30, 12 * 60 + 1, 30)]
PLAN_DURATION_VALUES = {minutes for minutes, _ in PLAN_DURATION_CHOICES}
PLAN_MAX_COUNT = 10000
# «چند ساعت خواندی؟» dropdown: every 15 min up to 6 h, then every 30 min up to 12 h
PLAN_HOURS_CHOICES = [
    (f"{m / 60:.2f}".rstrip("0").rstrip("."), minutes_label(m))
    for m in list(range(15, 6 * 60, 15)) + list(range(6 * 60, 12 * 60 + 1, 30))
]


def _plan_local_today():
    return timezone.localdate()


def _parse_plan_int(raw, label, errors):
    raw = (raw or "").strip().translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
    if raw == "":
        return None
    if not raw.isdigit() or int(raw) > PLAN_MAX_COUNT:
        errors.append(f"{label} باید یک عدد صحیح بین ۰ تا {PLAN_MAX_COUNT} باشد.")
        return None
    return int(raw)


def _parse_plan_hours(raw, label, errors):
    """Hours as typed by the student («۱.۵» / «1/5» / «2») -> whole minutes."""
    raw = (raw or "").strip().translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
    raw = raw.replace("/", ".").replace("٫", ".").replace(",", ".").replace("،", ".")
    if raw == "":
        return None
    try:
        hours = float(raw)
    except ValueError:
        errors.append(f"{label} باید یک عدد باشد (نمونه: ۱.۵ یعنی یک ساعت و نیم).")
        return None
    if hours != hours or hours < 0 or hours > 24:
        errors.append(f"{label} باید بین ۰ تا ۲۴ ساعت باشد.")
        return None
    return int(round(hours * 60))


def _parse_plan_time(raw, label, errors):
    raw = (raw or "").strip().translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
    if raw == "":
        return None
    try:
        return _datetime.datetime.strptime(raw, "%H:%M").time()
    except ValueError:
        errors.append(f"{label} معتبر نیست (نمونه: 08:30).")
        return None


def _parse_plan_form(post):
    """Validate the counselor's plan form. Returns (cleaned dict, errors)."""
    errors = []
    plan_date = parse_jalali_date(post.get("plan_date", ""))
    if plan_date is None:
        errors.append("تاریخ برنامه معتبر نیست (نمونه: ۱۴۰۵/۰۷/۰۶).")
    try:
        duration = int(post.get("duration_minutes", ""))
    except ValueError:
        duration = None
    if duration not in PLAN_DURATION_VALUES:
        errors.append("مدت مطالعه را انتخاب کنید.")
    grade = post.get("grade", "").strip()
    if grade not in StudyPlanItem.GRADES:
        errors.append("پایه را انتخاب کنید.")
    subject = post.get("subject", "").strip()
    if subject not in StudyPlanItem.SUBJECTS and subject not in catalog_subjects(grade):
        errors.append("درس را انتخاب کنید.")
    elif subject == "سایر":
        subject = post.get("subject_other", "").strip()[:80]
        if not subject:
            errors.append("نام درس را وارد کنید.")
    time_from = _parse_plan_time(post.get("time_from"), "ساعت شروع", errors)
    time_to = _parse_plan_time(post.get("time_to"), "ساعت پایان", errors)
    if (time_from is None) != (time_to is None):
        errors.append("بازه ساعت اختیاری است، اما اگر وارد می‌کنید هر دو ساعت شروع و پایان لازم است.")
    elif time_from and time_to and time_to <= time_from:
        errors.append("ساعت پایان باید بعد از ساعت شروع باشد.")
    chapter = post.get("chapter", "").strip()
    topic = post.get("topic", "").strip()
    if len(chapter) > 200 or len(topic) > 300:
        errors.append("متن فصل یا مبحث بیش از حد طولانی است.")
    test_count = _parse_plan_int(post.get("test_count"), "تعداد تست", errors)
    question_count = _parse_plan_int(post.get("question_count"), "تعداد سؤال", errors)
    essay_count = _parse_plan_int(post.get("essay_count"), "تعداد سؤال تشریحی", errors)
    kind = post.get("kind", "study").strip()
    if kind not in dict(StudyPlanItem.KIND_CHOICES):
        kind = "study"
    note = (post.get("note") or "").strip()
    if len(note) > StudyPlanItem.NOTE_MAX_LENGTH:
        errors.append(f"توضیحات حداکثر {_to_persian_digits(str(StudyPlanItem.NOTE_MAX_LENGTH))} نویسه می‌تواند باشد.")
    return {
        "kind": kind, "note": note, "plan_date": plan_date, "duration_minutes": duration, "time_from": time_from, "time_to": time_to,
        "grade": grade, "subject": subject, "chapter": chapter, "topic": topic,
        "test_count": test_count, "question_count": question_count, "essay_count": essay_count,
    }, errors


def _jalali_month_length(jy: int, jm: int) -> int:
    if jm <= 6:
        return 31
    if jm <= 11:
        return 30
    return 30 if gregorian_to_jalali(*jalali_to_gregorian(jy, 12, 30)) == (jy, 12, 30) else 29


def _plan_calendar(request, items, base_url: str, item_url, anchor: str = ""):
    """Month grid (Jalali, week starts on Saturday) of study-plan items.
    ``item_url(item)`` gives the page opened by clicking an item; the month is
    picked with ?y=&m= (defaults to the current Jalali month)."""
    today = _plan_local_today()
    ty, tm, _td = gregorian_to_jalali(today.year, today.month, today.day)
    try:
        jy, jm = int(request.GET.get("y", ty)), int(request.GET.get("m", tm))
    except (TypeError, ValueError):
        jy, jm = ty, tm
    if not (1300 <= jy <= 1700 and 1 <= jm <= 12):
        jy, jm = ty, tm
    length = _jalali_month_length(jy, jm)
    first = _datetime.date(*jalali_to_gregorian(jy, jm, 1))
    offset = (first.weekday() + 2) % 7  # Saturday = 0 ... Friday = 6
    start = first - _datetime.timedelta(days=offset)
    total = -(-(offset + length) // 7) * 7
    by_date = {}
    subjects = StudyPlanItem.SUBJECTS
    for item in items:
        tone = subjects.index(item.subject) % 8 if item.subject in subjects else 7
        by_date.setdefault(item.plan_date, []).append({
            "id": item.id, "subject": item.subject, "done": item.is_done, "tone": tone,
            "url": item_url(item), "time": item.time_range_label, "duration": item.duration_label,
            # برچسب «نوع + درس» برای کارت‌های روزِ دانش‌آموز (_student_days.html)
            "title": f"{'کوییز' if item.is_night_quiz else ('تست' if item.test_count else 'مطالعه')} {item.subject}",
        })
    cells, agenda, legend = [], [], {}
    for i in range(total):
        day = start + _datetime.timedelta(days=i)
        _y, cm, cd = gregorian_to_jalali(day.year, day.month, day.day)
        in_month = (cm == jm)
        day_items = by_date.get(day, [])
        cells.append({
            "day": _to_persian_digits(str(cd)), "in_month": in_month, "is_today": day == today, "items": day_items, "key": day.isoformat(),
            # کارت‌های روزِ خانهٔ دانش‌آموز (چیدمان هفتگی): نام روز، تاریخ کوتاه و گذشته‌بودن
            "weekday": _PLAN_WEEKDAY_NAMES[(day.weekday() + 2) % 7],
            "label": f"{_to_persian_digits(str(cd))} {_PERSIAN_MONTHS[cm - 1]}",
            "is_past": day < today, "is_future": day > today,
        })
        if in_month and day_items:
            agenda.append({"label": to_jalali_day(day), "items": day_items, "is_today": day == today, "key": day.isoformat()})
            for it in day_items:
                legend.setdefault(it["subject"], it["tone"])
    py, pm = (jy, jm - 1) if jm > 1 else (jy - 1, 12)
    ny, nm = (jy, jm + 1) if jm < 12 else (jy + 1, 1)
    q = lambda y, m: f"{base_url}?y={y}&m={m}{anchor}"
    return {
        "title": f"{_PERSIAN_MONTHS[jm - 1]} {_to_persian_digits(str(jy))}",
        "weeks": [cells[i:i + 7] for i in range(0, total, 7)],
        "weekdays": [{"full": n, "short": n[0]} for n in ("شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه")],
        "agenda": agenda, "legend": [{"subject": k, "tone": v} for k, v in legend.items()],
        "prev_url": q(py, pm), "next_url": q(ny, nm), "today_url": f"{base_url}{anchor}",
        "is_current": (jy, jm) == (ty, tm), "empty": not agenda,
    }


_PLAN_WEEKDAY_NAMES = ("شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه")


def _plan_week_start(raw, today):
    """Saturday that opens the week containing ``raw`` (an ISO date, ?w=); the
    current week when ``raw`` is missing or invalid."""
    try:
        day = _datetime.date.fromisoformat(str(raw or "").strip())
    except ValueError:
        day = today
    if not (_datetime.date(1921, 1, 1) <= day <= _datetime.date(2321, 1, 1)):
        day = today
    return day - _datetime.timedelta(days=(day.weekday() + 2) % 7)  # Saturday = 0


def _plan_clock_label(minutes: int) -> str:
    hours, mins = divmod(int(minutes), 60)
    return _to_persian_digits(f"{hours}:{mins:02d}")


def _plan_week(request, items, base_url: str, item_url, delete_url=None, anchor: str = "", week_start=None):
    """One Saturday..Friday week of study-plan items, one row per day (the
    «جدولی» board the counselor plans on). ``?w=YYYY-MM-DD`` (any day of the
    week) picks the week; ``item_url(item)`` / ``delete_url(item)`` give the
    card link and the delete endpoint."""
    today = _plan_local_today()
    start = week_start or _plan_week_start(request.GET.get("w"), today)
    end = start + _datetime.timedelta(days=6)
    subjects = StudyPlanItem.SUBJECTS
    by_date = {}
    for item in items:
        if not (start <= item.plan_date <= end):
            continue
        by_date.setdefault(item.plan_date, []).append(item)
    days, week_minutes, week_done, week_total, legend = [], 0, 0, 0, {}
    for i in range(7):
        day = start + _datetime.timedelta(days=i)
        jy, jm, jd = gregorian_to_jalali(day.year, day.month, day.day)
        day_items = sorted(by_date.get(day, []), key=lambda it: (it.time_from or _datetime.time.min, it.id))
        cards, minutes, done = [], 0, 0
        for it in day_items:
            tone = subjects.index(it.subject) % 8 if it.subject in subjects else 7
            minutes += it.duration_minutes
            done += 1 if it.is_done else 0
            legend.setdefault(it.subject, tone)
            cards.append({
                "id": it.id, "subject": it.subject, "tone": tone, "done": it.is_done,
                "duration": it.duration_label, "time": it.time_range_label,
                "chapter": it.chapter, "topic": it.topic, "kind": it.study_type_label,
                "note": it.note, "is_quiz": it.is_night_quiz, "quiz_label": it.kind_label if it.is_night_quiz else "",
                "tests": _to_persian_digits(str(it.test_count)) if it.test_count else "",
                "essays": _to_persian_digits(str(it.essay_count)) if it.essay_count else "",
                "url": item_url(it), "delete_url": delete_url(it) if delete_url else "",
            })
        week_minutes += minutes
        week_done += done
        week_total += len(cards)
        days.append({
            "key": day.isoformat(), "name": _PLAN_WEEKDAY_NAMES[i],
            "date": f"{_to_persian_digits(str(jd))} {_PERSIAN_MONTHS[jm - 1]}",
            "jalali": f"{jy:04d}/{jm:02d}/{jd:02d}", "is_today": day == today, "is_past": day < today,
            "items": cards, "count": len(cards), "done": done,
            "count_label": _to_persian_digits(str(len(cards))), "done_label": _to_persian_digits(str(done)),
            "total_label": _plan_clock_label(minutes) if minutes else "",
        })
    sy, sm, sd = gregorian_to_jalali(start.year, start.month, start.day)
    ey, em, ed = gregorian_to_jalali(end.year, end.month, end.day)
    if (sy, sm) == (ey, em):
        title = f"{_to_persian_digits(str(sd))} تا {_to_persian_digits(str(ed))} {_PERSIAN_MONTHS[em - 1]} {_to_persian_digits(str(ey))}"
    else:
        title = (f"{_to_persian_digits(str(sd))} {_PERSIAN_MONTHS[sm - 1]} تا "
                 f"{_to_persian_digits(str(ed))} {_PERSIAN_MONTHS[em - 1]} {_to_persian_digits(str(ey))}")
    q = lambda d: f"{base_url}?w={d.isoformat()}{anchor}"
    this_week = _plan_week_start(None, today)
    return {
        "title": title, "start": start.isoformat(), "days": days,
        "prev_url": q(start - _datetime.timedelta(days=7)), "next_url": q(start + _datetime.timedelta(days=7)),
        "today_url": f"{base_url}{anchor}", "is_current": start == this_week,
        "total_label": _plan_clock_label(week_minutes), "done_label": _to_persian_digits(str(week_done)),
        "count_label": _to_persian_digits(str(week_total)),
        "legend": [{"subject": k, "tone": v} for k, v in legend.items()],
    }


def _plan_week_param(post) -> str:
    """The ``week`` the plan form/delete was sent from (validated ISO date, or ``""``)
    so the counselor lands back on the same week after saving."""
    raw = (post.get("week") or "").strip()
    try:
        return _datetime.date.fromisoformat(raw).isoformat()
    except ValueError:
        return ""


def _folder_plan_url(student, week: str = "") -> str:
    url = reverse("student_folder", args=[student.id])
    return f"{url}?w={week}#ws-plan" if week else f"{url}#ws-plan"



def _plan_sections(items):
    """Split into (upcoming incl. today, oldest first) and (past, newest first)."""
    today = _plan_local_today()
    items = list(items)
    upcoming = sorted((i for i in items if i.plan_date >= today), key=lambda i: (i.plan_date, i.time_from or _datetime.time.min, i.id))
    past = sorted((i for i in items if i.plan_date < today), key=lambda i: (i.plan_date, i.time_from or _datetime.time.min, i.id), reverse=True)
    return upcoming, past


def _plan_scoped_student(request, student_id):
    scoped = student_scope_for(request.user)
    try:
        return scoped.select_related("user").get(pk=student_id)
    except StudentProfile.DoesNotExist:
        security_event(request, "IDOR_STUDENT")
        raise PermissionDenied("Access denied")


@login_required
def student_plan(request: HttpRequest, student_id: int):
    """Read-only study-plan page for supervisors / admins. A counselor's plan
    tools live on the student's single workspace page instead."""
    _require_role(request, User.Role.COUNSELOR, User.Role.SUPERVISOR, User.Role.TECH_ADMIN)
    _require_plan_enabled(request)
    student = _plan_scoped_student(request, student_id)
    if request.user.role == User.Role.COUNSELOR:
        return redirect(_folder_url(student, "ws-plan"))
    items = list(_plan_items_with_feedback(student))
    upcoming, past = _plan_sections(items)
    cal = _plan_calendar(request, items, f"/students/{student.id}/plan", lambda i: f"/students/{student.id}/plan/{i.id}")
    return render(request, "webui/student_plan.html", {
        "cal": cal, "student": student, "upcoming": upcoming, "past": past,
        "progress": plan_progress(items, _plan_local_today()),
        "done_count": sum(1 for i in items if i.is_done), "total_count": len(items),
    })


@login_required
def student_plan_item_view(request: HttpRequest, student_id: int, item_id: int):
    """One plan item opened from the calendar (counselor / supervisor / admin):
    plan details, what the student reported, supervisor feedback."""
    _require_role(request, User.Role.COUNSELOR, User.Role.SUPERVISOR, User.Role.TECH_ADMIN)
    _require_plan_enabled(request)
    student = _plan_scoped_student(request, student_id)
    item = get_object_or_404(_plan_items_with_feedback(student), pk=item_id)
    y, m, _d = gregorian_to_jalali(item.plan_date.year, item.plan_date.month, item.plan_date.day)
    return render(request, "webui/staff_plan_item.html", {
        "student": student, "item": item, "items": [item], "can_edit": request.user.role == User.Role.COUNSELOR,
        "back_url": f"/students/{student.id}?y={y}&m={m}#ws-plan",
    })


@require_POST
@login_required
def student_plan_create(request: HttpRequest, student_id: int):
    _require_role(request, User.Role.COUNSELOR)
    _require_plan_enabled(request)
    student = _plan_scoped_student(request, student_id)
    data, errors = _parse_plan_form(request.POST)
    if errors:
        for error in errors:
            messages.error(request, error)
        # keep what the counselor typed so a single typo doesn't wipe the form
        request.session["plan_form"] = {k: request.POST.get(k, "") for k in (
            "kind", "plan_date", "duration_minutes", "time_from", "time_to", "grade", "field", "subject", "subject_other",
            "chapter", "topic", "note", "test_count", "question_count", "essay_count")}
        return redirect(_plan_back_url(student, request.POST))
    item = StudyPlanItem.objects.create(organization=student.organization, student=student, created_by=request.user, **data)
    audit(request, "study_plan.create", "StudyPlanItem", item)
    notify(organization=student.organization, recipient=student.user, kind="PLAN_ITEM_ADDED",
           title="برنامهٔ جدید برای شما ثبت شد", body=f"درس: {item.subject}")
    notify(organization=student.organization, recipient=active_supervisor(request.user), kind="PLAN_ITEM_ADDED_SUPERVISOR",
           title=f"{request.user.name} برنامهٔ جدیدی ثبت کرد",
           body=f"دانش‌آموز: {student.user.name} · درس: {item.subject}")
    messages.success(request, "برنامه برای دانش‌آموز ثبت شد.")
    return redirect(_plan_back_url(student, request.POST))


PLAN_TREND_WEEKS = 10


def _plan_trend(items, weeks: int = PLAN_TREND_WEEKS) -> dict:
    """The line chart in the student's header: what the student actually did in
    each of the last ``weeks`` weeks (study time and tests), newest on the left
    like the rest of the RTL page. Plain numbers for the SVG (no inline style)."""
    today = _plan_local_today()
    this_week = _stats_week_start(today)
    starts = [this_week - _datetime.timedelta(days=7 * (weeks - 1 - i)) for i in range(weeks)]
    minutes = {d: 0 for d in starts}
    tests = {d: 0 for d in starts}
    for it in items:
        key = _stats_week_start(it.plan_date)
        if key not in minutes:
            continue
        minutes[key] += done_minutes(it)
        if it.is_done:
            tests[key] += it.reported_test_count if it.reported_test_count is not None else (it.test_count or 0)
    width, left, right, top, bottom = 500, 22, 478, 26, 66
    step = (right - left) / (weeks - 1)

    def series(values, fmt):
        peak = max(values) or 1
        dots, pts = [], []
        for k, (d, v) in enumerate(zip(starts, values)):
            x = right - k * step
            y = bottom - (v / peak) * (bottom - top) if max(values) else bottom
            pts.append(f"{x:.1f},{y:.1f}")
            dots.append({"x": f"{x:.1f}", "y": f"{y:.1f}", "ty": f"{y - 7:.1f}", "label": fmt(v), "current": d == this_week})
        return {"points": " ".join(pts), "dots": dots, "total": fmt(sum(values))}

    labels = []
    for k, d in enumerate(starts):
        _y, jm, jd = gregorian_to_jalali(d.year, d.month, d.day)
        labels.append({"x": f"{right - k * step:.1f}", "text": _to_persian_digits(f"{jm}/{jd}"), "current": d == this_week})
    return {
        "study": series([minutes[d] for d in starts], lambda m: _plan_clock_label(m)),
        "tests": series([tests[d] for d in starts], lambda n: _to_persian_digits(str(n))),
        "labels": labels, "weeks": _to_persian_digits(str(weeks)),
    }


def _plan_report_data(student, items) -> dict:
    """Raw per-item numbers for the «گزارشات» window (it groups them by day /
    week / month in the browser): what the counselor planned and what the
    student actually did (reported study time and solved tests)."""
    rows = []
    for it in items:
        done_tests = (it.reported_test_count if it.reported_test_count is not None else (it.test_count or 0)) if it.is_done else 0
        rows.append({
            "d": it.plan_date.isoformat(), "s": it.subject, "k": it.kind,
            "pm": it.duration_minutes, "dm": done_minutes(it), "pt": it.test_count or 0, "dt": done_tests,
        })
    return {
        "items": rows, "today": _plan_local_today().isoformat(),
        "subjects": sorted({r["s"] for r in rows}),
    }


def _plan_form_context() -> dict:
    """What the add-plan dialog needs (shared by the student file and the day page)."""
    y, m, d = gregorian_to_jalali(*_plan_local_today().timetuple()[:3])
    return {
        "grades": StudyPlanItem.GRADES, "subjects": StudyPlanItem.SUBJECTS, "durations": PLAN_DURATION_CHOICES,
        "today_jalali": f"{y:04d}/{m:02d}/{d:02d}", "today_label": to_jalali_day(_plan_local_today()),
    }


def _plan_day_url(student, day: str) -> str:
    return f"/students/{student.id}/plan/day/{day}"


def _plan_back_url(student, post) -> str:
    """Where a plan form / copy / delete returns: the day page it was sent from
    (``day``), else the week board (``week``), else the student's file."""
    raw = (post.get("day") or "").strip()
    try:
        return _plan_day_url(student, _datetime.date.fromisoformat(raw).isoformat()) if raw else _folder_plan_url(student, _plan_week_param(post))
    except ValueError:
        return _folder_plan_url(student, _plan_week_param(post))


@login_required
def student_plan_day(request: HttpRequest, student_id: int, day: str):
    """One day of a student's plan, opened from the weekly board: every lesson
    part of that day in detail, with the counselor's add / copy / delete tools."""
    _require_role(request, User.Role.COUNSELOR, User.Role.SUPERVISOR, User.Role.TECH_ADMIN)
    _require_plan_enabled(request)
    student = _plan_scoped_student(request, student_id)
    try:
        the_day = _datetime.date.fromisoformat(day)
    except ValueError:
        raise Http404("bad day")
    if not (_datetime.date(1921, 1, 1) <= the_day <= _datetime.date(2321, 1, 1)):
        raise Http404("bad day")
    can_edit = request.user.role == User.Role.COUNSELOR
    all_items = list(_plan_items_with_feedback(student))
    items = sorted((i for i in all_items if i.plan_date == the_day), key=lambda i: (i.time_from or _datetime.time.min, i.id))
    start = _plan_week_start(the_day.isoformat(), _plan_local_today())
    wk = _plan_week(request, all_items, f"/students/{student.id}", lambda i: _plan_day_url(student, i.plan_date.isoformat()),
                    None, "#ws-plan", week_start=start)
    entry = next(d for d in wk["days"] if d["key"] == the_day.isoformat())
    jy, jm, jd = gregorian_to_jalali(the_day.year, the_day.month, the_day.day)
    one = _datetime.timedelta(days=1)
    ctx = {
        "student": student, "the_day": the_day, "day_key": the_day.isoformat(), "day": entry, "items": items,
        "wk": wk, "can_edit": can_edit, "counselor_view": True, "plan_date_jalali": f"{jy:04d}/{jm:02d}/{jd:02d}",
        "prev_url": _plan_day_url(student, (the_day - one).isoformat()), "next_url": _plan_day_url(student, (the_day + one).isoformat()),
        "back_url": f"/students/{student.id}?w={wk['start']}#ws-plan", "form": request.session.pop("plan_form", None),
    }
    ctx.update(_plan_form_context())
    return render(request, "webui/student_plan_day.html", ctx)


PLAN_COPY_MAX_DAYS = 14


@require_POST
@login_required
def student_plan_note(request: HttpRequest, student_id: int, item_id: int):
    """The counselor adds / edits / clears the note of one plan part."""
    _require_role(request, User.Role.COUNSELOR)
    _require_plan_enabled(request)
    student = _plan_scoped_student(request, student_id)
    item = get_object_or_404(StudyPlanItem, pk=item_id, student=student)
    note = (request.POST.get("note") or "").strip()
    if len(note) > StudyPlanItem.NOTE_MAX_LENGTH:
        messages.error(request, f"توضیحات حداکثر {_to_persian_digits(str(StudyPlanItem.NOTE_MAX_LENGTH))} نویسه می‌تواند باشد.")
        return redirect(_plan_back_url(student, request.POST))
    if note != item.note:
        item.note = note
        item.save(update_fields=["note"])
        audit(request, "study_plan.note", "StudyPlanItem", item)
        if note:
            notify(organization=student.organization, recipient=student.user, kind="PLAN_ITEM_NOTE",
                   title="مشاور توضیحی به برنامه‌ات اضافه کرد", body=f"درس: {item.subject}")
    messages.success(request, "توضیحات ذخیره شد." if note else "توضیحات پاک شد.")
    return redirect(_plan_back_url(student, request.POST))


@require_POST
@login_required
def student_plan_copy(request: HttpRequest, student_id: int, item_id: int):
    """Copy one plan card (lesson part) to one or more other days. The copy keeps
    the lesson, grade, chapter/topic, duration, time slot and test/essay counts;
    it starts as not done, without any student report or feedback."""
    _require_role(request, User.Role.COUNSELOR)
    _require_plan_enabled(request)
    student = _plan_scoped_student(request, student_id)
    source = get_object_or_404(StudyPlanItem, pk=item_id, student=student)
    raw = list(request.POST.getlist("dates")) + [request.POST.get("extra_date", "")]
    dates, bad = [], False
    for value in raw:
        if not (value or "").strip():
            continue
        day = parse_jalali_date(value)
        if day is None:
            bad = True
        elif day not in dates:
            dates.append(day)
    if bad:
        messages.error(request, "تاریخ واردشده برای کپی معتبر نیست (نمونه: ۱۴۰۵/۰۷/۰۶).")
        return redirect(_plan_back_url(student, request.POST))
    if not dates:
        messages.error(request, "حداقل یک روز را برای کپی انتخاب کنید.")
        return redirect(_plan_back_url(student, request.POST))
    if len(dates) > PLAN_COPY_MAX_DAYS:
        messages.error(request, f"در هر بار کپی حداکثر {_to_persian_digits(str(PLAN_COPY_MAX_DAYS))} روز قابل انتخاب است.")
        return redirect(_plan_back_url(student, request.POST))
    created = []
    for day in dates:
        created.append(StudyPlanItem.objects.create(
            organization=student.organization, student=student, created_by=request.user, plan_date=day,
            duration_minutes=source.duration_minutes, time_from=source.time_from, time_to=source.time_to,
            kind=source.kind, note=source.note, grade=source.grade, subject=source.subject, chapter=source.chapter, topic=source.topic,
            test_count=source.test_count, question_count=source.question_count, essay_count=source.essay_count,
        ))
        audit(request, "study_plan.copy", "StudyPlanItem", created[-1])
    count = _to_persian_digits(str(len(created)))
    notify(organization=student.organization, recipient=student.user, kind="PLAN_ITEM_ADDED",
           title="برنامهٔ جدید برای شما ثبت شد", body=f"درس: {source.subject} ({count} روز)")
    notify(organization=student.organization, recipient=active_supervisor(request.user), kind="PLAN_ITEM_ADDED_SUPERVISOR",
           title=f"{request.user.name} برنامه‌ای را کپی کرد",
           body=f"دانش‌آموز: {student.user.name} · درس: {source.subject} ({count} روز)")
    messages.success(request, f"برنامه برای {count} روز کپی شد.")
    return redirect(_plan_back_url(student, request.POST))


@require_POST
@login_required
def student_plan_delete(request: HttpRequest, student_id: int, item_id: int):
    _require_role(request, User.Role.COUNSELOR)
    _require_plan_enabled(request)
    student = _plan_scoped_student(request, student_id)
    item = get_object_or_404(StudyPlanItem, pk=item_id, student=student)
    audit(request, "study_plan.delete", "StudyPlanItem", item)
    item.delete()
    messages.success(request, "آیتم برنامه حذف شد.")
    return redirect(_plan_back_url(student, request.POST))


PLAN_FEEDBACK_MAX_LEN = 2000


def _plan_items_with_feedback(student):
    """The student's plan items with the supervisor's feedback preloaded (one
    extra query, no N+1). Only for counselor / supervisor / admin pages -- the
    student's own plan page never loads or shows feedback."""
    return student.study_plan_items.select_related("created_by").prefetch_related("feedbacks__supervisor", "feedbacks__acknowledged_by")


def _plan_item_url(student, item) -> str:
    return f"/students/{student.id}/plan/{item.id}"


@require_POST
@login_required
def student_plan_feedback_create(request: HttpRequest, student_id: int, item_id: int):
    """The supervising counselor («مشاور ناظر») writes the flaws of one plan
    item and, next to them, a suggested fix («راهکار»). The item's counselor
    sees both and must confirm."""
    _require_role(request, User.Role.SUPERVISOR)
    _require_plan_enabled(request)
    student = _plan_scoped_student(request, student_id)
    item = get_object_or_404(StudyPlanItem, pk=item_id, student=student)
    text = request.POST.get("text", "").strip()
    if not text:
        messages.error(request, "متن ایرادات برنامه را بنویسید.")
        return redirect(_plan_item_url(student, item))
    if len(text) > PLAN_FEEDBACK_MAX_LEN:
        messages.error(request, f"متن ایرادات نباید بیشتر از {PLAN_FEEDBACK_MAX_LEN} کاراکتر باشد.")
        return redirect(_plan_item_url(student, item))
    solution = request.POST.get("solution", "").strip()
    if len(solution) > PLAN_FEEDBACK_MAX_LEN:
        messages.error(request, f"متن راهکار نباید بیشتر از {PLAN_FEEDBACK_MAX_LEN} کاراکتر باشد.")
        return redirect(_plan_item_url(student, item))
    feedback = StudyPlanFeedback.objects.create(
        organization=student.organization, item=item, supervisor=request.user, text=text, solution=solution,
    )
    audit(request, "study_plan.feedback_create", "StudyPlanFeedback", feedback)
    notify(organization=student.organization, recipient=active_counselor(student), kind="PLAN_FEEDBACK",
           title="مشاور ناظر ایراد جدیدی ثبت کرد", body=f"برای دانش‌آموز: {student.user.name}")
    messages.success(request, "ایرادات برنامه ثبت شد و برای مشاور نمایش داده می‌شود.")
    return redirect(_plan_item_url(student, item))


@require_POST
@login_required
def student_plan_feedback_delete(request: HttpRequest, student_id: int, feedback_id: int):
    """A supervisor can withdraw (e.g. fix a typo in) their own feedback, but
    only until the counselor has confirmed it -- a confirmed feedback is part
    of the dated record and stays."""
    _require_role(request, User.Role.SUPERVISOR)
    _require_plan_enabled(request)
    student = _plan_scoped_student(request, student_id)
    feedback = get_object_or_404(StudyPlanFeedback.objects.select_related("item"), pk=feedback_id, item__student=student, supervisor=request.user)
    if feedback.is_acknowledged:
        messages.error(request, "این ایراد توسط مشاور تأیید شده است و قابل حذف نیست.")
        return redirect(_plan_item_url(student, feedback.item))
    audit(request, "study_plan.feedback_delete", "StudyPlanFeedback", feedback)
    item = feedback.item
    feedback.delete()
    messages.success(request, "ایراد حذف شد.")
    return redirect(_plan_item_url(student, item))


@require_POST
@login_required
def student_plan_feedback_acknowledge(request: HttpRequest, student_id: int, feedback_id: int):
    """The student's counselor confirms («تأیید») the supervisor's feedback.
    The confirmation (with its date) is then shown to the supervisor."""
    _require_role(request, User.Role.COUNSELOR)
    _require_plan_enabled(request)
    student = _plan_scoped_student(request, student_id)
    with transaction.atomic():
        feedback = get_object_or_404(
            StudyPlanFeedback.objects.select_for_update().select_related("item"), pk=feedback_id, item__student=student,
        )
        if feedback.is_acknowledged:
            messages.info(request, "این ایراد قبلاً تأیید شده است.")
            return redirect(_plan_item_url(student, feedback.item))
        feedback.acknowledged_by = request.user
        feedback.acknowledged_at = timezone.now()
        feedback.save(update_fields=["acknowledged_by", "acknowledged_at", "updated_at"])
    audit(request, "study_plan.feedback_acknowledge", "StudyPlanFeedback", feedback)
    notify(organization=student.organization, recipient=feedback.supervisor, kind="PLAN_FEEDBACK_ACK",
           title="ایراد شما توسط مشاور تأیید شد", body=f"برای دانش‌آموز: {student.user.name}")
    messages.success(request, "گزارش مشاور ناظر تأیید شد و تأیید شما برای ایشان نمایش داده می‌شود.")
    return redirect(_plan_item_url(student, feedback.item))


@login_required
def student_my_plan(request: HttpRequest):
    _require_role(request, User.Role.STUDENT)
    _require_plan_enabled(request)
    profile = get_object_or_404(StudentProfile, user=request.user)
    items = list(profile.study_plan_items.all())
    upcoming, past = _plan_sections(items)
    cal = _plan_calendar(request, items, "/student/plan", lambda i: f"/student/plan/{i.id}")
    return render(request, "webui/student_my_plan.html", {
        "cal": cal, "upcoming": upcoming, "past": past, "progress": plan_progress(items, _plan_local_today()),
        "done_count": sum(1 for i in items if i.is_done), "total_count": len(items),
        "hours_choices": PLAN_HOURS_CHOICES,
    })


@login_required
def student_plan_item(request: HttpRequest, item_id: int):
    """One plan item opened from the calendar: the student ticks it off and
    reports study hours / tests / essay questions / a short text."""
    _require_role(request, User.Role.STUDENT)
    _require_plan_enabled(request)
    profile = get_object_or_404(StudentProfile, user=request.user)
    item = get_object_or_404(StudyPlanItem, pk=item_id, student=profile)
    y, m, _d = gregorian_to_jalali(item.plan_date.year, item.plan_date.month, item.plan_date.day)
    return render(request, "webui/student_plan_item.html", {
        "item": item, "items": [item], "hours_choices": PLAN_HOURS_CHOICES, "back_url": f"/student/plan?y={y}&m={m}",
    })


@require_http_methods(["GET"])
@login_required
def student_plan_item_modal(request: HttpRequest, item_id: int):
    """Only the report form of one plan item (HTML fragment) -- loaded by the
    centered popup on the student pages. Same guards as student_plan_item."""
    _require_role(request, User.Role.STUDENT)
    _require_plan_enabled(request)
    profile = get_object_or_404(StudentProfile, user=request.user)
    item = get_object_or_404(StudyPlanItem, pk=item_id, student=profile)
    response = render(request, "webui/_student_report_modal.html", {
        "item": item, "items": [item], "hours_choices": PLAN_HOURS_CHOICES,
    })
    response["Cache-Control"] = "no-store, private"
    return response


@require_POST
@login_required
def student_plan_update(request: HttpRequest, item_id: int):
    """The student ticks an item as done and/or writes a report on it."""
    _require_role(request, User.Role.STUDENT)
    _require_plan_enabled(request)
    profile = get_object_or_404(StudentProfile, user=request.user)
    item = get_object_or_404(StudyPlanItem, pk=item_id, student=profile)
    popup = request.headers.get("X-Requested-With") == "XMLHttpRequest"  # sent by the report popup
    report = request.POST.get("student_report", "").strip()
    if len(report) > 2000:
        if popup:
            return JsonResponse({"ok": False, "errors": ["گزارش نباید بیشتر از ۲۰۰۰ کاراکتر باشد."]}, status=400)
        messages.error(request, "گزارش نباید بیشتر از ۲۰۰۰ کاراکتر باشد.")
        return redirect(f"/student/plan/{item.id}")
    is_done = request.POST.get("is_done") == "on"
    errors = []
    reported_tests = _parse_plan_int(request.POST.get("reported_test_count"), "تعداد تست حل‌شده", errors)
    r_correct = _parse_plan_int(request.POST.get("reported_correct_count"), "تعداد درست", errors)
    r_wrong = _parse_plan_int(request.POST.get("reported_wrong_count"), "تعداد غلط", errors)
    r_blank = _parse_plan_int(request.POST.get("reported_blank_count"), "تعداد نزده", errors)
    if r_correct is not None or r_wrong is not None:
        reported_tests = (r_correct or 0) + (r_wrong or 0)
    quality = request.POST.get("study_quality", "").strip()
    if quality not in dict(StudyPlanItem.QUALITY_CHOICES):
        quality = ""
    study_type = request.POST.get("study_type", "").strip()
    if study_type not in dict(StudyPlanItem.STUDY_TYPE_CHOICES):
        study_type = ""
    reported_minutes = _parse_plan_hours(request.POST.get("reported_study_hours"), "ساعت مطالعه", errors)
    reported_essays = _parse_plan_int(request.POST.get("reported_essay_count"), "تعداد تشریحی حل‌شده", errors)
    if is_done and not errors:
        if reported_tests is None:
            errors.append("برای ثبت انجام برنامه، تعداد تست حل‌شده را وارد کن (اگر تست نزدی، ۰ بنویس).")
        if reported_minutes is None:
            errors.append("برای ثبت انجام برنامه، تعداد ساعت مطالعه را وارد کن.")
        if not study_type and "study_type" in request.POST:
            errors.append("نوع مطالعه را انتخاب کن (مرور، پیش‌خوانی، فلش کارت، خلاصه‌نویسی یا فیلم آموزشی).")
        if not quality and "study_quality" in request.POST:
            errors.append("کیفیت مطالعه را انتخاب کن.")
        if reported_essays is None and item.essay_count is not None:
            errors.append("برای ثبت انجام برنامه، تعداد تشریحی حل‌شده را وارد کن (اگر تشریحی نزدی، ۰ بنویس).")
    if errors:
        if popup:
            return JsonResponse({"ok": False, "errors": errors}, status=400)
        for error in errors:
            messages.error(request, error)
        return redirect(f"/student/plan/{item.id}")
    if is_done and not item.is_done:
        item.done_at = timezone.now()
    elif not is_done:
        item.done_at = None
    item.is_done = is_done
    item.student_report = report
    item.reported_test_count = reported_tests
    item.reported_study_minutes = reported_minutes
    item.reported_essay_count = reported_essays
    item.reported_correct_count = r_correct
    item.reported_wrong_count = r_wrong
    item.reported_blank_count = r_blank
    item.study_quality = quality
    item.study_type = study_type
    item.save(update_fields=["reported_correct_count", "reported_wrong_count", "reported_blank_count", "study_quality", "study_type",
        "is_done", "done_at", "student_report", "reported_test_count", "reported_study_minutes",
        "reported_essay_count", "updated_at",
    ])
    audit(request, "study_plan.student_update", "StudyPlanItem", item)
    messages.success(request, "وضعیت و گزارش شما ذخیره شد.")
    if popup:
        return JsonResponse({"ok": True})
    jy, jm, _jd = gregorian_to_jalali(item.plan_date.year, item.plan_date.month, item.plan_date.day)
    return redirect(f"/student/plan?y={jy}&m={jm}")


@require_http_methods(["GET", "POST"])
@login_required
def attempt_detail(request: HttpRequest, attempt_id: int):
    _require_role(request, User.Role.COUNSELOR, User.Role.SUPERVISOR, User.Role.TECH_ADMIN)
    scope = attempt_scope_for(request.user, include_result_content=True)
    try:
        attempt = scope.get(pk=attempt_id)
    except TestAttempt.DoesNotExist:
        security_event(request, "IDOR_ATTEMPT")
        raise PermissionDenied("Access denied")
    if request.method == "POST":
        if request.user.role != User.Role.COUNSELOR:
            security_event(request, "ATTEMPT_EDIT_DENIED", attempt)
            raise PermissionDenied("Access denied")
        review_attempt(attempt=attempt, counselor=request.user, note=request.POST.get("note", ""), approved=request.POST.get("approve") == "1")
        return redirect("attempt_detail", attempt_id=attempt.id)
    audit(request, "result.view", "TestAttempt", attempt)
    result = getattr(attempt, "score_result", None)
    test_title = attempt.execution_snapshot.get("title") or attempt.assignment.test_version.test.title
    bounds = score_bounds(attempt.execution_snapshot) if result is not None else None
    subscale_max = (bounds or {}).get("subscales", {})
    subscale_rows = [
        {"name": subscale.name, "score": subscale.score, "max": subscale_max.get(subscale.name)}
        for subscale in (result.subscale_results.all() if result is not None else [])
    ]
    mbti = None
    if result is not None and is_mbti_test_code(attempt.assignment.test_version.test.code):
        mbti = build_mbti_result(attempt.execution_snapshot, subscale_rows)
    holland_types = None
    if result is not None and is_holland_test_code(attempt.assignment.test_version.test.code):
        subscale_rows.sort(key=lambda r: -(r["score"] if r["score"] is not None else float("-inf")))
        holland_types = holland_ranked_rows(subscale_rows)
    profile = (
        build_profile_result(attempt.assignment.test_version.test.code, subscale_rows)
        if result is not None else None
    )
    dash = (
        build_profile_dashboard(
            profile, attempt,
            [n.note for n in attempt.counselor_notes.order_by("-created_at")[:3]],
        ) if profile else None
    )
    return render(
        request,
        "webui/attempt_detail.html",
        {
            "dash": dash,
            "attempt": attempt,
            "result": result,
            "test_title": test_title,
            "score_max_total": (bounds or {}).get("total"),
            "subscale_rows": subscale_rows,
            "mbti": mbti,
            "profile": profile,
            "holland_types": holland_types,
            "holland_has_top": any(t["is_top"] for t in holland_types or ()),
        },
    )




@csrf_exempt
@require_POST
@login_required
def heartbeat(request: HttpRequest):
    """Lightweight endpoint called by the client-side heartbeat to keep last_seen fresh."""
    from platform_core.models import User as _User
    _User.objects.filter(pk=request.user.pk).update(last_seen=timezone.now())
    return JsonResponse({"ok": True})

def health(request: HttpRequest):
    """Liveness/readiness endpoint with an actual database round-trip."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        return JsonResponse({"status": "degraded", "database": "unavailable"}, status=503)
    return JsonResponse({"status": "ok", "database": "ready"})


def error_400(request, exception=None):
    return render(request, "webui/status_page.html", {"code": "400", "heading": "درخواست قابل پردازش نبود", "message": "اطلاعات ارسالی ناقص یا قدیمی بود.",
        "tips": ["صفحه را دوباره باز کنید و فرم را از ابتدا پر کنید.", "اگر از دکمهٔ برگشت مرورگر استفاده کردید، صفحه را تازه‌سازی کنید."]}, status=400)


def offline_page(request):
    resp = render(request, "webui/status_page.html", {"kind": "offline", "heading": "اتصال برقرار نیست یا بسیار کند است", "message": "صفحه باز نشد؛ اطلاعات قبلی شما از بین نرفته است.",
        "tips": ["وی‌پی‌ان یا فیلترشکن را خاموش کنید (یا اگر مشکل دارد، سرور دیگری انتخاب کنید).", "وای‌فای و داده همراه را بررسی کنید یا بین آن‌ها جابه‌جا شوید.", "چند ثانیه صبر کنید و «تلاش دوباره» را بزنید.", "وسط آزمون بودید؟ پاسخ‌های ثبت‌شده حفظ شده‌اند؛ با وصل شدن اینترنت ادامه دهید."],
        "home_url": "/", "home_label": "صفحه اصلی", "auto_retry": 0})
    resp["Cache-Control"] = "no-cache"
    return resp


def service_worker(request):
    from django.conf import settings as _s
    global _SW_SRC
    try:
        _SW_SRC
    except NameError:
        _SW_SRC = None
    if _SW_SRC is None or _s.DEBUG:
        _SW_SRC = (_s.BASE_DIR / "static" / "sw.js").read_text(encoding="utf-8")
    resp = HttpResponse(_SW_SRC, content_type="application/javascript; charset=utf-8")
    resp["Cache-Control"] = "no-cache"
    resp["Service-Worker-Allowed"] = "/"
    return resp


def error_403(request, exception=None):
    return render(request, "webui/error_403.html", status=403)


def error_404(request, exception=None):
    return render(request, "webui/error_404.html", status=404)


def error_500(request):
    return render(request, "webui/error_500.html", status=500)
