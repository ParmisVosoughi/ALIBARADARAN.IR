from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("platform_core", "0039_studyplanitem_note")]

    operations = [
        migrations.AddField(
            "userprofile", "field_of_study",
            models.CharField(blank=True, default="", max_length=40, help_text="رشتهٔ تحصیلی دانش‌آموز (ریاضی، تجربی، انسانی، …)"),
            preserve_default=False,
        ),
    ]
