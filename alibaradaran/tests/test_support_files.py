"""چت پشتیبانی و تیکت‌ها داخل فایل (DATA_ROOT) نگه‌داری می‌شوند، نه دیتابیس."""
import json

import pytest
from django.urls import reverse

from platform_core import supportstore

pytestmark = pytest.mark.django_db


def test_ticket_lifecycle_lives_in_files(client, settings, monkeypatch):
    monkeypatch.setattr("platform_core.bale.send_message", lambda *a, **k: "tg-1")
    r = client.post(reverse("support_send"), {"message": "سلام", "role": "student", "full_name": "علی"})
    assert r.status_code == 200 and r.json()["messages"][0]["body"] == "سلام"
    files = list((settings.DATA_ROOT / "support" / "tickets").glob("*.json"))
    assert len(files) == 1
    assert json.loads(files[0].read_text(encoding="utf-8"))["messages"][0]["body"] == "سلام"

    from webui.support_chat import _process_update
    _process_update({"message": {"message_id": 9, "text": "پاسخ", "reply_to_message": {"message_id": "tg-1"}}})
    thread = client.get(reverse("support_thread")).json()
    assert [m["sender"] for m in thread["messages"]] == ["USER", "STAFF"]

    _process_update({"message": {"message_id": 10, "text": "/close", "reply_to_message": {"message_id": "9"}}})
    assert client.post(reverse("support_send"), {"message": "؟"}).status_code == 409


def test_other_session_cannot_read_ticket(client, django_assert_num_queries, monkeypatch):
    monkeypatch.setattr("platform_core.bale.send_message", lambda *a, **k: "")
    client.post(reverse("support_send"), {"message": "x", "role": "OTHER", "full_name": "n"})
    assert supportstore.get(1) is not None
    client.cookies.clear()
    assert client.get(reverse("support_thread")).json()["messages"] == []
