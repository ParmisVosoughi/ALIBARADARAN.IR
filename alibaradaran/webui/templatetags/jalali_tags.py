"""تبدیل تاریخ میلادی به شمسی برای نمایش در قالب‌ها.

این ماژول بدون وابستگی به کتابخانه‌ی خارجی، تاریخ‌های میلادی را به شمسی
تبدیل می‌کند تا در سراسر سایت (تخصیص آزمون، ثبت پاسخ، رخدادهای امنیتی و ...)
تاریخ‌ها به‌صورت شمسی نمایش داده شوند.
"""
from __future__ import annotations

import datetime as _dt
import re

from django import template
from django.utils import timezone

register = template.Library()

_PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
_PERSIAN_MONTHS = [
    "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
]


def _to_persian_digits(value: str) -> str:
    return "".join(_PERSIAN_DIGITS[int(ch)] if ch.isdigit() else ch for ch in value)


def gregorian_to_jalali(gy: int, gm: int, gd: int) -> tuple[int, int, int]:
    """Convert a Gregorian (year, month, day) to Jalali (year, month, day).

    Well-known, dependency-free algorithm (accurate for the standard Jalali
    calendar range used by this project).
    """
    g_days_in_month = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    j_days_in_month = [31, 31, 31, 31, 31, 31, 30, 30, 30, 30, 30, 29]

    gy2 = gy - 1600
    gm2 = gm - 1
    gd2 = gd - 1

    g_day_no = 365 * gy2 + (gy2 + 3) // 4 - (gy2 + 99) // 100 + (gy2 + 399) // 400
    for i in range(gm2):
        g_day_no += g_days_in_month[i]
    if gm2 > 1 and ((gy % 4 == 0 and gy % 100 != 0) or (gy % 400 == 0)):
        g_day_no += 1
    g_day_no += gd2

    j_day_no = g_day_no - 79
    j_np = j_day_no // 12053
    j_day_no %= 12053

    jy = 979 + 33 * j_np + 4 * (j_day_no // 1461)
    j_day_no %= 1461

    if j_day_no >= 366:
        jy += (j_day_no - 1) // 365
        j_day_no = (j_day_no - 1) % 365

    for i in range(11):
        if j_day_no < j_days_in_month[i]:
            jm = i + 1
            jd = j_day_no + 1
            break
        j_day_no -= j_days_in_month[i]
    else:
        # Esfand: whatever is left after subtracting the first 11 months.
        jm, jd = 12, j_day_no + 1

    return jy, jm, jd


def jalali_to_gregorian(jy: int, jm: int, jd: int) -> tuple[int, int, int]:
    """Inverse of ``gregorian_to_jalali`` (standard jalaali algorithm)."""
    jy += 1595
    days = -355668 + (365 * jy) + ((jy // 33) * 8) + (((jy % 33) + 3) // 4) + jd
    days += (jm - 1) * 31 if jm < 7 else ((jm - 7) * 30) + 186
    gy = 400 * (days // 146097)
    days %= 146097
    if days > 36524:
        days -= 1
        gy += 100 * (days // 36524)
        days %= 36524
        if days >= 365:
            days += 1
    gy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        gy += (days - 1) // 365
        days = (days - 1) % 365
    gd = days + 1
    leap = (gy % 4 == 0 and gy % 100 != 0) or gy % 400 == 0
    month_days = [0, 31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    gm = 0
    while gm < 13 and gd > month_days[gm]:
        gd -= month_days[gm]
        gm += 1
    return gy, gm, gd


def parse_jalali_date(raw: str):
    """Parse '۱۴۰۵/۰۷/۰۶' (Persian/Arabic/Latin digits, / - or . separators)
    into a ``datetime.date``; returns None when invalid."""
    text = (raw or "").strip()
    text = text.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
    parts = [p for p in re.split(r"[/\-.]", text) if p != ""]
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return None
    jy, jm, jd = (int(p) for p in parts)
    if not (1300 <= jy <= 1700 and 1 <= jm <= 12 and 1 <= jd <= (31 if jm <= 6 else 30 if jm <= 11 else 30)):
        return None
    try:
        gy, gm, gd = jalali_to_gregorian(jy, jm, jd)
        value = _dt.date(gy, gm, gd)
    except ValueError:
        return None
    # reject non-existent days (e.g. 30 Esfand of a non-leap year) via round trip
    return value if gregorian_to_jalali(gy, gm, gd) == (jy, jm, jd) else None


_PERSIAN_WEEKDAYS = ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"]


@register.filter(name="jalali_weekday")
def jalali_weekday(value):
    """Persian weekday name of a date, e.g. شنبه."""
    dt = _coerce_datetime(value)
    return "" if dt is None else _PERSIAN_WEEKDAYS[dt.weekday()]


def _coerce_datetime(value):
    if value in (None, ""):
        return None
    if isinstance(value, _dt.datetime):
        if timezone.is_aware(value):
            value = timezone.localtime(value)
        return value
    if isinstance(value, _dt.date):
        return value
    return None


@register.filter(name="get_item")
def get_item(dictionary, key):
    """Lookup dict[key] in templates."""
    return dictionary.get(key)


@register.filter(name="to_jalali")
def to_jalali(value, arg=None):
    """Render a Gregorian date/datetime as a Persian (Shamsi) date string.

    Usage:
        {{ some_datetime|to_jalali }}        -> ۱۴۰۳/۰۵/۲۸
        {{ some_datetime|to_jalali:"time" }} -> ۱۴۰۳/۰۵/۲۸ - ۱۴:۳۰
    """
    dt = _coerce_datetime(value)
    if dt is None:
        return ""
    jy, jm, jd = gregorian_to_jalali(dt.year, dt.month, dt.day)
    date_str = f"{jy:04d}/{jm:02d}/{jd:02d}"
    if arg == "time" and isinstance(dt, _dt.datetime):
        date_str = f"{date_str} - {dt.hour:02d}:{dt.minute:02d}"
    return _to_persian_digits(date_str)


@register.filter(name="to_jalali_day")
def to_jalali_day(value, arg=None):
    """Weekday + Persian date, e.g. «شنبه ۱۴۰۵/۰۷/۰۶» (add "time" for the clock)."""
    dt = _coerce_datetime(value)
    if dt is None:
        return ""
    return f"{jalali_weekday(dt)} {to_jalali(dt, arg)}"


@register.filter(name="to_jalali_long")
def to_jalali_long(value):
    """Render a Gregorian date/datetime as a long-form Persian date, e.g. ۲۸ مرداد ۱۴۰۳."""
    dt = _coerce_datetime(value)
    if dt is None:
        return ""
    jy, jm, jd = gregorian_to_jalali(dt.year, dt.month, dt.day)
    month_name = _PERSIAN_MONTHS[jm - 1]
    return _to_persian_digits(f"{jd:02d}") + f" {month_name} " + _to_persian_digits(f"{jy:04d}")


@register.filter(name="time_ago")
def time_ago(value):
    """Short Persian relative time: «۵ دقیقه پیش» / «۳ ساعت پیش» / «۲ روز پیش»;
    older than a week falls back to the Jalali date."""
    if not isinstance(value, _dt.datetime):
        return ""
    now = timezone.now() if timezone.is_aware(value) else _dt.datetime.now()
    seconds = int((now - value).total_seconds())
    if seconds < 60:
        return "همین الان"
    if seconds < 3600:
        return _to_persian_digits(f"{seconds // 60} دقیقه پیش")
    if seconds < 86400:
        return _to_persian_digits(f"{seconds // 3600} ساعت پیش")
    if seconds < 7 * 86400:
        return _to_persian_digits(f"{seconds // 86400} روز پیش")
    return to_jalali(value)


@register.filter(name="fa_num")
def fa_num(value):
    """Latin digits -> Persian digits (9+ cap is handled by the caller)."""
    return _to_persian_digits(str(value))


@register.filter(name="toman")
def toman(value):
    """۲۵۰۰۰۰ -> ۲۵۰٬۰۰۰ (جداکنندهٔ هزارگان فارسی)."""
    try:
        n = int(value)
    except (TypeError, ValueError):
        return ""
    return _to_persian_digits(f"{n:,}".replace(",", "٬"))


@register.filter(name="pct5")
def pct5(value):
    """42 -> «p40»: a 5%-step class name (the CSP forbids inline widths)."""
    try:
        n = max(0, min(100, int(value)))
    except (TypeError, ValueError):
        n = 0
    return f"p{5 * round(n / 5)}"
