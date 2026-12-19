"""Allow a TestAssignment to have multiple independent TestAttempt records.

Previously ``TestAttempt.assignment`` was a OneToOneField, so a student could
take an assigned assessment only once. This migration widens that relation to
a ForeignKey so an assignment can accumulate any number of attempts over
time, each with its own independent responses, score, and result. No existing
data is altered: every already-created attempt keeps its assignment link and
remains reachable through ``assignment.attempts``.
"""
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("platform_core", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="testattempt",
            name="assignment",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="attempts",
                to="platform_core.testassignment",
            ),
        ),
        migrations.AddIndex(
            model_name="testattempt",
            index=models.Index(
                fields=["assignment", "started_at"],
                name="testattempt_assignment_started_idx",
            ),
        ),
    ]
