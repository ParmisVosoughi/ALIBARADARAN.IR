from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('platform_core', '0017_studyplanfeedback_solution'),
    ]

    operations = [
        migrations.AddField(
            model_name='userprofile',
            name='plan_disabled',
            field=models.BooleanField(default=False, help_text='Counselors only: study-plan feature removed (exams only) for this counselor and their students'),
        ),
    ]
