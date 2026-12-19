"""Frozen model declarations used only to build migration 0001 state.

Do not import this module from runtime application code. The alternate app label
prevents these declarations from registering over the live platform models.
"""
from __future__ import annotations
import uuid
from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone
from platform_core.managers import UserManager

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

    class Meta:
        app_label = 'platform_core_initial'

class User(AbstractUser, TimestampedModel):

    class Role(models.TextChoices):
        STUDENT = ('STUDENT', 'دانش\u200cآموز')
        COUNSELOR = ('COUNSELOR', 'مشاور')
        SUPERVISOR = ('SUPERVISOR', 'مشاور ناظر')
        TECH_ADMIN = ('TECH_ADMIN', 'مدیر فنی')
        PSYCHOMETRIC_APPROVER = ('PSYCHOMETRIC_APPROVER', 'تأییدکننده روان\u200cسنجی')
    email = models.EmailField(unique=True)
    name = models.CharField(max_length=200)
    role = models.CharField(max_length=32, choices=Role.choices)
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name='users', null=True, blank=True)
    is_disabled = models.BooleanField(default=False)
    result_content_permission = models.BooleanField(default=False, help_text='Explicit exceptional access for technical administrators')
    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['name', 'role']
    objects = UserManager()

    def save(self, *args, **kwargs):
        if self.result_content_permission and self.role != self.Role.TECH_ADMIN:
            raise ValidationError('Exceptional result-content permission is restricted to technical administrators')
        self.email = self.email.lower().strip()
        self.username = self.email
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name or self.email

    class Meta:
        app_label = 'platform_core_initial'

class Role(TimestampedModel):
    code = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)

    class Meta:
        app_label = 'platform_core_initial'

class Permission(TimestampedModel):
    code = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)

    class Meta:
        app_label = 'platform_core_initial'

class UserRole(TimestampedModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='role_links')
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name='user_links')
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='user_role_links')
    assigned_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='assigned_role_links', null=True, blank=True)
    valid_from = models.DateTimeField(default=timezone.now)
    valid_to = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['user', 'role', 'organization'], condition=Q(is_active=True), name='unique_active_user_role')]
        app_label = 'platform_core_initial'

class SupervisorCounselorRelation(TimestampedModel):

    class Status(models.TextChoices):
        ACTIVE = ('ACTIVE', 'فعال')
        ENDED = ('ENDED', 'پایان\u200cیافته')
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name='supervisor_counselor_relations')
    supervisor = models.ForeignKey(User, on_delete=models.PROTECT, related_name='supervised_counselor_relations')
    counselor = models.ForeignKey(User, on_delete=models.PROTECT, related_name='supervisor_relations')
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    valid_from = models.DateTimeField(default=timezone.now)
    valid_to = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='created_supervisor_links', null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['organization', 'counselor'], condition=Q(status='ACTIVE', valid_to__isnull=True), name='one_active_supervisor_per_counselor')]
        indexes = [models.Index(fields=['organization', 'supervisor', 'status']), models.Index(fields=['organization', 'counselor', 'status'])]
        app_label = 'platform_core_initial'

    def clean(self):
        if self.supervisor.role != User.Role.SUPERVISOR or self.counselor.role != User.Role.COUNSELOR:
            raise ValidationError('Invalid supervisor/counselor role relation')
        if self.supervisor.organization_id != self.organization_id or self.counselor.organization_id != self.organization_id:
            raise ValidationError('Cross-organization relation is forbidden')

class StudentProfile(TimestampedModel):

    class Gender(models.TextChoices):
        FEMALE = ('FEMALE', 'زن')
        MALE = ('MALE', 'مرد')
        UNSPECIFIED = ('UNSPECIFIED', 'ثبت\u200cنشده')
    user = models.OneToOneField(User, on_delete=models.PROTECT, related_name='student_profile')
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name='student_profiles')
    student_code = models.CharField(max_length=64)
    grade_level = models.CharField(max_length=80, blank=True)
    school_or_center = models.CharField(max_length=200, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=16, choices=Gender.choices, default=Gender.UNSPECIFIED)
    account_status = models.CharField(max_length=20, default='ACTIVE')
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='created_student_profiles', null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['organization', 'student_code'], name='unique_student_code_per_org')]
        app_label = 'platform_core_initial'

    def clean(self):
        if self.user.role != User.Role.STUDENT:
            raise ValidationError('StudentProfile user must have STUDENT role')
        if self.user.organization_id != self.organization_id:
            raise ValidationError('Cross-organization student profile is forbidden')

class CounselorStudentRelation(TimestampedModel):

    class Status(models.TextChoices):
        ACTIVE = ('ACTIVE', 'فعال')
        ENDED = ('ENDED', 'پایان\u200cیافته')
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name='counselor_student_relations')
    counselor = models.ForeignKey(User, on_delete=models.PROTECT, related_name='student_relations')
    student = models.ForeignKey(StudentProfile, on_delete=models.PROTECT, related_name='counselor_relations')
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    valid_from = models.DateTimeField(default=timezone.now)
    valid_to = models.DateTimeField(null=True, blank=True)
    transfer_reason = models.TextField(blank=True)
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='created_counselor_student_links', null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['organization', 'student'], condition=Q(status='ACTIVE', valid_to__isnull=True), name='one_active_counselor_per_student')]
        indexes = [models.Index(fields=['organization', 'counselor', 'status']), models.Index(fields=['organization', 'student', 'status'])]
        app_label = 'platform_core_initial'

    def clean(self):
        if self.counselor.role != User.Role.COUNSELOR:
            raise ValidationError('Counselor relation requires COUNSELOR role')
        if self.organization_id != self.counselor.organization_id or self.organization_id != self.student.organization_id:
            raise ValidationError('Cross-organization relation is forbidden')

class Test(TimestampedModel):
    code = models.CharField(max_length=100, unique=True)
    title = models.CharField(max_length=300)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='created_tests', null=True, blank=True)

    def __str__(self):
        return self.title

    class Meta:
        app_label = 'platform_core_initial'

class TestVersion(TimestampedModel):

    class Status(models.TextChoices):
        DRAFT = ('DRAFT', 'پیش\u200cنویس')
        NEEDS_EXPERT_REVIEW = ('NEEDS_EXPERT_REVIEW', 'نیازمند بررسی متخصص')
        VERIFIED = ('VERIFIED', 'تأییدشده')
        PUBLISHED = ('PUBLISHED', 'منتشرشده')
        RETIRED = ('RETIRED', 'بازنشسته')
    test = models.ForeignKey(Test, on_delete=models.PROTECT, related_name='versions')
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
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='created_test_versions', null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['test', 'version'], name='unique_test_version')]
        indexes = [models.Index(fields=['status', 'published_at'])]
        app_label = 'platform_core_initial'

    @property
    def assignable(self):
        if self.status != self.Status.PUBLISHED or not self.pk:
            return False
        return self.approvals.filter(decision='PUBLISHED', assessment_version_hash=self.definition_hash, scoring_rule_hash=self.scoring_hash).exists()

    def save(self, *args, **kwargs):
        if self.pk:
            previous = TestVersion.objects.filter(pk=self.pk).first()
            if previous and previous.status == self.Status.RETIRED and (self.status != self.Status.RETIRED):
                raise ValidationError('Retired assessment versions cannot be reactivated')
            if previous and previous.status == self.Status.PUBLISHED and (self.status not in {self.Status.PUBLISHED, self.Status.RETIRED}):
                raise ValidationError('Published assessment versions may only remain published or be retired')
            if previous and previous.status in {self.Status.PUBLISHED, self.Status.RETIRED}:
                immutable_changed = previous.definition_hash != self.definition_hash or previous.scoring_hash != self.scoring_hash or previous.definition_json != self.definition_json or (previous.version != self.version)
                if immutable_changed:
                    raise ValidationError('Published assessment definitions are immutable; create a new version')
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.status in {self.Status.PUBLISHED, self.Status.RETIRED}:
            raise ValidationError('Published or retired assessment versions cannot be deleted')
        return super().delete(*args, **kwargs)

class PublishedDefinitionChild:
    """Prevent normalized scoring-definition records changing after publication."""

    def get_test_version(self):
        raise NotImplementedError

    def save(self, *args, **kwargs):
        version = self.get_test_version()
        if version.status in {TestVersion.Status.PUBLISHED, TestVersion.Status.RETIRED}:
            raise ValidationError('Published assessment definition records are immutable')
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        version = self.get_test_version()
        if version.status in {TestVersion.Status.PUBLISHED, TestVersion.Status.RETIRED}:
            raise ValidationError('Published assessment definition records are immutable')
        return super().delete(*args, **kwargs)

class TestOptionSet(PublishedDefinitionChild, TimestampedModel):
    test_version = models.ForeignKey(TestVersion, on_delete=models.CASCADE, related_name='option_sets')
    name = models.CharField(max_length=120, default='default')
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='created_option_sets', null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['test_version', 'name'], name='unique_option_set_name')]
        app_label = 'platform_core_initial'

    def get_test_version(self):
        return self.test_version

class TestItem(PublishedDefinitionChild, TimestampedModel):
    test_version = models.ForeignKey(TestVersion, on_delete=models.CASCADE, related_name='items')
    option_set = models.ForeignKey(TestOptionSet, on_delete=models.PROTECT, related_name='items')
    number = models.PositiveIntegerField()
    text = models.TextField()
    required = models.BooleanField(default=True)
    is_reverse = models.BooleanField(default=False)
    source_page = models.CharField(max_length=40, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='created_test_items', null=True, blank=True)

    class Meta:
        ordering = ['number']
        constraints = [models.UniqueConstraint(fields=['test_version', 'number'], name='unique_item_number_per_version')]
        app_label = 'platform_core_initial'

    def get_test_version(self):
        return self.test_version

class TestOption(PublishedDefinitionChild, TimestampedModel):
    option_set = models.ForeignKey(TestOptionSet, on_delete=models.CASCADE, related_name='options')
    value = models.CharField(max_length=50)
    label = models.CharField(max_length=300)
    score = models.IntegerField()
    order = models.PositiveIntegerField()
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='created_test_options', null=True, blank=True)

    class Meta:
        ordering = ['order']
        constraints = [models.UniqueConstraint(fields=['option_set', 'value'], name='unique_option_value_per_set'), models.UniqueConstraint(fields=['option_set', 'order'], name='unique_option_order_per_set')]
        app_label = 'platform_core_initial'

    def get_test_version(self):
        return self.option_set.test_version

class TestSubscale(PublishedDefinitionChild, TimestampedModel):
    test_version = models.ForeignKey(TestVersion, on_delete=models.CASCADE, related_name='subscales')
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=100)
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='created_test_subscales', null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['test_version', 'code'], name='unique_subscale_code')]
        app_label = 'platform_core_initial'

    def get_test_version(self):
        return self.test_version

class TestSubscaleItem(PublishedDefinitionChild, TimestampedModel):
    subscale = models.ForeignKey(TestSubscale, on_delete=models.CASCADE, related_name='item_links')
    item = models.ForeignKey(TestItem, on_delete=models.CASCADE, related_name='subscale_links')
    weight = models.IntegerField(default=1)
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='created_subscale_item_links', null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['subscale', 'item'], name='unique_subscale_item')]
        app_label = 'platform_core_initial'

    def get_test_version(self):
        return self.subscale.test_version

class ScoringRule(PublishedDefinitionChild, TimestampedModel):
    test_version = models.ForeignKey(TestVersion, on_delete=models.CASCADE, related_name='scoring_rules')
    rule_id = models.CharField(max_length=100)
    rule_type = models.CharField(max_length=60)
    config = models.JSONField(default=dict)
    source_page = models.CharField(max_length=40, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='created_scoring_rules', null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['test_version', 'rule_id'], name='unique_scoring_rule_id')]
        app_label = 'platform_core_initial'

    def get_test_version(self):
        return self.test_version

class InterpretationBand(PublishedDefinitionChild, TimestampedModel):
    test_version = models.ForeignKey(TestVersion, on_delete=models.CASCADE, related_name='interpretation_bands')
    min_score = models.IntegerField()
    max_score_exclusive = models.IntegerField(null=True, blank=True)
    label = models.CharField(max_length=200)
    text = models.TextField(blank=True)
    source_page = models.CharField(max_length=40, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='created_interpretation_bands', null=True, blank=True)

    class Meta:
        ordering = ['min_score']
        app_label = 'platform_core_initial'

    def get_test_version(self):
        return self.test_version

class TestApproval(TimestampedModel):
    test_version = models.ForeignKey(TestVersion, on_delete=models.PROTECT, related_name='approvals')
    approver = models.ForeignKey(User, on_delete=models.PROTECT, related_name='test_approvals')
    approver_role = models.CharField(max_length=64)
    decision = models.CharField(max_length=32, choices=[('VERIFIED', 'Verified'), ('PUBLISHED', 'Published'), ('REJECTED', 'Rejected')])
    description = models.TextField()
    source_reference = models.CharField(max_length=500, blank=True)
    assessment_version_hash = models.CharField(max_length=64)
    scoring_rule_hash = models.CharField(max_length=64)

    def clean(self):
        if self.approver.role != User.Role.PSYCHOMETRIC_APPROVER:
            raise ValidationError('Assessment approval requires the psychometric approver role')
        if self.approver_role != self.approver.role:
            raise ValidationError('Recorded approver role does not match the approver')
        if self.assessment_version_hash != self.test_version.definition_hash:
            raise ValidationError('Assessment approval hash does not match the version')
        if self.scoring_rule_hash != self.test_version.scoring_hash:
            raise ValidationError('Scoring approval hash does not match the version')

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError('Assessment approval records are append-only')
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError('Assessment approval records are append-only')

    class Meta:
        app_label = 'platform_core_initial'

class TestAssignment(TimestampedModel):

    class Status(models.TextChoices):
        ASSIGNED = ('ASSIGNED', 'در انتظار پاسخ')
        STARTED = ('STARTED', 'شروع\u200cشده')
        SUBMITTED = ('SUBMITTED', 'تکمیل\u200cشده')
        CANCELLED = ('CANCELLED', 'لغوشده')
        ARCHIVED = ('ARCHIVED', 'بایگانی\u200cشده')
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name='assignments')
    student = models.ForeignKey(StudentProfile, on_delete=models.PROTECT, related_name='assignments')
    test_version = models.ForeignKey(TestVersion, on_delete=models.PROTECT, related_name='assignments')
    assigned_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='assigned_tests')
    assigned_at = models.DateTimeField(default=timezone.now)
    deadline = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ASSIGNED)

    class Meta:
        indexes = [models.Index(fields=['organization', 'student', 'status'])]
        constraints = [models.UniqueConstraint(fields=['student', 'test_version'], condition=Q(status__in=['ASSIGNED', 'STARTED']), name='one_active_assignment_per_student_version')]
        app_label = 'platform_core_initial'

    def clean(self):
        if not self.test_version.assignable:
            raise ValidationError('Only PUBLISHED versions can be assigned')
        if self.organization_id != self.student.organization_id:
            raise ValidationError('Cross-organization assignment is forbidden')
        if self.assigned_by.role != User.Role.COUNSELOR or self.assigned_by.organization_id != self.organization_id:
            raise ValidationError('Assignment requires a counselor in the same organization')
        if self.deadline and self.deadline <= timezone.now():
            raise ValidationError('Assignment deadline must be in the future')

class TestAttempt(TimestampedModel):

    class Status(models.TextChoices):
        STARTED = ('STARTED', 'شروع\u200cشده')
        SUBMITTED = ('SUBMITTED', 'ارسال\u200cشده')
        AUTO_SCORED = ('AUTO_SCORED', 'نمره\u200cگذاری\u200cشده')
        PENDING_COUNSELOR_REVIEW = ('PENDING_COUNSELOR_REVIEW', 'در انتظار بررسی مشاور')
        COUNSELOR_APPROVED = ('COUNSELOR_APPROVED', 'تأیید مشاور')
        NEEDS_REVISION = ('NEEDS_REVISION', 'نیازمند بازبینی')
        SUPERVISOR_REVIEWED = ('SUPERVISOR_REVIEWED', 'بررسی ناظر')
        ARCHIVED = ('ARCHIVED', 'بایگانی')
    assignment = models.OneToOneField(TestAssignment, on_delete=models.PROTECT, related_name='attempt')
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name='attempts')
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
    reopened_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='reopened_attempts', null=True, blank=True)
    reopen_reason = models.TextField(blank=True)

    class Meta:
        indexes = [models.Index(fields=['organization', 'status', 'submitted_at'])]
        app_label = 'platform_core_initial'

    @property
    def immutable(self):
        return self.submitted_at is not None and self.reopened_at is None

class TestResponse(TimestampedModel):
    attempt = models.ForeignKey(TestAttempt, on_delete=models.PROTECT, related_name='responses')
    item_number = models.PositiveIntegerField()
    response_value = models.CharField(max_length=100)
    response_label = models.CharField(max_length=300, blank=True)
    scored_value = models.IntegerField(null=True, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='created_test_responses')

    class Meta:
        ordering = ['item_number']
        constraints = [models.UniqueConstraint(fields=['attempt', 'item_number'], name='unique_response_per_item')]
        app_label = 'platform_core_initial'

    def save(self, *args, **kwargs):
        if self.pk:
            previous = TestResponse.objects.select_related('attempt').get(pk=self.pk)
            if previous.attempt.immutable:
                raise ValidationError('Submitted responses are immutable')
        elif self.attempt.immutable:
            raise ValidationError('Submitted responses are immutable')
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.attempt.immutable:
            raise ValidationError('Submitted responses are immutable')
        return super().delete(*args, **kwargs)

class ScoreResult(TimestampedModel):
    attempt = models.OneToOneField(TestAttempt, on_delete=models.PROTECT, related_name='score_result')
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name='score_results')
    total_score = models.IntegerField(null=True, blank=True)
    classification = models.CharField(max_length=200, blank=True)
    interpretation_text = models.TextField(blank=True)
    calculation_trace = models.JSONField(default=dict)
    scoring_validity_status = models.CharField(max_length=40, default='VALID')
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='created_score_results', null=True, blank=True)

    class Meta:
        app_label = 'platform_core_initial'

class SubscaleResult(TimestampedModel):
    score_result = models.ForeignKey(ScoreResult, on_delete=models.PROTECT, related_name='subscale_results')
    code = models.CharField(max_length=100)
    name = models.CharField(max_length=200)
    score = models.IntegerField()
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='created_subscale_results', null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['score_result', 'code'], name='unique_result_subscale')]
        app_label = 'platform_core_initial'

class CounselorReview(TimestampedModel):
    attempt = models.OneToOneField(TestAttempt, on_delete=models.PROTECT, related_name='counselor_review')
    counselor = models.ForeignKey(User, on_delete=models.PROTECT, related_name='counselor_reviews')
    approved = models.BooleanField(default=False)
    reviewed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        app_label = 'platform_core_initial'

class CounselorNote(TimestampedModel):
    attempt = models.ForeignKey(TestAttempt, on_delete=models.PROTECT, related_name='counselor_notes')
    counselor = models.ForeignKey(User, on_delete=models.PROTECT, related_name='counselor_notes')
    note = models.TextField()

    class Meta:
        app_label = 'platform_core_initial'

class SupervisorReview(TimestampedModel):
    attempt = models.OneToOneField(TestAttempt, on_delete=models.PROTECT, related_name='supervisor_review')
    supervisor = models.ForeignKey(User, on_delete=models.PROTECT, related_name='supervisor_reviews')
    reviewed_at = models.DateTimeField(default=timezone.now)
    requires_rereview = models.BooleanField(default=False)

    class Meta:
        app_label = 'platform_core_initial'

class SupervisorNote(TimestampedModel):
    attempt = models.ForeignKey(TestAttempt, on_delete=models.PROTECT, related_name='supervisor_notes')
    supervisor = models.ForeignKey(User, on_delete=models.PROTECT, related_name='supervisor_notes')
    note = models.TextField()

    class Meta:
        app_label = 'platform_core_initial'

class AuditEvent(TimestampedModel):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name='audit_events', null=True, blank=True)
    actor = models.ForeignKey(User, on_delete=models.SET_NULL, related_name='audit_events', null=True, blank=True)
    action = models.CharField(max_length=100)
    entity_type = models.CharField(max_length=100)
    entity_public_id = models.UUIDField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['organization', 'action', 'created_at'])]
        app_label = 'platform_core_initial'

class Notification(TimestampedModel):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name='notifications')
    recipient = models.ForeignKey(User, on_delete=models.PROTECT, related_name='notifications')
    kind = models.CharField(max_length=80)
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True, help_text='Must not contain responses, scores, classifications, or notes')
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        app_label = 'platform_core_initial'

class SecurityEvent(TimestampedModel):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name='security_events', null=True, blank=True)
    actor = models.ForeignKey(User, on_delete=models.SET_NULL, related_name='security_events', null=True, blank=True)
    event_type = models.CharField(max_length=100)
    path = models.CharField(max_length=500, blank=True)
    target_public_id = models.UUIDField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent_hash = models.CharField(max_length=64, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['event_type', 'created_at'])]
        app_label = 'platform_core_initial'
