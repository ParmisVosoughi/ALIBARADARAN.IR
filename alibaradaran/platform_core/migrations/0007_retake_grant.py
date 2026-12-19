"""Add RetakeGrant: a one-time, explicitly-authorized permission that lets a
student attempt an already-submitted assessment again.

Granting a retake never mutates the original TestAttempt/ScoreResult; using
the grant always creates a brand-new TestAttempt, and the grant is marked
used at that point so it cannot be reused. Without an active grant,
platform_core.services.start_attempt refuses to create a further attempt for
an assignment that already has a submitted one -- this is also what closes
the duplicate-submission hole where a retried/duplicated request against an
already-submitted assignment used to silently create a second attempt.
"""
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):

    dependencies = [
        ("platform_core", "0006_user_role_supervisor_manager"),
    ]

    operations = [
        migrations.CreateModel(
            name="RetakeGrant",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("public_id", models.UUIDField(default=__import__("uuid").uuid4, editable=False, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("granted_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("reason", models.TextField(blank=True)),
                ("used_at", models.DateTimeField(blank=True, null=True)),
                ("granted_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="granted_retake_grants", to=settings.AUTH_USER_MODEL)),
                ("organization", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="retake_grants", to="platform_core.organization")),
                ("source_assignment", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="retake_grants", to="platform_core.testassignment")),
                ("student", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="retake_grants", to="platform_core.studentprofile")),
                ("test_version", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="retake_grants", to="platform_core.testversion")),
                ("used_attempt", models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="consumed_retake_grant", to="platform_core.testattempt")),
            ],
            options={
                "abstract": False,
            },
        ),
        migrations.AddIndex(
            model_name="retakegrant",
            index=models.Index(fields=["organization", "student", "test_version", "used_at"], name="retakegrant_scope_idx"),
        ),
        migrations.AddConstraint(
            model_name="retakegrant",
            constraint=models.UniqueConstraint(
                condition=models.Q(("used_at__isnull", True)),
                fields=("student", "test_version"),
                name="one_active_retake_grant_per_student_version",
            ),
        ),
    ]
