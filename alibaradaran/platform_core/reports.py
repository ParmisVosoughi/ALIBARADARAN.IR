from __future__ import annotations

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


def _mask_phone(phone: str) -> str:
    """Mask a phone number for export, e.g. 09131234567 -> 0913****4567."""
    value = (phone or "").strip()
    if len(value) < 8:
        return value or "—"
    return f"{value[:4]}****{value[-4:]}"


def _score_header(label: str, maximum) -> str:
    """Build a column header that carries the "از N" (out of N) info.

    Excel's RTL bidi rendering scrambles the token order of a mixed
    number-word-number combination when it lives inside a cell (a plain
    string like "12 از 7", or a number plus a quoted number-format
    suffix like ``General" از 7"`` -- both get their pieces reordered on
    an RTL sheet, e.g. showing "7 12 از"). A pure-text header with no
    embedded number after it doesn't hit that bidi path, so the "out of
    N" info is moved up into the header instead, and cells hold a plain
    number.
    """
    if maximum:
        return f"{label} (از {maximum})"
    return label


def _write_score_cell(cell, score) -> None:
    """Write a score into an xlsx cell as a plain number.

    See ``_score_header`` for why the "از N" (out of N) text lives in
    the column header instead of being combined with the number here.
    """
    if score is None:
        cell.value = "—"
        return
    cell.value = score
    cell.number_format = "0.##"


def build_exam_results_xlsx(*, exam_title: str, total_max, subscale_columns: list[dict], rows) -> BytesIO:
    """Build an .xlsx export of an exam-results table (the same rows shown
    on the supervisor-manager results page, in the same order).

    Column order: نام و نام خانوادگی، شماره تماس (masked), مشاور,
    نمره کل, then one column per subscale (``subscale_columns``, each a
    dict of ``code``/``label``/``max``).
    """
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "نتایج"
    sheet.sheet_view.rightToLeft = True

    headers = ["ردیف", "نام و نام خانوادگی", "شماره تماس", "مشاور", _score_header("نمره کل", total_max)] + [
        _score_header(c["label"], c.get("max")) for c in subscale_columns
    ]
    column_count = len(headers)
    header_fill = PatternFill(start_color="FF2455C9", end_color="FF2455C9", fill_type="solid")
    header_font = Font(color="FFFFFFFF", bold=True)
    for col_index, header in enumerate(headers, start=1):
        cell = sheet.cell(row=1, column=col_index, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for row_index, row in enumerate(rows, start=2):
        total_score = row["score"]

        sheet.cell(row=row_index, column=1, value=row_index - 1)
        sheet.cell(row=row_index, column=2, value=row["student_name"])
        sheet.cell(row=row_index, column=3, value=_mask_phone(row.get("student_phone")))
        sheet.cell(row=row_index, column=4, value=row.get("counselor_name") or "—")
        _write_score_cell(sheet.cell(row=row_index, column=5), total_score)

        subscale_scores = row.get("subscale_scores", {})
        for offset, column in enumerate(subscale_columns):
            cell_data = subscale_scores.get(column["code"], {})
            score = cell_data.get("score")
            _write_score_cell(sheet.cell(row=row_index, column=6 + offset), score)

        for col_index in range(1, column_count + 1):
            sheet.cell(row=row_index, column=col_index).alignment = Alignment(horizontal="center")

    widths = [8, 30, 18, 22, 16] + [18] * len(subscale_columns)
    for col_index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(col_index)].width = width

    sheet.freeze_panes = "A2"
    sheet.insert_rows(1)
    sheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=column_count)
    title_cell = sheet.cell(row=1, column=1, value=f"نتایج آزمون: {exam_title}")
    title_cell.font = Font(bold=True, size=13)
    title_cell.alignment = Alignment(horizontal="center", vertical="center")
    sheet.row_dimensions[1].height = 26

    buffer = BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    return buffer


_DISC_COLUMNS = (("D", "سلطه‌گری (D)"), ("I", "نفوذ (I)"), ("S", "ثبات (S)"), ("C", "وظیفه‌شناسی (C)"))


def _text_cell(cell, value) -> None:
    """Write user-supplied text as a literal string. Public-form input must
    never be interpreted as an Excel formula (=, +, -, @ prefixes)."""
    cell.value = value
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        cell.data_type = "s"


def _score_text(cell: dict) -> str:
    if not cell or cell.get("score") is None:
        return "—"
    return f"{cell['score']} از {cell['max']}" if cell.get("max") else str(cell["score"])


def _jalali_stamp(value) -> str:
    if not value:
        return "—"
    from webui.templatetags.jalali_tags import to_jalali
    return str(to_jalali(value))


def build_seminar_xlsx(*, title: str, labels: list, summary: dict, rows: list, is_paid: bool = False) -> BytesIO:
    """Excel export of one seminar's registrations (columns follow the form the organiser designed)."""
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "ثبت‌نام سمینار"
    sheet.sheet_view.rightToLeft = True
    headers = ["ردیف", "کد پیگیری"] + list(labels) + ["تاریخ ثبت‌نام", "وضعیت"] + (["فیش واریزی"] if is_paid else [])
    count = len(headers)
    fill = PatternFill(start_color="FF2455C9", end_color="FF2455C9", fill_type="solid")
    for col, header in enumerate(headers, start=1):
        cell = sheet.cell(row=3, column=col, value=header)
        cell.font = Font(color="FFFFFFFF", bold=True)
        cell.fill = fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for index, row in enumerate(rows, start=1):
        r = index + 3
        values = [index, row["code"]] + list(row["values"]) + [_jalali_stamp(row["registered_at"]), row["status"]]
        if is_paid:
            values.append("دارد" if row["has_receipt"] else "—")
        for col, value in enumerate(values, start=1):
            cell = sheet.cell(row=r, column=col)
            _text_cell(cell, value)
            cell.alignment = Alignment(horizontal="center", wrap_text=True)
    widths = [7, 16] + [22] * len(labels) + [18, 14] + ([12] if is_paid else [])
    for col, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(col)].width = width
    sheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=count)
    head = sheet.cell(row=1, column=1, value=title)
    head.font = Font(bold=True, size=13)
    head.alignment = Alignment(horizontal="center", vertical="center")
    sheet.row_dimensions[1].height = 26
    sheet.merge_cells(start_row=2, start_column=1, end_row=2, end_column=count)
    names = summary.get("labels", {})
    stats = sheet.cell(row=2, column=1, value=(
        f"ثبت‌نام‌شده: {summary['registered']}  |  {names.get('approved', 'تأییدشده')}: {summary.get('approved', 0)}  |  "
        f"{names.get('pending', 'در انتظار تأیید')}: {summary.get('pending', 0)}  |  {names.get('rejected', 'ردشده')}: {summary.get('rejected', 0)}"))
    stats.alignment = Alignment(horizontal="center")
    sheet.freeze_panes = "A4"
    buffer = BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    return buffer

