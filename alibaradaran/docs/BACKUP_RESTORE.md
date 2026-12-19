# Backup, Restore, and Retention

`python scripts/backup.py` creates a PostgreSQL custom-format dump, encrypts it using AES-256-CBC with PBKDF2 (250,000 iterations), and writes a SHA-256 sidecar. The passphrase must be managed separately from the database and repository.

```bash
export DATABASE_URL='postgresql://...'
export BACKUP_ENCRYPTION_PASSPHRASE='...'
python scripts/backup.py
```

Restore is deliberately destructive and requires `--confirm`. It verifies the sidecar before decryption.

```bash
python scripts/restore.py backups/psychometric-....dump.enc --confirm
```

Operational requirements:

- automated encrypted backups at an institutionally approved frequency;
- at least one geographically separate encrypted copy;
- restricted restore permission and audited access;
- quarterly restore drill in an isolated environment;
- documented retention/deletion schedule and legal-hold process;
- key rotation with re-encryption or controlled expiry;
- no backup copied into analytics, development, or external AI services.
