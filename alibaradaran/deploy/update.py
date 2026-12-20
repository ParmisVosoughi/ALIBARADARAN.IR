#!/usr/bin/env python3
"""Update an existing installation without copying runtime data from the archive."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime

SOURCE = Path(__file__).resolve().parent.parent
CODE_DIRS = ("api", "conference", "config", "platform_core", "webui", "static")
CODE_FILES = ("manage.py", "actor.py", "assessment_defs.py", "scoring.py", "watcher.py", "data/assessment_catalog.json")
# Only application source/assets; never copy an arbitrary database, upload, or secret.
EXTENSIONS = {".py", ".html", ".css", ".js", ".json", ".svg", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".woff", ".woff2", ".ttf", ".eot", ".txt", ".webmanifest"}


def source_files():
    for directory in CODE_DIRS:
        root = SOURCE / directory
        for path in root.rglob("*"):
            if (path.is_file() and not path.is_symlink() and not any(p.is_symlink() for p in path.parents if p != SOURCE.parent)
                    and "__pycache__" not in path.parts and path.suffix.lower() in EXTENSIONS):
                yield path.relative_to(SOURCE)
    for name in CODE_FILES:
        path = SOURCE / name
        if path.is_file() and not path.is_symlink():
            yield Path(name)


def safe_target(target, relative):
    path = target / relative
    for part in (path, *path.parents):
        if part == target.parent:
            break
        if part.is_symlink():
            raise RuntimeError(f"مسیر نمادین مجاز نیست: {part}")
    return path


def copy_code(target, files):
    for relative in files:
        dst = safe_target(target, relative)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SOURCE / relative, dst)


def backup_sqlite(db, destination):
    if not db.is_file():
        raise RuntimeError(f"دیتابیس موجود نیست: {db}")
    # mode=ro prevents accidentally creating a new empty database.
    src = sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        if not src.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='django_migrations'").fetchone():
            raise RuntimeError("دیتابیس انتخاب‌شده تاریخچهٔ مهاجرت جنگو ندارد.")
        with sqlite3.connect(destination) as dst:
            src.backup(dst)
            if dst.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RuntimeError("بررسی سلامت نسخهٔ پشتیبان دیتابیس ناموفق بود.")
    finally:
        src.close()


def database_config(target):
    code = ("import json,os; os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings'); "
            "import django; django.setup(); from django.conf import settings; "
            "d=settings.DATABASES['default']; print(json.dumps({'engine':d['ENGINE'],'name':str(d['NAME']),'host':str(d.get('HOST','')),'port':str(d.get('PORT','')),'user':str(d.get('USER',''))}))")
    result = subprocess.run([sys.executable, "-c", code], cwd=target, check=True, text=True, capture_output=True)
    return json.loads(result.stdout.strip().splitlines()[-1])


def run(target, *args):
    subprocess.run([sys.executable, "manage.py", *args], cwd=target, check=True)


def main():
    parser = argparse.ArgumentParser(description="Safe source update for an existing Django installation")
    parser.add_argument("target", type=Path, help="existing application directory")
    parser.add_argument("--database-name", required=True, help="expected database name (absolute path for SQLite)")
    parser.add_argument("--postgres-backup-confirmed", action="store_true", help="confirm a separate verified PostgreSQL backup exists")
    args = parser.parse_args()
    target = args.target.resolve()
    if target == SOURCE or SOURCE in target.parents or target in SOURCE.parents:
        raise RuntimeError("مبدأ و مقصد باید دو پوشهٔ مستقل باشند.")
    if not (target / "manage.py").is_file():
        raise RuntimeError("پوشهٔ مقصد نصب موجود جنگو نیست.")
    config = database_config(target)
    engine, name = config["engine"], config["name"]
    sqlite = engine.endswith("sqlite3")
    if sqlite:
        db = Path(name)
        if not db.is_absolute():
            db = target / db
        if db.resolve() != Path(args.database_name).resolve():
            raise RuntimeError("دیتابیس تنظیم‌شده با مسیر مورد انتظار یکسان نیست؛ متغیرهای محیطی را بررسی کنید.")
    elif engine.endswith("postgresql"):
        if name != args.database_name or not args.postgres_backup_confirmed:
            raise RuntimeError("نام دیتابیس PostgreSQL یا تأیید پشتیبان مستقل صحیح نیست.")
    else:
        raise RuntimeError(f"نوع دیتابیس پشتیبانی نمی‌شود: {engine}")
    files = list(source_files())
    if not files or not (SOURCE / "platform_core/migrations").is_dir():
        raise RuntimeError("بستهٔ کد یا مهاجرت‌ها ناقص است.")
    # Validate all paths before making any changes.
    for relative in files:
        safe_target(target, relative)
    backup_root = target.parent / "baradaran-deploy-backups"
    backup_root.mkdir(mode=0o700, exist_ok=True)
    backup = Path(tempfile.mkdtemp(prefix=datetime.now().strftime("%Y%m%d-%H%M%S-"), dir=backup_root))
    if sqlite:
        backup_sqlite(db, backup / "database.sqlite3")
    # Save every overwritten file, including local settings; runtime data is not touched.
    with tarfile.open(backup / "replaced-code.tar.gz", "w:gz") as archive:
        for relative in files:
            existing = safe_target(target, relative)
            if existing.is_file():
                archive.add(existing, arcname=str(relative), recursive=False)
    print(f"Backup: {backup}", flush=True)
    copy_code(target, files)
    # The new settings may resolve to a different database: never migrate it silently.
    if database_config(target) != config:
        raise RuntimeError("تنظیمات دیتابیس پس از کپی تغییر کرده است؛ مهاجرت اجرا نشد.")
    # Abort on inconsistent migration history or conflicting migration heads.
    run(target, "makemigrations", "--check", "--dry-run")
    run(target, "showmigrations", "--plan")
    run(target, "migrate", "--noinput")
    run(target, "collectstatic", "--noinput")
    print("Update complete. Restart the application using your hosting panel.", flush=True)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, subprocess.CalledProcessError, sqlite3.Error, ValueError) as exc:
        print(f"Update stopped: {exc}\nDo not retry blindly; check the error and backup before continuing.", file=sys.stderr)
        sys.exit(1)
