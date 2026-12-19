import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from platform_core.discount import unique_code


def backfill(apps, schema_editor):
    User = apps.get_model("platform_core", "User")
    Code = apps.get_model("platform_core", "DiscountCode")
    taken = set(Code.objects.values_list("code", flat=True))
    have = set(Code.objects.values_list("user_id", flat=True))
    for u in User.objects.exclude(role="STUDENT").order_by("id"):
        if u.pk in have:
            continue
        code = unique_code(u.name, taken, f"USER{u.pk}")
        taken.add(code)
        Code.objects.create(user=u, code=code)


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0055_uploadedexamfile_section"),
    ]

    operations = [
        migrations.AddField(
            model_name="seminar",
            name="kind",
            field=models.CharField(choices=[("seminar", "سمینار"), ("conference", "همایش")], default="seminar", max_length=12),
        ),
        migrations.CreateModel(
            name="DiscountCode",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("public_id", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("code", models.CharField(max_length=80, unique=True)),
                ("user", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="discount_code", to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.RunPython(backfill, migrations.RunPython.noop),
    ]
