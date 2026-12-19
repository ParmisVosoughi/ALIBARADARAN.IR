# Actor / Watcher Change Log

## Phase 0 — Source and frozen frontend baseline

**Actor plan:** inspect the repository, execution prompt, compact product specification, and source records; preserve the current visible frontend before any rendering change.

**Actor changes:** created the Phase Zero requirements/ERD/RBAC/scoring/ambiguity/test documents; retained the source PDF; captured the CSS hash, route/form inventory, raw and normalized DOM snapshots, and desktop/mobile Chromium screenshots for nine pages.

**Evidence:** `tests/frontend_regression/baseline/**`, `docs/FRONTEND_BASELINE.md`, `docs/phase0/**`, baseline commit `4e202e0`.

**Watcher review:** confirmed 18 screenshots, 18 DOM files, inventory and CSS hash exist before Django templates. **Verdict: APPROVED.**

## Phase 1 — Django foundation

**Actor plan:** replace the legacy runtime with a production-oriented Django modular monolith while preserving the server-rendered frontend contract.

**Actor changes:** added `manage.py`, split settings, custom user model from the initial migration, PostgreSQL/SQLite configuration, health endpoint, WhiteNoise, Gunicorn, Docker/Compose/Caddy, pinned dependencies, Makefile, CI, and environment template.

**Watcher findings and fixes:**

- Initial migration must not import live models. Fixed by using a frozen model-state module and reviewed schema fingerprint.
- Health checks must prove database connectivity. Fixed with an ORM database round-trip.
- Docker backup tooling was absent. Fixed by adding PostgreSQL client and OpenSSL packages.

**Verdict:** dependency-free review approved; connected migration/runtime gate delegated to mandatory CI.

## Phase 2 — Identity, hierarchy, and RBAC

**Actor plan:** enforce `Organization → Supervisor → Counselor → Student` server-side and preserve transfer history.

**Actor changes:** normalized role/permission relations, supervisor-counselor and counselor-student effective-dated links, transfer service, scoped query services, limited technical administration, audit and security events.

**Watcher findings and fixes:**

- Psychometric approver accidentally inherited professional result scope. Removed; approvers manage definitions only.
- Technical administration exposed sensitive models through generic Django admin registration. Replaced with a restricted admin surface that excludes attempts, responses, scores, notes, and report content.
- Forwarded client IP could be spoofed. Added explicit `TRUST_PROXY_HEADERS` and documented trusted-proxy requirements.

**Verdict: APPROVED.**

## Phase 3 — Versioned assessment engine

**Actor plan:** implement structured source definitions, approval hashes, disabled ambiguities, and deterministic scoring.

**Actor changes:** normalized test/version/item/option/subscale/rule/band/approval models; source catalog importer; version and scoring hashes; publication gate; integer-only scoring with item/subscale trace; immutable published definitions.

**Watcher findings and fixes:**

- Publication could occur without a matching published approval. Added validation in both model and service paths.
- Catalog validation initially failed to parse disabled subscale mappings. Corrected and covered by dependency-free tests.
- Ambiguous instruments could not be inferred safely. Nine remain `NEEDS_EXPERT_REVIEW`; only four verified definitions are publication candidates.

**Verdict: APPROVED.**

## Phase 4 — Student workflow

**Actor plan:** implement assignment, start, autosave and atomic submission while exposing no result information.

**Actor changes:** verified-only assignment; future-deadline validation; one active attempt; concurrency-aware autosave; completeness checks; atomic scoring; receipt-only student responses; immutable submitted answers; generic notifications.

**Watcher findings and fixes:**

- Interpretation text was initially reused as a student-facing description. Removed; student descriptions are operational and non-psychological only.
- Internal review states could leak through student status serialization. Added a safe public status mapping.
- Reopening could overwrite prior evidence. Added immutable submission history and superseded-result status.

**Verdict: APPROVED.**

## Phase 5 — Counselor and supervisor workflows

**Actor plan:** expose results only through current hierarchy scope and keep automated results, counselor notes and supervisor notes independent.

**Actor changes:** student folders, professional attempt detail, counselor review and note, independent supervisor review and note, re-review marker, cancellation/reopen services, immutable-history display, report metadata and report download APIs.

**Watcher findings and fixes:**

- Result queries could include in-progress or reopened attempts. Restricted professional result scope to immutable currently submitted attempts.
- Review writes were not row-locked. Added transactional row locking and uniqueness handling.
- Boolean review input accepted ambiguous strings. Added strict API validation.
- Reports read current catalog/hierarchy values rather than execution-time values. Changed reports and serializers to use assignment/attempt snapshots.

**Verdict: APPROVED.**

## Phase 6 — Security, reports, backup, and deployment

**Actor plan:** harden privacy boundaries and prepare a reproducible deployment package.

**Actor changes:** Argon2-first hashing, login/API throttling, disabled-account termination, CSP/security headers, no-store responses, recursive sensitive-metadata scrubbing, IDOR SecurityEvents, confidential non-persistent PDF reports, encrypted/checksummed backups, destructive-restore confirmation, deployment/rollback documentation.

**Watcher findings and fixes:**

- Login throttling needed cross-worker persistence. Added database-backed failure tracking plus shared file cache for a single container; multi-replica shared-cache/ingress requirement documented.
- Report identity/history could drift after transfers. Added assignment-time counselor/supervisor and execution-time title/version data.
- Student guessed-report requests needed a generic 403 and SecurityEvent. Implemented and tested.

**Verdict: APPROVED.**

## Phase 7 — Verification and closure

**Actor checks executed locally:**

```text
python -m compileall -q .                                  PASS
pytest -q -c /dev/null tests/test_scoring.py \
  tests/test_watcher.py tests/test_frontend_contract.py \
  tests/test_static_security.py                            27 passed
git diff --check                                           PASS
python scripts/watcher_gate.py                             0 Critical / 0 High / 0 Medium
schema fingerprint                                         MATCH
```

**Watcher limitation:** Django, DRF, PostgreSQL, Docker, Playwright comparison, Ruff, Bandit, and pip-audit could not run in the isolated container because the dependency gateway/DNS and Docker/PostgreSQL services were unavailable.

**Final verdict:** **CONDITIONALLY APPROVED FOR CONNECTED CI.** The dependency-free code/security/frontend gate is closed with zero Critical/High/Medium findings. Production approval requires a green connected CI run, clean Docker start, and successful isolated restore drill.

## Phase 8 — Visual assessment builder

**Actor plan:** add protected Persian pages for creating draft assessments and entering questions/scoring logic without redesigning the frozen frontend.

**Actor changes:** added draft assessment creation, response-option entry, question and reverse-key entry, subscale mapping, source scoring rules, non-overlapping interpretation bands, analysis settings, hash rebuild, audit events, immutable published-version enforcement, and builder RBAC tests. Existing CSS remained byte-identical.

**Watcher review:** builder routes are restricted to technical administrators and psychometric approvers; students/counselors/supervisors receive 403; no direct publish action exists; enabled definitions are rejected unless the Watcher accepts item sequence/options/mappings/bands; source pages and at least one source rule are required before marking a definition publication-eligible.

**Verdict:** dependency-free gate approved; Django/PostgreSQL builder integration tests included for connected execution.

## Study-plan curriculum pickers
- Counselor plan form: پایه → (رشته) → درس → فصل → مبحث now cascade from the Lernito topic tree
  (`static/data/study_catalog.json`, loaded by `static/js/plan_picker.js`); topics are multi-select.
- Server validation accepts any catalog subject for the chosen grade (`webui/study_catalog.py`); free text still works for هفتم–نهم and «سایر».
