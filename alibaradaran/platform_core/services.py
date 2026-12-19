from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from assessment_defs import all_assessments
from scoring import ScoringError, score_assessment
from watcher import approved as watcher_approved, inspect_definition, inspect_score
from .models import (
    AuditEvent, CounselorNote, CounselorReview, CounselorStudentRelation, InterpretationBand,
    Notification, Organization, RetakeGrant, ScoreResult, ScoringRule, StudentProfile, SubscaleResult, UserProfile,
    SupervisorCounselorRelation, Test, TestApproval, TestAssignment, TestAttempt, TestItem,
    TestOption, TestOptionSet, TestResponse, TestSubscale, TestSubscaleItem, TestVersion, User,
    UserRole,
)
from .permissions import active_counselor, can_assign, is_student_visible_test_code, student_scope_for

_PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹"


def _to_persian_number(value: int) -> str:
    return "".join(_PERSIAN_DIGITS[int(ch)] for ch in str(value))


def _unanswered_required_message(missing_numbers: list[int]) -> str:
    numbers_fa = [_to_persian_number(number) for number in missing_numbers]
    if len(numbers_fa) == 1:
        return f"سوال {numbers_fa[0]} پاسخ داده نشده است."
    joined = "، ".join(numbers_fa[:-1]) + " و " + numbers_fa[-1]
    return f"سوالات {joined} پاسخ داده نشده‌اند."


def canonical_hash(payload) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def definition_scoring_projection(definition: dict) -> dict:
    keys = ["code", "itemCount", "options", "directItems", "reverseItems", "subscales", "subscaleReverseItems", "totalMode", "interpretationBands", "rules"]
    return {key: definition.get(key) for key in keys}


@transaction.atomic
def rebuild_test_version_definition(*, test_version: TestVersion, actor: User | None = None, analysis_settings: dict | None = None) -> TestVersion:
    """Rebuild the executable JSON snapshot from normalized draft records.

    The builder is deliberately limited to the scoring features implemented by
    ``scoring.py``: one shared option set, direct/reverse items, summed
    subscales, optional summed total, and non-overlapping interpretation bands.
    Publication remains a separate psychometric approval action.
    """
    locked = TestVersion.objects.select_for_update().select_related("test").get(pk=test_version.pk)
    # Every lifecycle status is editable, including PUBLISHED and RETIRED.
    # Hashes below are always recomputed so no stale definition/scoring hash
    # can survive an edit, and a published version whose hash no longer matches
    # its approval automatically stops being assignable until re-approved.

    option_sets = list(locked.option_sets.prefetch_related("options").order_by("id"))
    if len(option_sets) > 1:
        raise ValidationError("The current scoring engine supports one shared option set per assessment version")
    option_set = option_sets[0] if option_sets else TestOptionSet.objects.create(
        test_version=locked,
        name="default",
        created_by=actor,
    )
    options = [
        {"value": option.value, "label": option.label, "score": int(option.score)}
        for option in option_set.options.order_by("order", "id")
    ]
    items_qs = locked.items.select_related("option_set").order_by("number")
    items = [
        {
            "number": int(item.number),
            "text": item.text,
            "required": bool(item.required),
            **({"sourcePage": item.source_page} if item.source_page else {}),
        }
        for item in items_qs
    ]
    reverse_items = [int(item.number) for item in items_qs if item.is_reverse]
    direct_items = [int(item.number) for item in items_qs if not item.is_reverse]

    subscales: dict[str, list[int]] = {}
    subscale_reverse_items: dict[str, list[int]] = {}
    for subscale in locked.subscales.prefetch_related("item_links__item").order_by("id"):
        # The current scoring engine only sums equally-weighted items, so only
        # weight==1 links count toward a subscale (mirrors the loop below).
        # Each link's ``effective_is_reverse`` independently falls back to the
        # question's own global reverse flag unless this specific subscale
        # link overrides it, so the same question can be reverse-scored in
        # one subscale and direct in another.
        links = [link for link in subscale.item_links.all() if int(link.weight) == 1]
        subscales[subscale.name] = [int(link.item.number) for link in links]
        subscale_reverse_items[subscale.name] = [
            int(link.item.number) for link in links if link.effective_is_reverse
        ]

    rules = [
        {
            "id": rule.rule_id,
            "text": str(rule.config.get("text", "")),
            "page": rule.source_page,
        }
        for rule in locked.scoring_rules.order_by("id")
    ]
    bands = [
        {
            "min": int(band.min_score),
            "maxExclusive": int(band.max_score_exclusive) if band.max_score_exclusive is not None else None,
            "label": band.label,
            "text": band.text,
            **({"sourcePage": band.source_page} if band.source_page else {}),
        }
        for band in locked.interpretation_bands.order_by("min_score", "id")
    ]

    previous = dict(locked.definition_json or {})
    # Lifecycle status is metadata, not content: keeping it out of the hashed
    # definition means changing status never invalidates a psychometric
    # approval, while any real content edit still does.
    previous.pop("verificationStatus", None)
    previous.pop("lifecycleStatus", None)
    settings_payload = dict(analysis_settings or {})
    total_mode = settings_payload.get("total_mode", previous.get("totalMode", "sum"))
    scoring_enabled = bool(settings_payload.get("scoring_enabled", previous.get("scoringEnabled", False)))
    publication_eligible = bool(settings_payload.get("publication_eligible", previous.get("publicationEligible", False)))
    interpretation_text = settings_payload.get("interpretation_text", locked.interpretation_text)
    locked.interpretation_text = interpretation_text or ""

    if publication_eligible and not scoring_enabled:
        raise ValidationError("Publication eligibility requires enabled scoring")

    min_score = min((option["score"] for option in options), default=0)
    max_score = max((option["score"] for option in options), default=0)
    item_count = len(items)
    theoretical_range = (
        f"{item_count * min_score}-{item_count * max_score}"
        if options and items and total_mode == "sum"
        else "نمره کل تعریف نشده است."
    )

    definition = {
        **previous,
        "code": locked.test.code,
        "title": locked.test.title,
        "description": locked.test.description,
        "itemCount": item_count,
        "sourcePages": locked.source_pages,
        "instructions": locked.instructions,
        "interpretationText": locked.interpretation_text,
        "options": options,
        "items": items,
        "directItems": direct_items,
        "reverseItems": reverse_items,
        "subscales": subscales,
        "subscaleReverseItems": subscale_reverse_items,
        "rules": rules,
        "interpretationBands": bands,
        "totalMode": total_mode,
        "scoringEnabled": scoring_enabled,
        "publicationEligible": publication_eligible,
        "theoreticalRange": theoretical_range,
        "optionDescription": "، ".join(f"{option['label']}={option['score']}" for option in options),
        "blockingAmbiguities": previous.get("blockingAmbiguities", []),
        "nonBlockingNotes": previous.get("nonBlockingNotes", []),
    }
    if scoring_enabled and len(options) < 2:
        raise ValidationError("Enabled scoring requires at least two response options")
    if publication_eligible and (not locked.source_pages.strip() or not rules):
        raise ValidationError("Publication eligibility requires source pages and at least one source scoring rule")
    definition_findings = inspect_definition(definition)
    if scoring_enabled and not watcher_approved(definition_findings):
        details = "; ".join(f"{item.code}: {item.message}" for item in definition_findings)
        raise ValidationError(f"Watcher rejected the enabled definition: {details}")
    locked.definition_json = definition
    locked.definition_hash = canonical_hash(definition)
    locked.scoring_hash = canonical_hash(definition_scoring_projection(definition))
    locked.save(update_fields=[
        "definition_json", "definition_hash", "scoring_hash",
        "interpretation_text", "updated_at",
    ])
    return locked


@transaction.atomic
def import_catalog(*, actor: User | None = None, publish_verified: bool = True) -> dict[str, int]:
    """Import the source-audited catalog without clobbering administrator edits.

    Re-running the command is idempotent. A live (published/retired) version and
    any version that was edited in the admin UI are left untouched by the import;
    such versions stay editable through the admin UI itself.
    """
    counts = {"tests": 0, "versions": 0, "published": 0, "disabled": 0}
    for definition in all_assessments():
        test, test_created = Test.objects.update_or_create(
            code=definition["code"],
            defaults={
                "title": definition["title"],
                "description": definition.get("description", "") or "پرسشنامه اختصاص‌یافته را تکمیل کنید.",
                "created_by": actor,
            },
        )
        if test_created and is_student_visible_test_code(test.code):
            # Default-visible tests start enabled; afterwards the administrator
            # switch is authoritative and re-imports never touch it.
            test.student_can_view_result = True
            test.save(update_fields=["student_can_view_result", "updated_at"])
        counts["tests"] += 1
        definition_hash = canonical_hash(definition)
        scoring_hash = canonical_hash(definition_scoring_projection(definition))
        eligible = bool(definition.get("scoringEnabled") and definition.get("publicationEligible"))
        may_publish = bool(eligible and publish_verified and actor and actor.role in (User.Role.PSYCHOMETRIC_APPROVER, User.Role.TECH_ADMIN))
        desired_status = TestVersion.Status.PUBLISHED if may_publish else (
            TestVersion.Status.VERIFIED if eligible else TestVersion.Status.NEEDS_EXPERT_REVIEW
        )
        build_status = TestVersion.Status.VERIFIED if desired_status == TestVersion.Status.PUBLISHED else desired_status
        version_label = "1.0" if eligible else "draft"
        version = TestVersion.objects.filter(test=test, version=version_label).first()
        created = version is None
        if version is None:
            version = TestVersion.objects.create(
                test=test,
                version=version_label,
                status=build_status,
                source_pages=definition.get("sourcePages", ""),
                instructions=definition.get("instructions", ""),
                interpretation_text=definition.get("interpretationText", ""),
                definition_json=definition,
                definition_hash=definition_hash,
                scoring_hash=scoring_hash,
                verified_at=timezone.now() if eligible else None,
                published_at=None,
                created_by=actor,
            )
        else:
            locally_modified = version.definition_hash != definition_hash or version.scoring_hash != scoring_hash
            # Administrator edits win over the shipped catalog: never overwrite a
            # version that diverged locally, and never rewrite live definitions.
            if not locally_modified and version.status not in {TestVersion.Status.PUBLISHED, TestVersion.Status.RETIRED}:
                version.status = build_status
                version.source_pages = definition.get("sourcePages", "")
                version.instructions = definition.get("instructions", "")
                version.interpretation_text = definition.get("interpretationText", "")
                version.definition_json = definition
                version.verified_at = version.verified_at or (timezone.now() if eligible else None)
                version.published_at = None
                version.save()

        counts["versions"] += 1

        # Build normalized child records once; existing records are left to the admin UI.
        should_build = created or not version.items.exists()
        if should_build and definition.get("items") and definition.get("options"):
            version.items.all().delete()
            version.option_sets.all().delete()
            version.subscales.all().delete()
            version.scoring_rules.all().delete()
            version.interpretation_bands.all().delete()
            option_set = TestOptionSet.objects.create(test_version=version, name="default", created_by=actor)
            for order, option in enumerate(definition["options"], 1):
                TestOption.objects.create(
                    option_set=option_set,
                    value=str(option["value"]),
                    label=option["label"],
                    score=int(option["score"]),
                    order=order,
                    created_by=actor,
                )
            item_by_number = {}
            reverse = set(map(int, definition.get("reverseItems", [])))
            for item in definition["items"]:
                obj = TestItem.objects.create(
                    test_version=version,
                    option_set=option_set,
                    number=int(item["number"]),
                    text=item["text"],
                    required=bool(item.get("required", True)),
                    is_reverse=int(item["number"]) in reverse,
                    created_by=actor,
                )
                item_by_number[obj.number] = obj
            for index, (name, item_numbers) in enumerate(definition.get("subscales", {}).items(), 1):
                subscale = TestSubscale.objects.create(test_version=version, name=name, code=f"S{index}", created_by=actor)
                for number in item_numbers:
                    TestSubscaleItem.objects.create(subscale=subscale, item=item_by_number[int(number)], created_by=actor)
            for rule in definition.get("rules", []):
                ScoringRule.objects.create(
                    test_version=version,
                    rule_id=rule["id"],
                    rule_type="SOURCE_RULE",
                    config={"text": rule["text"]},
                    source_page=rule.get("page", ""),
                    created_by=actor,
                )
            for band in definition.get("interpretationBands", []):
                InterpretationBand.objects.create(
                    test_version=version,
                    min_score=int(band["min"]),
                    max_score_exclusive=band.get("maxExclusive"),
                    label=band.get("label", ""),
                    text=band.get("text", ""),
                    created_by=actor,
                )

        if eligible and actor and actor.role in (User.Role.PSYCHOMETRIC_APPROVER, User.Role.TECH_ADMIN):
            decision = "PUBLISHED" if may_publish or version.status == TestVersion.Status.PUBLISHED else "VERIFIED"
            if not version.approvals.filter(
                decision=decision,
                assessment_version_hash=definition_hash,
                scoring_rule_hash=scoring_hash,
            ).exists():
                TestApproval.objects.create(
                    test_version=version,
                    approver=actor,
                    approver_role=actor.role,
                    decision=decision,
                    description="Source-audited verified instrument imported from the approved catalog.",
                    source_reference=f"assessment_source.pdf pages {definition.get('sourcePages','')}",
                    assessment_version_hash=definition_hash,
                    scoring_rule_hash=scoring_hash,
                )
        if may_publish and version.status not in {TestVersion.Status.PUBLISHED, TestVersion.Status.RETIRED}:
            version.status = TestVersion.Status.PUBLISHED
            version.published_at = timezone.now()
            version.save(update_fields=["status", "published_at", "updated_at"])

        if version.status == TestVersion.Status.PUBLISHED:
            counts["published"] += 1
        else:
            counts["disabled"] += 1
    return counts


@transaction.atomic
def assign_test(*, actor: User, student: StudentProfile, test_version: TestVersion, deadline=None) -> TestAssignment:
    if not can_assign(actor, student):
        raise PermissionDenied("Access denied")
    if not test_version.assignable:
        raise ValidationError("Only published test versions may be assigned")
    assignment = TestAssignment(
        organization=actor.organization, student=student, test_version=test_version, assigned_by=actor, deadline=deadline
    )
    try:
        with transaction.atomic():
            assignment.full_clean()
            assignment.save()
    except IntegrityError as exc:
        raise ValidationError("An active assignment for this assessment version already exists") from exc
    AuditEvent.objects.create(organization=actor.organization, actor=actor, action="assessment.assign", entity_type="TestAssignment", entity_public_id=assignment.public_id, metadata={"test_version_public_id": str(test_version.public_id), "student_public_id": str(student.public_id)})
    Notification.objects.create(organization=actor.organization, recipient=student.user, kind="ASSESSMENT_ASSIGNED", title="آزمون جدید برای شما اختصاص یافت.", body="برای مشاهده آزمون وارد سامانه شوید.")
    return assignment


def bulk_assign_test(*, actor: User, test_version: TestVersion, scope: str) -> dict:
    """Assign one published test to many students at once.

    scope == "mine": a counselor assigns to every student currently under them.
    scope == "all":  a technical admin assigns to every student in the organization.
    A student who already has an active (assigned/started) assignment of this
    version is skipped. For "all", the assignment is recorded under the
    student's active counselor (the model requires a counselor as assigner);
    students without an active counselor are skipped.
    """
    from .permissions import student_scope_for

    if scope == "mine" and actor.role == User.Role.COUNSELOR:
        pass
    elif scope == "all" and actor.role == User.Role.TECH_ADMIN:
        pass
    else:
        raise PermissionDenied("Access denied")
    if not test_version.assignable:
        raise ValidationError("Only published test versions may be assigned")
    students = student_scope_for(actor).select_related("user")
    result = {"assigned": 0, "skipped_existing": 0, "skipped_no_counselor": 0, "total": 0}
    counselor_of = {}
    if scope == "all":
        for rel in CounselorStudentRelation.objects.filter(
            organization=actor.organization, status="ACTIVE", valid_to__isnull=True
        ).select_related("counselor"):
            counselor_of[rel.student_id] = rel.counselor
    busy = set(
        TestAssignment.objects.filter(test_version=test_version, status__in=["ASSIGNED", "STARTED"])
        .values_list("student_id", flat=True)
    )
    for student in students:
        result["total"] += 1
        if student.id in busy:
            result["skipped_existing"] += 1
            continue
        assigner = actor if scope == "mine" else counselor_of.get(student.id)
        if assigner is None:
            result["skipped_no_counselor"] += 1
            continue
        assignment = TestAssignment(
            organization=actor.organization, student=student, test_version=test_version, assigned_by=assigner
        )
        try:
            with transaction.atomic():
                assignment.full_clean()
                assignment.save()
                Notification.objects.create(
                    organization=actor.organization, recipient=student.user, kind="ASSESSMENT_ASSIGNED",
                    title="آزمون جدید برای شما اختصاص یافت.", body="برای مشاهده آزمون وارد سامانه شوید.",
                )
        except (IntegrityError, ValidationError):
            result["skipped_existing"] += 1
            continue
        result["assigned"] += 1
    AuditEvent.objects.create(
        organization=actor.organization, actor=actor, action="assessment.bulk_assign", entity_type="TestVersion",
        entity_public_id=test_version.public_id, metadata={"scope": scope, **result},
    )
    return result


@transaction.atomic
def start_attempt(*, assignment: TestAssignment, student_user: User) -> TestAttempt:
    """Resume the current in-progress attempt, or start a new independent attempt.

    Each assignment may accumulate any number of attempts over time. If the
    most recent attempt for this assignment has not been submitted yet, it is
    resumed (no duplicate is created). Otherwise a brand-new attempt is
    created, leaving every prior attempt and its result untouched.
    """
    locked_assignment = (
        TestAssignment.objects.select_for_update()
        .select_related("student__user", "test_version")
        .get(pk=assignment.pk)
    )
    if locked_assignment.student.user_id != student_user.id or locked_assignment.status not in {
        TestAssignment.Status.ASSIGNED, TestAssignment.Status.STARTED, TestAssignment.Status.SUBMITTED,
    }:
        raise PermissionDenied("Access denied")
    if locked_assignment.deadline and locked_assignment.deadline < timezone.now():
        raise ValidationError("Assignment deadline has passed")
    version = locked_assignment.test_version
    if not version.assignable:
        raise ValidationError("Assessment version is no longer assignable")
    latest_attempt = locked_assignment.attempts.order_by("-started_at").first()
    if latest_attempt is not None and not latest_attempt.immutable:
        # Either a fresh in-progress attempt (never submitted yet), or one a
        # counselor/supervisor explicitly reopened for revision -- both are
        # resumed as-is, never duplicated.
        return latest_attempt
    grant = None
    if latest_attempt is not None:
        # The assignment already produced a submitted attempt. A further
        # attempt (a "retake") may only be created when an authorized,
        # unused RetakeGrant exists for this exact student/version. This is
        # also what stops a duplicated/late-retried take-assessment request
        # against an already-submitted assignment from silently creating a
        # second, duplicate scored attempt: without a grant, no new attempt
        # is created at all.
        grant = (
            RetakeGrant.objects.select_for_update()
            .filter(student=locked_assignment.student, test_version=version, used_at__isnull=True)
            .order_by("granted_at")
            .first()
        )
        if grant is None:
            raise PermissionDenied("این آزمون قبلاً ثبت شده است و بدون مجوز تلاش مجدد قابل تکرار نیست.")
    attempt = TestAttempt.objects.create(
        assignment=locked_assignment,
        organization=locked_assignment.organization,
        test_version_id_snapshot=version.id,
        scoring_version_id_snapshot=version.id,
        definition_hash=version.definition_hash,
        scoring_hash=version.scoring_hash,
        execution_snapshot=version.definition_json,
        status=TestAttempt.Status.STARTED,
    )
    if grant is not None:
        grant.used_at = timezone.now()
        grant.used_attempt = attempt
        grant.save(update_fields=["used_at", "used_attempt", "updated_at"])
        AuditEvent.objects.create(
            organization=locked_assignment.organization,
            actor=student_user,
            action="retake.consumed",
            entity_type="TestAttempt",
            entity_public_id=attempt.public_id,
            metadata={"assignment_public_id": str(locked_assignment.public_id), "retake_grant_public_id": str(grant.public_id)},
        )
    locked_assignment.status = TestAssignment.Status.STARTED
    locked_assignment.save(update_fields=["status", "updated_at"])
    return attempt


@transaction.atomic
def grant_retake(*, actor: User, student: StudentProfile, test_version: TestVersion, reason: str = "") -> RetakeGrant:
    """Authorize one additional attempt for a student who already has a
    submitted attempt for this assessment version.

    One-time use: the grant is consumed the instant the new attempt is
    created (see ``start_attempt``). The original attempt and its result are
    never touched by granting or using a retake.
    """
    if actor.role not in {User.Role.TECH_ADMIN, User.Role.COUNSELOR, User.Role.SUPERVISOR_MANAGER}:
        raise PermissionDenied("Access denied")
    if not student_scope_for(actor).filter(pk=student.pk).exists():
        raise PermissionDenied("Access denied")
    has_submission = TestAttempt.objects.filter(
        assignment__student=student,
        assignment__test_version=test_version,
        submitted_at__isnull=False,
    ).exists()
    if not has_submission:
        raise ValidationError("این دانش‌آموز هنوز این آزمون را تکمیل نکرده است.")
    source_assignment = (
        TestAssignment.objects.filter(student=student, test_version=test_version).order_by("-assigned_at").first()
    )
    grant = RetakeGrant(
        organization=student.organization,
        student=student,
        test_version=test_version,
        source_assignment=source_assignment,
        granted_by=actor,
        reason=(reason or "").strip(),
    )
    try:
        grant.full_clean()
        grant.save()
    except IntegrityError as exc:
        raise ValidationError("مجوز تلاش مجدد فعالی برای این آزمون از قبل صادر شده است.") from exc
    AuditEvent.objects.create(
        organization=student.organization,
        actor=actor,
        action="retake.grant",
        entity_type="StudentProfile",
        entity_public_id=student.public_id,
        metadata={"test_version_public_id": str(test_version.public_id), "retake_grant_public_id": str(grant.public_id)},
    )
    Notification.objects.create(
        organization=student.organization,
        recipient=student.user,
        kind="RETAKE_GRANTED",
        title="اجازه تلاش مجدد صادر شد.",
        body="می‌توانید این آزمون را یک‌بار دیگر انجام دهید.",
    )
    return grant


@transaction.atomic
def autosave_responses(*, attempt: TestAttempt, student_user: User, responses: dict[int, str]) -> TestAttempt:
    locked = TestAttempt.objects.select_for_update().select_related("assignment__student__user").get(pk=attempt.pk)
    if locked.assignment.student.user_id != student_user.id:
        raise PermissionDenied("Access denied")
    if locked.immutable:
        raise ValidationError("Submitted responses are immutable")
    definition = locked.execution_snapshot
    option_by_value = {str(option["value"]): option for option in definition.get("options", [])}
    item_numbers = {int(item["number"]) for item in definition.get("items", [])}
    # یک کوئری برای همهٔ پاسخ‌های قبلی (به‌جای چند کوئری برای هر سؤال). ردیف attempt در همین
    # تراکنش قفل است، پس کسی هم‌زمان پاسخ‌ها را تغییر نمی‌دهد. پاسخ بدون تغییر دوباره نوشته نمی‌شود
    # (ارسال نهایی معمولاً همان پاسخ‌های ذخیرهٔ خودکار را تکرار می‌کند).
    existing = {row.item_number: row for row in locked.responses.all()}
    for number, value in responses.items():
        number = int(number)
        value = str(value)
        if number not in item_numbers or value not in option_by_value:
            raise ValidationError("Invalid assessment response")
        option = option_by_value[value]
        row = existing.get(number)
        if row is None:
            existing[number] = TestResponse.objects.create(
                attempt=locked, item_number=number,
                response_value=value, response_label=option["label"], created_by=student_user,
            )
        elif (row.response_value, row.response_label, row.created_by_id) != (value, option["label"], student_user.id):
            row.response_value = value
            row.response_label = option["label"]
            row.created_by = student_user
            row.save(update_fields=["response_value", "response_label", "created_by", "updated_at"])
    return locked


@transaction.atomic
def submit_attempt(*, attempt: TestAttempt, student_user: User, responses: dict[int, str]):
    locked = TestAttempt.objects.select_for_update().select_related("assignment__student__user").get(pk=attempt.pk)
    if locked.assignment.student.user_id != student_user.id:
        raise PermissionDenied("Access denied")
    if locked.immutable:
        raise ValidationError("Attempt is already submitted")
    autosave_responses(attempt=locked, student_user=student_user, responses=responses)
    stored = {response.item_number: response.response_value for response in locked.responses.all()}
    definition = locked.execution_snapshot
    required_numbers = sorted(
        int(item["number"]) for item in definition.get("items", []) if item.get("required", True)
    )
    missing = [number for number in required_numbers if number not in stored]
    if missing:
        raise ValidationError(_unanswered_required_message(missing))
    scored = score_assessment(definition, stored)
    findings = inspect_score(definition, stored, scored)
    if not watcher_approved(findings):
        raise ScoringError("Watcher rejected scoring output")
    option_score = {str(option["value"]): int(option["score"]) for option in definition["options"]}
    reverse = set(map(int, definition.get("reverseItems", [])))
    scores = sorted(set(option_score.values()))
    for response in locked.responses.all():
        raw = option_score[response.response_value]
        response.scored_value = min(scores) + max(scores) - raw if response.item_number in reverse else raw
        response.save(update_fields=["scored_value", "updated_at"])
    locked.submitted_at = timezone.now()
    locked.status = TestAttempt.Status.PENDING_COUNSELOR_REVIEW
    locked.reopened_at = None
    locked.save(update_fields=["submitted_at", "status", "reopened_at", "updated_at"])
    result, _ = ScoreResult.objects.update_or_create(
        attempt=locked,
        defaults={
            "organization": locked.organization,
            "total_score": scored.total_score,
            "classification": scored.classification,
            "interpretation_text": scored.interpretation_text,
            "calculation_trace": scored.trace,
            "scoring_validity_status": "VALID",
            "created_by": student_user,
        },
    )
    result.subscale_results.all().delete()
    for index, (name, score) in enumerate(scored.subscales.items(), 1):
        SubscaleResult.objects.create(score_result=result, code=f"S{index}", name=name, score=score, created_by=student_user)
    locked.assignment.status = TestAssignment.Status.SUBMITTED
    locked.assignment.save(update_fields=["status", "updated_at"])
    counselor = active_counselor(locked.assignment.student)
    if counselor:
        Notification.objects.create(organization=locked.organization, recipient=counselor, kind="ATTEMPT_SUBMITTED", title="یک آزمون تکمیل شد.", body="یک پرونده برای بررسی حرفه‌ای آماده است.")
    AuditEvent.objects.create(organization=locked.organization, actor=student_user, action="attempt.submit", entity_type="TestAttempt", entity_public_id=locked.public_id, metadata={"assignment_public_id": str(locked.assignment.public_id)})
    return locked


@transaction.atomic
def review_attempt(*, attempt: TestAttempt, counselor: User, note: str, approved: bool):
    from .permissions import attempt_scope_for

    locked = TestAttempt.objects.select_for_update().get(pk=attempt.pk)
    if not attempt_scope_for(counselor, include_result_content=True).filter(pk=locked.pk).exists() or counselor.role != User.Role.COUNSELOR:
        raise PermissionDenied("Access denied")
    if not locked.submitted_at:
        raise ValidationError("Only submitted attempts may be reviewed")
    review, _ = CounselorReview.objects.update_or_create(
        attempt=locked,
        defaults={"counselor": counselor, "approved": approved, "reviewed_at": timezone.now()},
    )
    if note.strip():
        CounselorNote.objects.create(attempt=locked, counselor=counselor, note=note.strip())
    locked.status = TestAttempt.Status.COUNSELOR_APPROVED if approved else TestAttempt.Status.NEEDS_REVISION
    locked.save(update_fields=["status", "updated_at"])
    AuditEvent.objects.create(
        organization=counselor.organization,
        actor=counselor,
        action="attempt.review",
        entity_type="TestAttempt",
        entity_public_id=locked.public_id,
        metadata={"approved": approved},
    )
    return review


@transaction.atomic
def cancel_assignment(*, actor: User, assignment: TestAssignment, reason: str) -> TestAssignment:
    """Cancel only an unstarted assignment owned by the counselor's active scope."""
    locked = TestAssignment.objects.select_for_update().select_related("student").get(pk=assignment.pk)
    if not can_assign(actor, locked.student):
        raise PermissionDenied("Access denied")
    if locked.status != TestAssignment.Status.ASSIGNED or locked.attempts.exists():
        raise ValidationError("Only an unstarted assignment may be cancelled")
    if not reason.strip():
        raise ValidationError("Cancellation reason is required")
    locked.status = TestAssignment.Status.CANCELLED
    locked.save(update_fields=["status", "updated_at"])
    AuditEvent.objects.create(
        organization=actor.organization,
        actor=actor,
        action="assessment.cancel",
        entity_type="TestAssignment",
        entity_public_id=locked.public_id,
        metadata={"reason_code": canonical_hash(reason.strip())[:16]},
    )
    return locked


@transaction.atomic
def reopen_attempt(*, actor: User, attempt: TestAttempt, reason: str) -> TestAttempt:
    """Formally reopen a submitted attempt without deleting its historical result."""
    from .permissions import attempt_scope_for

    locked = TestAttempt.objects.select_for_update().get(pk=attempt.pk)
    if actor.role not in {User.Role.COUNSELOR, User.Role.SUPERVISOR}:
        raise PermissionDenied("Access denied")
    if not attempt_scope_for(actor, include_result_content=True).filter(pk=locked.pk).exists():
        raise PermissionDenied("Access denied")
    if not locked.submitted_at:
        raise ValidationError("Only a submitted attempt can be reopened")
    if not reason.strip():
        raise ValidationError("Reopen reason is required")
    result = getattr(locked, "score_result", None)
    history_entry = {
        "submitted_at": locked.submitted_at.isoformat(),
        "responses": [
            {
                "item_number": response.item_number,
                "response_value": response.response_value,
                "response_label": response.response_label,
                "scored_value": response.scored_value,
            }
            for response in locked.responses.order_by("item_number")
        ],
        "result": None,
    }
    if result is not None:
        history_entry["result"] = {
            "total_score": result.total_score,
            "classification": result.classification,
            "interpretation_text": result.interpretation_text,
            "calculation_trace": result.calculation_trace,
            "scoring_validity_status": result.scoring_validity_status,
            "subscales": [
                {"code": item.code, "name": item.name, "score": item.score}
                for item in result.subscale_results.order_by("code")
            ],
        }
        result.scoring_validity_status = "REOPENED_SUPERSEDED_PENDING_RESUBMISSION"
        result.save(update_fields=["scoring_validity_status", "updated_at"])
    locked.submission_history = [*locked.submission_history, history_entry]
    locked.reopened_at = timezone.now()
    locked.reopened_by = actor
    locked.reopen_reason = reason.strip()
    locked.status = TestAttempt.Status.STARTED
    locked.save(update_fields=["submission_history", "reopened_at", "reopened_by", "reopen_reason", "status", "updated_at"])
    locked.assignment.status = TestAssignment.Status.STARTED
    locked.assignment.save(update_fields=["status", "updated_at"])
    AuditEvent.objects.create(
        organization=actor.organization,
        actor=actor,
        action="attempt.reopen",
        entity_type="TestAttempt",
        entity_public_id=locked.public_id,
        metadata={"reason_hash": canonical_hash(reason.strip())},
    )
    return locked


@transaction.atomic
def transfer_student(*, actor: User, student: StudentProfile, new_counselor: User, reason: str) -> CounselorStudentRelation:
    """Close the active counselor link and create a new link while retaining history."""
    if actor.role != User.Role.TECH_ADMIN or actor.organization_id != student.organization_id:
        raise PermissionDenied("Access denied")
    if new_counselor.role != User.Role.COUNSELOR or new_counselor.organization_id != student.organization_id:
        raise ValidationError("New counselor is outside the student's organization")
    if not reason.strip():
        raise ValidationError("Transfer reason is required")
    now = timezone.now()
    current = (
        CounselorStudentRelation.objects.select_for_update()
        .filter(student=student, organization=student.organization, status=CounselorStudentRelation.Status.ACTIVE, valid_to__isnull=True)
        .first()
    )
    if current and current.counselor_id == new_counselor.id:
        raise ValidationError("Student is already assigned to this counselor")
    previous_public_id = None
    if current:
        previous_public_id = str(current.public_id)
        current.status = CounselorStudentRelation.Status.ENDED
        current.valid_to = now
        current.transfer_reason = reason.strip()
        current.save(update_fields=["status", "valid_to", "transfer_reason", "updated_at"])
    relation = CounselorStudentRelation(
        organization=student.organization,
        counselor=new_counselor,
        student=student,
        status=CounselorStudentRelation.Status.ACTIVE,
        valid_from=now,
        created_by=actor,
    )
    relation.full_clean()
    relation.save()
    AuditEvent.objects.create(
        organization=actor.organization,
        actor=actor,
        action="student.transfer",
        entity_type="StudentProfile",
        entity_public_id=student.public_id,
        metadata={
            "previous_relation_public_id": previous_public_id,
            "new_relation_public_id": str(relation.public_id),
            "new_counselor_public_id": str(new_counselor.public_id),
            "reason_hash": canonical_hash(reason.strip()),
        },
    )
    return relation


@transaction.atomic
def supervisor_review_attempt(*, attempt: TestAttempt, supervisor: User, note: str, requires_rereview: bool):
    from .models import SupervisorNote, SupervisorReview
    from .permissions import attempt_scope_for

    locked = TestAttempt.objects.select_for_update().get(pk=attempt.pk)
    if supervisor.role != User.Role.SUPERVISOR or not attempt_scope_for(supervisor, include_result_content=True).filter(pk=locked.pk).exists():
        raise PermissionDenied("Access denied")
    if not locked.submitted_at:
        raise ValidationError("Only submitted attempts may be reviewed")
    review, _ = SupervisorReview.objects.update_or_create(
        attempt=locked,
        defaults={"supervisor": supervisor, "reviewed_at": timezone.now(), "requires_rereview": requires_rereview},
    )
    if note.strip():
        SupervisorNote.objects.create(attempt=locked, supervisor=supervisor, note=note.strip())
    locked.status = TestAttempt.Status.NEEDS_REVISION if requires_rereview else TestAttempt.Status.SUPERVISOR_REVIEWED
    locked.save(update_fields=["status", "updated_at"])
    if requires_rereview:
        counselor = active_counselor(locked.assignment.student)
        if counselor:
            Notification.objects.create(
                organization=locked.organization,
                recipient=counselor,
                kind="SUPERVISOR_REREVIEW",
                title="بازبینی حرفه‌ای دوباره لازم است.",
                body="یک پرونده نیازمند بازبینی دوباره است.",
            )
    AuditEvent.objects.create(
        organization=supervisor.organization,
        actor=supervisor,
        action="attempt.supervisor_review",
        entity_type="TestAttempt",
        entity_public_id=locked.public_id,
        metadata={"requires_rereview": bool(requires_rereview)},
    )
    return review


@transaction.atomic
def disable_user(*, actor: User, user: User, reason: str) -> User:
    if actor.role != User.Role.TECH_ADMIN or actor.organization_id != user.organization_id:
        raise PermissionDenied("Access denied")
    if actor.pk == user.pk:
        raise ValidationError("Administrators cannot disable their own account")
    if not reason.strip():
        raise ValidationError("Disable reason is required")
    user.is_disabled = True
    user.is_active = False
    user.save(update_fields=["is_disabled", "is_active", "updated_at"])
    AuditEvent.objects.create(
        organization=actor.organization,
        actor=actor,
        action="user.disable",
        entity_type="User",
        entity_public_id=user.public_id,
        metadata={"reason_hash": canonical_hash(reason.strip())},
    )
    return user


@transaction.atomic
def supervisor_override_score(*, supervisor: User, attempt: TestAttempt, parameter_code: str, new_value: int):
    """Let a supervisor manager directly correct a recorded exam score.

    This intentionally bypasses the ordinary review workflow (submitted/
    immutable status, counselor-only review gating, etc.) since supervisor
    managers must be able to fix a score regardless of the attempt's current
    state. Only the already-computed ScoreResult / SubscaleResult rows are
    touched; raw item responses stay untouched and immutable.
    """
    if supervisor.role != User.Role.SUPERVISOR_MANAGER:
        raise PermissionDenied("Access denied")
    locked = TestAttempt.objects.select_for_update().select_related("assignment__student", "score_result").get(pk=attempt.pk)
    if locked.assignment.student.organization_id != supervisor.organization_id:
        raise PermissionDenied("Access denied")
    result = getattr(locked, "score_result", None)
    if result is None:
        raise ValidationError("نتیجه‌ای برای این آزمون ثبت نشده است.")
    if parameter_code:
        subscale_result = result.subscale_results.filter(code=parameter_code).first()
        if subscale_result is None:
            raise ValidationError("پارامتر انتخاب‌شده یافت نشد.")
        subscale_result.score = new_value
        subscale_result.save(update_fields=["score", "updated_at"])
    else:
        result.total_score = new_value
        result.save(update_fields=["total_score", "updated_at"])
    AuditEvent.objects.create(
        organization=supervisor.organization,
        actor=supervisor,
        action="supervisor.score_override",
        entity_type="ScoreResult",
        entity_public_id=result.public_id,
        metadata={"attempt_public_id": str(locked.public_id), "parameter": parameter_code or "total"},
    )
    return result


# ---------------------------------------------------------------------------
# Technical-administrator account deletion
# ---------------------------------------------------------------------------

def delete_user_account(*, actor: User, target: User) -> dict:
    """Permanently delete a user account.

    A counselor may delete only their own (currently assigned) students.
    A technical administrator may delete any account. A supervisor manager
    (SUPERVISOR_MANAGER role, "مدیر ناظر") may also delete accounts, but only
    within their own organization and never a technical administrator's
    account. Personal records that belong exclusively to the deleted account
    (student folder, assignments, attempts, responses, results,
    notifications, relations) are removed. Historical records that belong to
    the organization keep existing, with their authorship handed over to the
    acting administrator so that PROTECTed references never break
    referential integrity.
    """
    actor_role = getattr(actor, "role", None)
    if actor_role not in (User.Role.TECH_ADMIN, User.Role.SUPERVISOR_MANAGER, User.Role.COUNSELOR) or getattr(actor, "is_disabled", False):
        raise PermissionDenied("Only technical administrators, supervisor managers or counselors may delete accounts")
    if actor_role == User.Role.COUNSELOR:
        # A counselor may only delete a student account that is currently
        # assigned to them (same scope used everywhere else for counselors).
        if target.role != User.Role.STUDENT or not student_scope_for(actor).filter(user=target).exists():
            raise PermissionDenied("Access denied")
    if actor_role == User.Role.SUPERVISOR_MANAGER:
        if actor.organization_id != target.organization_id:
            raise PermissionDenied("Access denied")
        if target.role == User.Role.TECH_ADMIN:
            raise PermissionDenied("Access denied")
    if actor.pk == target.pk:
        raise ValidationError("حذف حساب کاربری خودتان امکان‌پذیر نیست.")

    snapshot = {"id": target.pk, "name": target.name, "email": target.email, "role": target.role}

    with transaction.atomic():
        # 1. Personal student data owned by the account.
        profiles = list(StudentProfile.objects.filter(user=target))
        if profiles:
            assignments = TestAssignment.objects.filter(student__in=profiles)
            attempts = TestAttempt.objects.filter(assignment__in=assignments)
            # Retake grants PROTECT the student/assignment/attempt, so they go first.
            RetakeGrant.objects.filter(student__in=profiles).delete()
            score_results = ScoreResult.objects.filter(attempt__in=attempts)
            SubscaleResult.objects.filter(score_result__in=score_results).delete()
            score_results.delete()
            # Every remaining child row of the attempts (notes, reviews, responses...).
            for relation in TestAttempt._meta.related_objects:
                field = getattr(relation, "field", None)
                if field is None or field.many_to_many:
                    continue
                relation.related_model._base_manager.filter(**{f"{field.name}__in": attempts}).delete()
            attempts.delete()
            assignments.delete()
            CounselorStudentRelation.objects.filter(student__in=profiles).delete()
            StudentProfile.objects.filter(pk__in=[profile.pk for profile in profiles]).delete()

        # 2. Relations and notifications that only make sense with this account.
        CounselorStudentRelation.objects.filter(counselor=target).delete()
        SupervisorCounselorRelation.objects.filter(supervisor=target).delete()
        SupervisorCounselorRelation.objects.filter(counselor=target).delete()
        UserRole.objects.filter(user=target).delete()
        Notification.objects.filter(recipient=target).delete()
        extra = UserProfile.objects.filter(user=target).first()
        if extra is not None:
            from webui.profile import delete_avatar_file
            delete_avatar_file(extra)
            extra.delete()

        # 3. Every remaining reference: nullable -> NULL, otherwise handed to actor.
        for relation in User._meta.related_objects:
            field = getattr(relation, "field", None)
            if field is None or field.many_to_many:
                continue
            model = relation.related_model
            if model is User and field.name in {"id"}:
                continue
            queryset = model._base_manager.filter(**{field.name: target})
            if field.null:
                queryset.update(**{field.name: None})
            else:
                queryset.update(**{field.name: actor})

        target.delete()

    return snapshot


STAFF_ROLES = (User.Role.COUNSELOR, User.Role.SUPERVISOR, User.Role.SUPERVISOR_MANAGER)


@transaction.atomic
def change_staff_role(*, actor: User, target: User, new_role: str, new_counselor: User | None = None) -> dict:
    """مدیر فنی نقش یک مشاور / مشاور ناظر / مدیر ناظر را عوض می‌کند.

    * فقط بین نقش‌های کارمندی (STAFF_ROLES)؛ دانش‌آموز و مدیر فنی از این مسیر عوض نمی‌شوند.
    * اگر مشاور دانش‌آموز فعال دارد، باید مشاور جدیدی برای انتقال همهٔ آن‌ها داده شود
      (از همان transfer_student؛ تاریخچه می‌ماند). بدون آن تغییر انجام نمی‌شود.
    * پیوند فعال ناظر↔مشاور (هر دو سمت) پایان می‌یابد؛ سابقه‌ها حذف نمی‌شوند.
    * «نوع پنل» مشاور با رفتن از نقش مشاور پاک می‌شود.
    """
    if actor.role != User.Role.TECH_ADMIN or actor.is_disabled:
        raise PermissionDenied("Access denied")
    if target.pk == actor.pk:
        raise ValidationError("نقش حساب خودتان را نمی‌توانید تغییر دهید.")
    if target.role not in STAFF_ROLES or new_role not in STAFF_ROLES:
        raise ValidationError("این نقش از این مسیر قابل تغییر نیست.")
    if new_role == target.role:
        raise ValidationError("حساب هم‌اکنون همین نقش را دارد.")
    target = User.objects.select_for_update().get(pk=target.pk)
    now = timezone.now()
    moved = ended = 0
    if target.role == User.Role.COUNSELOR:
        relations = list(
            CounselorStudentRelation.objects.select_for_update()
            .filter(counselor=target, status=CounselorStudentRelation.Status.ACTIVE, valid_to__isnull=True)
            .select_related("student")
        )
        if relations:
            if (new_counselor is None or new_counselor.pk == target.pk or new_counselor.role != User.Role.COUNSELOR
                    or new_counselor.is_disabled or new_counselor.organization_id != target.organization_id):
                raise ValidationError(f"این مشاور {len(relations)} دانش‌آموز فعال دارد؛ یک مشاور دیگر برای انتقال آن‌ها انتخاب کنید.")
            for relation in relations:
                transfer_student(actor=actor, student=relation.student, new_counselor=new_counselor,
                                 reason=f"تغییر نقش مشاور قبلی به {User.Role(new_role).label}")
                moved += 1
        ended += SupervisorCounselorRelation.objects.filter(
            counselor=target, status=SupervisorCounselorRelation.Status.ACTIVE, valid_to__isnull=True,
        ).update(status=SupervisorCounselorRelation.Status.ENDED, valid_to=now)
    elif target.role == User.Role.SUPERVISOR:
        ended += SupervisorCounselorRelation.objects.filter(
            supervisor=target, status=SupervisorCounselorRelation.Status.ACTIVE, valid_to__isnull=True,
        ).update(status=SupervisorCounselorRelation.Status.ENDED, valid_to=now)
    old_role = target.role
    target.role = new_role
    target.save(update_fields=["role", "updated_at"])
    UserProfile.objects.filter(user=target).update(panel="")
    return {"old_role": old_role, "new_role": new_role, "students_moved": moved, "links_ended": ended}
