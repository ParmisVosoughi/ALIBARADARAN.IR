from django.db import migrations, models


def forwards(apps, schema_editor):
    Reg = apps.get_model("conference", "ConferenceRegistration")
    # ثبت‌نام‌های قبل از این نسخه بدون پرداخت انجام شده‌اند؛ تأییدشده در نظر گرفته می‌شوند
    Reg.objects.all().update(status="approved")
    seen = set()
    for pk, group in Reg.objects.exclude(group="").order_by("id").values_list("pk", "group"):
        if group in seen:
            Reg.objects.filter(pk=pk).update(is_lead=False)
        else:
            seen.add(group)


class Migration(migrations.Migration):
    dependencies = [("conference", "0002_multi_person_discount")]

    operations = [
        migrations.AddField(model_name="conferenceregistration", name="is_lead", field=models.BooleanField(default=True, help_text="First person of the order; owns the ticket/QR and the receipt")),
        migrations.AddField(model_name="conferenceregistration", name="status", field=models.CharField(choices=[("pending", "در انتظار تأیید"), ("approved", "تأییدشده"), ("rejected", "ردشده")], db_index=True, default="pending", max_length=10)),
        migrations.AddField(model_name="conferenceregistration", name="receipt", field=models.CharField(blank=True, help_text="File name inside MEDIA_ROOT/seminars/receipts", max_length=120)),
        migrations.RunPython(forwards, migrations.RunPython.noop),
        migrations.RemoveConstraint(model_name="conferenceregistration", name="uniq_conference_phone_name"),
        migrations.AddIndex(model_name="conferenceregistration", index=models.Index(fields=["seminar", "phone", "full_name"], name="conf_seminar_phone_name_idx")),
    ]
