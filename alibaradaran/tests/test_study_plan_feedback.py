"""Supervisor («مشاور ناظر») feedback on study-plan items.

Flow: supervisor writes the flaws of a plan item -> the counselor sees them ->
the counselor confirms -> the confirmation (with its date) shows to the
supervisor. Everything is dated. Students never see any of it.
"""
import pytest
from django.urls import reverse
from django.utils import timezone

from platform_core.models import (
    AuditEvent, CounselorStudentRelation, Organization, StudentProfile, StudyPlanFeedback, StudyPlanItem,
    SupervisorCounselorRelation, User,
)
from webui.templatetags.jalali_tags import to_jalali

pytestmark = pytest.mark.django_db

FLAW = "حجم تست‌ها برای این بازه زیاد است"


def _user(org, email, role, name):
    return User.objects.create_user(email=email, password="StrongPass123!", name=name, role=role, organization=org)


@pytest.fixture
def world():
    org = Organization.objects.create(name="Org", slug="org")
    c1 = _user(org, "c1@t.local", User.Role.COUNSELOR, "C1")
    c2 = _user(org, "c2@t.local", User.Role.COUNSELOR, "C2")
    sup = _user(org, "sup@t.local", User.Role.SUPERVISOR, "Sup")
    sup2 = _user(org, "sup2@t.local", User.Role.SUPERVISOR, "Sup2")
    SupervisorCounselorRelation.objects.create(organization=org, supervisor=sup, counselor=c1)
    SupervisorCounselorRelation.objects.create(organization=org, supervisor=sup2, counselor=c2)
    u1 = _user(org, "s1@t.local", User.Role.STUDENT, "S1")
    u2 = _user(org, "s2@t.local", User.Role.STUDENT, "S2")
    p1 = StudentProfile.objects.create(user=u1, organization=org, student_code="1", created_by=c1)
    p2 = StudentProfile.objects.create(user=u2, organization=org, student_code="2", created_by=c2)
    CounselorStudentRelation.objects.create(organization=org, counselor=c1, student=p1, created_by=c1)
    CounselorStudentRelation.objects.create(organization=org, counselor=c2, student=p2, created_by=c2)
    item1 = StudyPlanItem.objects.create(organization=org, student=p1, created_by=c1, plan_date=timezone.localdate(),
                                         duration_minutes=90, grade="دهم", subject="ریاضی", test_count=60)
    item2 = StudyPlanItem.objects.create(organization=org, student=p2, created_by=c2, plan_date=timezone.localdate(),
                                         duration_minutes=60, grade="دهم", subject="فیزیک")
    return dict(org=org, c1=c1, c2=c2, sup=sup, sup2=sup2, u1=u1, u2=u2, p1=p1, p2=p2, item1=item1, item2=item2)


def _create_url(w, item="item1", student="p1"):
    return reverse("student_plan_feedback_create", args=[w[student].id, w[item].id])


def _feedback(w, text=FLAW, **extra):
    return StudyPlanFeedback.objects.create(organization=w["org"], item=w["item1"], supervisor=w["sup"], text=text, **extra)


def test_supervisor_writes_feedback_and_it_is_dated_and_audited(client, world):
    client.force_login(world["sup"])
    resp = client.post(_create_url(world), {"text": f"  {FLAW}  "})
    assert resp.status_code == 302
    assert resp["Location"] == f"/students/{world['p1'].id}/plan/{world['item1'].id}"
    fb = StudyPlanFeedback.objects.get()
    assert fb.text == FLAW and fb.supervisor == world["sup"] and fb.item == world["item1"]
    assert fb.created_at and fb.acknowledged_at is None and not fb.is_acknowledged
    assert AuditEvent.objects.filter(action="study_plan.feedback_create", actor=world["sup"]).exists()


@pytest.mark.parametrize("bad", ["", "   ", "x" * 2001])
def test_empty_or_too_long_feedback_is_rejected(client, world, bad):
    client.force_login(world["sup"])
    client.post(_create_url(world), {"text": bad})
    assert StudyPlanFeedback.objects.count() == 0


def test_counselor_sees_feedback_with_date_on_folder_and_home(client, world):
    fb = _feedback(world)
    client.force_login(world["c1"])
    folder = client.get(reverse("student_folder", args=[world["p1"].id])).content.decode()
    assert FLAW in folder and "ایرادات مشاور ناظر" in folder and "در انتظار تأیید مشاور" in folder
    assert to_jalali(fb.created_at, "time") in folder            # dated
    assert f"/plan/feedback/{fb.id}/acknowledge" in folder       # counselor can confirm
    assert f"/plan/{world['item1'].id}/feedback" not in folder   # ...but cannot write feedback
    home = client.get(reverse("counselor_home")).content.decode()
    assert "ایرادات مشاور ناظر" in home and FLAW in home


def test_counselor_confirms_and_supervisor_sees_the_dated_confirmation(client, world):
    fb = _feedback(world)
    client.force_login(world["c1"])
    resp = client.post(reverse("student_plan_feedback_acknowledge", args=[world["p1"].id, fb.id]))
    assert resp.status_code == 302
    fb.refresh_from_db()
    assert fb.is_acknowledged and fb.acknowledged_by == world["c1"]
    assert AuditEvent.objects.filter(action="study_plan.feedback_acknowledge", actor=world["c1"]).exists()
    stamp = fb.acknowledged_at
    # confirming again is a no-op and keeps the original date
    client.post(reverse("student_plan_feedback_acknowledge", args=[world["p1"].id, fb.id]))
    fb.refresh_from_db()
    assert fb.acknowledged_at == stamp
    # once confirmed the counselor's home no longer lists it as pending
    assert FLAW not in client.get(reverse("counselor_home")).content.decode()
    # the supervisor sees the confirmation and its date, on the dashboard and on the plan item
    client.force_login(world["sup"])
    dash = client.get(reverse("supervisor_dashboard")).content.decode()
    assert "تأیید مشاور" in dash and to_jalali(stamp, "time") in dash
    folder = client.get(reverse("student_folder", args=[world["p1"].id])).content.decode()
    assert "تأیید شد" in folder and to_jalali(stamp, "time") in folder


def test_supervisor_dashboard_shows_student_progress_and_folder_shows_charts(client, world):
    client.force_login(world["sup"])
    dash = client.get(reverse("supervisor_dashboard")).content.decode()
    assert "برنامهٔ مطالعاتی و نمودار دانش‌آموزان" in dash and "S1" in dash
    assert "S2" not in dash                                      # other supervisor's student
    folder = client.get(reverse("student_folder", args=[world["p1"].id])).content.decode()
    assert "pp-svg" in folder                                    # the weekly charts
    assert "/supervisor" in folder                               # back button
    assert f"/plan/{world['item1'].id}/feedback" in folder       # feedback field on the item
    assert "acknowledge" not in folder                           # supervisor cannot confirm


def test_supervisor_can_delete_only_own_unconfirmed_feedback(client, world):
    fb = _feedback(world)
    client.force_login(world["sup2"])
    assert client.post(reverse("student_plan_feedback_delete", args=[world["p1"].id, fb.id])).status_code == 403
    client.force_login(world["sup"])
    assert client.post(reverse("student_plan_feedback_delete", args=[world["p1"].id, fb.id])).status_code == 302
    assert StudyPlanFeedback.objects.count() == 0
    confirmed = _feedback(world, acknowledged_by=world["c1"], acknowledged_at=timezone.now())
    client.post(reverse("student_plan_feedback_delete", args=[world["p1"].id, confirmed.id]))
    assert StudyPlanFeedback.objects.filter(pk=confirmed.pk).exists()   # dated record stays


def test_access_boundaries(client, world):
    fb = _feedback(world)
    ack = reverse("student_plan_feedback_acknowledge", args=[world["p1"].id, fb.id])
    # counselor / student / other-scope supervisor cannot write feedback
    for user in ("c1", "u1", "sup2"):
        client.force_login(world[user])
        assert client.post(_create_url(world), {"text": "x"}).status_code == 403
    # a supervisor outside the chain cannot even reach the other student's plan item
    client.force_login(world["sup"])
    assert client.post(_create_url(world, "item2", "p2"), {"text": "x"}).status_code == 403
    # only the student's own counselor may confirm; supervisor and student may not
    for user in ("c2", "sup", "u1"):
        client.force_login(world[user])
        assert client.post(ack).status_code == 403
    fb.refresh_from_db()
    assert not fb.is_acknowledged and StudyPlanFeedback.objects.count() == 1
    # an item id from another student cannot be used through this student's URL
    client.force_login(world["sup"])
    assert client.post(reverse("student_plan_feedback_create", args=[world["p1"].id, world["item2"].id]), {"text": "x"}).status_code == 404


def test_student_never_sees_feedback(client, world):
    fb = _feedback(world, acknowledged_by=world["c1"], acknowledged_at=timezone.now())
    client.force_login(world["u1"])
    for name in ("student_my_plan", "student_dashboard", "user_home"):
        html = client.get(reverse(name), follow=True).content.decode()
        assert FLAW not in html and "ایرادات مشاور ناظر" not in html
    assert client.get(reverse("student_folder", args=[world["p1"].id])).status_code == 403
    assert client.post(reverse("student_plan_feedback_acknowledge", args=[world["p1"].id, fb.id])).status_code == 403


def test_feedback_history_keeps_several_dated_entries_per_item(client, world):
    client.force_login(world["sup"])
    client.post(_create_url(world), {"text": "ایراد اول"})
    client.post(_create_url(world), {"text": "ایراد دوم"})
    assert StudyPlanFeedback.objects.filter(item=world["item1"]).count() == 2
    html = client.get(reverse("student_folder", args=[world["p1"].id])).content.decode()
    assert "ایراد اول" in html and "ایراد دوم" in html


def test_supervisor_can_add_solution_next_to_the_flaw(client, world):
    client.force_login(world["sup"])
    resp = client.post(_create_url(world), {"text": FLAW, "solution": "  تعداد تست‌ها را نصف کنید  "})
    assert resp.status_code == 302
    fb = StudyPlanFeedback.objects.get()
    assert fb.text == FLAW and fb.solution == "تعداد تست‌ها را نصف کنید"
    # مشاور هم ایراد و هم راهکار را می‌بیند
    client.force_login(world["c1"])
    html = client.get(f"/students/{world['p1'].id}/plan/{world['item1'].id}").content.decode()
    assert FLAW in html and "تعداد تست‌ها را نصف کنید" in html


def test_solution_is_optional_and_length_limited(client, world):
    client.force_login(world["sup"])
    client.post(_create_url(world), {"text": FLAW})
    assert StudyPlanFeedback.objects.get().solution == ""
    StudyPlanFeedback.objects.all().delete()
    client.post(_create_url(world), {"text": FLAW, "solution": "x" * 2001})
    assert StudyPlanFeedback.objects.count() == 0
