#!/usr/bin/env python3
"""Create an encrypted PostgreSQL custom-format backup plus SHA-256 sidecar."""
from __future__ import annotations

import hashlib
import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    output = Path(os.getenv("BACKUP_DIR", "backups"))
    output.mkdir(parents=True, exist_ok=True)
    url = os.environ.get("DATABASE_URL")
    if not url or not url.startswith("postgres"):
        raise SystemExit("DATABASE_URL must point to PostgreSQL")
    passphrase = os.environ.get("BACKUP_ENCRYPTION_PASSPHRASE", "")
    allow_plain = os.environ.get("ALLOW_UNENCRYPTED_BACKUP", "0") == "1"
    if not passphrase and not allow_plain:
        raise SystemExit("BACKUP_ENCRYPTION_PASSPHRASE is required (or explicitly set ALLOW_UNENCRYPTED_BACKUP=1 for local-only use)")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    with tempfile.TemporaryDirectory(prefix="psychometric-backup-") as temp_dir:
        raw = Path(temp_dir) / f"psychometric-{stamp}.dump"
        subprocess.run(
            ["pg_dump", "--format=custom", "--no-owner", "--no-acl", "--file", str(raw), url],
            check=True,
        )
        if passphrase:
            final = output / f"psychometric-{stamp}.dump.enc"
            env = os.environ.copy()
            env["BACKUP_PASSPHRASE"] = passphrase
            subprocess.run(
                [
                    "openssl", "enc", "-aes-256-cbc", "-salt", "-pbkdf2", "-iter", "250000",
                    "-in", str(raw), "-out", str(final), "-pass", "env:BACKUP_PASSPHRASE",
                ],
                check=True,
                env=env,
            )
        else:
            final = output / raw.name
            final.write_bytes(raw.read_bytes())

    checksum = sha256(final)
    final.with_suffix(final.suffix + ".sha256").write_text(f"{checksum}  {final.name}\n", encoding="utf-8")
    print(final)


if __name__ == "__main__":
    main()
