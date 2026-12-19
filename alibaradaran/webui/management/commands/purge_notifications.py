"""حذف اعلان‌های قدیمی‌تر از یک هفته (برای اجرا با cron/زمان‌بند روزانه)."""
from django.core.management.base import BaseCommand

from webui.notifications import RETENTION_DAYS, purge_expired


class Command(BaseCommand):
    help = f"Delete stored notifications older than {RETENTION_DAYS} days."

    def handle(self, *args, **options):
        self.stdout.write(f"deleted {purge_expired()} notification(s)")
