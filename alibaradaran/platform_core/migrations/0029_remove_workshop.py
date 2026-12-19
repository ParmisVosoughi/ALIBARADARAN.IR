"""حذف کامل قابلیت ورکشاپ: جدول‌های ثبت‌نام/آزمون ورکشاپ و فیلد «دسترسی ورکشاپ» پروفایل.

توجه: این مهاجرت داده‌های ثبت‌نام و نتیجهٔ آزمون DISC ورکشاپ را برای همیشه پاک می‌کند.
قبل از اجرا روی سرور از دیتابیس بکاپ بگیرید.
"""
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("platform_core", "0028_seminarregistration_exam_completed_default"),
    ]

    operations = [
        migrations.RemoveField(model_name="userprofile", name="workshop_access"),
        migrations.DeleteModel(name="WorkshopAttempt"),
        migrations.DeleteModel(name="WorkshopRegistration"),
    ]
