# AI Build Specification — Persian Student Assessment Platform (Django)

> **Execution prompt for an autonomous coding AI.** Build the real project in the repository; do not merely describe it. Keep progress concise and store durable context in project files rather than repeating this specification in chat.

## 1. Mission and non-negotiable rules

Build a production-ready, secure, Persian-language, fully RTL platform for administering academic and psychological questionnaires to students.

The platform is **not** a medical or psychiatric diagnostic system. It may only:

1. Show questionnaire forms exactly as defined by the supplied source PDF.
2. receive, autosave, submit, and store responses;
3. calculate scores/classifications only from explicit PDF rules;
4. expose results only to the responsible counselor and authorized supervising counselor;
5. keep every score, subscale, classification, interpretation, chart, note, and report hidden from students at both UI and API levels;
6. reproduce only source-based interpretation text—never generate a diagnosis, treatment recommendation, risk inference, or novel psychological conclusion.

**Source-of-truth rule:** the rendered PDF pages are authoritative. Compare extracted text/OCR with page images. Never infer missing questions, options, option order, score values, reverse keys, subscales, norms, cutoffs, or interpretations from general knowledge. Ambiguous instruments must remain disabled until formally verified.

## 2. Mandatory technology and repository standard

Use this stack unless a valid existing repository requires a compatible adaptation:

- **Backend:** Python + Django + Django REST Framework.
- **Database:** PostgreSQL.
- **Frontend:** Next.js/React with TypeScript and accessible RTL components. If a usable frontend already exists, preserve and integrate it.
- **Background work:** Celery + Redis only where justified (notifications/report generation); avoid unnecessary complexity.
- **API documentation:** OpenAPI.
- **Testing:** pytest/pytest-django, API integration tests, and browser E2E tests.
- **Deployment:** Docker/Docker Compose, production WSGI/ASGI server, environment-based settings.
- **Scoring arithmetic:** integer or Decimal only; no avoidable float calculations.

### Required run/install files

The final repository **must** contain and use:

- `requirements.txt` with fully pinned runtime dependencies actually used by the backend;
- `requirements-dev.txt` with pinned development/test dependencies;
- frontend `package.json` plus lockfile;
- `.env.example` containing every required variable but no secrets;
- `Dockerfile`(s), `docker-compose.yml`, health checks, and persistent database/media volumes;
- `README.md` with exact copy-paste commands for Docker and native local execution;
- migrations, synthetic demo seed command/data, and documented demo accounts;
- `Makefile` or equivalent scripts for setup, run, migrate, seed, test, lint, and format;
- CI configuration for lint, type checks, tests, migration drift/check, dependency/security checks, and build.

A fresh developer must be able to run the full platform with one documented Docker workflow. Do not leave undocumented manual steps, unpinned `pip install` commands, fake imports, TODO-only modules, placeholder APIs, or pseudo-code.

## 3. Dual-agent operating mode

The AI must operate as two logically independent agents.

### ACTOR

Actor analyzes requirements, designs architecture/database/UI, writes backend/frontend code, imports assessment definitions, implements scoring/versioning/RBAC, writes migrations/tests/docs, runs commands, and fixes Watcher findings.

### WATCHER

Watcher is an independent quality gate for psychometric fidelity, security, privacy, access control, data integrity, versioning, tests, and actual runtime behavior. Watcher may review/reject/approve but must not silently rewrite scoring logic.

Watcher must inspect source files, code, schemas, migrations, endpoints, permissions, tests, generated reports, and running behavior—not Actor's claims alone. It must generate/update:

- `WATCHER_REPORT.md`
- `watcher-report.json`

Issue severities: `Critical`, `High`, `Medium`, `Low`. No phase or deployment is approved while any Critical or High issue remains.

### Phase gate loop

For every phase:

1. Actor writes a short phase plan.
2. Actor implements files directly in the repository.
3. Actor reports changed files and commands/tests run.
4. Watcher independently reviews evidence and records issues.
5. Actor fixes all accepted findings.
6. Watcher retests and either approves or rejects the phase.

## 4. Context/token control

To avoid context-limit failure:

- Never repeat the full specification after initialization.
- Maintain `docs/PROJECT_STATE.md` (current phase, completed work, blockers, next action; concise), `docs/DECISIONS.md`, and `docs/CHANGELOG.md`.
- Keep each chat progress message to: phase, changed files, test results, Watcher verdict, blockers, next action.
- Write large code/configuration into repository files rather than pasting it into chat.
- Continue autonomously through technical choices. Stop only when a missing/contradictory psychometric source prevents safe implementation; record it instead of guessing.

## 5. Phase Zero — mandatory before feature coding

Read the complete PDF page-by-page, including rendered page images and tables. Create these real files first:

- `docs/PRODUCT_REQUIREMENTS.md`
- `docs/RBAC_MATRIX.md`
- `docs/DATABASE_ERD.md`
- `docs/TEST_CATALOG.md`
- `docs/SCORING_RULES.md`
- `docs/SOURCE_AMBIGUITIES.md`
- `docs/IMPLEMENTATION_PLAN.md`

For every instrument, record source pages, exact questions/options/order, option-to-score mapping, reverse items, subscales, theoretical min/max, interpretation bands, ambiguities, publication eligibility, and verification evidence. Never mark an instrument Verified solely from OCR.

## 6. Roles, hierarchy, and server-side authorization

### Roles

| Role | Authorized capabilities | Mandatory restrictions |
|---|---|---|
| Student | Sign in; view assigned assessments and name/description/question count/deadline/status; start/continue; autosave; submit; see only `Not Started`, `In Progress`, `Completed` and final receipt confirmation | No score/result/subscale/classification/interpretation/chart/note/report/comparison/trend. Direct result/report API access returns **403** and creates `SecurityEvent`. |
| Counselor | Only assigned students; search/filter; student folder; assign verified/published tests; deadline; cancel if not started; view status/raw responses when authorized/scores/subscales/source classification/version/trace; approve or reject automated result; add separate professional note/summary; see supervisor note; export confidential PDF; view event history | No access to another counselor's students. Automated result and human note remain separate. |
| Supervising Counselor | Only counselors under active supervision and their students; drill down counselor→student→attempt; view responses/results/counselor review; add separate supervisor note; filter unreviewed; mark re-review; export confidential report | No access outside supervision; cannot edit counselor's original note. |
| Technical Administrator | Create/disable users; roles/permissions; counselor-supervisor and student-counselor links; assessment/version administration; enable/disable ambiguous instruments; audit/security logs | No psychological result content by default. Exceptional access requires explicit permission and audit evidence. |

### Hierarchy and transfer

`Organization → Supervising Counselor → Counselor → Student`.

- Each counselor has one active supervisor unless an approved business rule says otherwise.
- Each student has one active counselor at a time.
- Transfer preserves all historical records, closes the previous active relation, creates a new relation, and writes an audit event.
- Previous counselors cannot access new post-transfer data unless an explicit policy grants it.
- New supervisors' access to historical data follows organization policy and must be tested.
- Authorization must be enforced in Django querysets/services/object permissions; hiding UI controls is never sufficient.

## 7. Student record and lifecycle

### Student folder

Store and display to authorized staff:

- basic data: name, student code, grade, school/center, DOB/age when needed, gender only when source norms require it, active counselor/supervisor, account status, created date;
- assignments: test/version, assigned by/date, deadline, status, start/submission dates;
- independent attempt records: attempt ID, test and scoring versions, raw responses, item/subscale/total scores, exact source classification/description, verification status, counselor approval/rejection and dates, separate counselor/supervisor notes, source pages, rule validity, creation date.

Multiple administrations are separate date-ordered records. **Never** create trend charts, progress/decline percentages, longitudinal comparison, prediction, ranking, class comparison, or average psychological-score dashboards.

### Lifecycle

Use explicit state transitions:

`Draft → Assigned → Started → Submitted → AutoScored → PendingCounselorReview → CounselorApproved | NeedsRevision → SupervisorReviewed → Archived`

Also support `Cancelled`. Requirements:

- only Verified+Published test versions may be assigned;
- one active attempt per assignment;
- autosave with ownership checks and concurrency protection;
- validate completeness before submission;
- submitted answers become immutable;
- reopening requires authorized role, reason, and AuditEvent;
- scoring runs only on the backend immediately after submission;
- student receives only: «پاسخ‌های شما با موفقیت ثبت شد.»;
- counselor is notified; supervisor can view review status.

Document any product-level ambiguity around visibility of Assigned/Started/Completed states while preserving the above student workflow and absolute result secrecy.

## 8. Configuration-driven, versioned assessment engine

Do not hardcode instruments in views/components. Define them in validated structured data/database records and import them through a safe management command/admin workflow.

Minimum model/schema concepts:

- `Test`: stable identity/code/title.
- `TestVersion`: original title, author/year/language/instructions/population/source file+pages/version/status/verification/approval metadata; immutable after publication.
- `TestItem`: item number/text/required/option set/scoring direction/source page/display order.
- `OptionSet` and `TestOption`: code/label/raw value/score value/order.
- `TestSubscale` and item mapping: code/title/items/aggregation/min/max.
- `ScoringRule` and `InterpretationBand`: exact boundaries/labels/descriptions/source page.
- `ScoreResult`: raw answers, item scores, subscale scores, total, band/text, scoring version, sources, verification status, and authorized-only `calculationTrace` showing every conversion.

Any change to question text/order, options/scores, reverse key, subscale, cutoff, interpretation, or instructions creates a new `TestVersion`. Every attempt stores immutable `test_version_id` and `scoring_version_id`. Historical results must never be recalculated against a newer definition.

Version approval stores approver identity/role/date/description/source file plus assessment-version hash and scoring-rule hash. Allowed statuses: `Draft`, `NeedsExpertReview`, `Verified`, `Published`, `Retired`; assignment requires prior Verified then Published.

## 9. Initial assessment registry — verify against rendered PDF

The following is a compact starting registry, not permission to skip PDF review.

| Instrument | Initial source rules to verify | Required status/ambiguity handling |
|---|---|---|
| Savari Concentration Skills | 13 items; 1–5; voluntary 1–8, involuntary 9–13; sum each dimension | No low/medium/high bands unless source explicitly provides them. |
| Study Habits | 45 items; normal `Always/most=2`, `Sometimes=1`, `Rarely/never=0`; reverse: 6,9,13,15,24,26,34,36,37,41,42; max 90; 8 domains; gender-specific norms | Source subscale table appears to omit item 39. Record ambiguity; do not verify affected subscales until specialist approval. |
| Orly & Giordano Stress | 14 items; subscales: time urgency 1,3,8,12,13,14; competitiveness 2,4,9,10; overstriving/multitasking 6,11; inadequate planning 5,7; source-specific A/B point rule; total ≥5 vs <5 wording | Reproduce exact source wording; never present as clinical diagnosis. |
| Friedman Test Anxiety | 23 items; 0–3; reverse 1–8 and 13–22; social humiliation 1–8, cognitive error 9–17, tension 18–23; higher total means **lower** anxiety | No invented thresholds; UI must make score direction unmistakable to authorized staff. |
| Bresó Academic Burnout | 15 items; visible table appears 1–7; exhaustion 1,4,7,10,13; cynicism 2,5,11,14; efficacy 3,6,8,9,12,15 reversed; source bands 15–37, 37–60, >60 | Record 5-point-vs-7-option contradiction and overlapping boundaries at 37/60; choose no production convention without documented specialist/source decision. |
| Harter Academic Motivation | 33 items; 1–5; reverse 3,4,5,9,10,15,16,19,21,27,31; source bands 33–66, 66–99, >99 | Boundaries overlap; document verified non-overlapping interpretation only after source decision. Do not invent subscales. |
| Tuckman Procrastination | 16 items; `Almost always=4`, `Often=3`, `Sometimes=2`, `Rarely=1`; higher means more procrastination | No invented interpretation thresholds. Keep independent from Solomon. |
| Solomon Academic Procrastination | PDF form contains 22 items | Keep Draft/disabled until verified scoring key, reverse items, subscales, and thresholds exist. No inferred score. |
| SMART Goal-Setting | 20 yes/no; Yes=1; ≥15 fully defined/SMART; 7–14 moderate/source wording; ≤6 source wording | Results staff-only; preserve source wording accurately without adding stigmatizing AI commentary. |
| Jinks & Morgan Student Self-Efficacy | 30 items; four options; PDF has direct/reverse lists and claims three 10-item subscales | Item 27 appears absent from both keys and mappings are unclear. Keep Draft/disabled; never guess item 27 or subscales. |
| Hill Perfectionism | 58 items; 1–4; six PDF factors: interpersonal sensitivity, striving for excellence, organization/order, perceived parental pressure, purposefulness, high standards for others; source bands 58–116, 116–174, ≥174 | Extract every factor mapping exactly; overlapping boundaries require documented resolution before publication. |
| Rumination–Reflection Scale (RSS) | 11 items; 0–4; reflection 2,9,11; introspection 1,3,7; brooding 4,5,6,8,10 | Negative wording exists but reverse key is not explicit. Keep disabled or `NeedsExpertReview`; never infer reverse scoring. |
| Connor–Davidson Resilience (CD-RISC) | 25 items; five response options visible; source text appears to say 0–5 | Option-count/score-range inconsistency. Keep Draft/disabled; no invented thresholds. |

## 10. Core data model

Implement normalized Django models (names may adapt, semantics may not):

`Organization, User, Role, Permission, UserRole, SupervisorCounselorRelation, CounselorStudentRelation, StudentProfile, Test, TestVersion, TestItem, TestOptionSet, TestOption, TestSubscale, TestSubscaleItem, ScoringRule, InterpretationBand, TestAssignment, TestAttempt, TestResponse, ScoreResult, SubscaleResult, CounselorReview, CounselorNote, SupervisorReview, SupervisorNote, TestApproval, AuditEvent, Notification, SecurityEvent`.

All records need UUID/secure IDs, `created_at`, `updated_at`; sensitive records also store creator/actor. Prefer soft deletion/retention states for sensitive data. Add constraints/indexes for active hierarchy relations, one active attempt, unique item number per version, immutable submitted responses, and efficient authorized lookups.

## 11. Security and privacy requirements

Implement and test:

- custom Django user model from the first migration;
- strong password hashing, secure session/cookie settings, CSRF protection, optional staff 2FA, session expiry, rate limiting, brute-force protection;
- server-side row/object authorization and IDOR prevention for every endpoint and file download;
- generic 403 responses plus `SecurityEvent` for unauthorized access;
- TLS-ready deployment and supported at-rest encryption for especially sensitive fields/backups;
- login/logout, result access, report generation/download/print, account/role/link/version changes in audit logs;
- no answers/scores/notes in generic application logs, URLs, analytics, error trackers, notification bodies, or frontend storage;
- no external AI processing of real responses without explicit written authorization;
- synthetic-only development/test data;
- secure backups, restore procedure, retention/deletion policy, immediate account disable;
- report files protected by authorization, non-guessable identifiers, short-lived access where applicable, and `CONFIDENTIAL / محرمانه` watermark;
- safe serializers that never accidentally include staff-only fields in student responses.

## 12. UI and notification rules

UI must be fully Persian, RTL, responsive, accessible, mobile-friendly, readable, high-contrast, and include loading/empty/error/success states. General notifications must contain no sensitive content.

- Student: assessment cards, question count, deadline, status, start/continue; progress bar may show answered count only, never psychological progress; post-submit receipt only.
- Counselor: operational counts only (students, assignments, completions, pending reviews), student table/folder, assignment, result detail, review/note pages. No average scores or rankings.
- Supervisor: counselor list, student count, pending review, drill-down, supervisory note, re-review marker.

Permitted notifications:

- Student: new assignment, approaching deadline, responses recorded—never result/score.
- Counselor: assessment completed, result ready for review, supervisor note added.
- Supervisor: result marked/approved/requires supervisory review.

## 13. Confidential report

Authorized counselor/supervisor report must include student, counselor, supervisor, instrument, administration date, test/scoring versions, total/subscales/source classification and description, separate counselor/supervisor notes, report ID/date, `محرمانه` watermark, and statement: «این نتیجه به‌تنهایی تشخیص بالینی محسوب نمی‌شود.»

Students must receive 403 from both report metadata/API and file download endpoints, including guessed IDs.

## 14. Required tests and acceptance evidence

For every Published instrument, automatically test:

1. minimum and maximum possible scores;
2. every option's score;
3. every reverse-scored item;
4. each subscale and total aggregation;
5. every interpretation boundary with no overlap/gap;
6. theoretical range consistency;
7. every scored item included exactly once unless source explicitly says otherwise;
8. no accidental subscale omission/duplication;
9. calculation trace;
10. version immutability and proof that publishing v2 cannot change a v1 attempt.

Mandatory authorization/E2E scenarios:

- student requests own result API → 403 + SecurityEvent;
- counselor requests another counselor's student → 403;
- supervisor requests student outside their supervision → 403;
- student edits submitted responses → rejected unless formally reopened;
- v2 publication leaves v1 result unchanged;
- previous counselor requests new post-transfer data → denied by transfer policy;
- student guesses confidential report ID → 403 + SecurityEvent.

Also test autosave, duplicate submissions, concurrency/idempotency, deadline behavior, cancellation restrictions, serializer field leakage, audit logging, report authorization, disabled ambiguous tests, migrations, seed command, backup/restore documentation, and clean installation.

## 15. Implementation phases

1. **Source review:** all Phase Zero documents; instrument status matrix; Watcher source audit.
2. **Foundation:** Django project/settings/custom user/PostgreSQL/Docker/CI; frontend shell; health checks.
3. **Identity and RBAC:** hierarchy, relations, transfers, permissions, audit/security events.
4. **Assessment engine:** versioned schema/import/approval/hash/scoring trace; verified instruments only.
5. **Student workflow:** assignments, autosave, submit, strict no-result API/UI.
6. **Counselor workflow:** folders, assignment, result/review/notes/export.
7. **Supervisor and technical admin:** supervised scope, separate notes/re-review, limited administration.
8. **Notifications/reports/security hardening:** confidential PDF, logging, rate limits, privacy controls.
9. **Verification:** full unit/integration/E2E suite, threat review, migration/seed/fresh-install test, Watcher closure.
10. **Deployment package:** production settings, domain/TLS guidance, backup/restore/rollback, final runbook.

## 16. Completion gate

The project is complete only when:

- all student/counselor/supervisor panels and limited technical administration work end-to-end;
- server-side hierarchy and transfer rules are proven by tests;
- students cannot access any result or report through UI, API, guessed URL, serializer, or file storage;
- verified instruments match rendered PDF pages and ambiguous instruments remain unassignable;
- all score/RBAC/versioning/security tests pass;
- historical results are immutable;
- audit/security logs are complete but contain no psychological payloads;
- no real student data exists in development/test;
- no ranking, comparison, trend, prediction, or extra-PDF psychological analysis exists;
- fresh Docker setup succeeds using documented commands;
- `requirements.txt` and all lock/config files are present, pinned, and reproducible;
- Watcher reports **0 Critical and 0 High** issues.

## 17. Start instruction

Begin now. Inspect the supplied PDF and repository, create the Phase Zero files, propose the concrete architecture/ERD/RBAC/status matrix, then implement phase-by-phase using the Actor→Watcher gate. Do not ask for routine confirmations. Do not guess psychometric rules. Write working files, run the project and tests, and provide evidence for every approval.
