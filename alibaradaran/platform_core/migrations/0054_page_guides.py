import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    """راهنمای آموزشی صفحه‌ها (قابل مدیریت از پنل مدیر)."""

    dependencies = [
        ("platform_core", "0053_uploadedexam_sections"),
    ]

    operations = [
        migrations.CreateModel(
            name="PageGuide",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("public_id", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("title", models.CharField(max_length=200)),
                ("path", models.CharField(db_index=True, max_length=200)),
                ("roles", models.JSONField(blank=True, default=list)),
                ("is_active", models.BooleanField(default=True)),
                ("auto_show", models.BooleanField(default=True, help_text="بار اول ورود خودکار نمایش داده شود")),
                ("version", models.PositiveIntegerField(default=1)),
                ("position", models.PositiveIntegerField(default=1)),
            ],
            options={"ordering": ["position", "id"]},
        ),
        migrations.CreateModel(
            name="PageGuideStep",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("public_id", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("position", models.PositiveIntegerField(default=1)),
                ("title", models.CharField(blank=True, max_length=120)),
                ("body", models.TextField()),
                ("target", models.CharField(blank=True, help_text="انتخابگر CSS بخشی از صفحه که باید هایلایت شود (اختیاری)", max_length=200)),
                ("guide", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="steps", to="platform_core.pageguide")),
            ],
            options={"ordering": ["position", "id"]},
        ),
        migrations.CreateModel(
            name="PageGuideSeen",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("public_id", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("version", models.PositiveIntegerField(default=1)),
                ("guide", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="seen", to="platform_core.pageguide")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="guides_seen", to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.AddConstraint(
            model_name="pageguideseen",
            constraint=models.UniqueConstraint(fields=("guide", "user"), name="uniq_guide_seen_user"),
        ),
    ]
