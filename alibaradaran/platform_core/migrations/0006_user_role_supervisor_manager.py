from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("platform_core", "0005_user_plain_password"),
    ]

    operations = [
        migrations.AlterField(
            model_name="user",
            name="role",
            field=models.CharField(
                max_length=32,
                choices=[
                    ("STUDENT", "دانش‌آموز"),
                    ("COUNSELOR", "مشاور"),
                    ("SUPERVISOR", "مشاور ناظر"),
                    ("SUPERVISOR_MANAGER", "مدیر ناظر"),
                    ("TECH_ADMIN", "مدیر فنی"),
                    ("PSYCHOMETRIC_APPROVER", "تأییدکننده روان‌سنجی"),
                ],
            ),
        ),
    ]
