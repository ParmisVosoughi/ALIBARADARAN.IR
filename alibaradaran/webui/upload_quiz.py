"""«آزمون از روی فایل»: مشاور عکس/PDF سوال‌ها را آپلود می‌کند و تعداد سوال‌ها را می‌گوید (مثلاً ۱۰)،
سپس در مرحلهٔ «بررسی» برای هر سوال فقط گزینهٔ درست را علامت می‌زند و بعد دانش‌آموزان، مدت و بازهٔ برگزاری
را تعیین می‌کند. دانش‌آموز صفحه‌های آپلودشده را می‌بیند و روی پاسخ‌برگ گزینه می‌زند؛ تصحیح خودکار است
(سوال‌ها بدون متن ذخیره می‌شوند؛ فقط شماره، گزینه‌ها و گزینهٔ درست).

نکات:
* نوع فایل با محتوای واقعی (magic bytes + Pillow) بررسی می‌شود، نه فقط پسوند.
* فایل‌ها فقط از طریق ویوهای همین ماژول (با بررسی مالکیت/تخصیص/زمان) سرو می‌شوند.
* آزمون را می‌شود به دانش‌آموزان خودِ مشاور و همچنین دانش‌آموزان مشاوران دیگرِ همان سازمان اختصاص داد
  (``_student_groups``)؛ هیچ‌وقت خارج از سازمان.
* مشاورِ سازندهٔ آزمون می‌تواند بعد از ثبت هم آن را ویرایش کند (``exam_edit``).
"""
from __future__ import annotations

from django.views.decorators.csrf import csrf_exempt
import io
import logging
import re
import shutil
import uuid
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import FileResponse, Http404, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from platform_core.audit import audit, security_event
from platform_core.models import (
    CounselorStudentRelation, StudentProfile, UploadedExam, UploadedExamAssignment, UploadedExamFile,
    UploadedExamQuestion, User,
)

from . import exam_sections, exam_text
from .notifications import notify
from .quiz import FA_DIGITS, MAX_QUESTIONS, _int, _when
from .templatetags.jalali_tags import gregorian_to_jalali, to_jalali_day
from platform_core.downloads import download_response
from platform_core.pdf_reports import PdfUnavailable, build_student_exam_pdf, build_uploaded_exam_pdf
from .views import _require_role

logger = logging.getLogger(__name__)
MAX_FILE_BYTES = 15 * 1024 * 1024
MAX_FILES_PER_KIND = 60
GRACE = timedelta(seconds=120)  # تأخیر شبکه هنگام ارسال پایانی
MIN_MINUTES, MAX_MINUTES = 5, 600
MAX_OPTIONS = 6
MAX_TEXT = 4000
PAGE_RE = re.compile(r"^\d{1,6}-\d{1,3}\.jpg$")


# ------------------------------------------------------------ file handling
def _sniff(data: bytes) -> tuple[str, str] | None:
    """(content_type, ext) از روی محتوای واقعی فایل؛ None اگر مجاز نباشد."""
    if data.startswith(b"%PDF-"):
        return "application/pdf", "pdf"
    kind = None
    if data.startswith(b"\xff\xd8\xff"):
        kind = ("image/jpeg", "jpg")
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        kind = ("image/png", "png")
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        kind = ("image/webp", "webp")
    if kind is None:
        return None
    try:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as im:
            im.verify()
    except Exception:  # noqa: BLE001 - هر خطای Pillow یعنی تصویر سالم نیست
        return None
    return kind


def _exam_dir(exam_id: int) -> Path:
    path = Path(settings.MEDIA_ROOT).joinpath("uploaded_exams", str(exam_id))
    path.mkdir(parents=True, exist_ok=True)
    return path


def _store_files(exam: UploadedExam, kind: str, uploads, errors: list[str], section: int = 0) -> list[tuple[UploadedExamFile, bytes]]:
    existing = exam.files.filter(kind=kind).count()
    saved: list[tuple[UploadedExamFile, bytes]] = []
    for f in uploads:
        if existing + len(saved) >= MAX_FILES_PER_KIND:
            errors.append(f"حداکثر {MAX_FILES_PER_KIND} فایل برای هر بخش مجاز است.")
            break
        if f.size > MAX_FILE_BYTES:
            errors.append(f"«{f.name[:60]}» بزرگ‌تر از ۱۵ مگابایت است.")
            continue
        data = f.read()
        sniffed = _sniff(data)
        if sniffed is None:
            errors.append(f"«{f.name[:60]}» PDF یا عکس معتبر (JPG/PNG/WEBP) نیست.")
            continue
        content_type, ext = sniffed
        name = f"{uuid.uuid4().hex}.{ext}"
        path = _exam_dir(exam.id) / name
        path.write_bytes(data)
        rec = UploadedExamFile.objects.create(
            exam=exam, kind=kind, section=section, position=existing + len(saved), stored_name=name,
            original_name=re.sub(r"[\r\n]", " ", f.name)[:200], content_type=content_type,
        )
        saved.append((rec, b""))  # بایت‌ها نگه داشته نمی‌شوند (کاهش مصرف رم برای آپلودهای حجیم)
        del data
    return saved


def _delete_files(exam: UploadedExam) -> None:
    for f in exam.files.all():
        path = _exam_dir(exam.id) / f.stored_name
        path.unlink(missing_ok=True)
    shutil.rmtree(_exam_dir(exam.id), ignore_errors=True)  # صفحه‌های رندرشده و برش‌ها


def _file_response(exam: UploadedExam, f: UploadedExamFile, download: bool = False) -> HttpResponse:
    path = _exam_dir(exam.id) / Path(f.stored_name).name
    if not path.is_file():
        raise Http404()
    resp = FileResponse(open(path, "rb"), content_type=f.content_type)
    if download:
        from urllib.parse import quote
        resp["Content-Disposition"] = "attachment; filename*=UTF-8''" + quote(f.original_name or f.stored_name)
    else:
        resp["Content-Disposition"] = "inline"
    resp["Cache-Control"] = "private, no-store"
    resp["X-Content-Type-Options"] = "nosniff"
    # صفحهٔ آزمون خودمان فایل را در iframe نشان می‌دهد؛ برای سایت‌های دیگر همچنان ممنوع است.
    resp["X-Frame-Options"] = "SAMEORIGIN"
    resp["Content-Security-Policy"] = "frame-ancestors 'self'"
    return resp


def _page_response(path: Path) -> HttpResponse:
    """صفحهٔ سوال (JPEG سبک). فقط بعد از بررسی دسترسی سرو می‌شود؛ کش خصوصی مرورگر باعث می‌شود
    هر صفحه در طول آزمون فقط یک بار دانلود شود."""
    if not path.is_file():
        raise Http404()
    resp = FileResponse(open(path, "rb"), content_type="image/jpeg")
    resp["Content-Disposition"] = "inline"
    resp["Cache-Control"] = "private, max-age=21600"
    resp["X-Content-Type-Options"] = "nosniff"
    resp["X-Frame-Options"] = "SAMEORIGIN"
    return resp


def _page_no(p: Path) -> int:
    return int(p.stem.split("-")[1])


def _page_groups(exam: UploadedExam) -> list[tuple[UploadedExamFile, list[str]]]:
    """[(فایل سوالات، [نام صفحه‌ها])] به ترتیب فایل‌ها؛ اگر صفحه‌ای رندر نشده بود از فایل اصلی دوباره ساخته می‌شود."""
    pages_dir = _exam_dir(exam.id) / "pages"
    pages_dir.mkdir(exist_ok=True)
    groups: list[tuple[UploadedExamFile, list[str]]] = []
    for rec in exam.files.filter(kind="QUESTIONS"):
        have = sorted(pages_dir.glob(f"{rec.id}-*.jpg"), key=_page_no)
        if not have:
            src = _exam_dir(exam.id) / Path(rec.stored_name).name
            if not src.is_file():
                continue
            try:
                rendered = exam_text.render_pages(src.read_bytes(), rec.content_type)
            except Exception:  # noqa: BLE001 - PDF خراب/نبودن PyMuPDF
                continue
            for i, img in enumerate(rendered, start=1):
                (pages_dir / f"{rec.id}-{i}.jpg").write_bytes(img)
            have = sorted(pages_dir.glob(f"{rec.id}-*.jpg"), key=_page_no)
        groups.append((rec, [p.name for p in have]))
    return groups


def _ensure_pages(exam: UploadedExam) -> list[str]:
    """نام صفحه‌های همهٔ فایل‌های سوالات (به ترتیب درس‌ها و فایل‌ها)."""
    return [n for _, names in _page_groups(exam) for n in names]


def _page_sections(exam: UploadedExam) -> list[dict]:
    """صفحه‌های سوال به‌صورت گروه‌های درس: [{"title": ..., "pages": [...]}] (برای نمایش مرحلهٔ بررسی)."""
    out: list[dict] = []
    for rec, names in _page_groups(exam):
        title = ""
        if exam.sections and 1 <= rec.section <= len(exam.sections):
            title = exam.sections[rec.section - 1].get("name", "")
        if out and out[-1]["section"] == rec.section:
            out[-1]["pages"] += names
        else:
            out.append({"section": rec.section, "title": title, "pages": list(names)})
    return out


# ------------------------------------------------------------ grading
def grade(exam: UploadedExam, answers: dict) -> dict:
    correct = wrong = blank = 0
    valid = 0
    for i, k in enumerate(exam.answer_key or [], start=1):
        if not k:
            continue  # سوال باطل از تصحیح حذف می‌شود
        valid += 1
        v = _int(answers.get(str(i)), 0)
        if not 1 <= v <= exam.choice_count:
            blank += 1
        elif v == k:
            correct += 1
        else:
            wrong += 1
    penalty = wrong / max(exam.choice_count - 1, 1) if exam.negative_score else 0
    score = round((correct - penalty) / valid * 100, 1) if valid else 0.0
    return {"correct_count": correct, "wrong_count": wrong, "blank_count": blank, "score": score}


# ------------------------------------------------------------ counselor UI
def _own(request, exam_id: int) -> UploadedExam:
    _require_role(request, User.Role.COUNSELOR)
    return get_object_or_404(UploadedExam, pk=exam_id, organization=request.user.organization, counselor=request.user)


def _upload_blocks(request: HttpRequest) -> list[dict]:
    """بلوک‌های فرم مرحلهٔ ۱: هر درس = نام + تعداد سوال + فایل‌های سوال + فایل‌های پاسخ (فایل‌ها: questions_i / answers_i).

    فرم قدیمی (یک فایل ``questions`` و ``qcount``) هم همچنان به‌صورت یک درس پذیرفته می‌شود.
    """
    post, files = request.POST, request.FILES
    names, counts = post.getlist("sec_name"), post.getlist("sec_count")
    if not names and not counts:
        return [{"name": "", "count": _int(post.get("qcount")), "raw": post.get("qcount", ""),
                 "q": files.getlist("questions"), "a": files.getlist("answers")}]
    blocks = []
    for i in range(min(max(len(names), len(counts)), exam_sections.MAX_SECTIONS)):
        raw = counts[i] if i < len(counts) else ""
        blocks.append({"name": (names[i] if i < len(names) else "").strip()[:80], "count": _int(raw), "raw": raw,
                       "q": files.getlist(f"questions_{i}"), "a": files.getlist(f"answers_{i}")})
    return blocks


def _upload_sheet(request: HttpRequest, ctx: dict):
    """حالت «پاسخ‌برگ»: برای هر درس عکس/PDF سوال‌ها (و پاسخ‌نامه) + تعداد سوال ← N ردیف خالی برای گزینهٔ درست."""
    choices = min(max(_int(request.POST.get("choices"), 4), 2), MAX_OPTIONS)
    blocks = _upload_blocks(request)
    multi = len(blocks) > 1
    ctx["form"] = {"choices": choices}
    ctx["blocks"] = [{"name": b["name"], "count": b["raw"]} for b in blocks] or ctx.get("blocks")
    errors: list[str] = []
    for i, b in enumerate(blocks, start=1):
        label = f"درس {i}" if not b["name"] else f"درس «{b['name']}»"
        if multi and not b["name"]:
            errors.append(f"نام درس {i} را وارد کنید.")
        if not b["q"]:
            errors.append(f"فایل سوال‌های {label} را انتخاب کنید.")
        if not 1 <= b["count"] <= MAX_QUESTIONS:
            errors.append(f"تعداد سوال‌های {label} را بین ۱ تا {MAX_QUESTIONS} وارد کنید.")
    total = sum(max(b["count"], 0) for b in blocks)
    if not errors and total > MAX_QUESTIONS:
        errors.append(f"جمع سوال‌ها ({total}) از حداکثر {MAX_QUESTIONS} بیشتر است.")
    if errors:
        ctx["errors"] = errors + (["فایل‌ها بعد از خطا نگه داشته نمی‌شوند؛ لطفاً دوباره انتخابشان کنید."] if any(b["q"] or b["a"] for b in blocks) else [])
        return render(request, "webui/upload_exam_upload.html", ctx)
    sections = [{"name": b["name"], "count": b["count"]} for b in blocks] if multi else []
    saved_per_block: list[int] = []
    with transaction.atomic():
        exam = UploadedExam.objects.create(
            organization=request.user.organization, counselor=request.user, choice_count=choices,
            sections=sections, course_name=("، ".join(s["name"] for s in sections) if multi else blocks[0]["name"])[:160],
        )
        for i, b in enumerate(blocks, start=1):
            sec = i if multi else 0
            saved_per_block.append(len(_store_files(exam, "QUESTIONS", b["q"], errors, section=sec)))
            _store_files(exam, "ANSWERS", b["a"], errors, section=sec)
        if all(saved_per_block):
            UploadedExamQuestion.objects.bulk_create([
                UploadedExamQuestion(exam=exam, number=i, text="", options=[str(j) for j in range(1, choices + 1)], correct=0)
                for i in range(1, total + 1)
            ])
    if not all(saved_per_block) or not _ensure_pages(exam):
        _delete_files(exam)
        exam.delete()
        ctx["errors"] = errors or ["صفحه‌های فایل خوانده نشد (فایل خراب است یا PyMuPDF برای PDF نصب نیست)."]
        return render(request, "webui/upload_exam_upload.html", ctx)
    for e in errors:
        messages.warning(request, e)
    audit(request, "UPLOADED_EXAM_FILES", "UploadedExam", exam,
          {"files": sum(saved_per_block), "questions": total, "lessons": len(blocks), "mode": "sheet"})
    return redirect(f"/counselor/quizzes/upload/{exam.id}/review")


@login_required
def exam_upload(request: HttpRequest):
    """مرحلهٔ ۱: آپلود عکس/PDF سوال‌ها (و پاسخ‌نامه) — برای هر درس جدا، با هر تعداد فایل."""
    _require_role(request, User.Role.COUNSELOR)
    ctx = {"errors": [], "active": "quiz_counselor", "form": {"choices": 4}, "blocks": [{"name": "", "count": ""}]}
    if request.method != "POST":
        return render(request, "webui/upload_exam_upload.html", ctx)
    try:
        return _upload_sheet(request, ctx)
    except Exception as exc:  # noqa: BLE001 - به‌جای صفحهٔ ۵۰۰، خطا لاگ می‌شود و پیام قابل‌فهم نشان داده می‌شود
        logger.exception("uploaded exam upload failed (user=%s)", request.user.pk)
        ctx["errors"] = [f"ثبت آزمون انجام نشد؛ دوباره تلاش کنید. (کد خطا: {type(exc).__name__})"]
        try:  # اگر وسط کار آزمونِ ناقص ساخته شده بود پاک شود
            UploadedExam.objects.filter(counselor=request.user, status=UploadedExam.Status.DRAFT, files__isnull=True).delete()
        except Exception:  # noqa: BLE001
            pass
        return render(request, "webui/upload_exam_upload.html", ctx)


@login_required
def exam_page(request: HttpRequest, exam_id: int, name: str):
    exam = _own(request, exam_id)
    if not PAGE_RE.match(name):
        raise Http404()
    _ensure_pages(exam)
    return _page_response(_exam_dir(exam.id) / "pages" / name)


def _validate_questions(qs) -> list[str]:
    errors = []
    if not qs:
        return ["حداقل یک سوال لازم است."]
    for q in qs:
        opts = [o for o in q.options if str(o).strip()]
        if len(opts) < 2:
            errors.append(f"سوال {q.number}: حداقل دو گزینه لازم است.")
        elif q.correct and not 1 <= q.correct <= len(opts):
            errors.append(f"سوال {q.number}: گزینهٔ درست معتبر نیست.")
    if not errors and not any(q.correct for q in qs):
        errors.append("برای حداقل یک سوال، گزینهٔ درست را مشخص کنید.")
    return errors


def _review_sheet(request: HttpRequest, exam: UploadedExam):
    """مرحلهٔ ۲ در حالت پاسخ‌برگ: صفحه‌های سوال + N ردیف «گزینهٔ درست کدام است؟»."""
    choices = exam.choice_count if 2 <= exam.choice_count <= MAX_OPTIONS else 4
    old = {q.number: q.correct for q in exam.questions.all()}
    if request.method == "POST":
        post = request.POST
        count = _int(post.get("qcount"), len(old))
        if not 1 <= count <= MAX_QUESTIONS:
            messages.error(request, f"تعداد سوال‌ها باید بین ۱ تا {MAX_QUESTIONS} باشد.")
            return redirect(f"/counselor/quizzes/upload/{exam.id}/review")
        picks = {}
        for i in range(1, count + 1):
            k = _int(post.get(f"q{i}_correct"), 0 if post.get(f"q{i}_correct") is not None else old.get(i, 0))
            picks[i] = k if 1 <= k <= choices else 0
        with transaction.atomic():
            exam.questions.all().delete()
            UploadedExamQuestion.objects.bulk_create([
                UploadedExamQuestion(exam=exam, number=i, text="", options=[str(j) for j in range(1, choices + 1)], correct=picks[i])
                for i in range(1, count + 1)
            ])
        if post.get("action") == "next":
            errs = _validate_questions(list(exam.questions.all()))
            if errs:
                for e in errs[:12]:
                    messages.error(request, e)
            else:
                return redirect(f"/counselor/quizzes/upload/{exam.id}/setup")
        return redirect(f"/counselor/quizzes/upload/{exam.id}/review")
    qs = list(exam.questions.all())
    for q in qs:
        q.slots = [{"j": j, "ok": q.correct == j} for j in range(1, choices + 1)]
        q.sec = _sec_of(exam, q.number)  # عنوان درس بالای اولین سوالِ هر درس
    return render(request, "webui/upload_exam_sheet_review.html", {
        "exam": exam, "qs": qs, "n": len(qs), "choices": choices, "pages": _ensure_pages(exam), "page_sections": _page_sections(exam),
        "answered": sum(1 for q in qs if q.correct), "active": "quiz_counselor",
    })


@login_required
def exam_review(request: HttpRequest, exam_id: int):
    """مرحلهٔ ۲: علامت‌زدن گزینهٔ درست هر سوال."""
    exam = _own(request, exam_id)
    if exam.status != UploadedExam.Status.DRAFT:
        return redirect(f"/counselor/quizzes/upload/{exam.id}")
    return _review_sheet(request, exam)


def _student_groups(user):
    """همهٔ دانش‌آموزان سازمانِ مشاور، گروه‌بندی‌شده: اول دانش‌آموزان خودش، بعد هر مشاور دیگر، آخر «بدون مشاور».

    برمی‌گرداند: (گروه‌ها، {id: StudentProfile}). فقط همین سازمان و فقط حساب‌های فعال.
    """
    students = list(
        StudentProfile.objects.filter(organization=user.organization, user__is_disabled=False)
        .select_related("user").order_by("user__name")
    )
    owner = {}
    for rel in CounselorStudentRelation.objects.filter(
        organization=user.organization, status="ACTIVE", valid_to__isnull=True
    ).select_related("counselor"):
        owner.setdefault(rel.student_id, rel.counselor)
    mine, others, orphan = [], {}, []
    for st in students:
        c = owner.get(st.id)
        if c is None:
            orphan.append(st)
        elif c.id == user.id:
            mine.append(st)
        else:
            others.setdefault(c.id, (c, []))[1].append(st)
    groups = []
    if mine:
        groups.append({"key": "mine", "label": "دانش‌آموزان من", "students": mine, "mine": True})
    for cid, (c, lst) in sorted(others.items(), key=lambda kv: (kv[1][0].name or kv[1][0].email or "")):
        groups.append({"key": f"c{cid}", "label": f"مشاور: {c.name or c.email}", "students": lst, "mine": False})
    if orphan:
        groups.append({"key": "none", "label": "بدون مشاور", "students": orphan, "mine": False})
    return groups, {st.id: st for st in students}


def _form_defaults(exam: UploadedExam, edit: bool) -> dict:
    form = {"hours": 1, "minutes": 0, "show_answers": "1", "title": exam.title, "course_name": exam.course_name}
    if not edit:
        return form
    hours, minutes = divmod(exam.exam_minutes, 60)
    form.update(hours=hours, minutes=minutes, show_answers="1" if exam.show_answers else "",
                negative="1" if exam.negative_score else "")
    for prefix, moment in (("start", exam.starts_at), ("end", exam.ends_at)):
        if moment:
            local = timezone.localtime(moment)
            jy, jm, jd = gregorian_to_jalali(local.year, local.month, local.day)
            form[f"{prefix}_date"] = f"{jy:04d}/{jm:02d}/{jd:02d}"
            form[f"{prefix}_time"] = local.strftime("%H:%M")
    return form


def _regrade(exam: UploadedExam) -> int:
    """بعد از ویرایش کلید/نمرهٔ منفی، نتیجهٔ همهٔ دانش‌آموزانِ پایان‌یافته دوباره محاسبه می‌شود."""
    n = 0
    for a in exam.assignments.filter(status="COMPLETED"):
        for field, value in grade(exam, a.answers or {}).items():
            setattr(a, field, value)
        a.save(update_fields=["correct_count", "wrong_count", "blank_count", "score", "updated_at"])
        n += 1
    return n


def _settings_form(request: HttpRequest, exam: UploadedExam, qs: list, *, edit: bool):
    """فرم تنظیمات آزمون: هم برای ثبت اولیه (پیش‌نویس) و هم برای ویرایش آزمونِ ثبت‌شده."""
    groups, allowed = _student_groups(request.user)
    existing = {a.student_id: a for a in exam.assignments.all()} if edit else {}
    locked = {sid for sid, a in existing.items() if a.status != UploadedExamAssignment.Status.ASSIGNED}
    choices = exam.choice_count if 2 <= exam.choice_count <= MAX_OPTIONS else 4
    for q in qs:
        q.slots = list(range(1, choices + 1))
    ctx = {"exam": exam, "n_questions": len(qs), "n_void": sum(1 for q in qs if not q.correct),
           "groups": groups, "errors": [], "edit": edit, "qs": qs, "choice_range": range(1, choices + 1),
           "form": _form_defaults(exam, edit), "locked_ids": {str(i) for i in locked},
           "sec_rows": list(exam.sections) or [{"name": exam.course_name, "count": len(qs) if exam.course_name else ""}],
           "chosen_ids": {str(i) for i in existing}, "active": "quiz_counselor"}
    if request.method != "POST":
        return render(request, "webui/upload_exam_setup.html", ctx)

    post, errors = request.POST, []
    title = post.get("title", "").strip()[:200]
    course = post.get("course_name", "").strip()[:160]
    minutes = _int(post.get("hours")) * 60 + _int(post.get("minutes"))
    starts_at, ends_at = _when(post, "start", "شروع", errors), _when(post, "end", "پایان", errors)
    mine_ids = [str(st.id) for g in groups if g["mine"] for st in g["students"]]
    ids = list(dict.fromkeys((mine_ids if post.get("all_students") else []) + post.getlist("student_ids")))
    chosen = [allowed[int(i)] for i in ids if i.isdigit() and int(i) in allowed]
    chosen_set = {st.id for st in chosen} | locked  # آزمون‌دهنده‌ها/شروع‌کرده‌ها هیچ‌وقت حذف نمی‌شوند
    if not title:
        errors.append("عنوان آزمون را وارد کنید.")
    if not MIN_MINUTES <= minutes <= MAX_MINUTES:
        errors.append("مدت آزمون باید بین ۵ دقیقه تا ۱۰ ساعت باشد.")
    if starts_at and ends_at and ends_at <= starts_at:
        errors.append("زمان پایان باید بعد از زمان شروع باشد.")
    if not chosen_set:
        errors.append("حداقل یک دانش‌آموز را انتخاب کنید.")
    sections, sec_errors = exam_sections.parse_sections(post.getlist("sec_name"), post.getlist("sec_count"), len(qs))
    errors += sec_errors

    new_key = [q.correct for q in qs]
    if edit:  # ویرایش کلید پاسخ: انتخاب گزینهٔ درست هر سوال
        new_key = []
        for q in qs:
            raw = post.get(f"q{q.number}_correct")
            v = _int(raw, 0) if raw is not None else q.correct
            new_key.append(v if 1 <= v <= choices else 0)
        if not any(new_key):
            errors.append("برای حداقل یک سوال، گزینهٔ درست را مشخص کنید.")
    if errors:
        ctx.update(errors=errors, form=post, chosen_ids={str(i) for i in chosen_set},
                   sec_rows=[{"name": n, "count": c} for n, c in zip(post.getlist("sec_name"), post.getlist("sec_count"))] or ctx["sec_rows"])
        return render(request, "webui/upload_exam_setup.html", ctx)

    with transaction.atomic():
        exam.title, exam.sections = title, sections
        exam.course_name = ("، ".join(x["name"] for x in sections) if sections else course or (post.getlist("sec_name") or [""])[0].strip())[:160]
        exam.question_count = len(qs)
        if not edit:
            exam.choice_count = max(len([o for o in q.options if str(o).strip()]) for q in qs)
        else:
            for q, k in zip(qs, new_key):
                if q.correct != k:
                    q.correct = k
                    q.save(update_fields=["correct", "updated_at"])
        exam.answer_key = new_key
        exam.exam_minutes, exam.negative_score = minutes, bool(post.get("negative"))
        exam.starts_at, exam.ends_at, exam.show_answers = starts_at, ends_at, bool(post.get("show_answers"))
        exam.status = exam.status if edit else UploadedExam.Status.ACTIVE
        exam.save()
        for st in chosen:
            _, created = UploadedExamAssignment.objects.get_or_create(exam=exam, student=st)
            if created:
                notify(organization=st.organization, recipient=st.user, kind="UPLOADED_EXAM", title="آزمون درسی جدید", body=title)
        removed = 0
        if edit:
            removed, _ = exam.assignments.filter(status=UploadedExamAssignment.Status.ASSIGNED).exclude(student_id__in=chosen_set).delete()
            _regrade(exam)
    if edit:
        audit(request, "UPLOADED_EXAM_EDITED", "UploadedExam", exam, {"students": len(chosen_set), "removed": removed})
        messages.success(request, f"تغییرات آزمون «{title}» ذخیره شد.")
    else:
        audit(request, "UPLOADED_EXAM_CREATED", "UploadedExam", exam, {"students": len(chosen), "questions": len(qs)})
        messages.success(request, f"آزمون «{title}» برای {len(chosen)} دانش‌آموز ثبت شد.")
    return redirect(f"/counselor/quizzes/upload/{exam.id}")


@login_required
def exam_setup(request: HttpRequest, exam_id: int):
    """مرحلهٔ ۳: تنظیمات آزمون (درس‌ها، دانش‌آموزان خودم یا مشاوران دیگر، مدت، بازهٔ برگزاری، نمرهٔ منفی)."""
    exam = _own(request, exam_id)
    if exam.status != UploadedExam.Status.DRAFT:
        return redirect(f"/counselor/quizzes/upload/{exam.id}")
    qs = list(exam.questions.all())
    problems = _validate_questions(qs)
    if problems:
        for e in problems[:12]:
            messages.error(request, e)
        return redirect(f"/counselor/quizzes/upload/{exam.id}/review")
    return _settings_form(request, exam, qs, edit=False)


@login_required
def exam_edit(request: HttpRequest, exam_id: int):
    """ویرایش آزمونِ ثبت‌شده توسط مشاورِ سازنده: عنوان، درس‌ها، کلید پاسخ، زمان، گزینه‌ها و دانش‌آموزان."""
    exam = _own(request, exam_id)
    if exam.status == UploadedExam.Status.DRAFT:
        return redirect(f"/counselor/quizzes/upload/{exam.id}/review")
    return _settings_form(request, exam, list(exam.questions.all()), edit=True)


def _lesson_name(exam: UploadedExam, index: int) -> str:
    if exam.sections and 1 <= index <= len(exam.sections):
        return exam.sections[index - 1].get("name", "")
    return ""


def _files_with_lessons(exam: UploadedExam) -> list[UploadedExamFile]:
    files = list(exam.files.all())
    for f in files:
        f.lesson = _lesson_name(exam, f.section)
    return files


@login_required
def exam_detail(request: HttpRequest, exam_id: int):
    exam = _own(request, exam_id)
    if exam.status == UploadedExam.Status.DRAFT:
        return redirect(f"/counselor/quizzes/upload/{exam.id}/review")
    rows = list(exam.assignments.select_related("student__user").order_by("student__user__name"))
    scores = [a.score for a in rows if a.status == "COMPLETED" and a.score is not None]
    return render(request, "webui/upload_exam_detail.html", {
        "exam": exam, "rows": rows, "window": exam.window_state(), "active": "quiz_counselor",
        "done": len(scores), "avg": round(sum(scores) / len(scores), 1) if scores else None,
        "best": max(scores) if scores else None, "files": _files_with_lessons(exam),
        "exam_link": request.build_absolute_uri(f"/e/{exam.id}"),
    })


@login_required
def exam_file(request: HttpRequest, exam_id: int, file_id: int):
    exam = _own(request, exam_id)
    return _file_response(exam, get_object_or_404(exam.files, pk=file_id), download=request.GET.get("dl") == "1")


@require_POST
@login_required
def exam_archive(request: HttpRequest, exam_id: int):
    exam = _own(request, exam_id)
    if exam.status != UploadedExam.Status.DRAFT:
        exam.status = "ACTIVE" if exam.status == "ARCHIVED" else "ARCHIVED"
        exam.save(update_fields=["status", "updated_at"])
        audit(request, "UPLOADED_EXAM_STATUS", "UploadedExam", exam, {"status": exam.status})
    return redirect("/counselor/quizzes")


@require_POST
@login_required
def exam_delete_draft(request: HttpRequest, exam_id: int):
    exam = _own(request, exam_id)
    if exam.status == UploadedExam.Status.DRAFT:
        _delete_files(exam)
        exam.delete()
        messages.success(request, "پیش‌نویس حذف شد.")
    return redirect("/counselor/quizzes")


# ------------------------------------------------------------ student UI
def _mine(request, assignment_id: int) -> UploadedExamAssignment:
    _require_role(request, User.Role.STUDENT)
    return get_object_or_404(
        UploadedExamAssignment.objects.select_related("exam", "student__user"),
        pk=assignment_id, student__user=request.user, exam__status="ACTIVE",
    )


def _deadline(a: UploadedExamAssignment):
    if not a.started_at:
        return None
    end = a.started_at + timedelta(minutes=a.exam.exam_minutes)
    return min(end, a.exam.ends_at) if a.exam.ends_at else end


def _finalize(a: UploadedExamAssignment, extra: dict | None = None) -> None:
    if a.status == "COMPLETED":
        return
    answers = dict(a.answers or {})
    if extra:
        answers.update(extra)
    clean = {k: v for k, v in answers.items() if k.isdigit() and 1 <= int(k) <= a.exam.question_count and 1 <= _int(v) <= a.exam.choice_count}
    a.answers = {k: _int(v) for k, v in clean.items()}
    for field, value in grade(a.exam, a.answers).items():
        setattr(a, field, value)
    a.status, a.completed_at = "COMPLETED", timezone.now()
    a.save()


def _overdue(a: UploadedExamAssignment) -> bool:
    d = _deadline(a)
    return bool(d and timezone.now() > d + GRACE)


@login_required
def exam_link(request: HttpRequest, exam_id: int):
    """لینک اشتراکیِ آزمون برای دانش‌آموز: بعد از ورود با نام کاربری و رمز، مستقیم به صفحهٔ آزمونِ خودش می‌رود.

    بی‌ورود، ``login_required`` او را به /login?next=/e/<id> می‌فرستد و login_view بعد از ورود برمی‌گرداند.
    فقط دانش‌آموزی که آزمون به او اختصاص داده شده وارد می‌شود؛ مشاورِ صاحب آزمون به صفحهٔ نتایج می‌رود."""
    user = request.user
    if user.role == User.Role.COUNSELOR:
        owned = UploadedExam.objects.filter(pk=exam_id, organization=user.organization, counselor=user).exists()
        return redirect(f"/counselor/quizzes/upload/{exam_id}" if owned else "/counselor/quizzes")
    _require_role(request, User.Role.STUDENT)
    a = UploadedExamAssignment.objects.filter(
        exam_id=exam_id, student__user=user, exam__status="ACTIVE"
    ).select_related("exam").first()
    if a is None:
        security_event(request, "UPLOADED_EXAM_LINK_NOT_ASSIGNED")
        messages.error(request, "این آزمون برای شما تعریف نشده یا فعال نیست. با مشاور خود تماس بگیرید.")
        return redirect("/student/quizzes")
    return redirect(f"/student/exams/{a.id}")


def _sec_of(exam, n: int):
    """درسِ سوال شمارهٔ n (برای آزمون چنددرسی) یا None."""
    for i, r in enumerate(exam_sections.ranges(exam.sections), start=1):
        if r["start"] <= n <= r["end"]:
            return {"i": i, "name": r["name"], "count": r["count"], "first": n == r["start"]}
    return None


@login_required
def student_exam(request: HttpRequest, assignment_id: int):
    a = _mine(request, assignment_id)
    if a.status == "COMPLETED":
        return redirect(f"/student/exams/{a.id}/result")
    if a.status == "STARTED":
        if _overdue(a):
            _finalize(a)
            return redirect(f"/student/exams/{a.id}/result")
        d = _deadline(a)
        qs = list(a.exam.questions.all())
        return render(request, "webui/upload_exam_take.html", {
            "a": a, "exam": a.exam, "pages": _ensure_pages(a.exam),
            "qs": [{"n": q.number, "chosen": _int(a.answers.get(str(q.number)), 0),
                    "sec": _sec_of(a.exam, q.number),
                    "options": [{"j": j} for j, o in enumerate(q.options, start=1) if str(o).strip()]} for q in qs],
            "multi": bool(a.exam.sections),
            "remaining": max(0, int((d - timezone.now()).total_seconds())), "active": "student_quizzes",
        })
    return render(request, "webui/upload_exam_intro.html", {"a": a, "exam": a.exam, "window": a.exam.window_state(), "active": "student_quizzes"})


@require_POST
@login_required
def student_exam_start(request: HttpRequest, assignment_id: int):
    a = _mine(request, assignment_id)
    if a.status == "COMPLETED":
        return redirect(f"/student/exams/{a.id}/result")
    if a.status == "ASSIGNED":
        if a.exam.window_state() != "open":
            security_event(request, "UPLOADED_EXAM_OUT_OF_WINDOW")
            messages.error(request, "الان زمان برگزاری این آزمون نیست.")
            return redirect("/student/quizzes")
        a.status, a.started_at = "STARTED", timezone.now()
        a.save(update_fields=["status", "started_at", "updated_at"])
    return redirect(f"/student/exams/{a.id}")


@csrf_exempt
@require_POST
@login_required
def student_exam_save(request: HttpRequest, assignment_id: int):
    """ذخیرهٔ خودکار هر گزینه، تا با قطع اینترنت/بستن صفحه پاسخ‌ها از بین نروند."""
    a = _mine(request, assignment_id)
    if a.status != "STARTED" or _overdue(a):
        return JsonResponse({"ok": False, "detail": "آزمون پایان یافته است."}, status=409)
    q, v = _int(request.POST.get("q")), _int(request.POST.get("v"))
    if not 1 <= q <= a.exam.question_count or not 0 <= v <= a.exam.choice_count:
        return JsonResponse({"ok": False}, status=400)
    with transaction.atomic():
        a = UploadedExamAssignment.objects.select_for_update().get(pk=a.pk)
        answers = dict(a.answers or {})
        if v:
            answers[str(q)] = v
        else:
            answers.pop(str(q), None)
        a.answers = answers
        a.save(update_fields=["answers", "updated_at"])
    return JsonResponse({"ok": True, "answered": len(answers)})


@csrf_exempt
@require_POST
@login_required
def student_exam_submit(request: HttpRequest, assignment_id: int):
    a = _mine(request, assignment_id)
    if a.status == "STARTED":
        posted = {} if _overdue(a) else {k[2:]: v for k, v in request.POST.items() if k.startswith("a_") and k[2:].isdigit()}
        with transaction.atomic():
            a = UploadedExamAssignment.objects.select_for_update().select_related("exam").get(pk=a.pk)
            _finalize(a, posted)
        audit(request, "UPLOADED_EXAM_SUBMITTED", "UploadedExam", a.exam, {"counted": a.correct_count + a.wrong_count + a.blank_count})
    return redirect(f"/student/exams/{a.id}/result")


def _leaderboard(exam, me_id):
    """رتبه‌بندی دانش‌آموزانی که این آزمون را تمام کرده‌اند (بر اساس درصد، نزولی)."""
    rows = list(exam.assignments.filter(status="COMPLETED", score__isnull=False)
                .select_related("student__user").order_by("-score", "completed_at", "id"))
    board, prev, rank = [], None, 0
    for i, r in enumerate(rows, start=1):
        if r.score != prev:
            rank, prev = i, r.score
        board.append({"rank": rank, "name": r.student.user.name, "score": r.score, "me": r.student_id == me_id, "student_id": r.student_id})
    return board


def _answer_file_groups(exam: UploadedExam) -> list[dict]:
    """فایل‌های پاسخ‌نامه به‌تفکیک درس: [{"title": «ریاضی» یا «پاسخ‌نامه», "files": [...]}]."""
    groups: dict[int, dict] = {}
    for f in exam.files.filter(kind="ANSWERS"):
        g = groups.setdefault(f.section, {"title": _lesson_name(exam, f.section) or "پاسخ‌نامه", "files": []})
        g["files"].append(f)
    return [groups[k] for k in sorted(groups)]


@login_required
def student_exam_result(request: HttpRequest, assignment_id: int):
    a = _mine(request, assignment_id)
    if a.status != "COMPLETED":
        return redirect(f"/student/exams/{a.id}")
    rows = []
    if a.exam.show_answers:
        for q in a.exam.questions.all():
            k = a.exam.answer_key[q.number - 1] if q.number - 1 < len(a.exam.answer_key) else 0
            v = _int(a.answers.get(str(q.number)), 0)
            state = "void" if not k else "blank" if not v else "ok" if v == k else "bad"
            rows.append({"n": q.number, "key": k, "chosen": v, "state": state})
    return render(request, "webui/upload_exam_result.html", {
        "a": a, "exam": a.exam, "rows": rows, "sections": exam_sections.stats(a.exam, a.answers), "total": a.correct_count + a.wrong_count + a.blank_count,
        "a_groups": _answer_file_groups(a.exam) if a.exam.show_answers else [],
        "active": "student_quizzes",
        "board": _leaderboard(a.exam, a.student_id),
    })


@login_required
def student_exam_file(request: HttpRequest, assignment_id: int, file_id: int):
    a = _mine(request, assignment_id)
    f = get_object_or_404(a.exam.files, pk=file_id)
    # فایل سوالات هرگز به دانش‌آموز داده نمی‌شود؛ پاسخ‌نامه فقط بعد از پایان و اگر مشاور اجازه داده باشد.
    if not (a.status == "COMPLETED" and a.exam.show_answers and f.kind == "ANSWERS"):
        security_event(request, "UPLOADED_EXAM_FILE_DENIED")
        raise Http404()
    return _file_response(a.exam, f, download=request.GET.get("dl") == "1")


@login_required
def student_exam_page(request: HttpRequest, assignment_id: int, name: str):
    """صفحهٔ سوال (حالت پاسخ‌برگ) فقط وقتی آزمون در جریان است یا بعد از پایان با اجازهٔ نمایش پاسخ‌ها."""
    a = _mine(request, assignment_id)
    open_now = a.status == "STARTED" and not _overdue(a)
    review = a.status == "COMPLETED" and a.exam.show_answers
    if not (open_now or review) or not PAGE_RE.match(name):
        security_event(request, "UPLOADED_EXAM_PAGE_DENIED")
        raise Http404()
    return _page_response(_exam_dir(a.exam.id) / "pages" / name)



# ------------------------------------------------------------ خروجی PDF (دانش‌آموز و مشاور)
def _student_report(exam: UploadedExam, a: UploadedExamAssignment, *, show_key: bool, questions=None, ranking=None) -> dict:
    """پارامترهای کارنامهٔ PDF یک دانش‌آموز (همان داده‌های صفحهٔ کارنامه)."""
    key = list(exam.answer_key or [])
    rows = []
    for q in ((questions if questions is not None else exam.questions.all()) if show_key else []):
        k = key[q.number - 1] if q.number - 1 < len(key) else 0
        v = _int((a.answers or {}).get(str(q.number)), 0)
        sec = _sec_of(exam, q.number)
        rows.append({"n": q.number, "lesson": sec["name"] if sec else "", "chosen": v, "key": k,
                     "state": "void" if not k else "blank" if not v else "ok" if v == k else "bad"})
    if ranking is None:
        board = _leaderboard(exam, a.student_id)
        ranking = ({r["student_id"]: r["rank"] for r in board}, len(board))
    rank_by_student, board_size = ranking
    rank = rank_by_student.get(a.student_id)
    finished = timezone.localtime(a.completed_at) if a.completed_at else None
    return dict(
        exam_title=exam.title or f"آزمون {exam.id}", student_name=a.student.user.name,
        finished_at=str(to_jalali_day(finished, "time")) if finished else "",
        correct=a.correct_count, wrong=a.wrong_count, blank=a.blank_count, percent=a.score,
        rank=(rank, board_size) if rank is not None else None,
        sections=exam_sections.stats(exam, a.answers or {}), rows=rows, show_key=show_key,
    )


def _pdf_response(builder, filename: str, **kwargs):
    try:
        buffer = builder(**kwargs)
    except PdfUnavailable as exc:
        return HttpResponse(str(exc), status=503, content_type="text/plain; charset=utf-8")
    response = download_response(buffer, filename, "application/pdf")
    response["Cache-Control"] = "no-store, private"
    return response


@login_required
def student_exam_result_pdf(request: HttpRequest, assignment_id: int):
    """کارنامهٔ PDF دانش‌آموز؛ پاسخ صحیح هر سوال فقط اگر مشاور «نمایش پاسخ‌ها» را فعال کرده باشد."""
    a = _mine(request, assignment_id)
    if a.status != "COMPLETED":
        return redirect(f"/student/exams/{a.id}")
    return _pdf_response(build_student_exam_pdf, f"exam-{a.exam_id}-result.pdf",
                         **_student_report(a.exam, a, show_key=a.exam.show_answers))


@login_required
def exam_student_pdf(request: HttpRequest, exam_id: int, assignment_id: int):
    """مشاور: کارنامهٔ PDF یکی از دانش‌آموزان آزمون (همیشه با پاسخ‌های صحیح)."""
    exam = _own(request, exam_id)
    a = get_object_or_404(exam.assignments.select_related("student__user"), pk=assignment_id, status="COMPLETED")
    audit(request, "UPLOADED_EXAM_STUDENT_PDF", "UploadedExam", exam, {"assignment": a.id})
    return _pdf_response(build_student_exam_pdf, f"exam-{exam.id}-student-{a.id}.pdf", **_student_report(exam, a, show_key=True))


@login_required
def exam_results_pdf(request: HttpRequest, exam_id: int):
    """مشاور: نتایج همهٔ دانش‌آموزان + کلید پاسخ، در یک PDF."""
    exam = _own(request, exam_id)
    if exam.status == UploadedExam.Status.DRAFT:
        return redirect(f"/counselor/quizzes/upload/{exam.id}/review")
    lessons = exam_sections.ranges(exam.sections)
    students = []
    for a in exam.assignments.select_related("student__user").order_by("student__user__name"):
        done = a.status == "COMPLETED"
        students.append({
            "name": a.student.user.name, "status": a.status, "percent": a.score if done else None,
            "correct": a.correct_count, "wrong": a.wrong_count, "blank": a.blank_count,
            "lessons": [x["percent"] for x in exam_sections.stats(exam, a.answers or {})] if done and lessons else [],
        })
    window = []
    if exam.starts_at:
        window.append(f"از {to_jalali_day(timezone.localtime(exam.starts_at), 'time')}")
    if exam.ends_at:
        window.append(f"تا {to_jalali_day(timezone.localtime(exam.ends_at), 'time')}")
    subtitle = " · ".join([f"{exam.question_count} سوال", f"{exam.exam_minutes} دقیقه"] + window).translate(
        str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
    audit(request, "UPLOADED_EXAM_RESULTS_PDF", "UploadedExam", exam, {"students": len(students)})
    return _pdf_response(build_uploaded_exam_pdf, f"exam-{exam.id}-results.pdf", exam_title=exam.title or f"آزمون {exam.id}",
                         subtitle=subtitle, lessons=lessons, students=students, answer_key=list(exam.answer_key or []))


# ------------------------------------------------------------ پاسخنامهٔ آزمون (آپلود بعد از ثبت) و کارنامهٔ گروهی
@require_POST
@login_required
def exam_answers_upload(request: HttpRequest, exam_id: int):
    """مشاور: فایل پاسخنامه (PDF/عکس) را به آزمون اضافه می‌کند؛ دانش‌آموز بعد از پایان آزمون (اگر «نمایش پاسخ‌ها» روشن باشد) می‌تواند دانلودش کند."""
    exam = _own(request, exam_id)
    uploads = request.FILES.getlist("answers")
    if not uploads:
        messages.error(request, "فایل پاسخنامه را انتخاب کنید.")
        return redirect(f"/counselor/quizzes/upload/{exam.id}")
    section = _int(request.POST.get("section"), 0)
    if section and not (exam.sections and 1 <= section <= len(exam.sections)):
        section = 0
    errors: list[str] = []
    saved = _store_files(exam, "ANSWERS", uploads, errors, section=section)
    for e in errors:
        messages.warning(request, e)
    if saved:
        if not exam.show_answers:
            exam.show_answers = True
            exam.save(update_fields=["show_answers", "updated_at"])
        audit(request, "UPLOADED_EXAM_ANSWERS", "UploadedExam", exam, {"files": len(saved)})
        messages.success(request, f"{len(saved)} فایل پاسخنامه ذخیره شد و برای دانش‌آموزان (بعد از پایان آزمون) قابل دانلود است.")
    return redirect(f"/counselor/quizzes/upload/{exam.id}")


@require_POST
@login_required
def exam_answers_delete(request: HttpRequest, exam_id: int, file_id: int):
    exam = _own(request, exam_id)
    f = get_object_or_404(exam.files, pk=file_id, kind="ANSWERS")
    (_exam_dir(exam.id) / Path(f.stored_name).name).unlink(missing_ok=True)
    f.delete()
    audit(request, "UPLOADED_EXAM_ANSWERS_DELETE", "UploadedExam", exam, {"file": file_id})
    return redirect(f"/counselor/quizzes/upload/{exam.id}")


@login_required
def exam_group_pdf(request: HttpRequest, exam_id: int):
    """مشاور: کارنامهٔ گروهی — کارنامهٔ فردی دانش‌آموزان انتخاب‌شده (پیش‌فرض: همهٔ پایان‌یافته‌ها) پشت‌سرهم در یک PDF."""
    exam = _own(request, exam_id)
    if exam.status == UploadedExam.Status.DRAFT:
        return redirect(f"/counselor/quizzes/upload/{exam.id}/review")
    qs = exam.assignments.select_related("student__user").filter(status="COMPLETED").order_by("student__user__name")
    ids = [int(i) for i in request.GET.getlist("ids") if i.isdigit()]
    if "ids" in request.GET or request.GET.get("selection") == "1":
        qs = qs.filter(pk__in=ids)
    rows = list(qs)
    if not rows:
        messages.error(request, "دانش‌آموزی با آزمون پایان‌یافته برای خروجی انتخاب نشده است.")
        return redirect(f"/counselor/quizzes/upload/{exam.id}")
    from pypdf import PdfWriter
    writer = PdfWriter()
    try:
        questions = list(exam.questions.all())
        board = _leaderboard(exam, None)
        ranking = ({r["student_id"]: r["rank"] for r in board}, len(board))
        for a in rows:
            buf = build_student_exam_pdf(**_student_report(exam, a, show_key=True, questions=questions, ranking=ranking))
            buf.seek(0)
            writer.append(io.BytesIO(buf.read()))
    except PdfUnavailable as exc:
        return HttpResponse(str(exc), status=503, content_type="text/plain; charset=utf-8")
    out = io.BytesIO()
    writer.write(out)
    out.seek(0)
    audit(request, "UPLOADED_EXAM_GROUP_PDF", "UploadedExam", exam, {"students": len(rows)})
    response = download_response(out, f"exam-{exam.id}-group-report.pdf", "application/pdf")
    response["Cache-Control"] = "no-store, private"
    return response
