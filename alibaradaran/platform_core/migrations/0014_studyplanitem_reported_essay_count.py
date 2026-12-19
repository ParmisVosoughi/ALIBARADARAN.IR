from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('platform_core', '0013_studyplanitem_reports_essay'),
    ]

    operations = [
        migrations.AddField(
            model_name='studyplanitem',
            name='reported_essay_count',
            field=models.PositiveIntegerField(blank=True, help_text='Essay (تشریحی) questions the student says they solved', null=True),
        ),
    ]
