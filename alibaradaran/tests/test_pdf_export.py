"""PDF builders: همان داده‌های اکسل، خروجی PDF معتبر و فارسی."""
import pytest

pymupdf = pytest.importorskip("pymupdf")

from platform_core.pdf_reports import build_exam_results_pdf, build_seminar_pdf, fa  # noqa: E402


def test_fa_digits():
    assert fa("12.5") == "۱۲٫۵"


@pytest.mark.django_db
def test_exam_results_pdf_is_valid_and_paginates():
    rows = [{"student_name": f"دانش‌آموز {i}", "student_phone": "09123456789", "counselor_name": "مشاور",
             "score": 10 + i % 7, "subscale_scores": {"S1": {"score": i % 5}}} for i in range(120)]
    buf = build_exam_results_pdf(exam_title="آزمون نمونه", total_max=20,
                                 subscale_columns=[{"code": "S1", "label": "خرده‌مقیاس", "max": 5}], rows=rows)
    doc = pymupdf.open(stream=buf.getvalue(), filetype="pdf")
    assert doc.page_count > 1
    text = "".join(page.get_text() for page in doc)
    assert "۰۹۱۲۳۴۵۶۷۸۹" in text
    # PDF extraction of shaped Persian glyphs varies by MuPDF version;
    # metadata retains the logical Unicode title while the rows remain readable.
    assert doc.metadata["title"] == "نتایج آزمون آزمون نمونه"
    assert "119" in text


@pytest.mark.django_db
def test_seminar_pdf_handles_empty_and_html_chars():
    summary = {"registered": 0, "approved": 0, "pending": 0, "rejected": 0, "labels": {}}
    assert build_seminar_pdf(title="سمینار", labels=["کد ملی", "موبایل"], summary=summary, rows=[]).getvalue()[:5] == b"%PDF-"
    row = {"code": "SM001-00001", "registered_at": None, "status": "تأییدشده", "has_receipt": True,
           "values": ["0012345678", "09123456789", "<b>&x</b>"]}
    out = build_seminar_pdf(title="سمینار", labels=["کد ملی", "موبایل", "نام"], summary=summary, rows=[row], is_paid=True)
    assert out.getvalue()[:5] == b"%PDF-"


@pytest.mark.django_db
def test_exam_pdf_phone_readable_left_to_right():
    buf = build_exam_results_pdf(exam_title="Sample", total_max=20, subscale_columns=[],
        rows=[{"student_name": "Student", "student_phone": "09123456789", "counselor_name": "C", "score": 10}])
    with pymupdf.open(stream=buf.getvalue(), filetype="pdf") as doc:
        text = "".join(page.get_text() for page in doc)
    assert "۰۹۱۲۳۴۵۶۷۸۹" in text


@pytest.mark.django_db
def test_generic_roster_pdf_pagination_and_escaping():
    from platform_core.pdf_reports import _cell, build_table_pdf
    assert _cell("<unsafe> & value") == "&lt;unsafe&gt; &amp; value"
    rows = [[i, f"Student-{i:03d}", "<unsafe> & value"] for i in range(1, 121)]
    buf = build_table_pdf(title="فهرست", headers=["ردیف", "نام", "مدرسه"], rows=rows, weights=[5, 20, 20])
    with pymupdf.open(stream=buf.getvalue(), filetype="pdf") as doc:
        assert doc.page_count > 1
        text = "".join(page.get_text() for page in doc)
        for i in range(1, 121):
            assert f"Student-{i:03d}" in text
        assert "unsafe" in text


@pytest.mark.django_db
def test_multi_page_tables_repeat_column_headings_without_losing_rows():
    from platform_core.pdf_reports import build_table_pdf
    rows = [[i, f"Student-{i:03d}", "09123456789"] for i in range(1, 100)]
    pdf = build_table_pdf(title="Students", headers=["Index", "Name", "Phone"],
                          rows=rows, weights=[5, 20, 20], ltr_columns=(2,))
    with pymupdf.open(stream=pdf.getvalue(), filetype="pdf") as doc:
        assert doc.page_count > 1
        for page in doc:
            text = page.get_text()
            assert "Name" in text and "Phone" in text and "Index" in text
        text = "".join(page.get_text() for page in doc)
        for i in range(1, 100):
            assert text.count(f"Student-{i:03d}") == 1
        assert text.count("09123456789") == 99


@pytest.mark.django_db
def test_long_table_row_does_not_get_truncated():
    from platform_core.pdf_reports import build_table_pdf
    value = "long text " * 300 + "ENDMARKER"
    pdf = build_table_pdf(title="Long data", headers=["Index", "Name"],
                          rows=[[1, value]], weights=[5, 50])
    with pymupdf.open(stream=pdf.getvalue(), filetype="pdf") as doc:
        assert "ENDMARKER" in "".join(page.get_text() for page in doc)


@pytest.mark.django_db
def test_uploaded_results_pdf_has_headings_on_each_results_page_and_key():
    from platform_core.pdf_reports import build_uploaded_exam_pdf
    students = [{"name": f"STUDENT-{i:03d}", "status": "COMPLETED", "percent": 50,
                 "correct": 2, "wrong": 1, "blank": 1, "lessons": []} for i in range(90)]
    pdf = build_uploaded_exam_pdf(exam_title="ExamABC", subtitle="Report", lessons=[],
                                  students=students, answer_key=[1, 2, 3, 4])
    with pymupdf.open(stream=pdf.getvalue(), filetype="pdf") as doc:
        assert doc.page_count > 2
        all_text = "".join(page.get_text() for page in doc)
        for i in range(90):
            assert all_text.count(f"STUDENT-{i:03d}") == 1
        assert all("ExamABC" in page.get_text() for page in doc)
        assert "۱" in doc[-1].get_text() and "۴" in doc[-1].get_text()


@pytest.mark.django_db
def test_individual_answer_pdf_repeats_title_and_hides_key_when_requested():
    from platform_core.pdf_reports import build_student_exam_pdf
    answers = [{"n": i, "lesson": "", "chosen": 1, "key": 2, "state": "bad"} for i in range(1, 100)]
    data = dict(exam_title="EXAMABC", student_name="STUDENTABC", finished_at="", correct=0,
                wrong=99, blank=0, percent=0, rank=None, sections=[], rows=answers)
    pdf = build_student_exam_pdf(**data, show_key=True)
    with pymupdf.open(stream=pdf.getvalue(), filetype="pdf") as doc:
        assert doc.page_count > 1
        assert all("EXAMABC" in page.get_text() and "STUDENTABC" in page.get_text() for page in doc)
        words = [word[4] for page in doc for word in page.get_text("words")
                 if 200 < word[1] and word[3] < page.rect.height - 42]
        for i in range(3, 100):
            assert words.count(fa(i)) == 1, f"question {i} was lost or duplicated"
    hidden = build_student_exam_pdf(**data, show_key=False)
    with pymupdf.open(stream=hidden.getvalue(), filetype="pdf") as doc:
        assert doc.page_count == 1


@pytest.mark.django_db
def test_wide_reports_split_columns_without_losing_any_scores_or_answers():
    columns = [{"code": f"S{i}", "label": f"COLUMN{i:02d}", "max": 100} for i in range(25)]
    rows = [{"student_name": "WIDE-STUDENT", "student_phone": "09123456789", "counselor_name": "C",
             "score": 10, "subscale_scores": {f"S{i}": {"score": i} for i in range(25)}}]
    pdf = build_exam_results_pdf(exam_title="wide", total_max=100, subscale_columns=columns, rows=rows)
    with pymupdf.open(stream=pdf.getvalue(), filetype="pdf") as doc:
        assert doc.page_count > 1
        text = "".join(page.get_text() for page in doc)
        for i in range(25):
            assert text.count(f"COLUMN{i:02d}") == 1
        assert all("WIDE-STUDENT" in page.get_text() for page in doc)
        assert "۰۹۱۲۳۴۵۶۷۸۹" in text


@pytest.mark.django_db
def test_uploaded_answer_key_does_not_drop_rows_at_page_boundaries():
    from platform_core.pdf_reports import build_uploaded_exam_pdf
    students = [{"name": "A", "status": "COMPLETED", "percent": 50,
                 "correct": 1, "wrong": 0, "blank": 0, "lessons": [50]}]
    pdf = build_uploaded_exam_pdf(exam_title="Test", subtitle="", students=students,
                                  lessons=[{"name": "Math", "start": 1, "end": 200}], answer_key=[1] * 200)
    with pymupdf.open(stream=pdf.getvalue(), filetype="pdf") as doc:
        words = [word[4] for page in list(doc)[1:] for word in page.get_text("words")
                 if 100 < word[1] and word[3] < page.rect.height - 42]
        for i in range(2, 201):
            assert fa(i) in words, f"answer key number {i} was lost"


@pytest.mark.django_db
def test_wide_seminar_keeps_every_field_and_participant():
    labels = [f"FIELD{i:02d}" for i in range(20)]
    rows = [{"code": "REG-ONE", "registered_at": None, "status": "approved", "has_receipt": True,
             "values": ["0012345678", "09123456789"] + [f"VALUE{i:02d}" for i in range(2, 20)]}]
    summary = {"registered": 1, "approved": 1, "pending": 0, "rejected": 0, "labels": {}}
    pdf = build_seminar_pdf(title="Seminar", labels=labels, summary=summary, rows=rows, is_paid=True)
    with pymupdf.open(stream=pdf.getvalue(), filetype="pdf") as doc:
        assert len(doc) > 1
        text = "".join(page.get_text() for page in doc)
        for i in range(20):
            assert f"FIELD{i:02d}" in text
        assert "۰۰۱۲۳۴۵۶۷۸" in text and "۰۹۱۲۳۴۵۶۷۸۹" in text
        for i in range(2, 20):
            assert f"VALUE{i:02d}" in text
        assert all("REG-ONE" in page.get_text() for page in doc)
