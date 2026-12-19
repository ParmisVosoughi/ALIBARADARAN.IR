import pytest
from django.test import Client
from platform_core.models import (
    CounselorStudentRelation, Organization, StudentProfile,
    SupervisorCounselorRelation, User,
)


@pytest.fixture
def org(db):
    return Organization.objects.create(name="Org", slug="org")


def mk(org, role, email):
    return User.objects.create_user(email=email, password="StrongPass!2345", name=email.split("@")[0], role=role, organization=org)


@pytest.mark.django_db
def test_tech_admin_deletes_users_of_every_role(org):
    admin = mk(org, User.Role.TECH_ADMIN, "admin@x.com")
    supervisor = mk(org, User.Role.SUPERVISOR, "sup@x.com")
    counselor = mk(org, User.Role.COUNSELOR, "cou@x.com")
    student = mk(org, User.Role.STUDENT, "stu@x.com")
    profile = StudentProfile.objects.create(user=student, organization=org, student_code="STU-1", created_by=counselor)
    CounselorStudentRelation.objects.create(organization=org, counselor=counselor, student=profile, created_by=supervisor)
    SupervisorCounselorRelation.objects.create(organization=org, supervisor=supervisor, counselor=counselor, created_by=admin)

    client = Client()
    assert client.login(email="admin@x.com", password="StrongPass!2345")
    page = client.get("/users")
    assert page.status_code == 200
    assert "stu@x.com" in page.content.decode()

    for target in (student, counselor, supervisor):
        response = client.post(f"/users/{target.id}/delete", follow=True)
        assert response.status_code == 200
        assert not User.objects.filter(pk=target.pk).exists()

    assert not StudentProfile.objects.exists()
    # deleted user can no longer authenticate
    assert Client().login(email="stu@x.com", password="StrongPass!2345") is False
    # admin remains, others intact
    assert User.objects.filter(pk=admin.pk).exists()


@pytest.mark.django_db
def test_non_admin_cannot_delete(org):
    counselor = mk(org, User.Role.COUNSELOR, "c2@x.com")
    victim = mk(org, User.Role.STUDENT, "v@x.com")
    client = Client()
    assert client.login(email="c2@x.com", password="StrongPass!2345")
    assert client.get("/users").status_code == 403
    assert client.post(f"/users/{victim.id}/delete").status_code == 403
    assert User.objects.filter(pk=victim.pk).exists()


@pytest.mark.django_db
def test_anonymous_cannot_delete(org):
    victim = mk(org, User.Role.STUDENT, "v3@x.com")
    response = Client().post(f"/users/{victim.id}/delete")
    assert response.status_code in (302, 403)
    assert User.objects.filter(pk=victim.pk).exists()


@pytest.mark.django_db
def test_admin_cannot_delete_self(org):
    admin = mk(org, User.Role.TECH_ADMIN, "a2@x.com")
    client = Client()
    client.login(email="a2@x.com", password="StrongPass!2345")
    client.post(f"/users/{admin.id}/delete", follow=True)
    assert User.objects.filter(pk=admin.pk).exists()


@pytest.mark.django_db
def test_counselor_deletes_only_own_student(org):
    admin = mk(org, User.Role.TECH_ADMIN, "admin3@x.com")
    mine = mk(org, User.Role.COUNSELOR, "mine@x.com")
    other = mk(org, User.Role.COUNSELOR, "other@x.com")
    s_mine = mk(org, User.Role.STUDENT, "s1@x.com")
    s_other = mk(org, User.Role.STUDENT, "s2@x.com")
    p_mine = StudentProfile.objects.create(user=s_mine, organization=org, student_code="STU-A", created_by=mine)
    p_other = StudentProfile.objects.create(user=s_other, organization=org, student_code="STU-B", created_by=other)
    CounselorStudentRelation.objects.create(organization=org, counselor=mine, student=p_mine, created_by=admin)
    CounselorStudentRelation.objects.create(organization=org, counselor=other, student=p_other, created_by=admin)

    client = Client()
    assert client.login(email="mine@x.com", password="StrongPass!2345")
    # someone else's student: denied, nothing deleted
    denied = client.post(f"/counselor/students/{p_other.id}/delete")
    assert denied.status_code in (403, 404)
    assert User.objects.filter(pk=s_other.pk).exists()
    # own student: deleted
    ok = client.post(f"/counselor/students/{p_mine.id}/delete", follow=True)
    assert ok.status_code == 200
    assert not User.objects.filter(pk=s_mine.pk).exists()
    assert not StudentProfile.objects.filter(pk=p_mine.pk).exists()
    assert User.objects.filter(pk=mine.pk).exists()


@pytest.mark.django_db
def test_admin_transfers_student_to_other_counselor(org):
    admin = mk(org, User.Role.TECH_ADMIN, "admin4@x.com")
    old = mk(org, User.Role.COUNSELOR, "old@x.com")
    new = mk(org, User.Role.COUNSELOR, "new@x.com")
    student = mk(org, User.Role.STUDENT, "s9@x.com")
    profile = StudentProfile.objects.create(user=student, organization=org, student_code="STU-T", created_by=old)
    CounselorStudentRelation.objects.create(organization=org, counselor=old, student=profile, created_by=admin)

    client = Client()
    assert client.login(email="admin4@x.com", password="StrongPass!2345")
    assert client.get("/users").status_code == 200
    resp = client.post(f"/users/{student.id}/transfer-counselor", {"new_counselor_id": new.id}, follow=True)
    assert resp.status_code == 200
    active = CounselorStudentRelation.objects.get(student=profile, status="ACTIVE", valid_to__isnull=True)
    assert active.counselor_id == new.id

    old_client = Client()
    assert old_client.login(email="old@x.com", password="StrongPass!2345")
    assert old_client.get(f"/students/{profile.id}").status_code in (403, 404)
    new_client = Client()
    assert new_client.login(email="new@x.com", password="StrongPass!2345")
    assert new_client.get(f"/students/{profile.id}").status_code == 200
