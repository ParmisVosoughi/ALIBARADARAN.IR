import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("platform_core", "0034_sms_panel"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ConsultationSession",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("public_id", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("scheduled_at", models.DateTimeField()),
                ("duration_minutes", models.PositiveSmallIntegerField(default=45)),
                ("status", models.CharField(choices=[("SCHEDULED", "برنامه‌ریزی‌شده"), ("HELD", "برگزار شد"), ("CANCELLED", "لغو شد")], default="SCHEDULED", max_length=12)),
                ("summary", models.TextField(blank=True, default="")),
                ("strengths", models.TextField(blank=True, default="")),
                ("challenges", models.TextField(blank=True, default="")),
                ("next_goals", models.TextField(blank=True, default="")),
                ("follow_up_actions", models.TextField(blank=True, default="")),
                ("private_note", models.TextField(blank=True, default="", help_text="Counselor-only note, never shown to the student")),
                ("share_with_student", models.BooleanField(default=False)),
                ("reported_at", models.DateTimeField(blank=True, help_text="When the session report was first saved", null=True)),
                ("counselor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="consultation_sessions", to=settings.AUTH_USER_MODEL)),
                ("organization", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="consultation_sessions", to="platform_core.organization")),
                ("student", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="consultation_sessions", to="platform_core.studentprofile")),
            ],
            options={
                "ordering": ["-scheduled_at", "-id"],
                "indexes": [
                    models.Index(fields=["organization", "counselor", "scheduled_at"], name="platform_co_organiz_8a1f0c_idx"),
                    models.Index(fields=["student", "scheduled_at"], name="platform_co_student_5d2e7b_idx"),
                ],
            },
        ),
    ]
