"""Real, testable performance numbers for the «همراه» features.

Everything here is computed from stored rows (StudyPlanItem, ConsultationSession,
User.last_seen). Nothing is mocked and nothing is stored: the rules below are
plain constants so they can be reviewed and tuned in one place (and overridden
from settings, e.g. ``HAMRAH_THRESHOLDS = {"good_pct": 75}``).
"""
from __future__ import annotations

import datetime as _dt

from django.conf import settings
from django.utils import timezone

_DEFAULTS = {
    "good_pct": 70,            # student execution % at/above -> «خوب»
    "attention_pct": 40,       # at/above -> «نیازمند توجه», below -> «ضعیف»
    "window_days": 30,         # look-back window for execution %
    "no_activity_days": 3,     # planned items but nothing ticked for this long -> follow-up
    "min_plan_days": 3,        # fewer planned days in the next 7 -> «برنامه ناقص»
    "report_grace_hours": 24,  # a session report is late after this many hours
    "excellent_score": 80,     # counselor score at/above -> «عالی»
    "good_score": 60,          # at/above -> «خوب», below -> «نیازمند توجه»
    "low_timely_pct": 70,      # alert: on-time plan registration below this
    "inactive_days": 7,        # alert: counselor not seen for this many days
}


def thresholds() -> dict:
    merged = dict(_DEFAULTS)
    merged.update(getattr(settings, "HAMRAH_THRESHOLDS", {}) or {})
    return merged


_FA = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def fa(value) -> str:
    return str(value).translate(_FA)


def pct(part: int, whole: int):
    """Whole-number percent, or ``None`` when there is nothing to measure."""
    if not whole:
        return None
    return min(100, round(100 * part / whole))


def pct_label(value) -> str:
    return "—" if value is None else fa(value) + "٪"


# ---------------------------------------------------------------- students
STATUS_GOOD, STATUS_ATTENTION, STATUS_WEAK, STATUS_EMPTY = "good", "attention", "weak", "empty"
STATUS_LABELS = {
    STATUS_GOOD: "خوب",
    STATUS_ATTENTION: "نیازمند توجه",
    STATUS_WEAK: "ضعیف",
    STATUS_EMPTY: "برنامه ثبت نشده",
}


def student_status(execution_pct):
    t = thresholds()
    if execution_pct is None:
        return STATUS_EMPTY
    if execution_pct >= t["good_pct"]:
        return STATUS_GOOD
    if execution_pct >= t["attention_pct"]:
        return STATUS_ATTENTION
    return STATUS_WEAK


def student_row(student, items, sessions, today: _dt.date, now=None) -> dict:
    """One row of the counselor's student table.

    ``items``: that student's StudyPlanItem list; ``sessions``: their
    ConsultationSession list. Execution % = ticked / planned over the last
    ``window_days`` days up to today (future items do not count against them).
    """
    t = thresholds()
    now = now or timezone.now()
    start = today - _dt.timedelta(days=t["window_days"] - 1)
    window = [i for i in items if start <= i.plan_date <= today]
    done = sum(1 for i in window if i.is_done)
    execution = pct(done, len(window))
    done_times = [i.done_at for i in items if i.is_done and i.done_at]
    last_activity = max(done_times) if done_times else None

    recent_from = today - _dt.timedelta(days=t["no_activity_days"] - 1)
    recent = [i for i in items if recent_from <= i.plan_date <= today]
    no_recent_activity = bool(recent) and not any(i.is_done for i in recent)

    ahead = {i.plan_date for i in items if today <= i.plan_date <= today + _dt.timedelta(days=6)}
    incomplete_plan = len(ahead) < t["min_plan_days"]

    upcoming = sorted((s for s in sessions if s.status == "SCHEDULED" and s.scheduled_at >= now), key=lambda s: s.scheduled_at)
    return {
        "student": student,
        "execution": execution,
        "execution_label": pct_label(execution),
        "planned": len(window),
        "done": done,
        "status": student_status(execution),
        "status_label": STATUS_LABELS[student_status(execution)],
        "last_activity": last_activity,
        "no_recent_activity": no_recent_activity,
        "incomplete_plan": incomplete_plan,
        "next_session": upcoming[0] if upcoming else None,
    }


def needs_report(session, now=None, grace_hours=0) -> bool:
    """A session that already took place (or should have) with no report yet."""
    now = now or timezone.now()
    if session.status == "CANCELLED" or session.reported_at is not None:
        return False
    return session.scheduled_at + _dt.timedelta(hours=grace_hours) <= now


def counselor_followups(rows, sessions, today: _dt.date, now=None) -> dict:
    """The «وظایف و یادآورها» boxes, derived from real data."""
    now = now or timezone.now()
    local_now = timezone.localtime(now)
    todays = [s for s in sessions if s.status == "SCHEDULED" and timezone.localtime(s.scheduled_at).date() == local_now.date()]
    todays.sort(key=lambda s: s.scheduled_at)
    pending_reports = sorted((s for s in sessions if needs_report(s, now)), key=lambda s: s.scheduled_at)
    return {
        "no_activity": [r for r in rows if r["no_recent_activity"]],
        "incomplete_plans": [r for r in rows if r["incomplete_plan"]],
        "today_sessions": todays,
        "pending_reports": pending_reports,
    }


# -------------------------------------------------------------- counselors
SCORE_EXCELLENT, SCORE_GOOD, SCORE_ATTENTION, SCORE_NONE = "excellent", "good", "attention", "none"
SCORE_LABELS = {
    SCORE_EXCELLENT: "عالی",
    SCORE_GOOD: "خوب",
    SCORE_ATTENTION: "نیازمند توجه",
    SCORE_NONE: "بدون داده",
}


def counselor_metrics(counselor, students, items, sessions, today: _dt.date, days: int, now=None, plan_off=False) -> dict:
    """Measurable indicators for one counselor over the last ``days`` days.

    * timely_plan  – share of plan items (dated inside the window) that were
      created on or before the day they are planned for.
    * report_rate  – share of past, non-cancelled sessions in the window that
      have a saved report.
    * report_timely – share of reported sessions whose report came within the
      grace period.
    * progress     – ticked / planned items of the counselor's students.
    * score        – plain average of the indicators that have data.
    """
    t = thresholds()
    now = now or timezone.now()
    start = today - _dt.timedelta(days=days - 1)
    window_items = [] if plan_off else [i for i in items if start <= i.plan_date <= today]
    timely = sum(1 for i in window_items if timezone.localtime(i.created_at).date() <= i.plan_date)
    done = sum(1 for i in window_items if i.is_done)

    start_dt = timezone.make_aware(_dt.datetime.combine(start, _dt.time.min))
    window_sessions = [s for s in sessions if s.scheduled_at >= start_dt and s.scheduled_at <= now and s.status != "CANCELLED"]
    reported = [s for s in window_sessions if s.reported_at is not None]
    grace = _dt.timedelta(hours=t["report_grace_hours"])
    on_time_reports = sum(1 for s in reported if s.reported_at <= s.scheduled_at + grace)
    late_unreported = [s for s in window_sessions if needs_report(s, now, t["report_grace_hours"])]

    timely_plan = pct(timely, len(window_items))
    report_rate = pct(len(reported), len(window_sessions))
    report_timely = pct(on_time_reports, len(reported))
    progress = pct(done, len(window_items))
    parts = [v for v in (timely_plan, report_rate, progress) if v is not None]
    score = round(sum(parts) / len(parts)) if parts else None
    if score is None:
        level = SCORE_NONE
    elif score >= t["excellent_score"]:
        level = SCORE_EXCELLENT
    elif score >= t["good_score"]:
        level = SCORE_GOOD
    else:
        level = SCORE_ATTENTION

    last_seen = counselor.last_seen
    inactive = last_seen is None or (now - last_seen) > _dt.timedelta(days=t["inactive_days"])
    return {
        "counselor": counselor,
        "student_count": len(students),
        "timely_plan": timely_plan, "timely_plan_label": pct_label(timely_plan),
        "report_rate": report_rate, "report_rate_label": pct_label(report_rate),
        "report_timely": report_timely, "report_timely_label": pct_label(report_timely),
        "progress": progress, "progress_label": pct_label(progress),
        "score": score, "score_label": pct_label(score),
        "level": level, "level_label": SCORE_LABELS[level],
        "session_count": len(window_sessions), "reported_count": len(reported),
        "late_reports": len(late_unreported),
        "items_count": len(window_items),
        "plan_off": plan_off,
        "inactive": inactive,
        "low_timely": timely_plan is not None and timely_plan < t["low_timely_pct"],
        "last_seen": last_seen,
    }


def weekly_trend(items, sessions, today: _dt.date, weeks: int = 8, now=None) -> list[dict]:
    """Per-week (Saturday → Friday) execution % and on-time registration %,
    oldest week first, for the trend table of one counselor."""
    from .study_plan_stats import week_start
    from .templatetags.jalali_tags import gregorian_to_jalali

    this_week = week_start(today)
    rows = []
    for k in range(weeks - 1, -1, -1):
        start = this_week - _dt.timedelta(days=7 * k)
        end = start + _dt.timedelta(days=6)
        week_items = [i for i in items if start <= i.plan_date <= min(end, today)]
        done = sum(1 for i in week_items if i.is_done)
        timely = sum(1 for i in week_items if timezone.localtime(i.created_at).date() <= i.plan_date)
        _, jm, jd = gregorian_to_jalali(start.year, start.month, start.day)
        week_sessions = [s for s in sessions if start <= timezone.localtime(s.scheduled_at).date() <= end and s.status != "CANCELLED"]
        rows.append({
            "label": f"{fa(jm)}/{fa(jd)}",
            "items": len(week_items),
            "progress": pct(done, len(week_items)),
            "progress_label": pct_label(pct(done, len(week_items))),
            "timely": pct(timely, len(week_items)),
            "timely_label": pct_label(pct(timely, len(week_items))),
            "sessions": len(week_sessions),
        })
    return rows
