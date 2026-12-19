# ذخیرهٔ فایلی به‌جای دیتابیس

| داده | کجا ذخیره می‌شود | قبلاً |
|---|---|---|
| عکس پروفایل، کاور دوره، پوستر/کارت/فیش سمینار، عکس تیم، فایل و برش آزمون‌های آپلودی | `MEDIA_ROOT/...` (فقط فایل) | فایل + یک کپی BLOB در جدول `StoredFile` |
| ویدیوهای دوره | `MEDIA_ROOT/courses/videos` | همین (دیتابیس نبود) |
| چت مشاور ↔ دانش‌آموز / ناظر | `DATA_ROOT/chat/dm/<a>-<b>.jsonl` + `.meta.json` | جدول `ChatMessage` |
| تیکت‌ها و پیام‌های پشتیبانی | `DATA_ROOT/support/tickets/<id>.json` | جدول‌های `SupportTicket/SupportMessage` |

* `DATA_ROOT` پیش‌فرض `<پروژه>/datastore` است؛ در Docker روی volume `datastore_data` می‌رود.
  در سرور واقعی بهتر است بیرون از پوشهٔ پروژه باشد: `DATA_ROOT=/var/lib/academy-data` و `MEDIA_ROOT=/var/lib/academy-media`.
* **پشتیبان‌گیری:** از هر دو پوشهٔ `MEDIA_ROOT` و `DATA_ROOT` کنار پشتیبان دیتابیس نسخه بگیرید.
* **مهاجرت خودکار:** migration شمارهٔ `0051` با `python manage.py migrate` اجرا می‌شود؛ ابتدا چت‌ها، تیکت‌ها و
  عکس‌های داخل دیتابیس را به فایل منتقل می‌کند و فقط بعد از موفقیت، جدول‌های قدیمی را حذف می‌کند.
  اگر پوشه قابل‌نوشتن نباشد کل migration برمی‌گردد و چیزی از بین نمی‌رود.
* `python manage.py check_media` مسیر و سلامت هر دو پوشه را نشان می‌دهد.
* دستور `sync_media_to_db` حذف شد (دیگر چیزی در دیتابیس کپی نمی‌شود).
