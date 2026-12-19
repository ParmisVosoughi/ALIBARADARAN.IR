from django.db import migrations, models

from platform_core.migrations._idempotent import IfMissing


class Migration(migrations.Migration):

    dependencies = [
        ("platform_core", "0026_seminar_test"),
    ]

    operations = [
        IfMissing(migrations.AddField(
            model_name="seminarregistration",
            name="national_id",
            field=models.CharField(blank=True, max_length=10),
        )),
        IfMissing(migrations.AddField(
            model_name="seminarregistration",
            name="phone",
            field=models.CharField(blank=True, max_length=11),
        )),
        IfMissing(migrations.AddConstraint(
            model_name="seminarregistration",
            constraint=models.UniqueConstraint(
                condition=models.Q(("national_id", ""), _negated=True),
                fields=("seminar", "national_id"),
                name="uniq_seminar_national_id",
            ),
        )),
    ]
