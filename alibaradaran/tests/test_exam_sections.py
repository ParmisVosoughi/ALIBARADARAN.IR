"""چند درس در یک آزمون درسی."""
import pytest
from django.urls import reverse

from platform_core.models import UploadedExam, UploadedExamAssignment
from webui import exam_sections
from webui.upload_quiz import grade

from tests.test_upload_quiz import _draft, w  # noqa: F401  (fixture)

pytestmark = pytest.mark.django_db


def test_parse_sections_rules():
    ok, err = exam_sections.parse_sections(["ریاضی", "فیزیک", ""], ["۲", "2", ""], 4)
    assert not err and [s["count"] for s in ok] == [2, 2]
    _, err = exam_sections.parse_sections(["ریاضی", "فیزیک"], ["3", "3"], 4)
    assert err and "جمع" in err[0]
    _, err = exam_sections.parse_sections(["", "فیزیک"], ["3", "1"], 4)
    assert err
    assert exam_sections.parse_sections(["ریاضی"], ["4"], 4) == ([], [])  # تک‌درسی


def test_section_stats_split_by_question_order():
    exam = UploadedExam(answer_key=[1, 2, 3, 4], choice_count=4, sections=[{"name": "الف", "count": 2}, {"name": "ب", "count": 2}])
    st = exam_sections.stats(exam, {"1": 1, "2": 1, "3": 3})
    assert (st[0]["correct"], st[0]["wrong"], st[0]["blank"], st[0]["percent"]) == (1, 1, 0, 50.0)
    assert (st[1]["correct"], st[1]["blank"]) == (1, 1) and st[1]["start"] == 3


def test_setup_saves_sections_and_student_sees_result(client, w):  # noqa: F811
    _draft(client, w, "2 4 1 3")
    exam = UploadedExam.objects.get()
    base = {"title": "آزمون ترکیبی", "hours": "1", "minutes": "0", "student_ids": [w["p1"].id], "show_answers": "1"}
    bad = client.post(reverse("upexam_setup", args=[exam.id]), {**base, "sec_name": ["ریاضی", "فیزیک"], "sec_count": ["3", "3"]})
    assert bad.status_code == 200 and UploadedExam.objects.get().status == "DRAFT"
    r = client.post(reverse("upexam_setup", args=[exam.id]), {**base, "sec_name": ["ریاضی", "فیزیک"], "sec_count": ["2", "2"]})
    assert r.status_code == 302
    exam.refresh_from_db()
    assert exam.sections == [{"name": "ریاضی", "count": 2}, {"name": "فیزیک", "count": 2}] and "ریاضی" in exam.course_name

    a = UploadedExamAssignment.objects.get()
    client.force_login(w["u1"])
    client.post(reverse("upexam_student_start", args=[a.id]))
    take = client.get(reverse("upexam_student", args=[a.id])).content.decode()
    assert "درس ریاضی" in take and "درس فیزیک" in take and take.count('class="ue-sec-h"') == 2
    client.post(reverse("upexam_student_save", args=[a.id]), {"q": 1, "v": 2})
    client.post(reverse("upexam_student_submit", args=[a.id]))
    a.refresh_from_db()
    assert a.status == "COMPLETED"
    page = client.get(reverse("upexam_student_result", args=[a.id]))
    assert "نتیجهٔ هر درس" in page.content.decode() and "ریاضی" in page.content.decode()
