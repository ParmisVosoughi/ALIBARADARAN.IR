"""Day picker for the student cards: «سه‌شنبه ۵ آبان ۱۴۰۵» + previous / next day.

The page stays a plain GET (``?d=YYYY-MM-DD``); no JavaScript is needed."""
from __future__ import annotations

import datetime as _dt

from .templatetags.jalali_tags import _PERSIAN_MONTHS, _to_persian_digits, gregorian_to_jalali

WEEKDAYS = {0: "دوشنبه", 1: "سه‌شنبه", 2: "چهارشنبه", 3: "پنج‌شنبه", 4: "جمعه", 5: "شنبه", 6: "یکشنبه"}
MAX_DAYS_AWAY = 3650


def parse_day(raw, today: _dt.date) -> _dt.date:
    try:
        day = _dt.date.fromisoformat((raw or "").strip())
    except ValueError:
        return today
    return day if abs((day - today).days) <= MAX_DAYS_AWAY else today


def day_label(day: _dt.date) -> str:
    jy, jm, jd = gregorian_to_jalali(day.year, day.month, day.day)
    return f"{WEEKDAYS[day.weekday()]} {_to_persian_digits(str(jd))} {_PERSIAN_MONTHS[jm - 1]} {_to_persian_digits(str(jy))}"


def day_nav(request, today: _dt.date, fragment: str = "") -> dict:
    day = parse_day(request.GET.get("d"), today)
    tail = f"#{fragment}" if fragment else ""

    def url(target: _dt.date) -> str:
        return (request.path if target == today else f"{request.path}?d={target.isoformat()}") + tail

    return {
        "day": day, "is_today": day == today, "label": day_label(day),
        "prev_url": url(day - _dt.timedelta(days=1)), "next_url": url(day + _dt.timedelta(days=1)),
        "today_url": request.path + tail,
    }
