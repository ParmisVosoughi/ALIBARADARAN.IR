from django.db import migrations, models


class Migration(migrations.Migration):
    """هر فایلِ سوال/پاسخ‌نامه می‌تواند به یک درس مشخص تعلق داشته باشد (۰ = کل آزمون)."""

    dependencies = [
        ("platform_core", "0054_page_guides"),
    ]

    operations = [
        migrations.AddField(
            model_name="uploadedexamfile",
            name="section",
            field=models.PositiveSmallIntegerField(default=0, help_text="1-based lesson index this file belongs to; 0 = the whole exam"),
        ),
    ]
