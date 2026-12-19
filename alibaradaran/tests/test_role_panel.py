import pytest
from django.test import Client

from platform_core.models import (
    CounselorStudentRelation, Organization, StudentProfile, SupervisorCounselorRelation, User, UserProfile,
)

pytestmark = pytest.mark.django_db


def _org():
    return Organization.objects.get_or_create(slug="o", defaults={"name": "o"})[0]


def _user(role, email):
    return User.objects.create_user(email=email, password="pass12345", name=email, role=role, organization=_org())


def _login(user):
    c = Client()
    c.force_login(user)
    return c


def _student(counselor, n):
    u = _user(User.Role.STUDENT, f"0912000000{n}")
    sp, _ = StudentProfile.objects.get_or_create(user=u, defaults={"organization": _org(), "student_code": f"S{n}"})
    CounselorStudentRelation.objects.create(organization=_org(), counselor=counselor, student=sp)
    return sp


def test_only_admin_can_change_role():
    c1, c2 = _user(User.Role.COUNSELOR, "c1@x.ir"), _user(User.Role.COUNSELOR, "c2@x.ir")
    assert _login(c1).post(f"/users/{c2.id}/set-role", {"new_role": "SUPERVISOR"}).status_code == 403
    c2.refresh_from_db()
    assert c2.role == User.Role.COUNSELOR


def test_counselor_without_students_becomes_supervisor():
    admin, c = _user(User.Role.TECH_ADMIN, "a@x.ir"), _user(User.Role.COUNSELOR, "c@x.ir")
    sup = _user(User.Role.SUPERVISOR, "s@x.ir")
    SupervisorCounselorRelation.objects.create(organization=_org(), supervisor=sup, counselor=c)
    assert _login(admin).post(f"/users/{c.id}/set-role", {"new_role": "SUPERVISOR"}).status_code == 302
    c.refresh_from_db()
    assert c.role == User.Role.SUPERVISOR
    assert not SupervisorCounselorRelation.objects.filter(counselor=c, status="ACTIVE").exists()


def test_counselor_with_students_needs_replacement_and_moves_them():
    admin = _user(User.Role.TECH_ADMIN, "a2@x.ir")
    c, other = _user(User.Role.COUNSELOR, "c3@x.ir"), _user(User.Role.COUNSELOR, "c4@x.ir")
    sp = _student(c, 1)
    cl = _login(admin)
    cl.post(f"/users/{c.id}/set-role", {"new_role": "SUPERVISOR"})  # بدون مشاور جایگزین → رد می‌شود
    c.refresh_from_db()
    assert c.role == User.Role.COUNSELOR
    cl.post(f"/users/{c.id}/set-role", {"new_role": "SUPERVISOR", "new_counselor_id": other.id})
    c.refresh_from_db()
    assert c.role == User.Role.SUPERVISOR
    assert CounselorStudentRelation.objects.get(student=sp, status="ACTIVE").counselor_id == other.id


def test_cannot_change_self_student_or_admin_role():
    admin = _user(User.Role.TECH_ADMIN, "a3@x.ir")
    stu = _user(User.Role.STUDENT, "09129999999")
    cl = _login(admin)
    assert cl.post(f"/users/{admin.id}/set-role", {"new_role": "COUNSELOR"}).status_code == 404
    assert cl.post(f"/users/{stu.id}/set-role", {"new_role": "COUNSELOR"}).status_code == 404
    admin.refresh_from_db(); stu.refresh_from_db()
    assert admin.role == User.Role.TECH_ADMIN and stu.role == User.Role.STUDENT
    c = _user(User.Role.COUNSELOR, "c5@x.ir")
    cl.post(f"/users/{c.id}/set-role", {"new_role": "TECH_ADMIN"})  # نقش مقصد مجاز نیست
    c.refresh_from_db()
    assert c.role == User.Role.COUNSELOR


def test_panel_switch_keeps_counselor_role_and_changes_home_template():
    admin, c = _user(User.Role.TECH_ADMIN, "a4@x.ir"), _user(User.Role.COUNSELOR, "c6@x.ir")
    cc = _login(c)
    assert "panel-alt" not in cc.get("/counselor/home").content.decode()
    assert _login(admin).post(f"/users/{c.id}/set-panel", {"panel": "alt"}).status_code == 302
    c.refresh_from_db()
    assert c.role == User.Role.COUNSELOR
    assert UserProfile.objects.get(user=c).panel == "alt"
    assert "panel-alt" in cc.get("/counselor/home").content.decode()
    assert _login(admin).post(f"/users/{c.id}/set-panel", {"panel": "bogus"}).status_code == 302
    assert UserProfile.objects.get(user=c).panel == "alt"


def test_leaving_counselor_role_resets_panel():
    admin, c = _user(User.Role.TECH_ADMIN, "a5@x.ir"), _user(User.Role.COUNSELOR, "c7@x.ir")
    UserProfile.objects.update_or_create(user=c, defaults={"panel": "alt"})
    _login(admin).post(f"/users/{c.id}/set-role", {"new_role": "SUPERVISOR"})
    assert UserProfile.objects.get(user=c).panel == ""
