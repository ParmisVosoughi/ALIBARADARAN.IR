"""مدیریت قبولی‌های صفحهٔ معرفی (لندینگ): افزودن، افزودن گروهی، ویرایش، جابه‌جایی بین بخش‌ها و حذف — مدیر فنی و مدیر ناظر."""
from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Max, Q
from django.http import HttpRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from platform_core.audit import audit
from platform_core.models import Honoree

from .landing_data import get_honorees, honor_group_label
from .team import _require

BULK_MAX_LINES = 300


def _next_position() -> int:
    return (Honoree.objects.aggregate(m=Max("position"))["m"] or 0) + 1


def _ctx(request: HttpRequest, **extra) -> dict:
    get_honorees()  # ساخت اولیه از فهرست پیش‌فرض در صورت خالی بودن
    q = request.GET.get("q", "").strip()[:80]
    where = request.GET.get("where", "")
    qs = Honoree.objects.all()
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(major__icontains=q))
    if where == "cyl":
        qs = qs.filter(in_cylinder=True)
    elif where == "other":
        qs = qs.filter(in_cylinder=False)
    rows = [{"obj": h, "group": honor_group_label(h.major)} for h in qs.order_by("-position", "-id")]
    ctx = {"rows": rows, "q": q, "where": where, "total": Honoree.objects.count(),
           "cyl_count": Honoree.objects.filter(in_cylinder=True).count(),
           "other_count": Honoree.objects.filter(in_cylinder=False).count(),
           "honoree": None, "form": {"in_cylinder": True}, "errors": {}, "bulk_text": ""}
    ctx.update(extra)
    return ctx


@login_required
def honorees_manage(request: HttpRequest):
    _require(request)
    return render(request, "webui/honorees_manage.html", _ctx(request))


@login_required
def honoree_save(request: HttpRequest, honoree_id: int | None = None):
    _require(request)
    get_honorees()
    honoree = get_object_or_404(Honoree, pk=honoree_id) if honoree_id else None
    if request.method != "POST":
        form = {"name": honoree.name, "major": honoree.major, "in_cylinder": honoree.in_cylinder} if honoree else {"in_cylinder": True}
        return render(request, "webui/honorees_manage.html", _ctx(request, honoree=honoree, form=form))
    name = request.POST.get("name", "").strip()[:120]
    major = request.POST.get("major", "").strip()[:200]
    in_cylinder = request.POST.get("in_cylinder") == "on"
    errors = {}
    if not name:
        errors["name"] = "نام قبولی الزامی است."
    if errors:
        messages.error(request, "لطفاً خطاهای فرم را اصلاح کنید.")
        return render(request, "webui/honorees_manage.html", _ctx(
            request, honoree=honoree, errors=errors, form={"name": name, "major": major, "in_cylinder": in_cylinder}))
    if honoree is None:
        honoree = Honoree.objects.create(name=name, major=major, in_cylinder=in_cylinder, position=_next_position())
        audit(request, "honoree.created", "Honoree", honoree)
        messages.success(request, "قبولی جدید به لندینگ اضافه شد.")
    else:
        honoree.name, honoree.major, honoree.in_cylinder = name, major, in_cylinder
        honoree.save()
        audit(request, "honoree.updated", "Honoree", honoree)
        messages.success(request, "تغییرات ذخیره شد.")
    return redirect("honorees_manage")


@require_POST
@login_required
def honoree_bulk(request: HttpRequest):
    """هر خط: «نام | رشته و دانشگاه» (به‌جای | می‌شود از Tab یا « - » هم استفاده کرد)."""
    _require(request)
    get_honorees()
    text = request.POST.get("bulk", "")
    in_cylinder = request.POST.get("in_cylinder") == "on"
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        messages.error(request, "هیچ خطی وارد نشده است.")
        return render(request, "webui/honorees_manage.html", _ctx(request, bulk_text=text))
    if len(lines) > BULK_MAX_LINES:
        messages.error(request, f"در هر بار حداکثر {BULK_MAX_LINES} خط مجاز است.")
        return render(request, "webui/honorees_manage.html", _ctx(request, bulk_text=text))
    pos = _next_position()
    objs = []
    for ln in lines:
        for sep in ("|", "\t", " - ", " – "):
            if sep in ln:
                name, major = ln.split(sep, 1)
                break
        else:
            name, major = ln, ""
        name, major = name.strip()[:120], major.strip()[:200]
        if name:
            objs.append(Honoree(name=name, major=major, in_cylinder=in_cylinder, position=pos + len(objs)))
    Honoree.objects.bulk_create(objs)
    audit(request, "honoree.bulk_created", "Honoree", None, {"count": len(objs)})
    messages.success(request, f"{len(objs)} قبولی به لندینگ اضافه شد.")
    return redirect("honorees_manage")


@require_POST
@login_required
def honoree_toggle(request: HttpRequest, honoree_id: int):
    """جابه‌جایی بین «استوانه» و «قبولی‌های دیگر»."""
    _require(request)
    honoree = get_object_or_404(Honoree, pk=honoree_id)
    honoree.in_cylinder = not honoree.in_cylinder
    honoree.save(update_fields=["in_cylinder", "updated_at"])
    audit(request, "honoree.moved", "Honoree", honoree)
    messages.success(request, f"«{honoree.name}» به {'استوانه' if honoree.in_cylinder else 'قبولی‌های دیگر'} منتقل شد.")
    return redirect("honorees_manage")


@require_POST
@login_required
def honoree_delete(request: HttpRequest, honoree_id: int):
    _require(request)
    honoree = get_object_or_404(Honoree, pk=honoree_id)
    audit(request, "honoree.deleted", "Honoree", honoree)
    honoree.delete()
    messages.success(request, "قبولی از لندینگ حذف شد.")
    return redirect("honorees_manage")
