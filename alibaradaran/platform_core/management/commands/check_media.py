"""Report where uploads are stored and which database records point to missing files.

Usage:  python manage.py check_media
"""
from __future__ import annotations

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from platform_core.models import Course, CourseVideo, Seminar, SeminarRegistration, TeamMember, UserProfile

# (label, queryset factory, field, sub-folder inside MEDIA_ROOT)
CHECKS = (
    ("عکس پروفایل", lambda: UserProfile.objects.exclude(avatar=""), "avatar", "avatars"),
    ("کاور دوره", lambda: Course.objects.exclude(cover=""), "cover", "courses/covers"),
    ("ویدیوی دوره", lambda: CourseVideo.objects.exclude(video_file=""), "video_file", "courses/videos"),
    ("پوستر سمینار", lambda: Seminar.objects.exclude(poster=""), "poster", "seminars"),
    ("عکس کارت سمینار", lambda: Seminar.objects.exclude(card_image=""), "card_image", "seminars/cards"),
    ("فیش واریزی", lambda: SeminarRegistration.objects.exclude(receipt=""), "receipt", "seminars/receipts"),
    ("عکس تیم", lambda: TeamMember.objects.exclude(photo="").exclude(photo__startswith="img/"), "photo", "team"),
)


class Command(BaseCommand):
    help = "Show MEDIA_ROOT and count records whose uploaded file is missing on disk."

    def handle(self, *args, **options):
        root = Path(settings.MEDIA_ROOT)
        self.stdout.write(f"MEDIA_ROOT = {root}")
        self.stdout.write(f"exists = {root.is_dir()}")
        try:
            root.mkdir(parents=True, exist_ok=True)
            probe = root / ".write_test"
            probe.write_bytes(b"ok")
            probe.unlink()
            self.stdout.write(self.style.SUCCESS("writable = True"))
        except OSError as exc:
            self.stdout.write(self.style.ERROR(f"writable = False ({exc})"))
        inside_project = str(root.resolve()).startswith(str(Path(settings.BASE_DIR).resolve()))
        if inside_project:
            self.stdout.write(self.style.WARNING(
                "هشدار: MEDIA_ROOT داخل پوشهٔ پروژه است؛ با جایگزین‌کردن پروژه یا ساخت دوبارهٔ کانتینر، آپلودها پاک می‌شوند."))
        data_root = Path(settings.DATA_ROOT)
        self.stdout.write(f"DATA_ROOT = {data_root} (exists = {data_root.is_dir()})")
        if str(data_root.resolve()).startswith(str(Path(settings.BASE_DIR).resolve())):
            self.stdout.write(self.style.WARNING(
                "هشدار: DATA_ROOT داخل پوشهٔ پروژه است؛ برای جلوگیری از پاک‌شدن چت‌ها آن را روی volume یا بیرون پروژه بگذارید."))
        total_missing = 0
        for label, qs_factory, field, folder in CHECKS:
            names = list(qs_factory().values_list(field, flat=True))
            missing = [n for n in names if not (root / folder / Path(n).name).is_file()]
            total_missing += len(missing)
            line = f"{label}: {len(names)} رکورد، {len(missing)} فایل واقعاً گم‌شده"
            self.stdout.write(self.style.ERROR(line) if missing else line)
        if total_missing:
            self.stdout.write(self.style.ERROR(
                f"جمع فایل‌های گم‌شده: {total_missing} (رکورد در دیتابیس هست ولی فایل روی دیسک نیست)"))
        else:
            self.stdout.write(self.style.SUCCESS("همهٔ فایل‌ها سر جایشان هستند."))
