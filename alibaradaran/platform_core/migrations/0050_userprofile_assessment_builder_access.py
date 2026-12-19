from django.db import migrations, models


class Migration(migrations.Migration):
    """دسترسی «ساخت آزمون روان‌شناختی» که مدیر فنی به هر کاربر کارمند می‌دهد."""

    dependencies = [("platform_core", "0049_seminar_receipt_test_required")]

    operations = [
        migrations.AddField("userprofile", "assessment_builder_access", models.BooleanField(default=False)),
    ]
