from django.db import migrations, models


class Migration(migrations.Migration):
    """تیک اجباری/اختیاری بودن فیش واریزی و آزمون برای ثبت‌نام‌کننده."""

    dependencies = [("platform_core", "0048_uploadedexamquestion_image_name")]

    operations = [
        migrations.AddField("seminar", "receipt_required", models.BooleanField(default=False)),
        migrations.AddField("seminar", "test_required", models.BooleanField(default=False)),
    ]
