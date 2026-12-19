from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('platform_core', '0012_studyplanitem'),
    ]

    operations = [
        migrations.AddField(
            model_name='studyplanitem',
            name='essay_count',
            field=models.PositiveIntegerField(blank=True, help_text='Planned essay (تشریحی) questions', null=True),
        ),
        migrations.AddField(
            model_name='studyplanitem',
            name='reported_test_count',
            field=models.PositiveIntegerField(blank=True, help_text='Tests the student says they solved', null=True),
        ),
        migrations.AddField(
            model_name='studyplanitem',
            name='reported_study_minutes',
            field=models.PositiveIntegerField(blank=True, help_text='Study time the student says they spent, in minutes', null=True),
        ),
    ]
