from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("platform_core", "0041_seminar_auto_sms")]

    operations = [
        migrations.AddField(
            model_name="userprofile", name="panel",
            field=models.CharField(blank=True, default="", max_length=20),
        ),
    ]
