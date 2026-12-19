from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("platform_core", "0003_alter_user_options_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="last_seen",
            field=models.DateTimeField(null=True, blank=True, help_text="Updated on each authenticated request; used to derive online/offline status."),
        ),
    ]
