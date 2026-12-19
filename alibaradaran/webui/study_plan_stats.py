"""Progress numbers for a student's study plan (گزارش پیشرفت).

"Study time" is what the student reports in «چند ساعت خواندی؟» on each ticked
item (older ticks without a report count the planned duration), so
«۱۰ ساعت از ۱۲ ساعت» means: the counselor planned 12 hours and the student
reported 10 hours of study.

The week runs Saturday → Friday, the Iranian school week.
"""
from __future__ import annotations

import datetime as _dt
import math

from .templatetags.jalali_tags import gregorian_to_jalali

_FA = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def _fa(value) -> str:
    return str(value).translate(_FA)


def minutes_label(minutes: int) -> str:
    """90 -> «۱ ساعت و نیم», 0 -> «۰ ساعت», 45 -> «۴۵ دقیقه»."""
    minutes = int(minutes or 0)
    hours, rest = divmod(minutes, 60)
    if hours == 0:
        if rest == 0:
            return "۰ ساعت"
        return "نیم ساعت" if rest == 30 else f"{_fa(rest)} دقیقه"
    label = f"{_fa(hours)} ساعت"
    if rest == 30:
        return label + " و نیم"
    return label + (f" و {_fa(rest)} دقیقه" if rest else "")


def percent(done: int, total: int) -> int:
    return 0 if not total else min(100, round(100 * done / total))


def percent_label(done: int, total: int) -> str:
    return _fa(percent(done, total)) + "٪"


def week_start(day: _dt.date) -> _dt.date:
    """The Saturday that starts the week containing ``day``."""
    return day - _dt.timedelta(days=(day.weekday() - 5) % 7)


def done_minutes(item) -> int:
    """Study time that counts for a ticked item: what the student reported
    («چند ساعت خواندی؟»); older ticks without a report fall back to the plan."""
    if not item.is_done:
        return 0
    reported = item.reported_study_minutes
    return item.duration_minutes if reported is None else reported


def _bucket(items):
    planned = sum(i.duration_minutes for i in items)
    done = sum(done_minutes(i) for i in items)
    return planned, done


def _block(items) -> dict:
    planned, done = _bucket(items)
    return {
        "planned_minutes": planned, "done_minutes": done,
        "planned_label": minutes_label(planned), "done_label": minutes_label(done),
        "percent": percent(done, planned), "percent_label": percent_label(done, planned),
        "items_total": len(items), "items_done": sum(1 for i in items if i.is_done),
    }


CHART_WEEKS = 8  # the chart shows the last 8 weeks, ending with the current one

# SVG canvas (all colours live in study_plan.css: the CSP forbids inline styles)
_W, _H = 640, 280
_PLOT_L, _PLOT_R, _PLOT_T, _PLOT_B = 16, 588, 28, 228


def _num(value: float) -> str:
    """Plain «12.5» for SVG attributes (never localised by Django)."""
    return f"{value:.1f}"


def _hours_label(minutes: int) -> str:
    """90 -> «۱٫۵», 120 -> «۲»: the number printed above a bar."""
    text = f"{minutes / 60:.1f}".rstrip("0").rstrip(".")
    return _fa(text).replace(".", "٫")


def _nice_top(max_minutes: int) -> tuple[int, int]:
    """(axis top in hours, tick step in hours) for the tallest bar."""
    top = max(1, math.ceil(max_minutes / 60))
    step = 1 if top <= 6 else 2 if top <= 12 else 5 if top <= 30 else 10
    return math.ceil(top / step) * step, step


def weekly_chart(items, today: _dt.date, weeks: int = CHART_WEEKS) -> dict:
    """Weekly study hours for the last ``weeks`` weeks (Saturday → Friday).

    Per week: ``planned`` = everything the counselor scheduled, ``done`` = what
    the student ticked (same definition as the rest of the progress report).
    Time flows right → left like the rest of the RTL page; the week with the
    most done hours is flagged as the peak («اوج»).
    """
    this_week = week_start(today)
    starts = [this_week - _dt.timedelta(days=7 * (weeks - 1 - i)) for i in range(weeks)]
    totals = {s: [0, 0] for s in starts}
    for item in items:
        bucket = totals.get(week_start(item.plan_date))
        if bucket is not None:
            bucket[0] += item.duration_minutes
            bucket[1] += done_minutes(item)

    top_hours, step = _nice_top(max((max(v) for v in totals.values()), default=0))
    plot_h = _PLOT_B - _PLOT_T

    def y_of(minutes: int) -> float:
        return _PLOT_B - (minutes / 60) / top_hours * plot_h

    col_w = (_PLOT_R - _PLOT_L) / weeks
    done_values = [totals[s][1] for s in starts]
    peak_index = None
    if max(done_values) > 0:
        peak_index = max(i for i, v in enumerate(done_values) if v == max(done_values))

    columns = []
    for i, start in enumerate(starts):
        planned, done = totals[start]
        cx = _PLOT_R - col_w * (i + 0.5)  # oldest week at the right edge
        _, jm, jd = gregorian_to_jalali(start.year, start.month, start.day)
        label = f"{_fa(jm)}/{_fa(jd)}"
        columns.append({
            "label": label,
            "is_current": start == this_week,
            "is_peak": i == peak_index,
            "cx": _num(cx),
            "planned_x": _num(cx - 22), "planned_y": _num(y_of(planned)),
            "planned_h": _num(_PLOT_B - y_of(planned)),
            "done_x": _num(cx - 14), "done_y": _num(y_of(done)),
            "done_h": _num(_PLOT_B - y_of(done)),
            "value_y": _num(min(y_of(done), y_of(planned)) - 6),
            "peak_y": _num(min(y_of(done), y_of(planned)) - 19),
            "has_done": done > 0,
            "done_hours": _hours_label(done),
            "title": f"هفتهٔ {label}: {minutes_label(done)} از {minutes_label(planned)} برنامه",
        })

    ticks = [{"y": _num(y_of(h * 60)), "label": _fa(h)} for h in range(0, top_hours + 1, step)]
    peak = columns[peak_index] if peak_index is not None else None
    return {
        "columns": columns, "ticks": ticks, "weeks": weeks, "peak": peak,
        "weeks_label": _fa(weeks),
        "width": _W, "height": _H, "plot_l": _PLOT_L, "plot_r": _PLOT_R,
        "axis_x": _num(_PLOT_R + 8), "label_y": _PLOT_B + 22, "current_y": _PLOT_B + 40,
        "peak_hours": _hours_label(done_values[peak_index]) if peak is not None else "",
    }


def _nice_count_scale(max_value: int) -> tuple[int, int]:
    """(axis top, tick step) for question counts: at most ~5 ticks, round steps."""
    max_value = max(int(max_value), 1)
    for step in (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000):
        if math.ceil(max_value / step) <= 5:
            return math.ceil(max_value / step) * step, step
    return math.ceil(max_value / 10000) * 10000, 10000


def weekly_questions_chart(items, today: _dt.date, weeks: int = CHART_WEEKS) -> dict:
    """Questions per week for the last ``weeks`` weeks, split into tests and essays.

    Bars are stacked (tests at the bottom, essays on top) so the bar height is the
    total number of questions. ``done`` counts only the items the student ticked:
    tests / essays = the number the student reported solving (falls back to the
    planned number for older ticks without a report). The dashed outline is everything the counselor planned.
    """
    this_week = week_start(today)
    starts = [this_week - _dt.timedelta(days=7 * (weeks - 1 - i)) for i in range(weeks)]
    totals = {s: {"plan_t": 0, "plan_e": 0, "done_t": 0, "done_e": 0} for s in starts}
    for item in items:
        bucket = totals.get(week_start(item.plan_date))
        if bucket is None:
            continue
        bucket["plan_t"] += item.test_count or 0
        bucket["plan_e"] += item.essay_count or 0
        if item.is_done:
            reported = item.reported_test_count
            bucket["done_t"] += (item.test_count or 0) if reported is None else reported
            reported_e = item.reported_essay_count
            bucket["done_e"] += (item.essay_count or 0) if reported_e is None else reported_e

    top, step = _nice_count_scale(max(
        (max(v["plan_t"] + v["plan_e"], v["done_t"] + v["done_e"]) for v in totals.values()), default=0))
    plot_h = _PLOT_B - _PLOT_T

    def y_of(count: int) -> float:
        return _PLOT_B - count / top * plot_h

    col_w = (_PLOT_R - _PLOT_L) / weeks
    columns = []
    for i, start in enumerate(starts):
        v = totals[start]
        plan_total, done_total = v["plan_t"] + v["plan_e"], v["done_t"] + v["done_e"]
        cx = _PLOT_R - col_w * (i + 0.5)
        _, jm, jd = gregorian_to_jalali(start.year, start.month, start.day)
        label = f"{_fa(jm)}/{_fa(jd)}"
        test_h, essay_h = v["done_t"] / top * plot_h, v["done_e"] / top * plot_h
        columns.append({
            "label": label, "is_current": start == this_week, "cx": _num(cx),
            "planned_x": _num(cx - 22), "planned_y": _num(y_of(plan_total)),
            "planned_h": _num(_PLOT_B - y_of(plan_total)),
            "done_x": _num(cx - 14),
            "test_y": _num(y_of(v["done_t"])), "test_h": _num(test_h),
            "essay_y": _num(y_of(done_total)), "essay_h": _num(essay_h),
            "test_text_y": _num(_PLOT_B - test_h / 2 + 4), "essay_text_y": _num(y_of(done_total) + essay_h / 2 + 4),
            "show_test_text": test_h >= 16, "show_essay_text": essay_h >= 16,
            "tests": _fa(v["done_t"]), "essays": _fa(v["done_e"]),
            "total": _fa(done_total), "has_done": done_total > 0,
            "value_y": _num(min(y_of(done_total), y_of(plan_total)) - 6),
            "title": (f"هفتهٔ {label}: {_fa(v['done_t'])} تست و {_fa(v['done_e'])} تشریحی انجام‌شده "
                      f"(برنامه: {_fa(v['plan_t'])} تست و {_fa(v['plan_e'])} تشریحی)"),
        })

    ticks = [{"y": _num(y_of(n)), "label": _fa(n)} for n in range(0, top + 1, step)]
    return {
        "columns": columns, "ticks": ticks, "weeks": weeks, "weeks_label": _fa(weeks),
        "total_tests": _fa(sum(v["done_t"] for v in totals.values())),
        "total_essays": _fa(sum(v["done_e"] for v in totals.values())),
        "width": _W, "height": _H, "plot_l": _PLOT_L, "plot_r": _PLOT_R,
        "axis_x": _num(_PLOT_R + 8), "label_y": _PLOT_B + 22, "current_y": _PLOT_B + 40,
    }


DAY_NAMES = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه"]


def daily_chart(items, today: _dt.date) -> dict:
    """Study hours per weekday (Saturday → Friday) of the current week: planned vs done."""
    start = week_start(today)
    days = [start + _dt.timedelta(days=i) for i in range(7)]
    totals = {d: [0, 0] for d in days}
    for item in items:
        b = totals.get(item.plan_date)
        if b is not None:
            b[0] += item.duration_minutes
            b[1] += done_minutes(item)
    top = max(60, max(max(v) for v in totals.values()))
    best = max(totals.values(), key=lambda v: v[1])[1]
    cols = []
    for i, d in enumerate(days):
        planned, done = totals[d]
        _, jm, jd = gregorian_to_jalali(d.year, d.month, d.day)
        cols.append({
            "name": DAY_NAMES[i], "date": f"{_fa(jm)}/{_fa(jd)}",
            "planned_pct": round(100 * planned / top), "done_pct": round(100 * done / top),
            "planned_cls": f"h{round(100 * planned / top / 5) * 5}", "done_cls": f"h{round(100 * done / top / 5) * 5}",
            "done_label": _hours_label(done) if done else "۰", "planned_label": _hours_label(planned),
            "is_today": d == today, "is_best": best > 0 and done == best, "delay": f"d{i}",
            "title": f"{DAY_NAMES[i]}: {minutes_label(done)} از {minutes_label(planned)} برنامه",
        })
    total_done = sum(v[1] for v in totals.values())
    return {"columns": cols, "total_label": minutes_label(total_done),
            "best_day": next((c["name"] for c in cols if c["is_best"]), "")}


def plan_progress(items, today: _dt.date) -> dict:
    """Overall / so-far / today / this-week progress for one student's items."""
    items = list(items)
    start = week_start(today)
    end = start + _dt.timedelta(days=6)
    return {
        "overall": _block(items),
        "so_far": _block([i for i in items if i.plan_date <= today]),
        "today": _block([i for i in items if i.plan_date == today]),
        "week": _block([i for i in items if start <= i.plan_date <= end]),
        "has_items": bool(items),
        "weekly": weekly_chart(items, today),
        "questions": weekly_questions_chart(items, today),
        "daily": daily_chart(items, today),
    }
