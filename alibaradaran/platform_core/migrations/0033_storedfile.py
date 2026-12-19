from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("platform_core", "0032_teammember"),
    ]

    operations = [
        migrations.CreateModel(
            name="StoredFile",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("path", models.CharField(help_text="Path relative to MEDIA_ROOT", max_length=300, unique=True)),
                ("content", models.BinaryField()),
                ("content_type", models.CharField(default="image/jpeg", max_length=80)),
                ("size", models.PositiveIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
        ),
    ]
