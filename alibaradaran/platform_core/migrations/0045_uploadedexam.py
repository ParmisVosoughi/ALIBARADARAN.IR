import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def _base():
    return [
        ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
        ("public_id", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
        ("created_at", models.DateTimeField(auto_now_add=True)),
        ("updated_at", models.DateTimeField(auto_now=True)),
    ]


class Migration(migrations.Migration):

    dependencies = [
        ("platform_core", "0044_chatmessage"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="UploadedExam",
            fields=_base() + [
                ("title", models.CharField(blank=True, max_length=200)),
                ("course_name", models.CharField(blank=True, max_length=160)),
                ("status", models.CharField(choices=[("DRAFT", "پیش‌نویس"), ("ACTIVE", "فعال"), ("ARCHIVED", "بایگانی‌شده")], default="DRAFT", max_length=10)),
                ("question_count", models.PositiveSmallIntegerField(default=0)),
                ("choice_count", models.PositiveSmallIntegerField(default=4)),
                ("answer_key", models.JSONField(blank=True, default=list, help_text="Correct choice (1..choice_count) per question; 0 = question is void")),
                ("negative_score", models.BooleanField(default=False)),
                ("exam_minutes", models.PositiveSmallIntegerField(default=60)),
                ("starts_at", models.DateTimeField(blank=True, null=True)),
                ("ends_at", models.DateTimeField(blank=True, null=True)),
                ("show_answers", models.BooleanField(default=True, help_text="After finishing, the student sees the key and the uploaded solution files")),
                ("counselor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="uploaded_exams", to=settings.AUTH_USER_MODEL)),
                ("organization", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="uploaded_exams", to="platform_core.organization")),
            ],
            options={
                "ordering": ["-created_at", "-id"],
                "indexes": [models.Index(fields=["organization", "counselor", "status"], name="platform_co_ue_org_cn_st_idx")],
            },
        ),
        migrations.CreateModel(
            name="UploadedExamFile",
            fields=_base() + [
                ("kind", models.CharField(choices=[("QUESTIONS", "سوالات"), ("ANSWERS", "پاسخ‌نامه")], max_length=10)),
                ("position", models.PositiveSmallIntegerField(default=0)),
                ("stored_name", models.CharField(max_length=80)),
                ("original_name", models.CharField(blank=True, max_length=200)),
                ("content_type", models.CharField(max_length=40)),
                ("exam", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="files", to="platform_core.uploadedexam")),
            ],
            options={"ordering": ["kind", "position", "id"]},
        ),
        migrations.CreateModel(
            name="UploadedExamAssignment",
            fields=_base() + [
                ("status", models.CharField(choices=[("ASSIGNED", "شروع‌نشده"), ("STARTED", "در حال برگزاری"), ("COMPLETED", "پایان‌یافته")], default="ASSIGNED", max_length=10)),
                ("started_at", models.DateTimeField(blank=True, null=True)),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
                ("answers", models.JSONField(blank=True, default=dict, help_text="{question_number: chosen_option}")),
                ("correct_count", models.PositiveSmallIntegerField(default=0)),
                ("wrong_count", models.PositiveSmallIntegerField(default=0)),
                ("blank_count", models.PositiveSmallIntegerField(default=0)),
                ("score", models.FloatField(blank=True, null=True, help_text="Percent, may be negative with negative marking")),
                ("exam", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="assignments", to="platform_core.uploadedexam")),
                ("student", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="uploaded_exam_assignments", to="platform_core.studentprofile")),
            ],
            options={
                "ordering": ["-created_at", "-id"],
                "indexes": [models.Index(fields=["student", "status"], name="platform_co_uea_st_status_idx")],
                "constraints": [models.UniqueConstraint(fields=("exam", "student"), name="unique_uploaded_exam_student")],
            },
        ),
    ]
