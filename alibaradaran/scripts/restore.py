#!/usr/bin/env python3
"""Verify, decrypt when needed, and restore a PostgreSQL custom backup."""
from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
import tempfile
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("backup")
    parser.add_argument("--confirm", action="store_true")
    parser.add_argument("--skip-checksum", action="store_true")
    args = parser.parse_args()
    if not args.confirm:
        raise SystemExit("Restore is destructive; rerun with --confirm")
    url = os.environ.get("DATABASE_URL")
    if not url or not url.startswith("postgres"):
        raise SystemExit("DATABASE_URL must point to PostgreSQL")

    backup = Path(args.backup).resolve()
    if not backup.is_file():
        raise SystemExit(f"Backup not found: {backup}")
    checksum_file = backup.with_suffix(backup.suffix + ".sha256")
    if not args.skip_checksum:
        if not checksum_file.is_file():
            raise SystemExit(f"Checksum sidecar missing: {checksum_file}")
        expected = checksum_file.read_text(encoding="utf-8").split()[0]
        actual = sha256(backup)
        if actual != expected:
            raise SystemExit("Backup checksum verification failed")

    with tempfile.TemporaryDirectory(prefix="psychometric-restore-") as temp_dir:
        source = backup
        if backup.suffix == ".enc":
            passphrase = os.environ.get("BACKUP_ENCRYPTION_PASSPHRASE", "")
            if not passphrase:
                raise SystemExit("BACKUP_ENCRYPTION_PASSPHRASE is required for encrypted restore")
            source = Path(temp_dir) / "restore.dump"
            env = os.environ.copy()
            env["BACKUP_PASSPHRASE"] = passphrase
            subprocess.run(
                [
                    "openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2", "-iter", "250000",
                    "-in", str(backup), "-out", str(source), "-pass", "env:BACKUP_PASSPHRASE",
                ],
                check=True,
                env=env,
            )
        subprocess.run(
            ["pg_restore", "--clean", "--if-exists", "--no-owner", "--no-acl", "--exit-on-error", "--dbname", url, str(source)],
            check=True,
        )


if __name__ == "__main__":
    main()
