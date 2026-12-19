# Persian Student Assessment Platform — Django

A secure Persian/RTL platform for assigning and scoring source-defined academic and psychological questionnaires. The existing server-rendered frontend is frozen: its routes, forms, visible copy, DOM structure, CSS, and desktop/mobile appearance are protected by baseline evidence and regression tests.

## Safety boundary

This platform is not a medical or psychiatric diagnostic system. Students can complete assigned questionnaires, but can never retrieve scores, classifications, interpretations, notes, subscales, calculation traces, or reports through the UI, API, guessed URLs, or report downloads. Only explicitly source-verified and psychometrically approved versions are assignable. Ambiguous source definitions remain disabled.

## Stack

- Python 3.13, Django 5.2 LTS, Django REST Framework
- PostgreSQL 17 in Docker/production; SQLite is a local smoke-test fallback only
- Server-rendered Django templates using the preserved Persian RTL frontend
- Gunicorn, WhiteNoise, ReportLab, Docker Compose, Caddy example
- pytest/pytest-django, Playwright/Chromium regression evidence, Ruff, Bandit, pip-audit

## Fastest local run: Docker

1. Copy the environment file:

```bash
cp .env.example .env
```

2. Replace at least `DJANGO_SECRET_KEY`, `POSTGRES_PASSWORD`, and `BACKUP_ENCRYPTION_PASSPHRASE` in `.env`.

3. Start the stack:

```bash
docker compose up --build
```

4. In another terminal, create synthetic demo data:

```bash
docker compose exec web python manage.py seed_demo --with-completed
```

5. Open `http://localhost:8000/login`.

The container entrypoint runs deployment checks, verifies migration/model drift, verifies the frozen CSS/route contract, applies migrations, and collects static files before starting Gunicorn.

## Demo accounts

All seed data are synthetic. The local demo password is `Demo123!`.

| Role | Email |
|---|---|
| Student | `sarina@example.com` |
| Student with completed attempt | `mohammad@example.com` |
| Counselor | `afshari@example.com` |
| Technical administrator | `admin@example.com` |

Never enable `DEMO_SEED=1` or use demo credentials in production.

## Native local run

PostgreSQL is recommended. With Python 3.13 and a reachable PostgreSQL instance:

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
cp .env.example .env
python manage.py migrate
python manage.py seed_demo --with-completed
python manage.py runserver
```

For a lightweight local-only smoke test, omit `DATABASE_URL` to use `db.sqlite3`. PostgreSQL remains mandatory for deployment and CI integration verification.

## Verification commands

```bash
python manage.py check
python manage.py check_migration_drift
python manage.py check_frontend_freeze
python manage.py makemigrations --check --dry-run
pytest -q
ruff check .
bandit -q -r platform_core api webui config -x platform_core/migrations
pip-audit -r requirements.txt
python scripts/capture_django_regression.py
python scripts/compare_frontend_regression.py
```

The frontend baseline is under `tests/frontend_regression/baseline/` and includes 18 Chromium screenshots, normalized/raw DOM snapshots, route/form inventory, and the frozen CSS SHA-256.

## Assessment import and approval

The configuration-driven catalog is in `data/assessment_catalog.json` and `assessment_defs.py`.

```bash
python manage.py import_assessments
```

Only the four source-verified instruments are published by a psychometric approver in the demo workflow. Nine ambiguous instruments remain `NEEDS_EXPERT_REVIEW` and cannot be assigned. Do not repair missing reverse keys, thresholds, option scores, subscale mappings, or interpretation bands from general knowledge.

## Legacy SQLite migration

The repository originally used a zero-dependency SQLite MVP. Import it read-only into the normalized Django schema:

```bash
python manage.py import_legacy_sqlite /path/to/legacy.sqlite3 \
  --organization-slug legacy-school \
  --organization-name "Legacy School"
```

Legacy password hashes are not reused. Imported users receive unusable passwords unless a temporary password is explicitly provided. Legacy scores are marked `LEGACY_IMPORTED_REVIEW_REQUIRED`; unknown definitions remain disabled and must not be treated as source-verified.

## Backup and restore

The Docker image includes `pg_dump`, `pg_restore`, and OpenSSL. Encrypted backup is the default:

```bash
export DATABASE_URL='postgresql://...'
export BACKUP_ENCRYPTION_PASSPHRASE='a-long-secret-held-outside-the-repository'
python scripts/backup.py
```

Restore verifies the `.sha256` sidecar before decrypting and restoring:

```bash
python scripts/restore.py backups/psychometric-YYYYMMDDTHHMMSSZ.dump.enc --confirm
```

Perform restore drills in a separate environment. Never test a restore against the only production database.

## Deployment

See:

- `docs/DEPLOYMENT.md`
- `docs/BACKUP_RESTORE.md`
- `docs/SECURITY_REPORT.md`
- `docs/ROLE_AND_ACCESS.md`
- `docs/NEW_ASSESSMENT.md`
- `WATCHER_REPORT.md`

The included Caddy example terminates TLS and proxies to the Django container. Production deployment must use managed secrets, encrypted database/storage, restrictive network rules, tested backups, external monitoring, and an institutional retention/incident-response policy.

## Visual assessment builder

Technical administrators and psychometric approvers now have two protected Persian pages:

- `http://localhost:8000/assessment-library/new` — create a new draft assessment and version.
- `http://localhost:8000/assessment-library/<version-id>/builder` — enter response options, questions, reverse-scoring flags, subscales, source rules, interpretation bands, and final scoring settings.

Use `admin@example.com` with the demo password `Demo123!`. Counselors, supervisors, and students receive HTTP 403 from these builder routes. The builder never publishes directly: only `DRAFT` and `NEEDS_EXPERT_REVIEW` versions are editable, and published/retired versions remain immutable.

## ادغام قابلیت‌های «همراه» (جلسات مشاوره، تحلیل عملکرد، ارزیابی مشاوران)
- مدل جدید `ConsultationSession` (مهاجرت `0035_consultation_session`) — بدون تغییر در مدل‌ها/مهاجرت‌های قبلی.
- مشاور: `/counselor/sessions` و `/counselor/analytics`؛ دانش‌آموز: `/student/sessions`؛ ناظر/مدیر ناظر: `/supervisor/performance` (+ خروجی CSV).
- همهٔ شاخص‌ها از داده‌های واقعی محاسبه می‌شوند (`webui/hamrah_metrics.py`، آستانه‌ها با `settings.HAMRAH_THRESHOLDS` قابل تنظیم).
- استایل جدید فقط در `static/hamrah.css`؛ `static/style.css` دست‌نخورده است. تست‌ها: `tests/test_hamrah.py`.


## نقشهٔ راه روانشناختی ترکیبی
- مشاور: `/students/<id>/roadmap` (از صفحهٔ آزمون‌های دانش‌آموز). آخرین نتیجهٔ هر آزمون نمره‌دار به مقیاس ۰ تا ۱۰ برده و در سه سطح سطحی/روان‌شناختی/بنیادین، پیوند بین عوامل و مسیر مرحله‌ای نمایش داده می‌شود. تشخیص بالینی نیست.
- دانش‌آموز: `/student/roadmap`، بدون عدد و برچسب بالینی، فقط پس از «انتشار» توسط مشاور (ذخیره در `DATA_ROOT/psych_roadmap/released.json`). خاموش‌کردن: `PSYCH_ROADMAP_STUDENT_VIEW=0`.
- نگاشت آزمون به عامل از روی عنوان/کد خودکار است؛ برای تعیین جهت نمره یا نگاشت دستی فایل `data/psych_roadmap_overrides.json` بسازید: `{"کد_آزمون": {"factor": "anxiety", "direction": "higher_worse|higher_better|none"}}`.
- آزمونی با `direction=none` در شدت دخالت داده نمی‌شود. مدل یا migration جدیدی اضافه نشده است.
