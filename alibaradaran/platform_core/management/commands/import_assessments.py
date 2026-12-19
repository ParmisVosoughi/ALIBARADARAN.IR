from django.core.management.base import BaseCommand
from platform_core.models import User
from platform_core.services import import_catalog


class Command(BaseCommand):
    help = "Idempotently import the source-audited assessment catalog."

    def add_arguments(self, parser):
        parser.add_argument("--actor-email", default="admin@example.com")

    def handle(self, *args, **options):
        actor = User.objects.filter(email=options["actor_email"]).first()
        counts = import_catalog(actor=actor, publish_verified=True)
        self.stdout.write(self.style.SUCCESS(str(counts)))
