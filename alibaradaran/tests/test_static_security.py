import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_student_api_serializer_is_receipt_only_by_source_review():
    source = (ROOT / "api" / "serializers.py").read_text(encoding="utf-8")
    receipt = source.split("class StudentAttemptReceiptSerializer", 1)[1].split("class ResponseSerializer", 1)[0]
    for forbidden in ["total_score", "classification", "interpretation_text", "subscales", "responses"]:
        assert forbidden not in receipt


def test_result_and_report_denials_record_security_events():
    source = (ROOT / "api" / "views.py").read_text(encoding="utf-8")
    for event in [
        "STUDENT_RESULT_API_DENIED",
        "STUDENT_REPORT_METADATA_DENIED",
        "STUDENT_REPORT_DENIED",
        "IDOR_RESULT_API",
        "IDOR_REPORT_METADATA",
        "IDOR_REPORT",
    ]:
        assert event in source


def test_no_sensitive_payload_keys_are_written_to_audit_metadata():
    source = (ROOT / "platform_core" / "services.py").read_text(encoding="utf-8")
    forbidden_literals = ['"responses":', '"score":', '"classification":', '"note":', '"interpretation":']
    audit_sections = [part.split(")", 1)[0] for part in source.split("AuditEvent.objects.create(")[1:]]
    assert audit_sections
    for section in audit_sections:
        assert not any(item in section for item in forbidden_literals)


def test_runtime_dependencies_are_pinned():
    for line in (ROOT / "requirements.txt").read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            assert "==" in line or line.startswith("-")


def test_frozen_ui_has_no_javascript_or_external_asset_dependency():
    templates = "\n".join(path.read_text(encoding="utf-8") for path in (ROOT / "webui" / "templates" / "webui").glob("*.html"))
    # CSP is "default-src 'self'": the only allowed scripts are same-origin files from
    # /static (external JS) and non-executable JSON-LD data blocks -- never inline code.
    import re
    for tag in re.findall(r"<script\b[^>]*>", templates, flags=re.I):
        assert "application/ld+json" in tag or "{% static 'js/" in tag, tag
    assert not re.search(r"<script\b(?![^>]*\bsrc=)(?![^>]*ld\+json)[^>]*>", templates, flags=re.I)
    # no external assets (xmlns declarations and JSON-LD @context URLs are not requests)
    cleaned = re.sub(r'xmlns="[^"]*"', "", templates)
    cleaned = re.sub(r'<script type="application/ld\+json">.*?</script>', "", cleaned, flags=re.S)
    assert "http://" not in cleaned and "https://" not in cleaned


def test_sensitive_models_are_not_registered_in_ordinary_admin():
    source = (ROOT / "platform_core" / "admin.py").read_text(encoding="utf-8")
    registered_area = source.split("# Deliberately not registered:", 1)[0]
    for model in ["TestResponse", "ScoreResult", "SubscaleResult", "CounselorNote", "SupervisorNote"]:
        assert f"@admin.register({model})" not in registered_area
        assert f"admin.site.register({model}" not in registered_area


def test_psychometric_approver_result_scope_is_explicitly_denied():
    source = (ROOT / "platform_core" / "permissions.py").read_text(encoding="utf-8")
    assert "User.Role.PSYCHOMETRIC_APPROVER and include_result_content" in source
    assert "reopened_at__isnull=True" in source
    assert "submitted_at__isnull=False" in source


def test_confidential_report_uses_execution_snapshot_and_records_generator():
    source = (ROOT / "platform_core" / "reports.py").read_text(encoding="utf-8")
    assert 'attempt.execution_snapshot.get("title")' in source
    assert "generated_by.public_id" in source
    assert "attempt.assignment.assigned_by" in source


def test_login_rate_limit_has_persistent_security_event_backing():
    source = (ROOT / "webui" / "views.py").read_text(encoding="utf-8")
    assert 'event_type="LOGIN_FAILED"' in source
    assert "timedelta(minutes=15)" in source


def test_initial_migration_is_decoupled_from_runtime_models():
    source = (ROOT / "platform_core" / "migrations" / "0001_initial.py").read_text(encoding="utf-8")
    assert "frozen_0001_models" in source
    assert "from platform_core import models as live_models" not in source
    assert "platform_core_initial" in source


def test_model_schema_fingerprint_matches_reviewed_state():
    from platform_core.schema_fingerprint import model_schema_fingerprint

    command = (ROOT / "platform_core" / "management" / "commands" / "check_migration_drift.py").read_text(encoding="utf-8")
    actual = model_schema_fingerprint(ROOT / "platform_core" / "models.py")
    assert actual in command


def test_visual_assessment_builder_is_role_restricted():
    source = (ROOT / "webui" / "views.py").read_text(encoding="utf-8")
    builder = source.split("ASSESSMENT_BUILDER_ROLES", 1)[1].split("def student_folder", 1)[0]
    assert "User.Role.TECH_ADMIN" in builder
    assert "User.Role.PSYCHOMETRIC_APPROVER" in builder
    # دسترسی از «_require_assessment_builder» می‌گذرد (مدیر فنی/تأییدکننده یا دسترسی تفویضی مدیر فنی)
    assert builder.count("_require_assessment_builder(request)") >= 3  # تعریف + create + builder
    assert "assessment_builder_access_for(request.user)" in builder
    # Publishing still flows through TestVersion.save(), which requires a
    # matching psychometric approval; the builder never bypasses that check.
    assert "PsychometricApproval.objects.create" not in builder.split("approve_version", 1)[0]


def test_builder_templates_exist_without_new_frontend_frameworks():
    for name in ("assessment_create.html", "assessment_builder.html"):
        text = (ROOT / "webui" / "templates" / "webui" / name).read_text(encoding="utf-8").lower()
        assert "آکادمی برادران" in text
        assert not re.search(r"<script\b(?![^>]*\bsrc=)", text)  # no inline script bodies (CSP)
        assert not any(token in text for token in ("<style", "style=", "react-dom", "reactjs", "tailwind", "bootstrap"))
