from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone as dt_timezone
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from platform_core.models import (
    AuditEvent,
    CounselorNote,
    CounselorReview,
    CounselorStudentRelation,
    Organization,
    ScoreResult,
    StudentProfile,
    SupervisorCounselorRelation,
    Test,
    TestAssignment,
    TestAttempt,
    TestResponse,
    TestVersion,
    User,
)
from platform_core.services import import_catalog


ROLE_MAP = {
    "student": User.Role.STUDENT,
    "counselor": User.Role.COUNSELOR,
    "supervisor": User.Role.SUPERVISOR,
}
STATUS_MAP = {
    "assigned": TestAssignment.Status.ASSIGNED,
    "completed": TestAssignment.Status.SUBMITTED,
}


def parse_dt(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if timezone.is_naive(parsed):
            parsed = timezone.make_aware(parsed, dt_timezone.utc)
        return parsed
    except (TypeError, ValueError):
        return None


class Command(BaseCommand):
    help = "Import the legacy zero-dependency SQLite MVP into the normalized Django schema."

    def add_arguments(self, parser):
        parser.add_argument("sqlite_path")
        parser.add_argument("--organization-slug", default="legacy-import")
        parser.add_argument("--organization-name", default="Legacy Imported Organization")
        parser.add_argument("--approver-email", default="admin@example.com")
        parser.add_argument("--temporary-password", default="", help="Optional one-time password for imported users; otherwise passwords are unusable.")

    @transaction.atomic
    def handle(self, *args, **options):
        source = Path(options["sqlite_path"]).expanduser().resolve()
        if not source.exists() or not source.is_file():
            raise CommandError(f"Legacy SQLite file not found: {source}")
        conn = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        required = {"users", "assessments", "assignments", "attempts", "audit_logs"}
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        missing = required - tables
        if missing:
            raise CommandError(f"Unsupported legacy schema; missing tables: {sorted(missing)}")

        org, _ = Organization.objects.get_or_create(
            slug=options["organization_slug"],
            defaults={"name": options["organization_name"]},
        )
        approver = User.objects.filter(email__iexact=options["approver_email"], organization=org).first()
        if approver is None:
            approver = User.objects.create_user(
                email=options["approver_email"],
                password=None,
                name="Legacy import psychometric approver",
                role=User.Role.PSYCHOMETRIC_APPROVER,
                organization=org,
                is_staff=True,
            )
            approver.set_unusable_password()
            approver.save(update_fields=["password"])
        import_catalog(actor=approver, publish_verified=True)

        source_users = {int(row["id"]): row for row in conn.execute("SELECT * FROM users ORDER BY id")}
        users: dict[int, User] = {}
        for legacy_id, row in source_users.items():
            role = ROLE_MAP.get(row["role"])
            if not role:
                continue
            user, _ = User.objects.get_or_create(
                email=str(row["email"]).lower(),
                defaults={"name": row["name"], "role": role, "organization": org},
            )
            user.name, user.role, user.organization = row["name"], role, org
            user.is_active = bool(row["active"])
            user.is_disabled = not bool(row["active"])
            if options["temporary_password"]:
                user.set_password(options["temporary_password"])
                user.plain_password = options["temporary_password"]
            elif not user.password:
                user.set_unusable_password()
            user.save()
            users[legacy_id] = user

        profiles: dict[int, StudentProfile] = {}
        for legacy_id, row in source_users.items():
            if row["role"] != "student" or legacy_id not in users:
                continue
            profile, _ = StudentProfile.objects.get_or_create(
                user=users[legacy_id],
                defaults={
                    "organization": org,
                    "student_code": f"LEGACY-{legacy_id:06d}",
                    "account_status": "ACTIVE" if row["active"] else "DISABLED",
                },
            )
            profiles[legacy_id] = profile

        for legacy_id, row in source_users.items():
            parent_id = row["parent_id"]
            if row["role"] == "counselor" and parent_id in users and users[parent_id].role == User.Role.SUPERVISOR:
                SupervisorCounselorRelation.objects.get_or_create(
                    organization=org,
                    supervisor=users[parent_id],
                    counselor=users[legacy_id],
                    status=SupervisorCounselorRelation.Status.ACTIVE,
                    valid_to=None,
                    defaults={"created_by": approver},
                )
            if row["role"] == "student" and parent_id in users and users[parent_id].role == User.Role.COUNSELOR:
                CounselorStudentRelation.objects.get_or_create(
                    organization=org,
                    counselor=users[parent_id],
                    student=profiles[legacy_id],
                    status=CounselorStudentRelation.Status.ACTIVE,
                    valid_to=None,
                    defaults={"created_by": approver},
                )

        assessment_versions: dict[int, TestVersion] = {}
        for row in conn.execute("SELECT * FROM assessments ORDER BY id"):
            version = TestVersion.objects.filter(test__title=row["title"]).order_by("-published_at", "-created_at").first()
            if version is None:
                test, _ = Test.objects.get_or_create(
                    code=f"LEGACY_{int(row['id']):04d}",
                    defaults={"title": row["title"], "description": row["description"] or "", "created_by": approver},
                )
                config = json.loads(row["config_json"] or "{}")
                version, _ = TestVersion.objects.get_or_create(
                    test=test,
                    version=f"legacy-{row['version']}",
                    defaults={
                        "status": TestVersion.Status.NEEDS_EXPERT_REVIEW,
                        "source_pages": row["source_pages"] or "",
                        "definition_json": config,
                        "definition_hash": "legacy-unverified-" + str(row["id"]).zfill(46),
                        "scoring_hash": "legacy-unverified-" + str(row["id"]).zfill(46),
                        "created_by": approver,
                    },
                )
            assessment_versions[int(row["id"])] = version

        assignments: dict[int, TestAssignment] = {}
        for row in conn.execute("SELECT * FROM assignments ORDER BY id"):
            student = profiles.get(int(row["student_id"]))
            version = assessment_versions.get(int(row["assessment_id"]))
            actor = users.get(int(row["assigned_by_id"]))
            if not student or not version or not actor:
                continue
            assignment, _ = TestAssignment.objects.get_or_create(
                organization=org,
                student=student,
                test_version=version,
                assigned_at=parse_dt(row["assigned_at"]) or timezone.now(),
                defaults={"assigned_by": actor, "status": STATUS_MAP.get(row["status"], TestAssignment.Status.ASSIGNED)},
            )
            assignments[int(row["id"])] = assignment

        imported_attempts = 0
        for row in conn.execute("SELECT * FROM attempts ORDER BY id"):
            assignment = assignments.get(int(row["assignment_id"]))
            if not assignment:
                continue
            definition = assignment.test_version.definition_json
            answers = json.loads(row["answers_json"] or "{}")
            legacy_score = json.loads(row["score_json"] or "{}")
            submitted = parse_dt(row["created_at"]) or timezone.now()
            attempt, created = TestAttempt.objects.get_or_create(
                assignment=assignment,
                defaults={
                    "organization": org,
                    "test_version_id_snapshot": assignment.test_version_id,
                    "scoring_version_id_snapshot": assignment.test_version_id,
                    "definition_hash": assignment.test_version.definition_hash,
                    "scoring_hash": assignment.test_version.scoring_hash,
                    "execution_snapshot": definition,
                    "status": TestAttempt.Status.PENDING_COUNSELOR_REVIEW,
                    "started_at": submitted,
                    "submitted_at": submitted,
                },
            )
            if not created:
                continue
            option_labels = {str(option.get("value")): str(option.get("label", option.get("value", ""))) for option in definition.get("options", [])}
            for number, value in answers.items():
                TestResponse.objects.create(
                    attempt=attempt,
                    item_number=int(number),
                    response_value=str(value),
                    response_label=option_labels.get(str(value), str(value)),
                    scored_value=None,
                    created_by=assignment.student.user,
                )
            total = legacy_score.get("total_score", legacy_score.get("total"))
            result = ScoreResult.objects.create(
                attempt=attempt,
                organization=org,
                total_score=int(total) if isinstance(total, (int, float)) else None,
                classification=str(legacy_score.get("classification", "")),
                interpretation_text=str(legacy_score.get("interpretation", legacy_score.get("interpretation_text", ""))),
                calculation_trace={"legacy_snapshot": legacy_score, "watcher_status": row["watcher_status"]},
                scoring_validity_status="LEGACY_IMPORTED_REVIEW_REQUIRED",
                created_by=approver,
            )
            if row["counselor_notes"]:
                counselor = users.get(int(row["approved_by_id"])) if row["approved_by_id"] else None
                if counselor and counselor.role == User.Role.COUNSELOR:
                    CounselorNote.objects.create(attempt=attempt, counselor=counselor, note=row["counselor_notes"])
                    CounselorReview.objects.create(
                        attempt=attempt,
                        counselor=counselor,
                        approved=bool(row["approved_at"]),
                        reviewed_at=parse_dt(row["approved_at"]) or submitted,
                    )
            assignment.status = TestAssignment.Status.SUBMITTED
            assignment.save(update_fields=["status", "updated_at"])
            imported_attempts += 1

        AuditEvent.objects.create(
            organization=org,
            actor=approver,
            action="legacy.sqlite_import",
            entity_type="Organization",
            entity_public_id=org.public_id,
            metadata={"users": len(users), "students": len(profiles), "assignments": len(assignments), "attempts": imported_attempts},
        )
        conn.close()
        self.stdout.write(self.style.SUCCESS(
            f"Legacy import complete: users={len(users)}, students={len(profiles)}, assignments={len(assignments)}, attempts={imported_attempts}."
        ))
