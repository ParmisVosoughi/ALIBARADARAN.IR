from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("platform_core", "0023_seminar"),
    ]

    operations = [
        migrations.AddField(
            model_name="seminar",
            name="is_paid",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="seminar",
            name="fee_amount",
            field=models.PositiveBigIntegerField(default=0, help_text="Fee in Toman"),
        ),
        migrations.AddField(
            model_name="seminar",
            name="card_number",
            field=models.CharField(blank=True, help_text="16 digits, no spaces", max_length=16),
        ),
        migrations.AddField(
            model_name="seminar",
            name="card_holder",
            field=models.CharField(blank=True, max_length=120),
        ),
        migrations.AddField(
            model_name="seminar",
            name="card_image",
            field=models.CharField(blank=True, help_text="File name inside MEDIA_ROOT/seminars/cards", max_length=120),
        ),
    ]
