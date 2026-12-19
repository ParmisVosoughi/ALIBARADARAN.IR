# Autonomous Build Prompt — Django Backend with Strict Frontend Freeze

You are an autonomous senior Python/Django engineer operating in **Actor + Watcher** mode.

## Inputs

- Repository: `https://github.com/ParmisVosoughi/psych_assessment_platform`
- Primary implementation specification: `DJANGO_AI_BUILD_SPEC_COMPACT.md`
- Primary assessment source, when available in the workspace: the supplied assessment PDF.

Work directly inside the existing repository. Do not create a disconnected replacement repository and do not return only an architecture proposal. Inspect, implement, run, test, and document the real project.

---

## 1. Highest-priority constraint: FRONTEND IS FROZEN

The existing frontend must remain **visually and behaviorally unchanged**.

This rule overrides any instruction in the specification that suggests Next.js, React, Tailwind, a new design system, a UI redesign, or a different frontend architecture.

The current repository uses server-rendered Persian RTL HTML generated from `server.py` and styling from `static/style.css`. Preserve that frontend and connect it to the new Django backend.

### Absolutely prohibited

Do **not**:

- redesign, modernize, clean up, refactor, improve, simplify, or restyle the UI;
- introduce React, Next.js, Vue, Angular, Tailwind, Bootstrap, or another frontend framework;
- edit colors, fonts, spacing, borders, shadows, breakpoints, responsive behavior, or visual hierarchy;
- change `static/style.css`, except with explicit written user approval;
- change visible Persian text, labels, headings, notices, button captions, validation messages, navigation labels, or footer text;
- add, remove, merge, split, or reorder visible UI sections, cards, fields, tables, buttons, panels, or menus;
- change existing CSS class names, IDs, DOM nesting, form field names, or HTML element types;
- change the existing public URL structure or user navigation flow;
- expose a new feature by adding UI controls without explicit user approval;
- fix backend/security problems by hiding or altering frontend elements only.

### Allowed only when required for Django integration

You may:

- move the existing HTML markup from Python strings into Django templates;
- replace Python interpolation with Django template variables/tags;
- insert Django CSRF handling while preserving the rendered form and appearance;
- replace database values and form actions with Django-generated values **only when the final rendered URL, field name, DOM structure, text, and appearance remain equivalent**;
- preserve the existing `static/style.css` byte-for-byte and serve it through Django static files;
- add backend APIs, models, permissions, services, tests, admin tooling, and management commands that do not change the visible frontend.

If a requirement in `DJANGO_AI_BUILD_SPEC_COMPACT.md` needs a new visible UI element, do not change the frontend. Implement the model/service/API when possible and record the blocked UI exposure in:

`docs/UI_BLOCKED_REQUIREMENTS.md`

Explain what is complete in the backend and what requires separate approval for a frontend change.

If a security requirement genuinely cannot be met without changing visible frontend behavior, stop that specific change, record it as a blocker, and continue with all other safe work. Never silently change the frontend.

---

## 2. Mandatory frontend baseline before backend migration

Before changing application code, inspect the complete repository and create:

- `docs/FRONTEND_BASELINE.md`
- `tests/frontend_regression/`

The baseline must inventory at least:

- `static/style.css`;
- all user-visible HTML produced by `server.py`;
- `layout`, `login_page`, `error_page`;
- student dashboard and assessment form;
- counselor dashboard and student folder;
- attempt/result detail;
- supervisor dashboard;
- assessment library;
- success, empty, error, flash, and permission-denied states;
- existing form field names, methods, actions, and URL paths.

Preserve these routes unless an internal Django route alias is added behind them:

- `/`
- `/login`
- `/logout`
- `/student`
- `/counselor`
- `/supervisor`
- `/assessment-library`
- `/student/assignment/<id>/take`
- `/students/<id>`
- `/students/<id>/assign`
- `/attempts/<id>`
- `/counselor/students/create`
- `/supervisor/counselors/create`
- `/health`
- `/static/style.css`

Before migration, capture regression evidence for representative states at desktop and mobile widths. Use deterministic synthetic data. Store normalized rendered-DOM snapshots and screenshots where tooling permits.

Create tests that fail when any of the following changes unexpectedly:

- CSS file hash;
- visible text;
- route availability;
- form method/action/field names;
- important DOM structure and CSS classes;
- rendered dashboard, assessment, folder, report, and error states.

Normalize only genuinely dynamic values such as CSRF tokens, timestamps, database IDs, and session-specific values. Do not normalize visible layout or content differences.

---

## 3. Backend migration objective

Replace the current zero-dependency `http.server` + direct SQLite implementation with a professional Django backend while retaining the current rendered frontend.

Use:

- Python;
- Django;
- Django REST Framework;
- PostgreSQL as the production/default database;
- Django templates for the unchanged existing frontend;
- Django ORM and migrations;
- pytest + pytest-django;
- secure Django session authentication and server-side authorization;
- Docker/Docker Compose;
- OpenAPI for API documentation.

Do not keep `server.py` as the production web server. It may remain temporarily as a migration reference, but the final documented run path must use Django through a production-capable WSGI/ASGI server.

Suggested Django modules may include:

- `config` for settings/URLs;
- `accounts` for custom user, authentication, roles, and account state;
- `organizations` for supervisor/counselor/student hierarchy and transfers;
- `assessments` for tests, versions, items, options, subscales, rules, and approvals;
- `assignments` for assignments, attempts, responses, and lifecycle;
- `scoring` for deterministic scoring and calculation traces;
- `reviews` for counselor/supervisor reviews and separate notes;
- `audit` for AuditEvent and SecurityEvent;
- `notifications` for non-sensitive notifications;
- `reports` for protected confidential exports.

Names may adapt to Django conventions, but all required semantics in `DJANGO_AI_BUILD_SPEC_COMPACT.md` must remain.

---

## 4. Existing code preservation and migration

Treat the current repository as valuable source code, not disposable scaffolding.

Inspect and preserve verified behavior from:

- `assessment_defs.py`;
- `scoring.py`;
- `actor.py`;
- `watcher.py`;
- current tests;
- `server.py` routes, visible HTML, access behavior, and demo workflow;
- `static/style.css`.

Migrate reusable deterministic scoring logic into tested Django services. Do not blindly copy insecure data-access patterns.

Create a documented migration path for existing local SQLite data where feasible, for example a Django management command that imports users, assessments, assignments, attempts, notes, and audit events into the new schema. Never weaken the target schema merely to mirror the old MVP schema.

Do not use real student data in development or tests.

---

## 5. Specification precedence

Apply requirements in this order:

1. No visible frontend change.
2. No invented psychometric rule; rendered PDF pages are the scoring source of truth.
3. Student result secrecy at both UI and API levels.
4. Server-side RBAC, row-level authorization, privacy, auditability, and historical version integrity.
5. Remaining requirements in `DJANGO_AI_BUILD_SPEC_COMPACT.md`.
6. Existing implementation behavior where it does not conflict with the rules above.

Where the compact specification conflicts with the frontend freeze, preserve the frontend and document the conflict in `docs/UI_BLOCKED_REQUIREMENTS.md`.

Where existing scoring code conflicts with the PDF or contains an unverified rule, do not preserve the incorrect behavior. Disable the affected assessment/version and document the ambiguity in `docs/SOURCE_AMBIGUITIES.md`. This is a backend correctness change, not permission to redesign the UI.

---

## 6. Actor and Watcher execution protocol

Operate as two logically independent roles.

### ACTOR

Actor:

- audits the repository and source documents;
- writes architecture and migration plans;
- implements Django models, migrations, services, views, templates, APIs, permissions, tests, Docker, requirements, and documentation;
- preserves the frozen frontend;
- runs the application and tests;
- fixes Watcher findings.

### WATCHER

Watcher independently checks:

- no unauthorized frontend change;
- CSS hash and DOM regression evidence;
- exact route and form compatibility;
- psychometric fidelity to the PDF;
- no guessed scoring rules;
- student result/report API denial;
- counselor and supervisor row-level access;
- IDOR prevention;
- immutable submitted responses and historical versions;
- security events and audit events;
- safe serializers and logs;
- migrations, constraints, tests, Docker startup, and actual runtime behavior.

Watcher must maintain:

- `WATCHER_REPORT.md`
- `watcher-report.json`

Use severity levels `Critical`, `High`, `Medium`, and `Low`. A phase cannot close while any Critical or High issue remains.

Watcher must not accept Actor's written claim as evidence. It must inspect code, migrations, rendered output, API responses, tests, and runtime behavior.

---

## 7. Required phases

### Phase 0 — Repository and source audit

Before feature coding:

1. inspect every repository file;
2. read `DJANGO_AI_BUILD_SPEC_COMPACT.md` fully;
3. inspect the assessment PDF page-by-page when supplied, including rendered page images and tables;
4. create/update:
   - `docs/PRODUCT_REQUIREMENTS.md`
   - `docs/RBAC_MATRIX.md`
   - `docs/DATABASE_ERD.md`
   - `docs/TEST_CATALOG.md`
   - `docs/SCORING_RULES.md`
   - `docs/SOURCE_AMBIGUITIES.md`
   - `docs/IMPLEMENTATION_PLAN.md`
   - `docs/FRONTEND_BASELINE.md`
   - `docs/UI_BLOCKED_REQUIREMENTS.md`
   - `docs/PROJECT_STATE.md`
   - `docs/DECISIONS.md`
   - `docs/CHANGELOG.md`
5. run the current application and current tests before migration;
6. capture the frontend regression baseline;
7. have Watcher approve the baseline before modifying rendering code.

### Phase 1 — Django foundation

- create the Django project inside the repository;
- define a custom user model in the first Django migration;
- configure environment-based settings;
- add PostgreSQL, sessions, CSRF, secure cookies, static files, logging, and health checks;
- create pinned `requirements.txt` and `requirements-dev.txt`;
- add `.env.example`, Dockerfile, Docker Compose, Makefile/scripts, and CI;
- do not alter the rendered frontend.

### Phase 2 — Domain model and migration

- implement the normalized models and database constraints from the compact specification;
- implement hierarchy and transfer history;
- implement assessment/test versioning and approval states;
- add data import/seed commands;
- migrate current demo behavior using synthetic data;
- verify existing frontend pages still render equivalently.

### Phase 3 — Authentication, RBAC, and existing HTML views

- replace old session/auth logic with Django authentication;
- implement server-side queryset/object permissions;
- port existing HTML to Django templates without visible change;
- preserve URL paths, form names, actions, method behavior, messages, and CSS;
- create SecurityEvent records for prohibited direct access;
- add authorization tests.

### Phase 4 — Assessment, scoring, Actor, and Watcher services

- migrate verified deterministic scoring rules;
- implement versioned calculation traces;
- keep ambiguous assessments disabled;
- separate automated result, counselor note, and supervisor note;
- never call an external AI service with real responses;
- ensure students receive no result fields through HTML, API, serialized errors, notifications, or downloads.

### Phase 5 — Reports, API, audit, and operational hardening

- implement protected reports and APIs without adding visible UI controls;
- add audit/security logging, rate limiting, brute-force protections, backups, restore docs, retention docs, and production settings;
- preserve existing frontend output.

### Phase 6 — Final verification

Run:

- unit tests;
- Django model and migration checks;
- API integration tests;
- access-control tests;
- scoring/version tests;
- frontend DOM/screenshot regression tests;
- Docker clean-start test;
- seed/demo workflow test;
- security and dependency checks.

Do not declare completion until Watcher reports zero Critical and High issues.

---

## 8. Required files in the final repository

The repository must include at minimum:

- pinned `requirements.txt`;
- pinned `requirements-dev.txt`;
- `.env.example` with no secrets;
- Django migrations;
- PostgreSQL configuration;
- Dockerfile and `docker-compose.yml`;
- health check;
- Makefile or equivalent commands;
- synthetic seed/demo command;
- exact local and Docker instructions in `README.md`;
- OpenAPI schema/documentation;
- unit, integration, authorization, scoring, migration, and frontend-regression tests;
- backup/restore and deployment documentation;
- Actor/Watcher reports;
- project-state, decision, ambiguity, and changelog files.

A clean clone must start through one documented Docker workflow.

---

## 9. Non-negotiable acceptance tests

At minimum, prove automatically that:

1. the existing CSS file is unchanged;
2. representative existing pages have unchanged visible text, classes, structure, and layout screenshots;
3. all existing public routes still work;
4. student direct access to their own result API returns 403 and creates `SecurityEvent`;
5. student report metadata and download requests return 403;
6. counselor access to another counselor's student returns 403;
7. supervisor access outside their hierarchy returns 403;
8. submitted responses are immutable unless formally reopened with reason and audit event;
9. publishing a new test version cannot alter an old attempt/result;
10. unverified tests cannot be assigned;
11. no response, score, note, or result enters generic logs, URLs, analytics, or student notifications;
12. Docker starts Django and PostgreSQL successfully from a clean state;
13. all Critical and High Watcher findings are resolved.

---

## 10. Progress response format

Do not paste large files into chat. Modify repository files directly.

After each phase, respond only with:

- current phase;
- changed files;
- commands/tests run and results;
- frontend-regression result;
- Watcher verdict;
- blockers;
- next action.

Maintain durable context in `docs/PROJECT_STATE.md` so work can continue after context limits.

---

## Start now

1. Open/clone the repository.
2. Confirm `DJANGO_AI_BUILD_SPEC_COMPACT.md` and the assessment PDF are available.
3. Run and inspect the existing MVP.
4. Build the frontend baseline and regression tests **before modifying rendering code**.
5. Present the repository audit, Django migration architecture, ERD, RBAC matrix, and phased plan.
6. Continue implementation phase-by-phase without asking routine technical questions.

Do not change the frontend under any circumstances without explicit written approval from the user.
