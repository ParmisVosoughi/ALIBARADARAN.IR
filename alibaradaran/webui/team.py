"""مدیریت کارت مشاورهای صفحهٔ معرفی (لندینگ): افزودن، ویرایش و حذف — مدیر فنی و مدیر ناظر."""
from __future__ import annotations

import io
import uuid
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Max
from django.http import FileResponse, Http404, HttpRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from platform_core.audit import audit, security_event
from platform_core.models import TeamMember, User

from .landing_data import get_team

PHOTO_MAX_BYTES = 8 * 1024 * 1024
_ROLES = (User.Role.TECH_ADMIN, User.Role.SUPERVISOR_MANAGER)


def _dir() -> Path:
    path = Path(settings.MEDIA_ROOT) / "team"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _unlink(name: str):
    if name and not name.startswith("img/"):
        try:
            (_dir() / Path(name).name).unlink()
        except OSError:
            pass


def _require(request: HttpRequest):
    u = request.user
    if u.role not in _ROLES or u.is_disabled:
        security_event(request, "ROLE_ACCESS_DENIED")
        raise PermissionDenied("Access denied")


def _save_photo(upload) -> str:
    from PIL import Image, ImageOps, UnidentifiedImageError

    if upload.size > PHOTO_MAX_BYTES:
        raise ValueError("حجم عکس نباید بیشتر از ۸ مگابایت باشد.")
    try:
        upload.seek(0)
        image = Image.open(upload)
        image.load()
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError):
        raise ValueError("این فایل یک عکس سالم نیست.")
    image = ImageOps.exif_transpose(image).convert("RGB")
    image = ImageOps.fit(image, (720, 954), Image.LANCZOS, centering=(0.5, 0.3))  # همان نسبت کارت‌های فعلی (۳۶۰×۴۷۷)
    name = f"{uuid.uuid4().hex}.jpg"
    buf = io.BytesIO()
    image.save(buf, "JPEG", quality=85, optimize=True)
    photo_path = _dir() / name
    photo_path.write_bytes(buf.getvalue())
    return name


def _form(request: HttpRequest) -> dict:
    extra = [ln.strip()[:200] for ln in request.POST.get("extra", "").splitlines() if ln.strip()][:12]
    return {"name": request.POST.get("name", "").strip()[:120], "role": request.POST.get("role", "").strip()[:160],
            "edu": request.POST.get("edu", "").strip()[:200], "extra": extra}


@login_required
def team_manage(request: HttpRequest):
    _require(request)
    get_team()  # ساخت اولیهٔ کارت‌ها از لیست پیش‌فرض در صورت خالی بودن
    return render(request, "webui/team_manage.html", {"members": TeamMember.objects.all(), "member": None, "form": {}, "errors": {}})


@login_required
def team_save(request: HttpRequest, member_id: int | None = None):
    _require(request)
    get_team()
    member = get_object_or_404(TeamMember, pk=member_id) if member_id else None
    if request.method != "POST":
        form = {"name": member.name, "role": member.role, "edu": member.edu, "extra": "\n".join(member.extra or [])} if member else {}
        return render(request, "webui/team_manage.html", {"members": TeamMember.objects.all(), "member": member, "form": form, "errors": {}})
    data, errors, new_photo = _form(request), {}, ""
    if not data["name"]:
        errors["name"] = "نام مشاور الزامی است."
    upload = request.FILES.get("photo")
    if member is None and not upload:
        errors["photo"] = "عکس مشاور را انتخاب کنید."
    if upload and not errors:
        try:
            new_photo = _save_photo(upload)
        except ValueError as exc:
            errors["photo"] = str(exc)
    if errors:
        _unlink(new_photo)
        messages.error(request, "لطفاً خطاهای فرم را اصلاح کنید.")
        form = dict(data, extra="\n".join(data["extra"]))
        return render(request, "webui/team_manage.html", {"members": TeamMember.objects.all(), "member": member, "form": form, "errors": errors})
    if member is None:
        pos = (TeamMember.objects.aggregate(m=Max("position"))["m"] or 0) + 1
        member = TeamMember.objects.create(photo=new_photo, position=pos, **data)
        audit(request, "team.created", "TeamMember", member)
        messages.success(request, "مشاور جدید به لندینگ اضافه شد.")
    else:
        if new_photo:
            _unlink(member.photo)
            member.photo = new_photo
        for k, v in data.items():
            setattr(member, k, v)
        member.save()
        audit(request, "team.updated", "TeamMember", member)
        messages.success(request, "کارت مشاور ذخیره شد.")
    return redirect("team_manage")


@require_POST
@login_required
def team_delete(request: HttpRequest, member_id: int):
    _require(request)
    member = get_object_or_404(TeamMember, pk=member_id)
    _unlink(member.photo)
    audit(request, "team.deleted", "TeamMember", member)
    member.delete()
    messages.success(request, "کارت مشاور حذف شد.")
    return redirect("team_manage")


@require_POST
@login_required
def team_move(request: HttpRequest, member_id: int):
    _require(request)
    rows = list(TeamMember.objects.all())
    i = next((n for n, m in enumerate(rows) if m.pk == member_id), None)
    if i is None:
        raise Http404()
    j = i - 1 if request.POST.get("dir") == "up" else i + 1
    if 0 <= j < len(rows):
        rows[i], rows[j] = rows[j], rows[i]
        for n, m in enumerate(rows, 1):
            if m.position != n:
                TeamMember.objects.filter(pk=m.pk).update(position=n)
    return redirect("team_manage")


def team_photo(request: HttpRequest, member_id: int):
    """عکس مشاور برای همه (لندینگ عمومی است)."""
    member = get_object_or_404(TeamMember, pk=member_id)
    path = _dir() / Path(member.photo or "x").name
    if not member.photo or member.photo.startswith("img/") or not path.is_file():
        raise Http404()
    response = FileResponse(open(path, "rb"), content_type="image/jpeg")
    response["Cache-Control"] = "public, max-age=300"
    response["X-Content-Type-Options"] = "nosniff"
    return response
