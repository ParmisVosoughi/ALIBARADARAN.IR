"""دریافت پاسخ پشتیبان‌ها از «بله» (polling) و نمایش در ویجت سایت.

جایگزین webhook برای هاست‌هایی که سرور بله نمی‌تواند به آن‌ها وصل شود؛ فقط به دسترسی خروجی نیاز دارد.

    * * * * * cd /path/to/project && /path/to/venv/bin/python manage.py poll_bale_replies

هر اجرا حدود ۵۵ ثانیه گوش می‌دهد و تمام می‌شود. هم‌زمان webhook ثبت‌شده نداشته باشید؛ این دستور آن را حذف می‌کند.
"""
from __future__ import annotations

import time

from django.core.management.base import BaseCommand
from django.db import connections

from platform_core import bale, filedata
from webui.support_chat import _process_update

_POLL_WINDOW_SECONDS = 55
_LONG_POLL_TIMEOUT = 20

try:
    import fcntl
except ImportError:  # ویندوز
    fcntl = None


def heartbeat_path(provider: str = "bale"):
    return filedata.root("support", f"poller_heartbeat_{provider}.json")


def _try_lock():
    """قفل غیرمسدودکننده: اگر poller قبلی هنوز زنده است، اجرای تکراری خارج می‌شود."""
    path = filedata.root("support", "poller_bale.lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(path, "a+b")
    if fcntl is not None:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            return None
    return handle


def _offset_path():
    return filedata.root("support", "offset_bale.json")


def _load_offset(legacy: int) -> int:
    saved = filedata.read_json(_offset_path(), None)
    if isinstance(saved, dict) and "offset" in saved:
        return int(saved["offset"])
    return legacy


class Command(BaseCommand):
    help = "Poll Bale for staff replies to the support chat widget and relay them into the site (run via cron every minute)."

    def handle(self, *args, **options):
        ch = bale.channel()
        if not ch.configured:
            self.stderr.write("بله تنظیم نشده (BALE_BOT_TOKEN / BALE_SUPPORT_CHAT_ID)؛ چیزی برای دریافت نیست.")
            return
        lock = _try_lock()
        if lock is None:
            self.stdout.write("poller دیگری هنوز در حال اجراست؛ این اجرا کنار رفت.")
            return
        offset = _load_offset(0)  # offset قدیمی تلگرام برای بله معتبر نیست
        processed = 0
        deadline = time.monotonic() + _POLL_WINDOW_SECONDS
        self.stdout.write(f"[bale] شروع دریافت پاسخ‌ها (offset={offset})")
        bale.delete_webhook(ch)
        try:
            while time.monotonic() < deadline:
                remaining = max(1, int(deadline - time.monotonic()))
                updates = bale.get_updates(ch, offset=offset or None, timeout=min(_LONG_POLL_TIMEOUT, remaining))
                if updates is None:
                    time.sleep(2)
                    continue
                filedata.write_json(heartbeat_path(), {"ts": time.time(), "ok": True})
                for update in updates:
                    try:
                        reason = _process_update(update)
                    except Exception:
                        reason = "error"
                        self.stderr.write(f"[bale] failed to process update {update.get('update_id')}")
                    self.stdout.write(f"[bale] update {update.get('update_id')}: {reason}")
                    offset = max(offset, update.get("update_id", 0) + 1)
                    processed += 1
                if updates:
                    filedata.write_json(_offset_path(), {"offset": offset})
        finally:
            lock.close()
            connections.close_all()
        self.stdout.write(f"[bale] processed {processed} update(s)")
