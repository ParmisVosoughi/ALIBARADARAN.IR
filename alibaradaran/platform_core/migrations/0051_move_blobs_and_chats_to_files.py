"""Move bulky data out of the database into plain files, then drop the old tables.

* StoredFile (image BLOBs)     -> written back to MEDIA_ROOT if the file is missing there
* ChatMessage                  -> DATA_ROOT/chat/dm/*.jsonl      (platform_core.chatstore)
* SupportTicket/SupportMessage -> DATA_ROOT/support/tickets/*.json (platform_core.supportstore)

The export runs BEFORE the tables are deleted, so nothing is lost. If the export fails
(e.g. the folder is not writable) the whole migration aborts and the tables stay untouched.
Reversing only recreates empty tables; the exported files stay where they are.
"""
from __future__ import annotations

import uuid
from pathlib import Path

from django.conf import settings
from django.db import migrations


def _export_stored_files(apps, schema_editor):
    StoredFile = apps.get_model("platform_core", "StoredFile")
    root = Path(settings.MEDIA_ROOT).resolve()
    for row in StoredFile.objects.all().iterator(chunk_size=50):
        target = (root / row.path).resolve()
        try:
            target.relative_to(root)
        except ValueError:
            continue  # مسیر مشکوک (خارج از MEDIA_ROOT)
        if target.is_file():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(bytes(row.content))


def _export_chats(apps, schema_editor):
    from platform_core import chatstore

    ChatMessage = apps.get_model("platform_core", "ChatMessage")
    # قدیمی ← جدید تا شناسهٔ پیام‌ها داخل هر گفتگو به ترتیب زمان بیفتد
    rows = ChatMessage.objects.order_by("id").iterator(chunk_size=500)
    last_read = {}
    for row in rows:
        msg = chatstore.send(row.organization_id, row.sender_id, row.recipient_id, row.body, at=row.created_at)
        if row.read_at is not None:
            last_read[(row.recipient_id, row.sender_id)] = msg.id  # آخرین پیام خوانده‌شده در این جهت
    for (reader, other), upto in last_read.items():
        chatstore.mark_read(reader, other, upto)


def _export_support(apps, schema_editor):
    from platform_core import filedata, supportstore

    Ticket = apps.get_model("platform_core", "SupportTicket")
    for t in Ticket.objects.order_by("id"):
        ticket = supportstore.SupportTicket(
            pk=t.pk, public_id=t.public_id if isinstance(t.public_id, uuid.UUID) else uuid.UUID(str(t.public_id)),
            session_key=t.session_key, user_id=t.user_id, requester_role=t.requester_role, full_name=t.full_name,
            status=t.status, telegram_root_message_id=t.telegram_root_message_id, created_at=t.created_at,
            messages=[
                supportstore.SupportMessage(m.sender, m.body, m.created_at, m.telegram_message_id)
                for m in t.messages.order_by("created_at", "id")
            ],
        )
        with filedata.file_lock(supportstore._ticket_path(t.pk)):
            supportstore._save(ticket)
        with filedata.file_lock(supportstore._seq_path()):
            seq = int((filedata.read_json(supportstore._seq_path(), {}) or {}).get("last", 0))
            if t.pk > seq:
                filedata.write_json(supportstore._seq_path(), {"last": t.pk})


def _export_all(apps, schema_editor):
    _export_stored_files(apps, schema_editor)
    _export_chats(apps, schema_editor)
    _export_support(apps, schema_editor)


class Migration(migrations.Migration):

    dependencies = [
        ("platform_core", "0050_userprofile_assessment_builder_access"),
    ]

    operations = [
        migrations.RunPython(_export_all, migrations.RunPython.noop),
        migrations.DeleteModel(name="StoredFile"),
        migrations.DeleteModel(name="SupportMessage"),
        migrations.DeleteModel(name="SupportTicket"),
        migrations.DeleteModel(name="ChatMessage"),
    ]
