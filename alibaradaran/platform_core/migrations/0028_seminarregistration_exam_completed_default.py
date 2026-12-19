"""رفع خطای «null value in column exam_completed violates not-null constraint» هنگام ثبت‌نام سمینار.

در دیتابیس سرور ستون ``exam_completed`` (NOT NULL و بدون مقدار پیش‌فرض) روی جدول ثبت‌نام سمینار وجود دارد که در
مدل فعلی نیست (از نسخهٔ قدیمی‌تر کد یا اعمال دستی مانده). چون مدل این ستون را نمی‌شناسد، INSERT آن را نمی‌فرستد و
دیتابیس خطا می‌دهد. این مهاجرت فقط اگر ستون وجود داشته باشد برایش پیش‌فرض ``false`` می‌گذارد (یا اگر بولین نبود
NOT NULL را برمی‌دارد). اگر ستون وجود نداشته باشد (مثل نصب تازه) هیچ کاری نمی‌کند و داده‌ای حذف نمی‌شود.
"""
from django.db import migrations

TABLE = "platform_core_seminarregistration"
COLUMN = "exam_completed"


def fix_column(apps, schema_editor):
    conn = schema_editor.connection
    if conn.vendor != "postgresql":
        return
    with conn.cursor() as cur:
        cur.execute(
            "SELECT data_type, is_nullable, column_default FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = %s AND column_name = %s",
            [TABLE, COLUMN],
        )
        row = cur.fetchone()
        if row is None:
            return
        data_type, is_nullable, column_default = row
        if is_nullable == "YES" or column_default is not None:
            return
        qn = conn.ops.quote_name
        if data_type == "boolean":
            cur.execute(f"ALTER TABLE {qn(TABLE)} ALTER COLUMN {qn(COLUMN)} SET DEFAULT false")
        else:
            cur.execute(f"ALTER TABLE {qn(TABLE)} ALTER COLUMN {qn(COLUMN)} DROP NOT NULL")


class Migration(migrations.Migration):

    dependencies = [
        ("platform_core", "0027_seminarregistration_identity"),
    ]

    operations = [
        migrations.RunPython(fix_column, migrations.RunPython.noop),
    ]
