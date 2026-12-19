"""کدهای تخفیف من: همهٔ نقش‌ها جز دانش‌آموز؛ کد پیش‌فرض ۱۰۰٪ + افزودن/ویرایش/حذف کد."""
import re

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from platform_core.discount import ensure_code
from platform_core.models import DiscountCode, User

_CODE_RE = re.compile(r"^[A-Z0-9][A-Z0-9_-]{2,39}$")
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def _guard(request: HttpRequest):
    if request.user.role == User.Role.STUDENT:
        raise PermissionDenied("Access denied")


def _clean(request: HttpRequest, current: DiscountCode | None):
    """(code, percent, error)"""
    code = (request.POST.get("code") or "").translate(_DIGITS).strip().upper().replace(" ", "-")
    raw = (request.POST.get("percent") or "").translate(_DIGITS).strip()
    if not _CODE_RE.match(code):
        return None, None, "کد باید ۳ تا ۴۰ نویسه (حروف لاتین، عدد، - و _) باشد."
    if not (raw.isdigit() and 1 <= int(raw) <= 100):
        return None, None, "درصد تخفیف باید عددی بین ۱ تا ۱۰۰ باشد."
    clash = DiscountCode.objects.filter(code=code)
    if current:
        clash = clash.exclude(pk=current.pk)
    if clash.exists():
        return None, None, "این کد قبلاً استفاده شده است؛ کد دیگری بنویسید."
    return code, int(raw), ""


@login_required
def discount_code(request: HttpRequest):
    _guard(request)
    ensure_code(request.user)  # کد پیش‌فرض اگر نبود ساخته می‌شود
    codes = DiscountCode.objects.filter(user=request.user)
    return render(request, "webui/discount_code.html", {"codes": codes, "active": "discount_code"})


@require_POST
@login_required
def discount_add(request: HttpRequest):
    _guard(request)
    code, pct, err = _clean(request, None)
    if err:
        messages.error(request, err)
    elif DiscountCode.objects.filter(user=request.user).count() >= 50:
        messages.error(request, "حداکثر ۵۰ کد می‌توانید داشته باشید.")
    else:
        DiscountCode.objects.create(user=request.user, code=code, percent=pct)
        messages.success(request, "کد تخفیف اضافه شد.")
    return redirect("discount_code")


@require_POST
@login_required
def discount_edit(request: HttpRequest, code_id: int):
    _guard(request)
    obj = get_object_or_404(DiscountCode, pk=code_id, user=request.user)
    code, pct, err = _clean(request, obj)
    if err:
        messages.error(request, err)
    else:
        obj.code, obj.percent = code, pct
        obj.save(update_fields=["code", "percent", "updated_at"])
        messages.success(request, "کد تخفیف ذخیره شد.")
    return redirect("discount_code")


@require_POST
@login_required
def discount_delete(request: HttpRequest, code_id: int):
    _guard(request)
    obj = get_object_or_404(DiscountCode, pk=code_id, user=request.user)
    if obj.is_default:
        messages.error(request, "کد پیش‌فرض حذف نمی‌شود؛ فقط می‌توانید ویرایشش کنید.")
    else:
        obj.delete()
        messages.success(request, "کد حذف شد.")
    return redirect("discount_code")
