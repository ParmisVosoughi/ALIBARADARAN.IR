"""Deployment must never copy runtime data, and SQLite backups must be usable."""
import importlib.util
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("deploy_update", ROOT / "deploy" / "update.py")
update = importlib.util.module_from_spec(spec)
spec.loader.exec_module(update)


def test_allowlist_and_symlink_guard(tmp_path):
    files = set(update.source_files())
    assert Path("platform_core/migrations/0060_alter_userprofile_assessment_builder_access.py") in files
    assert Path("db.sqlite3") not in files
    assert all(p.parts[0] not in {"media", "datastore"} for p in files)
    (tmp_path / "webui").symlink_to(tmp_path.parent, target_is_directory=True)
    with pytest.raises(RuntimeError):
        update.safe_target(tmp_path, Path("webui/views.py"))


def test_sqlite_backup_preserves_data_and_rejects_wrong_database(tmp_path):
    db = tmp_path / "live.sqlite3"
    with sqlite3.connect(db) as conn:
        conn.execute("create table django_migrations (id integer)")
        conn.execute("create table data (value text)")
        conn.execute("insert into data values ('kept')")
    backup = tmp_path / "backup.sqlite3"
    update.backup_sqlite(db, backup)
    with sqlite3.connect(backup) as conn:
        assert conn.execute("select value from data").fetchone() == ("kept",)
    with pytest.raises(RuntimeError):
        update.backup_sqlite(tmp_path / "missing.sqlite3", tmp_path / "other.sqlite3")
    assert not (tmp_path / "missing.sqlite3").exists()


def test_full_update_with_existing_database(tmp_path):
    target = tmp_path / "site"
    target.mkdir()
    update.copy_code(target, list(update.source_files()))
    (target / "media").mkdir()
    (target / "media" / "user.txt").write_text("user data")
    (target / "datastore").mkdir()
    (target / "datastore" / "data.json").write_text("user data")
    env = os.environ.copy()
    for key in ("DATABASE_URL", "SQLITE_NAME", "DJANGO_SETTINGS_MODULE"):
        env.pop(key, None)
    subprocess.run([sys.executable, "manage.py", "migrate", "--noinput"], cwd=target, env=env, check=True, capture_output=True)
    db = target / "db.sqlite3"
    with sqlite3.connect(db) as conn:
        conn.execute("create table deploy_test (value text)")
        conn.execute("insert into deploy_test values ('kept')")
    result = subprocess.run([sys.executable, str(ROOT / "deploy/update.py"), str(target), "--database-name", str(db)],
                            cwd=tmp_path, env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    with sqlite3.connect(db) as conn:
        assert conn.execute("select value from deploy_test").fetchone() == ("kept",)
    backup = next((tmp_path / "baradaran-deploy-backups").iterdir())
    with sqlite3.connect(backup / "database.sqlite3") as conn:
        assert conn.execute("select value from deploy_test").fetchone() == ("kept",)
    assert (target / "media/user.txt").read_text() == "user data"
    assert (target / "datastore/data.json").read_text() == "user data"
