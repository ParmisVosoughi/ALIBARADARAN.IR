# Legacy SQLite Migration

The original repository used a small zero-dependency SQLite schema. The importer opens the source database read-only, validates required tables, maps users/hierarchy/assignments/attempts, and records one summary AuditEvent.

```bash
python manage.py import_legacy_sqlite legacy.sqlite3 \
  --organization-slug legacy-school \
  --organization-name "Legacy School"
```

Security and fidelity rules:

- legacy password hashes are not trusted or reused;
- imported users have unusable passwords unless a temporary reset password is explicitly supplied;
- legacy result snapshots are retained but marked `LEGACY_IMPORTED_REVIEW_REQUIRED`;
- unmatched or unknown assessment definitions are created disabled as `NEEDS_EXPERT_REVIEW`;
- importing data does not convert an ambiguous definition into a published version;
- perform the import first in an isolated copy and reconcile record counts before production cutover.
