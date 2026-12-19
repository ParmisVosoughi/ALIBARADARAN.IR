from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("platform_core", "0029_remove_workshop")]

    operations = [
        migrations.AddField("studyplanitem", "reported_correct_count", models.PositiveIntegerField(blank=True, null=True)),
        migrations.AddField("studyplanitem", "reported_wrong_count", models.PositiveIntegerField(blank=True, null=True)),
        migrations.AddField("studyplanitem", "reported_blank_count", models.PositiveIntegerField(blank=True, null=True)),
        migrations.AddField("studyplanitem", "study_quality", models.CharField(blank=True, default="", max_length=12)),
    ]
