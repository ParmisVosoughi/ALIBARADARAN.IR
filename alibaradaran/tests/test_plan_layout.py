"""ترتیب صفحه‌ها: «تقویم برنامه‌ها» همیشه بالاتر از «گزارش پیشرفت» (نمودارها) است."""
import pytest
from django.utils import timezone

from platform_core.models import (
    CounselorStudentRelation, Organization, StudentProfile, StudyPlanItem, SupervisorCounselorRelation, User,
)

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
    StudyPlanItem.objects.create(organization=org, student=prof, created_by=counselor, plan_date=timezone.localdate(),
                                 duration_minutes=60, grade="دهم", subject="ریاضی")
    return dict(counselor=counselor, sup=sup, stu=stu, prof=prof)


def _html(client, user, url):
    client.force_login(user)
    resp = client.get(url)
    assert resp.status_code == 200
    return resp.content.decode()


def _assert_calendar_first(html):
    cal, charts = html.index('class="cal"'), html.index("pp-grid")
    assert cal < charts


def test_student_my_plan_calendar_above_charts(client, world):
    html = _html(client, world["stu"], "/student/plan")
    # the student sees the day-card grid (_student_days.html), not the old month table
    assert html.index('class="sd"') < html.index("pp-grid")


def test_counselor_folder_calendar_above_charts(client, world):
    html = _html(client, world["counselor"], f"/students/{world['prof'].id}")
    # the folder now shows the weekly plan view (not the monthly calendar) first
    assert html.index('id="ws-plan"') < html.index("pp-grid")
    assert html.index('id="ws-plan"') < html.index('id="ws-progress"')


def test_supervisor_readonly_plan_calendar_above_charts(client, world):
    _assert_calendar_first(_html(client, world["sup"], f"/students/{world['prof'].id}/plan"))
