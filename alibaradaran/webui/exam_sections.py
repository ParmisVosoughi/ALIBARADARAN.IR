"""چند درس در یک آزمون درسی: تقسیم سوال‌ها به درس‌ها و آمار هر درس.

درس‌ها به ترتیب سوال‌ها می‌آیند: «ریاضی ۲۰ سوال، فیزیک ۱۵ سوال» یعنی سوال ۱ تا ۲۰ ریاضی و ۲۱ تا ۳۵ فیزیک.
"""
from __future__ import annotations

MAX_SECTIONS = 12


def _num(value) -> int:
    try:
        return int(str(value).translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")).strip() or 0)
    except ValueError:
        return -1


def parse_sections(names, counts, total: int) -> tuple[list[dict], list[str]]:
    """ردیف‌های فرم (نام درس + تعداد سوال) را بررسی می‌کند. ردیف کاملاً خالی نادیده گرفته می‌شود.

    فقط یک درس یا هیچ درس = آزمون تک‌درسی (لیست خالی). جمع تعداد سوال‌ها باید برابر ``total`` باشد.
    """
    rows, errors = [], []
    for i, (name, count) in enumerate(zip(names, counts), start=1):
        name, raw = (name or "").strip()[:80], (count or "").strip()
        if not name and not raw:
            continue
        n = _num(raw)
        if not name:
            errors.append(f"نام درس ردیف {i} را وارد کنید.")
        if n < 1:
            errors.append(f"تعداد سوال درس «{name or i}» باید عدد مثبت باشد.")
        rows.append({"name": name, "count": max(n, 0)})
    if len(rows) > MAX_SECTIONS:
        errors.append(f"حداکثر {MAX_SECTIONS} درس در یک آزمون مجاز است.")
    if errors:
        return rows, errors
    if len(rows) <= 1:
        return [], []
    if sum(r["count"] for r in rows) != total:
        errors.append(f"جمع سوال‌های درس‌ها ({sum(r['count'] for r in rows)}) باید برابر تعداد کل سوال‌ها ({total}) باشد.")
    return rows, errors


def ranges(sections: list[dict]) -> list[dict]:
    out, start = [], 1
    for s in sections or []:
        n = int(s.get("count") or 0)
        out.append({"name": s.get("name", ""), "count": n, "start": start, "end": start + n - 1})
        start += n
    return out


def stats(exam, answers: dict) -> list[dict]:
    """آمار هر درس: صحیح/غلط/نزده و درصد (همان فرمول تصحیح کل آزمون)."""
    key = list(exam.answer_key or [])
    out = []
    for r in ranges(exam.sections):
        correct = wrong = blank = valid = 0
        for n in range(r["start"], r["end"] + 1):
            k = key[n - 1] if n - 1 < len(key) else 0
            if not k:
                continue
            valid += 1
            v = _num(answers.get(str(n), 0))
            if not 1 <= v <= exam.choice_count:
                blank += 1
            elif v == k:
                correct += 1
            else:
                wrong += 1
        penalty = wrong / max(exam.choice_count - 1, 1) if exam.negative_score else 0
        pct = round((correct - penalty) / valid * 100, 1) if valid else 0.0
        out.append({**r, "correct": correct, "wrong": wrong, "blank": blank, "valid": valid, "percent": pct, "width": max(0, min(100, round(pct)))})
    return out


def title_of(exam) -> str:
    """نام درس(ها) برای نمایش: چند درس با «، » به هم می‌چسبند."""
    if exam.sections:
        return "، ".join(s["name"] for s in exam.sections)
    return exam.course_name
