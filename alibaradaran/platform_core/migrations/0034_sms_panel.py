import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("platform_core", "0033_storedfile"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="userprofile",
            name="sms_access",
            field=models.BooleanField(default=False, help_text="Counselors/supervisors: may send SMS to their students from the SMS panel (granted by the technical admin)"),
        ),
        migrations.CreateModel(
            name="SmsMessage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("public_id", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("sender_name", models.CharField(blank=True, max_length=200)),
                ("body", models.TextField()),
                ("segments", models.PositiveSmallIntegerField(default=1)),
                ("provider", models.CharField(blank=True, max_length=30)),
                ("total_count", models.PositiveIntegerField(default=0)),
                ("sent_count", models.PositiveIntegerField(default=0)),
                ("failed_count", models.PositiveIntegerField(default=0)),
                ("organization", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="sms_messages", to="platform_core.organization")),
                ("sender", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="sms_sent", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-created_at", "-id"]},
        ),
        migrations.CreateModel(
            name="SmsRecipient",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(blank=True, max_length=200)),
                ("phone", models.CharField(blank=True, max_length=64)),
                ("status", models.CharField(choices=[("SENT", "ارسال شد"), ("FAILED", "ناموفق")], default="SENT", max_length=12)),
                ("error", models.CharField(blank=True, max_length=300)),
                ("provider_message_id", models.CharField(blank=True, max_length=64)),
                ("message", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="recipients", to="platform_core.smsmessage")),
                ("student", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="sms_received", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["id"]},
        ),
    ]
