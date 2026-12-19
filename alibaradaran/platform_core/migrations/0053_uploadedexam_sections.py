from django.db import migrations, models


class Migration(migrations.Migration):
    """چند درس در یک آزمون درسی."""

    dependencies = [
        ("platform_core", "0052_honoree"),
    ]

    operations = [
        migrations.AddField(
            model_name="uploadedexam",
            name="sections",
            field=models.JSONField(blank=True, default=list, help_text='Lessons inside one exam, in question order: [{"name": "ریاضی", "count": 20}, ...]; empty = single lesson'),
        ),
    ]
