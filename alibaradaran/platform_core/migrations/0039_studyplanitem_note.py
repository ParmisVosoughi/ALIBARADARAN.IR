from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("platform_core", "0038_studyplanitem_kind")]

    operations = [
        migrations.AddField(
            "studyplanitem", "note",
            models.TextField(blank=True, default="", help_text="Counselor's free-text note for this part (shown to the student)"),
        ),
    ]
