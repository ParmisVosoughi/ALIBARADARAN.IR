from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("conference", "0001_initial")]

    operations = [
        migrations.RemoveConstraint(model_name="conferenceregistration", name="uniq_conference_phone"),
        migrations.AddField(model_name="conferenceregistration", name="group", field=models.CharField(blank=True, db_index=True, max_length=32, help_text="Same value for people registered together in one order")),
        migrations.AddField(model_name="conferenceregistration", name="discount_code", field=models.CharField(blank=True, max_length=80)),
        migrations.AddField(model_name="conferenceregistration", name="discount_percent", field=models.PositiveSmallIntegerField(default=0)),
        migrations.AddField(model_name="conferenceregistration", name="price", field=models.PositiveBigIntegerField(default=0, help_text="Toman, this person, after discount")),
        migrations.AddConstraint(model_name="conferenceregistration", constraint=models.UniqueConstraint(fields=("seminar", "phone", "full_name"), name="uniq_conference_phone_name")),
    ]
