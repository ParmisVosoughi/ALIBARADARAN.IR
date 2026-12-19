"""Backend for the floating site-wide support chat widget.

Flow:
  1. A visitor (logged in or not) opens the widget, picks their user type,
     types their name, and writes a message -> POST /support/send.
  2. That first message creates a SupportTicket + SupportMessage and is
     relayed to the Bale support group via the Bot API (فعلاً فقط «بله»).
  3. Staff reply in Bale using the built-in "reply" feature on the bot's
     message. We receive that reply by polling (poll_bale_replies) or by the
     webhook (POST /support/bale-webhook/<secret>), match it back to the right
     ticket and store it as a SupportMessage(sender=STAFF).
  4. The open widget polls GET /support/thread every few seconds to pick up
     new staff replies.

The visitor's ticket is remembered in their Django session (`support_ticket_id`),
so closing and reopening the widget continues the same conversation without
requiring an account.
"""
from __future__ import annotations

import json
import logging

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from platform_core import bale, supportstore
from platform_core.audit import audit

logger = logging.getLogger(__name__)

_MAX_MESSAGE_LENGTH = 4000
_MAX_NAME_LENGTH = 200


def _serialize(ticket: supportstore.SupportTicket) -> dict:
    return {
        "ticket_id": ticket.pk,
        "status": ticket.status,
        "requester_role": ticket.requester_role,
        "requester_role_display": ticket.get_requester_role_display(),
        "full_name": ticket.full_name,
        "messages": [
            {
                "sender": m.sender,
                "body": m.body,
                "created_at": m.created_at.isoformat(),
            }
            for m in ticket.messages
        ],
    }


def _current_ticket(request: HttpRequest) -> supportstore.SupportTicket | None:
    ticket_id = request.session.get("support_ticket_id")
    if not ticket_id:
        return None
    ticket = supportstore.get(ticket_id)
    if ticket is None or not request.session.session_key or ticket.session_key != request.session.session_key:
        return None
    return ticket


@require_POST
def send_message(request: HttpRequest):
    try:
        if request.content_type == "application/json":
            payload = json.loads(request.body or b"{}")
        else:
            payload = request.POST
    except (json.JSONDecodeError, TypeError):
        return JsonResponse({"detail": "درخواست نامعتبر است."}, status=400)

    message_body = (payload.get("message") or "").strip()[:_MAX_MESSAGE_LENGTH]
    if not message_body:
        return JsonResponse({"detail": "متن پیام نمی‌تواند خالی باشد."}, status=400)

    if not request.session.session_key:
        request.session.save()  # force a session key to exist so we can key the ticket to it

    ticket = _current_ticket(request)

    if ticket is None:
        role = (payload.get("role") or "").strip().upper()
        full_name = (payload.get("full_name") or "").strip()[:_MAX_NAME_LENGTH]
        valid_roles = set(supportstore.RequesterRole.values)
        if role not in valid_roles or not full_name:
            return JsonResponse({"detail": "لطفاً نوع کاربری و نام و نام خانوادگی را وارد کنید."}, status=400)

        ticket = supportstore.create(
            session_key=request.session.session_key,
            user_id=request.user.pk if request.user.is_authenticated else None,
            requester_role=role,
            full_name=full_name,
        )
        request.session["support_ticket_id"] = ticket.pk

        header = (
            f"🆕 تیکت جدید #{ticket.pk}\n"
            f"نوع کاربر: {ticket.get_requester_role_display()}\n"
            f"نام: {full_name}\n"
            "—\n"
            f"{message_body}"
        )
        telegram_message_id = bale.send_message(header)
        supportstore.set_root_message(ticket.pk, telegram_message_id or "")
        supportstore.add_message(ticket.pk, supportstore.Sender.USER, message_body, telegram_message_id or "")
        try:
            audit(request, "support.ticket_created", "SupportTicket", ticket, metadata={"role": role})
        except Exception:
            logger.exception("failed to write audit event for new support ticket")
    else:
        if ticket.status == supportstore.Status.CLOSED:
            return JsonResponse({"detail": "این گفتگو بسته شده است. برای شروع گفتگوی جدید صفحه را دوباره بارگذاری کنید."}, status=409)

        relay_text = f"✉️ پیام جدید (تیکت #{ticket.pk} - {ticket.full_name}):\n{message_body}"
        telegram_message_id = bale.send_message(relay_text, reply_to_message_id=ticket.telegram_root_message_id)
        supportstore.add_message(ticket.pk, supportstore.Sender.USER, message_body, telegram_message_id or "")

    return JsonResponse(_serialize(supportstore.get(ticket.pk)))


@require_GET
def thread(request: HttpRequest):
    ticket = _current_ticket(request)
    if ticket is None:
        return JsonResponse({"ticket_id": None, "messages": []})
    return JsonResponse(_serialize(ticket))


@require_POST
def reset(request: HttpRequest):
    """Forget the current session's ticket so the widget starts a fresh
    conversation next time (the old ticket and its messages are kept)."""
    request.session.pop("support_ticket_id", None)
    return JsonResponse({"ok": True})


def _process_update(update: dict, provider: str | None = None) -> str:
    """Handle one Bale update that might be a staff reply. Used by both the webhook receiver and
    the polling command. (پارامتر provider فقط برای سازگاری با فراخوانی‌های قدیمی است.)
    Returns a short reason string (handy for the poller's log)."""
    message = update.get("message") or update.get("edited_message")
    if not message:
        return "ignored:no_message"

    ch = bale.channel()
    chat_id = str((message.get("chat") or {}).get("id") or "")
    if ch.chat_id and chat_id and chat_id != ch.chat_id:
        logger.warning("bale: message from chat %s ignored (support chat is %s)", chat_id, ch.chat_id)
        return f"ignored:other_chat({chat_id})"

    reply_to = message.get("reply_to_message")
    text = (message.get("text") or "").strip()
    if not reply_to:
        return "ignored:not_a_reply"  # پشتیبان باید روی پیام ربات «Reply» بزند، نه پیام عادی در گروه
    if not text:
        return "ignored:no_text"

    ticket = supportstore.find_by_telegram_message(str(reply_to.get("message_id") or ""))
    if ticket is None:
        return "ignored:unknown_ticket"  # ریپلای به پیامی خارج از تیکت‌ها

    staff_message_id = str(message.get("message_id") or "")
    if text.lower() in {"/close", "close"}:
        supportstore.close(ticket.pk)
        supportstore.add_message(ticket.pk, supportstore.Sender.STAFF, "این گفتگو توسط پشتیبانی بسته شد.", staff_message_id)
        return f"closed:#{ticket.pk}"

    supportstore.add_message(ticket.pk, supportstore.Sender.STAFF, text[:_MAX_MESSAGE_LENGTH], staff_message_id)
    return f"reply:#{ticket.pk}"


@csrf_exempt
@require_POST
def bale_webhook(request: HttpRequest, secret: str):
    expected = bale.channel().webhook_secret
    if not expected or secret != expected:
        return HttpResponse(status=404)
    header_secret = request.META.get("HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN", "")
    if header_secret and header_secret != expected:
        return HttpResponse(status=403)
    try:
        update = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return HttpResponse(status=400)
    _process_update(update)
    return HttpResponse(status=200)
