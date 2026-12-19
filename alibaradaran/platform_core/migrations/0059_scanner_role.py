from django.conf import settings
from django.db import migrations, models


def grant_akhavan(apps, schema_editor):
    """به مشاور «اخوان صابر» (اگر وجود دارد) دسترسی ساخت اکانت اسکنر داده می‌شود."""
    User = apps.get_model("platform_core", "User")
    UserProfile = apps.get_model("platform_core", "UserProfile")
    for u in User.objects.filter(role="COUNSELOR", name__contains="اخوان").filter(name__contains="صابر"):
        UserProfile.objects.update_or_create(user=u, defaults={"scanner_creator_access": True})


class Migration(migrations.Migration):

    dependencies = [
        ('platform_core', '0058_alter_userprofile_assessment_builder_access_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='userprofile',
            name='scanner_creator_access',
            field=models.BooleanField(default=False, help_text='Counselors/supervisors: may create (only) conference scanner accounts (granted by the technical admin)'),
        ),
        migrations.AddField(
            model_name='userprofile',
            name='scanner_owner',
            field=models.ForeignKey(blank=True, help_text='For scanner accounts: the staff member who created it', null=True, on_delete=models.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL),
        ),
        migrations.AlterField(
            model_name='user',
            name='role',
            field=models.CharField(choices=[('STUDENT', 'دانش‌آموز'), ('COUNSELOR', 'مشاور'), ('SUPERVISOR', 'مشاور ناظر'), ('SUPERVISOR_MANAGER', 'مدیر ناظر'), ('TECH_ADMIN', 'مدیر فنی'), ('PSYCHOMETRIC_APPROVER', 'تأییدکننده روان‌سنجی'), ('SCANNER', 'اسکنر همایش')], max_length=32),
        ),
        migrations.RunPython(grant_akhavan, migrations.RunPython.noop),
    ]
