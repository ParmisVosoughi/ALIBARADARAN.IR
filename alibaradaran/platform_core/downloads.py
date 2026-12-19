"""پاسخ دانلود برای فایل‌هایی که در حافظه (BytesIO) ساخته می‌شوند: PDF و Excel.

``FileResponse`` روی بعضی هاست‌ها (Passenger / LiteSpeed در cPanel) فایل را با ``wsgi.file_wrapper`` ارسال
می‌کند و برای BytesIO بدون ``fileno`` با خطای «Internal Error» می‌شکند، بدون اینکه صفحهٔ خطای خود Django
بیاید. این فایل‌ها کوچک‌اند، پس مستقیم با ``HttpResponse`` (بایت‌های کامل + Content-Length) می‌فرستیم.
"""
from __future__ import annotations

from django.http import HttpResponse
from django.utils.http import content_disposition_header


def download_response(buffer, filename: str, content_type: str) -> HttpResponse:
    data = buffer.getvalue() if hasattr(buffer, "getvalue") else buffer.read()
    response = HttpResponse(data, content_type=content_type)
    response["Content-Disposition"] = content_disposition_header(True, filename)
    response["Content-Length"] = str(len(data))
    return response
