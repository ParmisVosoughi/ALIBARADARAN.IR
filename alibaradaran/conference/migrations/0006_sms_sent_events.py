from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("conference", "0005_extra_answers")]

    operations = [
        migrations.AddField(
            model_name="conferenceregistration",
            name="sms_sent",
            field=models.JSONField(blank=True, default=list, help_text="Auto-SMS events already sent for this order (lead row): registered / approved (+extra)"),
        ),
    ]
