"""کلاینت وب‌سرویس quiz24.ir (آزمون‌یار) — بانک سوال و برگزاری آزمون.

همهٔ درخواست‌ها POST/JSON هستند و پاسخ همیشه HTTP 200 است؛ موفقیت یعنی
``status == 100``. کلید API فقط از تنظیمات سرور خوانده می‌شود و هرگز به مرورگر
نمی‌رود.
"""
from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request

from django.conf import settings
from django.core.cache import cache

log = logging.getLogger(__name__)

ERRORS_FA = {
    101: "کلید API سرویس آزمون صحیح نیست.",
    102: "عملیات در سرویس آزمون ناموفق بود.",
    103: "پارامترهای ارسالی نامعتبر است.",
    104: "نام کاربری تکراری است.",
    109: "شناسهٔ مدرسه در سرویس آزمون وجود ندارد.",
    110: "این مدرسه در لیست مدارس شما نیست.",
    116: "نام کاربری دانش‌آموز در سرویس آزمون صحیح نیست.",
    117: "اجازهٔ انجام این عملیات را ندارید.",
    118: "حساب دانش‌آموز در سرویس آزمون فعال نیست.",
    119: "کد آزمون صحیح نیست.",
    120: "آزمون غیرفعال است.",
    122: "آزمون حذف شده است.",
    123: "آزمون فاقد سوال است.",
    134: "کارنامه پس از شرکت در آزمون قابل مشاهده است.",
    136: "کارنامه در زمان تعیین‌شده در دسترس خواهد بود.",
    137: "برای این دانش‌آموز کارنامه‌ای صادر نشده است.",
}


class Quiz24Error(Exception):
    def __init__(self, message: str, code: int | None = None):
        super().__init__(message)
        self.message = message
        self.code = code


def is_configured() -> bool:
    return bool(settings.QUIZ24_API_KEY and settings.QUIZ24_SCHOOL_ID)


def _school_id() -> int:
    try:
        return int(settings.QUIZ24_SCHOOL_ID)
    except (TypeError, ValueError):
        raise Quiz24Error("شناسهٔ مدرسه (QUIZ24_SCHOOL_ID) در تنظیمات سرور ثبت نشده است.")


def call(method: str, payload: dict | None = None):
    """Call one quiz24 method; return ``result`` or raise Quiz24Error."""
    if not settings.QUIZ24_API_KEY:
        raise Quiz24Error("کلید API سرویس آزمون (QUIZ24_API_KEY) در تنظیمات سرور ثبت نشده است.")
    req = urllib.request.Request(
        f"{settings.QUIZ24_BASE_URL}/{method}",
        data=json.dumps(payload or {}, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-API-KEY": settings.QUIZ24_API_KEY},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=settings.QUIZ24_TIMEOUT_SECONDS) as resp:  # nosec B310: fixed https base URL
            data = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
        log.warning("quiz24 %s failed: %s", method, exc)
        raise Quiz24Error("اتصال به سرویس آزمون برقرار نشد؛ کمی بعد دوباره تلاش کنید.")
    code = data.get("status")
    if code != 100:
        raise Quiz24Error(ERRORS_FA.get(code) or data.get("message") or "خطای نامشخص سرویس آزمون.", code)
    return data.get("result")


def _cached(key: str, ttl: int, fn):
    value = cache.get(key)
    if value is None:
        value = fn()
        cache.set(key, value, ttl)
    return value


# ------------------------------------------------------------------ catalog
def grades():
    return _cached("q24:grades", 6 * 3600, lambda: call("grades"))


def courses():
    return _cached("q24:courses", 6 * 3600, lambda: call("courses"))


def course_detail(grade_id: int, course_id: int):
    return _cached(
        f"q24:detail:{grade_id}:{course_id}", 3600,
        lambda: call("courseDetail", {
            "userId": _school_id(), "considerUsedQuestion": False, "gradeId": grade_id, "courseId": course_id,
        }),
    )


def question_counts(grade_id: int, course_id: int, chapter_ids="", subject_ids="", object_ids=""):
    payload = {"userId": _school_id(), "courseId": course_id, "gradeId": grade_id, "considerUsedQuestion": False}
    for key, val in (("chapterIds", chapter_ids), ("subjectIds", subject_ids), ("objectIds", object_ids)):
        if val:
            payload[key] = val
    return call("hardLevelQuestionCount", payload)


# ------------------------------------------------------------------ exams
def create_online_exam(*, title, callback, course_id, grade_id, easy, medium, hard, very_hard,
                       exam_minutes, negative, chapter_ids="", subject_ids="", object_ids=""):
    payload = {
        "userId": _school_id(), "title": title, "callback": callback, "courseId": course_id, "gradeId": grade_id,
        "easyCount": easy, "mediumCount": medium, "hardCount": hard, "veryHardCount": very_hard,
        "considerUsedQuestion": False, "examTime": exam_minutes, "hasNegativeScore": bool(negative),
    }
    for key, val in (("chapterIds", chapter_ids), ("subjectIds", subject_ids), ("objectIds", object_ids)):
        if val:
            payload[key] = val
    return str(call("createOnlineExam", payload))


def credit() -> int:
    return int(call("userRunPackageCredit", {"userId": _school_id()}) or 0)


# ------------------------------------------------------------------ students
def ensure_student(username: str, full_name: str):
    """Register the student on quiz24 (idempotent: duplicate username is fine)."""
    import secrets
    parts = (full_name or "").split()
    name = parts[0] if parts else "دانش‌آموز"
    family = " ".join(parts[1:]) or "-"
    try:
        call("registerStudent", {
            "userId": _school_id(), "userName": username, "name": name, "family": family,
            "password": secrets.token_urlsafe(9), "isActive": True,
        })
    except Quiz24Error as exc:
        if exc.code != 104:  # 104 = already registered
            raise


def participation_link(username: str, exam_code: str, callback: str) -> str:
    return str(call("examParticipation", {
        "userId": _school_id(), "userName": username, "examCode": int(exam_code), "callback": callback,
    }))


def result_link(username: str, exam_code: str, callback: str) -> str:
    return str(call("viewExamResult", {
        "userId": _school_id(), "userName": username, "examCode": int(exam_code), "callback": callback,
    }))


def exam_result(username: str, exam_code: str):
    return call("examResult", {"userId": _school_id(), "userName": username, "examCode": int(exam_code)})


def exam_participants(exam_code: str, page: int = 1):
    return call("getExamParticipants", {"examCode": int(exam_code), "page": page}) or []
