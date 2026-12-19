"""آزمون درسی بدون API بیرونی (quiz24): ساخت از مسیر داخلی و نبودِ هرگونه خطا برای آزمون‌های قدیمی."""
import pytest
from django.urls import reverse

from platform_core.models import (
    AcademicQuiz, AcademicQuizAssignment, CounselorStudentRelation, Organization, StudentProfile, User,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def w(settings):
    settings.QUIZ24_API_KEY = ""
    settings.QUIZ24_SCHOOL_ID = ""
    org = Organization.objects.create(name="Org", slug="org")
    c = User.objects.create_user(email="c@t.local", password="StrongPass123!", name="C", role=User.Role.COUNSELOR, organization=org)
    u = User.objects.create_user(email="09120000001", password="StrongPass123!", name="S", role=User.Role.STUDENT, organization=org)
    p = StudentProfile.objects.create(user=u, organization=org, student_code="1", created_by=c)
    CounselorStudentRelation.objects.create(organization=org, counselor=c, student=p, created_by=c)
    quiz = AcademicQuiz.objects.create(organization=org, counselor=c, title="قدیمی", exam_code="1", grade_id=1, course_id=1, course_name="ریاضی")
    a = AcademicQuizAssignment.objects.create(quiz=quiz, student=p)
    return dict(c=c, u=u, quiz=quiz, a=a)


def test_new_quiz_goes_to_internal_builder(client, w):
    client.force_login(w["c"])
    r = client.get(reverse("quiz_new"))
    assert r.status_code == 302 and r["Location"] == "/counselor/quizzes/upload"
    assert client.get(reverse("quiz_catalog", args=["grades"])).status_code == 410


def test_counselor_pages_load_without_api_key(client, w):
    client.force_login(w["c"])
    assert client.get(reverse("quiz_counselor")).status_code == 200
    assert client.get(reverse("quiz_detail", args=[w["quiz"].id])).status_code == 200
    assert client.post(reverse("quiz_sync", args=[w["quiz"].id])).status_code == 302


def test_student_legacy_quiz_gives_message_not_error(client, w):
    client.force_login(w["u"])
    assert client.get(reverse("student_quizzes")).status_code == 200
    r = client.post(reverse("student_quiz_start", args=[w["a"].id]))
    assert r.status_code == 302 and r["Location"] == "/student/quizzes"
