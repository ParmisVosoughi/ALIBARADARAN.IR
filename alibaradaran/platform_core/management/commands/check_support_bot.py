"""Diagnose the support-chat bots (Bale): token, chat id, network, test message.

    python manage.py check_support_bot                         # بررسی ربات بله
    python manage.py check_support_bot --send                  # پیام تست به گروه(ها)
    python manage.py check_support_bot --find-chat             # پیدا کردن chat id گروه
    python manage.py check_support_bot --replies               # آخرین Replyهای دیده‌شده را نشان می‌دهد
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

from django.core.management.base import BaseCommand

from platform_core import bale, filedata


def _call(ch: bale.Channel, method: str, payload: dict | None = None):
    url = f"{ch.base}/bot{ch.token}/{method}"
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"} if data else {})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read().decode()), None
    except urllib.error.HTTPError as e:
        return None, f"HTTP {e.code}: {e.read().decode(errors='replace')[:300]}"
    except Exception as e:  # DNS, timeout, firewall, blocked host ...
        return None, f"{type(e).__name__}: {e}"


class Command(BaseCommand):
    help = "Check the support bot configuration and connectivity (Bale)."

    def add_arguments(self, parser):
        parser.add_argument("--send", action="store_true", help="send a test message to the support chat id")
        parser.add_argument("--find-chat", action="store_true", help="list chat ids seen in recent bot updates (add the bot to your group / message it first)")
        parser.add_argument("--replies", action="store_true", help="نشان‌دادن آخرین پیام‌هایی که ربات دریافت کرده (برای عیب‌یابی Reply)")

    def handle(self, *args, **options):
        out = self.stdout.write
        out("سرویس فعال پشتیبانی: بله (تلگرام فعلاً حذف شده)")
        chans = [bale.channel()]
        for ch in chans:
            out(f"\n=== {ch.label} ({ch.provider}) | {ch.base} ===")
            out(f"توکن: {'تنظیم شده' if ch.token else 'خالی!'} | chat id: {ch.chat_id or 'خالی!'} | secret وب‌هوک: {'هست' if ch.webhook_secret else 'ندارد (برای polling لازم نیست)'}")
            hb = filedata.read_json(filedata.root("support", f"poller_heartbeat_{ch.provider}.json"), None)
            if hb and hb.get("ts"):
                age = int(time.time() - hb["ts"])
                msg = f"poller: آخرین ضربان {age} ثانیه پیش"
                out(self.style.SUCCESS(msg) if age < 180 else self.style.ERROR(msg + " ← poller/کران‌جاب کار نمی‌کند!"))
            else:
                out(self.style.ERROR("poller: تا حالا اجرا نشده (یا به datastore همین سایت دسترسی ندارد) ← کران‌جاب/سرویس support-poller را بررسی کنید."))
            if not ch.token:
                out(self.style.ERROR("توکن خالی است؛ متغیر محیطی را در .env بگذارید و سرویس را Restart کنید."))
                continue
            res, err = _call(ch, "getMe")
            if err:
                out(self.style.ERROR(f"اتصال به API ناموفق: {err}"))
                if any(k in err for k in ("Name or service", "timed out", "unreachable", "Connection")):
                    out("به‌احتمال زیاد سرور به این سرویس دسترسی خروجی ندارد (آدرس tapi.bale.ai باید از سرور قابل دسترسی باشد).")
                continue
            if not res.get("ok"):
                out(self.style.ERROR(f"توکن رد شد: {res}"))
                continue
            out(self.style.SUCCESS(f"ربات پیدا شد: @{res['result'].get('username')}"))
            wh, _ = _call(ch, "getWebhookInfo")
            if wh and wh.get("result", {}).get("url"):
                out(self.style.WARNING("یک webhook فعال است؛ برای polling باید حذف شود (دستور poll_bale_replies خودش حذفش می‌کند)."))

            if options["find_chat"] or options["replies"]:
                bale.delete_webhook(ch)
                res, err = _call(ch, "getUpdates", {"timeout": 1})
                if err:
                    out(self.style.ERROR(f"getUpdates ناموفق: {err}"))
                    continue
                seen = {}
                for u in res.get("result", []):
                    m = u.get("message") or u.get("edited_message") or {}
                    c = m.get("chat") or {}
                    if c.get("id") is not None:
                        seen[c["id"]] = c.get("title") or c.get("username") or c.get("first_name") or ""
                    if options["replies"]:
                        kind = "Reply" if m.get("reply_to_message") else "پیام عادی (Reply نیست)"
                        out(f"  update {u.get('update_id')} | chat {c.get('id')} | {kind} | {(m.get('text') or '')[:40]!r}")
                if options["find_chat"]:
                    if not seen:
                        out("چتی پیدا نشد. ربات را به گروه اضافه کنید (ادمین کنید) و یک پیام در گروه بفرستید، بعد دوباره اجرا کنید.")
                    for cid, name in seen.items():
                        out(f"chat id: {cid}   {name}")
                out("(توجه: این دستور آپدیت‌ها را تأیید نمی‌کند؛ اگر poller فعال است ممکن است قبلاً مصرف کرده باشد.)")
            if options["send"]:
                if not ch.chat_id:
                    out(self.style.ERROR("chat id خالی است."))
                    continue
                res, err = _call(ch, "sendMessage", {"chat_id": ch.chat_id, "text": "✅ تست پشتیبانی سایت"})
                out(self.style.ERROR(f"ارسال ناموفق: {err}") if err else self.style.SUCCESS("پیام تست ارسال شد."))
