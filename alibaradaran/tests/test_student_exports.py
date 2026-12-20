from io import BytesIO

import pytest
from django.test.utils import CaptureQueriesContext
from django.db import connection
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from platform_core.models import (
    CounselorStudentRelation, Organization, ScoreResult, StudentProfile, SupervisorCounselorRelation,
    Test, TestAssignment, TestAttempt, TestVersion, User, UserProfile,
)
from webui.views import _exam_results_rows

pytestmark = pytest.mark.django_db


@pytest.fixture
def graph():
    org = Organization.objects.create(name="one", slug="one")
    foreign_org = Organization.objects.create(name="two", slug="two")
    def user(name, role, organization=org):
        return User.objects.create_user(email=f"{name}@example.org", name=name, role=role, organization=organization, password="a strong password")
    counselor = user("counselor", User.Role.COUNSELOR)
    other = user("other", User.Role.COUNSELOR)
    supervisor = user("supervisor", User.Role.SUPERVISOR)
    manager = user("manager", User.Role.SUPERVISOR_MANAGER)
    admin = user("admin", User.Role.TECH_ADMIN)
    student = user("visible", User.Role.STUDENT)
    student.name = '=1+1'
    student.save()
    outside = user("hidden", User.Role.STUDENT)
    foreign = user("foreign", User.Role.STUDENT, foreign_org)
    p = StudentProfile.objects.create(user=student, organization=org, student_code="A-1", grade_level="دوازدهم", school_or_center="مدرسه")
    other_p = StudentProfile.objects.create(user=outside, organization=org, student_code="A-2")
    StudentProfile.objects.create(user=foreign, organization=foreign_org, student_code="F-1")
    UserProfile.objects.create(user=student, field_of_study="تجربی")
    CounselorStudentRelation.objects.create(organization=org, counselor=counselor, student=p)
    CounselorStudentRelation.objects.create(organization=org, counselor=other, student=other_p)
    SupervisorCounselorRelation.objects.create(organization=org, supervisor=supervisor, counselor=counselor)
    test = Test.objects.create(code="T1", title="Sample test")
    version = TestVersion.objects.create(test=test, version="1", definition_hash="x", scoring_hash="y")
    def result(profile, owner, score, reopened=False):
        assignment = TestAssignment.objects.create(organization=org, student=profile, test_version=version, assigned_by=owner, status="SUBMITTED")
        attempt = TestAttempt.objects.create(organization=org, assignment=assignment, test_version_id_snapshot=version.pk,
            scoring_version_id_snapshot=version.pk, definition_hash="x", scoring_hash="y", submitted_at=timezone.now(),
            reopened_at=timezone.now() if reopened else None)
        ScoreResult.objects.create(attempt=attempt, organization=org, total_score=score)
        return attempt
    attempt = result(p, counselor, 42)
    result(other_p, other, 17)
    result(p, counselor, 99, reopened=True)
    return locals()


def url(report, fmt):
    return reverse("student_export", args=[report, fmt])


def xlsx(response):
    return list(load_workbook(BytesIO(response.content), data_only=False).active.values)


@pytest.mark.parametrize("role,expected", [("counselor", 1), ("supervisor", 1), ("manager", 2), ("admin", 2)])
def test_roster_export_scoped_and_literal(client, graph, role, expected):
    client.force_login(graph[role])
    response = client.get(url("students", "xlsx"))
    assert response.status_code == 200 and response["Cache-Control"] == "no-store, private"
    wb = load_workbook(BytesIO(response.content), data_only=False)
    sheet = wb.active
    rows = list(sheet.values)
    assert len(rows) == expected + 1
    row = next(row for row in rows if row[3] == "A-1")
    assert row[1] == "=1+1" and row[4:7] == ("دوازدهم", "تجربی", "مدرسه")
    assert sheet.cell(row=rows.index(row) + 1, column=2).data_type == "s"
    assert "F-1" not in str(rows)


@pytest.mark.parametrize("role,expected", [("counselor", [42]), ("supervisor", [42]), ("manager", [42, 17])])
def test_result_exports_are_scoped_and_final(client, graph, role, expected):
    client.force_login(graph[role])
    response = client.get(url("results", "xlsx"))
    assert response.status_code == 200
    assert sorted(row[5] for row in xlsx(response)[1:]) == sorted(expected)
    pdf = client.get(url("results", "pdf"))
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")
    import pymupdf
    with pymupdf.open(stream=pdf.content, filetype="pdf") as doc:
        text = "".join(page.get_text() for page in doc)
        assert "99" not in text and "A-1" in text


def test_permissions_and_empty_pdf(client, graph):
    client.force_login(graph["admin"])
    assert client.get(url("results", "pdf")).status_code == 403
    assert client.get(url("students", "pdf")).status_code == 200
    graph["admin"].result_content_permission = True
    graph["admin"].save()
    assert client.get(url("results", "xlsx")).status_code == 200
    client.force_login(graph["student"])
    assert client.get(url("students", "pdf")).status_code == 403
    assert client.get(url("results", "xlsx")).status_code == 403
    client.force_login(graph["other"])
    assert client.get(url("students", "pdf")).content.startswith(b"%PDF-")
    assert client.get(url("unknown", "pdf")).status_code == 404
    assert client.post(url("students", "xlsx")).status_code == 405


def test_exam_results_bulk_query_and_reopened_excluded(graph):
    with CaptureQueriesContext(connection) as queries:
        rows, _, _ = _exam_results_rows(graph["version"], graph["org"], [], "date", "desc")
    assert len(queries) <= 3
    assert sorted(row["score"] for row in rows) == [17, 42]


def test_existing_exam_exports_and_permissions(client, graph):
    version = graph["version"]
    for actor, names in ((graph["supervisor"], ("own",)), (graph["manager"], ("all",))):
        client.force_login(actor)
        prefix = "supervisor_own_exam_results_export_" if names == ("own",) else "supervisor_exam_results_export_"
        x = client.get(reverse(prefix + "xlsx", args=[version.id]))
        pdf = client.get(reverse(prefix + "pdf", args=[version.id]))
        assert x.status_code == 200 and pdf.status_code == 200
        assert pdf.content.startswith(b"%PDF-") and pdf["Cache-Control"] == "no-store, private"
        wb = load_workbook(BytesIO(x.content), data_only=False)
        rows = list(wb.active.values)
        assert len(rows) == (3 if names == ("own",) else 4)
        assert next(c for row in wb.active.iter_rows() for c in row if c.value == "=1+1").data_type == "s"
    client.force_login(graph["counselor"])
    assert client.get(reverse("supervisor_exam_results_export_pdf", args=[version.id])).status_code == 403
    assert client.get(reverse("supervisor_own_exam_results_export_xlsx", args=[version.id])).status_code == 403


def test_conference_attendance_export_literal_and_scoped(client, graph):
    from conference.models import ConferenceRegistration
    from platform_core.models import Seminar
    seminar = Seminar.objects.create(kind=Seminar.Kind.CONFERENCE, title="Conference", created_by=graph["admin"])
    ConferenceRegistration.objects.create(seminar=seminar, full_name="=1+1", phone="09120000001",
        grade="12", field="Math", checked_in_at=timezone.now(), checked_in_by=graph["admin"],
        extra_answers=[{"label": "=2+2", "value": "=3+3"}])
    ConferenceRegistration.objects.create(seminar=seminar, full_name="Not present", phone="09120000002", grade="12", field="Math")
    client.force_login(graph["admin"])
    response = client.get(f"/conference/{seminar.id}/attendance.xlsx")
    assert response.status_code == 200 and response["Cache-Control"] == "no-store, private"
    sheet = load_workbook(BytesIO(response.content), data_only=False).active
    assert sheet.max_row == 2
    assert sheet["C2"].value == "=1+1" and sheet["C2"].data_type == "s"
    assert sheet["L1"].value == "=2+2" and sheet["L1"].data_type == "s"
    assert sheet["L2"].value == "=3+3" and sheet["L2"].data_type == "s"
    client.force_login(graph["student"])
    assert client.get(f"/conference/{seminar.id}/attendance.xlsx").status_code == 403


def test_academic_exports_follow_exam_ownership(client, graph):
    from platform_core.models import AcademicQuiz, AcademicQuizAssignment, UploadedExam, UploadedExamAssignment
    own = UploadedExam.objects.create(organization=graph["org"], counselor=graph["counselor"], title="Own exam")
    other = UploadedExam.objects.create(organization=graph["org"], counselor=graph["other"], title="Other exam")
    UploadedExamAssignment.objects.create(exam=own, student=graph["other_p"], status="COMPLETED", score=50)
    UploadedExamAssignment.objects.create(exam=other, student=graph["p"], status="COMPLETED", score=90)
    quiz = AcademicQuiz.objects.create(organization=graph["org"], counselor=graph["counselor"], title="Legacy", exam_code="1", grade_id=1, course_id=1)
    AcademicQuizAssignment.objects.create(quiz=quiz, student=graph["p"], status="COMPLETED", score=70)
    client.force_login(graph["counselor"])
    response = client.get(url("academic", "xlsx"))
    assert response.status_code == 200
    rows = xlsx(response)
    assert len(rows) == 3
    assert sorted(row[5] for row in rows[1:]) == [50, 70]
    assert client.get(url("academic", "pdf")).content.startswith(b"%PDF-")
    client.force_login(graph["other"])
    assert [row[5] for row in xlsx(client.get(url("academic", "xlsx")))[1:]] == [90]
    client.force_login(graph["manager"])
    assert client.get(url("academic", "xlsx")).status_code == 403


@pytest.mark.parametrize("actor,path", [("counselor", "/counselor"), ("supervisor", "/supervisor"),
                                       ("manager", "/supervisor/manager"), ("admin", "/users")])
def test_report_links_available_in_dashboards(client, graph, actor, path):
    client.force_login(graph[actor])
    html = client.get(path).content.decode()
    assert url("students", "pdf") in html and url("students", "xlsx") in html
    assert (url("results", "pdf") in html) == (actor != "admin")
    assert (url("academic", "xlsx") in html) == (actor == "counselor")


def test_seminar_export_treats_labels_and_answers_as_text():
    from platform_core.reports import build_seminar_xlsx
    summary = {"registered": 1, "approved": 0, "pending": 1, "rejected": 0}
    rows = [{"code": "A1", "values": ["=1+1"], "registered_at": None, "status": "pending", "has_receipt": False}]
    book = load_workbook(build_seminar_xlsx(title="seminar", labels=["=2+2"], summary=summary, rows=rows))
    assert book.active["C3"].value == "=2+2" and book.active["C3"].data_type == "s"
    assert book.active["C4"].value == "=1+1" and book.active["C4"].data_type == "s"


def test_phone_numbers_are_complete_in_roster_and_exam_reports(client, graph):
    student = graph["student"]
    student.email = "09123456789"
    student.save()
    client.force_login(graph["counselor"])
    roster_xlsx = xlsx(client.get(url("students", "xlsx")))
    assert roster_xlsx[1][2] == "09123456789"
    import pymupdf
    roster_pdf = client.get(url("students", "pdf"))
    with pymupdf.open(stream=roster_pdf.content, filetype="pdf") as doc:
        assert "09123456789" in "".join(p.get_text() for p in doc)
    client.force_login(graph["manager"])
    workbook = load_workbook(BytesIO(client.get(reverse("supervisor_exam_results_export_xlsx", args=[graph["version"].id])).content))
    assert any(cell.value == "09123456789" for row in workbook.active.iter_rows() for cell in row)
    pdf = client.get(reverse("supervisor_exam_results_export_pdf", args=[graph["version"].id]))
    with pymupdf.open(stream=pdf.content, filetype="pdf") as doc:
        assert "۰۹۱۲۳۴۵۶۷۸۹" in "".join(p.get_text() for p in doc)
