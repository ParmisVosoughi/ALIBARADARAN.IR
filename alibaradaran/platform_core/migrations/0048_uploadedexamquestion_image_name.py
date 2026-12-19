from django.db import migrations, models


class Migration(migrations.Migration):
    """حالت تصویری «آزمون از روی فایل»: هر سوال می‌تواند یک تصویر برش‌خورده از صفحهٔ PDF باشد."""

    dependencies = [("platform_core", "0047_seminar_optional_fields")]

    operations = [
        migrations.AddField(
            "uploadedexamquestion",
            "image_name",
            models.CharField(blank=True, max_length=80, help_text="Cropped question image (image mode); options are then just numbered labels"),
        ),
    ]
