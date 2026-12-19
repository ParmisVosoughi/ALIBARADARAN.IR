import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def mark_default(apps, schema_editor):
    apps.get_model("platform_core", "DiscountCode").objects.update(is_default=True, percent=100)


class Migration(migrations.Migration):
    dependencies = [("platform_core", "0056_conference_kind_discount_code")]

    operations = [
        migrations.AddField(model_name="discountcode", name="percent", field=models.PositiveSmallIntegerField(default=100, help_text="1-100")),
        migrations.AddField(model_name="discountcode", name="is_default", field=models.BooleanField(default=False)),
        migrations.AlterField(
            model_name="discountcode", name="user",
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="discount_codes", to=settings.AUTH_USER_MODEL),
        ),
        migrations.AlterModelOptions(name="discountcode", options={"ordering": ["-is_default", "id"]}),
        migrations.RunPython(mark_default, migrations.RunPython.noop),
    ]
