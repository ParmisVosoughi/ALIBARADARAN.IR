"""پروفایل کاربر: عکس، نام، اطلاعات تحصیلی، هدف و تغییر رمز عبور.

عکس‌ها هرگز همان‌طور که آپلود شده‌اند ذخیره نمی‌شوند: با Pillow باز، چرخش EXIF
اعمال، مربع‌برش و کوچک می‌شوند و دوباره به‌صورت JPEG ساخته می‌شوند؛ پس هر
محتوای اضافه (متادیتا، GPS، کد پنهان) حذف می‌شود. فایل‌ها داخل MEDIA_ROOT/avatars
نگه‌داری و فقط از طریق یک view احرازهویت‌شده سرو می‌شوند.
"""
from __future__ import annotations

import io
import re
import secrets
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from platform_core.models import User, UserProfile

AVATAR_MAX_BYTES = 5 * 1024 * 1024
AVATAR_SIZE = 320
AVATAR_MAX_PIXELS = 40_000_000
AVATAR_FORMATS = {"JPEG", "PNG", "WEBP"}
GOAL_MAX_LEN = 300
NAME_MAX_LEN = 80
SCHOOL_MAX_LEN = 200

GRADE_CHOICES = [
    "هفتم", "هشتم", "نهم", "دهم", "یازدهم", "دوازدهم", "فارغ‌التحصیل / داوطلب کنکور",
]


FIELD_CHOICES = ["ریاضی", "تجربی", "انسانی", "هنر", "فنی‌وحرفه‌ای", "کاردانش"]


def student_label(grade: str, field: str) -> str:
    """«تجربی/دوازدهم» — the line shown under a student's avatar on cards."""
    return "/".join(part for part in ((field or "").strip(), (grade or "").strip()) if part)


class ProfileError(ValueError):
    """Raised with a user-facing Persian message."""


# ---------------------------------------------------------------- names
_WS = re.compile(r"\s+")


def clean_text(value: str) -> str:
    return _WS.sub(" ", (value or "").replace("\u200c\u200c", "\u200c")).strip()


def split_name(full_name: str) -> tuple[str, str]:
    """«امیرحسین رستمی» -> («امیرحسین», «رستمی»); the last word is the family name."""
    parts = clean_text(full_name).split(" ")
    if len(parts) <= 1:
        return (parts[0] if parts and parts[0] else ""), ""
    return " ".join(parts[:-1]), parts[-1]


def join_name(first: str, last: str) -> str:
    return clean_text(f"{clean_text(first)} {clean_text(last)}")


# ---------------------------------------------------------------- avatar
def avatar_dir() -> Path:
    path = Path(settings.MEDIA_ROOT) / "avatars"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_extra(user: User) -> UserProfile:
    extra, _ = UserProfile.objects.get_or_create(user=user)
    return extra


def avatar_file(extra: UserProfile | None) -> Path | None:
    if extra is None or not extra.avatar:
        return None
    # the stored value is a bare generated file name; never trust path parts
    path = avatar_dir() / Path(extra.avatar).name
    return path if path.is_file() else None


def avatar_url_for(user: User) -> str:
    from platform_core.permissions import profile_extra_for
    extra = profile_extra_for(user)
    if extra is None or not extra.avatar:
        return ""
    stamp = int(extra.avatar_updated_at.timestamp()) if extra.avatar_updated_at else 0
    return f"/profile/avatar/{user.id}?v={stamp}"


def _render_avatar(upload) -> bytes:
    from PIL import Image, ImageOps, UnidentifiedImageError

    if upload.size > AVATAR_MAX_BYTES:
        raise ProfileError("حجم عکس نباید بیشتر از ۵ مگابایت باشد.")
    try:
        upload.seek(0)
        probe = Image.open(upload)
        fmt = (probe.format or "").upper()
        if fmt not in AVATAR_FORMATS:
            raise ProfileError("فقط عکس با فرمت JPG، PNG یا WEBP قابل قبول است.")
        if probe.width * probe.height > AVATAR_MAX_PIXELS:
            raise ProfileError("ابعاد عکس بیش از حد بزرگ است.")
        probe.verify()
        upload.seek(0)
        image = Image.open(upload)
        image.load()
    except ProfileError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise ProfileError("این فایل یک عکس سالم نیست. عکس دیگری انتخاب کنید.")
    image = ImageOps.exif_transpose(image)
    if image.mode in ("RGBA", "LA", "P"):
        image = image.convert("RGBA")
        canvas = Image.new("RGB", image.size, (255, 255, 255))
        canvas.paste(image, mask=image.getchannel("A"))
        image = canvas
    else:
        image = image.convert("RGB")
    image = ImageOps.fit(image, (AVATAR_SIZE, AVATAR_SIZE), method=Image.LANCZOS, centering=(0.5, 0.4))
    out = io.BytesIO()
    image.save(out, format="JPEG", quality=88, optimize=True)
    return out.getvalue()


def delete_avatar_file(extra: UserProfile | None) -> None:
    if extra is None or not extra.avatar:
        return
    path = avatar_dir() / Path(extra.avatar).name
    try:
        path.unlink()
    except OSError:
        pass


def set_avatar(user: User, upload) -> UserProfile:
    data = _render_avatar(upload)
    extra = get_extra(user)
    name = f"{user.public_id.hex}-{secrets.token_hex(4)}.jpg"
    new_path = avatar_dir() / name
    new_path.write_bytes(data)
    delete_avatar_file(extra)
    extra.avatar = name
    extra.avatar_updated_at = timezone.now()
    extra.save(update_fields=["avatar", "avatar_updated_at", "updated_at"])
    return extra


def remove_avatar(user: User) -> bool:
    extra = UserProfile.objects.filter(user=user).first()
    if extra is None or not extra.avatar:
        return False
    delete_avatar_file(extra)
    extra.avatar = ""
    extra.avatar_updated_at = None
    extra.save(update_fields=["avatar", "avatar_updated_at", "updated_at"])
    return True


def can_view_avatar(viewer: User, owner: User) -> bool:
    """Owner always; staff of the same organization; students never see others."""
    if viewer.pk == owner.pk:
        return True
    if viewer.role == User.Role.STUDENT or viewer.is_disabled:
        return False
    return viewer.organization_id is not None and viewer.organization_id == owner.organization_id


# ---------------------------------------------------------------- completeness
def completeness(user: User, extra: UserProfile | None, student) -> dict:
    checks = [
        ("عکس پروفایل", bool(extra and extra.avatar)),
        ("نام", bool(clean_text(user.name))),
    ]
    if student is not None:
        checks += [
            ("مقطع تحصیلی", bool(student.grade_level)),
            ("مدرسه", bool(student.school_or_center)),
            ("هدف", bool(extra and extra.goal)),
        ]
    done = sum(1 for _, ok in checks if ok)
    missing = [label for label, ok in checks if not ok]
    percent = round(100 * done / len(checks))
    return {"percent": percent, "ring": int(round(percent / 10.0)) * 10, "done": done, "total": len(checks), "missing": missing}
