from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from platform_core.schema_fingerprint import model_schema_fingerprint

EXPECTED_SCHEMA_FINGERPRINT = "1bc5ba3139059f2918764cc34b359efae18e2573eb0b5412fafc66eb6818918d"


class Command(BaseCommand):
    help = "Fail when migration-relevant model declarations changed without a reviewed migration."

    def handle(self, *args, **options):
        path = Path(__file__).resolve().parents[2] / "models.py"
        actual = model_schema_fingerprint(path)
        if actual != EXPECTED_SCHEMA_FINGERPRINT:
            raise CommandError(
                f"Migration drift detected: expected {EXPECTED_SCHEMA_FINGERPRINT}, got {actual}. "
                "Create and review a new migration, then update the reviewed fingerprint."
            )
        self.stdout.write(self.style.SUCCESS("No migration declaration drift detected."))
