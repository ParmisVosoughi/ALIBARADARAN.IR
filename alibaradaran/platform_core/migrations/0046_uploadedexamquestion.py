import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("platform_core", "0045_uploadedexam")]

    operations = [
        migrations.CreateModel(
            name="UploadedExamQuestion",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("public_id", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("number", models.PositiveSmallIntegerField()),
                ("text", models.TextField(max_length=4000)),
                ("options", models.JSONField(default=list, help_text="List of option strings (2..6)")),
                ("correct", models.PositiveSmallIntegerField(default=0, help_text="1-based correct option; 0 = void question")),
                ("exam", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="questions", to="platform_core.uploadedexam")),
            ],
            options={
                "ordering": ["number"],
                "constraints": [models.UniqueConstraint(fields=("exam", "number"), name="unique_uploaded_exam_question_no")],
            },
        ),
    ]
