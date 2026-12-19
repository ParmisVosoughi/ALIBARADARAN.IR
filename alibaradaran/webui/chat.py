"""چت درون‌سازمانی: مشاور ↔ دانش‌آموزِ خودش و مشاور ↔ مشاور ناظرِ خودش.

قانون دسترسی در یک جا (`contacts_for`) تعریف شده و هر ویوی این ماژول از همان استفاده می‌کند:

* دانش‌آموز: فقط مشاورِ فعال خودش.
* مشاور: دانش‌آموزان فعال خودش + مشاور ناظرِ فعال خودش.
* مشاور ناظر: مشاورانی که به او واگذار شده‌اند.

هر نقش دیگری (مدیر فنی، مدیر ناظر و ...) به چت دسترسی ندارد. شناسهٔ طرف گفتگو که از آدرس
می‌آید همیشه با همین فهرست مقایسه می‌شود، پس کسی نمی‌تواند با تغییر آدرس به غیرِ مجازها پیام بدهد.
متن پیام در AuditEvent نوشته نمی‌شود.
"""
from __future__ import annotations

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.cache import cache
from django.http import HttpRequest, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from platform_core.audit import security_event
from platform_core import chatstore, supportstore
from platform_core.models import StudentProfile, SupervisorCounselorRelation, User
from platform_core.permissions import active_counselor, active_supervisor, student_scope_for

from . import notifications, support_chat

MAX_LEN = 2000
THREAD_LIMIT = 200
CHAT_ROLES = (User.Role.STUDENT, User.Role.COUNSELOR, User.Role.SUPERVISOR)


def chat_allowed(user) -> bool:
    return bool(getattr(user, "is_authenticated", False)) and not user.is_disabled and user.role in CHAT_ROLES


def contacts_for(user) -> list[User]:
    """کاربرانی که `user` اجازهٔ گفتگو با آن‌ها را دارد."""
    if not chat_allowed(user):
        return []
    found: list[User] = []
    if user.role == User.Role.STUDENT:
        profile = StudentProfile.objects.filter(user=user).first()
        counselor = active_counselor(profile) if profile else None
        if counselor:
            found.append(counselor)
    elif user.role == User.Role.COUNSELOR:
        found.extend(User.objects.filter(pk__in=student_scope_for(user).values("user_id")).order_by("name"))
        supervisor = active_supervisor(user)
        if supervisor:
            found.insert(0, supervisor)
    elif user.role == User.Role.SUPERVISOR:
        counselor_ids = SupervisorCounselorRelation.objects.filter(
            organization=user.organization, supervisor=user, status="ACTIVE", valid_to__isnull=True,
        ).values("counselor_id")
        found.extend(User.objects.filter(pk__in=counselor_ids).order_by("name"))
    return [c for c in found if not c.is_disabled and c.organization_id == user.organization_id and c.pk != user.pk]


def can_chat(user, other) -> bool:
    return any(c.pk == other.pk for c in contacts_for(user))


def unread_total(user) -> int:
    if not chat_allowed(user):
        return 0
    return chatstore.unread_total(user.pk)


def _serialize(m: chatstore.Message, me) -> dict:
    return {
        "id": m.id,
        "mine": m.sender_id == me.id,
        "body": m.body,
        "at": timezone.localtime(m.created_at).strftime("%H:%M"),
        "day": timezone.localtime(m.created_at).strftime("%Y-%m-%d"),
    }


def _send_allowed(user) -> bool:
    """حداکثر ۳۰ پیام در دقیقه برای هر کاربر (شمارنده در کش، نه دیتابیس)."""
    key = f"chat:rate:{user.pk}"
    cache.add(key, 0, 60)
    try:
        return cache.incr(key) <= 30
    except ValueError:  # کلید همین لحظه منقضی شد
        cache.set(key, 1, 60)
        return True


def _require(request: HttpRequest):
    if not chat_allowed(request.user):
        security_event(request, "ROLE_ACCESS_DENIED")
        raise PermissionDenied("Access denied")


def _other_or_403(request: HttpRequest, user_id: int) -> User:
    other = next((c for c in contacts_for(request.user) if c.pk == user_id), None)
    if other is None:
        security_event(request, "ROLE_ACCESS_DENIED")
        raise PermissionDenied("Access denied")
    return other


def _rows(user) -> list[dict]:
    """ردیف‌های گفتگوی شخصی (مرتب بر اساس آخرین پیام)."""
    rows = []
    for c in contacts_for(user):
        info = chatstore.summary(user.pk, c.pk)
        rows.append({"user": c, "unread": info["unread"], "last": info["last"], "preview": info["preview"]})
    rows.sort(key=lambda r: (r["last"] is None, -(r["last"].timestamp() if r["last"] else 0), r["user"].name))
    return rows


def _support_ticket(request: HttpRequest):
    return support_chat._current_ticket(request)


def _shell(request: HttpRequest, **extra) -> dict:
    """زمینهٔ مشترک پنجرهٔ چت: ستون گفتگوها + تب‌ها + شمارنده‌ها."""
    rows = _rows(request.user)
    personal_unread = sum(r["unread"] for r in rows)
    notif_unread = notifications.unread_count(request.user)
    ctx = {
        "rows": rows,
        "personal_unread": personal_unread,
        "notif_unread": notif_unread,
        "all_unread": personal_unread + notif_unread,
        "active": "chat",
        "mode": "empty",
        "max_len": MAX_LEN,
    }
    ctx.update(extra)
    return ctx


@login_required
def chat_home(request: HttpRequest):
    _require(request)
    return render(request, "webui/chat_home.html", _shell(request))


@login_required
def chat_thread(request: HttpRequest, user_id: int):
    _require(request)
    other = _other_or_403(request, user_id)
    msgs = chatstore.thread(request.user.pk, other.pk, limit=THREAD_LIMIT)
    if msgs:
        chatstore.mark_read(request.user.pk, other.pk, msgs[-1].id)
    return render(request, "webui/chat_home.html", _shell(
        request, mode="dm", other=other,
        messages_json=[_serialize(m, request.user) for m in msgs],
        last_id=msgs[-1].id if msgs else 0,
    ))


@login_required
def chat_support(request: HttpRequest):
    """«پشتیبانی»: همان تیکت پشتیبانی سایت (ارجاع به تلگرام پشتیبان‌ها) در قالب چت."""
    _require(request)
    ticket = _support_ticket(request)
    msgs = []
    if ticket:
        for i, m in enumerate(ticket.messages):
            msgs.append({
                "id": i + 1, "mine": m.sender == supportstore.Sender.USER, "body": m.body,
                "at": timezone.localtime(m.created_at).strftime("%H:%M"),
            })
    return render(request, "webui/chat_home.html", _shell(
        request, mode="support", messages_json=msgs, last_id=len(msgs),
        support_role=request.user.role if request.user.role in supportstore.RequesterRole.values else "OTHER",
        support_closed=bool(ticket and ticket.status == supportstore.Status.CLOSED),
    ))


@login_required
def chat_channel(request: HttpRequest):
    """«اطلاع‌رسانی»: کانال فقط‌خواندنی اعلان‌های خود کاربر (همان اعلان‌های زنگوله)."""
    _require(request)
    items = notifications.notifications_for(request.user, 50)
    items = list(reversed(items))  # قدیمی ← جدید، مثل یک کانال
    notifications.mark_all_read(request.user)
    return render(request, "webui/chat_home.html", _shell(request, mode="channel", channel_items=items, notif_unread=0))


@login_required
@require_POST
def chat_send(request: HttpRequest, user_id: int):
    _require(request)
    other = _other_or_403(request, user_id)
    body = (request.POST.get("message") or "").strip()
    if not body:
        return JsonResponse({"detail": "متن پیام نمی‌تواند خالی باشد."}, status=400)
    if len(body) > MAX_LEN:
        return JsonResponse({"detail": f"پیام نباید بیشتر از {MAX_LEN} نویسه باشد."}, status=400)
    # جلوگیری از سیل پیام (دابل‌کلیک / اسکریپت): حداکثر ۳۰ پیام در دقیقه
    if not _send_allowed(request.user):
        return JsonResponse({"detail": "تعداد پیام‌ها در یک دقیقه زیاد است؛ کمی صبر کنید."}, status=429)
    msg = chatstore.send(request.user.organization_id, request.user.pk, other.pk, body)
    return JsonResponse({"ok": True, "message": _serialize(msg, request.user)})


@login_required
@require_GET
def chat_poll(request: HttpRequest, user_id: int):
    _require(request)
    other = _other_or_403(request, user_id)
    try:
        after = int(request.GET.get("after", "0"))
    except ValueError:
        after = 0
    new = chatstore.thread(request.user.pk, other.pk, after=after, limit=100)
    if new:
        chatstore.mark_read(request.user.pk, other.pk, new[-1].id)
    return JsonResponse({"messages": [_serialize(m, request.user) for m in new], "online": other.is_online})
