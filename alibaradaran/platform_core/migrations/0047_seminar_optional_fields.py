from django.db import migrations, models


class Migration(migrations.Migration):
    """همهٔ فیلدهای سمینار اختیاری می‌شوند (عنوان، توضیحات، مدرس، محل، تاریخ و ساعت‌ها)."""

    dependencies = [("platform_core", "0046_uploadedexamquestion")]

    operations = [
        migrations.AlterField("seminar", "title", models.CharField(blank=True, max_length=200)),
        migrations.AlterField("seminar", "description", models.TextField(blank=True, max_length=1000)),
        migrations.AlterField("seminar", "speaker", models.CharField(blank=True, max_length=200)),
        migrations.AlterField("seminar", "location", models.CharField(blank=True, max_length=300)),
        migrations.AlterField("seminar", "event_date", models.DateField(blank=True, null=True)),
        migrations.AlterField("seminar", "start_time", models.TimeField(blank=True, null=True)),
        migrations.AlterField("seminar", "end_time", models.TimeField(blank=True, null=True)),
    ]
