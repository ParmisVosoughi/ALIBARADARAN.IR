"""پنل پیامک: ارسال پیامک به دانش‌آموزان.

دسترسی: مدیر فنی همیشه؛ مشاور / مشاور ناظر فقط اگر مدیر فنی «دسترسی پنل پیامک»
را برایش روشن کرده باشد (UserProfile.sms_access، مثل دسترسی سمینار).

نکات امنیتی:
* گیرنده فقط از میان دانش‌آموزانی انتخاب می‌شود که `student_scope_for(user)` به کاربر
  می‌دهد؛ شناسه‌های ارسالی از فرم با همین فهرست تقاطع گرفته می‌شود و شمارهٔ دلخواه
  پذیرفته نمی‌شود (مشاور نمی‌تواند به غیر از دانش‌آموزان خودش پیامک بفرستد).
* سقف تعداد گیرنده، سقف ارسال در ساعت و جلوگیری از ارسال تکراری (دابل‌کلیک).
* متن پیامک در AuditEvent نوشته نمی‌شود؛ فقط شمارنده‌ها.
"""
from __future__ import annotations

import hashlib
import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from platform_core import sms
from platform_core.audit import audit, security_event
from platform_core.models import CounselorStudentRelation, SmsMessage, SmsRecipient, User
from platform_core.models import Notification
from platform_core.permissions import (
    sms_access_for, sms_approver_for, sms_approvers, sms_needs_approval, student_scope_for,
)

from . import profile as profile_tools
from .templatetags.jalali_tags import fa_num

logger = logging.getLogger(__name__)

HISTORY_PAGE_SIZE = 25
AUDIENCES = ("selected", "all", "counselor")


# ───────────────────────── دسترسی و تنظیمات ─────────────────────────
def _require_access(request):
    if not sms_access_for(request.user):
        security_event(request, "ROLE_ACCESS_DENIED")
        raise PermissionDenied("Access denied")


def _require_approver(request):
    """صفحهٔ تأیید: تأییدکنندهٔ پیامک (مشاور «پنل ویژه») یا مدیر فنی."""
    user = request.user
    if user.is_disabled or not (sms_approver_for(user) or user.role == User.Role.TECH_ADMIN):
        security_event(request, "ROLE_ACCESS_DENIED")
        raise PermissionDenied("Access denied")


def _is_decider(user) -> bool:
    return not user.is_disabled and (sms_approver_for(user) or user.role == User.Role.TECH_ADMIN)


def _notify(organization, recipient, kind: str, title: str, body: str = ""):
    try:
        Notification.objects.create(organization=organization, recipient=recipient, kind=kind, title=title[:200], body=body)
    except Exception:  # noqa: BLE001 - اعلان نباید جلوی ارسال/تأیید را بگیرد
        logger.exception("sms notification failed")


def _is_admin(user) -> bool:
    return user.role == User.Role.TECH_ADMIN


def _can_pick_counselor(user) -> bool:
    return user.role in (User.Role.TECH_ADMIN, User.Role.SUPERVISOR)


def _setting_int(name: str, default: int) -> int:
    try:
        return int(getattr(settings, name, default))
    except (TypeError, ValueError):
        return default


def _to_int(value):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


# ───────────────────────── فهرست دانش‌آموزان قابل پیامک ─────────────────────────
def _student_rows(user) -> list[dict]:
    """دانش‌آموزان فعالی که این کاربر اجازهٔ پیامک دادن به آن‌ها را دارد (مرتب بر اساس نام)."""
    profiles = list(
        student_scope_for(user).filter(user__is_disabled=False).select_related("user").order_by("user__name", "id")
    )
    counselor_of: dict[int, User] = {}
    if user.role != User.Role.COUNSELOR:
        relations = CounselorStudentRelation.objects.filter(
            organization=user.organization, status="ACTIVE", valid_to__isnull=True,
        ).select_related("counselor")
        counselor_of = {relation.student_id: relation.counselor for relation in relations}
    rows = []
    for profile in profiles:
        account = profile.user
        counselor = user if user.role == User.Role.COUNSELOR else counselor_of.get(profile.id)
        rows.append({
            "id": profile.id,
            "user_id": account.id,
            "name": account.name or "",
            "raw": account.email or "",
            "phone": sms.normalize_phone(account.email),
            "counselor_id": counselor.id if counselor else None,
            "counselor_name": (counselor.name or counselor.email) if counselor else "",
        })
    return rows


def _counselor_options(rows: list[dict]) -> list[dict]:
    seen = {}
    for row in rows:
        if row["counselor_id"] is not None:
            seen[row["counselor_id"]] = row["counselor_name"]
    return [{"id": cid, "name": name} for cid, name in sorted(seen.items(), key=lambda item: item[1])]


def _choose_recipients(request, rows):
    """(audience, counselor_id, selected_ids, chosen_rows) بر پایهٔ فرم؛ همیشه زیرمجموعهٔ `rows`."""
    audience = request.POST.get("audience", "selected")
    if audience not in AUDIENCES:
        audience = "selected"
    if audience == "counselor" and not _can_pick_counselor(request.user):
        audience = "selected"
    selected = set()
    for raw in request.POST.getlist("recipients"):
        value = _to_int(raw)
        if value is not None:
            selected.add(value)
    counselor_id = _to_int(request.POST.get("counselor_id"))
    if audience == "all":
        chosen = list(rows)
    elif audience == "counselor":
        chosen = [row for row in rows if counselor_id is not None and row["counselor_id"] == counselor_id]
    else:
        chosen = [row for row in rows if row["id"] in selected]
    return audience, counselor_id, selected, chosen


# ───────────────────────── محدودیت نرخ و ارسال تکراری ─────────────────────────
def _rate_limited(user) -> bool:
    limit = _setting_int("SMS_MAX_SENDS_PER_HOUR", 20)
    if limit <= 0:
        return False
    key = f"sms-sends:{user.pk}"
    if cache.add(key, 1, timeout=3600):
        return False
    try:
        return cache.incr(key) > limit
    except ValueError:  # کلید بین add و incr منقضی شد
        cache.set(key, 1, timeout=3600)
        return False


def _refund_rate(user) -> None:
    try:
        cache.decr(f"sms-sends:{user.pk}")
    except ValueError:
        pass


def _duplicate_key(user, body: str, phones) -> str:
    digest = hashlib.sha256(f"{user.pk}\n{body}\n{','.join(sorted(phones))}".encode("utf-8")).hexdigest()
    return f"sms-dup:{digest}"


# ───────────────────────── صفحه‌ها ─────────────────────────
def _messages_for(user):
    qs = SmsMessage.objects.select_related("sender")
    if _is_admin(user):
        return qs.filter(organization=user.organization)
    if sms_approver_for(user):  # تأییدکننده: پیامک‌های خودش + درخواست‌های در انتظار + تصمیم‌های خودش
        return qs.filter(Q(sender=user) | Q(approved_by=user) | Q(approval_status="pending", organization=user.organization))
    return qs.filter(sender=user)


def _panel_context(request, rows, values=None):
    user = request.user
    values = values or {"body": "", "audience": "selected", "counselor_id": None, "selected": set()}
    ctx = {
        "rows": rows,
        "values": values,
        "total": len(rows),
        "total_valid": sum(1 for row in rows if row["phone"]),
        "invalid_count": sum(1 for row in rows if not row["phone"]),
        "counselors": _counselor_options(rows) if _can_pick_counselor(user) else [],
        "can_pick_counselor": _can_pick_counselor(user),
        "provider": sms.provider_status(),
        "max_len": _setting_int("SMS_MAX_LENGTH", 500),
        "max_recipients": _setting_int("SMS_MAX_RECIPIENTS_PER_SEND", 1000),
        "recent": list(_messages_for(user)[:5]),
        "is_admin": _is_admin(user),
        "needs_approval": sms_needs_approval(user),
        "active": "sms",
    }
    return ctx


@login_required
def sms_panel(request):
    _require_access(request)
    return render(request, "webui/sms_panel.html", _panel_context(request, _student_rows(request.user)))


@require_POST
@login_required
def sms_send(request):
    _require_access(request)
    user = request.user
    rows = _student_rows(user)
    body = sms.clean_body(request.POST.get("body", ""))
    audience, counselor_id, selected, chosen = _choose_recipients(request, rows)
    values = {"body": body, "audience": audience, "counselor_id": counselor_id, "selected": selected}

    def fail(text: str):
        messages.error(request, text)
        return render(request, "webui/sms_panel.html", _panel_context(request, rows, values))

    max_len = _setting_int("SMS_MAX_LENGTH", 500)
    max_recipients = _setting_int("SMS_MAX_RECIPIENTS_PER_SEND", 1000)
    if not body:
        return fail("متن پیامک را وارد کنید.")
    if len(body) > max_len:
        return fail(f"متن پیامک بیش از حد طولانی است (حداکثر {fa_num(max_len)} کاراکتر).")
    if not chosen:
        return fail("هیچ دانش‌آموزی برای ارسال انتخاب نشده است.")
    phones = list(dict.fromkeys(row["phone"] for row in chosen if row["phone"]))
    if not phones:
        return fail("هیچ‌کدام از دانش‌آموزان انتخاب‌شده شمارهٔ موبایل معتبر ندارند.")
    if len(phones) > max_recipients:
        return fail(f"در هر بار ارسال حداکثر {fa_num(max_recipients)} شمارهٔ متفاوت مجاز است؛ گیرندگان را کمتر کنید.")
    try:
        backend = sms.get_backend()
    except sms.SmsError as exc:
        return fail(str(exc))

    dup_key = _duplicate_key(user, body, phones)
    if not cache.add(dup_key, 1, timeout=60):
        return fail("همین پیام همین چند لحظه پیش برای همین گیرندگان ارسال شد. اگر مطمئنید دوباره می‌خواهید بفرستید، یک دقیقه صبر کنید.")
    if _rate_limited(user):
        cache.delete(dup_key)
        return fail(f"تعداد ارسال در یک ساعت از حد مجاز ({fa_num(_setting_int('SMS_MAX_SENDS_PER_HOUR', 20))} بار) بیشتر شد؛ کمی بعد دوباره تلاش کنید.")

    info = sms.count_segments(body)
    if sms_needs_approval(user):
        return _submit_for_approval(request, user, body, info, backend, chosen, audience)
    message = SmsMessage.objects.create(
        organization=user.organization, sender=user, sender_name=(user.name or user.email)[:200], body=body,
        segments=max(info["parts"], 1), provider=backend.name, total_count=len(chosen),
    )
    results = sms.send_bulk(backend, phones, body)

    recipients, sent = [], 0
    for row in chosen:
        phone = row["phone"]
        if phone is None:
            status, error, message_id = SmsRecipient.Status.FAILED, "شمارهٔ موبایل معتبر ثبت نشده است.", ""
            shown_phone = row["raw"][:64]
        else:
            result = results.get(phone) or sms.RecipientResult(False, "نتیجه‌ای از سرویس پیامک دریافت نشد.")
            status = SmsRecipient.Status.SENT if result.ok else SmsRecipient.Status.FAILED
            error, message_id, shown_phone = result.error[:300], result.message_id[:64], phone
        sent += status == SmsRecipient.Status.SENT
        recipients.append(SmsRecipient(
            message=message, student_id=row["user_id"], name=row["name"][:200], phone=shown_phone,
            status=status, error=error, provider_message_id=message_id,
        ))
    SmsRecipient.objects.bulk_create(recipients)
    message.sent_count = sent
    message.failed_count = len(recipients) - sent
    message.save(update_fields=["sent_count", "failed_count", "updated_at"])
    audit(request, "sms.sent", "SmsMessage", message, metadata={
        "recipients": len(recipients), "sent": sent, "failed": message.failed_count,
        "segments": message.segments, "provider": backend.name, "audience": audience,
    })

    if sent == 0:
        cache.delete(dup_key)  # امکان تلاش دوباره بدون صبر ۶۰ ثانیه
        _refund_rate(user)  # ارسالِ کاملاً ناموفق از سقف ساعتی کم نشود
        messages.error(request, "پیامک برای هیچ‌کس ارسال نشد. جزئیات خطا در صفحهٔ نتیجه آمده است.")
    elif message.failed_count:
        messages.warning(request, f"پیامک برای {fa_num(sent)} نفر ارسال شد و برای {fa_num(message.failed_count)} نفر ناموفق بود.")
    else:
        messages.success(request, f"پیامک برای {fa_num(sent)} نفر ارسال شد.")
    if backend.name == "console":
        messages.info(request, "سرویس پیامک در حالت آزمایشی است؛ پیامک واقعی برای دانش‌آموزان ارسال نشد.")
    return redirect("sms_detail", message_id=message.id)


@login_required
def sms_history(request):
    if not _is_decider(request.user):
        _require_access(request)
    page = Paginator(_messages_for(request.user), HISTORY_PAGE_SIZE).get_page(request.GET.get("page"))
    return render(request, "webui/sms_history.html", {"page": page, "is_admin": _is_admin(request.user), "active": "sms"})


@login_required
def sms_detail(request, message_id: int):
    if not _is_decider(request.user):
        _require_access(request)
    message = get_object_or_404(_messages_for(request.user), pk=message_id)
    return render(request, "webui/sms_detail.html", {
        "sms_msg": message, "recipients": message.recipients.all(), "is_admin": _is_admin(request.user),
        "can_decide": message.approval_status == "pending" and _is_decider(request.user) and message.sender_id != request.user.id,
        "cost_parts": message.segments * message.sent_count, "active": "sms",
    })


@require_POST
@login_required
def sms_set_access(request, user_id: int):
    """مدیر فنی: دادن/گرفتن دسترسی پنل پیامک به مشاور یا مشاور ناظر."""
    if request.user.role != User.Role.TECH_ADMIN or request.user.is_disabled:
        security_event(request, "ROLE_ACCESS_DENIED")
        raise PermissionDenied("Access denied")
    target = get_object_or_404(User, pk=user_id, role__in=(User.Role.COUNSELOR, User.Role.SUPERVISOR))
    enabled = request.POST.get("sms_access") == "on"
    extra = profile_tools.get_extra(target)
    extra.sms_access = enabled
    extra.save(update_fields=["sms_access", "updated_at"])
    audit(request, "user.sms_access_changed", "User", target, metadata={"sms_access": enabled})
    messages.success(request, f"دسترسی پنل پیامک برای «{target.name or target.email}» {'فعال' if enabled else 'غیرفعال'} شد.")
    return redirect("staff_access")


# ───────────────────────── تأیید پیامک قبل از ارسال ─────────────────────────
def _submit_for_approval(request, user, body, info, backend, chosen, audience):
    """پیامک مشاور/ناظر ارسال نمی‌شود؛ به صف تأییدکنندهٔ پیامک می‌رود."""
    message = SmsMessage.objects.create(
        organization=user.organization, sender=user, sender_name=(user.name or user.email)[:200], body=body,
        segments=max(info["parts"], 1), provider=backend.name, total_count=len(chosen), approval_status="pending",
    )
    recipients, invalid = [], 0
    for row in chosen:
        if row["phone"] is None:
            invalid += 1
            recipients.append(SmsRecipient(message=message, student_id=row["user_id"], name=row["name"][:200], phone=row["raw"][:64],
                                           status=SmsRecipient.Status.FAILED, error="شمارهٔ موبایل معتبر ثبت نشده است."))
        else:
            recipients.append(SmsRecipient(message=message, student_id=row["user_id"], name=row["name"][:200], phone=row["phone"],
                                           status=SmsRecipient.Status.PENDING))
    SmsRecipient.objects.bulk_create(recipients)
    message.failed_count = invalid
    message.save(update_fields=["failed_count", "updated_at"])
    for approver in sms_approvers(user.organization):
        _notify(user.organization, approver, "SMS_APPROVAL", "درخواست ارسال پیامک برای تأیید",
                f"از طرف {message.sender_name} برای {len(recipients) - invalid} گیرنده")
    audit(request, "sms.approval_requested", "SmsMessage", message, metadata={
        "recipients": len(recipients), "segments": message.segments, "audience": audience,
    })
    messages.info(request, "پیامک شما برای تأیید ارسال شد. بعد از تأیید، به‌صورت خودکار برای دانش‌آموزان فرستاده می‌شود.")
    return redirect("sms_detail", message_id=message.id)


@login_required
def sms_approvals(request):
    _require_approver(request)
    pending = (SmsMessage.objects.filter(organization=request.user.organization, approval_status="pending")
               .select_related("sender").order_by("created_at"))
    decided = (SmsMessage.objects.filter(organization=request.user.organization, approval_status__in=("approved", "rejected"))
               .select_related("sender").order_by("-decided_at")[:15])
    return render(request, "webui/sms_approvals.html", {
        "pending": list(pending), "decided": list(decided), "provider": sms.provider_status(),
        "is_admin": _is_admin(request.user), "active": "sms_approvals",
    })


@require_POST
@login_required
def sms_approve(request, message_id: int):
    _require_approver(request)
    user = request.user
    try:
        backend = sms.get_backend()
    except sms.SmsError as exc:
        messages.error(request, str(exc))
        return redirect("sms_detail", message_id=message_id)
    with transaction.atomic():
        message = get_object_or_404(SmsMessage.objects.select_for_update(), pk=message_id, organization=user.organization)
        if message.approval_status != "pending":
            messages.error(request, "این درخواست قبلاً بررسی شده است.")
            return redirect("sms_detail", message_id=message.id)
        if message.sender_id == user.id and user.role != User.Role.TECH_ADMIN:
            raise PermissionDenied("Access denied")
        message.approval_status = "approved"
        message.approved_by = user
        message.approver_name = (user.name or user.email)[:200]
        message.decided_at = timezone.now()
        message.provider = backend.name
        message.save(update_fields=["approval_status", "approved_by", "approver_name", "decided_at", "provider", "updated_at"])
    rows = list(message.recipients.filter(status=SmsRecipient.Status.PENDING))
    phones = list(dict.fromkeys(row.phone for row in rows))
    try:
        results = sms.send_bulk(backend, phones, message.body) if phones else {}
    except Exception:  # noqa: BLE001 - پیامک تأییدشده نباید در وضعیت «در انتظار» گیر کند
        logger.exception("sms approve send crashed (message=%s)", message.pk)
        results = {}
    sent = 0
    for row in rows:
        result = results.get(row.phone) or sms.RecipientResult(False, "نتیجه‌ای از سرویس پیامک دریافت نشد.")
        row.status = SmsRecipient.Status.SENT if result.ok else SmsRecipient.Status.FAILED
        row.error, row.provider_message_id = result.error[:300], result.message_id[:64]
        sent += bool(result.ok)
    SmsRecipient.objects.bulk_update(rows, ["status", "error", "provider_message_id"])
    message.sent_count = sent
    message.failed_count = message.recipients.filter(status=SmsRecipient.Status.FAILED).count()
    message.save(update_fields=["sent_count", "failed_count", "updated_at"])
    audit(request, "sms.approved", "SmsMessage", message, metadata={
        "recipients": message.total_count, "sent": sent, "failed": message.failed_count, "provider": backend.name,
    })
    if message.sender:
        _notify(user.organization, message.sender, "SMS_DECISION", "پیامک شما تأیید و ارسال شد",
                f"{sent} نفر از {message.total_count} نفر")
    if sent == 0:
        messages.error(request, "پیامک تأیید شد ولی برای هیچ‌کس ارسال نشد. جزئیات خطا در همین صفحه است.")
    elif message.failed_count:
        messages.warning(request, f"تأیید شد؛ برای {fa_num(sent)} نفر ارسال شد و برای {fa_num(message.failed_count)} نفر ناموفق بود.")
    else:
        messages.success(request, f"تأیید شد و پیامک برای {fa_num(sent)} نفر ارسال شد.")
    if backend.name == "console":
        messages.info(request, "سرویس پیامک در حالت آزمایشی است؛ پیامک واقعی ارسال نشد.")
    return redirect("sms_detail", message_id=message.id)


@require_POST
@login_required
def sms_reject(request, message_id: int):
    _require_approver(request)
    user = request.user
    reason = sms.clean_body(request.POST.get("reason", ""))[:300]
    with transaction.atomic():
        message = get_object_or_404(SmsMessage.objects.select_for_update(), pk=message_id, organization=user.organization)
        if message.approval_status != "pending":
            messages.error(request, "این درخواست قبلاً بررسی شده است.")
            return redirect("sms_detail", message_id=message.id)
        message.approval_status = "rejected"
        message.approved_by = user
        message.approver_name = (user.name or user.email)[:200]
        message.decided_at = timezone.now()
        message.reject_reason = reason
        message.save(update_fields=["approval_status", "approved_by", "approver_name", "decided_at", "reject_reason", "updated_at"])
        message.recipients.filter(status=SmsRecipient.Status.PENDING).update(status=SmsRecipient.Status.FAILED, error="درخواست رد شد؛ ارسال نشد.")
        message.failed_count = message.recipients.filter(status=SmsRecipient.Status.FAILED).count()
        message.save(update_fields=["failed_count", "updated_at"])
    audit(request, "sms.rejected", "SmsMessage", message, metadata={"recipients": message.total_count})
    if message.sender:
        _notify(user.organization, message.sender, "SMS_DECISION", "پیامک شما رد شد", reason or "دلیلی نوشته نشده است.")
    messages.success(request, "درخواست رد شد و پیامکی ارسال نشد.")
    return redirect("sms_approvals")


@require_POST
@login_required
def sms_history_clear(request):
    """مدیر فنی: پاک‌کردن کل تاریخچهٔ پیامک‌ها (درخواست‌های در انتظار تأیید نگه داشته می‌شوند)."""
    user = request.user
    if user.role != User.Role.TECH_ADMIN or user.is_disabled:
        security_event(request, "ROLE_ACCESS_DENIED")
        raise PermissionDenied("Access denied")
    qs = SmsMessage.objects.filter(Q(organization=user.organization) | Q(organization__isnull=True)).exclude(approval_status="pending")
    count = qs.count()
    qs.delete()  # گیرندگان با CASCADE پاک می‌شوند
    audit(request, "sms.history_cleared", "SmsMessage", metadata={"messages_deleted": count})
    messages.success(request, f"تاریخچهٔ پیامک‌ها پاک شد ({fa_num(count)} ارسال).")
    return redirect("sms_history")
