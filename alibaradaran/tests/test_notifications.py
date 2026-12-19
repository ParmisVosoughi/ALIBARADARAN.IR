"""اعلان‌ها: پنل خانه (دسکتاپ)، زنگولهٔ نوار بالا (موبایل) و صفحهٔ «مشاهده همه»."""
import pytest
from django.urls import reverse
from django.utils import timezone

from platform_core.models import (
    CounselorStudentRelation, Notification, Organization, StudentProfile, StudyPlanItem,
    SupervisorCounselorRelation, User,
)
from webui.notifications import notifications_for, unread_count

pytestmark = pytest.mark.django_db


def _user(org, email, role, name):
    return User.objects.create_user(email=email, password="StrongPass123!", name=name, role=role, organization=org)


@pytest.fixture
def world():
    org = Organization.objects.create(name="Org", slug="org")
    counselor = _user(org, "c@t.local", User.Role.COUNSELOR, "مشاور")
    sup = _user(org, "sup@t.local", User.Role.SUPERVISOR, "ناظر")
    SupervisorCounselorRelation.objects.create(organization=org, supervisor=sup, counselor=counselor)
    stu = _user(org, "s@t.local", User.Role.STUDENT, "دانش‌آموز")
    prof = StudentProfile.objects.create(user=stu, organization=org, student_code="1", created_by=counselor)
    CounselorStudentRelation.objects.create(organization=org, counselor=counselor, student=prof, created_by=counselor)
    admin = _user(org, "a@t.local", User.Role.TECH_ADMIN, "مدیر")
    return dict(org=org, counselor=counselor, sup=sup, stu=stu, prof=prof, admin=admin)


def _login(client, user):
    client.force_login(user)
    return client


def _notify(w, user, title="اعلان آزمایشی", kind="ASSESSMENT_ASSIGNED"):
    return Notification.objects.create(organization=w["org"], recipient=user, kind=kind, title=title, body="متن")


@pytest.mark.parametrize("who", ["stu", "sup", "admin"])
def test_every_role_home_has_panel_and_bell(client, world, who):
    _notify(world, world[who])
    html = _login(client, world[who]).get("/home").content.decode()
    assert 'id="notif-drawer"' in html and "notif-panel" in html
    assert "اعلان آزمایشی" in html
    assert 'class="notif-bell"' in html and "data-notif-open" in html
    assert "notifications.css" in html and "notif_drawer.js" in html


def test_counselor_home_uses_panel_with_student_events(client, world):
    StudyPlanItem.objects.create(
        organization=world["org"], student=world["prof"], created_by=world["counselor"],
        plan_date=timezone.localdate(), duration_minutes=60, grade="دهم", subject="ریاضی",
        student_report="گزارش من", is_done=True,
    )
    html = _login(client, world["counselor"]).get("/counselor/home").content.decode()
    assert "notif-panel" in html and "دانش‌آموز گزارش نوشت" in html and "گزارش من" in html


def test_empty_state_for_users_without_notifications(client, world):
    html = _login(client, world["admin"]).get("/home").content.decode()
    assert "اعلان جدیدی ندارید" in html


def test_users_only_see_their_own_notifications(client, world):
    _notify(world, world["stu"], title="فقط برای دانش‌آموز")
    html = _login(client, world["sup"]).get("/notifications").content.decode()
    assert "فقط برای دانش‌آموز" not in html


def test_unread_badge_and_mark_read_on_visit(client, world):
    _notify(world, world["stu"])
    _notify(world, world["stu"], title="دوم")
    _login(client, world["stu"])
    assert unread_count(world["stu"]) == 2
    assert 'class="notif-badge"' in client.get("/home").content.decode()
    page = client.get("/notifications").content.decode()
    assert "اعلان آزمایشی" in page and "دوم" in page
    assert unread_count(world["stu"]) == 0
    assert 'class="notif-badge"' not in client.get("/home").content.decode()


def test_notifications_requires_login(client):
    resp = client.get("/notifications")
    assert resp.status_code == 302 and "/login" in resp["Location"]


def test_plan_create_notifies_student(client, world):
    _login(client, world["counselor"])
    today = timezone.localdate()
    from webui.templatetags.jalali_tags import to_jalali
    resp = client.post(reverse("student_plan_create", args=[world["prof"].id]), {
        "plan_date": to_jalali(today), "duration_minutes": "60", "grade": "دهم",
        "field": "", "subject": "ریاضی", "chapter": "", "topic": "",
    })
    assert resp.status_code == 302
    assert StudyPlanItem.objects.filter(student=world["prof"]).exists()
    assert Notification.objects.filter(recipient=world["stu"], kind="PLAN_ITEM_ADDED").exists()
    feed = notifications_for(world["stu"])
    assert feed and feed[0]["icon"] == "calendar"


def test_time_ago_filter():
    from datetime import timedelta
    from webui.templatetags.jalali_tags import time_ago
    now = timezone.now()
    assert time_ago(now) == "همین الان"
    assert time_ago(now - timedelta(hours=5)) == "۵ ساعت پیش"
    assert time_ago(now - timedelta(minutes=7)) == "۷ دقیقه پیش"
    assert time_ago(now - timedelta(days=2)) == "۲ روز پیش"


def test_plan_create_notifies_supervisor(client, world):
    """وقتی مشاور برنامه اضافه می‌کند، مشاور ناظرِ او اعلان می‌گیرد."""
    _login(client, world["counselor"])
    from webui.templatetags.jalali_tags import to_jalali
    client.post(reverse("student_plan_create", args=[world["prof"].id]), {
        "plan_date": to_jalali(timezone.localdate()), "duration_minutes": "60", "grade": "دهم",
        "field": "", "subject": "ریاضی", "chapter": "", "topic": "",
    })
    row = Notification.objects.get(recipient=world["sup"], kind="PLAN_ITEM_ADDED_SUPERVISOR")
    assert world["counselor"].name in row.title and world["stu"].name in row.body and "ریاضی" in row.body
    feed = notifications_for(world["sup"])
    assert feed and feed[0]["icon"] == "calendar" and feed[0]["url"] == "/supervisor#sup-plans"
    # کاربر دیگری (مثلاً دانش‌آموز) این اعلان ناظر را نمی‌گیرد
    assert not Notification.objects.filter(recipient=world["stu"], kind="PLAN_ITEM_ADDED_SUPERVISOR").exists()


def test_drawer_lists_recent_and_full_page_shows_all(client, world):
    for i in range(8):
        _notify(world, world["sup"], title=f"اعلان شمارهٔ {i}")
    _login(client, world["sup"])
    home = client.get("/home").content.decode()
    assert all(f"اعلان شمارهٔ {i}" in home for i in range(8))
    assert 'href="/notifications"' in home and "مشاهده همه" in home
    full = client.get("/notifications").content.decode()
    assert all(f"اعلان شمارهٔ {i}" in full for i in range(8))


def test_notifications_older_than_a_week_are_hidden_and_deleted(client, world):
    from datetime import timedelta
    old = _notify(world, world["stu"], title="اعلان قدیمی")
    Notification.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=8))
    _notify(world, world["stu"], title="اعلان تازه")
    html = _login(client, world["stu"]).get("/home").content.decode()
    assert "اعلان تازه" in html and "اعلان قدیمی" not in html
    assert not Notification.objects.filter(pk=old.pk).exists()


def test_purge_command_deletes_expired_for_everyone(world):
    from datetime import timedelta
    from django.core.management import call_command
    old = _notify(world, world["sup"], title="قدیمی")
    Notification.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=9))
    fresh = _notify(world, world["sup"], title="تازه")
    call_command("purge_notifications")
    assert not Notification.objects.filter(pk=old.pk).exists()
    assert Notification.objects.filter(pk=fresh.pk).exists()


def test_read_endpoint_marks_all_read(client, world):
    _notify(world, world["stu"])
    _login(client, world["stu"])
    assert client.get("/notifications/read").status_code == 405
    assert client.post("/notifications/read").status_code == 200
    assert unread_count(world["stu"]) == 0
