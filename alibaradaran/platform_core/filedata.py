"""ابزارهای پایهٔ ذخیره‌سازی فایلی (به‌جای دیتابیس).

همهٔ دادهٔ «حجیم و رو‌به‌رشد» (چت‌ها، تیکت‌های پشتیبانی، ...) داخل پوشهٔ ``DATA_ROOT`` به‌شکل
فایل‌های JSON / JSONL نگه‌داری می‌شود. این ماژول فقط سه کار می‌کند:

* ``file_lock``  – قفل بین‌پردازشی روی یک فایل (چند worker گونیکورن همزمان بنویسند، فایل خراب نشود)
* ``read_jsonl`` / ``append_jsonl`` – خطِ‌به‌خط JSON (مناسب لاگ و پیام؛ افزودن = یک ``write``)
* ``read_json`` / ``write_json`` – یک سند JSON با نوشتن اتمیک (اول فایل موقت، بعد ``os.replace``)

مسیر پیش‌فرض: ``<پروژه>/datastore``؛ با متغیر محیطی ``DATA_ROOT`` عوض می‌شود. مثل ``MEDIA_ROOT``
بهتر است بیرون از پوشهٔ پروژه یا روی Docker volume باشد تا با بروزرسانی پروژه پاک نشود.
"""
from __future__ import annotations

import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from django.conf import settings

try:  # لینوکس / مک / Docker
    import fcntl
except ImportError:  # ویندوز
    fcntl = None
    import msvcrt


def root(*parts: str | int) -> Path:
    """مسیر داخل DATA_ROOT (پوشه‌ها را نمی‌سازد؛ نوشتن‌ها خودشان می‌سازند)."""
    return Path(settings.DATA_ROOT).joinpath(*[str(p) for p in parts])


@contextmanager
def file_lock(path: Path) -> Iterator[None]:
    """قفل انحصاری روی ``path`` (فایل ``path.lock`` کنارش ساخته می‌شود)."""
    lock_path = Path(str(path) + ".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with open(lock_path, "a+b") as handle:
        if fcntl is not None:
            fcntl.flock(handle, fcntl.LOCK_EX)
        else:  # pragma: no cover - ویندوز
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
        try:
            yield
        finally:
            if fcntl is not None:
                fcntl.flock(handle, fcntl.LOCK_UN)
            else:  # pragma: no cover
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def read_json(path: Path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def write_json(path: Path, data) -> None:
    """نوشتن اتمیک: یا فایل قبلی سالم می‌ماند یا فایل جدید کامل جایگزین می‌شود."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def read_jsonl(path: Path) -> list[dict]:
    rows: list[dict] = []
    try:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue  # خطِ نیمه‌نوشته (مثلاً قطع برق) نادیده گرفته می‌شود
    except FileNotFoundError:
        pass
    return rows


def append_jsonl(path: Path, row: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
