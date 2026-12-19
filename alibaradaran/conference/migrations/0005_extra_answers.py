from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("conference", "0004_sms_sent_at")]

    operations = [
        migrations.AddField(model_name="conferenceregistration", name="extra_answers", field=models.JSONField(blank=True, default=list, help_text="[{label, value}] answers to organizer-defined extra fields")),
    ]
