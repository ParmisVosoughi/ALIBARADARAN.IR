from __future__ import annotations

import uuid
from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone

from .managers import UserManager


class TimestampedModel(models.Model):
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Organization(TimestampedModel):
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=80, unique=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class User(AbstractUser, TimestampedModel):
    class Role(models.TextChoices):
        STUDENT = "STUDENT", "دانش‌آموز"
        COUNSELOR = "COUNSELOR", "مشاور"
        SUPERVISOR = "SUPERVISOR", "مشاور ناظر"
        SUPERVISOR_MANAGER = "SUPERVISOR_MANAGER", "مدیر ناظر"
        TECH_ADMIN = "TECH_ADMIN", "مدیر فنی"
        PSYCHOMETRIC_APPROVER = "PSYCHOMETRIC_APPROVER", "تأییدکننده روان‌سنجی"
        SCANNER = "SCANNER", "اسکنر همایش"

    email = models.EmailField(unique=True)
    name = models.CharField(max_length=200)
    role = models.CharField(max_length=32, choices=Role.choices)
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="users", null=True, blank=True)
    is_disabled = models.BooleanField(default=False)
    plain_password = models.CharField(max_length=256, blank=True, help_text="Admin-visible plain password (Admin panel only)")
    result_content_permission = models.BooleanField(default=False, help_text="Explicit exceptional access for technical administrators")
    last_seen = models.DateTimeField(null=True, blank=True, help_text="Updated on each authenticated request; used to derive online/offline status.")

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name", "role"]
    objects = UserManager()

    def save(self, *args, **kwargs):
        if self.result_content_permission and self.role != self.Role.TECH_ADMIN:
            raise ValidationError("Exceptional result-content permission is restricted to technical administrators")
        self.email = self.email.lower().strip()
        self.username = self.email
        super().save(*args, **kwargs)
        if self.role != self.Role.STUDENT:
            try:
                from .discount import ensure_code
                ensure_code(self)
            except Exception:  # کد تخفیف نباید ساخت/ویرایش کاربر را خراب کند
                pass

    ONLINE_THRESHOLD_SECONDS = 300  # 5 minutes

    @property
    def is_online(self) -> bool:
        if self.last_seen is None:
            return False
        from django.utils import timezone
        return (timezone.now() - self.last_seen).total_seconds() <= self.ONLINE_THRESHOLD_SECONDS

    def __str__(self):
        return self.name or self.email


class Role(TimestampedModel):
    code = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)


class Permission(TimestampedModel):
    code = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)


class UserRole(TimestampedModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="role_links")
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name="user_links")
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="user_role_links")
    assigned_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="assigned_role_links", null=True, blank=True)
    valid_from = models.DateTimeField(default=timezone.now)
    valid_to = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "role", "organization"], condition=Q(is_active=True), name="unique_active_user_role")]


class SupervisorCounselorRelation(TimestampedModel):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "فعال"
        ENDED = "ENDED", "پایان‌یافته"

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="supervisor_counselor_relations")
    supervisor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="supervised_counselor_relations")
    counselor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="supervisor_relations")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    valid_from = models.DateTimeField(default=timezone.now)
    valid_to = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_supervisor_links", null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "counselor"], condition=Q(status="ACTIVE", valid_to__isnull=True), name="one_active_supervisor_per_counselor")]
        indexes = [models.Index(fields=["organization", "supervisor", "status"]), models.Index(fields=["organization", "counselor", "status"])]

    def clean(self):
        if self.supervisor.role != User.Role.SUPERVISOR or self.counselor.role != User.Role.COUNSELOR:
            raise ValidationError("Invalid supervisor/counselor role relation")
        if self.supervisor.organization_id != self.organization_id or self.counselor.organization_id != self.organization_id:
            raise ValidationError("Cross-organization relation is forbidden")


class StudentProfile(TimestampedModel):
    class Gender(models.TextChoices):
        FEMALE = "FEMALE", "زن"
        MALE = "MALE", "مرد"
        UNSPECIFIED = "UNSPECIFIED", "ثبت‌نشده"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="student_profile")
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="student_profiles")
    student_code = models.CharField(max_length=64)
    grade_level = models.CharField(max_length=80, blank=True)
    school_or_center = models.CharField(max_length=200, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=16, choices=Gender.choices, default=Gender.UNSPECIFIED)
    account_status = models.CharField(max_length=20, default="ACTIVE")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_student_profiles", null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "student_code"], name="unique_student_code_per_org")]

    def clean(self):
        if self.user.role != User.Role.STUDENT:
            raise ValidationError("StudentProfile user must have STUDENT role")
        if self.user.organization_id != self.organization_id:
            raise ValidationError("Cross-organization student profile is forbidden")


class CounselorStudentRelation(TimestampedModel):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "فعال"
        ENDED = "ENDED", "پایان‌یافته"

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="counselor_student_relations")
    counselor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="student_relations")
    student = models.ForeignKey(StudentProfile, on_delete=models.PROTECT, related_name="counselor_relations")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    valid_from = models.DateTimeField(default=timezone.now)
    valid_to = models.DateTimeField(null=True, blank=True)
    transfer_reason = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_counselor_student_links", null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "student"], condition=Q(status="ACTIVE", valid_to__isnull=True), name="one_active_counselor_per_student")]
        indexes = [models.Index(fields=["organization", "counselor", "status"]), models.Index(fields=["organization", "student", "status"])]

    def clean(self):
        if self.counselor.role != User.Role.COUNSELOR:
            raise ValidationError("Counselor relation requires COUNSELOR role")
        if self.organization_id != self.counselor.organization_id or self.organization_id != self.student.organization_id:
            raise ValidationError("Cross-organization relation is forbidden")


class Test(TimestampedModel):
    code = models.CharField(max_length=100, unique=True)
    title = models.CharField(max_length=300)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    student_can_view_result = models.BooleanField(default=False, help_text="When enabled by an administrator, students may see their own result for this test")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_tests", null=True, blank=True)

    def __str__(self):
        return self.title


class TestVersion(TimestampedModel):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "پیش‌نویس"
        NEEDS_EXPERT_REVIEW = "NEEDS_EXPERT_REVIEW", "نیازمند بررسی متخصص"
        VERIFIED = "VERIFIED", "تأییدشده"
        PUBLISHED = "PUBLISHED", "منتشرشده"
        RETIRED = "RETIRED", "بازنشسته"

    test = models.ForeignKey(Test, on_delete=models.PROTECT, related_name="versions")
    version = models.CharField(max_length=40)
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.DRAFT)
    source_pages = models.CharField(max_length=80, blank=True)
    instructions = models.TextField(blank=True)
    interpretation_text = models.TextField(blank=True)
    definition_json = models.JSONField(default=dict)
    definition_hash = models.CharField(max_length=64)
    scoring_hash = models.CharField(max_length=64)
    verified_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_test_versions", null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["test", "version"], name="unique_test_version")]
        indexes = [models.Index(fields=["status", "published_at"])]

    @property
    def assignable(self):
        # Publication itself is the signal: once a version's status is
        # PUBLISHED, it is assignable. It doesn't get silently un-assignable
        # again just because a later content edit changed its hash.
        return bool(self.pk) and self.status == self.Status.PUBLISHED

    @property
    def has_historical_data(self) -> bool:
        """True when student assignments/attempts/results depend on this version."""
        if not self.pk:
            return False
        return self.assignments.exists()

    def save(self, *args, **kwargs):
        previous = None
        if self.pk:
            previous = TestVersion.objects.filter(pk=self.pk).first()
        # Publication is a workflow status, not a database lock: a published
        # version stays fully editable. Entering PUBLISHED still requires a
        # matching psychometric approval for the current hashes.
        if self.status == self.Status.PUBLISHED and (previous is None or previous.status != self.Status.PUBLISHED):
            if not self.pk:
                raise ValidationError("Save and approve a verified version before publication")
            # _skip_approval_check is set by the builder when TECH_ADMIN
            # creates their own approval record in the same transaction.
            if not getattr(self, "_skip_approval_check", False):
                approved = self.approvals.filter(
                    decision="PUBLISHED",
                    assessment_version_hash=self.definition_hash,
                    scoring_rule_hash=self.scoring_hash,
                ).exists()
                if not approved:
                    raise ValidationError("Publication requires a matching psychometric approval")
            self.published_at = self.published_at or timezone.now()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        # Definitions are deletable; historical student data is protected.
        if self.has_historical_data:
            raise ValidationError(
                "این آزمون قابل حذف کامل نیست چون برای دانشجویان استفاده شده است؛ آن را بازنشسته کنید."
            )
        return super().delete(*args, **kwargs)


class DefinitionChild:
    """Normalized definition record attached to a :class:`TestVersion`.

    Definition children remain editable and deletable in every lifecycle
    status, including PUBLISHED and RETIRED.
    """

    def get_test_version(self):
        raise NotImplementedError



class TestOptionSet(DefinitionChild, TimestampedModel):
    test_version = models.ForeignKey(TestVersion, on_delete=models.CASCADE, related_name="option_sets")
    name = models.CharField(max_length=120, default="default")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_option_sets", null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["test_version", "name"], name="unique_option_set_name")]

    def get_test_version(self):
        return self.test_version


class TestItem(DefinitionChild, TimestampedModel):
    test_version = models.ForeignKey(TestVersion, on_delete=models.CASCADE, related_name="items")
    option_set = models.ForeignKey(TestOptionSet, on_delete=models.PROTECT, related_name="items")
    number = models.PositiveIntegerField()
    text = models.TextField()
    required = models.BooleanField(default=True)
    is_reverse = models.BooleanField(default=False)
    source_page = models.CharField(max_length=40, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_test_items", null=True, blank=True)

    class Meta:
        ordering = ["number"]
        constraints = [models.UniqueConstraint(fields=["test_version", "number"], name="unique_item_number_per_version")]

    def get_test_version(self):
        return self.test_version


class TestOption(DefinitionChild, TimestampedModel):
    option_set = models.ForeignKey(TestOptionSet, on_delete=models.CASCADE, related_name="options")
    value = models.CharField(max_length=50)
    label = models.CharField(max_length=300)
    score = models.IntegerField()
    order = models.PositiveIntegerField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_test_options", null=True, blank=True)

    class Meta:
        ordering = ["order"]
        constraints = [models.UniqueConstraint(fields=["option_set", "value"], name="unique_option_value_per_set"), models.UniqueConstraint(fields=["option_set", "order"], name="unique_option_order_per_set")]

    def get_test_version(self):
        return self.option_set.test_version


class TestSubscale(DefinitionChild, TimestampedModel):
    test_version = models.ForeignKey(TestVersion, on_delete=models.CASCADE, related_name="subscales")
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=100)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_test_subscales", null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["test_version", "code"], name="unique_subscale_code")]

    def get_test_version(self):
        return self.test_version


class TestSubscaleItem(DefinitionChild, TimestampedModel):
    subscale = models.ForeignKey(TestSubscale, on_delete=models.CASCADE, related_name="item_links")
    item = models.ForeignKey(TestItem, on_delete=models.CASCADE, related_name="subscale_links")
    weight = models.IntegerField(default=1)
    # Per-subscale reverse-scoring override. None (the default) means this
    # link inherits the question's own global ``is_reverse`` flag, so every
    # existing link keeps behaving exactly as before. True/False lets an
    # administrator score the *same* question as reverse in one subscale and
    # direct in another, independent of the question's global setting and of
    # any other subscale it is also linked to.
    reverse_override = models.BooleanField(null=True, blank=True, default=None)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_subscale_item_links", null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["subscale", "item"], name="unique_subscale_item")]

    def get_test_version(self):
        return self.subscale.test_version

    @property
    def effective_is_reverse(self) -> bool:
        """Whether this question is scored reverse *within this subscale*."""
        if self.reverse_override is None:
            return bool(self.item.is_reverse)
        return bool(self.reverse_override)


class ScoringRule(DefinitionChild, TimestampedModel):
    test_version = models.ForeignKey(TestVersion, on_delete=models.CASCADE, related_name="scoring_rules")
    rule_id = models.CharField(max_length=100)
    rule_type = models.CharField(max_length=60)
    config = models.JSONField(default=dict)
    source_page = models.CharField(max_length=40, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_scoring_rules", null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["test_version", "rule_id"], name="unique_scoring_rule_id")]

    def get_test_version(self):
        return self.test_version


class InterpretationBand(DefinitionChild, TimestampedModel):
    test_version = models.ForeignKey(TestVersion, on_delete=models.CASCADE, related_name="interpretation_bands")
    min_score = models.IntegerField()
    max_score_exclusive = models.IntegerField(null=True, blank=True)
    label = models.CharField(max_length=200)
    text = models.TextField(blank=True)
    source_page = models.CharField(max_length=40, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_interpretation_bands", null=True, blank=True)

    class Meta:
        ordering = ["min_score"]

    def get_test_version(self):
        return self.test_version


class TestApproval(TimestampedModel):
    test_version = models.ForeignKey(TestVersion, on_delete=models.PROTECT, related_name="approvals")
    approver = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="test_approvals")
    approver_role = models.CharField(max_length=64)
    decision = models.CharField(max_length=32, choices=[("VERIFIED", "Verified"), ("PUBLISHED", "Published"), ("REJECTED", "Rejected")])
    description = models.TextField()
    source_reference = models.CharField(max_length=500, blank=True)
    assessment_version_hash = models.CharField(max_length=64)
    scoring_rule_hash = models.CharField(max_length=64)

    def clean(self):
        # A technical administrator may sign off directly (no separate
        # psychometric-approver review required); anyone else must hold the
        # dedicated approver role.
        # Self-service publishing: whoever is allowed to build an assessment (the
        # view layer enforces that) publishes it directly, so the approver role
        # is no longer restricted here. Hash matching below is still enforced.
        if self.approver_role != self.approver.role:
            raise ValidationError("Recorded approver role does not match the approver")
        if self.assessment_version_hash != self.test_version.definition_hash:
            raise ValidationError("Assessment approval hash does not match the version")
        if self.scoring_rule_hash != self.test_version.scoring_hash:
            raise ValidationError("Scoring approval hash does not match the version")

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Assessment approval records are append-only")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Assessment approval records are append-only")


class TestAssignment(TimestampedModel):
    class Status(models.TextChoices):
        ASSIGNED = "ASSIGNED", "در انتظار پاسخ"
        STARTED = "STARTED", "شروع‌شده"
        SUBMITTED = "SUBMITTED", "تکمیل‌شده"
        CANCELLED = "CANCELLED", "لغوشده"
        ARCHIVED = "ARCHIVED", "بایگانی‌شده"

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="assignments")
    student = models.ForeignKey(StudentProfile, on_delete=models.PROTECT, related_name="assignments")
    test_version = models.ForeignKey(TestVersion, on_delete=models.PROTECT, related_name="assignments")
    assigned_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="assigned_tests")
    assigned_at = models.DateTimeField(default=timezone.now)
    deadline = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ASSIGNED)

    class Meta:
        indexes = [models.Index(fields=["organization", "student", "status"])]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "test_version"],
                condition=Q(status__in=["ASSIGNED", "STARTED"]),
                name="one_active_assignment_per_student_version",
            )
        ]

    def clean(self):
        if not self.test_version.assignable:
            raise ValidationError("Only PUBLISHED versions can be assigned")
        if self.organization_id != self.student.organization_id:
            raise ValidationError("Cross-organization assignment is forbidden")
        if self.assigned_by.role != User.Role.COUNSELOR or self.assigned_by.organization_id != self.organization_id:
            raise ValidationError("Assignment requires a counselor in the same organization")
        if self.deadline and self.deadline <= timezone.now():
            raise ValidationError("Assignment deadline must be in the future")

    @property
    def display_title(self):
        attempt = None
        if self.pk:
            prefetched = getattr(self, "_prefetched_objects_cache", {}).get("attempts")
            if prefetched is not None:
                # Attempts were already fetched in bulk (prefetch_related);
                # reuse that cache instead of issuing a fresh query per
                # assignment, and pick the same "latest" attempt that
                # .order_by("-started_at").first() would have returned.
                for candidate in prefetched:
                    if attempt is None or candidate.started_at > attempt.started_at:
                        attempt = candidate
            else:
                attempt = self.attempts.order_by("-started_at").first()
        if attempt:
            return attempt.execution_snapshot.get("title") or self.test_version.test.title
        return self.test_version.test.title


class TestAttempt(TimestampedModel):
    class Status(models.TextChoices):
        STARTED = "STARTED", "شروع‌شده"
        SUBMITTED = "SUBMITTED", "ارسال‌شده"
        AUTO_SCORED = "AUTO_SCORED", "نمره‌گذاری‌شده"
        PENDING_COUNSELOR_REVIEW = "PENDING_COUNSELOR_REVIEW", "در انتظار بررسی مشاور"
        COUNSELOR_APPROVED = "COUNSELOR_APPROVED", "تأیید مشاور"
        NEEDS_REVISION = "NEEDS_REVISION", "نیازمند بازبینی"
        SUPERVISOR_REVIEWED = "SUPERVISOR_REVIEWED", "بررسی ناظر"
        ARCHIVED = "ARCHIVED", "بایگانی"

    assignment = models.ForeignKey(TestAssignment, on_delete=models.PROTECT, related_name="attempts")
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="attempts")
    test_version_id_snapshot = models.PositiveBigIntegerField()
    scoring_version_id_snapshot = models.PositiveBigIntegerField()
    definition_hash = models.CharField(max_length=64)
    scoring_hash = models.CharField(max_length=64)
    execution_snapshot = models.JSONField(default=dict)
    submission_history = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.STARTED)
    started_at = models.DateTimeField(default=timezone.now)
    submitted_at = models.DateTimeField(null=True, blank=True)
    reopened_at = models.DateTimeField(null=True, blank=True)
    reopened_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reopened_attempts", null=True, blank=True)
    reopen_reason = models.TextField(blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["organization", "status", "submitted_at"]),
            models.Index(fields=["assignment", "started_at"], name="ta_assignment_started_idx"),
        ]

    @property
    def immutable(self):
        return self.submitted_at is not None and self.reopened_at is None


class RetakeGrant(TimestampedModel):
    """A one-time authorization allowing a student to attempt an assessment
    again after already having a submitted attempt for it.

    Granting a retake never touches the original attempt or its result:
    using the grant always creates a brand-new, independent ``TestAttempt``.
    The grant is consumed (``used_at``/``used_attempt`` set) the moment that
    new attempt is created, so it can never be used a second time.
    """

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="retake_grants")
    student = models.ForeignKey(StudentProfile, on_delete=models.PROTECT, related_name="retake_grants")
    test_version = models.ForeignKey(TestVersion, on_delete=models.PROTECT, related_name="retake_grants")
    source_assignment = models.ForeignKey(TestAssignment, on_delete=models.PROTECT, related_name="retake_grants", null=True, blank=True)
    granted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="granted_retake_grants")
    granted_at = models.DateTimeField(default=timezone.now)
    reason = models.TextField(blank=True)
    used_at = models.DateTimeField(null=True, blank=True)
    used_attempt = models.OneToOneField(TestAttempt, on_delete=models.PROTECT, related_name="consumed_retake_grant", null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["organization", "student", "test_version", "used_at"], name="retakegrant_scope_idx")]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "test_version"],
                condition=Q(used_at__isnull=True),
                name="one_active_retake_grant_per_student_version",
            )
        ]

    def clean(self):
        if self.granted_by.role not in {User.Role.TECH_ADMIN, User.Role.COUNSELOR, User.Role.SUPERVISOR_MANAGER}:
            raise ValidationError("Only an admin, counselor, or supervisor manager may grant a retake")
        if self.student.organization_id != self.organization_id:
            raise ValidationError("Cross-organization retake grant is forbidden")

    @property
    def is_active(self) -> bool:
        return self.used_at is None


class TestResponse(TimestampedModel):
    attempt = models.ForeignKey(TestAttempt, on_delete=models.PROTECT, related_name="responses")
    item_number = models.PositiveIntegerField()
    response_value = models.CharField(max_length=100)
    response_label = models.CharField(max_length=300, blank=True)
    scored_value = models.IntegerField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_test_responses")

    class Meta:
        ordering = ["item_number"]
        constraints = [models.UniqueConstraint(fields=["attempt", "item_number"], name="unique_response_per_item")]

    def save(self, *args, **kwargs):
        if self.pk:
            previous = TestResponse.objects.select_related("attempt").get(pk=self.pk)
            if previous.attempt.immutable:
                raise ValidationError("Submitted responses are immutable")
        elif self.attempt.immutable:
            raise ValidationError("Submitted responses are immutable")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.attempt.immutable:
            raise ValidationError("Submitted responses are immutable")
        return super().delete(*args, **kwargs)


class ScoreResult(TimestampedModel):
    attempt = models.OneToOneField(TestAttempt, on_delete=models.PROTECT, related_name="score_result")
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="score_results")
    total_score = models.IntegerField(null=True, blank=True)
    classification = models.CharField(max_length=200, blank=True)
    interpretation_text = models.TextField(blank=True)
    calculation_trace = models.JSONField(default=dict)
    scoring_validity_status = models.CharField(max_length=40, default="VALID")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_score_results", null=True, blank=True)


class SubscaleResult(TimestampedModel):
    score_result = models.ForeignKey(ScoreResult, on_delete=models.PROTECT, related_name="subscale_results")
    code = models.CharField(max_length=100)
    name = models.CharField(max_length=200)
    score = models.IntegerField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_subscale_results", null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["score_result", "code"], name="unique_result_subscale")]


class CounselorReview(TimestampedModel):
    attempt = models.OneToOneField(TestAttempt, on_delete=models.PROTECT, related_name="counselor_review")
    counselor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="counselor_reviews")
    approved = models.BooleanField(default=False)
    reviewed_at = models.DateTimeField(default=timezone.now)


class CounselorNote(TimestampedModel):
    attempt = models.ForeignKey(TestAttempt, on_delete=models.PROTECT, related_name="counselor_notes")
    counselor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="counselor_notes")
    note = models.TextField()


class SupervisorReview(TimestampedModel):
    attempt = models.OneToOneField(TestAttempt, on_delete=models.PROTECT, related_name="supervisor_review")
    supervisor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="supervisor_reviews")
    reviewed_at = models.DateTimeField(default=timezone.now)
    requires_rereview = models.BooleanField(default=False)


class SupervisorNote(TimestampedModel):
    attempt = models.ForeignKey(TestAttempt, on_delete=models.PROTECT, related_name="supervisor_notes")
    supervisor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="supervisor_notes")
    note = models.TextField()


class AuditEvent(TimestampedModel):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="audit_events", null=True, blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="audit_events", null=True, blank=True)
    action = models.CharField(max_length=100)
    entity_type = models.CharField(max_length=100)
    entity_public_id = models.UUIDField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["organization", "action", "created_at"])]


class Notification(TimestampedModel):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="notifications")
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="notifications")
    kind = models.CharField(max_length=80)
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True, help_text="Must not contain responses, scores, classifications, or notes")
    read_at = models.DateTimeField(null=True, blank=True)


class SecurityEvent(TimestampedModel):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="security_events", null=True, blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="security_events", null=True, blank=True)
    event_type = models.CharField(max_length=100)
    path = models.CharField(max_length=500, blank=True)
    target_public_id = models.UUIDField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent_hash = models.CharField(max_length=64, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["event_type", "created_at"])]


class PlatformSettings(models.Model):
    """Single-row, system-wide configuration (maintenance mode, etc.).

    Only one row is ever expected to exist (pk=1); use `get_solo()` instead
    of querying this model directly.
    """

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    maintenance_mode = models.BooleanField(default=False)
    maintenance_message = models.TextField(
        blank=True,
        default="سامانه در حال بروزرسانی است. لطفاً کمی بعد دوباره تلاش کنید.",
    )
    maintenance_enabled_at = models.DateTimeField(null=True, blank=True)
    maintenance_updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    telegram_update_offset = models.BigIntegerField(default=0, help_text="Last processed Telegram update_id + 1, for the poll_telegram_replies management command.")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "تنظیمات سامانه"
        verbose_name_plural = "تنظیمات سامانه"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def get_solo(cls) -> "PlatformSettings":
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return "تنظیمات سامانه"


class StudyPlanItem(TimestampedModel):
    """One line of a student's study plan (برنامه مطالعاتی), written by the
    student's counselor. The student ticks it off and writes a short report
    on their own plan page."""

    GRADES = ["هفتم", "هشتم", "نهم", "دهم", "یازدهم", "دوازدهم"]
    SUBJECTS = [
        "ریاضی", "هندسه", "آمار و احتمال", "فیزیک", "شیمی", "زیست‌شناسی", "علوم تجربی",
        "ادبیات فارسی", "عربی", "زبان انگلیسی", "دین و زندگی", "زمین‌شناسی",
        "مطالعات اجتماعی", "سایر",
    ]

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="study_plan_items")
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name="study_plan_items")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="created_study_plan_items")
    plan_date = models.DateField()
    duration_minutes = models.PositiveSmallIntegerField(help_text="Planned study time, e.g. 90 = یک ساعت و نیم")
    time_from = models.TimeField(null=True, blank=True)
    time_to = models.TimeField(null=True, blank=True)
    grade = models.CharField(max_length=40)
    subject = models.CharField(max_length=80)
    chapter = models.CharField(max_length=200, blank=True)
    topic = models.CharField(max_length=300, blank=True)
    test_count = models.PositiveIntegerField(null=True, blank=True)
    question_count = models.PositiveIntegerField(null=True, blank=True)
    essay_count = models.PositiveIntegerField(null=True, blank=True, help_text="Planned essay (تشریحی) questions")
    is_done = models.BooleanField(default=False)
    done_at = models.DateTimeField(null=True, blank=True)
    student_report = models.TextField(blank=True)
    reported_test_count = models.PositiveIntegerField(null=True, blank=True, help_text="Tests the student says they solved")
    reported_study_minutes = models.PositiveIntegerField(null=True, blank=True, help_text="Study time the student says they spent, in minutes")
    reported_essay_count = models.PositiveIntegerField(null=True, blank=True, help_text="Essay (تشریحی) questions the student says they solved")
    reported_correct_count = models.PositiveIntegerField(null=True, blank=True)
    reported_wrong_count = models.PositiveIntegerField(null=True, blank=True)
    reported_blank_count = models.PositiveIntegerField(null=True, blank=True)
    study_quality = models.CharField(max_length=12, blank=True, default="")
    study_type = models.CharField(max_length=12, blank=True, default="", help_text="How the student studied (reported by the student)")

    note = models.TextField(blank=True, default="", help_text="Counselor's free-text note for this part (shown to the student)")
    NOTE_MAX_LENGTH = 1000

    KIND_CHOICES = [("study", "مطالعه"), ("night_quiz", "کوییز شبانه")]
    kind = models.CharField(max_length=12, choices=KIND_CHOICES, default="study")

    @property
    def is_night_quiz(self) -> bool:
        return self.kind == "night_quiz"

    @property
    def kind_label(self) -> str:
        return dict(self.KIND_CHOICES).get(self.kind, "")

    STUDY_TYPE_CHOICES = [
        ("review", "مرور"), ("preread", "پیش‌خوانی"), ("flashcard", "فلش کارت"),
        ("summary", "خلاصه‌نویسی"), ("video", "فیلم آموزشی"),
    ]

    @property
    def study_type_label(self) -> str:
        return dict(self.STUDY_TYPE_CHOICES).get(self.study_type, "")

    QUALITY_CHOICES = [("weak", "ضعیف"), ("fair", "متوسط"), ("good", "خوب"), ("great", "خیلی خوب"), ("excellent", "عالی")]

    @property
    def study_quality_label(self) -> str:
        return dict(self.QUALITY_CHOICES).get(self.study_quality, "")

    class Meta:
        ordering = ["plan_date", "time_from", "id"]
        indexes = [models.Index(fields=["student", "plan_date"])]

    def clean(self):
        if self.student.organization_id != self.organization_id:
            raise ValidationError("Cross-organization study plan is forbidden")
        if (self.time_from is None) != (self.time_to is None):
            raise ValidationError("time_from and time_to must be set together")
        if self.time_from and self.time_to and self.time_to <= self.time_from:
            raise ValidationError("time_to must be after time_from")

    @staticmethod
    def _fa(value) -> str:
        return str(value).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))

    @property
    def duration_label(self) -> str:
        hours, minutes = divmod(int(self.duration_minutes), 60)
        if hours == 0:
            return "نیم ساعت" if minutes == 30 else f"{self._fa(minutes)} دقیقه"
        label = f"{self._fa(hours)} ساعت"
        if minutes == 30:
            return label + " و نیم"
        if minutes:
            return label + f" و {self._fa(minutes)} دقیقه"
        return label

    @property
    def time_range_label(self) -> str:
        if not (self.time_from and self.time_to):
            return ""
        return f"{self._fa(self.time_from.strftime('%H:%M'))} تا {self._fa(self.time_to.strftime('%H:%M'))}"

    @property
    def reported_study_hours_input(self) -> str:
        """Value shown back in the student's «چند ساعت خواندی؟» box (e.g. 1.5)."""
        if self.reported_study_minutes is None:
            return ""
        hours = self.reported_study_minutes / 60
        return f"{hours:.2f}".rstrip("0").rstrip(".")

    @property
    def reported_study_label(self) -> str:
        if self.reported_study_minutes is None:
            return ""
        hours, minutes = divmod(int(self.reported_study_minutes), 60)
        if hours == 0:
            return "نیم ساعت" if minutes == 30 else (f"{self._fa(minutes)} دقیقه" if minutes else "۰ ساعت")
        label = f"{self._fa(hours)} ساعت"
        if minutes == 30:
            return label + " و نیم"
        return label + (f" و {self._fa(minutes)} دقیقه" if minutes else "")


class StudyPlanFeedback(TimestampedModel):
    """ایراد/بازخورد مشاور ناظر روی یک ردیف از برنامهٔ مطالعاتی.

    Flow: the supervisor writes the flaws of a plan item -> the item's counselor
    sees them -> the counselor confirms («تأیید») them -> the confirmation is
    shown back to the supervisor. Every step is timestamped: ``created_at``
    (written) and ``acknowledged_at`` (confirmed). A plan item can collect
    several feedbacks over time, so the history is kept. Never shown to the
    student.
    """

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="study_plan_feedbacks")
    item = models.ForeignKey(StudyPlanItem, on_delete=models.CASCADE, related_name="feedbacks")
    supervisor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="study_plan_feedbacks")
    text = models.TextField(help_text="Flaws of this plan item, written by the supervising counselor")
    solution = models.TextField(blank=True, default="", help_text="Suggested fix for the flaws, written by the supervising counselor")
    acknowledged_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="acknowledged_study_plan_feedbacks")
    acknowledged_at = models.DateTimeField(null=True, blank=True, help_text="When the counselor confirmed this feedback")

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [models.Index(fields=["item", "created_at"])]

    def clean(self):
        if self.item.organization_id != self.organization_id:
            raise ValidationError("Cross-organization study plan feedback is forbidden")

    @property
    def is_acknowledged(self) -> bool:
        return self.acknowledged_at is not None


class UserProfile(models.Model):
    """Self-service profile extras (photo, goal). Kept out of ``User`` /
    ``StudentProfile`` so those frozen, reviewed declarations stay untouched."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile_extra")
    avatar = models.CharField(max_length=120, blank=True, help_text="File name inside MEDIA_ROOT/avatars")
    avatar_updated_at = models.DateTimeField(null=True, blank=True)
    goal = models.CharField(max_length=300, blank=True)
    field_of_study = models.CharField(max_length=40, blank=True, help_text="رشتهٔ تحصیلی دانش‌آموز (ریاضی، تجربی، انسانی، …)")
    plan_disabled = models.BooleanField(default=False, help_text="Counselors only: study-plan feature removed (exams only) for this counselor and their students")
    seminar_access = models.BooleanField(default=False, help_text="Counselors/supervisors: may add and manage seminars (granted by the technical admin)")
    assessment_builder_access = models.BooleanField(default=False, help_text="Staff: may create and edit their own psychological assessments (granted by the technical admin)")
    sms_access = models.BooleanField(default=False, help_text="Counselors/supervisors: may send SMS to their students from the SMS panel (granted by the technical admin)")
    panel = models.CharField(max_length=20, blank=True, default="", help_text="Counselors only: panel variant (empty = standard counselor panel; see webui/panels.py)")
    scanner_creator_access = models.BooleanField(default=False, help_text="Counselors/supervisors: may create (only) conference scanner accounts (granted by the technical admin)")
    scanner_owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+", help_text="For scanner accounts: the staff member who created it")
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"profile:{self.user_id}"


class Seminar(TimestampedModel):
    """سمینار: توسط مدیر فنی یا مشاورِ دارای «دسترسی افزودن سمینار» ساخته می‌شود.
    ``form_fields`` طراحی فرم ثبت‌نام (فهرست فیلدها) است."""

    class Mode(models.TextChoices):
        IN_PERSON = "in_person", "حضوری"
        ONLINE = "online", "آنلاین"

    class Status(models.TextChoices):
        DRAFT = "draft", "پیش‌نویس"
        PUBLISHED = "published", "منتشرشده"

    class Kind(models.TextChoices):
        SEMINAR = "seminar", "سمینار"
        CONFERENCE = "conference", "همایش"

    kind = models.CharField(max_length=12, choices=Kind.choices, default=Kind.SEMINAR)
    title = models.CharField(max_length=200, blank=True)
    description = models.TextField(max_length=1000, blank=True)
    speaker = models.CharField(max_length=200, blank=True)
    grades = models.CharField(max_length=200, blank=True, help_text="Comma separated grade names")
    event_date = models.DateField(null=True, blank=True)
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    mode = models.CharField(max_length=10, choices=Mode.choices, default=Mode.IN_PERSON)
    location = models.CharField(max_length=300, blank=True)
    capacity = models.PositiveIntegerField(default=50)
    registration_deadline = models.DateField(null=True, blank=True)
    poster = models.CharField(max_length=120, blank=True, help_text="File name inside MEDIA_ROOT/seminars")
    form_fields = models.JSONField(default=list, blank=True)
    # هزینه (اختیاری): اگر فعال باشد مبلغ به تومان و شماره کارت و/یا عکس کارت نمایش داده می‌شود
    is_paid = models.BooleanField(default=False)
    fee_amount = models.PositiveBigIntegerField(default=0, help_text="Fee in Toman")
    card_number = models.CharField(max_length=16, blank=True, help_text="16 digits, no spaces")
    card_holder = models.CharField(max_length=120, blank=True)
    card_image = models.CharField(max_length=120, blank=True, help_text="File name inside MEDIA_ROOT/seminars/cards")
    # آزمون اختیاری سمینار: بعد از ثبت‌نام، با لینک اختصاصی و پس از «فعال‌سازی» توسط مسئول سمینار انجام می‌شود
    test = models.ForeignKey("Test", null=True, blank=True, on_delete=models.SET_NULL, related_name="seminars")
    test_enabled = models.BooleanField(default=False)
    # برای دانش‌آموز/ثبت‌نام‌کننده: بارگذاری فیش و انجام آزمون اجباری باشد یا اختیاری
    receipt_required = models.BooleanField(default=False)
    test_required = models.BooleanField(default=False)
    # پیامک خودکار (اختیاری): {"enabled": bool, "events": {"registered": {"on": bool, "text": str}, "approved": {...}, "exam_done": {...}}}
    sms_auto = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="seminars_created")

    class Meta:
        ordering = ["-event_date", "-created_at"]

    @property
    def grade_list(self):
        return [g for g in self.grades.split(",") if g]

    @property
    def card_number_display(self):
        n = self.card_number or ""
        return " ".join(n[i:i + 4] for i in range(0, len(n), 4))

    # نام بانک از روی ۶ رقم اول کارت (BIN)؛ اگر شناخته نشد خالی برمی‌گردد
    _BANK_BINS = {
        "603799": "بانک ملی", "589210": "بانک سپه", "627648": "بانک توسعه صادرات", "627961": "بانک صنعت و معدن",
        "603770": "بانک کشاورزی", "639217": "بانک کشاورزی", "628023": "بانک مسکن", "627760": "پست بانک",
        "502908": "بانک توسعه تعاون", "627412": "بانک اقتصاد نوین", "622106": "بانک پارسیان", "627884": "بانک پارسیان",
        "639194": "بانک پارسیان", "502229": "بانک پاسارگاد", "639347": "بانک پاسارگاد", "627353": "بانک تجارت",
        "585983": "بانک تجارت", "610433": "بانک ملت", "991975": "بانک ملت", "589463": "بانک رفاه",
        "627488": "بانک کارآفرین", "621986": "بانک سامان", "639346": "بانک سینا", "639607": "بانک سرمایه",
        "502806": "بانک شهر", "504706": "بانک شهر", "603769": "بانک صادرات", "636214": "بانک آینده",
        "505785": "بانک ایران زمین", "636949": "بانک حکمت", "505416": "بانک گردشگری", "606373": "بانک قرض‌الحسنه مهر",
        "639599": "بانک قوامین", "628157": "موسسه اعتباری توسعه", "504172": "بانک رسالت", "507677": "موسسه اعتباری نور",
    }

    @property
    def card_bank(self):
        return self._BANK_BINS.get((self.card_number or "")[:6], "")

    def __str__(self):
        return self.title or f"سمینار #{self.pk}"


class DiscountCode(TimestampedModel):
    """کدهای تخفیف کاربر غیر دانش‌آموز: یک کد پیش‌فرض (از نام کاربر، ۱۰۰٪) + هر تعداد کد اضافه؛ درصد و متن کد قابل ویرایش است."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="discount_codes")
    code = models.CharField(max_length=80, unique=True)
    percent = models.PositiveSmallIntegerField(default=100, help_text="1-100")
    is_default = models.BooleanField(default=False)

    class Meta:
        ordering = ["-is_default", "id"]

    def __str__(self):
        return f"{self.code} ({self.percent}%)"


class SeminarRegistration(TimestampedModel):
    """ثبت‌نام یک نفر در سمینار. برای سمینار پولی، فیش واریزی الزامی است و تا تأیید مسئول «در انتظار تأیید» می‌ماند."""

    class Status(models.TextChoices):
        PENDING = "pending", "در انتظار تأیید"
        APPROVED = "approved", "تأییدشده"
        REJECTED = "rejected", "ردشده"

    seminar = models.ForeignKey(Seminar, on_delete=models.CASCADE, related_name="registrations")
    answers = models.JSONField(default=list, blank=True, help_text="[{label, value}]")
    receipt = models.CharField(max_length=120, blank=True, help_text="File name inside MEDIA_ROOT/seminars/receipts")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    # فقط برای سمینارهای دارای آزمون: برای ورود دوبارهٔ ثبت‌نام‌کننده به آزمون
    national_id = models.CharField(max_length=10, blank=True)
    phone = models.CharField(max_length=11, blank=True)
    # رویدادهای پیامک خودکاری که برای این ثبت‌نام فرستاده شده (برای جلوگیری از ارسال تکراری)
    sms_sent = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["seminar", "national_id"], condition=~models.Q(national_id=""), name="uniq_seminar_national_id"),
        ]

    @property
    def tracking_code(self):
        return f"SM{self.seminar_id:03d}-{self.pk:05d}"

    def __str__(self):
        return f"{self.seminar_id}:{self.pk}"


class SeminarAttempt(TimestampedModel):
    """آزمونِ یک ثبت‌نام‌کنندهٔ سمینار (بدون حساب کاربری؛ جدا از TestAssignment/TestAttempt دانش‌آموزان).
    ``execution_snapshot`` تعریف آزمون در لحظهٔ شروع است و پس از ثبت نهایی تغییر نمی‌کند."""

    registration = models.OneToOneField(SeminarRegistration, on_delete=models.CASCADE, related_name="test_attempt")
    test_version = models.ForeignKey(TestVersion, on_delete=models.PROTECT, related_name="seminar_attempts")
    execution_snapshot = models.JSONField(default=dict)
    responses = models.JSONField(default=dict, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    total_score = models.IntegerField(null=True, blank=True)
    subscale_scores = models.JSONField(default=list, blank=True)

    def __str__(self):
        return f"seminar-test — {self.registration_id}"


class Course(TimestampedModel):
    """دورهٔ آموزشی ویدیویی (مثل کورسرا). توسط مدیر فنی/مشاور/ناظر ساخته می‌شود."""

    title = models.CharField(max_length=200)
    description = models.TextField(max_length=1500, blank=True)
    cover = models.CharField(max_length=120, blank=True, help_text="File name inside MEDIA_ROOT/courses/covers")
    is_published = models.BooleanField(default=False)
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="courses", null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="courses_created")

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


class CourseVideo(TimestampedModel):
    """یک جلسهٔ ویدیویی + آزمون پایان جلسه. ``questions``: [{text, options, correct, explanation}]."""

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="videos")
    position = models.PositiveIntegerField(default=1)
    title = models.CharField(max_length=200)
    description = models.TextField(max_length=1000, blank=True)
    video_file = models.CharField(max_length=120, blank=True, help_text="File name inside MEDIA_ROOT/courses/videos")
    duration_seconds = models.PositiveIntegerField(default=0)
    points = models.PositiveIntegerField(default=100)
    pass_percent = models.PositiveSmallIntegerField(default=70)
    questions = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return self.title


class CourseProgress(TimestampedModel):
    """پیشرفت یک دانش‌آموز در یک ویدیو: تماشا، تلاش‌های آزمون، قبولی و امتیاز."""

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="course_progress")
    video = models.ForeignKey(CourseVideo, on_delete=models.CASCADE, related_name="progress")
    unlocked_at = models.DateTimeField(default=timezone.now)
    watched_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveIntegerField(default=0)
    best_score = models.PositiveSmallIntegerField(default=0)
    last_score = models.PositiveSmallIntegerField(default=0)
    passed_at = models.DateTimeField(null=True, blank=True)
    bonus_points = models.PositiveIntegerField(default=0)
    points = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["student", "video"], name="uniq_course_progress")]

    def __str__(self):
        return f"{self.student_id}:{self.video_id}"


class TeamMember(TimestampedModel):
    """کارت مشاور در صفحهٔ معرفی (لندینگ). عکس: مسیر static (img/...) یا نام فایل در MEDIA_ROOT/team."""

    name = models.CharField(max_length=120)
    role = models.CharField(max_length=160, blank=True)
    edu = models.CharField(max_length=200, blank=True)
    extra = models.JSONField(default=list, blank=True)
    photo = models.CharField(max_length=120, blank=True)
    position = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return self.name


class Honoree(TimestampedModel):
    """قبولی کنکور در صفحهٔ معرفی (لندینگ): نام + رشته و دانشگاه.

    in_cylinder=True یعنی در استوانهٔ چرخان نمایش داده شود؛ در غیر این صورت در بخش «قبولی‌های دیگر».
    """

    name = models.CharField(max_length=120)
    major = models.CharField(max_length=200, blank=True)
    in_cylinder = models.BooleanField(default=True)
    position = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return self.name


class PageGuide(TimestampedModel):
    """راهنمای آموزشیِ یک صفحه: وقتی کاربر وارد آن صفحه می‌شود مرحله‌به‌مرحله می‌بیند چه کار کند.

    * path: آدرس صفحه؛ «*» جایگزین هر تکه است (مثلاً ``/counselor/quizzes/upload/*/edit``).
    * roles: لیست نقش‌های هدف؛ خالی = همهٔ کاربران وارد‌شده.
    * version: با «نمایش دوباره برای همه» بالا می‌رود؛ کسانی که نسخهٔ قبل را دیده‌اند دوباره می‌بینند.
    """

    title = models.CharField(max_length=200)
    path = models.CharField(max_length=200, db_index=True)
    roles = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)
    auto_show = models.BooleanField(default=True, help_text="بار اول ورود خودکار نمایش داده شود")
    version = models.PositiveIntegerField(default=1)
    position = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return f"{self.title} ({self.path})"


class PageGuideStep(TimestampedModel):
    guide = models.ForeignKey(PageGuide, on_delete=models.CASCADE, related_name="steps")
    position = models.PositiveIntegerField(default=1)
    title = models.CharField(max_length=120, blank=True)
    body = models.TextField()
    target = models.CharField(max_length=200, blank=True, help_text="انتخابگر CSS بخشی از صفحه که باید هایلایت شود (اختیاری)")

    class Meta:
        ordering = ["position", "id"]


class PageGuideSeen(TimestampedModel):
    guide = models.ForeignKey(PageGuide, on_delete=models.CASCADE, related_name="seen")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="guides_seen")
    version = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["guide", "user"], name="uniq_guide_seen_user")]


class SmsMessage(TimestampedModel):
    """یک ارسال پیامک گروهی از «پنل پیامک»: متن، فرستنده و شمارندهٔ نتیجه.

    فرستنده و گیرنده با SET_NULL نگه داشته می‌شوند (به‌علاوهٔ نام/شمارهٔ ثبت‌شده)
    تا حذف یک حساب کاربری، سابقهٔ ارسال را از بین نبرد و حذف کاربر را هم مسدود نکند.
    """

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="sms_messages", null=True, blank=True)
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="sms_sent", null=True, blank=True)
    sender_name = models.CharField(max_length=200, blank=True)
    body = models.TextField()
    segments = models.PositiveSmallIntegerField(default=1)
    provider = models.CharField(max_length=30, blank=True)
    total_count = models.PositiveIntegerField(default=0)
    sent_count = models.PositiveIntegerField(default=0)
    failed_count = models.PositiveIntegerField(default=0)
    # تأیید پیش از ارسال: "" = بدون نیاز به تأیید، pending / approved / rejected
    approval_status = models.CharField(max_length=10, blank=True, default="")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="sms_decided", null=True, blank=True)
    approver_name = models.CharField(max_length=200, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    reject_reason = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    @property
    def status(self) -> str:
        if self.approval_status == "pending":
            return "pending"
        if self.approval_status == "rejected":
            return "rejected"
        if self.total_count and self.sent_count == 0:
            return "failed"
        if self.failed_count:
            return "partial"
        return "sent"

    @property
    def status_label(self) -> str:
        return {"sent": "ارسال شد", "partial": "ارسال ناقص", "failed": "ناموفق",
                "pending": "در انتظار تأیید", "rejected": "رد شد"}[self.status]

    def __str__(self):
        return f"sms:{self.pk}"


class SmsRecipient(models.Model):
    """نتیجهٔ ارسال یک پیامک برای یک دانش‌آموز."""

    class Status(models.TextChoices):
        SENT = "SENT", "ارسال شد"
        FAILED = "FAILED", "ناموفق"
        PENDING = "PENDING", "در انتظار تأیید"

    message = models.ForeignKey(SmsMessage, on_delete=models.CASCADE, related_name="recipients")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="sms_received", null=True, blank=True)
    name = models.CharField(max_length=200, blank=True)
    phone = models.CharField(max_length=64, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.SENT)
    error = models.CharField(max_length=300, blank=True)
    provider_message_id = models.CharField(max_length=64, blank=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"sms-recipient:{self.pk}"


class ConsultationSession(TimestampedModel):
    """جلسهٔ مشاورهٔ یک دانش‌آموز و گزارش آن.

    The counselor schedules the session and, afterwards, records the report
    (summary / strengths / challenges / next goals / follow-ups). Access always
    goes through the student's *current* counselor (``student_scope_for``), so
    after a transfer the previous counselor loses access. ``private_note`` is
    never shown to the student; the rest of the report is shown to the student
    only when ``share_with_student`` is switched on.
    """

    class Status(models.TextChoices):
        SCHEDULED = "SCHEDULED", "برنامه‌ریزی‌شده"
        HELD = "HELD", "برگزار شد"
        CANCELLED = "CANCELLED", "لغو شد"

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="consultation_sessions")
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name="consultation_sessions")
    counselor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="consultation_sessions")
    scheduled_at = models.DateTimeField()
    duration_minutes = models.PositiveSmallIntegerField(default=45)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.SCHEDULED)
    summary = models.TextField(blank=True, default="")
    strengths = models.TextField(blank=True, default="")
    challenges = models.TextField(blank=True, default="")
    next_goals = models.TextField(blank=True, default="")
    follow_up_actions = models.TextField(blank=True, default="")
    private_note = models.TextField(blank=True, default="", help_text="Counselor-only note, never shown to the student")
    share_with_student = models.BooleanField(default=False)
    reported_at = models.DateTimeField(null=True, blank=True, help_text="When the session report was first saved")

    class Meta:
        ordering = ["-scheduled_at", "-id"]
        indexes = [
            models.Index(fields=["organization", "counselor", "scheduled_at"], name="platform_co_organiz_8a1f0c_idx"),
            models.Index(fields=["student", "scheduled_at"], name="platform_co_student_5d2e7b_idx"),
        ]

    def clean(self):
        if self.student.organization_id != self.organization_id:
            raise ValidationError("Cross-organization consultation session is forbidden")

    @property
    def has_report(self) -> bool:
        return self.reported_at is not None


class AcademicQuiz(TimestampedModel):
    """آزمون درسی آنلاین که مشاور می‌سازد؛ سوالات روی quiz24.ir ساخته و برگزار می‌شوند.

    Only metadata + the exam code live here. Questions, the exam page and the
    scoring stay on quiz24 (see ``webui/quiz24.py``).
    """

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "فعال"
        ARCHIVED = "ARCHIVED", "بایگانی‌شده"

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="academic_quizzes")
    counselor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="academic_quizzes")
    title = models.CharField(max_length=200)
    exam_code = models.CharField(max_length=32, help_text="Exam code returned by quiz24 createOnlineExam")
    grade_id = models.PositiveIntegerField()
    grade_name = models.CharField(max_length=120, blank=True)
    course_id = models.PositiveIntegerField()
    course_name = models.CharField(max_length=160, blank=True)
    scope_text = models.CharField(max_length=500, blank=True, help_text="Human-readable chapters/topics summary")
    easy_count = models.PositiveSmallIntegerField(default=0)
    medium_count = models.PositiveSmallIntegerField(default=0)
    hard_count = models.PositiveSmallIntegerField(default=0)
    very_hard_count = models.PositiveSmallIntegerField(default=0)
    exam_minutes = models.PositiveSmallIntegerField(default=30)
    negative_score = models.BooleanField(default=False)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["organization", "counselor", "status"], name="platform_co_aq_org_cn_st_idx")]

    @property
    def question_count(self) -> int:
        return self.easy_count + self.medium_count + self.hard_count + self.very_hard_count

    def window_state(self, now=None) -> str:
        """'upcoming' | 'open' | 'closed' according to the optional time window."""
        now = now or timezone.now()
        if self.starts_at and now < self.starts_at:
            return "upcoming"
        if self.ends_at and now > self.ends_at:
            return "closed"
        return "open"

    def __str__(self):
        return self.title


class AcademicQuizAssignment(TimestampedModel):
    class Status(models.TextChoices):
        ASSIGNED = "ASSIGNED", "شروع‌نشده"
        STARTED = "STARTED", "در حال برگزاری"
        COMPLETED = "COMPLETED", "پایان‌یافته"

    quiz = models.ForeignKey(AcademicQuiz, on_delete=models.CASCADE, related_name="assignments")
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name="academic_quiz_assignments")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ASSIGNED)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    score = models.FloatField(null=True, blank=True)
    result = models.JSONField(null=True, blank=True, help_text="Last karname payload fetched from quiz24")
    synced_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [models.UniqueConstraint(fields=["quiz", "student"], name="unique_academic_quiz_student")]
        indexes = [models.Index(fields=["student", "status"], name="platform_co_aqa_st_status_idx")]


class UploadedExam(TimestampedModel):
    """آزمون درسی که مشاور از روی فایل (PDF/عکس) سوالات و کلید پاسخ ساخته است.

    سوالات همان صفحه‌های فایل آپلودشده‌اند و دانش‌آموز روی پاسخ‌برگ آنلاین گزینه می‌زند؛
    تصحیح با ``answer_key`` انجام می‌شود (webui/upload_quiz.py).
    """

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "پیش‌نویس"
        ACTIVE = "ACTIVE", "فعال"
        ARCHIVED = "ARCHIVED", "بایگانی‌شده"

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="uploaded_exams")
    counselor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="uploaded_exams")
    title = models.CharField(max_length=200, blank=True)
    course_name = models.CharField(max_length=160, blank=True)
    sections = models.JSONField(
        default=list, blank=True,
        help_text='Lessons inside one exam, in question order: [{"name": "ریاضی", "count": 20}, ...]; empty = single lesson',
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    question_count = models.PositiveSmallIntegerField(default=0)
    choice_count = models.PositiveSmallIntegerField(default=4)
    answer_key = models.JSONField(default=list, blank=True, help_text="Correct choice (1..choice_count) per question; 0 = question is void")
    negative_score = models.BooleanField(default=False)
    exam_minutes = models.PositiveSmallIntegerField(default=60)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    show_answers = models.BooleanField(default=True, help_text="After finishing, the student sees the key and the uploaded solution files")

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["organization", "counselor", "status"], name="platform_co_ue_org_cn_st_idx")]

    def window_state(self, now=None) -> str:
        now = now or timezone.now()
        if self.starts_at and now < self.starts_at:
            return "upcoming"
        if self.ends_at and now > self.ends_at:
            return "closed"
        return "open"

    def __str__(self):
        return self.title or f"آزمون #{self.pk}"


class UploadedExamFile(TimestampedModel):
    class Kind(models.TextChoices):
        QUESTIONS = "QUESTIONS", "سوالات"
        ANSWERS = "ANSWERS", "پاسخ‌نامه"

    exam = models.ForeignKey(UploadedExam, on_delete=models.CASCADE, related_name="files")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    position = models.PositiveSmallIntegerField(default=0)
    section = models.PositiveSmallIntegerField(default=0, help_text="1-based lesson index this file belongs to; 0 = the whole exam")
    stored_name = models.CharField(max_length=80)
    original_name = models.CharField(max_length=200, blank=True)
    content_type = models.CharField(max_length=40)

    class Meta:
        ordering = ["kind", "position", "id"]

    @property
    def is_pdf(self) -> bool:
        return self.content_type == "application/pdf"


class UploadedExamAssignment(TimestampedModel):
    class Status(models.TextChoices):
        ASSIGNED = "ASSIGNED", "شروع‌نشده"
        STARTED = "STARTED", "در حال برگزاری"
        COMPLETED = "COMPLETED", "پایان‌یافته"

    exam = models.ForeignKey(UploadedExam, on_delete=models.CASCADE, related_name="assignments")
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name="uploaded_exam_assignments")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ASSIGNED)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    answers = models.JSONField(default=dict, blank=True, help_text="{question_number: chosen_option}")
    correct_count = models.PositiveSmallIntegerField(default=0)
    wrong_count = models.PositiveSmallIntegerField(default=0)
    blank_count = models.PositiveSmallIntegerField(default=0)
    score = models.FloatField(null=True, blank=True, help_text="Percent, may be negative with negative marking")

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [models.UniqueConstraint(fields=["exam", "student"], name="unique_uploaded_exam_student")]
        indexes = [models.Index(fields=["student", "status"], name="platform_co_uea_st_status_idx")]


class UploadedExamQuestion(TimestampedModel):
    """یک سوال متنیِ چندگزینه‌ای از «آزمون از روی فایل» (استخراج‌شده از فایل/متن و اصلاح‌شده توسط مشاور)."""

    exam = models.ForeignKey(UploadedExam, on_delete=models.CASCADE, related_name="questions")
    number = models.PositiveSmallIntegerField()
    text = models.TextField(max_length=4000)
    options = models.JSONField(default=list, help_text="List of option strings (2..6)")
    correct = models.PositiveSmallIntegerField(default=0, help_text="1-based correct option; 0 = void question")
    image_name = models.CharField(max_length=80, blank=True, help_text="Cropped question image (image mode); options are then just numbered labels")

    class Meta:
        ordering = ["number"]
        constraints = [models.UniqueConstraint(fields=["exam", "number"], name="unique_uploaded_exam_question_no")]
