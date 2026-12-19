# Validation Report

Generated for the local reconstructed repository after the final Actor/Watcher pass.

## Commands executed successfully

```text
$ python -m compileall -q .
PASS

$ pytest -q -c /dev/null tests/test_scoring.py tests/test_watcher.py tests/test_frontend_contract.py tests/test_static_security.py
...........................                                              [100%]
27 passed in 0.13s

$ git diff --check
PASS

$ python scripts/watcher_gate.py
{
  "gate": "dependency-free-watcher",
  "css_sha256": "d06948e664f6e4326f57962a23e43ed46e0871e61ef1896c39f5cc80451ca4a1",
  "catalog_total": 13,
  "publishable_total": 4,
  "critical": 0,
  "high": 0,
  "medium": 0,
  "findings": []
}

$ model_schema_fingerprint(platform_core/models.py)
45040217a94fa11a8b15c959906ce83e3abd640b1c5547277a0b82db91cc0828
MATCHES platform_core.management.commands.check_migration_drift.EXPECTED_SCHEMA_FINGERPRINT
```

## Frozen frontend evidence

- Baseline commit exists before Django rendering implementation.
- CSS file remains protected by SHA-256.
- 9 route/form fixtures.
- 18 screenshots: desktop and mobile for every fixture.
- 18 DOM snapshots: raw and normalized for every fixture.
- Regression scripts compare current CSS, route/form inventory, normalized DOM and screenshot pixels.

## Not executed locally

The isolated execution environment could not resolve/install Django packages and had no Docker daemon or PostgreSQL service. The following must run in connected CI: Django system checks, PostgreSQL migrations/replay, full ORM/API tests, seeded Playwright comparison, Ruff, Bandit, pip-audit, Docker start, and restore drill.

## Release interpretation

The local dependency-free validation is green. This report is not a substitute for the mandatory connected CI and deployment restore gate described in `FINAL_WATCHER_REPORT.md`.
