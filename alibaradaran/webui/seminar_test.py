"""آزمون سمینار برای ثبت‌نام‌کننده‌ها (بدون ورود به سامانه).

هر ثبت‌نام حداکثر یک ``SeminarAttempt`` دارد و با ``public_id`` غیرقابل‌حدسِ
همان ثبت‌نام باز می‌شود. نمره‌دهی از موتور و watcher خود پلتفرم استفاده می‌کند.
"""
from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from platform_core.models import SeminarAttempt, SeminarRegistration, Test, TestVersion
from platform_core.services import _unanswered_required_message
from scoring import ScoringError, score_assessment, score_bounds
from watcher import approved as watcher_approved, inspect_score

from .mbti import build_mbti_result, is_mbti_test_code
from .profile_dashboard import build_profile_dashboard
from .profile_tests import DISC_TEST_CODE, build_profile_result


def published_version(test: Test | None) -> TestVersion | None:
    """جدیدترین نسخهٔ منتشرشدهٔ آزمون انتخاب‌شده."""
    if test is None:
        return None
    return (
        TestVersion.objects.filter(test=test, status=TestVersion.Status.PUBLISHED)
        .select_related("test").order_by("-published_at", "-id").first()
    )


def selectable_tests(current_id: int | None = None):
    """آزمون‌هایی که مسئول سمینار می‌تواند انتخاب کند: فعال و دارای نسخهٔ منتشرشده
    (آزمونِ فعلیِ همین سمینار هم همیشه در فهرست می‌ماند)."""
    from django.db.models import Q
    cond = Q(is_active=True, versions__status=TestVersion.Status.PUBLISHED)
    if current_id:
        cond |= Q(pk=current_id)
    return Test.objects.filter(cond).distinct().order_by("title")


def get_or_start(reg: SeminarRegistration, version: TestVersion) -> SeminarAttempt:
    attempt = SeminarAttempt.objects.filter(registration=reg).first()
    if attempt is None:
        attempt, _ = SeminarAttempt.objects.get_or_create(
            registration=reg,
            defaults={"test_version": version, "execution_snapshot": version.definition_json},
        )
    return attempt


@transaction.atomic
def submit(reg: SeminarRegistration, responses: dict[int, str]) -> SeminarAttempt:
    attempt = SeminarAttempt.objects.select_for_update().get(registration=reg)
    if attempt.submitted_at is not None:
        raise ValidationError("این آزمون قبلاً ثبت شده است.")
    definition = attempt.execution_snapshot
    options = {str(o["value"]) for o in definition.get("options", [])}
    numbers = {int(i["number"]) for i in definition.get("items", [])}
    stored = {}
    for number, value in responses.items():
        if number not in numbers or str(value) not in options:
            raise ValidationError("پاسخ نامعتبر است.")
        stored[number] = str(value)
    required = sorted(int(i["number"]) for i in definition.get("items", []) if i.get("required", True))
    missing = [n for n in required if n not in stored]
    if missing:
        raise ValidationError(_unanswered_required_message(missing))
    try:
        scored = score_assessment(definition, stored)
        if not watcher_approved(inspect_score(definition, stored, scored)):
            raise ScoringError("Watcher rejected scoring output")
    except ScoringError as exc:
        raise ValidationError("ثبت پاسخ‌ها با خطا روبه‌رو شد. لطفاً دوباره تلاش کنید.") from exc
    attempt.responses = {str(k): v for k, v in stored.items()}
    attempt.total_score = scored.total_score
    attempt.subscale_scores = [
        {"code": f"S{i}", "name": name, "score": score} for i, (name, score) in enumerate(scored.subscales.items(), 1)
    ]
    attempt.submitted_at = timezone.now()
    attempt.save()
    return attempt


def score_rows(attempt: SeminarAttempt):
    """(ردیف زیرمقیاس‌ها با سقف نمره، سقف نمرهٔ کل) از روی نتیجهٔ ذخیره‌شدهٔ خود ثبت‌نام‌کننده."""
    bounds = score_bounds(attempt.execution_snapshot) or {}
    maxima = bounds.get("subscales", {})
    rows = [{"name": sub["name"], "score": sub["score"], "max": maxima.get(sub["name"])}
            for sub in attempt.subscale_scores or []]
    return rows, bounds.get("total")


def result_context(attempt: SeminarAttempt, *, staff: bool = False) -> dict:
    """نتیجهٔ آزمون مثل دانش‌آموز: DISC و رنگ‌های لوری به‌صورت داشبورد رنگی، MBTI به‌صورت تیپ شخصیتی،
    و برای بقیهٔ آزمون‌ها پنل نمره‌ها. برای خود ثبت‌نام‌کننده پنل نمره‌ها فقط وقتی نشان داده می‌شود که مدیر برای آن آزمون
    «نمایش نتیجه به دانش‌آموز» را روشن کرده باشد؛ مسئول سمینار و مشاوران (staff=True) همیشه نتیجه را می‌بینند.
    اگر چیزی برای نمایش نباشد دیکشنری خالی برمی‌گردد (فقط پیام «پاسخ‌ها ثبت شد»)."""
    test = attempt.test_version.test
    code = test.code or ""
    rows, total_max = score_rows(attempt)
    if is_mbti_test_code(code):
        mbti = build_mbti_result(attempt.execution_snapshot, rows)
        if mbti:
            return {"mbti": mbti, "counselor": staff, "public_view": True}
    profile = build_profile_result(code, rows)
    dash = build_profile_dashboard(profile) if profile else None
    if profile and dash:
        return {"profile": profile, "dash": dash, "counselor": False, "public_view": True}
    if staff or getattr(test, "student_can_view_result", False):
        return {"generic": {"total": attempt.total_score, "total_max": total_max, "rows": rows, "staff": staff}}
    return {}
