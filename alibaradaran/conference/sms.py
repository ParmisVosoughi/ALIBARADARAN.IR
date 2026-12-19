"""پیامک خودکار همایش؛ دقیقاً مثل سمینار (webui/seminar_sms.py) و با همان تنظیمات فرم.

مسئول همایش (مدیر فنی یا مشاورِ دارای «دسترسی پنل پیامک») در فرم همایش پیامک خودکار را روشن
می‌کند و برای هر رویداد متن می‌نویسد:

* ``registered`` — بعد از ثبت‌نام (متن شامل {link} = لینک بلیط می‌تواند باشد)
* ``approved``   — بعد از تأیید فیش توسط مسئول همایش

قواعد مثل سمینار:
* پیش‌فرض خاموش است و فقط با تنظیمات فرم همایش (``Seminar.sms_auto``) ارسال می‌شود.
* خطای پیامک هرگز جلوی ثبت‌نام / تأیید را نمی‌گیرد.
* هر رویداد برای هر سفارش فقط یک بار می‌رود (``ConferenceRegistration.sms_sent`` روی ردیف اصلی).
* اگر چند نفر یک شماره داشته باشند (مثلاً والد با چند فرزند) آن شماره فقط یک پیامک می‌گیرد.
* «شماره‌های اضافه» همان پیامک را مستقل از ثبت‌نام‌کننده و فقط یک بار برای هر رویداد/سفارش می‌گیرند.
* نتیجه در «سابقهٔ پیامک‌ها» به نام سازندهٔ همایش ثبت می‌شود.
"""
from __future__ import annotations

import logging

from django.db import transaction

from platform_core import sms
from webui import seminar_sms
from webui.seminar_sms import _log

from .models import ConferenceInfo, ConferenceRegistration

logger = logging.getLogger(__name__)

KIND = "conference"
EVENTS = seminar_sms.CONF_EVENTS


def send_event(lead_id: int, event: str, base_url: str = "") -> bool:
    """پیامک خودکار یک رویداد را برای افراد سفارش (و شماره‌های اضافه) می‌فرستد. هیچ‌وقت exception بالا نمی‌دهد.

    مقدار برگشتی: آیا پیام ثبت‌نام‌کنندگان با موفقیت رفت.
    """
    ok = False
    try:
        ok = _send_event(lead_id, event, base_url, extra=False)
    except Exception:  # noqa: BLE001 - پیامک نباید جلوی ثبت‌نام/تأیید را بگیرد
        logger.exception("conference auto-sms failed (registration=%s, event=%s)", lead_id, event)
    try:
        _send_event(lead_id, event, base_url, extra=True)
    except Exception:  # noqa: BLE001
        logger.exception("conference auto-sms (extra numbers) failed (registration=%s, event=%s)", lead_id, event)
    return ok


def _send_event(lead_id: int, event: str, base_url: str, extra: bool = False) -> bool:
    if event not in EVENTS:
        return False
    marker = f"{event}+extra" if extra else event
    with transaction.atomic():
        lead = (ConferenceRegistration.objects.select_for_update()
                .select_related("seminar", "seminar__created_by").filter(pk=lead_id).first())
        if lead is None:
            return False
        lead = lead.lead if not lead.is_lead and lead.group else lead
        seminar = lead.seminar
        cfg = seminar_sms.normalize_config(seminar.sms_auto, KIND)
        item = cfg["events"][event]
        if not (cfg["enabled"] and item["on"] and item["text"].strip()):
            return False
        if marker in (lead.sms_sent or []):
            return False
        if lead.status == ConferenceRegistration.Status.REJECTED:
            return False
        people = lead.order_rows
        by_phone: dict[str, list[str]] = {}
        for person in people:
            phone = sms.normalize_phone(person.phone)
            if phone:
                by_phone.setdefault(phone, []).append(person.full_name)
        if extra:
            targets = [("شمارهٔ اضافه", p, None) for p in cfg["extra_phones"] if p not in by_phone]
            if not targets:
                return False
        else:
            targets = [("، ".join(names)[:60], phone, names) for phone, names in by_phone.items()]
        link = f"{base_url.rstrip('/')}/conference/ticket/{lead.token}" if base_url else ""
        # قبل از ارسال علامت می‌زنیم تا درخواست‌های هم‌زمان دوبار نفرستند؛ اگر هیچ پیامی نرفت علامت برداشته می‌شود
        lead.sms_sent = list(lead.sms_sent or []) + [marker]
        lead.save(update_fields=["sms_sent"])
    if not targets:  # شمارهٔ هیچ‌کدام از افراد سفارش معتبر نیست
        _log(seminar, [(lead.full_name, lead.phone or "", False, "شمارهٔ موبایل معتبر نیست.", "")],
             seminar_sms.render_values(item["text"], seminar, lead.full_name, lead.reg_number, link), "")
        return False
    try:
        backend = sms.get_backend()
    except sms.SmsError as exc:
        for shown, phone, _names in targets:
            _log(seminar, [(shown, phone, False, str(exc), "")],
                 seminar_sms.render_values(item["text"], seminar, shown, lead.reg_number, link), "")
        _unmark(lead_id, marker)
        return False
    rows, any_ok, all_ok = [], False, True
    for shown, phone, _names in targets:
        body = seminar_sms.render_values(item["text"], seminar, shown if _names else lead.full_name, lead.reg_number, link)
        res = sms.send_bulk(backend, [phone], body).get(phone) or sms.RecipientResult(False, "نتیجه‌ای از سرویس پیامک دریافت نشد.")
        _log(seminar, [(shown, phone, res.ok, res.error, res.message_id)], body, backend.name)
        any_ok = any_ok or res.ok
        all_ok = all_ok and res.ok
    if not any_ok:
        _unmark(lead_id, marker)  # هیچ‌کدام نرفت؛ بعداً قابل تلاش دوباره
    return all_ok


def _unmark(lead_id: int, marker: str) -> None:
    lead = ConferenceRegistration.objects.filter(pk=lead_id).first()
    if lead is not None and marker in (lead.sms_sent or []):
        lead.sms_sent = [m for m in lead.sms_sent if m != marker]
        lead.save(update_fields=["sms_sent"])


def send_after_commit(lead_id: int, event: str, base_url: str = "") -> None:
    """بعد از ثبت نهایی تراکنش (اگر داخل تراکنش باشیم) پیامک را می‌فرستد."""
    transaction.on_commit(lambda: seminar_sms.run_in_background(send_event, lead_id, event, base_url))
