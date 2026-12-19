"""چت: مشاور ↔ دانش‌آموزِ خودش و مشاور ↔ مشاور ناظرِ خودش؛ هیچ مسیر دیگری مجاز نیست."""
import pytest
from django.urls import reverse

from platform_core import chatstore
from platform_core.models import (
    CounselorStudentRelation, Organization, StudentProfile, SupervisorCounselorRelation, User,
)

pytestmark = pytest.mark.django_db


def _user(org, email, role, name):
    return User.objects.create_user(email=email, password="StrongPass123!", name=name, role=role, organization=org)


@pytest.fixture
def w():
    org = Organization.objects.create(name="Org", slug="org")
    c1 = _user(org, "c1@t.local", User.Role.COUNSELOR, "C1")
    c2 = _user(org, "c2@t.local", User.Role.COUNSELOR, "C2")
    sup = _user(org, "sup@t.local", User.Role.SUPERVISOR, "Sup")
    sup2 = _user(org, "sup2@t.local", User.Role.SUPERVISOR, "Sup2")
    SupervisorCounselorRelation.objects.create(organization=org, supervisor=sup, counselor=c1)
    u1 = _user(org, "09120000001", User.Role.STUDENT, "S1")
    u2 = _user(org, "09120000002", User.Role.STUDENT, "S2")
    p1 = StudentProfile.objects.create(user=u1, organization=org, student_code="1", created_by=c1)
    p2 = StudentProfile.objects.create(user=u2, organization=org, student_code="2", created_by=c2)
    CounselorStudentRelation.objects.create(organization=org, counselor=c1, student=p1, created_by=c1)
    CounselorStudentRelation.objects.create(organization=org, counselor=c2, student=p2, created_by=c2)
    return dict(org=org, c1=c1, c2=c2, sup=sup, sup2=sup2, u1=u1, u2=u2)


def _send(client, to, text):
    return client.post(reverse("chat_send", args=[to.id]), {"message": text})


def test_counselor_and_own_student_can_talk(client, w):
    client.force_login(w["c1"])
    assert _send(client, w["u1"], "سلام").status_code == 200
    client.force_login(w["u1"])
    r = client.get(reverse("chat_thread", args=[w["c1"].id]))
    assert r.status_code == 200 and "سلام" in r.content.decode()
    assert chatstore.count() == 1 and chatstore.is_read(w["u1"].id, w["c1"].id, 1)
    assert _send(client, w["c1"], "ممنون").status_code == 200


def test_counselor_and_own_supervisor_can_talk_both_ways(client, w):
    client.force_login(w["c1"])
    assert _send(client, w["sup"], "گزارش").status_code == 200
    client.force_login(w["sup"])
    assert _send(client, w["c1"], "دریافت شد").status_code == 200
    assert chatstore.count() == 2


@pytest.mark.parametrize("who,target", [
    ("c1", "u2"),    # مشاور ↔ دانش‌آموز مشاور دیگر
    ("u1", "c2"),    # دانش‌آموز ↔ مشاور دیگر
    ("u1", "sup"),   # دانش‌آموز ↔ ناظر
    ("c2", "sup"),   # مشاور ↔ ناظرِ مشاور دیگر
    ("sup2", "c1"),  # ناظرِ نامرتبط ↔ مشاور
    ("sup", "u1"),   # ناظر ↔ دانش‌آموز
])
def test_unrelated_pairs_are_forbidden(client, w, who, target):
    client.force_login(w[who])
    assert _send(client, w[target], "x").status_code == 403
    assert client.get(reverse("chat_thread", args=[w[target].id])).status_code == 403
    assert client.get(reverse("chat_poll", args=[w[target].id])).status_code == 403
    assert chatstore.count() == 0


def test_validation_and_login_required(client, w):
    assert client.get(reverse("chat_home")).status_code == 302
    client.force_login(w["c1"])
    assert _send(client, w["u1"], "   ").status_code == 400
    assert _send(client, w["u1"], "a" * 2001).status_code == 400


def test_poll_returns_only_new_messages_and_home_shows_unread(client, w):
    chatstore.send(w["org"].id, w["u1"].id, w["c1"].id, "۱")
    client.force_login(w["c1"])
    home = client.get(reverse("chat_home")).content.decode()
    assert "S1" in home and "chat-badge" in home
    d = client.get(reverse("chat_poll", args=[w["u1"].id]) + "?after=0").json()
    assert [m["body"] for m in d["messages"]] == ["۱"]
    assert client.get(reverse("chat_poll", args=[w["u1"].id]) + f"?after={d['messages'][0]['id']}").json()["messages"] == []


def test_home_has_support_and_notification_channel_and_tabs(client, w):
    client.force_login(w["u1"])
    html = client.get(reverse("chat_home")).content.decode()
    assert "پشتیبانی" in html and "اطلاع‌رسانی" in html and 'data-tab="group"' in html
    assert client.get(reverse("chat_support")).status_code == 200
    assert client.get(reverse("chat_channel")).status_code == 200


def test_support_and_channel_require_chat_role(client, w):
    assert client.get(reverse("chat_support")).status_code == 302
    admin = _user(w["org"], "ta@t.local", User.Role.TECH_ADMIN, "TA")
    client.force_login(admin)
    assert client.get(reverse("chat_support")).status_code == 403
    assert client.get(reverse("chat_channel")).status_code == 403
