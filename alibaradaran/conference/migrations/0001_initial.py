import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

import conference.models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("platform_core", "0056_conference_kind_discount_code"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ConferenceInfo",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("address", models.CharField(blank=True, max_length=300)),
                ("extra", models.CharField(blank=True, help_text="Any other info printed on the ticket", max_length=300)),
                ("seminar", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="conference_info", to="platform_core.seminar")),
            ],
        ),
        migrations.CreateModel(
            name="ConferenceRegistration",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("full_name", models.CharField(max_length=120)),
                ("phone", models.CharField(max_length=11)),
                ("grade", models.CharField(max_length=20)),
                ("field", models.CharField(max_length=30)),
                ("city", models.CharField(blank=True, max_length=80)),
                ("companions", models.PositiveSmallIntegerField(default=1, help_text="Accompanying people, excluding the student")),
                ("reg_number", models.CharField(default=conference.models.new_reg_number, max_length=12, unique=True)),
                ("token", models.CharField(default=conference.models.new_token, max_length=64, unique=True)),
                ("ip_address", models.GenericIPAddressField(blank=True, null=True)),
                ("checked_in_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("checked_in_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL)),
                ("seminar", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="conference_registrations", to="platform_core.seminar")),
            ],
            options={"ordering": ["-created_at", "-id"]},
        ),
        migrations.AddConstraint(
            model_name="conferenceregistration",
            constraint=models.UniqueConstraint(fields=("seminar", "phone"), name="uniq_conference_phone"),
        ),
    ]
