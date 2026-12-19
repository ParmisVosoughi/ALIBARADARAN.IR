# Final Watcher Report

## Verdict

**Dependency-free gate: APPROVED**  
**Production release: CONDITIONAL — connected CI and restore drill required**

| Severity | Open findings |
|---|---:|
| Critical | 0 |
| High | 0 |
| Medium | 0 |
| Low / informational | 2 environmental release conditions |

## Scope reviewed

- Frozen frontend baseline and regression contract.
- Source catalog status and ambiguity handling.
- Django model/schema design and migration-state strategy.
- RBAC, transfer rules and scoped query/service paths.
- Assignment, attempt, autosave, submit, reopen and cancellation lifecycle.
- Version/hash immutability and scoring trace.
- Student result/report denial at template, serializer, API and report layers.
- Counselor/supervisor independence and technical-admin boundaries.
- Audit/security logging and sensitive-metadata exclusions.
- Confidential report generation.
- Backup, restore, deployment and CI configuration.

## Evidence reviewed

- CSS SHA-256: `d06948e664f6e4326f57962a23e43ed46e0871e61ef1896c39f5cc80451ca4a1`.
- Nine route/page baselines, each with desktop and mobile screenshot: 18 images.
- Nine raw and nine normalized DOM snapshots: 18 HTML fixtures.
- Dependency-free pytest suite: 27 passed.
- Watcher JSON gate: 13 catalog entries, 4 publication candidates, 9 disabled/needs expert review, 0 Critical/High/Medium findings.
- Model declaration fingerprint: `45040217a94fa11a8b15c959906ce83e3abd640b1c5547277a0b82db91cc0828`.
- Python bytecode compilation and Git whitespace checks: passed.

## Closed findings

1. **Student-facing psychological-description leak** — source interpretation was removed from the student serializer/card path.
2. **Internal-state leakage** — student-visible status is now mapped to `Not Started`, `In Progress`, or `Completed` equivalents only.
3. **Approver overreach** — psychometric approvers no longer inherit student/result access.
4. **Technical-admin sensitive admin exposure** — response/result/note/attempt models are excluded from generic admin access.
5. **Unapproved publication** — a matching publication approval and hashes are mandatory.
6. **Historical drift in reports** — execution-time test and hierarchy snapshots are used.
7. **Reopen evidence loss** — prior responses/results are preserved in immutable submission history.
8. **Non-immutable result scope** — in-progress and reopened attempts are excluded from professional result/report retrieval.
9. **Review race condition** — review writes use transactions and row locks.
10. **Forwarded-IP spoofing** — proxy headers are trusted only under explicit configuration.
11. **Cross-worker authentication throttle gap** — persistent failure tracking was added and multi-replica requirements documented.
12. **Unsafe/ambiguous boolean parsing** — supervisor review input is strictly validated.
13. **Migration drift fragility** — initial migration state is frozen and guarded by a reviewed declaration fingerprint.
14. **Backup integrity/tooling gap** — encrypted, checksummed backup and verified restore tooling are included in the image.

## Psychometric fidelity disposition

The code does not infer missing scoring rules. Four source-verified candidates may be approved/published through the explicit approval workflow. Nine instruments with missing or contradictory reverse keys, mappings, option ranges, or thresholds remain disabled/`NEEDS_EXPERT_REVIEW`. Publication and assignment gates are enforced independently of frontend visibility.

## Authorization disposition

The reviewed design contains an absolute deny for student result and report access. Counselor and supervisor access is limited by active organization relations and assignment-time history. Previous counselors cannot retrieve new post-transfer data. Technical administrators have no psychological content access by default; exceptional access requires an explicit permission and audit trail.

## Environmental release conditions

The following could not be executed in this isolated container and are therefore mandatory release conditions rather than approved evidence:

1. A green `.github/workflows/ci.yml` run with Django/DRF installed, PostgreSQL 17, migrations from an empty database, full pytest-django/DRF tests, Playwright screenshot/DOM comparison, Ruff, Bandit, and pip-audit.
2. A clean Docker Compose start plus encrypted backup and restore drill in a separate non-production environment.

Any failure reopens the relevant phase and prevents production approval.
