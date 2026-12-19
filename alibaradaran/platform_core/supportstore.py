"""تیکت‌ها و پیام‌های چت پشتیبانی در فایل (نه دیتابیس).

    DATA_ROOT/support/tickets/<id>.json   یک تیکت + همهٔ پیام‌هایش
    DATA_ROOT/support/seq.json            آخرین شمارهٔ تیکت
    DATA_ROOT/support/telegram_index.json {شناسهٔ پیام تلگرام: شمارهٔ تیکت} برای پیدا کردن تیکتِ پاسخ پشتیبان

همهٔ تغییرها زیر قفل فایل و با نوشتن اتمیک انجام می‌شود.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone as dt_timezone
from pathlib import Path

from django.utils import timezone

from . import filedata


class RequesterRole:
    CHOICES = (
        ("COUNSELOR", "مشاور"),
        ("SUPERVISOR", "مشاور ناظر"),
        ("SUPERVISOR_MANAGER", "مدیر ناظر"),
        ("STUDENT", "دانش‌آموز"),
        ("OTHER", "سایر"),
    )
    values = [c for c, _ in CHOICES]


class Status:
    OPEN = "OPEN"
    CLOSED = "CLOSED"


class Sender:
    USER = "USER"
    STAFF = "STAFF"


@dataclass
class SupportMessage:
    sender: str
    body: str
    created_at: datetime
    telegram_message_id: str = ""


@dataclass
class SupportTicket:
    pk: int
    public_id: uuid.UUID
    session_key: str
    user_id: int | None
    requester_role: str
    full_name: str
    status: str = Status.OPEN
    telegram_root_message_id: str = ""
    created_at: datetime = field(default_factory=timezone.now)
    messages: list[SupportMessage] = field(default_factory=list)

    id = property(lambda self: self.pk)

    def get_requester_role_display(self) -> str:
        return dict(RequesterRole.CHOICES).get(self.requester_role, self.requester_role)


def _tickets_dir() -> Path:
    return filedata.root("support", "tickets")


def _ticket_path(pk: int) -> Path:
    return _tickets_dir() / f"{int(pk)}.json"


def _index_path() -> Path:
    return filedata.root("support", "telegram_index.json")


def _seq_path() -> Path:
    return filedata.root("support", "seq.json")


def _dt(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _to_dict(ticket: SupportTicket) -> dict:
    return {
        "id": ticket.pk, "public_id": str(ticket.public_id), "session_key": ticket.session_key,
        "user_id": ticket.user_id, "requester_role": ticket.requester_role, "full_name": ticket.full_name,
        "status": ticket.status, "telegram_root_message_id": ticket.telegram_root_message_id,
        "created_at": ticket.created_at.astimezone(dt_timezone.utc).isoformat(),
        "messages": [
            {"sender": m.sender, "body": m.body, "telegram_message_id": m.telegram_message_id,
             "created_at": m.created_at.astimezone(dt_timezone.utc).isoformat()}
            for m in ticket.messages
        ],
    }


def _from_dict(data: dict) -> SupportTicket:
    return SupportTicket(
        pk=int(data["id"]), public_id=uuid.UUID(data["public_id"]), session_key=data.get("session_key", ""),
        user_id=data.get("user_id"), requester_role=data.get("requester_role", "OTHER"),
        full_name=data.get("full_name", ""), status=data.get("status", Status.OPEN),
        telegram_root_message_id=data.get("telegram_root_message_id", ""), created_at=_dt(data["created_at"]),
        messages=[SupportMessage(m["sender"], m["body"], _dt(m["created_at"]), m.get("telegram_message_id", ""))
                  for m in data.get("messages", [])],
    )


def _save(ticket: SupportTicket) -> None:
    filedata.write_json(_ticket_path(ticket.pk), _to_dict(ticket))
    # هر پیامی که شناسهٔ تلگرام دارد در نمایه ثبت می‌شود تا پاسخ پشتیبان به همین تیکت برسد.
    # یک پیام ممکن است به چند سرویس رفته باشد: «۱۲۳|tg:۴۵۶» -> هر شناسه جدا در نمایه.
    ids = [i for m in ticket.messages for i in m.telegram_message_id.split("|") if i]
    ids += [i for i in (ticket.telegram_root_message_id or "").split("|") if i]
    if ids:
        with filedata.file_lock(_index_path()):
            index = filedata.read_json(_index_path(), {}) or {}
            changed = False
            for tid in ids:
                if index.get(tid) != ticket.pk:
                    index[tid] = ticket.pk
                    changed = True
            if changed:
                filedata.write_json(_index_path(), index)


def get(pk: int) -> SupportTicket | None:
    try:
        data = filedata.read_json(_ticket_path(int(pk)), None)
    except (TypeError, ValueError):
        return None
    return _from_dict(data) if data else None


def create(*, session_key: str, user_id: int | None, requester_role: str, full_name: str) -> SupportTicket:
    with filedata.file_lock(_seq_path()):
        seq = int((filedata.read_json(_seq_path(), {}) or {}).get("last", 0)) + 1
        filedata.write_json(_seq_path(), {"last": seq})
    ticket = SupportTicket(
        pk=seq, public_id=uuid.uuid4(), session_key=session_key, user_id=user_id,
        requester_role=requester_role, full_name=full_name,
    )
    with filedata.file_lock(_ticket_path(seq)):
        _save(ticket)
    return ticket


def set_root_message(pk: int, telegram_message_id: str) -> None:
    with filedata.file_lock(_ticket_path(pk)):
        ticket = get(pk)
        if ticket:
            ticket.telegram_root_message_id = telegram_message_id or ""
            _save(ticket)


def add_message(pk: int, sender: str, body: str, telegram_message_id: str = "") -> SupportMessage:
    with filedata.file_lock(_ticket_path(pk)):
        ticket = get(pk)
        if ticket is None:
            raise LookupError(f"ticket {pk} not found")
        message = SupportMessage(sender, body, timezone.now(), telegram_message_id or "")
        ticket.messages.append(message)
        _save(ticket)
    return message


def attach_message_id(pk: int, index: int, telegram_message_id: str, root: bool = False) -> bool:
    """شناسهٔ دیرهنگامِ یک سرویس (که بعد از پایان درخواست رسید) را به پیام شمارهٔ index می‌چسباند."""
    with filedata.file_lock(_ticket_path(pk)):
        ticket = get(pk)
        if ticket is None or index >= len(ticket.messages):
            return False
        message = ticket.messages[index]
        message.telegram_message_id = "|".join(p for p in (message.telegram_message_id, telegram_message_id) if p)
        if root:
            ticket.telegram_root_message_id = "|".join(p for p in (ticket.telegram_root_message_id, telegram_message_id) if p)
        _save(ticket)
    return True


def close(pk: int) -> None:
    with filedata.file_lock(_ticket_path(pk)):
        ticket = get(pk)
        if ticket:
            ticket.status = Status.CLOSED
            _save(ticket)


def find_by_telegram_message(telegram_message_id: str) -> SupportTicket | None:
    index = filedata.read_json(_index_path(), {}) or {}
    pk = index.get(str(telegram_message_id))
    return get(pk) if pk else None


def all_tickets() -> list[SupportTicket]:
    """همهٔ تیکت‌ها (جدید ← قدیم) برای ابزارهای مدیریتی."""
    found = []
    for path in _tickets_dir().glob("*.json"):
        data = filedata.read_json(path, None)
        if data:
            found.append(_from_dict(data))
    return sorted(found, key=lambda t: t.pk, reverse=True)
