from __future__ import annotations

from django.conf import settings
from django.db.models import Q
from .models import CounselorStudentRelation, StudentProfile, SupervisorCounselorRelation, TestAttempt, User


_NO_PROFILE = object()


def profile_extra_for(user):
    """UserProfile (or None) of ``user``, fetched once per request.

    The navigation context processor asks about plan/seminar/SMS/assessment access,
    the panel and the avatar on *every* page; each used to be its own query. The
    result is cached on the (per-request) user object, so one query serves them all.
    """
    cached = getattr(user, "_profile_extra_cache", _NO_PROFILE)
    if cached is _NO_PROFILE:
        from .models import UserProfile
        cached = UserProfile.objects.filter(user=user).first()
        try:
            user._profile_extra_cache = cached
        except Exception:  # noqa: BLE001 - objects that refuse attributes just skip the cache
            pass
    return cached


def _flag(user, name: str) -> bool:
    extra = profile_extra_for(user)
    return bool(extra and getattr(extra, name))


def student_scope_for(user: User):
    qs = StudentProfile.objects.none()
    if not user.is_authenticated or user.is_disabled:
        return qs
    if user.role == User.Role.STUDENT:
        return StudentProfile.objects.filter(user=user)
    if user.role == User.Role.COUNSELOR:
        return StudentProfile.objects.filter(counselor_relations__organization=user.organization, counselor_relations__counselor=user, counselor_relations__status="ACTIVE", counselor_relations__valid_to__isnull=True).distinct()
    if user.role == User.Role.SUPERVISOR:
        return StudentProfile.objects.filter(
            counselor_relations__organization=user.organization,
            counselor_relations__status="ACTIVE",
            counselor_relations__valid_to__isnull=True,
            counselor_relations__counselor__supervisor_relations__organization=user.organization,
            counselor_relations__counselor__supervisor_relations__supervisor=user,
            counselor_relations__counselor__supervisor_relations__status="ACTIVE",
            counselor_relations__counselor__supervisor_relations__valid_to__isnull=True,
        ).distinct()
    if user.role == User.Role.TECH_ADMIN:
        return StudentProfile.objects.filter(organization=user.organization)
    if user.role == User.Role.SUPERVISOR_MANAGER:
        return StudentProfile.objects.filter(organization=user.organization)
    if user.role == User.Role.PSYCHOMETRIC_APPROVER:
        return StudentProfile.objects.none()
    return qs


def attempt_scope_for(user: User, *, include_result_content: bool = False):
    if not user.is_authenticated or user.is_disabled:
        return TestAttempt.objects.none()
    base = TestAttempt.objects.select_related("assignment__student__user", "assignment__test_version__test")
    if include_result_content:
        base = base.filter(submitted_at__isnull=False, reopened_at__isnull=True)
    if user.role == User.Role.STUDENT:
        return base.none() if include_result_content else base.filter(assignment__student__user=user)
    student_ids = student_scope_for(user).values("id")
    if user.role == User.Role.PSYCHOMETRIC_APPROVER and include_result_content:
        return base.none()
    if user.role == User.Role.TECH_ADMIN and include_result_content and not user.result_content_permission:
        return base.none()
    return base.filter(assignment__student_id__in=student_ids)


def is_student_visible_test_code(code) -> bool:
    """True when `code` is one of the tests that were visible to students by
    default (settings.STUDENT_RESULT_VISIBLE_TEST_CODES). This list is now only
    the *default* used to pre-enable the option for those tests (migration and
    catalog import); the live decision is the per-test administrator switch,
    see is_student_visible_test()."""
    allowed = {str(c).strip().upper() for c in getattr(settings, "STUDENT_RESULT_VISIBLE_TEST_CODES", ())}
    return str(code or "").strip().upper() in allowed


def is_student_visible_test(test) -> bool:
    """Single source of truth: a student may see results of a test only when an
    administrator switched on Test.student_can_view_result for it."""
    return bool(getattr(test, "student_can_view_result", False))


def attempt_result_visible_to_student(attempt) -> bool:
    """A student may see an attempt's result only if the administrator enabled
    result visibility for the test, the attempt is submitted and final (not
    reopened) and a score exists."""
    if not attempt.immutable or not hasattr(attempt, "score_result"):
        return False
    return is_student_visible_test(attempt.assignment.test_version.test)


def students_by_counselor_bulk(counselors, organization):
    """Batch equivalent of calling student_scope_for(counselor) for each
    counselor in `counselors` (COUNSELOR role branch), in a single query.
    Returns {counselor_id: [StudentProfile, ...]}. Relies on the
    'one_active_counselor_per_student' constraint, so results match
    student_scope_for()'s .distinct() exactly (at most one active
    relation per student per counselor)."""
    counselor_ids = [c.id for c in counselors]
    result = {cid: [] for cid in counselor_ids}
    if not counselor_ids:
        return result
    relations = (
        CounselorStudentRelation.objects.filter(
            organization=organization,
            counselor_id__in=counselor_ids,
            status="ACTIVE",
            valid_to__isnull=True,
        )
        .select_related("student__user")
        .order_by("student_id")
    )
    for relation in relations:
        result[relation.counselor_id].append(relation.student)
    return result


def can_assign(user: User, student: StudentProfile) -> bool:
    return user.role == User.Role.COUNSELOR and student_scope_for(user).filter(pk=student.pk).exists()


def active_counselor(student: StudentProfile):
    relation = CounselorStudentRelation.objects.filter(student=student, status="ACTIVE", valid_to__isnull=True).select_related("counselor").first()
    return relation.counselor if relation else None


def active_supervisor(counselor: User):
    relation = SupervisorCounselorRelation.objects.filter(counselor=counselor, status="ACTIVE", valid_to__isnull=True).select_related("supervisor").first()
    return relation.supervisor if relation else None


def plan_disabled_for(user: User) -> bool:
    """True when the study-plan feature is switched off («حذف برنامه») for this
    user: a counselor with the flag set, or a student whose active counselor
    has it. Everyone else keeps the plan."""
    if not getattr(user, "is_authenticated", False):
        return False
    from .models import UserProfile
    if user.role == User.Role.COUNSELOR:
        return _flag(user, "plan_disabled")
    if user.role == User.Role.STUDENT:
        return UserProfile.objects.filter(
            plan_disabled=True,
            user_id__in=CounselorStudentRelation.objects.filter(
                student__user=user, status="ACTIVE", valid_to__isnull=True,
            ).values("counselor_id"),
        ).exists()
    return False


def seminar_access_for(user: User) -> bool:
    """True for the technical admin, and for counselors/supervisors the admin
    switched «دسترسی افزودن سمینار» on for."""
    if not getattr(user, "is_authenticated", False) or getattr(user, "is_disabled", False):
        return False
    if user.role == User.Role.TECH_ADMIN:
        return True
    if user.role not in (User.Role.COUNSELOR, User.Role.SUPERVISOR):
        return False
    from .models import UserProfile
    return _flag(user, "seminar_access")


def scanner_access_for(user: User) -> bool:
    """اکانت «اسکنر»: فقط پنل همایش (ثبت‌نامی‌ها، اسکن، خروجی)."""
    return bool(getattr(user, "is_authenticated", False)) and not getattr(user, "is_disabled", False) and user.role == User.Role.SCANNER


def scanner_creator_for(user: User) -> bool:
    """مجاز به ساخت اکانت اسکنر (فقط اسکنر؛ هیچ نقش دیگری)."""
    if not getattr(user, "is_authenticated", False) or getattr(user, "is_disabled", False):
        return False
    if user.role == User.Role.TECH_ADMIN:
        return True
    if user.role not in (User.Role.COUNSELOR, User.Role.SUPERVISOR):
        return False
    return _flag(user, "scanner_creator_access")


ASSESSMENT_GRANTABLE_ROLES = (User.Role.COUNSELOR, User.Role.SUPERVISOR, User.Role.SUPERVISOR_MANAGER)


def assessment_builder_access_for(user: User) -> bool:
    """ساخت آزمون روان‌شناختی: همیشه برای مدیر فنی و تأییدکنندهٔ روان‌سنجی؛ برای مشاور / مشاور ناظر /
    مدیر ناظر فقط وقتی مدیر فنی «دسترسی ساخت آزمون» را برایش روشن کرده باشد."""
    if not getattr(user, "is_authenticated", False) or getattr(user, "is_disabled", False):
        return False
    if user.role in (User.Role.TECH_ADMIN, User.Role.PSYCHOMETRIC_APPROVER):
        return True
    if user.role not in ASSESSMENT_GRANTABLE_ROLES:
        return False
    from .models import UserProfile
    return _flag(user, "assessment_builder_access")


def assessment_full_access_for(user: User) -> bool:
    """مدیر فنی و تأییدکننده هر آزمونی را می‌سازند/ویرایش می‌کنند؛ کاربرِ دارای دسترسی تفویضی فقط آزمون‌های خودش را."""
    return getattr(user, "is_authenticated", False) and not getattr(user, "is_disabled", False) \
        and user.role in (User.Role.TECH_ADMIN, User.Role.PSYCHOMETRIC_APPROVER)


def sms_access_for(user: User) -> bool:
    """پنل پیامک: همیشه برای مدیر فنی؛ برای مشاور / مشاور ناظر فقط وقتی مدیر فنی
    «دسترسی پنل پیامک» را برایش روشن کرده باشد."""
    if not getattr(user, "is_authenticated", False) or getattr(user, "is_disabled", False):
        return False
    if user.role == User.Role.TECH_ADMIN:
        return True
    if user.role not in (User.Role.COUNSELOR, User.Role.SUPERVISOR):
        return False
    from .models import UserProfile
    return _flag(user, "sms_access")


def course_manage_for(user: User) -> bool:
    """مدیریت دوره‌های آموزشی: مدیر فنی، مشاور، ناظر و مدیر ناظر."""
    if not getattr(user, "is_authenticated", False) or getattr(user, "is_disabled", False):
        return False
    return user.role in (User.Role.TECH_ADMIN, User.Role.COUNSELOR, User.Role.SUPERVISOR, User.Role.SUPERVISOR_MANAGER)


SMS_APPROVER_PANEL = "alt"  # مشاورِ این پنل «تأییدکنندهٔ پیامک» است (webui/panels.py)


def sms_approver_for(user: User) -> bool:
    """تأییدکنندهٔ پیامک: مشاورِ فعالی که مدیر فنی او را به «پنل ویژه» منتقل کرده است."""
    if not getattr(user, "is_authenticated", False) or getattr(user, "is_disabled", False):
        return False
    if user.role != User.Role.COUNSELOR:
        return False
    from .models import UserProfile
    extra = profile_extra_for(user)
    return bool(extra and extra.panel == SMS_APPROVER_PANEL)


def sms_approvers(organization):
    """همهٔ تأییدکننده‌های فعال یک سازمان."""
    return User.objects.filter(
        role=User.Role.COUNSELOR, is_disabled=False, organization=organization, profile_extra__panel=SMS_APPROVER_PANEL,
    )


def sms_needs_approval(user: User) -> bool:
    """پیامکِ مشاور / ناظر باید اول به تأیید برسد، مگر مدیر فنی یا خودِ تأییدکننده باشد.
    اگر هیچ تأییدکنندهٔ فعالی وجود نداشته باشد، ارسال مثل قبل مستقیم است (تا پنل قفل نشود)."""
    if user.role == User.Role.TECH_ADMIN or sms_approver_for(user):
        return False
    return sms_approvers(user.organization).exists()
