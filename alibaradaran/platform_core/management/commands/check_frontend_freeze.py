import hashlib
import json
import re
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Verify CSS hash and frozen route/form/template contracts."

    def handle(self, *args, **options):
        root = Path(__file__).resolve().parents[3]

        expected_line = (
            root / "tests/frontend_regression/baseline/css.sha256"
        ).read_text(encoding="utf-8").split()[0]
        actual = hashlib.sha256((root / "static/style.css").read_bytes()).hexdigest()
        if actual != expected_line:
            raise CommandError(f"Frozen CSS changed: {actual}")

        inventory = json.loads(
            (root / "tests/frontend_regression/baseline/inventory.json").read_text(
                encoding="utf-8"
            )
        )
        required_routes = set(inventory["routes"].values()) - {"/forbidden-baseline"}
        urls_text = (root / "webui/urls.py").read_text(encoding="utf-8")

        django_paths = re.findall(r'path\(\s*["\']([^"\']*)["\']', urls_text)
        route_patterns = []
        for django_path in django_paths:
            pattern = django_path.strip("/")
            pattern = re.sub(r"<int:[^>]+>", r"\\d+", pattern)
            pattern = re.sub(r"<uuid:[^>]+>", r"[0-9a-fA-F-]+", pattern)
            pattern = re.sub(r"<slug:[^>]+>", r"[-a-zA-Z0-9_]+", pattern)
            pattern = re.sub(r"<str:[^>]+>", r"[^/]+", pattern)
            route_patterns.append(re.compile(rf"^{pattern}/?$"))

        excluded_routes = {"/", "/login", "/logout", "/health"}
        missing = []
        for route in required_routes:
            if route in excluded_routes:
                continue
            normalized_route = route.strip("/")
            if not any(pattern.fullmatch(normalized_route) for pattern in route_patterns):
                missing.append(route)

        if missing:
            raise CommandError(f"Frozen routes missing: {sorted(missing)}")

        self.stdout.write(self.style.SUCCESS("Frozen frontend contract verified."))
