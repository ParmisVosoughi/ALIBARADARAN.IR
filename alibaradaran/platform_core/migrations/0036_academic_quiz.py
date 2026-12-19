import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("platform_core", "0035_consultation_session"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="AcademicQuiz",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("public_id", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("title", models.CharField(max_length=200)),
                ("exam_code", models.CharField(help_text="Exam code returned by quiz24 createOnlineExam", max_length=32)),
                ("grade_id", models.PositiveIntegerField()),
                ("grade_name", models.CharField(blank=True, max_length=120)),
                ("course_id", models.PositiveIntegerField()),
                ("course_name", models.CharField(blank=True, max_length=160)),
                ("scope_text", models.CharField(blank=True, help_text="Human-readable chapters/topics summary", max_length=500)),
                ("easy_count", models.PositiveSmallIntegerField(default=0)),
                ("medium_count", models.PositiveSmallIntegerField(default=0)),
                ("hard_count", models.PositiveSmallIntegerField(default=0)),
                ("very_hard_count", models.PositiveSmallIntegerField(default=0)),
                ("exam_minutes", models.PositiveSmallIntegerField(default=30)),
                ("negative_score", models.BooleanField(default=False)),
                ("starts_at", models.DateTimeField(blank=True, null=True)),
                ("ends_at", models.DateTimeField(blank=True, null=True)),
                ("status", models.CharField(choices=[("ACTIVE", "فعال"), ("ARCHIVED", "بایگانی‌شده")], default="ACTIVE", max_length=10)),
                ("counselor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="academic_quizzes", to=settings.AUTH_USER_MODEL)),
                ("organization", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="academic_quizzes", to="platform_core.organization")),
            ],
            options={
                "ordering": ["-created_at", "-id"],
                "indexes": [models.Index(fields=["organization", "counselor", "status"], name="platform_co_aq_org_cn_st_idx")],
            },
        ),
        migrations.CreateModel(
            name="AcademicQuizAssignment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("public_id", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("status", models.CharField(choices=[("ASSIGNED", "شروع‌نشده"), ("STARTED", "در حال برگزاری"), ("COMPLETED", "پایان‌یافته")], default="ASSIGNED", max_length=10)),
                ("started_at", models.DateTimeField(blank=True, null=True)),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
                ("score", models.FloatField(blank=True, null=True)),
                ("result", models.JSONField(blank=True, help_text="Last karname payload fetched from quiz24", null=True)),
                ("synced_at", models.DateTimeField(blank=True, null=True)),
                ("quiz", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="assignments", to="platform_core.academicquiz")),
                ("student", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="academic_quiz_assignments", to="platform_core.studentprofile")),
            ],
            options={
                "ordering": ["-created_at", "-id"],
                "indexes": [models.Index(fields=["student", "status"], name="platform_co_aqa_st_status_idx")],
                "constraints": [models.UniqueConstraint(fields=("quiz", "student"), name="unique_academic_quiz_student")],
            },
        ),
    ]
