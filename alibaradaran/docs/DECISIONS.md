# Architectural Decisions

## ADR-001 — Modular Django monolith

Use a Django modular monolith with a custom user model, normalized ORM schema, server-rendered frozen templates, and DRF APIs. This keeps authorization and transaction boundaries centralized and avoids introducing a new frontend framework.

## ADR-002 — PostgreSQL production, SQLite test fallback

PostgreSQL is mandatory in Docker/production. SQLite is supported only for local smoke tests and CI units that do not exercise PostgreSQL-specific constraints.

## ADR-003 — Immutable assessment execution snapshots

Every attempt stores the published test-version identifier, scoring-version identifier, definition hash, scoring hash, and JSON execution snapshot. Later versions cannot alter historical results.

## ADR-004 — Absolute student result deny

No student serializer, template, API route, or report endpoint exposes result content. Denied result/report requests record a `SecurityEvent` and return a generic 403.

## ADR-005 — Frozen server-rendered frontend

The existing DOM, visible Persian text, route/form contract, IDs/classes, and CSS are treated as an acceptance fixture. Django templates populate the same structure without redesign.

## ADR-006 — Frozen initial migration state and schema fingerprint

The initial migration is generated from a frozen copy of the reviewed model declarations rather than importing live ORM models. A dependency-free AST fingerprint detects migration-relevant declaration drift and fails CI until a reviewed migration and fingerprint update are committed.

## ADR-007 — Historical reporting from execution snapshots

Professional results and reports display the test identity/version and counselor/supervisor assignment captured at administration time. Current catalog titles or later hierarchy transfers must not rewrite the meaning of historical records.

## ADR-008 — Conditional release under an isolated build environment

Dependency-free checks may close static Actor/Watcher findings, but production approval requires a green connected PostgreSQL/Django/Playwright CI run and an isolated restore drill. Environmental inability to execute those checks must be reported, never treated as a pass.
