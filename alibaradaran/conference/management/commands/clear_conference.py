from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from conference.models import ConferenceRegistration


class Command(BaseCommand):
    help = "پاک‌سازی ثبت‌نام‌های یک همایش پس از پایان آن (رویداد و بنر حذف نمی‌شوند). --all-files هم‌چنین پوشهٔ MEDIA_ROOT/conference را خالی می‌کند."

    def add_arguments(self, parser):
        parser.add_argument("seminar_id", type=int)
        parser.add_argument("--yes", action="store_true", help="تأیید حذف")

    def handle(self, *args, seminar_id, yes, **opts):
        qs = ConferenceRegistration.objects.filter(seminar_id=seminar_id)
        n = qs.count()
        if not yes:
            raise CommandError(f"{n} ثبت‌نام حذف می‌شود؛ برای تأیید --yes را بزنید.")
        from webui.seminar_views import _delete_receipt
        for name in set(qs.exclude(receipt="").values_list("receipt", flat=True)):
            _delete_receipt(name)
        qs.delete()
        self.stdout.write(f"{n} ثبت‌نام حذف شد.")
