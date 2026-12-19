import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("platform_core", "0022_userprofile_workshop_access"),
    ]

    operations = [
        migrations.AddField(
            model_name="userprofile",
            name="seminar_access",
            field=models.BooleanField(default=False, help_text="Counselors/supervisors: may add and manage seminars (granted by the technical admin)"),
        ),
        migrations.CreateModel(
            name="Seminar",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("public_id", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("title", models.CharField(max_length=200)),
                ("description", models.TextField(max_length=1000)),
                ("speaker", models.CharField(max_length=200)),
                ("grades", models.CharField(blank=True, help_text="Comma separated grade names", max_length=200)),
                ("event_date", models.DateField()),
                ("start_time", models.TimeField()),
                ("end_time", models.TimeField()),
                ("mode", models.CharField(choices=[("in_person", "حضوری"), ("online", "آنلاین")], default="in_person", max_length=10)),
                ("location", models.CharField(max_length=300)),
                ("capacity", models.PositiveIntegerField(default=50)),
                ("registration_deadline", models.DateField(blank=True, null=True)),
                ("poster", models.CharField(blank=True, help_text="File name inside MEDIA_ROOT/seminars", max_length=120)),
                ("form_fields", models.JSONField(blank=True, default=list)),
                ("status", models.CharField(choices=[("draft", "پیش‌نویس"), ("published", "منتشرشده")], default="draft", max_length=12)),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="seminars_created", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-event_date", "-created_at"]},
        ),
    ]
