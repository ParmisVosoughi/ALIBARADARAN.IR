"""Scoped student roster and assessment result downloads."""
from io import BytesIO

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse
from django.views.decorators.http import require_GET
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from platform_core.audit import audit
from platform_core.downloads import download_response
from platform_core.models import AcademicQuizAssignment, CounselorStudentRelation, UploadedExamAssignment, User
from platform_core.pdf_reports import PdfUnavailable, build_table_pdf
from platform_core.permissions import attempt_scope_for, student_scope_for
from platform_core.reports import _jalali_stamp, _text_cell

ROSTER_HEADERS = ["ردیف", "نام و نام خانوادگی", "شماره تماس", "کد دانش‌آموز", "پایه", "رشته", "مدرسه", "مشاور", "جنسیت", "تاریخ تولد"]
ACADEMIC_HEADERS = ["ردیف", "نام دانش‌آموز", "کد دانش‌آموز", "آزمون درسی", "نوع آزمون", "درصد", "تاریخ پایان"]
RESULT_HEADERS = ["ردیف", "نام دانش‌آموز", "کد دانش‌آموز", "آزمون روان‌شناختی", "نسخه", "نمره کل", "تاریخ ثبت"]


def _roster(user):
    students = student_scope_for(user).select_related("user", "user__profile_extra").order_by("user__name", "user__email", "pk")
    relations = CounselorStudentRelation.objects.filter(
        organization=user.organization, student_id__in=student_scope_for(user).values("id"),
        status="ACTIVE", valid_to__isnull=True,
    ).select_related("counselor")
    counselors = {r.student_id: r.counselor.name or r.counselor.email for r in relations}
    rows = []
    for i, student in enumerate(students, 1):
        extra = getattr(student.user, "profile_extra", None)
        rows.append([i, student.user.name or student.user.email, student.user.email or "—",
                     student.student_code, student.grade_level or "—", getattr(extra, "field_of_study", "") or "—",
                     student.school_or_center or "—", counselors.get(student.id, "—"),
                     student.get_gender_display(), _jalali_stamp(student.date_of_birth)])
    return rows


def _results(user):
    # Includes only submitted, non-reopened attempts in the established result scope.
    attempts = attempt_scope_for(user, include_result_content=True).filter(
        score_result__isnull=False,
    ).select_related("score_result").order_by("assignment__student__user__name", "assignment__student_id", "submitted_at", "pk")
    return [[i, a.assignment.student.user.name or a.assignment.student.user.email,
             a.assignment.student.student_code, a.assignment.test_version.test.title,
             a.assignment.test_version.version,
             a.score_result.total_score if a.score_result.total_score is not None else "—",
             _jalali_stamp(a.submitted_at)] for i, a in enumerate(attempts.iterator(chunk_size=500), 1)]



def _academic_results(user):
    # The existing academic-exam panels authorize access by exam ownership,
    # including students from another counselor who were assigned to that exam.
    uploaded = UploadedExamAssignment.objects.filter(
        exam__organization=user.organization, exam__counselor=user, status="COMPLETED",
    ).select_related("exam", "student__user").order_by("student__user__name", "pk")
    legacy = AcademicQuizAssignment.objects.filter(
        quiz__organization=user.organization, quiz__counselor=user, status="COMPLETED",
    ).select_related("quiz", "student__user").order_by("student__user__name", "pk")
    data = []
    for a in uploaded.iterator(chunk_size=500):
        data.append([a.student.user.name or a.student.user.email, a.student.student_code,
                     a.exam.title or f"آزمون {a.exam_id}", "آزمون از فایل",
                     a.score if a.score is not None else "—", _jalali_stamp(a.completed_at)])
    for a in legacy.iterator(chunk_size=500):
        data.append([a.student.user.name or a.student.user.email, a.student.student_code,
                     a.quiz.title, "آزمون درسی قدیمی",
                     a.score if a.score is not None else "—", _jalali_stamp(a.completed_at)])
    data.sort(key=lambda row: (row[0], row[2], row[5]))
    return [[i] + row for i, row in enumerate(data, 1)]

def _xlsx(headers, rows):
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("گزارش")
    sheet.sheet_view.rightToLeft = True
    sheet.freeze_panes = "A2"
    for i, width in enumerate([8] + [24] * (len(headers) - 1), 1):
        sheet.column_dimensions[get_column_letter(i)].width = width
    header_cells = []
    for header in headers:
        cell = WriteOnlyCell(sheet, value=header)
        cell.font = Font(color="FFFFFFFF", bold=True)
        cell.fill = PatternFill(start_color="FF2455C9", end_color="FF2455C9", fill_type="solid")
        cell.alignment = Alignment(horizontal="center")
        header_cells.append(cell)
    sheet.append(header_cells)
    for row in rows:
        cells = []
        for value in row:
            cell = WriteOnlyCell(sheet)
            _text_cell(cell, value)
            cells.append(cell)
        sheet.append(cells)
    result = BytesIO()
    workbook.save(result)
    result.seek(0)
    return result


@login_required
@require_GET
def student_export(request, report, file_format):
    user = request.user
    allowed = (User.Role.COUNSELOR, User.Role.SUPERVISOR, User.Role.SUPERVISOR_MANAGER, User.Role.TECH_ADMIN)
    if user.is_disabled or user.role not in allowed or not user.organization_id:
        raise PermissionDenied
    if report not in ("students", "results", "academic") or file_format not in ("pdf", "xlsx"):
        raise Http404
    if report == "academic" and user.role != User.Role.COUNSELOR:
        raise PermissionDenied
    if report == "results" and user.role == User.Role.TECH_ADMIN and not user.result_content_permission:
        raise PermissionDenied
    if report == "students":
        title, headers, weights, rows = "فهرست و مشخصات دانش‌آموزان", ROSTER_HEADERS, [5, 21, 14, 14, 10, 12, 16, 17, 10, 14], _roster(user)
    elif report == "results":
        title, headers, weights, rows = "نتایج ثبت‌شده آزمون‌های روان‌شناختی", RESULT_HEADERS, [5, 21, 14, 24, 9, 10, 16], _results(user)
    else:
        title, headers, weights, rows = "نتایج آزمون‌های درسی من", ACADEMIC_HEADERS, [5, 21, 14, 24, 16, 10, 16], _academic_results(user)
    if file_format == "pdf":
        try:
            buffer = build_table_pdf(title=title, headers=headers, rows=rows, weights=weights,
                                     ltr_columns=(2, 3, 9) if report == "students" else (2,))
        except PdfUnavailable:
            return HttpResponse("ساخت PDF در حال حاضر ممکن نیست. تنظیمات سرور را بررسی کنید.", status=503, content_type="text/plain; charset=utf-8")
        mime = "application/pdf"
    else:
        buffer = _xlsx(headers, rows)
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    audit(request, "students.export", "StudentProfile", metadata={"report": report, "format": file_format, "rows": len(rows)})
    response = download_response(buffer, f"{report}.{file_format}", mime)
    response["Cache-Control"] = "no-store, private"
    return response
