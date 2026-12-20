"""همایش: ثبت‌نام، بلیط (QR)، اسکن و حضور و غیاب. همه‌چیز از دیتابیس خوانده می‌شود."""
from __future__ import annotations

import re
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, Http404, HttpRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from platform_core.audit import audit, client_ip, security_event
from platform_core.context_processors import site_base
from platform_core.models import Seminar, User
from platform_core.permissions import scanner_access_for, scanner_creator_for, seminar_access_for

from .models import ConferenceInfo, ConferenceRegistration

_DIGITS = "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩"
_PHONE_RE = re.compile(r"^09\d{9}$")


def media_dir() -> Path:
    path = Path(settings.MEDIA_ROOT) / "conference" / "posters"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _ascii(raw: str) -> str:
    return (raw or "").translate(str.maketrans(_DIGITS, "01234567890123456789"))


def can_manage(user, seminar: Seminar) -> bool:
    if scanner_access_for(user):  # اکانت اسکنر: همهٔ همایش‌ها، فقط همین پنل
        return seminar.kind == Seminar.Kind.CONFERENCE
    return bool(seminar_access_for(user)) and (user.role == User.Role.TECH_ADMIN or seminar.created_by_id == user.id)


MAX_PEOPLE = 5


def fee_of(seminar: Seminar) -> int:
    """هزینهٔ هر نفر (تومان)؛ ۰ یعنی رایگان."""
    return int(seminar.fee_amount) if seminar.is_paid and seminar.fee_amount else 0


def lookup_discount(raw: str):
    from platform_core.models import DiscountCode
    code = _ascii(raw or "").strip().upper().replace(" ", "-")
    return DiscountCode.objects.filter(code=code).first() if code else None


def unit_price(fee: int, percent: int) -> int:
    return max(fee - (fee * percent) // 100, 0)


def active_count(seminar: Seminar) -> int:
    """تعداد نفرات (ردشده‌ها ظرفیت را اشغال نمی‌کنند)."""
    return seminar.conference_registrations.exclude(status=ConferenceRegistration.Status.REJECTED).count()


def _receipt_helpers():
    from webui.seminar_views import _delete_receipt, _receipt_dir, _save_poster
    return _delete_receipt, _receipt_dir, _save_poster


def _closed(seminar: Seminar, need: int = 1) -> str:
    if active_count(seminar) + need > seminar.capacity:
        return "ظرفیت این همایش تکمیل شده است." if need == 1 else "ظرفیت باقی‌ماندهٔ همایش برای این تعداد نفر کافی نیست."
    return ""


def price_info(request: HttpRequest, seminar_id: int):
    """پیش‌نمایش قیمت (JSON) برای فرم ثبت‌نام: تعداد نفر + کد تخفیف."""
    seminar = get_object_or_404(Seminar, pk=seminar_id, kind=Seminar.Kind.CONFERENCE, status=Seminar.Status.PUBLISHED)
    rl_key = f"conf-price:{client_ip(request) or '?'}"
    hits = int(cache.get(rl_key, 0))
    if hits >= 1200:
        return JsonResponse({"error": "rate"}, status=429)
    cache.set(rl_key, hits + 1, timeout=3600)
    n = _ascii(request.GET.get("n", "1"))
    n = int(n) if n.isdigit() and 1 <= int(n) <= MAX_PEOPLE else 1
    raw = request.GET.get("code", "")
    obj = lookup_discount(raw)
    fee = fee_of(seminar)
    pct = obj.percent if obj else 0
    unit = unit_price(fee, pct)
    return JsonResponse({"fee": fee, "n": n, "code_entered": bool(raw.strip()), "valid": bool(obj), "percent": pct,
                         "unit": unit, "total": unit * n, "base_total": fee * n})


def register(request: HttpRequest, seminar: Seminar):
    """فرم ثبت‌نام همایش (یک نفر یا چند نفر در یک سفارش)؛ از seminar_register صدا زده می‌شود.
    مثل سمینار: اگر مبلغ کل بیشتر از صفر باشد، عکس فیش واریزی الزامی است و ثبت‌نام تا تأیید مسئول «در انتظار تأیید» می‌ماند.
    برای چند نفر فقط یک فیش (مجموع مبلغ) و یک بلیط/QR صادر می‌شود."""
    import logging
    import secrets
    closed = _closed(seminar)
    fee = fee_of(seminar)
    count, code_raw = 1, ""
    from webui.seminar_views import _validate_answers
    persons = [{"i": i, "full_name": "", "phone": "", "grade": "", "field": "", "city": "", "companions": "1", "errors": {},
                "extra_ctx": _validate_answers(seminar, None, prefix=f"p{i}_")[0], "extra_answers": []} for i in range(1, MAX_PEOPLE + 1)]
    form_error, code_error, receipt_error = "", "", ""
    if request.method == "POST" and not closed:
        p = request.POST
        c = _ascii(p.get("count", "1"))
        count = int(c) if c.isdigit() and 1 <= int(c) <= MAX_PEOPLE else 1
        code_raw = (p.get("discount_code") or "").strip()
        bad = False
        for pr in persons[:count]:
            i = pr["i"]
            for k in ("full_name", "phone", "grade", "field", "city", "companions"):
                pr[k] = (p.get(f"{k}_{i}") or "").strip()
            pr["phone"], pr["companions"] = _ascii(pr["phone"]), _ascii(pr["companions"])
            e = pr["errors"]
            if not 2 <= len(pr["full_name"]) <= 120:
                e["full_name"] = "نام و نام خانوادگی را وارد کنید."
            if not _PHONE_RE.match(pr["phone"]):
                e["phone"] = "شماره موبایل را به‌صورت 09xxxxxxxxx وارد کنید."
            if pr["grade"] not in ConferenceRegistration.GRADES:
                e["grade"] = "مقطع تحصیلی را انتخاب کنید."
            if pr["field"] not in ConferenceRegistration.FIELDS:
                e["field"] = "رشته تحصیلی را انتخاب کنید."
            if len(pr["city"]) > 80:
                e["city"] = "نام شهر حداکثر ۸۰ نویسه باشد."
            if not (pr["companions"].isdigit() and 1 <= int(pr["companions"]) <= 10):
                e["companions"] = "تعداد همراهان باید بین ۱ تا ۱۰ باشد."
            from webui.seminar_views import _validate_answers
            pr["extra_ctx"], pr["extra_answers"], extra_ok = _validate_answers(seminar, p, prefix=f"p{i}_")
            bad = bad or bool(e) or not extra_ok
        keys = [(pr["phone"], pr["full_name"]) for pr in persons[:count]]
        if len(set(keys)) != len(keys):
            form_error, bad = "یک نفر را دو بار وارد کرده‌اید.", True
        disc = lookup_discount(code_raw) if code_raw else None
        if code_raw and not disc:
            code_error, bad = "کد تخفیف معتبر نیست.", True
        pct = disc.percent if disc else 0
        price = unit_price(fee, pct)
        total = price * count  # سرور دوباره حساب می‌کند؛ مبلغ ارسالی از مرورگر ملاک نیست
        receipt_file = request.FILES.get("receipt")
        if total > 0 and not receipt_file:
            receipt_error, bad = "بارگذاری عکس فیش واریزی الزامی است.", True
        if not bad:
            rl_key = f"conf-reg:{client_ip(request) or '?'}"
            hits = int(cache.get(rl_key, 0))
            if hits >= 60:
                form_error = "تعداد تلاش‌های شما زیاد بود؛ کمی بعد دوباره امتحان کنید."
            else:
                cache.set(rl_key, hits + 1, timeout=3600)
                delete_receipt, receipt_dir, save_image = _receipt_helpers()
                saved = ""
                if total > 0:
                    try:
                        saved = save_image(receipt_file, receipt_dir(), "فیش واریزی")
                    except ValueError as exc:
                        receipt_error = str(exc)
                    except Exception:
                        logging.getLogger(__name__).exception("conference receipt save failed (seminar=%s)", seminar.pk)
                        receipt_error = "ذخیرهٔ عکس فیش انجام نشد؛ دوباره تلاش کنید یا عکس دیگری انتخاب کنید."
                if not receipt_error:
                    # تأیید همیشه دستی است: همایش پولی (حتی با کد تخفیف ۱۰۰٪) در انتظار تأیید می‌ماند؛ فقط همایش رایگان خودکار تأیید می‌شود
                    status = ConferenceRegistration.Status.PENDING if fee > 0 else ConferenceRegistration.Status.APPROVED
                    live = ~Q(status=ConferenceRegistration.Status.REJECTED)  # ثبت‌نام ردشده جلوی ثبت‌نام دوباره را نمی‌گیرد
                    try:
                        with transaction.atomic():
                            locked = Seminar.objects.select_for_update().get(pk=seminar.pk)
                            dup = [pr for pr in persons[:count] if locked.conference_registrations.filter(live, phone=pr["phone"], full_name=pr["full_name"]).exists()]
                            if dup and count == 1:  # همین شخص قبلاً ثبت‌نام شده: بلیط/وضعیت قبلی
                                delete_receipt(saved)
                                old = locked.conference_registrations.filter(live, phone=dup[0]["phone"], full_name=dup[0]["full_name"]).first()
                                return redirect(f"/conference/ticket/{old.lead.token}")
                            if dup:
                                delete_receipt(saved)
                                for pr in dup:
                                    pr["errors"]["phone"] = "این فرد قبلاً در این همایش ثبت‌نام شده است."
                            elif _closed(locked, count):
                                delete_receipt(saved)
                                closed = _closed(locked, count)
                            else:
                                ip = (client_ip(request) or "").strip() or None
                                try:
                                    import ipaddress
                                    ip = str(ipaddress.ip_address(ip)) if ip else None
                                except ValueError:
                                    ip = None
                                group = secrets.token_hex(8)
                                lead = None
                                for pr in persons[:count]:
                                    reg = ConferenceRegistration.objects.create(
                                        seminar=seminar, full_name=pr["full_name"], phone=pr["phone"], grade=pr["grade"], field=pr["field"],
                                        city=pr["city"], companions=int(pr["companions"]), extra_answers=pr["extra_answers"], ip_address=ip, group=group,
                                        discount_code=disc.code if disc else "", discount_percent=pct, price=price,
                                        is_lead=lead is None, status=status, receipt=saved if lead is None else "")
                                    lead = lead or reg
                                from . import sms as conference_sms
                                conference_sms.send_after_commit(lead.pk, "registered", site_base(request))  # پیامک خودکار طبق تنظیمات فرم همایش
                                try:
                                    with transaction.atomic():  # خطای لاگ نباید تراکنش ثبت‌نام را خراب کند
                                        audit(request, "conference.registered", "Seminar", seminar, metadata={"registration_id": lead.pk, "people": count, "total": total})
                                except Exception:
                                    logging.getLogger(__name__).exception("conference audit failed (seminar=%s)", seminar.pk)
                                return redirect(f"/conference/ticket/{lead.token}?new=1")
                    except Exception:
                        delete_receipt(saved)
                        logging.getLogger(__name__).exception("conference registration failed (seminar=%s)", seminar.pk)
                        form_error = "ثبت‌نام انجام نشد؛ لطفاً چند لحظه بعد دوباره تلاش کنید."
    info = ConferenceInfo.objects.filter(seminar=seminar).first()
    return render(request, "conference/register.html", {
        "seminar": seminar, "info": info, "persons": persons, "count": count, "count_choices": range(1, MAX_PEOPLE + 1),
        "code_raw": code_raw, "code_error": code_error, "closed": closed, "form_error": form_error, "fee": fee,
        "receipt_error": receipt_error,
        "has_errors": any(pr["errors"] or any(x["error"] for x in pr["extra_ctx"]) for pr in persons[:count]) or bool(code_error) or bool(receipt_error),
        "grades": ConferenceRegistration.GRADES, "fields": ConferenceRegistration.FIELDS, "grade_names": seminar.grade_list})


def ticket(request: HttpRequest, token: str):
    """بلیط؛ فقط با توکن غیرقابل‌حدس (همان که در QR هست). یک بلیط برای کل سفارش است.
    تا وقتی ثبت‌نام تأیید نشده، به‌جای بلیط/QR صفحهٔ وضعیت نشان داده می‌شود."""
    reg = ConferenceRegistration.objects.select_related("seminar").filter(token=token).first()
    if reg is None:
        raise Http404()
    if not reg.is_lead:  # لینک قدیمیِ یک نفرِ هم‌سفارش → بلیط اصلیِ همان سفارش
        lead = reg.lead
        if lead.pk != reg.pk:
            return redirect(f"/conference/ticket/{lead.token}")
    s = reg.seminar
    info = ConferenceInfo.objects.filter(seminar=s).first()
    head, _, last = (s.title or "همایش").rpartition(" ")
    people = reg.order_rows
    total = sum(r.price for r in people)
    ctx = {"reg": reg, "s": s, "info": info, "title_head": head, "title_last": last, "people": people,
           "order_total": total, "order_size": len(people)}
    if reg.status == ConferenceRegistration.Status.APPROVED:
        ctx.update({"qr_url": f"{site_base(request)}/conference/scan/{reg.token}", "animate": request.GET.get("new") == "1"})
        template = "conference/ticket.html"
    else:
        template = "conference/ticket_status.html"
    resp = render(request, template, ctx)
    resp["Cache-Control"] = "private, no-store"
    resp["X-Robots-Tag"] = "noindex"
    return resp


@login_required
def scan(request: HttpRequest, token: str):
    """مقصد QR: فقط کاربر مجاز همان همایش؛ ثبت‌نام را پیدا و در پنل ثبت‌نام‌ها هایلایت می‌کند."""
    reg = ConferenceRegistration.objects.select_related("seminar").filter(token=token).first()
    if reg is None:
        raise Http404()
    if not can_manage(request.user, reg.seminar):
        security_event(request, "ROLE_ACCESS_DENIED")
        raise PermissionDenied("Access denied")
    # اسکن QR = ثبت خودکار حضور (اتمیک؛ فقط اگر سفارش تأیید شده و هنوز حضور ثبت نشده)
    if reg.lead.status != ConferenceRegistration.Status.APPROVED:
        messages.error(request, "ثبت‌نام این سفارش هنوز تأیید نشده است؛ حضور ثبت نشد.")
    else:
        changed = ConferenceRegistration.objects.filter(pk=reg.pk, checked_in_at__isnull=True).update(
            checked_in_at=timezone.now(), checked_in_by=request.user)
        if changed:
            audit(request, "conference.scan_check_in", "Seminar", reg.seminar, metadata={"registration_id": reg.pk})
            messages.success(request, f"حضور «{reg.full_name}» با اسکن کد ثبت شد.")
        else:
            messages.warning(request, "این بلیط قبلاً اسکن شده و حضور آن ثبت شده است.")
    return redirect(f"/conference/{reg.seminar_id}/registrations?hl={reg.pk}#reg-{reg.pk}")


@login_required
def attendance_export(request: HttpRequest, seminar_id: int):
    """خروجی اکسل فقط از افرادی که حضورشان ثبت شده است."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from platform_core.downloads import download_response
    from platform_core.reports import _jalali_stamp, _text_cell

    seminar = get_object_or_404(Seminar, pk=seminar_id, kind=Seminar.Kind.CONFERENCE)
    if not can_manage(request.user, seminar):
        security_event(request, "ROLE_ACCESS_DENIED")
        raise PermissionDenied("Access denied")
    rows = list(seminar.conference_registrations.filter(checked_in_at__isnull=False)
                .select_related("checked_in_by").order_by("checked_in_at", "id"))
    labels = []
    for r in rows:
        for a in r.extra_answers or []:
            lab = str(a.get("label", "")).strip()
            if lab and lab not in labels:
                labels.append(lab)
    wb = Workbook()
    ws = wb.active
    ws.title = "حاضرین"
    ws.sheet_view.rightToLeft = True
    head = ["ردیف", "شماره ثبت‌نام", "نام", "موبایل", "مقطع", "رشته", "شهر", "همراهان", "وضعیت حضور", "زمان حضور", "ثبت‌کننده"] + labels
    ws.append(head)
    for c in ws[1]:
        _text_cell(c, c.value)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F3B8C")
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for i, r in enumerate(rows, 1):
        ans = {str(a.get("label", "")).strip(): a.get("value", "") for a in (r.extra_answers or [])}
        ws.append([i, r.reg_number, r.full_name, r.phone, r.grade, r.field, r.city or "—", r.companions, "حاضر",
                   _jalali_stamp(r.checked_in_at), r.checked_in_by.name if r.checked_in_by else "—"] + [ans.get(l, "") or "—" for l in labels])
    alignment = Alignment(horizontal="center", vertical="center")
    for row in ws.iter_rows(min_row=2):
        for c in row:
            _text_cell(c, c.value)
            c.alignment = alignment
            if c.column in (2, 4):
                c.number_format = "@"
                c.value = str(c.value)
    for idx in range(1, len(head) + 1):
        letter = get_column_letter(idx)
        width = max(len(str(c.value or "")) for c in ws[letter]) + 4
        ws.column_dimensions[letter].width = min(max(width, 12), 40)
    ws.freeze_panes = "A2"
    from io import BytesIO
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    audit(request, "conference.attendance_export", "Seminar", seminar)
    resp = download_response(buf, f"conference-{seminar.id}-attendance.xlsx",
                             "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Cache-Control"] = "no-store, private"
    return resp


def _orders(rows):
    """ردیف‌های هم‌گروه را کنار هم می‌آورد و برای هر ردیف اطلاعات سفارش را اضافه می‌کند."""
    by_group, order = {}, []
    for r in rows:
        key = r.group or f"solo-{r.pk}"
        if key not in by_group:
            by_group[key] = []
            order.append(key)
        by_group[key].append(r)
    out = []
    for key in order:
        members = sorted(by_group[key], key=lambda r: (not r.is_lead, r.pk))
        lead = members[0]
        total = sum(m.price for m in members)
        for i, m in enumerate(members):
            m.order_lead, m.order_size, m.order_total, m.order_first = lead, len(members), total, i == 0
            m.order_receipt = lead.receipt
            m.order_status = lead.status
            out.append(m)
    return out


@login_required
def registrations(request: HttpRequest, seminar_id: int):
    seminar = get_object_or_404(Seminar, pk=seminar_id, kind=Seminar.Kind.CONFERENCE)
    if not can_manage(request.user, seminar):
        security_event(request, "ROLE_ACCESS_DENIED")
        raise PermissionDenied("Access denied")
    qs = seminar.conference_registrations.select_related("checked_in_by")
    q = _ascii(request.GET.get("q", ""))[:100].strip()
    hl = request.GET.get("hl", "")
    status = request.GET.get("status", "all")
    if status not in ConferenceRegistration.Status.values:
        status = "all"
    if q and not hl:
        exact = qs.filter(reg_number=q).first()
        if exact:
            return redirect(f"/conference/{seminar.id}/registrations?hl={exact.pk}#reg-{exact.pk}")
    hl_id = int(hl) if hl.isdigit() else None
    everyone = list(qs)
    rows = everyone
    if status != "all":
        rows = [r for r in rows if r.status == status]
    if q and hl_id is None:
        ql = q.lower()
        rows = [r for r in rows if ql in r.full_name.lower() or ql in r.phone or ql in r.reg_number or ql in r.city.lower()]
        keep = {r.group or f"solo-{r.pk}" for r in rows}  # با پیدا شدن یک نفر، کل سفارش او نمایش داده شود
        rows = [r for r in everyone if (r.group or f"solo-{r.pk}") in keep and (status == "all" or r.status == status)]
    rows = _orders(rows)
    selected = next((r for r in rows if r.pk == hl_id), None) if hl_id else None
    if hl_id and selected is None:
        pick = next((r for r in _orders(everyone) if r.pk == hl_id), None)
        selected = pick
        if pick is not None:
            rows = [r for r in _orders(everyone) if (r.group or f"solo-{r.pk}") == (pick.group or f"solo-{pick.pk}")]
    total = len(everyone)
    done = sum(1 for r in everyone if r.checked_in_at)
    return render(request, "conference/registrations.html", {
        "seminar": seminar, "rows": rows, "q": q, "hl": hl_id, "selected": selected, "active": "seminars", "status": status,
        "status_choices": ConferenceRegistration.Status.choices, "is_paid": fee_of(seminar) > 0,
        "selected_group": [r for r in rows if selected and (r.group or f"solo-{r.pk}") == (selected.group or f"solo-{selected.pk}")] if selected else [],
        "summary": {"total": total, "checked_in": done, "waiting": total - done,
                    "pending": sum(1 for r in everyone if r.status == "pending" and r.is_lead),
                    "approved": sum(1 for r in everyone if r.status == "approved"),
                    "rejected": sum(1 for r in everyone if r.status == "rejected")}})


@require_POST
@login_required
def check_in(request: HttpRequest, reg_id: int):
    reg = get_object_or_404(ConferenceRegistration.objects.select_related("seminar"), pk=reg_id)
    if not can_manage(request.user, reg.seminar):
        security_event(request, "ROLE_ACCESS_DENIED")
        raise PermissionDenied("Access denied")
    back = redirect(f"/conference/{reg.seminar_id}/registrations?hl={reg.pk}#reg-{reg.pk}")
    if reg.lead.status != ConferenceRegistration.Status.APPROVED:
        messages.error(request, "ثبت‌نام این سفارش هنوز تأیید نشده است؛ ابتدا فیش را بررسی و تأیید کنید.")
        return back
    # به‌روزرسانی اتمیک: فقط اگر هنوز ورود ثبت نشده؛ ثبت دوباره ممکن نیست
    targets = ConferenceRegistration.objects.filter(checked_in_at__isnull=True)
    if request.POST.get("all") == "1" and reg.group:
        targets = targets.filter(group=reg.group)
    else:
        targets = targets.filter(pk=reg.pk)
    changed = targets.update(checked_in_at=timezone.now(), checked_in_by=request.user)
    if changed > 1:
        messages.success(request, f"ورود {changed} نفر از این سفارش ثبت شد.")
    elif changed:
        messages.success(request, f"ورود «{reg.full_name}» ثبت شد.")
    else:
        messages.warning(request, "این بلیط قبلاً استفاده شده و ورود دوباره ثبت نمی‌شود.")
    return back


@require_POST
@login_required
def set_status(request: HttpRequest, reg_id: int):
    """تأیید/رد پرداخت: روی کل سفارش (همهٔ افراد هم‌گروه) اعمال می‌شود."""
    reg = get_object_or_404(ConferenceRegistration.objects.select_related("seminar"), pk=reg_id)
    if not can_manage(request.user, reg.seminar):
        security_event(request, "ROLE_ACCESS_DENIED")
        raise PermissionDenied("Access denied")
    new = request.POST.get("status")
    if new not in ConferenceRegistration.Status.values:
        raise Http404()
    back = redirect(f"/conference/{reg.seminar_id}/registrations?hl={reg.pk}#reg-{reg.pk}")
    with transaction.atomic():  # قفل روی همایش: دو کلیک/دو مسئول هم‌زمان نتیجهٔ ناسازگار یا پیامک تکراری نسازند
        locked = Seminar.objects.select_for_update().get(pk=reg.seminar_id)
        rows = ConferenceRegistration.objects.filter(group=reg.group) if reg.group else ConferenceRegistration.objects.filter(pk=reg.pk)
        if new != ConferenceRegistration.Status.APPROVED and rows.filter(checked_in_at__isnull=False).exists():
            messages.error(request, "حضور این سفارش ثبت شده است؛ برای حفظ آمار، وضعیت آن دیگر قابل تغییر نیست.")
            return back
        current = ConferenceRegistration.objects.filter(pk=reg.lead.pk).values_list("status", flat=True).first() or reg.status
        if current == new:
            messages.info(request, "این ثبت‌نام قبلاً در همین وضعیت بوده است.")
            return back
        if new != ConferenceRegistration.Status.REJECTED and current == ConferenceRegistration.Status.REJECTED:
            if active_count(locked) + rows.count() > locked.capacity:  # برگرداندن ردشده‌ها فقط اگر ظرفیت باشد
                messages.error(request, "ظرفیت باقی‌ماندهٔ همایش برای فعال‌کردن دوبارهٔ این سفارش کافی نیست.")
                return back
        rows.update(status=new)
        if new == ConferenceRegistration.Status.APPROVED:
            from . import sms as conference_sms
            conference_sms.send_after_commit(reg.lead.pk, "approved", site_base(request))  # پیامک «بعد از تأیید» (بعد از commit و در پس‌زمینه)
    audit(request, "conference.registration_status", "Seminar", reg.seminar, metadata={"registration_id": reg.pk, "status": new})
    messages.success(request, "وضعیت ثبت‌نام تغییر کرد.")
    return back


@login_required
def receipt(request: HttpRequest, reg_id: int):
    """فیش واریزی فقط برای سازندهٔ همایش و مدیر فنی قابل مشاهده است."""
    reg = get_object_or_404(ConferenceRegistration.objects.select_related("seminar"), pk=reg_id)
    if not can_manage(request.user, reg.seminar):
        security_event(request, "ROLE_ACCESS_DENIED")
        raise PermissionDenied("Access denied")
    _, receipt_dir, _ = _receipt_helpers()
    lead = reg.lead
    path = receipt_dir() / Path(lead.receipt or "x").name
    if not lead.receipt or not path.is_file():
        raise Http404()
    response = FileResponse(open(path, "rb"), content_type="image/jpeg")
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


# ───────────────────────── پنل اسکنر ─────────────────────────
@login_required
def scanner_panel(request: HttpRequest):
    """خانهٔ اکانت اسکنر: فهرست همایش‌ها با آمار حضور."""
    if not (scanner_access_for(request.user) or request.user.role == User.Role.TECH_ADMIN):
        security_event(request, "ROLE_ACCESS_DENIED")
        raise PermissionDenied("Access denied")
    items = []
    for s in Seminar.objects.filter(kind=Seminar.Kind.CONFERENCE).order_by("-created_at", "-id"):
        regs = s.conference_registrations
        items.append({"s": s, "total": regs.count(), "done": regs.filter(checked_in_at__isnull=False).count()})
    return render(request, "conference/scanner_panel.html", {"items": items, "active": "scanner"})


@login_required
def scanner_accounts(request: HttpRequest):
    """ساخت اکانت اسکنر (فقط نقش اسکنر) توسط مشاورِ دارای دسترسی؛ فهرست اسکنرهای ساخته‌شده."""
    if not scanner_creator_for(request.user):
        security_event(request, "ROLE_ACCESS_DENIED")
        raise PermissionDenied("Access denied")
    from django.contrib.auth.password_validation import validate_password
    from django.core.exceptions import ValidationError
    from django.db import IntegrityError
    from platform_core.models import UserProfile
    if request.method == "POST":
        action = request.POST.get("action", "create")
        if action == "toggle":
            target = User.objects.filter(pk=request.POST.get("user_id", "0") or 0, role=User.Role.SCANNER).first()
            owner_ok = target is not None and (request.user.role == User.Role.TECH_ADMIN or UserProfile.objects.filter(user=target, scanner_owner=request.user).exists())
            if not owner_ok:
                raise Http404()
            target.is_disabled = not target.is_disabled
            target.save(update_fields=["is_disabled"])
            audit(request, "scanner.toggle", "User", target, metadata={"disabled": target.is_disabled})
            messages.success(request, "وضعیت اکانت اسکنر تغییر کرد.")
            return redirect("/conference/scanners")
        name = request.POST.get("name", "").strip()[:200]
        email = request.POST.get("email", "").strip().lower()
        password = request.POST.get("password", "")
        try:
            validate_password(password)
        except ValidationError:
            messages.error(request, "رمز عبور ایمن نیست (حداقل ۸ کاراکتر، نه فقط عدد و نه رایج).")
            return redirect("/conference/scanners")
        if not name or "@" not in email or User.objects.filter(email=email).exists():
            messages.error(request, "نام یا ایمیل نامعتبر است، یا این ایمیل قبلاً ثبت شده است.")
            return redirect("/conference/scanners")
        try:
            with transaction.atomic():
                user = User.objects.create_user(email=email, password=password, name=name, role=User.Role.SCANNER, organization=request.user.organization)
                user.plain_password = password
                user.save(update_fields=["plain_password"])
                extra, _ = UserProfile.objects.get_or_create(user=user)
                extra.scanner_owner = request.user
                extra.save(update_fields=["scanner_owner", "updated_at"])
        except IntegrityError:
            messages.error(request, "ایجاد حساب انجام نشد.")
            return redirect("/conference/scanners")
        audit(request, "scanner.create", "User", user)
        messages.success(request, f"اکانت اسکنر «{user.name}» ساخته شد.")
        return redirect("/conference/scanners")
    qs = User.objects.filter(role=User.Role.SCANNER)
    if request.user.role != User.Role.TECH_ADMIN:
        qs = qs.filter(profile_extra__scanner_owner=request.user)
    return render(request, "conference/scanner_accounts.html", {"scanners": qs.order_by("-id"), "active": "scanner_accounts"})
