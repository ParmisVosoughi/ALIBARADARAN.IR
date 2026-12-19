"""«همراه»: consultation sessions, counselor analytics, student sessions, performance panel."""
import datetime

import pytest
from django.urls import reverse
from django.utils import timezone

from platform_core.models import (
    ConsultationSession, CounselorStudentRelation, Organization, StudentProfile, StudyPlanItem,
    SupervisorCounselorRelation, User,
)
from webui import hamrah_metrics as hm
from webui.templatetags.jalali_tags import gregorian_to_jalali

pytestmark = pytest.mark.django_db


def _user(org, email, role, name):
    return User.objects.create_user(email=email, password="StrongPass123!", name=name, role=role, organization=org)


@pytest.fixture
def world():
    org = Organization.objects.create(name="Org", slug="org")
    c1 = _user(org, "c1@t.local", User.Role.COUNSELOR, "C1")
    c2 = _user(org, "c2@t.local", User.Role.COUNSELOR, "C2")
    sup = _user(org, "sup@t.local", User.Role.SUPERVISOR, "Sup")
    mgr = _user(org, "mgr@t.local", User.Role.SUPERVISOR_MANAGER, "Mgr")
    tech = _user(org, "tech@t.local", User.Role.TECH_ADMIN, "Tech")
    SupervisorCounselorRelation.objects.create(organization=org, supervisor=sup, counselor=c1)
    u1 = _user(org, "09120000001", User.Role.STUDENT, "S1")
    u2 = _user(org, "09120000002", User.Role.STUDENT, "S2")
    p1 = StudentProfile.objects.create(user=u1, organization=org, student_code="1", created_by=c1)
    p2 = StudentProfile.objects.create(user=u2, organization=org, student_code="2", created_by=c2)
    CounselorStudentRelation.objects.create(organization=org, counselor=c1, student=p1, created_by=c1)
    CounselorStudentRelation.objects.create(organization=org, counselor=c2, student=p2, created_by=c2)
    return dict(org=org, c1=c1, c2=c2, sup=sup, mgr=mgr, tech=tech, u1=u1, u2=u2, p1=p1, p2=p2)


def _session(w, student="p1", counselor="c1", **kw):
    data = dict(organization=w["org"], student=w[student], counselor=w[counselor],
                scheduled_at=timezone.now() + datetime.timedelta(days=1))
    data.update(kw)
    return ConsultationSession.objects.create(**data)


def _when(delta_days=1):
    d = timezone.localdate() + datetime.timedelta(days=delta_days)
    y, m, day = gregorian_to_jalali(d.year, d.month, d.day)
    return f"{y}/{m:02d}/{day:02d}"


def test_counselor_creates_session_for_own_student_and_student_is_notified(client, world):
    client.force_login(world["c1"])
    r = client.post(reverse("hamrah_session_create"), {"student_id": world["p1"].id, "session_date": _when(), "session_time": "16:30", "duration_minutes": "45"})
    assert r.status_code == 302
    s = ConsultationSession.objects.get()
    assert s.counselor == world["c1"] and s.student == world["p1"]
    assert world["u1"].notifications.filter(kind="SESSION_SCHEDULED").exists()


def test_counselor_cannot_create_or_open_sessions_of_other_counselors_students(client, world):
    client.force_login(world["c1"])
    r = client.post(reverse("hamrah_session_create"), {"student_id": world["p2"].id, "session_date": _when(), "session_time": "16:30"})
    assert r.status_code == 404 and not ConsultationSession.objects.exists()
    other = _session(world, "p2", "c2")
    assert client.get(reverse("hamrah_session_edit", args=[other.id])).status_code == 404
    assert client.post(reverse("hamrah_session_delete", args=[other.id])).status_code == 404
    assert ConsultationSession.objects.filter(pk=other.id).exists()


def test_invalid_session_input_is_rejected(client, world):
    client.force_login(world["c1"])
    client.post(reverse("hamrah_session_create"), {"student_id": world["p1"].id, "session_date": "bad", "session_time": "99"})
    assert not ConsultationSession.objects.exists()


def test_report_sets_reported_at_and_future_session_cannot_be_held(client, world):
    client.force_login(world["c1"])
    s = _session(world, scheduled_at=timezone.now() - datetime.timedelta(hours=2))
    local = timezone.localtime(s.scheduled_at)
    y, m, d = gregorian_to_jalali(local.year, local.month, local.day)
    payload = {"status": "HELD", "session_date": f"{y}/{m:02d}/{d:02d}", "session_time": local.strftime("%H:%M"), "duration_minutes": "45", "summary": "خوب بود"}
    client.post(reverse("hamrah_session_edit", args=[s.id]), payload)
    s.refresh_from_db()
    assert s.status == "HELD" and s.reported_at is not None
    future = _session(world)
    client.post(reverse("hamrah_session_edit", args=[future.id]), {"status": "HELD", "summary": "x"})
    future.refresh_from_db()
    assert future.status == "SCHEDULED" and future.reported_at is None


def test_student_sees_only_shared_reports_and_never_private_note(client, world):
    shared = _session(world, status="HELD", summary="SHARED-SUMMARY", private_note="SECRET-NOTE", share_with_student=True,
                      reported_at=timezone.now(), scheduled_at=timezone.now() - datetime.timedelta(days=2))
    _session(world, status="HELD", summary="HIDDEN-SUMMARY", reported_at=timezone.now(), scheduled_at=timezone.now() - datetime.timedelta(days=3))
    _session(world, "p2", "c2", status="HELD", summary="OTHER-STUDENT", share_with_student=True, reported_at=timezone.now(), scheduled_at=timezone.now() - datetime.timedelta(days=1))
    client.force_login(world["u1"])
    html = client.get(reverse("hamrah_student_sessions")).content.decode()
    assert "SHARED-SUMMARY" in html and "HIDDEN-SUMMARY" not in html
    assert "SECRET-NOTE" not in html and "OTHER-STUDENT" not in html
    assert shared.id


def test_previous_counselor_loses_access_after_transfer(client, world):
    s = _session(world)
    rel = CounselorStudentRelation.objects.get(student=world["p1"], status="ACTIVE")
    rel.status, rel.valid_to = "ENDED", timezone.now()
    rel.save()
    CounselorStudentRelation.objects.create(organization=world["org"], counselor=world["c2"], student=world["p1"], created_by=world["c2"])
    client.force_login(world["c1"])
    assert client.get(reverse("hamrah_session_edit", args=[s.id])).status_code == 404
    client.force_login(world["c2"])
    assert client.get(reverse("hamrah_session_edit", args=[s.id])).status_code == 200


def test_role_gates(client, world):
    client.force_login(world["u1"])
    for name in ("hamrah_sessions", "hamrah_analytics", "hamrah_performance"):
        assert client.get(reverse(name)).status_code == 403
    client.force_login(world["c1"])
    assert client.get(reverse("hamrah_student_sessions")).status_code == 403
    assert client.get(reverse("hamrah_performance")).status_code == 403
    client.force_login(world["tech"])
    assert client.get(reverse("hamrah_performance")).status_code == 403


def test_pages_render_for_each_role(client, world):
    today = timezone.localdate()
    StudyPlanItem.objects.create(organization=world["org"], student=world["p1"], plan_date=today, duration_minutes=60, grade="دهم", subject="ریاضی", is_done=True, done_at=timezone.now())
    _session(world, scheduled_at=timezone.now() - datetime.timedelta(days=3))
    for user, names in ((world["c1"], ("hamrah_sessions", "hamrah_analytics")), (world["u1"], ("hamrah_student_sessions",)),
                        (world["mgr"], ("hamrah_performance", "hamrah_performance_export")), (world["sup"], ("hamrah_performance",))):
        client.force_login(user)
        for name in names:
            assert client.get(reverse(name)).status_code == 200, (user.role, name)


def test_supervisor_sees_only_own_counselors_manager_sees_all(client, world):
    client.force_login(world["sup"])
    html = client.get(reverse("hamrah_performance")).content.decode()
    assert "C1" in html and "C2" not in html
    assert client.get(reverse("hamrah_performance_detail", args=[world["c2"].id])).status_code == 403
    client.force_login(world["mgr"])
    html = client.get(reverse("hamrah_performance")).content.decode()
    assert "C1" in html and "C2" in html


def test_csv_export_neutralises_formulas(client, world):
    world["c1"].name = "=HYPERLINK(1)"
    world["c1"].save()
    client.force_login(world["mgr"])
    body = client.get(reverse("hamrah_performance_export")).content.decode("utf-8-sig")
    assert "'=HYPERLINK(1)" in body


def test_metrics_are_computed_from_real_rows(world):
    today = timezone.localdate()
    now = timezone.now()
    done = StudyPlanItem.objects.create(organization=world["org"], student=world["p1"], plan_date=today, duration_minutes=60, grade="دهم", subject="ریاضی", is_done=True, done_at=now)
    miss = StudyPlanItem.objects.create(organization=world["org"], student=world["p1"], plan_date=today, duration_minutes=60, grade="دهم", subject="فیزیک")
    late = _session(world, scheduled_at=now - datetime.timedelta(days=2))
    ok = _session(world, scheduled_at=now - datetime.timedelta(days=3), status="HELD", reported_at=now - datetime.timedelta(days=3, hours=-1))
    m = hm.counselor_metrics(world["c1"], [world["p1"]], [done, miss], [late, ok], today, 30, now)
    assert m["progress"] == 50 and m["timely_plan"] == 100
    assert m["report_rate"] == 50 and m["late_reports"] == 1
    row = hm.student_row(world["p1"], [done, miss], [late, ok], today, now)
    assert row["execution"] == 50 and row["status"] == "attention"
    assert hm.pct(0, 0) is None and hm.student_status(None) == "empty"
