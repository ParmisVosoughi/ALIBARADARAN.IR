from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('platform_core', '0057_discount_code_multi_percent'),
    ]

    operations = [
        migrations.AlterField(
            model_name='userprofile',
            name='assessment_builder_access',
            field=models.BooleanField(default=False, help_text='Staff: may create and edit their own psychologicalassessments (granted by the technical admin)'),
        ),
        migrations.AlterField(
            model_name='userprofile',
            name='panel',
            field=models.CharField(blank=True, default='', help_text='Counselors only: panel variant (empty = standard counselor panel; see webui/panels.py)', max_length=20),
        ),
    ]
