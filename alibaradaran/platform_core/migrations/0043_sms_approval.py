import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("platform_core", "0042_userprofile_panel"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField("smsmessage", "approval_status", models.CharField(blank=True, default="", max_length=10)),
        migrations.AddField("smsmessage", "approved_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="sms_decided", to=settings.AUTH_USER_MODEL)),
        migrations.AddField("smsmessage", "approver_name", models.CharField(blank=True, max_length=200)),
        migrations.AddField("smsmessage", "decided_at", models.DateTimeField(blank=True, null=True)),
        migrations.AddField("smsmessage", "reject_reason", models.CharField(blank=True, max_length=300)),
        migrations.AlterField(
            "smsrecipient", "status",
            models.CharField(choices=[("SENT", "ارسال شد"), ("FAILED", "ناموفق"), ("PENDING", "در انتظار تأیید")], default="SENT", max_length=12),
        ),
    ]
