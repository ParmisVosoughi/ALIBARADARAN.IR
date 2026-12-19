from django.db import migrations, models


def enable_for_legacy_visible_tests(apps, schema_editor):
    """Keep today's behaviour: the tests that were previously whitelisted in
    settings.STUDENT_RESULT_VISIBLE_TEST_CODES stay visible to students."""
    from django.conf import settings

    Test = apps.get_model("platform_core", "Test")
    codes = {str(c).strip().upper() for c in getattr(settings, "STUDENT_RESULT_VISIBLE_TEST_CODES", ())}
    for test in Test.objects.all():
        if str(test.code or "").strip().upper() in codes:
            test.student_can_view_result = True
            test.save(update_fields=["student_can_view_result"])


class Migration(migrations.Migration):

    dependencies = [
        ("platform_core", "0018_userprofile_plan_disabled"),
    ]

    operations = [
        migrations.AddField(
            model_name="test",
            name="student_can_view_result",
            field=models.BooleanField(default=False, help_text="When enabled by an administrator, students may see their own result for this test"),
        ),
        migrations.RunPython(enable_for_legacy_visible_tests, migrations.RunPython.noop),
    ]
