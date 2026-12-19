import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("platform_core", "0024_seminar_fee"),
    ]

    operations = [
        migrations.CreateModel(
            name="SeminarRegistration",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("public_id", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("answers", models.JSONField(blank=True, default=list, help_text="[{label, value}]")),
                ("receipt", models.CharField(blank=True, help_text="File name inside MEDIA_ROOT/seminars/receipts", max_length=120)),
                ("status", models.CharField(choices=[("pending", "در انتظار تأیید"), ("approved", "تأییدشده"), ("rejected", "ردشده")], default="pending", max_length=10)),
                ("ip_address", models.GenericIPAddressField(blank=True, null=True)),
                ("seminar", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="registrations", to="platform_core.seminar")),
            ],
            options={"ordering": ["-created_at"]},
        ),
    ]
