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
    assert "۰۹۱۲۳۴۵۶۷۸۹" not in text  # شماره کامل هرگز در PDF نیست (فقط ماسک‌شده)
    assert "نتایج آزمون" in text or "آزمون نمونه" in text


@pytest.mark.django_db
def test_seminar_pdf_handles_empty_and_html_chars():
    summary = {"registered": 0, "approved": 0, "pending": 0, "rejected": 0, "labels": {}}
    assert build_seminar_pdf(title="سمینار", labels=["کد ملی", "موبایل"], summary=summary, rows=[]).getvalue()[:5] == b"%PDF-"
    row = {"code": "SM001-00001", "registered_at": None, "status": "تأییدشده", "has_receipt": True,
           "values": ["0012345678", "09123456789", "<b>&x</b>"]}
    out = build_seminar_pdf(title="سمینار", labels=["کد ملی", "موبایل", "نام"], summary=summary, rows=[row], is_paid=True)
    assert out.getvalue()[:5] == b"%PDF-"
