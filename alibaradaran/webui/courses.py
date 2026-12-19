"""دوره‌های آموزشی ویدیویی: ویدیوهای کوتاه، آزمون پایان هر جلسه برای باز شدن جلسهٔ بعد، امتیاز و جدول رتبه."""
from __future__ import annotations

import json
import re
import uuid
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.http import Http404, HttpRequest, HttpResponse, JsonResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from platform_core.audit import audit, security_event
from platform_core.models import Course, CourseProgress, CourseVideo, StudentProfile, User
from platform_core.permissions import course_manage_for, student_scope_for

from . import course_rules as rules
from .seminar_views import _save_poster

VIDEO_MAX_BYTES = 500 * 1024 * 1024
VIDEO_TYPES = {".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime", ".mkv": "video/x-matroska",
               ".avi": "video/x-msvideo", ".m4v": "video/x-m4v", ".3gp": "video/3gpp", ".ogv": "video/ogg"}
MIN_WATCH_RATIO = 0.8


# ───────────────────────── کمکی‌ها ─────────────────────────
def _dir(*parts: str) -> Path:
    path = Path(settings.MEDIA_ROOT).joinpath("courses", *parts)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _unlink(folder: str, name: str):
    if name:
        try:
            (_dir(folder) / Path(name).name).unlink()
        except OSError:
            pass


def _require_manage(request: HttpRequest):
    if not course_manage_for(request.user):
        security_event(request, "ROLE_ACCESS_DENIED")
        raise PermissionDenied("Access denied")


def _require_student(request: HttpRequest):
    if request.user.role != User.Role.STUDENT or request.user.is_disabled:
        security_event(request, "ROLE_ACCESS_DENIED")
        raise PermissionDenied("Access denied")


def _manage_scope(user: User):
    qs = Course.objects.select_related("created_by")
    if user.role == User.Role.TECH_ADMIN:
        return qs
    if user.role == User.Role.SUPERVISOR_MANAGER:
        return qs.filter(Q(organization=user.organization) | Q(created_by=user))
    return qs.filter(created_by=user)


def _student_scope(user: User):
    return Course.objects.filter(is_published=True).filter(Q(organization=user.organization) | Q(organization__isnull=True))


def _renumber(course: Course):
    for i, v in enumerate(course.videos.order_by("position", "id"), 1):
        if v.position != i:
            CourseVideo.objects.filter(pk=v.pk).update(position=i)


def _to_int(raw, default=0, lo=0, hi=10**6) -> int:
    try:
        return max(lo, min(hi, int(re.sub(r"\D", "", str(raw).translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))) or default)))
    except ValueError:
        return default


def _save_video(upload) -> str:
    """فقط حجم محدود می‌شود؛ فرمت و مدت ویدیو محدودیتی ندارد."""
    if upload.size > VIDEO_MAX_BYTES:
        raise ValueError("حجم ویدیو نباید بیشتر از ۵۰۰ مگابایت باشد.")
    ext = re.sub(r"[^a-z0-9]", "", Path(upload.name or "").suffix.lower())[:6]
    ext = f".{ext}" if ext else ".mp4"
    name = f"{uuid.uuid4().hex}{ext}"
    try:
        with open(_dir("videos") / name, "wb") as fh:
            for chunk in upload.chunks():
                fh.write(chunk)
    except OSError:
        _unlink("videos", name)
        raise ValueError("ذخیره فایل ویدیو روی سرور ناموفق بود (فضای دیسک یا دسترسی پوشه را بررسی کنید).")
    return name


def _mp4_duration(path: Path) -> int:
    """مدت MP4 به ثانیه از اتم mvhd (بدون ابزار خارجی)؛ ۰ یعنی نامشخص."""
    try:
        size = path.stat().st_size
        with open(path, "rb") as f:
            pos = 0
            while pos + 8 <= size:
                f.seek(pos)
                hdr = f.read(8)
                sz, typ, hl = int.from_bytes(hdr[:4], "big"), hdr[4:8], 8
                if sz == 1:
                    sz, hl = int.from_bytes(f.read(8), "big"), 16
                elif sz == 0:
                    sz = size - pos
                if sz < hl:
                    return 0
                if typ == b"moov":
                    p, end = pos + hl, pos + sz
                    while p + 8 <= end:
                        f.seek(p)
                        h = f.read(8)
                        s2 = int.from_bytes(h[:4], "big")
                        if s2 < 8:
                            break
                        if h[4:8] == b"mvhd":
                            b = f.read(32)
                            if b[0] == 1:
                                ts, dur = int.from_bytes(b[20:24], "big"), int.from_bytes(b[24:32], "big")
                            else:
                                ts, dur = int.from_bytes(b[12:16], "big"), int.from_bytes(b[16:20], "big")
                            return int(dur / ts) if ts else 0
                        p += s2
                    return 0
                pos += sz
    except (OSError, IndexError):
        pass
    return 0


def _range_response(request: HttpRequest, path: Path, content_type: str) -> HttpResponse:
    size = path.stat().st_size
    start, end, status = 0, size - 1, 200
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", request.headers.get("Range", "").strip())
    if m and (m.group(1) or m.group(2)):
        if m.group(1):
            start = int(m.group(1))
            end = int(m.group(2)) if m.group(2) else size - 1
        else:
            start = max(size - int(m.group(2)), 0)
        end = min(end, size - 1)
        if start > end or start >= size:
            resp = HttpResponse(status=416)
            resp["Content-Range"] = f"bytes */{size}"
            return resp
        status = 206
    length = end - start + 1

    def gen():
        with open(path, "rb") as fh:
            fh.seek(start)
            left = length
            while left > 0:
                data = fh.read(min(65536, left))
                if not data:
                    break
                left -= len(data)
                yield data

    resp = StreamingHttpResponse(gen(), status=status, content_type=content_type)
    resp["Accept-Ranges"] = "bytes"
    resp["Content-Length"] = str(length)
    resp["X-Content-Type-Options"] = "nosniff"
    resp["Cache-Control"] = "private, max-age=3600"
    if status == 206:
        resp["Content-Range"] = f"bytes {start}-{end}/{size}"
    return resp


# ───────────────────────── دانش‌آموز ─────────────────────────
def _totals(user: User) -> dict:
    total = CourseProgress.objects.filter(student=user).aggregate(s=Sum("points"))["s"] or 0
    info = rules.level_for(total)
    info["total"] = total
    return info


def _leaderboard(user: User) -> tuple[list[dict], int | None]:
    base = User.objects.filter(role=User.Role.STUDENT, organization=user.organization, is_disabled=False)
    rows = list(base.annotate(total=Sum("course_progress__points")).filter(total__gt=0).order_by("-total", "name")[:10])
    board = [{"rank": i, "name": r.name or r.email, "total": r.total, "me": r.pk == user.pk} for i, r in enumerate(rows, 1)]
    mine = CourseProgress.objects.filter(student=user).aggregate(s=Sum("points"))["s"] or 0
    rank = None
    if mine:
        rank = base.annotate(total=Sum("course_progress__points")).filter(total__gt=mine).count() + 1
    return board, rank


def _states(course: Course, user: User) -> list[dict]:
    """وضعیت هر ویدیو: done / open / locked + ستاره و امتیاز (جلسهٔ بعد فقط با قبولی در آزمون قبلی باز می‌شود)."""
    videos = list(course.videos.all())
    prog = {p.video_id: p for p in CourseProgress.objects.filter(student=user, video__course=course)}
    out, prev_done = [], True
    for i, v in enumerate(videos):
        p = prog.get(v.pk)
        done = bool(p and p.passed_at)
        state = "done" if done else ("open" if prev_done else "locked")
        out.append({"video": v, "progress": p, "state": state, "idx": i + 1, "side": "a" if i % 2 == 0 else "b",
                    "stars": rules.stars_for(p.best_score) if done else 0,
                    "n_questions": len(v.questions or [])})
        prev_done = done
    return out


@login_required
def courses_home(request: HttpRequest):
    _require_student(request)
    cards = []
    courses = list(_student_scope(request.user).annotate(n_videos=Count("videos")))
    # شمارش جلسات قبول‌شده برای همهٔ دوره‌ها با یک کوئری (به‌جای یک کوئری برای هر دوره)
    passed_by_course = dict(
        CourseProgress.objects.filter(student=request.user, video__course__in=[c.pk for c in courses], passed_at__isnull=False)
        .order_by().values_list("video__course_id").annotate(n=Count("pk"))
    )
    for c in courses:
        total = c.n_videos
        passed = passed_by_course.get(c.pk, 0)
        cards.append({"course": c, "total": total, "passed": passed, "pct": int(passed * 100 / total) if total else 0})
    board, rank = _leaderboard(request.user)
    return render(request, "webui/courses.html", {"cards": cards, "me": _totals(request.user), "board": board, "rank": rank})


@login_required
def course_detail(request: HttpRequest, course_id: int):
    _require_student(request)
    course = get_object_or_404(_student_scope(request.user), pk=course_id)
    steps = _states(course, request.user)
    done = sum(1 for s in steps if s["state"] == "done")
    return render(request, "webui/course_detail.html", {
        "course": course, "steps": steps, "done": done, "total": len(steps),
        "pct": int(done * 100 / len(steps)) if steps else 0, "me": _totals(request.user),
    })


def _accessible_video(request: HttpRequest, video_id: int):
    """ویدیو + ردیف پیشرفت؛ اگر جلسهٔ قبل قبول نشده باشد دسترسی ندارد."""
    video = get_object_or_404(CourseVideo.objects.select_related("course"), pk=video_id)
    get_object_or_404(_student_scope(request.user), pk=video.course_id)
    steps = _states(video.course, request.user)
    step = next(s for s in steps if s["video"].pk == video.pk)
    if step["state"] == "locked":
        return video, None, steps
    prog = step["progress"]
    if prog is None:
        prev = next((s for s in reversed(steps) if s["idx"] < step["idx"]), None)
        unlocked = prev["progress"].passed_at if prev and prev["progress"] else None
        prog, _ = CourseProgress.objects.get_or_create(student=request.user, video=video, defaults={"unlocked_at": unlocked or timezone.now()})
    return video, prog, steps


@login_required
def course_video(request: HttpRequest, video_id: int):
    _require_student(request)
    video, prog, steps = _accessible_video(request, video_id)
    if prog is None:
        messages.error(request, "برای باز شدن این جلسه، ابتدا آزمون جلسهٔ قبل را با موفقیت بگذرانید.")
        return redirect(f"/courses/{video.course_id}")
    cur = next(x["idx"] for x in steps if x["video"].pk == video.pk)
    nxt = steps[cur]["video"] if cur < len(steps) else None
    return render(request, "webui/course_video.html", {
        "video": video, "course": video.course, "prog": prog, "next_video": nxt, "has_quiz": bool(video.questions),
        "has_file": bool(video.video_file),
    })


@login_required
def course_video_stream(request: HttpRequest, video_id: int):
    video = get_object_or_404(CourseVideo.objects.select_related("course"), pk=video_id)
    if course_manage_for(request.user):
        if not _manage_scope(request.user).filter(pk=video.course_id).exists():
            raise Http404()
    else:
        _require_student(request)
        _v, prog, _s = _accessible_video(request, video_id)
        if prog is None:
            raise PermissionDenied("Locked")
    path = _dir("videos") / Path(video.video_file or "x").name
    if not video.video_file or not path.is_file():
        raise Http404()
    return _range_response(request, path, VIDEO_TYPES.get(path.suffix.lower(), "video/mp4"))


@require_POST
@login_required
def course_video_watched(request: HttpRequest, video_id: int):
    _require_student(request)
    video, prog, _steps = _accessible_video(request, video_id)
    if prog is None:
        raise PermissionDenied("Locked")
    played = _to_int(request.POST.get("played"), 0)
    if video.duration_seconds and played < video.duration_seconds * MIN_WATCH_RATIO:
        return JsonResponse({"ok": False, "error": "برای شروع آزمون، ویدیو را تا انتها ببینید."}, status=400)
    if prog.watched_at is None:
        prog.watched_at = timezone.now()
        prog.save(update_fields=["watched_at", "updated_at"])
    if not video.questions and prog.passed_at is None:
        _finalize_pass(prog, video, 100)
        return JsonResponse({"ok": True, "passed": True})
    return JsonResponse({"ok": True, "passed": bool(prog.passed_at)})


def _finalize_pass(prog: CourseProgress, video: CourseVideo, score: int):
    """ثبت قبولی بار اول: امتیاز پایه + جایزهٔ بار اول/سرعت + جایزهٔ اتمام دوره."""
    now = timezone.now()
    prog.passed_at = now
    prog.best_score = max(prog.best_score, score)
    hours = (now - prog.unlocked_at).total_seconds() / 3600
    bonus = rules.bonus_points(video.points, max(prog.attempts, 1), hours)
    course_vids = video.course.videos.exclude(pk=video.pk)
    finished = CourseProgress.objects.filter(student=prog.student, video__in=course_vids, passed_at__isnull=False).count() == course_vids.count()
    if finished:
        bonus += rules.COMPLETION_BONUS
    prog.bonus_points = bonus
    prog.points = rules.base_points(video.points, prog.best_score) + bonus
    prog.save()


@login_required
def course_quiz(request: HttpRequest, video_id: int):
    _require_student(request)
    video, prog, steps = _accessible_video(request, video_id)
    if prog is None:
        return redirect(f"/courses/{video.course_id}")
    if prog.watched_at is None and video.questions:
        messages.error(request, "ابتدا ویدیو را ببینید؛ سپس آزمون باز می‌شود.")
        return redirect(f"/courses/video/{video.pk}")
    if not video.questions:
        return redirect(f"/courses/video/{video.pk}")
    ctx = {"video": video, "course": video.course, "questions": [{"i": i, "text": q["text"], "options": list(enumerate(q["options"]))} for i, q in enumerate(video.questions)],
           "result": None, "prog": prog}
    if request.method == "POST":
        answers = {str(i): request.POST.get(f"q{i}") for i in range(len(video.questions))}
        score, wrong = rules.grade(video.questions, answers)
        passed = score >= video.pass_percent
        with transaction.atomic():
            prog = CourseProgress.objects.select_for_update().get(pk=prog.pk)
            prog.attempts += 1
            prog.last_score = score
            first_pass = passed and prog.passed_at is None
            if first_pass:
                _finalize_pass(prog, video, score)
            else:
                if score > prog.best_score:
                    prog.best_score = score
                    if prog.passed_at:
                        prog.points = rules.base_points(video.points, prog.best_score) + prog.bonus_points
                prog.save()
        nxt = next((s["video"] for s in _states(video.course, request.user) if s["state"] == "open"), None)
        ctx.update({
            "prog": prog, "wrong": set(wrong), "first_pass": first_pass,
            "result": {"score": score, "passed": passed, "need": video.pass_percent, "wrong": wrong,
                       "stars": rules.stars_for(score) if passed else 0, "gained": prog.points if first_pass else 0,
                       "explanations": [{"n": i + 1, "text": video.questions[i]["text"], "answer": video.questions[i]["options"][video.questions[i]["correct"]], "why": video.questions[i].get("explanation", "")} for i in wrong] if passed else [],
                       "next": nxt if passed else None},
        })
        ctx["questions"] = [dict(q, wrong=q["i"] in ctx["wrong"]) for q in ctx["questions"]]
    return render(request, "webui/course_quiz.html", ctx)


@login_required
def course_cover(request: HttpRequest, course_id: int):
    course = get_object_or_404(Course, pk=course_id)
    if course_manage_for(request.user):
        if not _manage_scope(request.user).filter(pk=course.pk).exists():
            raise Http404()
    elif not _student_scope(request.user).filter(pk=course.pk).exists():
        raise Http404()
    path = _dir("covers") / Path(course.cover or "x").name
    if not course.cover or not path.is_file():
        raise Http404()
    return _range_response(request, path, "image/jpeg")


# ───────────────────────── مدیریت (مدیر فنی / مشاور / ناظر) ─────────────────────────
@login_required
def courses_manage(request: HttpRequest):
    _require_manage(request)
    courses = list(_manage_scope(request.user).annotate(n_videos=Count("videos", distinct=True), n_students=Count("videos__progress__student", distinct=True)))
    return render(request, "webui/course_manage.html", {"courses": courses, "is_admin": request.user.role == User.Role.TECH_ADMIN})


@login_required
def course_edit(request: HttpRequest, course_id: int | None = None):
    _require_manage(request)
    course = get_object_or_404(_manage_scope(request.user), pk=course_id) if course_id else None
    errors, form = {}, {"title": course.title if course else "", "description": course.description if course else "", "is_published": course.is_published if course else False}
    if request.method == "POST":
        form = {"title": request.POST.get("title", "").strip()[:200], "description": request.POST.get("description", "").strip()[:1500],
                "is_published": request.POST.get("is_published") == "on"}
        if not form["title"]:
            errors["title"] = "عنوان دوره الزامی است."
        new_cover = ""
        upload = request.FILES.get("cover")
        if upload and not errors:
            try:
                new_cover = _save_poster(upload, _dir("covers"), "تصویر دوره")
            except ValueError as exc:
                errors["cover"] = str(exc)
        if not errors:
            if course is None:
                course = Course.objects.create(created_by=request.user, organization=request.user.organization, cover=new_cover, **form)
                audit(request, "course.created", "Course", course)
                messages.success(request, "دوره ساخته شد. حالا ویدیوها را اضافه کنید.")
                return redirect(f"/courses/manage/{course.pk}/edit")
            if new_cover:
                _unlink("covers", course.cover)
                course.cover = new_cover
            for k, val in form.items():
                setattr(course, k, val)
            course.save()
            audit(request, "course.updated", "Course", course)
            messages.success(request, "دوره ذخیره شد.")
            return redirect(f"/courses/manage/{course.pk}/edit")
        _unlink("covers", new_cover)
        messages.error(request, "لطفاً خطاهای فرم را اصلاح کنید.")
    videos = list(course.videos.all()) if course else []
    return render(request, "webui/course_form.html", {"course": course, "form": form, "errors": errors, "videos": videos})


@require_POST
@login_required
def course_toggle(request: HttpRequest, course_id: int):
    _require_manage(request)
    course = get_object_or_404(_manage_scope(request.user), pk=course_id)
    course.is_published = not course.is_published
    course.save(update_fields=["is_published", "updated_at"])
    audit(request, "course.toggled", "Course", course, metadata={"published": course.is_published})
    return redirect("courses_manage")


@require_POST
@login_required
def course_delete(request: HttpRequest, course_id: int):
    _require_manage(request)
    course = get_object_or_404(_manage_scope(request.user), pk=course_id)
    for v in course.videos.all():
        _unlink("videos", v.video_file)
    _unlink("covers", course.cover)
    audit(request, "course.deleted", "Course", course)
    course.delete()
    messages.success(request, "دوره حذف شد.")
    return redirect("courses_manage")


@login_required
def video_edit(request: HttpRequest, course_id: int | None = None, video_id: int | None = None):
    _require_manage(request)
    video = None
    if video_id:
        video = get_object_or_404(CourseVideo.objects.select_related("course"), pk=video_id)
        course = get_object_or_404(_manage_scope(request.user), pk=video.course_id)
    else:
        course = get_object_or_404(_manage_scope(request.user), pk=course_id)
    errors = {}
    form = {"title": video.title if video else "", "description": video.description if video else "",
            "points": video.points if video else 100, "pass_percent": video.pass_percent if video else 70,
            "duration_seconds": video.duration_seconds if video else 0}
    questions = list(video.questions) if video else []
    if request.method == "POST":
        form = {"title": request.POST.get("title", "").strip()[:200], "description": request.POST.get("description", "").strip()[:1000],
                "points": _to_int(request.POST.get("points"), 100, 0, 1000), "pass_percent": _to_int(request.POST.get("pass_percent"), 70, 1, 100),
                "duration_seconds": _to_int(request.POST.get("duration_seconds"), 0, 0, 36000)}
        if not form["title"]:
            errors["title"] = "عنوان جلسه الزامی است."
        try:
            raw_q = json.loads(request.POST.get("questions_json") or "[]")
        except ValueError:
            raw_q = None
        questions, qerr = rules.clean_questions(raw_q)
        if qerr:
            errors["questions"] = qerr
            questions = raw_q if isinstance(raw_q, list) else []
        upload, new_file = request.FILES.get("video"), ""
        if video is None and not upload:
            errors["video"] = "فایل ویدیو را انتخاب کنید."
        if upload and not errors:
            try:
                new_file = _save_video(upload)
                detected = _mp4_duration(_dir("videos") / new_file) if new_file.endswith(".mp4") else 0
                if detected:
                    form["duration_seconds"] = detected
            except ValueError as exc:
                errors["video"] = str(exc)
        if not errors:
            if video is None:
                video = CourseVideo.objects.create(course=course, position=course.videos.count() + 1, video_file=new_file, questions=questions, **form)
                audit(request, "course.video_created", "Course", course, metadata={"video": video.pk})
            else:
                if new_file:
                    _unlink("videos", video.video_file)
                    video.video_file = new_file
                for k, val in form.items():
                    setattr(video, k, val)
                video.questions = questions
                video.save()
                audit(request, "course.video_updated", "Course", course, metadata={"video": video.pk})
            messages.success(request, "جلسه ذخیره شد.")
            if request.headers.get("x-requested-with") == "XMLHttpRequest":
                return JsonResponse({"ok": True, "redirect": f"/courses/manage/{course.pk}/edit"})
            return redirect(f"/courses/manage/{course.pk}/edit")
        _unlink("videos", new_file)
        messages.error(request, "لطفاً خطاهای فرم را اصلاح کنید.")
    return render(request, "webui/course_video_form.html", {
        "course": course, "video": video, "form": form, "errors": errors, "video_max_bytes": VIDEO_MAX_BYTES,
        "questions_json": json.dumps(questions, ensure_ascii=False).replace("<", "\\u003c"),
    })


@require_POST
@login_required
def video_delete(request: HttpRequest, video_id: int):
    _require_manage(request)
    video = get_object_or_404(CourseVideo, pk=video_id)
    course = get_object_or_404(_manage_scope(request.user), pk=video.course_id)
    _unlink("videos", video.video_file)
    audit(request, "course.video_deleted", "Course", course, metadata={"video": video.pk})
    video.delete()
    _renumber(course)
    messages.success(request, "جلسه حذف شد.")
    return redirect(f"/courses/manage/{course.pk}/edit")


@require_POST
@login_required
def video_move(request: HttpRequest, video_id: int):
    _require_manage(request)
    video = get_object_or_404(CourseVideo, pk=video_id)
    course = get_object_or_404(_manage_scope(request.user), pk=video.course_id)
    _renumber(course)
    ordered = list(course.videos.order_by("position", "id"))
    i = next(n for n, v in enumerate(ordered) if v.pk == video.pk)
    j = i - 1 if request.POST.get("dir") == "up" else i + 1
    if 0 <= j < len(ordered):
        ordered[i], ordered[j] = ordered[j], ordered[i]
        for n, v in enumerate(ordered, 1):
            CourseVideo.objects.filter(pk=v.pk).update(position=n)
    return redirect(f"/courses/manage/{course.pk}/edit")


@login_required
def course_stats(request: HttpRequest, course_id: int):
    _require_manage(request)
    course = get_object_or_404(_manage_scope(request.user), pk=course_id)
    if request.user.role in (User.Role.TECH_ADMIN, User.Role.SUPERVISOR_MANAGER):
        profiles = StudentProfile.objects.filter(organization=request.user.organization)
    else:
        profiles = student_scope_for(request.user)
    users = {p.user_id: p.user for p in profiles.select_related("user")}
    videos = list(course.videos.all())
    rows = {}
    for p in CourseProgress.objects.filter(video__course=course, student_id__in=users):
        r = rows.setdefault(p.student_id, {"user": users[p.student_id], "passed": 0, "points": 0, "attempts": 0, "last": None})
        r["passed"] += 1 if p.passed_at else 0
        r["points"] += p.points
        r["attempts"] += p.attempts
        r["last"] = max(filter(None, [r["last"], p.updated_at]))
    table = sorted(rows.values(), key=lambda r: (-r["points"], r["user"].name))
    return render(request, "webui/course_stats.html", {"course": course, "rows": table, "total_videos": len(videos)})
