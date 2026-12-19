"""راهنمای آموزشی صفحه‌ها: مدیر (مدیر فنی / مدیر ناظر) برای هر صفحه چند مرحله متن آموزشی می‌نویسد؛
کاربر بار اول که وارد آن صفحه می‌شود راهنما را مرحله‌به‌مرحله می‌بیند و بعداً با دکمهٔ «؟» دوباره باز می‌کند.

* مدیریت:  ``/guides`` (فهرست) · ``/guides/new`` · ``/guides/<id>/edit`` · toggle · replay · delete
* API (کاربر واردشده): ``/guide-api/page?path=…`` و ``/guide-api/<id>/seen``
"""
from __future__ import annotations

import re

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, F, Max, Q
from django.http import HttpRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from platform_core.audit import audit
from platform_core.models import PageGuide, PageGuideSeen, PageGuideStep, User

from .team import _require

MAX_STEPS = 30
ROLE_CHOICES = [(r.value, r.label) for r in User.Role]
ROLE_LABELS = dict(ROLE_CHOICES)

# صفحه‌های اصلی سایت، برای انتخاب سریع در فرم (مدیر می‌تواند آدرس دلخواه هم بنویسد؛ «*» = هر تکه)
KNOWN_PAGES = [
    ("/home", "صفحهٔ اصلی پنل کاربر"),
    ("/notifications", "اعلان‌ها"),
    ("/profile", "پروفایل"),
    ("/chat", "گفتگوها"),
    ("/courses", "دوره‌ها"),
    ("/student", "داشبورد دانش‌آموز"),
    ("/student/plan", "برنامهٔ مطالعاتی (دانش‌آموز)"),
    ("/student/quizzes", "آزمون‌های درسی من (دانش‌آموز)"),
    ("/student/exams/*", "صفحهٔ آزمونِ درسیِ دانش‌آموز"),
    ("/student/roadmap", "نقشه‌راه روانشناختی (دانش‌آموز)"),
    ("/student/sessions", "جلسات من (دانش‌آموز)"),
    ("/counselor/home", "صفحهٔ اول مشاور"),
    ("/counselor", "داشبورد مشاور"),
    ("/counselor/quizzes", "آزمون‌ها (مشاور)"),
    ("/counselor/quizzes/new", "ساخت آزمون (مشاور)"),
    ("/counselor/quizzes/upload", "آزمون از روی فایل: بارگذاری"),
    ("/counselor/quizzes/upload/*/review", "آزمون از روی فایل: بررسی سوال‌ها"),
    ("/counselor/quizzes/upload/*/setup", "آزمون از روی فایل: تنظیمات"),
    ("/counselor/quizzes/upload/*/edit", "آزمون از روی فایل: ویرایش"),
    ("/counselor/sessions", "جلسات (مشاور)"),
    ("/counselor/analytics", "آمار (مشاور)"),
    ("/students/*/plan", "برنامهٔ مطالعاتی دانش‌آموز (مشاور)"),
    ("/supervisor", "داشبورد مشاور ناظر"),
    ("/supervisor/manager", "داشبورد مدیر ناظر"),
    ("/supervisor/performance", "عملکرد مشاوران"),
    ("/assessment-library", "کتابخانهٔ آزمون‌ها"),
    ("/seminars", "همایش‌ها و سمینارها"),
    ("/sms", "پنل پیامک"),
    ("/users", "مدیریت کاربران"),
]


def norm_path(value: str) -> str:
    """آدرس را برای مقایسه یکسان می‌کند: بدون query/hash، با «/» اول و بدون «/» آخر."""
    value = (value or "").strip().split("?", 1)[0].split("#", 1)[0]
    value = re.sub(r"/{2,}", "/", value)
    if not value.startswith("/"):
        value = "/" + value
    return value.rstrip("/") or "/"


def path_matches(pattern: str, path: str) -> bool:
    pattern, path = norm_path(pattern), norm_path(path)
    if "*" not in pattern:
        return pattern == path
    regex = ".*".join(re.escape(part) for part in pattern.split("*"))
    return re.fullmatch(regex, path) is not None


def _form_from_guide(guide: PageGuide | None) -> dict:
    if guide is None:
        return {"is_active": True, "auto_show": True, "roles": [], "steps": [{"title": "", "body": "", "target": ""}]}
    return {
        "title": guide.title, "path": guide.path, "is_active": guide.is_active, "auto_show": guide.auto_show,
        "roles": list(guide.roles or []),
        "steps": [{"title": s.title, "body": s.body, "target": s.target} for s in guide.steps.all()]
        or [{"title": "", "body": "", "target": ""}],
    }


def _ctx(guide=None, form=None, errors=None) -> dict:
    return {"guide": guide, "form": form or _form_from_guide(guide), "errors": errors or {},
            "pages": KNOWN_PAGES, "role_choices": ROLE_CHOICES, "active": "guides_manage"}


@login_required
def guides_manage(request: HttpRequest):
    _require(request)
    rows = []
    qs = PageGuide.objects.annotate(
        step_count=Count("steps", distinct=True),
        seen_count=Count("seen", filter=Q(seen__version=F("version")), distinct=True),
    ).order_by("position", "id")
    for g in qs:
        roles = [ROLE_LABELS.get(r, r) for r in (g.roles or [])]
        rows.append({"obj": g, "roles": "، ".join(roles) if roles else "همهٔ کاربران"})
    return render(request, "webui/guides_manage.html", {"rows": rows, "active": "guides_manage"})


@login_required
def guide_save(request: HttpRequest, guide_id: int | None = None):
    _require(request)
    guide = get_object_or_404(PageGuide, pk=guide_id) if guide_id else None
    if request.method != "POST":
        return render(request, "webui/guide_form.html", _ctx(guide))
    post, errors = request.POST, {}
    title = post.get("title", "").strip()[:200]
    path = norm_path(post.get("path", ""))[:200] if post.get("path", "").strip() else ""
    roles = [r for r in post.getlist("roles") if r in ROLE_LABELS]
    steps = []
    for t, b, g in zip(post.getlist("step_title"), post.getlist("step_body"), post.getlist("step_target")):
        t, b, g = t.strip()[:120], b.strip()[:3000], g.strip()[:200]
        if b:
            steps.append({"title": t, "body": b, "target": g})
    if not title:
        errors["title"] = "عنوان راهنما را وارد کنید."
    if not path:
        errors["path"] = "آدرس صفحه را وارد کنید (مثلاً /counselor/quizzes)."
    elif re.search(r"\s", path):
        errors["path"] = "آدرس صفحه نباید فاصله داشته باشد."
    if not steps:
        errors["steps"] = "حداقل یک مرحله با متن آموزشی بنویسید."
    if len(steps) > MAX_STEPS:
        errors["steps"] = f"حداکثر {MAX_STEPS} مرحله مجاز است."
    form = {"title": title, "path": path or post.get("path", ""), "is_active": bool(post.get("is_active")),
            "auto_show": bool(post.get("auto_show")), "roles": roles,
            "steps": steps or [{"title": "", "body": "", "target": ""}]}
    if errors:
        messages.error(request, "لطفاً خطاهای فرم را اصلاح کنید.")
        return render(request, "webui/guide_form.html", _ctx(guide, form, errors))
    with transaction.atomic():
        if guide is None:
            pos = (PageGuide.objects.aggregate(m=Max("position"))["m"] or 0) + 1
            guide = PageGuide.objects.create(title=title, path=path, roles=roles, is_active=form["is_active"],
                                             auto_show=form["auto_show"], position=pos)
            created = True
        else:
            guide.title, guide.path, guide.roles = title, path, roles
            guide.is_active, guide.auto_show = form["is_active"], form["auto_show"]
            if post.get("replay"):  # «نمایش دوباره برای همه»
                guide.version += 1
            guide.save()
            guide.steps.all().delete()
            created = False
        PageGuideStep.objects.bulk_create(
            [PageGuideStep(guide=guide, position=i, **s) for i, s in enumerate(steps, start=1)])
    audit(request, "page_guide.created" if created else "page_guide.updated", "PageGuide", guide)
    messages.success(request, "راهنمای جدید ذخیره شد." if created else "تغییرات راهنما ذخیره شد.")
    return redirect("guides_manage")


@require_POST
@login_required
def guide_toggle(request: HttpRequest, guide_id: int):
    _require(request)
    guide = get_object_or_404(PageGuide, pk=guide_id)
    guide.is_active = not guide.is_active
    guide.save(update_fields=["is_active", "updated_at"])
    audit(request, "page_guide.toggled", "PageGuide", guide)
    messages.success(request, f"راهنمای «{guide.title}» {'فعال' if guide.is_active else 'غیرفعال'} شد.")
    return redirect("guides_manage")


@require_POST
@login_required
def guide_replay(request: HttpRequest, guide_id: int):
    """نسخهٔ راهنما را بالا می‌برد تا همهٔ کاربران دوباره آن را ببینند."""
    _require(request)
    guide = get_object_or_404(PageGuide, pk=guide_id)
    guide.version += 1
    guide.save(update_fields=["version", "updated_at"])
    audit(request, "page_guide.replayed", "PageGuide", guide)
    messages.success(request, f"راهنمای «{guide.title}» برای همهٔ کاربران دوباره نمایش داده می‌شود.")
    return redirect("guides_manage")


@require_POST
@login_required
def guide_delete(request: HttpRequest, guide_id: int):
    _require(request)
    guide = get_object_or_404(PageGuide, pk=guide_id)
    audit(request, "page_guide.deleted", "PageGuide", guide)
    guide.delete()
    messages.success(request, "راهنما حذف شد.")
    return redirect("guides_manage")


# ------------------------------------------------------------------ API برای خودِ کاربران

@require_GET
@login_required
def guides_for_page(request: HttpRequest):
    path = request.GET.get("path", "")[:300]
    role = request.user.role
    guides = [g for g in PageGuide.objects.filter(is_active=True).prefetch_related("steps")
              if (not g.roles or role in g.roles) and path_matches(g.path, path)]
    seen = {s.guide_id: s.version for s in PageGuideSeen.objects.filter(user=request.user, guide__in=guides)}
    data = [{
        "id": g.id, "title": g.title, "auto": g.auto_show, "version": g.version,
        "seen": seen.get(g.id, 0) >= g.version,
        "steps": [{"title": s.title, "body": s.body, "target": s.target} for s in g.steps.all()],
    } for g in guides if g.steps.all()]
    response = JsonResponse({"guides": data})
    response["Cache-Control"] = "no-store, private"
    return response


@require_POST
@login_required
def guide_seen(request: HttpRequest, guide_id: int):
    guide = get_object_or_404(PageGuide, pk=guide_id, is_active=True)
    if guide.roles and request.user.role not in guide.roles:
        return JsonResponse({"ok": False}, status=404)
    PageGuideSeen.objects.update_or_create(guide=guide, user=request.user, defaults={"version": guide.version})
    return JsonResponse({"ok": True})
