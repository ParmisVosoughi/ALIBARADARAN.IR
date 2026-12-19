"""نوع پنل مشاور.

مشاوری که مدیر فنی به یک «پنل» دیگر منتقل می‌کند، نقشش همچنان COUNSELOR است؛ یعنی همهٔ
قابلیت‌ها، دسترسی‌ها و قواعد مشاور (دانش‌آموزان، برنامه، آزمون، سمینار، پیامک، …) بدون
هیچ تغییری کار می‌کند و فقط ظاهر/صفحات پنل او با قالب‌های مخصوص آن پنل ساخته می‌شود.
(`UserProfile.panel`؛ خالی = پنل استاندارد)

برای افزودن یک پنل تازه: کلید و نام فارسی را در PANELS بنویسید، قالب‌های مخصوص را با
پسوند کلید بسازید (مثل counselor_home_<key>.html) و در `template_for` معرفی کنید.
"""
from __future__ import annotations

from platform_core.models import User, UserProfile

STANDARD = ""
PANELS = {
    STANDARD: "پنل استاندارد مشاور",
    "alt": "پنل ویژه (تأییدکنندهٔ پیامک)",  # نام موقت؛ نام نهایی را بعداً تعیین کنید
}


def panel_key_for(user) -> str:
    """کلید پنل کاربر؛ برای هر نقشی غیر از مشاور همیشه پنل استاندارد."""
    if not getattr(user, "is_authenticated", False) or user.role != User.Role.COUNSELOR:
        return STANDARD
    from platform_core.permissions import profile_extra_for
    extra = profile_extra_for(user)
    key = (extra.panel if extra else "") or STANDARD
    return key if key in PANELS else STANDARD


def template_for(user, base: str) -> str:
    """نام قالب مخصوص پنل کاربر؛ اگر نسخهٔ اختصاصی وجود نداشته باشد همان قالب استاندارد.

    مثال: template_for(user, "counselor_home") → "webui/counselor_home_alt.html" یا "webui/counselor_home.html"
    """
    from django.template.loader import select_template
    key = panel_key_for(user)
    names = ([f"webui/{base}_{key}.html"] if key else []) + [f"webui/{base}.html"]
    return select_template(names).template.name
