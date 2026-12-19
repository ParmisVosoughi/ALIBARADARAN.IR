import uuid

import django.db.models.deletion
from django.db import migrations, models

from platform_core.migrations._idempotent import IfMissing


class Migration(migrations.Migration):

    dependencies = [
        ("platform_core", "0025_seminarregistration"),
    ]

    operations = [
        IfMissing(migrations.AddField(
            model_name="seminar",
            name="test",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                related_name="seminars", to="platform_core.test",
            ),
        )),
        IfMissing(migrations.AddField(
            model_name="seminar",
            name="test_enabled",
            field=models.BooleanField(default=False),
        )),
        IfMissing(migrations.CreateModel(
            name="SeminarAttempt",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("public_id", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("execution_snapshot", models.JSONField(default=dict)),
                ("responses", models.JSONField(blank=True, default=dict)),
                ("submitted_at", models.DateTimeField(blank=True, null=True)),
                ("total_score", models.IntegerField(blank=True, null=True)),
                ("subscale_scores", models.JSONField(blank=True, default=list)),
                ("registration", models.OneToOneField(
                    on_delete=django.db.models.deletion.CASCADE, related_name="test_attempt",
                    to="platform_core.seminarregistration",
                )),
                ("test_version", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT, related_name="seminar_attempts",
                    to="platform_core.testversion",
                )),
            ],
        )),
    ]
