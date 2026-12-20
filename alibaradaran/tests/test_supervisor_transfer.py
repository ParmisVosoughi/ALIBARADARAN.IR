import pytest
from django.urls import reverse
from platform_core.models import AuditEvent, CounselorStudentRelation, Organization, StudentProfile, SupervisorCounselorRelation, User
from platform_core.permissions import student_scope_for

pytestmark = pytest.mark.django_db


@pytest.fixture
def world():
    org = Organization.objects.create(name="Org", slug="org")
    other = Organization.objects.create(name="Other", slug="other")
    def user(email, role, organization=org):
        return User.objects.create_user(email=email, password="pass123456", name=email, role=role, organization=organization)
    w = {key: user(key + "@test.local", role) for key, role in (
        ("tech", User.Role.TECH_ADMIN), ("manager", User.Role.SUPERVISOR_MANAGER),
        ("sup", User.Role.SUPERVISOR), ("dest", User.Role.SUPERVISOR), ("c", User.Role.COUNSELOR),
        ("student", User.Role.STUDENT))}
    w["foreign"] = user("foreign@test.local", User.Role.SUPERVISOR, other)
    w["relation"] = SupervisorCounselorRelation.objects.create(organization=org, supervisor=w["sup"], counselor=w["c"])
    w["profile"] = StudentProfile.objects.create(user=w["student"], organization=org, student_code="1", created_by=w["c"])
    CounselorStudentRelation.objects.create(organization=org, counselor=w["c"], student=w["profile"])
    return w


def data(w):
    return {"counselor": w["c"].id, "source": w["sup"].id, "destination": w["dest"].id}


@pytest.mark.parametrize("actor", ["tech", "manager", "sup"])
def test_transfer_preserves_history_and_student_relationship(client, world, actor):
    w = world
    client.force_login(w[actor])
    url = reverse("transfer_counselor_supervisor")
    assert client.get(url).status_code == 200
    assert client.post(url, data(w)).status_code == 302
    w["relation"].refresh_from_db()
    assert w["relation"].status == "ENDED" and w["relation"].valid_to
    new = SupervisorCounselorRelation.objects.get(counselor=w["c"], status="ACTIVE")
    assert new.supervisor == w["dest"] and new.created_by == w[actor]
    assert w["profile"] in student_scope_for(w["dest"])
    assert w["profile"] not in student_scope_for(w["sup"])
    assert AuditEvent.objects.filter(action="counselor.supervisor_transfer", actor=w[actor]).exists()
    client.post(url, data(w))  # stale form cannot overwrite another transfer
    assert SupervisorCounselorRelation.objects.filter(counselor=w["c"]).count() == 2


def test_access_and_validation(client, world):
    w = world
    url = reverse("transfer_counselor_supervisor")
    client.force_login(w["c"])
    assert client.get(url).status_code == 403
    assert client.post(url, data(w)).status_code == 403
    client.force_login(w["dest"])
    assert w["c"].email not in client.get(url).content.decode()
    assert client.post(url, data(w)).status_code == 403
    client.force_login(w["tech"])
    assert client.post(url, {**data(w), "destination": w["foreign"].id}).status_code == 404
    assert client.post(url, {**data(w), "destination": w["sup"].id}).status_code == 302
    w["dest"].is_disabled = True
    w["dest"].save()
    assert client.post(url, data(w)).status_code == 404
    assert SupervisorCounselorRelation.objects.filter(counselor=w["c"], status="ACTIVE", supervisor=w["sup"]).exists()


def test_admin_inline_transfer_and_return(client, world):
    w = world
    client.force_login(w["tech"])
    response = client.get(reverse("admin_users"))
    assert response.status_code == 200
    html = response.content.decode()
    counselor_row = html.split(f'data-user-email="{w["c"].email}"', 1)[1].split('</tr>', 1)[0]
    student_row = html.split(f'data-user-email="{w["student"].email}"', 1)[1].split('</tr>', 1)[0]
    assert counselor_row.index('تغییر نقش ⇄') < counselor_row.index('انتقال به مشاور ناظر...')
    assert f'name="source" value="{w["sup"].id}"' in counselor_row
    assert f'<option value="{w["dest"].id}">' in counselor_row
    assert f'<option value="{w["sup"].id}">' not in counselor_row
    assert f'<option value="{w["foreign"].id}">' not in counselor_row
    assert 'انتقال به مشاور...' in student_row and 'انتقال به مشاور ناظر...' not in student_row
    assert 'انتقال مشاور به ناظر دیگر</a>' not in html
    response = client.post(reverse("transfer_counselor_supervisor"), {**data(w), "return_to": "admin_users"})
    assert response.url == reverse("admin_users")
    assert SupervisorCounselorRelation.objects.filter(counselor=w["c"], supervisor=w["dest"], status="ACTIVE").exists()
    assert client.post(reverse("transfer_counselor_supervisor"), {**data(w), "return_to": "admin_users"}).url == reverse("admin_users")


def test_inline_transfer_does_not_change_other_roles_redirect(client, world):
    w = world
    client.force_login(w["sup"])
    response = client.post(reverse("transfer_counselor_supervisor"), {**data(w), "return_to": "admin_users"})
    assert response.url == reverse("transfer_counselor_supervisor")
