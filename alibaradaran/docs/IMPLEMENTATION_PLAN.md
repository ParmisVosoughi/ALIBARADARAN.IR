# Implementation Plan and Phase Closure

## Phase 0 — Source and frozen frontend baseline

**Actor:** inspected the current legacy repository and primary compact specification; retained the source PDF and Phase Zero documents; captured raw/normalized DOM, route/form inventory, CSS SHA-256, and 18 desktop/mobile Chromium screenshots before creating Django templates.

**Watcher gate:** frozen CSS SHA-256 is `d06948e664f6e4326f57962a23e43ed46e0871e61ef1896c39f5cc80451ca4a1`; baseline evidence is committed independently. No visible deviation is approved.

## Phase 1 — Django foundation

Custom user model from the initial schema, environment-based settings, PostgreSQL production configuration, SQLite smoke fallback, DRF, health endpoint, Docker, CI, pinned dependencies, and structured no-payload logging.

## Phase 2 — Identity, hierarchy, and RBAC

Organization-scoped supervisor–counselor and counselor–student relations; one active relation constraints; transfer history; immediate account disable; record-scoped query helpers; generic 403 and SecurityEvent recording.

## Phase 3 — Assessment definition engine

Configuration-driven tests, versions, items, option sets/options, subscales, rules, bands, approvals, source/hash traceability, publication gate, and published-definition immutability. Four verified instruments are eligible; nine ambiguous instruments remain disabled.

## Phase 4 — Student workflow and scoring

Published-only assignment, deadline check, one attempt per assignment, autosave, completeness validation, atomic backend-only integer scoring, reverse scoring only when explicit, Watcher score inspection, immutable submission, formal reopen with preserved prior submission history, and receipt-only student serialization.

## Phase 5 — Professional workflow

Counselor folder/result/review/note workflow; supervisor hierarchy drill-down and independent review/note; technical administrator content denial by default; non-persistent confidential PDF with authorization, no-store headers, watermark, source interpretation, and separate notes.

## Phase 6 — Migration, deployment, and hardening

Read-only legacy SQLite importer, synthetic seed data, encrypted/checksummed backup and verified restore, Caddy TLS example, deployment checks, migration drift gate, rate limiting, security headers, dependency/SAST checks, fresh migration replay, and browser regression in CI.

## Phase 7 — Final verification

Local environment evidence: pure scoring/Watcher/frontend/static-security tests and Python compilation. Connected CI is the authoritative gate for Django dependency installation, PostgreSQL migrations/integration tests, Playwright regression, Bandit, and dependency audit. See `WATCHER_REPORT.md` for the exact disposition.
