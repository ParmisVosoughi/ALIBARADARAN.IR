"""چت پشتیبانی فقط با «بله»: ارسال پیام، دریافت Reply، و عدم تأثیر قطعی شبکه."""
import pytest
from django.urls import reverse

from platform_core import bale, supportstore
from webui.support_chat import _process_update

pytestmark = pytest.mark.django_db


@pytest.fixture
def sent(settings, monkeypatch):
    settings.SUPPORT_BALE_TOKEN, settings.SUPPORT_BALE_CHAT_ID = "B", "1"
    monkeypatch.setattr(bale, "_down_until", 0.0)
    calls = []

    def fake_post(ch, method, payload, timeout=6):
        calls.append(payload)
        return {"ok": True, "result": {"message_id": 11 + len(calls)}}

    monkeypatch.setattr(bale, "_post", fake_post)
    return calls


def test_message_goes_to_bale_and_reply_comes_back(client, sent):
    r = client.post(reverse("support_send"), {"message": "سلام", "role": "STUDENT", "full_name": "علی"})
    assert r.status_code == 200
    assert len(sent) == 1 and sent[0]["chat_id"] == "1"
    assert supportstore.get(1).telegram_root_message_id == "12"

    out = _process_update({"message": {"message_id": 5, "text": "پاسخ", "chat": {"id": 1}, "reply_to_message": {"message_id": 12}}})
    assert out.startswith("reply")
    assert [m.sender for m in supportstore.get(1).messages] == ["USER", "STAFF"]


def test_followup_is_sent_as_reply_to_root(client, sent):
    client.post(reverse("support_send"), {"message": "a", "role": "OTHER", "full_name": "n"})
    client.post(reverse("support_send"), {"message": "b"})
    assert sent[1]["reply_to_message_id"] == 12


def test_reply_from_other_chat_is_ignored(client, sent):
    client.post(reverse("support_send"), {"message": "x", "role": "OTHER", "full_name": "n"})
    out = _process_update({"message": {"message_id": 8, "text": "هک", "chat": {"id": 999}, "reply_to_message": {"message_id": 12}}})
    assert out.startswith("ignored:other_chat")
    assert [m.sender for m in supportstore.get(1).messages] == ["USER"]


def test_close_command(client, sent):
    client.post(reverse("support_send"), {"message": "x", "role": "OTHER", "full_name": "n"})
    out = _process_update({"message": {"message_id": 9, "text": "/close", "chat": {"id": 1}, "reply_to_message": {"message_id": 12}}})
    assert out.startswith("closed")
    assert supportstore.get(1).status == supportstore.Status.CLOSED


def test_network_failure_keeps_message_and_skips_bale_briefly(client, sent, monkeypatch):
    def boom(ch, method, payload, timeout=6):
        raise OSError("blocked")

    monkeypatch.setattr(bale, "_post", boom)
    r = client.post(reverse("support_send"), {"message": "x", "role": "OTHER", "full_name": "n"})
    assert r.status_code == 200
    assert [m.body for m in supportstore.get(1).messages] == ["x"]
    assert bale._down_until > 0  # بعدی‌ها بدون انتظار رد می‌شوند


def test_telegram_webhook_is_gone(client):
    assert client.post("/support/telegram-webhook/abc").status_code == 404
