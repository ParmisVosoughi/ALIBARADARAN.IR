import uuid

from django.db import migrations, models


class Migration(migrations.Migration):
    """قبولی‌های لندینگ (قابل مدیریت از پنل مدیر)."""

    dependencies = [
        ("platform_core", "0051_move_blobs_and_chats_to_files"),
    ]

    operations = [
        migrations.CreateModel(
            name="Honoree",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("public_id", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("name", models.CharField(max_length=120)),
                ("major", models.CharField(blank=True, max_length=200)),
                ("in_cylinder", models.BooleanField(default=True)),
                ("position", models.PositiveIntegerField(default=1)),
            ],
            options={"ordering": ["position", "id"]},
        ),
    ]
