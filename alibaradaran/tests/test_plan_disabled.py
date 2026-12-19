"""«حذف برنامه»: admin switches the study plan off for a counselor (exams only)."""
import pytest

from platform_core.models import (
    CounselorStudentRelation, Organization, StudentProfile, User, UserProfile,
)
from platform_core.permissions import plan_disabled_for

pytestmark = pytest.mark.django_db


def _user(org, email, role, name):
    return User.objects.create_user(email=email, password="StrongPass123!", name=name, role=role, organization=org)


@pytest.fixture
def world():
    org = Organization.objects.create(name="Org", slug="org")
    admin = _user(org, "a@t.local", User.Role.TECH_ADMIN, "Admin")
    c1 = _user(org, "c1@t.local", User.Role.COUNSELOR, "C1")
    c2 = _user(org, "c2@t.local", User.Role.COUNSELOR, "C2")
    u1 = _user(org, "s1@t.local", User.Role.STUDENT, "S1")
    u2 = _user(org, "s2@t.local", User.Role.STUDENT, "S2")
    p1 = StudentProfile.objects.create(user=u1, organization=org, student_code="1", created_by=c1)
    p2 = StudentProfile.objects.create(user=u2, organization=org, student_code="2", created_by=c2)
    CounselorStudentRelation.objects.create(organization=org, counselor=c1, student=p1, created_by=c1)
    CounselorStudentRelation.objects.create(organization=org, counselor=c2, student=p2, created_by=c2)
    return dict(org=org, admin=admin, c1=c1, c2=c2, u1=u1, u2=u2, p1=p1, p2=p2)


def test_only_admin_can_toggle_and_only_for_counselors(client, world):
    client.force_login(world["c1"])
    assert client.post(f"/users/{world['c1'].id}/set-plan-disabled", {"plan_disabled": "on"}).status_code == 403
    client.force_login(world["admin"])
    assert client.post(f"/users/{world['u1'].id}/set-plan-disabled", {"plan_disabled": "on"}).status_code == 404


def test_flag_affects_counselor_and_their_students_only(client, world):
    client.force_login(world["admin"])
    client.post(f"/users/{world['c1'].id}/set-plan-disabled", {"plan_disabled": "on"})
    assert plan_disabled_for(world["c1"]) and plan_disabled_for(world["u1"])
    assert not plan_disabled_for(world["c2"]) and not plan_disabled_for(world["u2"])

    client.force_login(world["c1"])
    assert client.post(f"/students/{world['p1'].id}/plan/create", {}).status_code == 403
    assert client.get(f"/students/{world['p1'].id}").status_code == 200
    assert b"ws-plan" not in client.get(f"/students/{world['p1'].id}").content
    assert client.get(f"/students/{world['p1'].id}/exams").status_code == 200

    client.force_login(world["u1"])
    assert client.get("/student/plan").status_code == 403
    assert client.get("/student").status_code == 200

    client.force_login(world["u2"])
    assert client.get("/student/plan").status_code == 200


def test_unticking_restores_plan(client, world):
    client.force_login(world["admin"])
    client.post(f"/users/{world['c1'].id}/set-plan-disabled", {"plan_disabled": "on"})
    client.post(f"/users/{world['c1'].id}/set-plan-disabled", {})
    assert not UserProfile.objects.get(user=world["c1"]).plan_disabled
    assert not plan_disabled_for(world["u1"])


def test_plan_disabled_counselor_can_still_create_student(client, world):
    """«حذف برنامه» disables only study-plan features, not student creation."""
    client.force_login(world["admin"])
    client.post(f"/users/{world['c1'].id}/set-plan-disabled", {"plan_disabled": "on"})

    client.force_login(world["c1"])
    response = client.post("/counselor/students/create", {
        "name": "Student New",
        "email": "۰۹۱۲۳۴۵۶۷۸۹",
        "password": "1234",
    })
    assert response.status_code == 302

    student_user = User.objects.get(email="09123456789")
    profile = StudentProfile.objects.get(user=student_user)
    assert CounselorStudentRelation.objects.filter(
        counselor=world["c1"], student=profile, status="ACTIVE", valid_to__isnull=True,
    ).exists()
    # The newly added student correctly inherits "plan off" from the counselor.
    assert plan_disabled_for(student_user)
