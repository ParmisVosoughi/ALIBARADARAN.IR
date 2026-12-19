"""ذخیرهٔ پیام‌های چت مستقیم (مشاور ↔ دانش‌آموز / مشاور ↔ ناظر) در فایل، نه دیتابیس.

برای هر دو نفر دو فایل ساخته می‌شود (شناسهٔ کوچک‌تر اول):

    DATA_ROOT/chat/dm/<a>-<b>.jsonl      هر خط یک پیام: {"id","org","s","r","body","at"}
    DATA_ROOT/chat/dm/<a>-<b>.meta.json  {"last_id","last_at","preview","unread":{uid:n},"read_upto":{uid:n}}

* شناسهٔ پیام (``id``) فقط داخل همان گفتگو یکتاست؛ سمتِ مرورگر هم فقط همین را برای ``after=`` می‌فرستد.
* فایل پیام‌ها فقط «افزوده» می‌شود. وضعیت خوانده‌شدن در ``meta`` است تا لازم نباشد خطی بازنویسی شود
  و شمارندهٔ پیام‌های نخوانده (زنگوله) بدون خواندن همهٔ پیام‌ها محاسبه شود.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone as dt_timezone
from pathlib import Path

from django.utils import timezone

from . import filedata


@dataclass(frozen=True)
class Message:
    id: int
    sender_id: int
    recipient_id: int
    body: str
    created_at: datetime
    organization_id: int | None = None


def _dir() -> Path:
    return filedata.root("chat", "dm")


def _pair(a: int, b: int) -> tuple[int, int]:
    return (a, b) if a <= b else (b, a)


def _paths(a: int, b: int) -> tuple[Path, Path]:
    lo, hi = _pair(a, b)
    return _dir() / f"{lo}-{hi}.jsonl", _dir() / f"{lo}-{hi}.meta.json"


def _empty_meta() -> dict:
    return {"last_id": 0, "last_at": None, "preview": "", "unread": {}, "read_upto": {}}


def _meta(a: int, b: int) -> dict:
    meta = filedata.read_json(_paths(a, b)[1], None)
    return meta if isinstance(meta, dict) else _empty_meta()


def _to_message(row: dict) -> Message:
    return Message(
        id=int(row["id"]), sender_id=int(row["s"]), recipient_id=int(row["r"]), body=row.get("body", ""),
        created_at=datetime.fromisoformat(row["at"]), organization_id=row.get("org"),
    )


def send(organization_id: int | None, sender_id: int, recipient_id: int, body: str, *, at: datetime | None = None) -> Message:
    """یک پیام به انتهای گفتگو اضافه می‌کند و شمارندهٔ نخواندهٔ گیرنده را زیاد می‌کند."""
    messages_path, meta_path = _paths(sender_id, recipient_id)
    at = (at or timezone.now()).astimezone(dt_timezone.utc)
    with filedata.file_lock(meta_path):
        meta = _meta(sender_id, recipient_id)
        row = {"id": int(meta["last_id"]) + 1, "org": organization_id, "s": sender_id, "r": recipient_id,
               "body": body, "at": at.isoformat()}
        filedata.append_jsonl(messages_path, row)
        unread = meta.setdefault("unread", {})
        unread[str(recipient_id)] = int(unread.get(str(recipient_id), 0)) + 1
        meta.update(last_id=row["id"], last_at=row["at"], preview=body[:60])
        filedata.write_json(meta_path, meta)
    return _to_message(row)


def thread(a: int, b: int, *, after: int = 0, limit: int = 200) -> list[Message]:
    """پیام‌های گفتگو (قدیمی ← جدید). ``after``: فقط پیام‌های با شناسهٔ بزرگ‌تر. ``limit``: آخرین N پیام."""
    rows = [r for r in filedata.read_jsonl(_paths(a, b)[0]) if int(r.get("id", 0)) > after]
    return [_to_message(r) for r in (rows[:limit] if after else rows[-limit:])]


def count(a: int | None = None, b: int | None = None) -> int:
    """تعداد پیام‌ها: یک گفتگو (a و b) یا کل پیام‌های ذخیره‌شده."""
    if a is not None and b is not None:
        return int(_meta(a, b)["last_id"])
    total = 0
    for meta_path in _dir().glob("*.meta.json"):
        total += int((filedata.read_json(meta_path, {}) or {}).get("last_id", 0))
    return total


def mark_read(reader_id: int, other_id: int, upto_id: int) -> None:
    """همهٔ پیام‌های ``other`` به ``reader`` تا شناسهٔ ``upto_id`` را خوانده‌شده می‌کند."""
    messages_path, meta_path = _paths(reader_id, other_id)
    if not meta_path.exists():
        return
    with filedata.file_lock(meta_path):
        meta = _meta(reader_id, other_id)
        if upto_id <= int(meta.get("read_upto", {}).get(str(reader_id), 0)):
            return
        if upto_id >= int(meta["last_id"]):
            remaining = 0
        else:
            remaining = sum(1 for r in filedata.read_jsonl(messages_path)
                            if int(r["s"]) == other_id and int(r["id"]) > upto_id)
        meta.setdefault("read_upto", {})[str(reader_id)] = upto_id
        meta.setdefault("unread", {})[str(reader_id)] = remaining
        filedata.write_json(meta_path, meta)


def is_read(reader_id: int, other_id: int, message_id: int) -> bool:
    return message_id <= int(_meta(reader_id, other_id).get("read_upto", {}).get(str(reader_id), 0))


def summary(user_id: int, other_id: int) -> dict:
    """خلاصهٔ گفتگو برای فهرست: unread (برای user_id)، last_at، preview."""
    meta = _meta(user_id, other_id)
    last_at = datetime.fromisoformat(meta["last_at"]) if meta.get("last_at") else None
    return {"unread": int(meta.get("unread", {}).get(str(user_id), 0)), "last": last_at, "preview": meta.get("preview", "")}


def unread_total(user_id: int) -> int:
    """جمع پیام‌های نخوانده برای زنگوله/نشان چت؛ فقط فایل‌های meta خود این کاربر خوانده می‌شود."""
    total = 0
    for pattern in (f"{user_id}-*.meta.json", f"*-{user_id}.meta.json"):
        for meta_path in _dir().glob(pattern):
            meta = filedata.read_json(meta_path, {}) or {}
            total += int((meta.get("unread") or {}).get(str(user_id), 0))
    return total
