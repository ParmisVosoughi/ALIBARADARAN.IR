import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("platform_core", "0043_sms_approval"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ChatMessage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("public_id", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("body", models.TextField(max_length=2000)),
                ("read_at", models.DateTimeField(blank=True, null=True)),
                ("organization", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="chat_messages", to="platform_core.organization")),
                ("recipient", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="chat_received", to=settings.AUTH_USER_MODEL)),
                ("sender", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="chat_sent", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "verbose_name": "پیام چت",
                "verbose_name_plural": "پیام‌های چت",
                "ordering": ["id"],
                "indexes": [
                    models.Index(fields=["sender", "recipient", "id"], name="platform_co_sender__c1_idx"),
                    models.Index(fields=["recipient", "read_at"], name="platform_co_recipie_c2_idx"),
                ],
            },
        ),
    ]
