"""پیامک خودکار سمینار/فرم.

مسئول سمینار (مدیر فنی یا مشاورِ دارای «دسترسی پنل پیامک») در فرم سمینار پیامک خودکار را
روشن می‌کند و برای هر رویداد متن می‌نویسد؛ بعد از آن، خود سامانه در لحظهٔ رویداد پیامک را
برای ثبت‌نام‌کننده می‌فرستد:

* ``registered`` — بعد از ثبت‌نام در سمینار
* ``approved``   — بعد از تأیید ثبت‌نام (مثلاً بعد از بررسی فیش واریزی)
* ``exam_done``  — بعد از اتمام آزمون سمینار

قواعد:
* خطای پیامک هرگز جلوی ثبت‌نام / آزمون را نمی‌گیرد (همه‌چیز try/except است).
* هر رویداد برای هر ثبت‌نام فقط یک بار فرستاده می‌شود (``SeminarRegistration.sms_sent``).
* نتیجه در «سابقهٔ پیامک‌ها» (SmsMessage / SmsRecipient) به نام سازندهٔ سمینار ثبت می‌شود.
* متن‌ها می‌توانند متغیر داشته باشند: {name} {title} {code} {date} {time} {link}.
* «شماره‌های اضافه» (``extra_phones``): شماره‌هایی که در بانک داده نیستند (مثلاً مدیر، مسئول سمینار یا
  هر شماره‌ٔ دلخواه) همان پیامکِ هر رویداد را هم دریافت می‌کنند. ارسال به آن‌ها مستقل از ثبت‌نام‌کننده
  و فقط یک بار برای هر رویداد/ثبت‌نام است (نشانهٔ ``<event>+extra`` در ``sms_sent``).
"""
from __future__ import annotations

import logging
import re

from django.conf import settings
from django.db import transaction
from django.urls import reverse

from platform_core import sms
from platform_core.models import Seminar, SeminarRegistration, SmsMessage, SmsRecipient
from platform_core.permissions import sms_access_for

from .templatetags.jalali_tags import gregorian_to_jalali

logger = logging.getLogger(__name__)

EVENTS = {
    "registered": "بعد از ثبت‌نام",
    "approved": "بعد از تأیید ثبت‌نام",
    "exam_done": "بعد از اتمام آزمون",
}
PLACEHOLDERS = {
    "name": "نام ثبت‌نام‌کننده", "title": "عنوان سمینار", "code": "کد پیگیری",
    "date": "تاریخ برگزاری", "time": "ساعت شروع", "link": "لینک آزمون",
}
_DEFAULT_TEXTS = {
    "registered": "{name} عزیز، ثبت‌نام شما در «{title}» انجام شد. کد پیگیری: {code}",
    "approved": "{name} عزیز، ثبت‌نام شما در «{title}» تأیید شد. کد پیگیری: {code}",
    "exam_done": "{name} عزیز، آزمون «{title}» را با موفقیت به پایان رساندید. ممنون از شما.",
}


# همایش: فقط دو رویداد (آزمون ندارد) و {link} لینک بلیط است
CONF_EVENTS = {key: EVENTS[key] for key in ("registered", "approved")}
PLACEHOLDERS_CONF = {**{k: v for k, v in PLACEHOLDERS.items() if k != "link"}, "link": "لینک بلیط"}
_DEFAULT_TEXTS_CONF = {
    "registered": "{name} عزیز، ثبت‌نام شما در همایش «{title}» انجام شد. کد پیگیری: {code}\nبلیط شما: {link}",
    "approved": "{name} عزیز، ثبت‌نام شما در همایش «{title}» تأیید شد. بلیط شما: {link}",
    "exam_done": "",
}
MAX_EXTRA_PHONES = 50


def is_conf_kind(kind) -> bool:
    return str(kind) == "conference"


def events_for(kind="seminar") -> dict:
    return CONF_EVENTS if is_conf_kind(kind) else EVENTS


def placeholders_for(kind="seminar") -> dict:
    return PLACEHOLDERS_CONF if is_conf_kind(kind) else PLACEHOLDERS


def default_config(kind="seminar") -> dict:
    texts = _DEFAULT_TEXTS_CONF if is_conf_kind(kind) else _DEFAULT_TEXTS
    return {"enabled": False, "extra_phones": [],
            "events": {key: {"on": False, "text": texts[key]} for key in EVENTS}}


def _clean_phone_list(values) -> list[str]:
    """فهرست شماره‌ها را معتبر، یکتا و به شکل 09XXXXXXXXX برمی‌گرداند (نامعتبرها حذف می‌شوند)."""
    out: list[str] = []
    for value in values or []:
        phone = sms.normalize_phone(value)
        if phone and phone not in out:
            out.append(phone)
    return out[:MAX_EXTRA_PHONES]


def split_phone_text(text) -> list[str]:
    """متن خام (هر شماره در یک خط، یا جداشده با ویرگول/فارسی/فاصله‌ٔ بزرگ) را به تکه‌های شماره می‌شکند."""
    return [part for part in re.split(r"[\n\r,;،؛\t]+", str(text or "")) if part.strip()]


def normalize_config(raw, kind="seminar") -> dict:
    """تنظیمات ذخیره‌شده را به ساختار کامل و امن تبدیل می‌کند (برای نمایش فرم و ارسال)."""
    cfg = default_config(kind)
    if not isinstance(raw, dict):
        return cfg
    cfg["enabled"] = bool(raw.get("enabled"))
    extra = raw.get("extra_phones")
    cfg["extra_phones"] = _clean_phone_list(extra if isinstance(extra, list) else [])
    events = raw.get("events") if isinstance(raw.get("events"), dict) else {}
    for key in EVENTS:
        item = events.get(key)
        if isinstance(item, dict):
            cfg["events"][key] = {"on": bool(item.get("on")), "text": str(item.get("text") or "")}
    return cfg


def effective_config(seminar) -> dict:
    """تنظیم پیامکِ مؤثر. سمیناری که هیچ‌وقت تنظیم پیامک نگرفته (sms_auto خالی) پیامک پیش‌فرض «ثبت‌نام انجام شد»
    را می‌فرستد تا ثبت‌نام‌کننده بی‌پیام نماند؛ اگر مسئول سمینار پیامک را تنظیم/خاموش کرده باشد همان اعمال می‌شود."""
    raw = getattr(seminar, "sms_auto", None)
    if isinstance(raw, dict) and raw:
        return normalize_config(raw)
    cfg = default_config("seminar")
    cfg["enabled"] = True
    cfg["events"]["registered"] = {"on": True, "text": _DEFAULT_TEXTS["registered"]}
    return cfg


def max_len() -> int:
    try:
        return int(getattr(settings, "SMS_MAX_LENGTH", 500))
    except (TypeError, ValueError):
        return 500


def parse_post(post, existing_raw=None, kind="seminar"):
    """(config, errors) از فیلدهای فرم سمینار/همایش. اگر پیامک خاموش باشد متن‌های قبلی حفظ می‌شود."""
    cfg = normalize_config(existing_raw, kind)
    errors: dict[str, str] = {}
    cfg["enabled"] = post.get("sms_enabled") == "on"
    allowed = events_for(kind)
    for key, label in EVENTS.items():
        if key not in allowed:  # رویدادی که برای این نوع فرم وجود ندارد همیشه خاموش است
            cfg["events"][key]["on"] = False
            continue
        text = sms.clean_body(post.get(f"sms_text_{key}", ""))
        on = post.get(f"sms_on_{key}") == "on"
        if text or not cfg["events"][key]["text"]:
            cfg["events"][key]["text"] = text
        cfg["events"][key]["on"] = on
        if not cfg["enabled"] or not on:
            continue
        if not text:
            errors[f"sms_{key}"] = f"متن پیامک «{label}» را بنویسید."
        elif len(text) > max_len():
            errors[f"sms_{key}"] = f"متن پیامک «{label}» حداکثر {max_len()} کاراکتر باشد."
    raw_extra = split_phone_text(post.get("sms_extra_phones", ""))
    valid = list(dict.fromkeys(p for p in (sms.normalize_phone(x) for x in raw_extra) if p))
    cfg["extra_phones"] = valid[:MAX_EXTRA_PHONES]
    if cfg["enabled"]:
        bad = [part.strip() for part in raw_extra if sms.normalize_phone(part) is None]
        if bad:
            errors["sms_extra_phones"] = "این شماره‌ها معتبر نیستند: " + "، ".join(bad[:5]) + ("…" if len(bad) > 5 else "")
        elif len(valid) > MAX_EXTRA_PHONES:
            errors["sms_extra_phones"] = f"حداکثر {MAX_EXTRA_PHONES} شمارهٔ اضافه مجاز است."
    if cfg["enabled"] and not any(cfg["events"][k]["on"] for k in allowed) and not errors:
        errors["sms"] = "برای پیامک خودکار حداقل یک زمان ارسال (مثلاً بعد از ثبت‌نام) را انتخاب کنید."
    return cfg, errors


def can_edit(user) -> bool:
    return sms_access_for(user)


# ───────────────────────── ارسال ─────────────────────────
def _registrant_name(reg: SeminarRegistration) -> str:
    for answer in reg.answers or []:
        label = str((answer or {}).get("label", ""))
        value = str((answer or {}).get("value", "")).strip()
        if value and "نام" in label and "کاربری" not in label:
            return value[:60]
    return "ثبت‌نام‌کننده"


def render_values(template: str, seminar: Seminar, name: str, code: str, link: str = "") -> str:
    date_text = time_text = ""
    if seminar.event_date:
        jy, jm, jd = gregorian_to_jalali(seminar.event_date.year, seminar.event_date.month, seminar.event_date.day)
        date_text = f"{jy:04d}/{jm:02d}/{jd:02d}"
    if seminar.start_time:
        time_text = seminar.start_time.strftime("%H:%M")
    values = {"name": name, "title": seminar.title, "code": code, "date": date_text, "time": time_text, "link": link}
    out = template
    for key, value in values.items():  # جایگزینی ساده؛ str.format به‌خاطر آکولادهای دلخواه کاربر استفاده نمی‌شود
        out = out.replace("{" + key + "}", value)
    return sms.clean_body(out)


def render_text(template: str, reg: SeminarRegistration, link: str = "") -> str:
    return render_values(template, reg.seminar, _registrant_name(reg), reg.tracking_code, link)


def _log(seminar: Seminar, rows: list[tuple[str, str, bool, str, str]], body: str, provider: str) -> None:
    """یک پیام در «سابقهٔ پیامک‌ها» با یک ردیف برای هر شماره. rows: (نام، شماره، موفق؟، خطا، شناسهٔ پیام)."""
    owner = seminar.created_by
    info = sms.count_segments(body)
    ok_count = sum(1 for r in rows if r[2])
    message = SmsMessage.objects.create(
        organization=getattr(owner, "organization", None), sender=owner,
        sender_name=f"خودکار · {seminar.title}"[:200], body=body, segments=max(info["parts"], 1),
        provider=provider, total_count=len(rows), sent_count=ok_count, failed_count=len(rows) - ok_count,
    )
    for name, phone, ok, error, message_id in rows:
        SmsRecipient.objects.create(
            message=message, student=None, name=name[:200], phone=phone[:64],
            status=SmsRecipient.Status.SENT if ok else SmsRecipient.Status.FAILED,
            error=error[:300], provider_message_id=message_id[:64],
        )


def send_event(reg_id: int, event: str, base_url: str = "") -> bool:
    """پیامک خودکار یک رویداد را برای ثبت‌نام‌کننده (و شماره‌های اضافه) می‌فرستد. هیچ‌وقت exception بالا نمی‌دهد.

    مقدار برگشتی: آیا پیامِ خودِ ثبت‌نام‌کننده با موفقیت رفت.
    """
    ok = False
    try:
        ok = _send_event(reg_id, event, base_url, extra=False)
    except Exception:  # noqa: BLE001 - پیامک نباید جلوی ثبت‌نام/آزمون را بگیرد
        logger.exception("seminar auto-sms failed (registration=%s, event=%s)", reg_id, event)
    try:
        _send_event(reg_id, event, base_url, extra=True)
    except Exception:  # noqa: BLE001
        logger.exception("seminar auto-sms (extra numbers) failed (registration=%s, event=%s)", reg_id, event)
    return ok


def _send_event(reg_id: int, event: str, base_url: str, extra: bool = False) -> bool:
    if event not in EVENTS:
        return False
    marker = f"{event}+extra" if extra else event
    with transaction.atomic():
        reg = (SeminarRegistration.objects.select_for_update()
               .select_related("seminar", "seminar__created_by").filter(pk=reg_id).first())
        if reg is None:
            return False
        seminar = reg.seminar
        cfg = effective_config(seminar)
        item = cfg["events"][event]
        if not (cfg["enabled"] and item["on"] and item["text"].strip()):
            return False
        if marker in (reg.sms_sent or []):
            return False
        if event != "exam_done" and reg.status == SeminarRegistration.Status.REJECTED:
            return False
        reg_phone = sms.normalize_phone(reg.phone)
        if extra:
            targets = [("شمارهٔ اضافه", p) for p in cfg["extra_phones"] if p != reg_phone]
            if not targets:
                return False
        else:
            targets = [(_registrant_name(reg), reg_phone)] if reg_phone else []
        link = ""
        if seminar.test_id and base_url:
            link = base_url.rstrip("/") + reverse("seminar_test", kwargs={"token": reg.public_id})
        body = render_text(item["text"], reg, link)
        if not body:
            return False
        # قبل از ارسال علامت می‌زنیم تا درخواست‌های هم‌زمان دوبار نفرستند؛ اگر ارسال شکست خورد، علامت برداشته می‌شود
        reg.sms_sent = list(reg.sms_sent or []) + [marker]
        reg.save(update_fields=["sms_sent", "updated_at"])
    try:
        return _deliver(reg, seminar, targets, body, reg_id, marker)
    except Exception:  # noqa: BLE001 - اگر چیزی شکست، علامت برداشته شود تا بعداً دوباره قابل ارسال باشد
        _unmark(reg_id, marker)
        raise


def _deliver(reg, seminar, targets, body, reg_id, marker) -> bool:
    if not targets:  # شمارهٔ ثبت‌نام‌کننده نامعتبر است
        _log(seminar, [(_registrant_name(reg), reg.phone or "", False, "شمارهٔ موبایل معتبر نیست.", "")], body, "")
        return False
    try:
        backend = sms.get_backend()
    except sms.SmsError as exc:
        _log(seminar, [(n, p, False, str(exc), "") for n, p in targets], body, "")
        _unmark(reg_id, marker)
        return False
    results = sms.send_bulk(backend, [p for _, p in targets], body)
    rows = []
    for name, phone in targets:
        res = results.get(phone) or sms.RecipientResult(False, "نتیجه‌ای از سرویس پیامک دریافت نشد.")
        rows.append((name, phone, res.ok, res.error, res.message_id))
    _log(seminar, rows, body, backend.name)
    all_ok = all(r[2] for r in rows)
    if not any(r[2] for r in rows):
        _unmark(reg_id, marker)  # هیچ‌کدام نرفت؛ بعداً قابل تلاش دوباره
    return all_ok


def _unmark(reg_id: int, event: str) -> None:
    reg = SeminarRegistration.objects.filter(pk=reg_id).first()
    if reg is not None and event in (reg.sms_sent or []):
        reg.sms_sent = [e for e in reg.sms_sent if e != event]
        reg.save(update_fields=["sms_sent", "updated_at"])


def run_in_background(fn, *args) -> None:
    """ارسال پیامک (تماس شبکه تا چند ثانیه) نباید پاسخ ثبت‌نام/تأیید را به تأخیر بیندازد؛ در نخ جدا اجرا می‌شود.
    در تست‌ها (pytest) یا با SMS_ASYNC=False هم‌زمان اجرا می‌شود."""
    import sys
    import threading

    from django.db import connection

    if not getattr(settings, "SMS_ASYNC", True) or "pytest" in sys.modules:
        fn(*args)
        return

    def _run():
        try:
            fn(*args)
        except Exception:  # noqa: BLE001
            logger.exception("background sms failed")
        finally:
            connection.close()

    threading.Thread(target=_run, daemon=True).start()


def send_after_commit(reg_id: int, event: str, request=None) -> None:
    """بعد از ثبت نهایی تراکنش (اگر داخل تراکنش باشیم) پیامک را می‌فرستد."""
    base = ""
    if request is not None:
        try:
            base = request.build_absolute_uri("/").rstrip("/")
        except Exception:  # noqa: BLE001
            base = ""
    transaction.on_commit(lambda: run_in_background(send_event, reg_id, event, base))
