from django.core.management.base import BaseCommand
from django.db import transaction

from platform_core.models import (
    CounselorStudentRelation,
    Organization,
    StudentProfile,
    TestAssignment,
    TestVersion,
    User,
)
from platform_core.services import assign_test, import_catalog, start_attempt, submit_attempt


class Command(BaseCommand):
    help = "Create synthetic-only demo users, hierarchy, assessments, and deterministic assignments."

    def add_arguments(self, parser):
        parser.add_argument("--with-completed", action="store_true", help="Create one deterministic completed attempt for regression testing.")

    @transaction.atomic
    def handle(self, *args, **options):
        org, _ = Organization.objects.get_or_create(slug="demo-school", defaults={"name": "مرکز آموزشی نمونه"})
        users = {
            "counselor": ("afshari@example.com", "آقای افشاری", User.Role.COUNSELOR, False),
            "tech": ("admin@example.com", "مدیر فنی نمونه", User.Role.TECH_ADMIN, True),
            "student": ("sarina@example.com", "سارینا کریمی", User.Role.STUDENT, False),
            "second": ("mohammad@example.com", "محمد احمدی", User.Role.STUDENT, False),
        }
        created = {}
        for key, (email, name, role, staff) in users.items():
            user, _ = User.objects.get_or_create(email=email, defaults={"name": name, "role": role, "organization": org, "is_staff": staff})
            user.name, user.role, user.organization, user.is_staff = name, role, org, staff
            user.is_active, user.is_disabled = True, False
            user.set_password("Demo123!")
            user.plain_password = "Demo123!"
            user.save()
            created[key] = user

        student, _ = StudentProfile.objects.get_or_create(
            user=created["student"],
            defaults={"organization": org, "student_code": "STU-00001", "created_by": created["counselor"]},
        )
        second, _ = StudentProfile.objects.get_or_create(
            user=created["second"],
            defaults={"organization": org, "student_code": "STU-00002", "created_by": created["counselor"]},
        )
        for profile in (student, second):
            CounselorStudentRelation.objects.get_or_create(
                organization=org,
                counselor=created["counselor"],
                student=profile,
                status="ACTIVE",
                valid_to=None,
                defaults={"created_by": created["tech"]},
            )

        import_catalog(actor=created["tech"], publish_verified=True)
        versions = list(TestVersion.objects.filter(status=TestVersion.Status.PUBLISHED).select_related("test").order_by("test__code"))
        if versions and not TestAssignment.objects.filter(student=student, status__in=["ASSIGNED", "STARTED"]).exists():
            assign_test(actor=created["counselor"], student=student, test_version=versions[0])
        if options["with_completed"] and versions:
            assignment = TestAssignment.objects.filter(student=second, status=TestAssignment.Status.SUBMITTED).first()
            if assignment is None:
                assignment = assign_test(actor=created["counselor"], student=second, test_version=versions[min(1, len(versions) - 1)])
                attempt = start_attempt(assignment=assignment, student_user=created["second"])
                definition = attempt.execution_snapshot
                option = str(definition["options"][0]["value"])
                submit_attempt(
                    attempt=attempt,
                    student_user=created["second"],
                    responses={int(item["number"]): option for item in definition["items"]},
                )
        self.stdout.write(self.style.SUCCESS("Synthetic demo data created. Password: Demo123!"))
