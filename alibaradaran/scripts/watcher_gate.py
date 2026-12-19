#!/usr/bin/env python3
"""Dependency-free Watcher gate for source, privacy, frontend, and packaging contracts."""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from assessment_defs import all_assessments
from watcher import approved, inspect_definition


def finding(severity: str, code: str, message: str) -> dict[str, str]:
    return {"severity": severity, "code": code, "message": message}


def main() -> int:
    findings: list[dict[str, str]] = []
    required = [
        "manage.py", "requirements.txt", "requirements-dev.txt", ".env.example",
        "Dockerfile", "docker-compose.yml", "README.md", "Makefile",
        "platform_core/migrations/0001_initial.py", "docs/PRODUCT_REQUIREMENTS.md",
        "docs/DATABASE_ERD.md", "docs/RBAC_MATRIX.md", "docs/TEST_CATALOG.md",
        "docs/SCORING_RULES.md", "docs/SOURCE_AMBIGUITIES.md",
        "docs/IMPLEMENTATION_PLAN.md", "docs/UI_BLOCKED_REQUIREMENTS.md",
    ]
    for name in required:
        if not (ROOT / name).exists():
            findings.append(finding("HIGH", "MISSING_DELIVERABLE", name))

    baseline_hash = (ROOT / "tests/frontend_regression/baseline/css.sha256").read_text().split()[0]
    actual_hash = hashlib.sha256((ROOT / "static/style.css").read_bytes()).hexdigest()
    if baseline_hash != actual_hash:
        findings.append(finding("CRITICAL", "FRONTEND_CSS_DRIFT", actual_hash))

    combined_templates = "\n".join(path.read_text(encoding="utf-8").lower() for path in (ROOT / "webui/templates/webui").glob("*.html"))
    for framework in ("react", "next.js", "tailwind", "bootstrap", "<script", "<style", "style="):
        if framework in combined_templates:
            findings.append(finding("HIGH", "FORBIDDEN_FRONTEND_CHANGE", framework))

    definitions = all_assessments()
    if len(definitions) != 13:
        findings.append(finding("HIGH", "CATALOG_COUNT", f"expected 13, got {len(definitions)}"))
    enabled = [item for item in definitions if item.get("scoringEnabled") and item.get("publicationEligible")]
    if len(enabled) != 4:
        findings.append(finding("CRITICAL", "PUBLISHABLE_COUNT", f"expected 4, got {len(enabled)}"))
    for definition in definitions:
        source_findings = inspect_definition(definition)
        if definition in enabled and not approved(source_findings):
            findings.append(finding("CRITICAL", "ENABLED_DEFINITION_REJECTED", definition["code"]))
        if definition not in enabled and definition.get("publicationEligible"):
            findings.append(finding("CRITICAL", "AMBIGUOUS_PUBLICATION", definition["code"]))

    serializers = (ROOT / "api/serializers.py").read_text(encoding="utf-8")
    receipt = serializers.split("class StudentAttemptReceiptSerializer", 1)[1].split("class ResponseSerializer", 1)[0]
    for forbidden in ("total_score", "classification", "interpretation_text", "responses", "subscales", "notes"):
        if forbidden in receipt:
            findings.append(finding("CRITICAL", "STUDENT_RECEIPT_LEAK", forbidden))

    api_views = (ROOT / "api/views.py").read_text(encoding="utf-8")
    for event in ("STUDENT_RESULT_API_DENIED", "STUDENT_REPORT_METADATA_DENIED", "STUDENT_REPORT_DENIED"):
        if event not in api_views:
            findings.append(finding("CRITICAL", "STUDENT_DENIAL_MISSING", event))

    builder_views = (ROOT / "webui/views.py").read_text(encoding="utf-8")
    builder_section = builder_views.split("ASSESSMENT_BUILDER_ROLES", 1)[1].split("def student_folder", 1)[0]
    for role_name in ("User.Role.TECH_ADMIN", "User.Role.PSYCHOMETRIC_APPROVER"):
        if role_name not in builder_section:
            findings.append(finding("HIGH", "BUILDER_ROLE_SCOPE", role_name))
    if "_require_role(request, *ASSESSMENT_BUILDER_ROLES)" not in builder_section:
        findings.append(finding("CRITICAL", "BUILDER_AUTHORIZATION_MISSING", "assessment builder"))
    if "version.status = TestVersion.Status.PUBLISHED" in builder_section:
        findings.append(finding("CRITICAL", "BUILDER_DIRECT_PUBLISH", "visual builder must not publish"))
    for template_name in ("assessment_create.html", "assessment_builder.html"):
        if not (ROOT / "webui/templates/webui" / template_name).exists():
            findings.append(finding("HIGH", "BUILDER_TEMPLATE_MISSING", template_name))

    permissions = (ROOT / "platform_core/permissions.py").read_text(encoding="utf-8")
    if "PSYCHOMETRIC_APPROVER and include_result_content" not in permissions:
        findings.append(finding("HIGH", "APPROVER_RESULT_SCOPE", "Approver result denial not found"))

    admin_source = (ROOT / "platform_core/admin.py").read_text(encoding="utf-8")
    sensitive = ("TestResponse", "ScoreResult", "SubscaleResult", "CounselorNote", "SupervisorNote")
    registered_area = admin_source.split("# Deliberately not registered:", 1)[0]
    for model in sensitive:
        if re.search(rf"admin\.site\.register\(\s*{model}\b|@admin\.register\(\s*{model}\b", registered_area):
            findings.append(finding("HIGH", "SENSITIVE_ADMIN_REGISTRATION", model))

    for req_file in ("requirements.txt", "requirements-dev.txt"):
        for line in (ROOT / req_file).read_text().splitlines():
            line = line.strip()
            if line and not line.startswith(("#", "-")) and "==" not in line:
                findings.append(finding("MEDIUM", "UNPINNED_DEPENDENCY", f"{req_file}: {line}"))

    report = {
        "gate": "dependency-free-watcher",
        "css_sha256": actual_hash,
        "catalog_total": len(definitions),
        "publishable_total": len(enabled),
        "critical": sum(item["severity"] == "CRITICAL" for item in findings),
        "high": sum(item["severity"] == "HIGH" for item in findings),
        "medium": sum(item["severity"] == "MEDIUM" for item in findings),
        "findings": findings,
    }
    out = ROOT / "watcher-report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if report["critical"] or report["high"] else 0


if __name__ == "__main__":
    sys.exit(main())
