from django.db import migrations, models


def forwards(apps, schema_editor):
    # ثبت‌نام‌های قبلی پیامک نگرفته‌اند و نباید به‌صورت ناگهانی پیامک بگیرند
    Reg = apps.get_model("conference", "ConferenceRegistration")
    from django.utils import timezone
    Reg.objects.filter(is_lead=True).update(sms_sent_at=timezone.now())


class Migration(migrations.Migration):
    dependencies = [("conference", "0003_payment_status_receipt")]

    operations = [
        migrations.AddField(model_name="conferenceregistration", name="sms_sent_at", field=models.DateTimeField(blank=True, null=True, help_text="When the registration SMS (ticket link) was sent; set on the lead row")),
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
