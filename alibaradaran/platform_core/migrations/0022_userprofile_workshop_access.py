from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("platform_core", "0021_workshop_attempt"),
    ]

    operations = [
        migrations.AddField(
            model_name="userprofile",
            name="workshop_access",
            field=models.BooleanField(default=False, help_text="Counselors/supervisors: may view, print and export the workshop registrations page (granted by the technical admin)"),
        ),
    ]
