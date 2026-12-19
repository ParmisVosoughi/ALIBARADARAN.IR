from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("platform_core", "0036_academic_quiz")]

    operations = [
        migrations.AddField(
            "studyplanitem", "study_type",
            models.CharField(blank=True, default="", help_text="How the student studied (reported by the student)", max_length=12),
        ),
    ]
