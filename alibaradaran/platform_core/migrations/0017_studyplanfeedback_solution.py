from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('platform_core', '0016_userprofile'),
    ]

    operations = [
        migrations.AddField(
            model_name='studyplanfeedback',
            name='solution',
            field=models.TextField(blank=True, default='', help_text='Suggested fix for the flaws, written by the supervising counselor'),
        ),
    ]
