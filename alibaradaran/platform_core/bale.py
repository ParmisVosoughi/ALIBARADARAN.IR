"""Minimal Bot API client برای چت پشتیبانی سایت — فقط «بله».

تلگرام فعلاً حذف شده تا ارسال پیام و دریافت پاسخ سریع‌تر شود (بدون thread/pool اضافه و بدون
انتظار برای سرویسی که روی سرورهای ایران بسته است).

فقط از کتابخانهٔ استاندارد (urllib) استفاده می‌کند. توابع «نرم» شکست می‌خورند: اگر بله تنظیم نباشد
یا در دسترس نباشد، لاگ می‌شود و پیام کاربر باز هم در فایل ذخیره می‌ماند.
"""
from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from django.conf import settings

logger = logging.getLogger(__name__)

BASE = "https://tapi.bale.ai"
PROVIDER = "bale"
_SEND_TIMEOUT = 6  # بیشینهٔ انتظار کاربر برای ارسال
_DOWN_SECONDS = 120  # اگر شبکه جواب نداد، چند ثانیه سراغش نمی‌رویم تا ویجت کند نشود
_down_until = 0.0


@dataclass(frozen=True)
class Channel:
    provider: str
    base: str
    token: str
    chat_id: str
    webhook_secret: str

    @property
    def label(self) -> str:
        return "بله"

    @property
    def configured(self) -> bool:
        return bool(self.token and self.chat_id)


def channel() -> Channel:
    g = lambda name: (getattr(settings, name, "") or "").strip()
    return Channel(PROVIDER, BASE, g("SUPPORT_BALE_TOKEN"), g("SUPPORT_BALE_CHAT_ID"), g("SUPPORT_BALE_WEBHOOK_SECRET"))


def is_configured() -> bool:
    return channel().configured


# ---- درخواست‌ها -----------------------------------------------------------
def _post(ch: Channel, method: str, payload: dict, timeout: int = _SEND_TIMEOUT):
    url = f"{ch.base}/bot{ch.token}/{method}"
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def send_message(text: str, reply_to_message_id: str | None = None, on_late=None) -> str | None:
    """پیام را به گروه پشتیبانی بله می‌فرستد و شناسهٔ پیام را برمی‌گرداند (یا None).
    on_late فقط برای سازگاری با کد قبلی است و دیگر لازم نیست."""
    global _down_until
    ch = channel()
    if not ch.configured:
        logger.warning("Support bot is not configured (BALE_BOT_TOKEN / BALE_SUPPORT_CHAT_ID); message was saved but not relayed")
        return None
    if time.monotonic() < _down_until:
        return None
    payload = {"chat_id": ch.chat_id, "text": text[:4000]}
    if reply_to_message_id:
        try:
            # شناسه‌های قدیمیِ ذخیره‌شده ممکن است «123|tg:456» باشند؛ فقط بخش بله را برمی‌داریم.
            parts = [p for p in str(reply_to_message_id).split("|") if p and not p.startswith("tg:")]
            payload["reply_to_message_id"] = int(parts[0])
        except (IndexError, TypeError, ValueError):
            pass
    try:
        result = _post(ch, "sendMessage", payload)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:300]
        logger.error("Bale sendMessage HTTP %s: %s", exc.code, body)
        if "reply_to_message_id" in payload and exc.code == 400:  # شاید پیام اصلی پاک شده؛ بدون ریپلای دوباره
            return send_message(text, None)
        return None
    except Exception:
        _down_until = time.monotonic() + _DOWN_SECONDS
        logger.exception("Bale sendMessage failed (skipping it for %ss)", _DOWN_SECONDS)
        return None
    if not result.get("ok"):
        logger.error("Bale sendMessage rejected: %s", result)
        return None
    mid = result.get("result", {}).get("message_id")
    return str(mid) if mid is not None else None


def get_updates(ch: Channel, offset: int | None = None, timeout: int = 20) -> list[dict] | None:
    """Long-poll برای دریافت پیام‌های جدید (استفادهٔ دستور poll_bale_replies)."""
    params = {"timeout": timeout}
    if offset is not None:
        params["offset"] = offset
    url = f"{ch.base}/bot{ch.token}/getUpdates?{urllib.parse.urlencode(params)}"
    try:
        with urllib.request.urlopen(url, timeout=timeout + 10) as resp:
            result = json.loads(resp.read().decode("utf-8"))
    except Exception:
        logger.exception("Bale getUpdates request failed")
        return None
    if not result.get("ok"):
        logger.error("Bale getUpdates rejected: %s", result)
        return None
    return result.get("result", [])


def delete_webhook(ch: Channel) -> bool:
    """webhook فعال جلوی getUpdates را می‌گیرد؛ پس قبل از polling حذفش می‌کنیم."""
    try:
        with urllib.request.urlopen(f"{ch.base}/bot{ch.token}/deleteWebhook", timeout=10) as resp:
            return bool(json.loads(resp.read().decode("utf-8")).get("ok"))
    except Exception:
        logger.exception("Bale deleteWebhook failed")
        return False


def set_webhook(ch: Channel, url: str, secret_token: str | None = None) -> bool:
    payload = {"url": url}
    if secret_token:
        payload["secret_token"] = secret_token
    try:
        return bool(_post(ch, "setWebhook", payload).get("ok"))
    except Exception:
        logger.exception("Bale setWebhook failed")
        return False
