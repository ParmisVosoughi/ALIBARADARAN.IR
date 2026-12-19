"""ابزارهای کوچک «آزمون از روی فایل»: تبدیل صفحه‌های PDF/عکس به تصویر سبک.

بدون وابستگی به Django. ``pymupdf`` فقط برای PDF لازم است (برای عکس‌ها فقط Pillow).
"""
from __future__ import annotations

import io
import re

FA = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
MAX_TEXT = 400_000
MAX_SIDE = 1800  # بزرگ‌ترین ضلع صفحهٔ نمایشی (پیکسل)


def clean(text: str) -> str:
    """مرتب‌سازی فاصله‌ها و حروف عربی؛ رقم‌ها دست‌نخورده می‌مانند."""
    text = (text or "")
    text = text.replace("‏", "").replace("‎", "").replace("\r", "\n").replace("ي", "ی").replace("ك", "ک")
    text = re.sub(r"[ \t ]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()[:MAX_TEXT]


def normalize(text: str) -> str:
    """مثل clean ولی با رقم لاتین؛ فقط برای تشخیص الگوها."""
    return clean(text).translate(FA)


# ------------------------------------------------------- page images (image mode)
def render_pages(data: bytes, content_type: str, dpi: int = 110, max_pages: int = 60) -> list[bytes]:
    """هر صفحهٔ PDF (یا خود عکس) را به JPEG سبک تبدیل می‌کند (برای نمایش سریع روی موبایل)."""
    out: list[bytes] = []
    if content_type == "application/pdf":
        import pymupdf
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            for page in list(doc)[:max_pages]:
                pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False)
                out.append(pix.tobytes("jpeg", jpg_quality=80))
        return out
    from PIL import Image, ImageOps
    with Image.open(io.BytesIO(data)) as im:
        if im.format == "JPEG":  # رمزگشایی JPEG مستقیم در اندازهٔ کوچک‌تر: رم و CPU خیلی کمتر (مهم روی هاست اشتراکی)
            im.draft("RGB", (MAX_SIDE, MAX_SIDE))
        im = ImageOps.exif_transpose(im).convert("RGB")
        if max(im.size) > MAX_SIDE:
            im.thumbnail((MAX_SIDE, MAX_SIDE))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=80, optimize=True, progressive=True)
        return [buf.getvalue()]
