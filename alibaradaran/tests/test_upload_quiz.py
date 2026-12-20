"""آزمون از روی فایل: استخراج متن سوال‌ها، بررسی/ویرایش، تخصیص به دانش‌آموزان خود و مشاوران دیگر (همان سازمان)، ویرایش آزمون، تصحیح و دسترسی به فایل‌ها."""
import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from platform_core.models import (
    CounselorStudentRelation, Organization, StudentProfile, UploadedExam, UploadedExamAssignment, User,
)
from webui import exam_text
from webui.upload_quiz import grade

pytestmark = pytest.mark.django_db

PASTE = "\n".join(f"{i}) سوال شمارهٔ {i} چیست؟\n1) الف{i} 2) ب{i} 3) ج{i} 4) د{i}" for i in range(1, 5))


def _user(org, email, role, name):
    return User.objects.create_user(email=email, password="StrongPass123!", name=name, role=role, organization=org)


def _png(name="a.png"):
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "white").save(buf, "PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def w():
    org = Organization.objects.create(name="Org", slug="org")
    c1 = _user(org, "c1@t.local", User.Role.COUNSELOR, "C1")
    c2 = _user(org, "c2@t.local", User.Role.COUNSELOR, "C2")
    u1 = _user(org, "09120000001", User.Role.STUDENT, "S1")
    u2 = _user(org, "09120000002", User.Role.STUDENT, "S2")
    p1 = StudentProfile.objects.create(user=u1, organization=org, student_code="1", created_by=c1)
    p2 = StudentProfile.objects.create(user=u2, organization=org, student_code="2", created_by=c2)
    CounselorStudentRelation.objects.create(organization=org, counselor=c1, student=p1, created_by=c1)
    CounselorStudentRelation.objects.create(organization=org, counselor=c2, student=p2, created_by=c2)
    return dict(org=org, c1=c1, c2=c2, u1=u1, u2=u2, p1=p1, p2=p2)


def _kt(text):
    """«2 4 1 3» ← {q1_correct: 2, q2_correct: 4, ...} (همان چیزی که فرم می‌فرستد)."""
    return {f"q{i}_correct": v for i, v in enumerate(text.split(), start=1)}


def _draft(client, w, key="2 4 1 3", answers=False):
    """آزمون پاسخ‌برگ با ۴ سوال، از راه صفحهٔ آپلود؛ key = گزینه‌های درست (خالی = هیچ‌کدام)."""
    from platform_core.models import UploadedExamFile
    from webui.upload_quiz import _exam_dir

    client.force_login(w["c1"])
    r = client.post(reverse("upexam_upload"), {"questions": [_png("q1.png")], "qcount": "4", "choices": "4"})
    assert r.status_code == 302 and r["Location"].endswith("/review")
    exam = UploadedExam.objects.get()
    for q, k in zip(exam.questions.all(), [int(x) for x in key.split()]):
        q.correct = k
        q.save(update_fields=["correct"])
    if answers:  # پاسخ‌نامهٔ آزمون‌های قدیمی که هنوز بعد از پایان نمایش داده می‌شود
        (_exam_dir(exam.id) / "key.png").write_bytes(_png("key.png").read())
        UploadedExamFile.objects.create(exam=exam, kind="ANSWERS", stored_name="key.png", original_name="key.png", content_type="image/png")
    return exam


def _activate(client, w, exam, **over):
    data = {"title": "ریاضی", "course_name": "ریاضی", "hours": "1", "minutes": "30", "show_answers": "1",
            "student_ids": [w["p1"].id]}
    data.update(over)
    r = client.post(reverse("upexam_setup", args=[exam.id]), data)
    exam.refresh_from_db()
    return r


# ---------------------------------------------------------------- extraction
# ---------------------------------------------------------------- counselor flow
def test_upload_needs_valid_input(client, w):
    client.force_login(w["c1"])
    fake = SimpleUploadedFile("x.pdf", b"not a pdf at all", content_type="application/pdf")
    assert client.post(reverse("upexam_upload"), {"questions": [fake]}).status_code == 200
    assert client.post(reverse("upexam_upload"), {}).status_code == 200
    assert not UploadedExam.objects.exists()


def test_review_then_setup_creates_exam_for_own_and_other_counselors_students(client, w):
    exam = _draft(client, w, key="")
    assert client.get(reverse("upexam_setup", args=[exam.id])).status_code == 302  # هنوز گزینهٔ درست ندارد
    post = {"qcount": 4, "action": "next", **_kt("2 2 2 2")}
    r = client.post(reverse("upexam_review", args=[exam.id]), post)
    assert r.status_code == 302 and r["Location"].endswith("/setup")
    assert [q.correct for q in exam.questions.all()] == [2, 2, 2, 2]
    page = client.get(reverse("upexam_setup", args=[exam.id])).content.decode()
    assert "دانش‌آموزان من" in page and "مشاور: C2" in page and "S2" in page  # دانش‌آموز مشاور دیگر هم قابل انتخاب است
    assert _activate(client, w, exam, student_ids=[w["p1"].id, w["p2"].id]).status_code == 302
    assert exam.status == "ACTIVE" and exam.answer_key == [2, 2, 2, 2] and exam.exam_minutes == 90
    assert set(exam.assignments.values_list("student_id", flat=True)) == {w["p1"].id, w["p2"].id}


def test_cannot_assign_students_of_another_organization(client, w):
    other = Organization.objects.create(name="Other", slug="other")
    stranger = StudentProfile.objects.create(user=_user(other, "09120000009", User.Role.STUDENT, "X"), organization=other, student_code="9")
    exam = _draft(client, w)
    assert _activate(client, w, exam, student_ids=[w["p1"].id, stranger.id]).status_code == 302
    assert set(exam.assignments.values_list("student_id", flat=True)) == {w["p1"].id}


def _active(client, w, **over):
    exam = _draft(client, w)
    assert _activate(client, w, exam, student_ids=[w["p1"].id], **over).status_code == 302
    return exam


def test_owner_can_edit_exam_add_students_subjects_and_regrade(client, w):
    exam = _active(client, w)
    a = UploadedExamAssignment.objects.get(exam=exam, student=w["p1"])
    a.answers, a.status = {"1": 2, "2": 4, "3": 1, "4": 3}, "COMPLETED"
    a.save()
    for field, value in grade(exam, a.answers).items():
        setattr(a, field, value)
    a.save()
    assert a.score == 100.0
    url = reverse("upexam_edit", args=[exam.id])
    assert client.get(url).status_code == 200
    data = {"title": "ترکیبی", "hours": "2", "minutes": "0", "show_answers": "1", **_kt("1 4 1 3"),
            "sec_name": ["ریاضی", "فیزیک"], "sec_count": ["2", "2"],
            "student_ids": [w["p1"].id, w["p2"].id]}  # دانش‌آموز مشاور دیگر هم اضافه می‌شود
    r = client.post(url, data)
    assert r.status_code == 302
    exam.refresh_from_db()
    a.refresh_from_db()
    assert exam.title == "ترکیبی" and exam.exam_minutes == 120 and exam.answer_key == [1, 4, 1, 3]
    assert [s["name"] for s in exam.sections] == ["ریاضی", "فیزیک"]
    assert set(exam.assignments.values_list("student_id", flat=True)) == {w["p1"].id, w["p2"].id}
    assert a.correct_count == 3 and a.wrong_count == 1 and a.score != 100.0  # نتیجه بعد از تغییر کلید دوباره حساب شد


def test_edit_never_removes_started_students_but_removes_unstarted(client, w):
    exam = _active(client, w)
    UploadedExamAssignment.objects.create(exam=exam, student=w["p2"])
    a = UploadedExamAssignment.objects.get(exam=exam, student=w["p1"])
    a.status = "STARTED"
    a.save()
    data = {"title": "ریاضی", "hours": "1", "minutes": "0", "student_ids": []}
    r = client.post(reverse("upexam_edit", args=[exam.id]), {**data, "q1_correct": "2"})
    assert r.status_code == 302
    assert set(exam.assignments.values_list("student_id", flat=True)) == {w["p1"].id}  # p2 شروع نکرده بود → حذف؛ p1 شروع کرده → می‌ماند


def test_only_owner_can_edit(client, w):
    exam = _active(client, w)
    client.force_login(w["c2"])
    assert client.get(reverse("upexam_edit", args=[exam.id])).status_code == 404
    assert client.post(reverse("upexam_edit", args=[exam.id]), {"title": "x"}).status_code == 404


def test_edit_validation_keeps_exam_unchanged(client, w):
    exam = _active(client, w)
    r = client.post(reverse("upexam_edit", args=[exam.id]), {"title": "", "hours": "1", "minutes": "0", "student_ids": [w["p1"].id]})
    assert r.status_code == 200
    exam.refresh_from_db()
    assert exam.title == "ریاضی"


@pytest.mark.parametrize("over", [{"hours": "0", "minutes": "1"}, {"title": ""}, {"student_ids": []}])
def test_setup_validation_keeps_draft(client, w, over):
    exam = _draft(client, w)
    assert _activate(client, w, exam, **over).status_code == 200
    assert exam.status == "DRAFT" and not exam.assignments.exists()


def test_review_can_change_question_count(client, w):
    exam = _draft(client, w)
    client.post(reverse("upexam_review", args=[exam.id]), {"qcount": "6", "action": "save", **_kt("1 2 3 4")})
    assert exam.questions.count() == 6 and [q.correct for q in exam.questions.all()][:4] == [1, 2, 3, 4]


def test_other_counselor_cannot_open_exam(client, w):
    exam = _draft(client, w, answers=True)
    client.force_login(w["c2"])
    for name in ("upexam_review", "upexam_setup", "upexam_detail"):
        assert client.get(reverse(name, args=[exam.id])).status_code == 404
    assert client.get(reverse("upexam_file", args=[exam.id, exam.files.first().id])).status_code == 404


# ---------------------------------------------------------------- grading
def test_grade_with_and_without_negative_marking():
    e = UploadedExam(question_count=4, choice_count=4, answer_key=[2, 4, 0, 3], negative_score=False)
    g = grade(e, {"1": 2, "2": 1, "3": 1})
    assert (g["correct_count"], g["wrong_count"], g["blank_count"]) == (1, 1, 1) and g["score"] == 33.3
    e.negative_score = True
    assert grade(e, {"1": 2, "2": 1})["score"] == round((1 - 1 / 3) / 3 * 100, 1)


# ---------------------------------------------------------------- student flow
def test_student_sees_sheet_and_gets_graded(client, w):
    exam = _draft(client, w, answers=True)
    _activate(client, w, exam)
    a = UploadedExamAssignment.objects.get()
    ans_file = exam.files.get(kind="ANSWERS")
    q_pic = exam.files.filter(kind="QUESTIONS").first()
    client.force_login(w["u1"])
    assert client.post(reverse("upexam_student_start", args=[a.id])).status_code == 302
    page = client.get(reverse("upexam_student", args=[a.id])).content.decode()
    assert f"/student/exams/{a.id}/page/" in page and 'name="a_4"' in page and "<iframe" not in page
    assert client.post(reverse("upexam_student_save", args=[a.id]), {"q": 1, "v": 2}).json()["ok"] is True
    assert client.post(reverse("upexam_student_save", args=[a.id]), {"q": 9, "v": 2}).status_code == 400
    assert client.get(reverse("upexam_student_file", args=[a.id, ans_file.id])).status_code == 404  # تا پایان بسته
    client.post(reverse("upexam_student_submit", args=[a.id]), {"a_2": 4, "a_3": 2})
    a.refresh_from_db()
    assert a.status == "COMPLETED" and (a.correct_count, a.wrong_count, a.blank_count) == (2, 1, 1)
    html = client.get(reverse("upexam_student_result", args=[a.id])).content.decode()
    assert "پاسخ صحیح" in html
    assert client.get(reverse("upexam_student_file", args=[a.id, ans_file.id])).status_code == 200
    assert q_pic is None or client.get(reverse("upexam_student_file", args=[a.id, q_pic.id])).status_code == 404
    assert client.post(reverse("upexam_student_save", args=[a.id]), {"q": 1, "v": 1}).status_code == 409


def test_other_student_cannot_open_assignment(client, w):
    exam = _draft(client, w)
    _activate(client, w, exam)
    a = UploadedExamAssignment.objects.get()
    client.force_login(w["u2"])
    assert client.get(reverse("upexam_student", args=[a.id])).status_code == 404
    assert client.post(reverse("upexam_student_start", args=[a.id])).status_code == 404


def test_correct_answers_hidden_when_show_answers_off(client, w):
    exam = _draft(client, w, answers=True)
    _activate(client, w, exam, show_answers="")
    a = UploadedExamAssignment.objects.get()
    client.force_login(w["u1"])
    client.post(reverse("upexam_student_start", args=[a.id]))
    client.post(reverse("upexam_student_submit", args=[a.id]), {})
    assert "پاسخ صحیح" not in client.get(reverse("upexam_student_result", args=[a.id])).content.decode()
    assert client.get(reverse("upexam_student_file", args=[a.id, exam.files.get(kind="ANSWERS").id])).status_code == 404


# ---------------------------------------------------------------- لینک ورود مستقیم
def test_exam_link_logs_student_straight_into_own_exam(client, w):
    exam = _draft(client, w)
    _activate(client, w, exam)
    a = UploadedExamAssignment.objects.get()
    client.logout()
    link = f"/e/{exam.id}"
    # بدون ورود: به صفحهٔ ورود با next می‌رود
    r = client.get(link)
    assert r.status_code == 302 and r["Location"] == f"/login?next={link}"
    assert f'name="next" value="{link}"' in client.get(r["Location"]).content.decode()
    # ورود با نام کاربری/رمز (موبایل) → مستقیم به آزمون خودش
    r = client.post("/login", {"email": "09120000001", "password": "StrongPass123!", "next": link})
    assert r.status_code == 302 and r["Location"] == link
    r = client.get(link)
    assert r.status_code == 302 and r["Location"] == f"/student/exams/{a.id}"
    # لینک ورود به آدرس بیرونی/نامعتبر پذیرفته نمی‌شود
    client.logout()
    r = client.post("/login", {"email": "09120000001", "password": "StrongPass123!", "next": "https://evil.example/x"})
    assert r.status_code == 302 and "evil" not in r["Location"]
    client.logout()
    r = client.post("/login", {"email": "09120000001", "password": "StrongPass123!", "next": "//evil.example/x"})
    assert "evil" not in r["Location"]


def test_exam_link_rejects_unassigned_student_and_routes_counselor(client, w):
    exam = _draft(client, w)
    _activate(client, w, exam)
    # دانش‌آموزی که آزمون به او اختصاص داده نشده، وارد آزمون نمی‌شود
    client.force_login(w["u2"])
    r = client.get(f"/e/{exam.id}")
    assert r.status_code == 302 and r["Location"] == "/student/quizzes"
    # مشاور صاحب آزمون به صفحهٔ نتایج می‌رود و لینک را در آن می‌بیند
    client.force_login(w["c1"])
    r = client.get(f"/e/{exam.id}")
    assert r["Location"] == f"/counselor/quizzes/upload/{exam.id}"
    page = client.get(r["Location"]).content.decode()
    assert f"/e/{exam.id}" in page and "کپی لینک" in page
    # آزمون بایگانی‌شده برای دانش‌آموز بسته است
    client.post(reverse("upexam_archive", args=[exam.id]))
    client.force_login(w["u1"])
    assert client.get(f"/e/{exam.id}")["Location"] == "/student/quizzes"


# ---------------------------------------------------------------- sheet mode (عکس سوال‌ها + تعداد + گزینهٔ درست)
def _sheet_exam(client, w, count="10"):
    client.force_login(w["c1"])
    r = client.post(reverse("upexam_upload"), {"mode": "sheet", "questions": [_png("q1.png"), _png("q2.png")], "qcount": count, "choices": "4"})
    assert r.status_code == 302 and r["Location"].endswith("/review"), r.content[:300]
    return UploadedExam.objects.get()


def test_sheet_upload_opens_n_blank_rows(client, w):
    exam = _sheet_exam(client, w, "10")
    assert exam.questions.count() == 10 and exam.choice_count == 4
    page = client.get(reverse("upexam_review", args=[exam.id])).content.decode()
    assert page.count('name="q10_correct"') == 4 and 'name="q11_correct"' not in page
    assert page.count("/page/") == 2  # هر دو عکس برای مشاور نمایش داده می‌شود


def test_sheet_upload_validation(client, w):
    client.force_login(w["c1"])
    assert client.post(reverse("upexam_upload"), {"mode": "sheet", "qcount": "5"}).status_code == 200
    assert client.post(reverse("upexam_upload"), {"mode": "sheet", "questions": [_png()], "qcount": "0"}).status_code == 200
    assert client.post(reverse("upexam_upload"), {"mode": "sheet", "questions": [_png()], "qcount": "999"}).status_code == 200
    assert not UploadedExam.objects.exists()


def test_sheet_review_marks_answers_and_requires_one(client, w):
    exam = _sheet_exam(client, w, "3")
    r = client.post(reverse("upexam_review", args=[exam.id]), {"qcount": "3", "action": "next"})
    assert r["Location"].endswith("/review")  # هیچ پاسخی علامت نخورده
    r = client.post(reverse("upexam_review", args=[exam.id]), {"qcount": "3", "q1_correct": "2", "q2_correct": "4", "action": "next"})
    assert r["Location"].endswith("/setup")
    assert [q.correct for q in exam.questions.all()] == [2, 4, 0]
    # تغییر تعداد، پاسخ‌های قبلی را نگه می‌دارد
    client.post(reverse("upexam_review", args=[exam.id]), {"qcount": "5", "action": "save"})
    assert [q.correct for q in exam.questions.all()] == [2, 4, 0, 0, 0]
    # تغییر همهٔ پاسخ‌ها
    client.post(reverse("upexam_review", args=[exam.id]), {"qcount": "5", **_kt("1 2 3 4 1"), "action": "save"})
    assert [q.correct for q in exam.questions.all()] == [1, 2, 3, 4, 1]


def test_sheet_student_flow_sees_pages_and_is_graded(client, w):
    exam = _sheet_exam(client, w, "4")
    client.post(reverse("upexam_review", args=[exam.id]), {"qcount": "4", **_kt("2 4 1 3"), "action": "next"})
    assert _activate(client, w, exam).status_code == 302 and exam.status == "ACTIVE"
    a = UploadedExamAssignment.objects.get()
    client.force_login(w["u1"])
    client.post(reverse("upexam_student_start", args=[a.id]))
    page = client.get(reverse("upexam_student", args=[a.id])).content.decode()
    import re as _re
    names = _re.findall(r"/page/(\d+-\d+\.jpg)", page)
    assert len(names) == 2 and page.count('name="a_4"') == 4
    r = client.get(reverse("upexam_student_page", args=[a.id, names[0]]))
    assert r.status_code == 200 and r["Content-Type"] == "image/jpeg" and "max-age" in r["Cache-Control"]
    assert client.get(reverse("upexam_student_page", args=[a.id, "evil.jpg"])).status_code == 404
    client.post(reverse("upexam_student_submit", args=[a.id]), {"a_1": 2, "a_2": 1, "a_3": 1})
    a.refresh_from_db()
    assert (a.correct_count, a.wrong_count, a.blank_count, a.score) == (2, 1, 1, 50.0)
    assert client.get(reverse("upexam_student_result", args=[a.id])).status_code == 200


def test_sheet_pages_closed_to_other_student_and_before_start(client, w):
    exam = _sheet_exam(client, w, "2")
    client.post(reverse("upexam_review", args=[exam.id]), {"qcount": "2", **_kt("1 2"), "action": "next"})
    _activate(client, w, exam)
    a = UploadedExamAssignment.objects.get()
    name = next(iter(__import__("pathlib").Path(exam_dir(exam)).glob("*.jpg"))).name
    client.force_login(w["u1"])
    assert client.get(reverse("upexam_student_page", args=[a.id, name])).status_code == 404  # قبل از شروع
    client.force_login(w["u2"])
    assert client.get(reverse("upexam_student_page", args=[a.id, name])).status_code == 404


def exam_dir(exam):
    from webui.upload_quiz import _exam_dir
    return _exam_dir(exam.id) / "pages"


def test_upload_page_is_only_file_upload(client, w):
    client.force_login(w["c1"])
    html = client.get(reverse("upexam_upload")).content.decode()
    assert 'name="questions"' in html and 'name="qcount"' in html
    for gone in ("pasted_text", "key_text", 'name="answers"', 'value="text"', 'value="image"'):
        assert gone not in html


# ---------------------------------------------------------------- چند درس با فایل سوال/پاسخ‌نامهٔ جدا
def _multi_post(**over):
    data = {"choices": "4", "sec_name": ["ریاضی", "فیزیک"], "sec_count": ["2", "2"],
            "questions_0": [_png("m1.png")], "answers_0": [_png("ma.png")],
            "questions_1": [_png("p1.png"), _png("p2.png")]}
    data.update(over)
    return data


def _multi_exam(client, w):
    client.force_login(w["c1"])
    r = client.post(reverse("upexam_upload"), _multi_post())
    assert r.status_code == 302 and r["Location"].endswith("/review")
    return UploadedExam.objects.get()


def test_multi_lesson_upload_splits_files_and_lessons(client, w):
    from platform_core.models import UploadedExamFile
    exam = _multi_exam(client, w)
    assert exam.sections == [{"name": "ریاضی", "count": 2}, {"name": "فیزیک", "count": 2}]
    assert exam.questions.count() == 4 and exam.course_name == "ریاضی، فیزیک"
    by = {(f.kind, f.section) for f in UploadedExamFile.objects.filter(exam=exam)}
    assert by == {("QUESTIONS", 1), ("QUESTIONS", 2), ("ANSWERS", 1)}
    assert UploadedExamFile.objects.filter(exam=exam, kind="QUESTIONS", section=2).count() == 2  # چند فایل برای یک درس
    page = client.get(reverse("upexam_review", args=[exam.id])).content.decode()
    assert "ریاضی" in page and "فیزیک" in page  # عنوان درس بالای صفحه‌ها و ردیف‌های پاسخ


@pytest.mark.parametrize("bad", [
    {"sec_name": ["ریاضی", ""]},                       # نام درس دوم خالی
    {"questions_1": []},                              # درس دوم بدون فایل سوال
    {"sec_count": ["2", "0"]},                        # تعداد سوال نامعتبر
])
def test_multi_lesson_upload_validation(client, w, bad):
    client.force_login(w["c1"])
    assert client.post(reverse("upexam_upload"), _multi_post(**bad)).status_code == 200
    assert not UploadedExam.objects.exists()


def test_setup_keeps_prefilled_lessons_and_student_sees_lesson_answer_files(client, w):
    exam = _multi_exam(client, w)
    for q in exam.questions.all():
        q.correct = 2
        q.save(update_fields=["correct"])
    r = _activate(client, w, exam, sec_name=["ریاضی", "فیزیک"], sec_count=["2", "2"])
    assert r.status_code == 302 and exam.sections[1]["name"] == "فیزیک"
    a = UploadedExamAssignment.objects.get(exam=exam, student=w["p1"])
    a.answers, a.status = {"1": 2, "2": 2, "3": 1, "4": 2}, "COMPLETED"
    for f, v in grade(exam, a.answers).items():
        setattr(a, f, v)
    a.save()
    client.force_login(w["u1"])
    page = client.get(f"/student/exams/{a.id}/result").content.decode()
    assert "پاسخ‌نامهٔ ریاضی" in page and "فیزیک" in page and "دانلود PDF" in page
    assert "پاسخ‌نامهٔ فیزیک" not in page  # برای فیزیک پاسخ‌نامه‌ای آپلود نشده بود


# ---------------------------------------------------------------- خروجی PDF
def _completed(client, w, **over):
    exam = _draft(client, w)
    _activate(client, w, exam, **over)
    a = UploadedExamAssignment.objects.get(exam=exam, student=w["p1"])
    a.answers, a.status = {"1": 2, "2": 4, "3": 3, "4": ""}, "COMPLETED"
    for f, v in grade(exam, a.answers).items():
        setattr(a, f, v)
    a.save()
    return exam, a


def test_student_result_pdf(client, w):
    pytest.importorskip("pymupdf")
    exam, a = _completed(client, w)
    client.force_login(w["u1"])
    r = client.get(f"/student/exams/{a.id}/result.pdf")
    assert r.status_code == 200 and r["Content-Type"] == "application/pdf" and r.content.startswith(b"%PDF-")
    client.force_login(w["u2"])
    assert client.get(f"/student/exams/{a.id}/result.pdf").status_code == 404  # کارنامهٔ دیگران نه
    exam2, a2 = a.exam, a
    a2.status = "STARTED"
    a2.save()
    client.force_login(w["u1"])
    assert client.get(f"/student/exams/{a2.id}/result.pdf").status_code == 302  # هنوز تمام نشده


def test_student_pdf_when_answers_hidden_is_still_available(client, w):
    pytest.importorskip("pymupdf")
    exam, a = _completed(client, w, show_answers="")
    assert exam.show_answers is False
    client.force_login(w["u1"])
    assert client.get(f"/student/exams/{a.id}/result.pdf").content.startswith(b"%PDF-")


def test_counselor_results_and_student_pdfs(client, w):
    pytest.importorskip("pymupdf")
    exam, a = _completed(client, w, student_ids=[w["p1"].id, w["p2"].id])
    client.force_login(w["c1"])
    page = client.get(f"/counselor/quizzes/upload/{exam.id}").content.decode()
    assert "results.pdf" in page and f"/students/{a.id}/result.pdf" in page
    for url in (f"/counselor/quizzes/upload/{exam.id}/results.pdf", f"/counselor/quizzes/upload/{exam.id}/students/{a.id}/result.pdf"):
        r = client.get(url)
        assert r.status_code == 200 and r["Content-Type"] == "application/pdf" and r.content.startswith(b"%PDF-")
    other = UploadedExamAssignment.objects.get(exam=exam, student=w["p2"])  # شروع‌نکرده: کارنامه ندارد
    assert client.get(f"/counselor/quizzes/upload/{exam.id}/students/{other.id}/result.pdf").status_code == 404
    client.force_login(w["c2"])  # مشاور دیگر به PDFها دسترسی ندارد
    assert client.get(f"/counselor/quizzes/upload/{exam.id}/results.pdf").status_code == 404
    assert client.get(f"/counselor/quizzes/upload/{exam.id}/students/{a.id}/result.pdf").status_code == 404


def test_group_report_pdf_and_answer_sheet_upload(client, w):
    pytest.importorskip("pymupdf")
    import pymupdf
    exam, a = _completed(client, w, student_ids=[w["p1"].id, w["p2"].id])
    b = UploadedExamAssignment.objects.get(exam=exam, student=w["p2"])
    b.answers, b.status = {"1": 1, "2": 4, "3": 3, "4": 2}, "COMPLETED"
    for f, v in grade(exam, b.answers).items():
        setattr(b, f, v)
    b.save()
    client.force_login(w["c1"])
    r = client.get(f"/counselor/quizzes/upload/{exam.id}/group.pdf")
    assert r.status_code == 200 and r.content.startswith(b"%PDF-")
    single = client.get(f"/counselor/quizzes/upload/{exam.id}/group.pdf?ids={a.id}")
    assert len(pymupdf.open(stream=r.content)) > len(pymupdf.open(stream=single.content))
    client.force_login(w["c2"])
    assert client.get(f"/counselor/quizzes/upload/{exam.id}/group.pdf").status_code == 404
    # پاسخنامه: آپلود توسط مشاور و دانلود توسط دانش‌آموز
    client.force_login(w["c1"])
    r = client.post(f"/counselor/quizzes/upload/{exam.id}/answers", {"answers": _png("key.png")})
    assert r.status_code == 302 and exam.files.filter(kind="ANSWERS").count() >= 1
    f = exam.files.filter(kind="ANSWERS").last()
    client.force_login(w["u1"])
    d = client.get(f"/student/exams/{a.id}/file/{f.id}?dl=1")
    assert d.status_code == 200 and "attachment" in d["Content-Disposition"]


def test_group_pdf_rejects_empty_or_invalid_selection(client, w):
    exam, a = _completed(client, w)
    client.force_login(w["c1"])
    base = f"/counselor/quizzes/upload/{exam.id}/group.pdf"
    assert client.get(base + "?selection=1").status_code == 302
    assert client.get(base + "?ids=invalid").status_code == 302
    assert client.get(base + f"?selection=1&ids={a.id}").content.startswith(b"%PDF-")
    assert client.get(base).content.startswith(b"%PDF-")


def test_group_pdf_uses_single_leaderboard_query(client, w, monkeypatch):
    from webui import upload_quiz
    exam, a = _completed(client, w, student_ids=[w["p1"].id, w["p2"].id])
    b = UploadedExamAssignment.objects.get(exam=exam, student=w["p2"])
    b.answers, b.status = {"1": 1, "2": 4, "3": 3, "4": 2}, "COMPLETED"
    for field, value in grade(exam, b.answers).items():
        setattr(b, field, value)
    b.save()
    calls = []
    original = upload_quiz._leaderboard
    def counted(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)
    monkeypatch.setattr(upload_quiz, "_leaderboard", counted)
    client.force_login(w["c1"])
    response = client.get(f"/counselor/quizzes/upload/{exam.id}/group.pdf")
    assert response.status_code == 200 and response.content.startswith(b"%PDF-")
    assert len(calls) == 1
