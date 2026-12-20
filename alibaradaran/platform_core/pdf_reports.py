"""خروجی PDF تمیز و فارسی (راست‌به‌چپ) برای همان جدول‌هایی که خروجی اکسل دارند.

از PyMuPDF (``pymupdf.Story``) استفاده می‌شود که شکل‌دهی حروف فارسی و راست‌به‌چپ را خودش انجام می‌دهد؛
فونت وزیرمتن از ``static/fonts`` خوانده می‌شود. هیچ برنامهٔ خارجی (Chrome / wkhtmltopdf) لازم نیست.

دو تابع عمومی، هم‌امضا با نسخهٔ اکسل:
    * ``build_exam_results_pdf``  ↔ ``reports.build_exam_results_xlsx``
    * ``build_seminar_pdf``       ↔ ``reports.build_seminar_xlsx``
"""
from __future__ import annotations

from html import escape
from io import BytesIO
from pathlib import Path
import re

from .reports import _jalali_stamp

FONT_DIR = Path(__file__).resolve().parent.parent / "static" / "fonts"
BRAND = "آکادمی برادران"

# پالت: همان آبی هدر اکسل (#2455C9) + سایه‌های ملایم
C_PRIMARY = "#2455C9"
C_PRIMARY_DARK = "#173A8A"
C_ZEBRA = "#F3F6FD"
C_LINE = "#D9E0F0"
C_TEXT = "#1F2937"
C_MUTED = "#6B7280"

_FA_DIGITS = str.maketrans("0123456789.", "۰۱۲۳۴۵۶۷۸۹٫")


class PdfUnavailable(RuntimeError):
    """PyMuPDF نصب نیست یا ساخت PDF شکست خورد."""


def fa(value) -> str:
    """متن/عدد را با ارقام فارسی برمی‌گرداند (برای نمایش در PDF)."""
    return str(value).translate(_FA_DIGITS)


def _num(score) -> str:
    if score is None:
        return "—"
    try:
        value = float(score)
    except (TypeError, ValueError):
        return fa(score)
    return fa(f"{value:.2f}".rstrip("0").rstrip("."))


def _cell(value) -> str:
    text = "—" if value is None or value == "" else str(value)
    return escape(text)


def _now_jalali() -> str:
    from django.utils import timezone
    return fa(_jalali_stamp(timezone.now()))


def _css(font_pt: float) -> str:
    return f"""
@font-face {{ font-family: vazir; src: url(Vazirmatn-Regular.ttf); }}
@font-face {{ font-family: vazir; font-weight: bold; src: url(Vazirmatn-Bold.ttf); }}
body {{ font-family: vazir; direction: rtl; text-align: right; color: {C_TEXT}; font-size: {font_pt}pt; }}
.hero {{ background-color: {C_PRIMARY}; color: #ffffff; padding: 14pt 18pt 12pt 18pt; }}
.hero p {{ text-align: left; }}
.hero-brand {{ font-size: 9pt; color: #DCE6FF; margin: 0; }}
.hero-title {{ font-size: 17pt; font-weight: bold; color: #ffffff; margin: 3pt 0 2pt 0; }}
.hero-sub {{ font-size: 9.5pt; color: #DCE6FF; margin: 0; }}
.stats {{ width: 100%; margin: 9pt 0 9pt 0; }}
.stat {{ background-color: {C_ZEBRA}; border: 0.8pt solid {C_LINE}; padding: 6pt 8pt; text-align: center; }}
.stat-n {{ font-size: 15pt; font-weight: bold; color: {C_PRIMARY_DARK}; margin: 0; }}
.stat-l {{ font-size: 8.5pt; color: {C_MUTED}; margin: 0; }}
table.data {{ width: 100%; border-collapse: collapse; }}
th {{ background-color: {C_PRIMARY}; color: #ffffff; font-weight: bold; text-align: center;
     padding: 6pt 4pt; border: 0.6pt solid {C_PRIMARY}; }}
td {{ text-align: center; padding: 5pt 4pt; border-bottom: 0.6pt solid {C_LINE}; }}
td.alt {{ background-color: {C_ZEBRA}; }}
td.name {{ text-align: right; font-weight: bold; }}
.empty {{ text-align: center; color: {C_MUTED}; padding: 24pt 0 24pt 0; }}
.h2 {{ text-align: left; font-size: 12pt; font-weight: bold; color: {C_PRIMARY_DARK}; margin: 14pt 0 4pt 0; }}
.pb {{ page-break-before: always; }}
.ok {{ color: #166534; font-weight: bold; }}
.bad {{ color: #B91C1C; font-weight: bold; }}
.warn {{ color: #B45309; }}
.key {{ font-weight: bold; color: {C_PRIMARY_DARK}; }}
"""


def _stat_table(stats: list[tuple[str, object]]) -> str:
    if not stats:
        return ""
    cells = "".join(
        f'<td class="stat"><p class="stat-n"><span dir="ltr">{escape(fa(n))}</span></p><p class="stat-l" dir="rtl">{escape(label)}</p></td>'
        for label, n in reversed(stats)  # جدول LTR است؛ برای چیدمان راست‌به‌چپ معکوس می‌چینیم
    )
    return f'<table class="stats" dir="ltr"><tr>{cells}</tr></table>'


def _data_table(headers: list[str], rows: list[list[str]], weights: list[float], name_col: int | None = 1) -> str:
    if not rows:
        return '<p class="empty">موردی برای نمایش وجود ندارد.</p>'
    total = float(sum(weights)) or 1.0
    widths = [f"{w / total * 100:.2f}%" for w in weights]
    # جدول در حالت LTR چیده می‌شود و ستون‌ها از اول به آخر معکوس می‌شوند تا ستون «ردیف» سمت راست بیفتد.
    order = list(range(len(headers)))[::-1]
    head = "".join(f'<th style="width:{widths[i]}" dir="rtl">{escape(headers[i])}</th>' for i in order)
    body = []
    for r_index, row in enumerate(rows):
        alt = " alt" if r_index % 2 else ""
        tds = []
        for i in order:
            cls = f"name{alt}" if i == name_col else alt.strip()
            attr = f' class="{cls}"' if cls else ""
            tds.append(f'<td{attr} dir="rtl">{row[i]}</td>')
        body.append(f"<tr>{''.join(tds)}</tr>")
    return f'<table class="data" dir="ltr"><tr>{head}</tr>{"".join(body)}</table>'


def _document_html(*, title: str, subtitle: str, stats, headers, rows, weights, name_col=1) -> str:
    return (
        "<html><body dir=\"rtl\">"
        f'<div class="hero"><p class="hero-brand">{escape(BRAND)}</p>'
        f'<p class="hero-title">{escape(title)}</p>'
        f'<p class="hero-sub">{escape(subtitle)}</p></div>'
        f"{_stat_table(stats)}"
        f"{_data_table(headers, rows, weights, name_col)}"
        "</body></html>"
    )


def _render(html: str, *, font_pt: float, doc_title: str, paper: str = "a4-l", table_pages=None, extra_tables=()) -> BytesIO:
    try:
        import pymupdf
    except Exception as exc:  # noqa: BLE001
        raise PdfUnavailable("کتابخانهٔ PyMuPDF روی سرور نصب نیست (pip install pymupdf).") from exc

    css = _css(font_pt)
    try:
        archive = pymupdf.Archive(str(FONT_DIR))
        def placed_story(page_html, area):
            """Right-align Story's intrinsically sized tables within the page.

            MuPDF ignores auto margins on tables, so measure each table and
            apply a margin to its wrapper. If a tentative page overflows, do
            not realign it: the paginator will retry with fewer rows.
            """
            index = 0
            pattern = r'(<table\s+class="(?:data|stats)"[^>]*>.*?</table>)'

            def wrap(match):
                nonlocal index
                number = index
                index += 1
                table = match.group(1).replace("<table ", f'<table id="pdf-table-{number}" ', 1)
                return f'<div style="margin-left:PDFSHIFT{number}pt">{table}</div>'

            marked = re.sub(pattern, wrap, page_html, flags=re.S)
            initial = re.sub(r"PDFSHIFT\d+", "0", marked)
            candidate = pymupdf.Story(html=initial, user_css=css, archive=archive)
            more, filled = candidate.place(area)
            if not index or more or pymupdf.Rect(filled).y1 > area.y1 + 0.5:
                return candidate, more, filled
            positions = {}

            def collect(position):
                if position.id and position.id.startswith("pdf-table-"):
                    positions[position.id] = position.rect

            candidate.element_positions(collect)
            aligned = marked
            for number in range(index):
                rect = positions.get(f"pdf-table-{number}")
                shift = max(0, area.x1 - 10 - rect[2]) if rect else 0
                aligned = aligned.replace(f"PDFSHIFT{number}pt", f"{shift:.2f}pt")
            if not positions:
                return candidate, more, filled
            candidate = pymupdf.Story(html=aligned, user_css=css, archive=archive)
            more, filled = candidate.place(area)
            return candidate, more, filled

        raw = BytesIO()
        writer = pymupdf.DocumentWriter(raw)
        mediabox = pymupdf.paper_rect(paper)  # پیش‌فرض A4 افقی؛ برای جدول‌های پهن مناسب‌تر است
        where = mediabox + (26, 26, -26, -42)
        def render_table(spec):
            # Story does not repeat table headers across page breaks. Build a
            # separate table per page and measure it before drawing, so even
            # variable-height rows retain their headings without losing data.
            all_rows = spec["rows"]

            def table_page(chunk, *, first):
                if spec.get("layout") == "page":
                    blocks = list(spec.get("prefix_blocks", [])) if first else []
                    blocks += [_h2(spec["table_heading"]), _data_table(
                        spec["headers"], chunk, spec["weights"],
                        spec.get("name_col", 1))]
                    return _page_html(title=spec["title"], subtitle=spec["subtitle"],
                                      stats=spec["stats"], blocks=blocks)
                return _document_html(
                    title=spec["title"], subtitle=spec["subtitle"],
                    stats=spec["stats"], headers=spec["headers"],
                    rows=chunk, weights=spec["weights"],
                    name_col=spec.get("name_col", 1))

            offset = 0
            while offset < len(all_rows):
                lo, hi, best = 1, min(30, len(all_rows) - offset), None
                while lo <= hi:
                    count = (lo + hi) // 2
                    page_html = table_page(all_rows[offset:offset + count], first=offset == 0)
                    candidate, more, filled = placed_story(page_html, where)
                    # MuPDF may return more=0 while an oversized table extends
                    # below the page. Checking the actual bounds is essential:
                    # otherwise the last rows silently disappear from the PDF.
                    if more or pymupdf.Rect(filled).y1 > where.y1 + 0.5:
                        hi = count - 1
                    else:
                        best = (candidate, count)
                        lo = count + 1
                if best is None:
                    # A single unusually long row needs multiple pages. Keep
                    # its full content rather than silently truncating it.
                    page_html = table_page(all_rows[offset:offset + 1], first=offset == 0)
                    candidate, more, filled = placed_story(page_html, where)
                    filled = pymupdf.Rect(filled)
                    page_box, page_area = mediabox, where
                    if filled.y1 > where.y1 + 0.5:
                        # A single exceptionally tall row cannot split inside
                        # MuPDF's table renderer. Use a taller page rather than
                        # silently clipping private or user-supplied data.
                        height = mediabox.height + (filled.y1 - where.y1) + 4
                        if height > 14400:
                            raise PdfUnavailable("یک ردیف گزارش بیش از اندازه بلند است.")
                        page_box = pymupdf.Rect(0, 0, mediabox.width, height)
                        page_area = page_box + (26, 26, -26, -42)
                        candidate, more, filled = placed_story(page_html, page_area)
                        filled = pymupdf.Rect(filled)
                    while True:
                        if (more and filled.is_empty) or filled.y1 > page_area.y1 + 0.5:
                            raise PdfUnavailable("محتوای گزارش در صفحه جا نمی‌شود.")
                        dev = writer.begin_page(page_box)
                        candidate.draw(dev)
                        writer.end_page()
                        if not more:
                            break
                        more, filled = candidate.place(page_area)
                        filled = pymupdf.Rect(filled)
                    offset += 1
                else:
                    candidate, count = best
                    dev = writer.begin_page(mediabox)
                    candidate.draw(dev)
                    writer.end_page()
                    offset += count

        if table_pages is None or not table_pages["rows"]:
            story, more, filled = placed_story(html, where)
            while True:
                filled = pymupdf.Rect(filled)
                if (more and filled.is_empty) or filled.y1 > where.y1 + 0.5:
                    raise PdfUnavailable("محتوای گزارش در صفحه جا نمی‌شود.")
                dev = writer.begin_page(mediabox)
                story.draw(dev)
                writer.end_page()
                if not more:
                    break
                more, filled = story.place(where)
        else:
            render_table(table_pages)
        for spec in extra_tables:
            if spec["rows"]:
                render_table(spec)
        writer.close()

        doc = pymupdf.open(stream=raw.getvalue(), filetype="pdf")
        total = doc.page_count
        stamp = _now_jalali()
        for index, page in enumerate(doc, start=1):
            rect = page.rect
            page.draw_line((26, rect.height - 36), (rect.width - 26, rect.height - 36), color=(0.85, 0.88, 0.94), width=0.8)
            footer_css = css + "body{font-size:8pt;color:#6B7280;} .r{text-align:right;} .l{text-align:left;}"
            page.insert_htmlbox(
                pymupdf.Rect(rect.width / 2, rect.height - 32, rect.width - 26, rect.height - 12),
                f'<p class="r">{escape(BRAND)} · {escape(stamp)}</p>', css=footer_css, archive=archive)
            page.insert_htmlbox(
                pymupdf.Rect(26, rect.height - 32, rect.width / 2, rect.height - 12),
                f'<p class="l">صفحه {fa(index)} از {fa(total)}</p>', css=footer_css, archive=archive)
        doc.set_metadata({"title": doc_title, "author": BRAND, "creator": BRAND})
        out = BytesIO(doc.tobytes(garbage=4, deflate=True))
        doc.close()
        out.seek(0)
        return out
    except PdfUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001
        raise PdfUnavailable(f"ساخت PDF ناموفق بود: {exc}") from exc


def _score_header(label: str, maximum) -> str:
    return f"{label} (از {fa(maximum)})" if maximum else label


def _column_parts(headers, rows, weights, *, leading, trailing=0, chunk_size=4):
    """Keep identifier columns on each horizontal section of a wide report."""
    variable_end = len(headers) - trailing
    variable = list(range(leading, variable_end))
    groups = [variable[i:i + chunk_size] for i in range(0, len(variable), chunk_size)] or [[]]
    result = []
    for group in groups:
        indexes = list(range(leading)) + group + list(range(variable_end, len(headers)))
        result.append(([headers[i] for i in indexes],
                       [[row[i] for i in indexes] for row in rows],
                       [weights[i] for i in indexes]))
    return result


def _part_subtitle(subtitle, index, total):
    return f"{subtitle} · بخش {fa(index)} از {fa(total)}" if total > 1 else subtitle


def build_exam_results_pdf(*, exam_title: str, total_max, subscale_columns: list[dict], rows) -> BytesIO:
    """PDF نتایج آزمون؛ همان ستون‌ها و ترتیب اکسل (ردیف، نام، شماره، مشاور، نمره کل، خرده‌مقیاس‌ها)."""
    rows = list(rows)
    headers = ["ردیف", "نام و نام خانوادگی", "شماره تماس", "مشاور", _score_header("نمره کل", total_max)] + [
        _score_header(c["label"], c.get("max")) for c in subscale_columns
    ]
    weights = [5, 24, 14, 18, 12] + [12] * len(subscale_columns)
    table_rows = []
    scores = []
    for index, row in enumerate(rows, start=1):
        line = [fa(index), _cell(row["student_name"]), f'<span dir="ltr">{escape(fa(row.get("student_phone") or "—"))}</span>',
                _cell(row.get("counselor_name")), _num(row["score"])]
        try:
            scores.append(float(row["score"]))
        except (TypeError, ValueError):
            pass
        for column in subscale_columns:
            line.append(_num(row.get("subscale_scores", {}).get(column["code"], {}).get("score")))
        table_rows.append(line)
    stats = [("تعداد شرکت‌کننده", len(rows))]
    if scores:
        stats += [("میانگین نمره کل", _num(round(sum(scores) / len(scores), 2))),
                  ("بالاترین نمره", _num(max(scores))), ("پایین‌ترین نمره", _num(min(scores)))]
    title = f"نتایج آزمون: {exam_title}"
    subtitle = f"تاریخ تهیه گزارش: {_now_jalali()}"
    parts = _column_parts(headers, table_rows, weights, leading=5)
    specs = [{"title": title, "subtitle": _part_subtitle(subtitle, i, len(parts)), "stats": stats,
              "headers": part_headers, "rows": part_rows, "weights": part_weights}
             for i, (part_headers, part_rows, part_weights) in enumerate(parts, 1)]
    html = _document_html(title=title, subtitle=subtitle, stats=stats, headers=headers,
                          rows=table_rows, weights=weights) if not table_rows else ""
    return _render(html, font_pt=9.5 if len(headers) <= 8 else 8.5,
                   doc_title=f"نتایج آزمون {exam_title}", table_pages=specs[0], extra_tables=specs[1:])


def build_seminar_pdf(*, title: str, labels: list, summary: dict, rows: list, is_paid: bool = False) -> BytesIO:
    """PDF ثبت‌نام‌های یک سمینار؛ همان ستون‌ها و ترتیب اکسل."""
    headers = ["ردیف", "کد پیگیری"] + list(labels) + ["تاریخ ثبت‌نام", "وضعیت"] + (["فیش واریزی"] if is_paid else [])
    weights = [5, 12] + [16] * len(labels) + [14, 11] + ([9] if is_paid else [])
    table_rows = []
    for index, row in enumerate(rows, start=1):
        # دو مقدار اول (کد ملی، موبایل) عددی‌اند و با ارقام فارسی نشان داده می‌شوند؛ بقیه همان‌طور که کاربر وارد کرده
        values = [f'<span dir="ltr">{escape(fa(v))}</span>' if i < 2 else _cell(v)
                  for i, v in enumerate(row["values"])]
        line = [fa(index), escape(str(row["code"]))] + values
        line += [escape(fa(_jalali_stamp(row["registered_at"]))), _cell(row["status"])]
        if is_paid:
            line.append("دارد" if row["has_receipt"] else "—")
        table_rows.append(line)
    names = summary.get("labels", {})
    stats = [("ثبت‌نام‌شده", summary.get("registered", 0)),
             (names.get("approved", "تأییدشده"), summary.get("approved", 0)),
             (names.get("pending", "در انتظار تأیید"), summary.get("pending", 0)),
             (names.get("rejected", "ردشده"), summary.get("rejected", 0))]
    subtitle = f"تاریخ تهیه گزارش: {_now_jalali()}"
    parts = _column_parts(headers, table_rows, weights, leading=2, trailing=3 if is_paid else 2)
    specs = [{"title": title, "subtitle": _part_subtitle(subtitle, i, len(parts)), "stats": stats,
              "headers": part_headers, "rows": part_rows, "weights": part_weights, "name_col": None}
             for i, (part_headers, part_rows, part_weights) in enumerate(parts, 1)]
    html = _document_html(title=title, subtitle=subtitle, stats=stats, headers=headers,
                          rows=table_rows, weights=weights, name_col=None) if not table_rows else ""
    return _render(html, font_pt=9.5 if len(headers) <= 8 else 8.5, doc_title=title,
                   table_pages=specs[0], extra_tables=specs[1:])


# ---------------------------------------------------------------- آزمون‌های درسی (آزمون از روی فایل)

def _page_html(*, title: str, subtitle: str, stats, blocks: list[str]) -> str:
    return (
        "<html><body dir=\"rtl\">"
        f'<div class="hero"><p class="hero-brand">{escape(BRAND)}</p>'
        f'<p class="hero-title">{escape(title)}</p><p class="hero-sub">{escape(subtitle)}</p></div>'
        f"{_stat_table(stats)}{''.join(blocks)}</body></html>"
    )


def _h2(text: str, page_break: bool = False) -> str:
    return f'<p class="h2{" pb" if page_break else ""}">{escape(text)}</p>'


_STATE_TEXT = {"ok": ('<span class="ok">درست</span>'), "bad": ('<span class="bad">غلط</span>'),
               "blank": ('<span class="warn">نزده</span>'), "void": "حذف‌شده"}


def _lesson_table(sections: list[dict]) -> str:
    rows = [[escape(x["name"]), f'{fa(x["start"])} تا {fa(x["end"])}', fa(x["correct"]), fa(x["wrong"]),
             fa(x["blank"]), f'{_num(x["percent"])}٪'] for x in sections]
    return _data_table(["درس", "سوال‌ها", "صحیح", "غلط", "نزده", "درصد"], rows, [26, 18, 12, 12, 12, 14], name_col=0)


def _key_tables(answer_key: list, lessons: list[dict], per_row: int = 8) -> list[dict]:
    """کلید پاسخ به‌صورت جدول فشرده: هر ردیف per_row جفت «سوال ← گزینهٔ درست»؛ برای آزمون چنددرسی هر درس جدا."""
    groups = [(x["name"], x["start"], x["end"]) for x in lessons] or [("", 1, len(answer_key))]
    out = []
    for name, start, end in groups:
        nums = list(range(start, end + 1))
        if not nums:
            continue
        rows = []
        for i in range(0, len(nums), per_row):
            chunk = nums[i:i + per_row]
            line = []
            for n in chunk:
                k = answer_key[n - 1] if n - 1 < len(answer_key) else 0
                line += [fa(n), f'<span class="key">{fa(k) if k else "—"}</span>']
            line += ["", ""] * (per_row - len(chunk))
            rows.append(line)
        headers = ["سوال", "پاسخ"] * per_row
        out.append({"heading": "کلید پاسخ" + (f" — {name}" if name else ""),
                    "headers": headers, "rows": rows, "weights": [6, 6] * per_row})
    return out


def build_student_exam_pdf(*, exam_title: str, student_name: str, finished_at: str, correct: int, wrong: int, blank: int,
                           percent, rank: tuple[int, int] | None, sections: list[dict], rows: list[dict],
                           show_key: bool) -> BytesIO:
    """کارنامهٔ یک دانش‌آموز در آزمون درسی: نتیجهٔ کل، نتیجهٔ هر درس و (اگر مجاز باشد) پاسخ هر سوال در کنار پاسخ صحیح.

    ``rows``: [{"n", "lesson", "chosen", "key", "state"}]؛ ``show_key=False`` یعنی مشاور نمایش پاسخ‌ها را برای دانش‌آموز بسته است.
    """
    stats = [("درصد", _num(percent) + "٪"), ("صحیح", correct), ("غلط", wrong), ("نزده", blank)]
    if rank:
        stats.append(("رتبه / تعداد", f"{fa(rank[0])} / {fa(rank[1])}"))
    blocks = []
    if sections:
        blocks += [_h2("نتیجهٔ هر درس"), _lesson_table(sections)]
    if show_key and rows:
        multi = any(r["lesson"] for r in rows)
        headers = ["سوال"] + (["درس"] if multi else []) + ["پاسخ شما", "پاسخ صحیح", "وضعیت"]
        weights = [8] + ([22] if multi else []) + [14, 14, 14]
        table = []
        for r in rows:
            line = [fa(r["n"])] + ([escape(r["lesson"])] if multi else []) + [
                fa(r["chosen"]) if r["chosen"] else "—", f'<span class="key">{fa(r["key"])}</span>' if r["key"] else "—",
                _STATE_TEXT.get(r["state"], "")]
            table.append(line)
        return _render("", font_pt=9.5, doc_title=f"کارنامه {exam_title}", paper="a4", table_pages={
            "title": f"کارنامه: {exam_title}", "subtitle": f"{student_name} · {finished_at}", "stats": stats,
            "headers": headers, "rows": table, "weights": weights, "name_col": None,
            "layout": "page", "table_heading": "پاسخ هر سوال", "prefix_blocks": blocks,
        })
    html = _page_html(title=f"کارنامه: {exam_title}", subtitle=f"{student_name} · {finished_at}", stats=stats, blocks=blocks)
    return _render(html, font_pt=9.5, doc_title=f"کارنامه {exam_title}", paper="a4")


def build_uploaded_exam_pdf(*, exam_title: str, subtitle: str, lessons: list[dict], students: list[dict],
                            answer_key: list) -> BytesIO:
    """نتایج همهٔ دانش‌آموزان یک آزمون درسی + کلید پاسخ (برای مشاور).

    ``students``: [{"name", "status", "percent", "correct", "wrong", "blank", "lessons": [درصد هر درس]}]
    """
    done = [x for x in students if x["status"] == "COMPLETED" and x["percent"] is not None]
    stats = [("دانش‌آموز", len(students)), ("پایان‌یافته", len(done))]
    if done:
        pcts = [float(x["percent"]) for x in done]
        stats += [("میانگین درصد", _num(round(sum(pcts) / len(pcts), 1))), ("بالاترین", _num(max(pcts))), ("پایین‌ترین", _num(min(pcts)))]
    status_text = {"COMPLETED": "پایان‌یافته", "STARTED": "در حال برگزاری", "ASSIGNED": "شروع‌نشده"}
    ordered = sorted(students, key=lambda x: (x["status"] != "COMPLETED", -(float(x["percent"]) if x["percent"] is not None else 0)))
    headers = ["ردیف", "نام و نام خانوادگی", "وضعیت", "درصد", "صحیح", "غلط", "نزده"] + [f'{x["name"]} (٪)' for x in lessons]
    weights = [5, 24, 13, 9, 8, 8, 8] + [11] * len(lessons)
    table = []
    for i, x in enumerate(ordered, start=1):
        finished = x["status"] == "COMPLETED"
        line = [fa(i), _cell(x["name"]), status_text.get(x["status"], ""), _num(x["percent"]) if finished else "—",
                fa(x["correct"]) if finished else "—", fa(x["wrong"]) if finished else "—", fa(x["blank"]) if finished else "—"]
        lesson_scores = list(x.get("lessons") or [])[:len(lessons)]
        lesson_scores += [None] * (len(lessons) - len(lesson_scores))
        line += [_num(p) if finished else "—" for p in lesson_scores]
        table.append(line)
    title = f"نتایج آزمون: {exam_title}"
    parts = _column_parts(headers, table, weights, leading=7)
    result_specs = [{"title": title, "subtitle": _part_subtitle(subtitle, i, len(parts)), "stats": stats,
                     "headers": part_headers, "rows": part_rows, "weights": part_weights,
                     "layout": "page", "table_heading": "نتایج دانش‌آموزان"}
                    for i, (part_headers, part_rows, part_weights) in enumerate(parts, 1)]
    html = _page_html(title=title, subtitle=subtitle, stats=stats,
                      blocks=[_h2("نتایج دانش‌آموزان"), _data_table(headers, table, weights)]) if not table else ""
    font = 9.5 if len(headers) <= 9 else 8.5
    key_specs = [{"title": title, "subtitle": subtitle, "stats": [], "headers": item["headers"],
                  "rows": item["rows"], "weights": item["weights"], "name_col": None,
                  "layout": "page", "table_heading": item["heading"]}
                 for item in _key_tables(answer_key, lessons)]
    return _render(html, font_pt=font, doc_title=f"نتایج آزمون {exam_title}",
                   table_pages=result_specs[0], extra_tables=result_specs[1:] + key_specs)


def build_table_pdf(*, title: str, headers: list[str], rows: list[list], weights: list[int], ltr_columns=()) -> BytesIO:
    """Export a scoped, already-prepared table as a paginated Persian PDF."""
    table_rows = [[f'<span dir="ltr">{_cell(value)}</span>' if i in ltr_columns else _cell(value)
                   for i, value in enumerate(row)] for row in rows]
    html = _document_html(title=title, subtitle=f"تاریخ تهیه گزارش: {_now_jalali()}",
                          stats=[("تعداد ردیف", len(rows))], headers=headers,
                          rows=table_rows, weights=weights) if not table_rows else ""
    return _render(html, font_pt=8.5 if len(headers) > 8 else 9.5, doc_title=title, table_pages={
        "title": title, "subtitle": f"تاریخ تهیه گزارش: {_now_jalali()}",
        "stats": [("تعداد ردیف", len(rows))], "headers": headers,
        "rows": table_rows, "weights": weights,
    })
