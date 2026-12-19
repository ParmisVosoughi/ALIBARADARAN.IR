# Security Report

## Implemented controls

- Custom user model, Argon2 first, password validators, session expiry, HttpOnly/SameSite/secure-cookie controls.
- Login throttling, immediate disabled-account session termination, generic authentication/authorization errors.
- Server-side organization/relation/object scopes and IDOR SecurityEvents.
- Absolute student result/report denial and receipt-only serializers.
- Published/hash-approved assessment gate; ambiguous versions are unassignable.
- Submitted-response immutability; formal reopen requires reason and preserves prior submission history.
- Security headers: CSP, frame denial, nosniff, referrer and permissions policies, no-store for authenticated pages/reports.
- Sensitive payload exclusions from generic logs, notifications, URLs, AuditEvent metadata, and SecurityEvent metadata.
- Confidential non-persistent PDF generation with authorization and watermark.
- Encrypted/checksummed backups and verified restore path.
- SAST, dependency audit, migration drift, fresh migration replay, integration/E2E, and frontend freeze checks in CI.

## Deployment responsibilities

Infrastructure encryption at rest, database TLS, network isolation, centralized monitoring, managed secret rotation, institutional data retention, breach response, and formal break-glass approval remain environment/policy responsibilities. MFA is not added to the frozen public frontend; deploy staff access behind an institutional identity-aware gateway or implement an separately approved non-visible/admin enrollment flow before production where policy requires it.

## Threats covered by tests/review

Student result leakage, guessed report IDs, cross-counselor/supervisor access, stale relation after transfer, published-version mutation, response mutation, ambiguous-instrument assignment, duplicate submit, unsafe notification content, scoring boundary errors, and frontend drift.
