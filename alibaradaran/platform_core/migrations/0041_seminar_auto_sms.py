from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("platform_core", "0040_userprofile_field_of_study")]

    operations = [
        migrations.AddField(
            model_name="seminar", name="sms_auto",
            field=models.JSONField(blank=True, default=dict),
        ),
        migrations.AddField(
            model_name="seminarregistration", name="sms_sent",
            field=models.JSONField(blank=True, default=list),
        ),
    ]
