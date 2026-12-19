import uuid

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("platform_core", "0031_courses"),
    ]

    operations = [
        migrations.CreateModel(
            name="TeamMember",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("public_id", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("name", models.CharField(max_length=120)),
                ("role", models.CharField(blank=True, max_length=160)),
                ("edu", models.CharField(blank=True, max_length=200)),
                ("extra", models.JSONField(blank=True, default=list)),
                ("photo", models.CharField(blank=True, max_length=120)),
                ("position", models.PositiveIntegerField(default=1)),
            ],
            options={"ordering": ["position", "id"]},
        ),
    ]
