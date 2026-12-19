"""Study plan (برنامه مطالعاتی): counselor writes it, student ticks + reports."""
import datetime

import pytest
from django.urls import reverse
from django.utils import timezone

from platform_core.models import (
    CounselorStudentRelation, Organization, StudentProfile, StudyPlanItem, SupervisorCounselorRelation, User,
)
from webui.templatetags.jalali_tags import gregorian_to_jalali, jalali_to_gregorian, parse_jalali_date

pytestmark = pytest.mark.django_db


def _user(org, email, role, name):
    return User.objects.create_user(email=email, password="StrongPass123!", name=name, role=role, organization=org)


@pytest.fixture
def world():
    org = Organization.objects.create(name="Org", slug="org")
    c1 = _user(org, "c1@t.local", User.Role.COUNSELOR, "C1")
    c2 = _user(org, "c2@t.local", User.Role.COUNSELOR, "C2")
    sup = _user(org, "sup@t.local", User.Role.SUPERVISOR, "Sup")
    SupervisorCounselorRelation.objects.create(organization=org, supervisor=sup, counselor=c1)
    u1 = _user(org, "s1@t.local", User.Role.STUDENT, "S1")
    u2 = _user(org, "s2@t.local", User.Role.STUDENT, "S2")
    p1 = StudentProfile.objects.create(user=u1, organization=org, student_code="1", created_by=c1)
    p2 = StudentProfile.objects.create(user=u2, organization=org, student_code="2", created_by=c2)
    CounselorStudentRelation.objects.create(organization=org, counselor=c1, student=p1, created_by=c1)
    CounselorStudentRelation.objects.create(organization=org, counselor=c2, student=p2, created_by=c2)
    return dict(org=org, c1=c1, c2=c2, sup=sup, u1=u1, u2=u2, p1=p1, p2=p2)


def _payload(**over):
    y, m, d = gregorian_to_jalali(*timezone.localdate().timetuple()[:3])
    data = {"plan_date": f"{y}/{m:02d}/{d:02d}", "duration_minutes": "90", "grade": "دهم", "subject": "ریاضی",
            "chapter": "1 و 2", "topic": "تابع", "test_count": "30", "question_count": "10"}
    data.update(over)
    return data


def test_jalali_roundtrip_and_parse():
    start = datetime.date(1995, 1, 1)
    for i in range(0, 365 * 50, 7):
        day = start + datetime.timedelta(i)
        assert jalali_to_gregorian(*gregorian_to_jalali(day.year, day.month, day.day)) == (day.year, day.month, day.day)
    assert parse_jalali_date("۱۴۰۳/۱۲/۳۰") == datetime.date(2025, 3, 20)
    assert parse_jalali_date("1404/12/30") is None  # 1404 is not a leap year
    assert parse_jalali_date("nonsense") is None


def test_duration_label_reads_naturally():
    label = lambda m: StudyPlanItem(duration_minutes=m).duration_label
    assert label(90) == "۱ ساعت و نیم" and label(30) == "نیم ساعت" and label(120) == "۲ ساعت"


def test_counselor_creates_plan_item_with_optional_time_slot(client, world):
    client.force_login(world["c1"])
    url = reverse("student_plan_create", args=[world["p1"].id])
    assert client.post(url, _payload(time_from="08:30", time_to="09:30")).status_code == 302
    item = StudyPlanItem.objects.get()
    assert (item.subject, item.grade, item.duration_minutes, item.test_count, item.question_count) == ("ریاضی", "دهم", 90, 30, 10)
    assert item.time_range_label == "۰۸:۳۰ تا ۰۹:۳۰" and item.created_by == world["c1"]
    # time slot is optional
    client.post(url, _payload(chapter="", topic="", test_count="", question_count=""))
    bare = StudyPlanItem.objects.order_by("-id").first()
    assert bare.time_from is None and bare.test_count is None
    # a counselor manages plans from the student's single workspace page, not
    # the read-only "student_plan" page (that one is for supervisors/admins)
    redirect = client.post(url, _payload(chapter="", topic="", test_count="", question_count=""))
    assert redirect["Location"] == f"/students/{world['p1'].id}#ws-plan"
    page = client.get(reverse("student_folder", args=[world["p1"].id]))
    assert page.status_code == 200 and "ریاضی" in page.content.decode()
    assert client.get(reverse("student_plan", args=[world["p1"].id]))["Location"] == f"/students/{world['p1'].id}#ws-plan"


@pytest.mark.parametrize("bad", [
    {"time_from": "08:30"},                       # only one of the two times
    {"time_from": "10:00", "time_to": "09:00"},   # end before start
    {"duration_minutes": "77"}, {"grade": "x"}, {"subject": "x"}, {"plan_date": "bad"},
    {"test_count": "-3"}, {"subject": "سایر", "subject_other": ""},
])
def test_invalid_plan_is_rejected(client, world, bad):
    client.force_login(world["c1"])
    client.post(reverse("student_plan_create", args=[world["p1"].id]), _payload(**bad))
    assert StudyPlanItem.objects.count() == 0


def test_other_subject_uses_custom_name(client, world):
    client.force_login(world["c1"])
    client.post(reverse("student_plan_create", args=[world["p1"].id]), _payload(subject="سایر", subject_other="منطق"))
    assert StudyPlanItem.objects.get().subject == "منطق"


def test_counselor_cannot_plan_for_another_counselors_student(client, world):
    client.force_login(world["c1"])
    assert client.post(reverse("student_plan_create", args=[world["p2"].id]), _payload()).status_code == 403
    assert client.get(reverse("student_plan", args=[world["p2"].id])).status_code == 403
    assert client.get(reverse("student_folder", args=[world["p2"].id])).status_code == 403
    assert StudyPlanItem.objects.count() == 0


def test_student_ticks_item_and_writes_report_counselor_sees_it(client, world):
    item = StudyPlanItem.objects.create(organization=world["org"], student=world["p1"], created_by=world["c1"],
                                        plan_date=timezone.localdate(), duration_minutes=60, grade="دهم", subject="شیمی")
    client.force_login(world["u1"])
    assert "شیمی" in client.get(reverse("student_plan_item", args=[item.id])).content.decode()
    resp = client.post(reverse("student_plan_update", args=[item.id]), {"is_done": "on", "student_report": "همه را حل کردم", "reported_test_count": "25", "reported_study_hours": "1.5"})
    assert resp.status_code == 302
    item.refresh_from_db()
    assert item.is_done and item.done_at and item.student_report == "همه را حل کردم"
    client.force_login(world["c1"])
    html = client.get(reverse("student_folder", args=[world["p1"].id])).content.decode()
    assert "همه را حل کردم" in html and "انجام شد" in html
    # student can untick again
    client.force_login(world["u1"])
    client.post(reverse("student_plan_update", args=[item.id]), {"student_report": "بعداً"})
    item.refresh_from_db()
    assert not item.is_done and item.done_at is None


def test_student_cannot_touch_another_students_item_or_counselor_pages(client, world):
    other = StudyPlanItem.objects.create(organization=world["org"], student=world["p2"], plan_date=timezone.localdate(),
                                         duration_minutes=60, grade="دهم", subject="فیزیک")
    client.force_login(world["u1"])
    assert client.post(reverse("student_plan_update", args=[other.id]), {"is_done": "on"}).status_code == 404
    assert client.get(reverse("student_plan", args=[world["p1"].id])).status_code == 403
    assert client.get(reverse("student_folder", args=[world["p1"].id])).status_code == 403
    assert client.post(reverse("student_plan_create", args=[world["p1"].id]), _payload()).status_code == 403
    other.refresh_from_db()
    assert not other.is_done


def test_supervisor_views_read_only_and_counselor_can_delete(client, world):
    item = StudyPlanItem.objects.create(organization=world["org"], student=world["p1"], plan_date=timezone.localdate(),
                                        duration_minutes=60, grade="دهم", subject="زیست‌شناسی")
    client.force_login(world["sup"])
    assert client.get(reverse("student_plan", args=[world["p1"].id])).status_code == 200
    assert client.post(reverse("student_plan_delete", args=[world["p1"].id, item.id])).status_code == 403
    assert client.post(reverse("student_plan_create", args=[world["p1"].id]), _payload()).status_code == 403
    client.force_login(world["c2"])
    assert client.post(reverse("student_plan_delete", args=[world["p1"].id, item.id])).status_code == 403
    client.force_login(world["c1"])
    resp = client.post(reverse("student_plan_delete", args=[world["p1"].id, item.id]))
    assert resp.status_code == 302 and resp["Location"] == f"/students/{world['p1'].id}#ws-plan"
    assert StudyPlanItem.objects.count() == 0


def test_plan_dates_show_the_weekday(client, world):
    StudyPlanItem.objects.create(organization=world["org"], student=world["p1"], plan_date=timezone.localdate(),
                                 duration_minutes=60, grade="دهم", subject="فیزیک")
    client.force_login(world["c1"])
    html = client.get(reverse("student_folder", args=[world["p1"].id])).content.decode()
    from webui.templatetags.jalali_tags import jalali_weekday
    assert jalali_weekday(timezone.localdate()) in html


def test_progress_report_percentages_for_counselor_and_student(client, world):
    today = timezone.localdate()
    StudyPlanItem.objects.create(organization=world["org"], student=world["p1"], plan_date=today,
                                 duration_minutes=60, grade="دهم", subject="فیزیک", is_done=True, done_at=timezone.now())
    StudyPlanItem.objects.create(organization=world["org"], student=world["p1"], plan_date=today,
                                 duration_minutes=60, grade="دهم", subject="شیمی")  # not done
    client.force_login(world["u1"])
    student_html = client.get(reverse("student_my_plan")).content.decode()
    assert "۵۰٪" in student_html or "50%" in student_html  # 1 of 2 hours done today == 50%
    assert "۱ ساعت" in student_html  # today's done amount
    client.force_login(world["c1"])
    counselor_html = client.get(reverse("student_folder", args=[world["p1"].id])).content.decode()
    assert "۵۰٪" in counselor_html
    students_html = client.get(reverse("counselor_dashboard")).content.decode()
    assert "۵۰٪" in students_html


def test_counselor_no_longer_has_the_exam_bank(client, world):
    client.force_login(world["c1"])
    assert client.get(reverse("assessment_library")).status_code == 403
    html = client.get(reverse("counselor_dashboard")).content.decode()
    assert "بانک آزمون" not in html


def test_student_plan_page_has_profile_progress_plan_and_an_exams_button(client, world):
    """The student's file is the plan page (rename + progress + plan tools);
    exams are on their own page, reached by a button from here."""
    client.force_login(world["c1"])
    html = client.get(reverse("student_folder", args=[world["p1"].id])).content.decode()
    for anchor in ("ws-profile", "ws-progress", "ws-plan"):
        assert f'id="{anchor}"' in html
    assert 'id="ws-exams"' not in html
    assert "/counselor/students/{}/set-name".format(world["p1"].id) in html
    assert "/students/{}/plan/create".format(world["p1"].id) in html
    assert "/students/{}/assign".format(world["p1"].id) not in html
    assert 'href="/students/{}/exams"'.format(world["p1"].id) in html


def test_student_exams_page_has_the_exam_tools_and_a_way_back(client, world):
    client.force_login(world["c1"])
    html = client.get(reverse("student_exams", args=[world["p1"].id])).content.decode()
    assert 'id="ws-exams"' in html
    assert "/students/{}/assign".format(world["p1"].id) in html
    assert 'href="/students/{}"'.format(world["p1"].id) in html  # back to the plan page


def test_counselor_drawer_has_my_students_but_no_exams_or_plans_links(client, world):
    client.force_login(world["c1"])
    html = client.get(reverse("counselor_home")).content.decode()
    assert 'href="/counselor"' in html and "دانش‌آموزان من" in html
    assert 'href="/counselor/plans"' not in html


def test_my_students_page_lists_study_hours_and_links_to_the_plan_page(client, world):
    today = timezone.localdate()
    StudyPlanItem.objects.create(organization=world["org"], student=world["p1"], plan_date=today,
                                 duration_minutes=90, grade="دهم", subject="فیزیک", is_done=True, done_at=timezone.now())
    client.force_login(world["c1"])
    html = client.get(reverse("counselor_dashboard")).content.decode()
    assert world["p1"].user.name in html
    assert "۱ ساعت و نیم" in html  # hours studied today
    assert 'href="/students/{}"'.format(world["p1"].id) in html
    assert "مشاهده پرونده" in html


def test_counselor_home_lists_students_and_recent_activity(client, world):
    from platform_core.models import TestAssignment, TestAttempt, TestVersion
    item = StudyPlanItem.objects.create(organization=world["org"], student=world["p1"], created_by=world["c1"],
                                        plan_date=timezone.localdate(), duration_minutes=60, grade="دهم", subject="شیمی")
    client.force_login(world["u1"])
    client.post(reverse("student_plan_update", args=[item.id]), {"is_done": "on", "student_report": "تمام شد", "reported_test_count": "0", "reported_study_hours": "1"})

    client.force_login(world["c1"])
    resp = client.get(reverse("counselor_home"))
    assert resp.status_code == 200
    html = resp.content.decode()
    assert world["p1"].user.name in html  # roster
    assert "تمام شد" in html  # activity notification with report text
    assert "گزارش نوشت" in html


def test_counselor_home_is_the_login_landing_page(client, world):
    resp = client.post(reverse("login"), {"email": world["c1"].email, "password": "StrongPass123!"})
    assert resp.status_code == 302 and resp["Location"] == "/counselor/home"


def test_diagnosis_disclaimer_removed_from_panels(client, world):
    """The 'این سامانه تشخیص پزشکی یا روان‌پزشکی ارائه نمی‌کند.' notice was
    removed from every panel by explicit request."""
    disclaimer = "این سامانه تشخیص پزشکی یا روان‌پزشکی ارائه نمی‌کند."
    client.force_login(world["u1"])
    assert disclaimer not in client.get(reverse("student_dashboard")).content.decode()


# ---- curriculum catalog (Lernito tree) drives the subject / chapter / topic pickers ----
def test_catalog_has_grades_subjects_chapters_and_topics():
    from webui.study_catalog import catalog_subjects, load_catalog
    catalog = load_catalog()
    assert set(catalog) == {"ریاضی و فیزیک", "علوم تجربی", "علوم انسانی"}
    assert {"فارسی", "فیزیک", "ریاضیات گسسته", "دین و زندگی"} <= catalog_subjects("دوازدهم")
    assert "ریاضیات گسسته" not in catalog_subjects("دهم")
    assert catalog_subjects("هفتم") == set()
    chapters = catalog["ریاضی و فیزیک"]["دوازدهم"]["فارسی"]
    assert "درس پنجم: دماوندیه" in chapters and chapters["درس پنجم: دماوندیه"]


def test_catalog_subject_is_accepted_and_saved(client, world):
    client.force_login(world["c1"])
    client.post(reverse("student_plan_create", args=[world["p1"].id]),
                _payload(grade="دوازدهم", subject="فارسی", chapter="درس پنجم: دماوندیه", topic="قلمرو فکری › معنی"))
    item = StudyPlanItem.objects.get()
    assert (item.grade, item.subject, item.chapter) == ("دوازدهم", "فارسی", "درس پنجم: دماوندیه")


def test_subject_from_another_grade_is_rejected(client, world):
    client.force_login(world["c1"])
    client.post(reverse("student_plan_create", args=[world["p1"].id]), _payload(grade="دهم", subject="ریاضیات گسسته"))
    assert StudyPlanItem.objects.count() == 0


# ---- گزارش دانش‌آموز: تعداد تست + ساعت مطالعه ----
def _plan_item(world, **over):
    data = dict(organization=world["org"], student=world["p1"], created_by=world["c1"],
                plan_date=timezone.localdate(), duration_minutes=60, grade="دهم", subject="شیمی")
    data.update(over)
    return StudyPlanItem.objects.create(**data)


def test_ticking_done_requires_test_count_and_study_hours(client, world):
    item = _plan_item(world)
    client.force_login(world["u1"])
    client.post(reverse("student_plan_update", args=[item.id]), {"is_done": "on", "student_report": "x"})
    item.refresh_from_db()
    assert not item.is_done
    client.post(reverse("student_plan_update", args=[item.id]), {"is_done": "on", "reported_test_count": "5"})
    item.refresh_from_db()
    assert not item.is_done


def test_student_report_saves_tests_and_hours_and_counselor_sees_them(client, world):
    item = _plan_item(world)
    client.force_login(world["u1"])
    resp = client.post(reverse("student_plan_update", args=[item.id]),
                       {"is_done": "on", "reported_test_count": "۲۰", "reported_study_hours": "۱/۵"})
    assert resp.status_code == 302
    item.refresh_from_db()
    assert item.is_done and item.reported_test_count == 20 and item.reported_study_minutes == 90
    assert item.reported_study_label == "۱ ساعت و نیم"
    assert "1.5" in client.get(reverse("student_plan_item", args=[item.id])).content.decode()
    client.force_login(world["c1"])
    html = client.get(reverse("student_folder", args=[world["p1"].id])).content.decode()
    assert "تست حل‌شده" in html and "۱ ساعت و نیم" in html


def test_invalid_reported_numbers_are_rejected(client, world):
    item = _plan_item(world)
    client.force_login(world["u1"])
    for bad in ({"reported_test_count": "abc", "reported_study_hours": "1"},
                {"reported_test_count": "5", "reported_study_hours": "30"},
                {"reported_test_count": "5", "reported_study_hours": "-1"}):
        client.post(reverse("student_plan_update", args=[item.id]), {"is_done": "on", **bad})
        item.refresh_from_db()
        assert not item.is_done and item.reported_study_minutes is None


def test_unticked_item_can_still_save_a_note_without_numbers(client, world):
    item = _plan_item(world)
    client.force_login(world["u1"])
    client.post(reverse("student_plan_update", args=[item.id]), {"student_report": "هنوز شروع نکردم"})
    item.refresh_from_db()
    assert not item.is_done and item.student_report == "هنوز شروع نکردم"


# ---- سؤال تشریحی (counselor plan form) ----
def test_counselor_can_plan_essay_questions(client, world):
    client.force_login(world["c1"])
    resp = client.post(reverse("student_plan_create", args=[world["p1"].id]), _payload(essay_count="۵"))
    assert resp.status_code == 302
    item = StudyPlanItem.objects.get()
    assert item.essay_count == 5
    html = client.get(reverse("student_folder", args=[world["p1"].id])).content.decode()
    assert "تشریحی" in html and 'name="essay_count"' in html
    client.post(reverse("student_plan_create", args=[world["p1"].id]), _payload(essay_count="-2"))
    assert StudyPlanItem.objects.count() == 1


def test_essay_count_is_optional(client, world):
    client.force_login(world["c1"])
    client.post(reverse("student_plan_create", args=[world["p1"].id]), _payload())
    assert StudyPlanItem.objects.get().essay_count is None


# ---- «خانه» برای همهٔ کاربران ----
@pytest.mark.parametrize("who", ["u1", "sup", "c1"])
def test_every_role_has_a_home_link_and_landing_page(client, world, who):
    resp = client.post(reverse("login"), {"email": world[who].email, "password": "StrongPass123!"})
    assert resp.status_code == 302
    landing = client.get(resp["Location"], follow=True)
    assert landing.status_code == 200
    html = landing.content.decode()
    assert "خانه" in html
    assert 'href="/home"' in html or 'href="/counselor/home"' in html


def test_all_other_roles_can_open_home(client, world):
    org = world["org"]
    for role, email in ((User.Role.SUPERVISOR_MANAGER, "sm@t.local"), (User.Role.TECH_ADMIN, "ta@t.local"),
                        (User.Role.PSYCHOMETRIC_APPROVER, "pa@t.local")):
        client.force_login(_user(org, email, role, email))
        resp = client.get(reverse("user_home"))
        assert resp.status_code == 200 and 'href="/home"' in resp.content.decode()


def test_student_home_shows_todays_plan_progress(client, world):
    _plan_item(world, duration_minutes=90, is_done=True, done_at=timezone.now())
    client.force_login(world["u1"])
    html = client.get(reverse("user_home")).content.decode()
    assert "برنامهٔ امروز" in html and "۱ ساعت و نیم" in html


def test_home_requires_login(client):
    resp = client.get(reverse("user_home"))
    assert resp.status_code == 302 and "login" in resp["Location"]


def test_progress_report_has_an_eight_week_hours_chart_for_both_roles(client, world):
    """The weekly-hours chart (last 8 weeks, peak flagged) is part of «گزارش پیشرفت»."""
    from webui.study_plan_stats import plan_progress, week_start

    today = timezone.localdate()
    this_week = week_start(today)
    for weeks_ago, minutes, done in ((0, 120, True), (2, 360, True), (5, 240, True), (5, 60, False), (9, 600, True)):
        StudyPlanItem.objects.create(
            organization=world["org"], student=world["p1"], created_by=world["c1"],
            plan_date=this_week - datetime.timedelta(days=7 * weeks_ago), duration_minutes=minutes,
            grade="دهم", subject="ریاضی", is_done=done,
        )
    weekly = plan_progress(list(world["p1"].study_plan_items.all()), today)["weekly"]
    assert len(weekly["columns"]) == 8
    assert weekly["columns"][-1]["is_current"] and weekly["columns"][-1]["done_hours"] == "۲"
    assert [c["is_peak"] for c in weekly["columns"]].count(True) == 1
    assert weekly["peak"]["done_hours"] == "۶"  # 9 weeks ago is outside the window

    client.force_login(world["u1"])
    assert "pp-svg" in client.get(reverse("student_my_plan")).content.decode()
    client.force_login(world["c1"])
    assert "pp-svg" in client.get(f"/students/{world['p1'].id}").content.decode()


def test_progress_report_has_a_weekly_questions_chart_split_into_tests_and_essays(client, world):
    """Stacked weekly chart: reported tests + essay questions of ticked items, last 8 weeks."""
    from webui.study_plan_stats import plan_progress, week_start

    today = timezone.localdate()
    this_week = week_start(today)

    def make(weeks_ago, done, **counts):
        StudyPlanItem.objects.create(
            organization=world["org"], student=world["p1"], created_by=world["c1"],
            plan_date=this_week - datetime.timedelta(days=7 * weeks_ago), duration_minutes=60,
            grade="دهم", subject="ریاضی", is_done=done, **counts,
        )

    make(0, True, test_count=30, essay_count=4, reported_test_count=25)
    make(0, False, test_count=20, essay_count=2)
    make(3, True, test_count=10, essay_count=None, reported_test_count=None)  # old tick, no report
    make(9, True, test_count=99, essay_count=99, reported_test_count=99)  # outside the window
    questions = plan_progress(list(world["p1"].study_plan_items.all()), today)["questions"]
    assert len(questions["columns"]) == 8
    current = questions["columns"][-1]
    assert current["is_current"] and current["tests"] == "۲۵" and current["essays"] == "۴" and current["total"] == "۲۹"
    assert questions["columns"][-4]["tests"] == "۱۰"
    assert questions["total_tests"] == "۳۵" and questions["total_essays"] == "۴"

    client.force_login(world["u1"])
    assert "pp-bar-essay" in client.get(reverse("student_my_plan")).content.decode()
    client.force_login(world["c1"])
    assert "pp-bar-essay" in client.get(f"/students/{world['p1'].id}").content.decode()


def test_student_reports_essays_and_they_feed_the_questions_chart(client, world):
    item = _plan_item(world, essay_count=6)
    client.force_login(world["u1"])
    # planned essays -> reporting how many were solved is required
    client.post(reverse("student_plan_update", args=[item.id]),
                {"is_done": "on", "reported_test_count": "5", "reported_study_hours": "1"})
    item.refresh_from_db()
    assert not item.is_done
    client.post(reverse("student_plan_update", args=[item.id]),
                {"is_done": "on", "reported_test_count": "5", "reported_study_hours": "1", "reported_essay_count": "۴"})
    item.refresh_from_db()
    assert item.is_done and item.reported_essay_count == 4
    html = client.get(reverse("student_plan_item", args=[item.id])).content.decode()
    assert 'name="reported_essay_count"' in html
    client.force_login(world["c1"])
    assert "تشریحی حل‌شده" in client.get(reverse("student_folder", args=[world["p1"].id])).content.decode()


def test_calendar_shows_items_and_item_pages_open(client, world):
    item = _plan_item(world)
    client.force_login(world["u1"])
    html = client.get(reverse("student_my_plan")).content.decode()
    assert "sd-tag" in html and f"/student/plan/{item.id}" in html
    assert client.get(reverse("student_plan_item", args=[item.id])).status_code == 200
    assert client.get(reverse("student_my_plan") + "?y=abc&m=99").status_code == 200
    client.force_login(world["c1"])
    assert f"/students/{world['p1'].id}/plan/{item.id}" in client.get(reverse("student_folder", args=[world["p1"].id])).content.decode()
    assert client.get(reverse("student_plan_item_view", args=[world["p1"].id, item.id])).status_code == 200
    client.force_login(world["u1"])
    assert client.get(reverse("student_plan_item_view", args=[world["p1"].id, item.id])).status_code == 403
