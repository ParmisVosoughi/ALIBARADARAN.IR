from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("platform_core", "0004_user_last_seen"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="plain_password",
            field=models.CharField(blank=True, help_text="Admin-visible plain password (Admin panel only)", max_length=256),
        ),
    ]
