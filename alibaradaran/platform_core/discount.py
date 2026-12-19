"""کد تخفیف کاربران غیر دانش‌آموز: از نام کاربر ساخته می‌شود (حروف لاتین، یکتا) و در دیتابیس ذخیره می‌شود."""
import re

_FA = {
    "ا": "a", "آ": "a", "ب": "b", "پ": "p", "ت": "t", "ث": "s", "ج": "j", "چ": "ch", "ح": "h", "خ": "kh",
    "د": "d", "ذ": "z", "ر": "r", "ز": "z", "ژ": "zh", "س": "s", "ش": "sh", "ص": "s", "ض": "z", "ط": "t",
    "ظ": "z", "ع": "a", "غ": "gh", "ف": "f", "ق": "gh", "ک": "k", "ك": "k", "گ": "g", "ل": "l", "م": "m",
    "ن": "n", "و": "v", "ه": "h", "ة": "h", "ی": "i", "ي": "i", "ئ": "i", "ء": "", "ؤ": "v", "أ": "a", "إ": "a",
}
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def base_code(name: str, fallback: str = "USER") -> str:
    text = (name or "").translate(_DIGITS)
    out = "".join(_FA.get(ch, ch) for ch in text.lower())
    out = re.sub(r"[^a-z0-9]+", "-", out).strip("-").upper()
    return (out or fallback)[:60]


def unique_code(name: str, taken, fallback: str = "USER") -> str:
    """taken: مجموعه (یا تابعِ بررسی) کدهای موجود؛ در صورت تکراری بودن پسوند عددی اضافه می‌شود."""
    exists = taken if callable(taken) else (lambda c: c in taken)
    base = base_code(name, fallback)
    code, n = base, 1
    while exists(code):
        n += 1
        code = f"{base}-{n}"
    return code


def ensure_code(user):
    """کد تخفیف کاربر را برمی‌گرداند و اگر نبود می‌سازد (دانش‌آموز: None)."""
    from django.db import IntegrityError, transaction
    from .models import DiscountCode, User

    if user.role == User.Role.STUDENT or not user.pk:
        return None
    existing = DiscountCode.objects.filter(user_id=user.pk).order_by("-is_default", "id").first()
    if existing:
        return existing
    for _ in range(5):
        code = unique_code(user.name, lambda c: DiscountCode.objects.filter(code=c).exists(), f"USER{user.pk}")
        try:
            with transaction.atomic():
                return DiscountCode.objects.create(user=user, code=code, percent=100, is_default=True)
        except IntegrityError:
            again = DiscountCode.objects.filter(user_id=user.pk).order_by("-is_default", "id").first()
            if again:
                return again
    return None
