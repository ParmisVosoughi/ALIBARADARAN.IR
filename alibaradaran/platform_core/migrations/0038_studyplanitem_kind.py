from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("platform_core", "0037_studyplanitem_study_type")]

    operations = [
        migrations.AddField(
            "studyplanitem", "kind",
            models.CharField(choices=[("study", "مطالعه"), ("night_quiz", "کوییز شبانه")], default="study", max_length=12),
        ),
    ]
