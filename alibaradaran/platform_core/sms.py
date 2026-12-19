"""هستهٔ ارسال پیامک: نرمال‌سازی شماره، شمارش بخش‌های پیامک و اتصال به سرویس‌دهنده.

این ماژول عمداً هنگام import به Django وابسته نیست تا جداگانه قابل تست باشد؛
فقط `config_from_settings()` در لحظهٔ اجرا `django.conf.settings` را می‌خواند.

سرویس‌دهنده‌ها با متغیر محیطی SMS_PROVIDER انتخاب می‌شوند:
    ""            غیرفعال (ارسال رد می‌شود و به مدیر پیغام می‌دهد که تنظیم نشده)
    "console"     آزمایشی: فقط در لاگ می‌نویسد و پیامکی نمی‌رود
    "kavenegar"   کاوه‌نگار     (SMS_API_KEY، SMS_SENDER اختیاری)
    "smsir"       sms.ir        (SMS_API_KEY، SMS_SENDER = شمارهٔ خط، الزامی)
    "melipayamak" ملی‌پیامک      (SMS_USERNAME، SMS_PASSWORD، SMS_SENDER)
    "parsian"     پارسیان پیامک (وبسرویس پیشرفته JSON: SMS_USERNAME، SMS_PASSWORD، SMS_SENDER، SMS_API_URL)
    "parsian_url" پارسیان پیامک (سرویس URL / متد GET از «خدمات وب سرویس» پنل: همان چهار متغیر بالا)
"""
from __future__ import annotations

import json
import logging
import re
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

_DIGITS_FA = "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩"
_DIGITS_EN = "01234567890123456789"
_TRANSLATE = str.maketrans(_DIGITS_FA, _DIGITS_EN)
_PHONE_RE = re.compile(r"^09\d{9}$")
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u2028\u2029\u202a-\u202e]")

PROVIDER_LABELS = {
    "console": "آزمایشی (ارسال واقعی انجام نمی‌شود)",
    "kavenegar": "کاوه‌نگار",
    "smsir": "SMS.ir",
    "melipayamak": "ملی‌پیامک",
    "parsian": "پارسیان پیامک",
    "parsian_url": "پارسیان پیامک (سرویس URL)",
}


class SmsError(Exception):
    """خطای پیکربندی یا استفادهٔ نادرست؛ پیام آن فارسی و قابل نمایش به کاربر است."""


# --------------------------------------------------------------------------- متن و شماره
def normalize_phone(raw) -> str | None:
    """شمارهٔ موبایل ایران را به شکل 09XXXXXXXXX برمی‌گرداند؛ اگر معتبر نبود None.

    ارقام فارسی/عربی، +98 و 0098 پذیرفته می‌شوند. ایمیل یا هر مقداری که حرف
    داشته باشد رد می‌شود (تا از «user09123456789@x.com» شمارهٔ جعلی ساخته نشود).
    """
    text = str(raw or "").translate(_TRANSLATE).strip()
    if not text or re.search(r"[^\d\s+\-()]", text):
        return None
    digits = re.sub(r"\D", "", text)
    if digits.startswith("0098"):
        digits = "0" + digits[4:]
    elif digits.startswith("98") and len(digits) == 12:
        digits = "0" + digits[2:]
    elif digits.startswith("9") and len(digits) == 10:
        digits = "0" + digits
    return digits if _PHONE_RE.match(digits) else None


def clean_body(text) -> str:
    """متن پیامک را پاک‌سازی می‌کند: یکسان‌سازی خط جدید، حذف کاراکترهای کنترلی."""
    value = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    value = _CONTROL_RE.sub("", value)
    value = re.sub(r"[ \t]+\n", "\n", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    return value.strip()


def sms_length(text: str) -> int:
    """طول پیامک بر حسب واحد UTF-16 (ایموجی دو واحد حساب می‌شود)."""
    return len(text.encode("utf-16-le")) // 2


def is_unicode(text: str) -> bool:
    """متن فارسی/یونیکد پیامک را به قالب UCS-2 می‌برد (۷۰ کاراکتر در هر بخش)."""
    return any(ord(ch) > 126 or (ord(ch) < 32 and ch != "\n") for ch in text)


def count_segments(text: str) -> dict:
    """تعداد کاراکتر و بخش‌های پیامک.

    فارسی (یونیکد): ۷۰ کاراکتر برای پیامک تک‌بخشی و ۶۷ برای هر بخش در پیامک چندبخشی.
    لاتین: ۱۶۰ و ۱۵۳. عدد دقیق را اپراتور تعیین می‌کند؛ این مقدار تقریبی و برای
    برآورد هزینه است.
    """
    length = sms_length(text)
    unicode_ = is_unicode(text)
    single, multi = (70, 67) if unicode_ else (160, 153)
    if length == 0:
        parts = 0
    elif length <= single:
        parts = 1
    else:
        parts = -(-length // multi)
    return {"length": length, "parts": parts, "unicode": unicode_, "per_part": single if parts <= 1 else multi}


# --------------------------------------------------------------------------- نتیجه‌ها
@dataclass
class ChunkResult:
    ok: bool
    error: str = ""
    fatal: bool = False  # خطای شبکه: ادامهٔ ارسال بی‌فایده است
    ids: dict = field(default_factory=dict)  # {phone: شناسهٔ پیام نزد سرویس‌دهنده}


@dataclass
class RecipientResult:
    ok: bool
    error: str = ""
    message_id: str = ""


class NetworkError(Exception):
    pass


def _retry_network(func):
    """یک بار دیگر تلاش می‌کند اگر اتصال لحظه‌ای قطع شد (DNS/timeout)؛ خطای HTTP را تکرار نمی‌کند."""
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except NetworkError:
            return func(*args, **kwargs)
    wrapper.__name__ = func.__name__
    wrapper.__doc__ = func.__doc__
    return wrapper


@_retry_network
def _post(url: str, data: bytes, headers: dict, timeout: float) -> tuple[int, str]:
    """یک POST ساده. خطای HTTP به شکل (کد، بدنه) برمی‌گردد و خطای شبکه NetworkError می‌دهد.

    عمداً متن خطای اصلی (که ممکن است شامل آدرس و کلید API باشد) بالا نمی‌رود.
    """
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")  # noqa: S310 - آدرس‌ها ثابت و https هستند
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310  # nosec B310
            return response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read().decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            body = ""
        return exc.code, body
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise NetworkError(type(exc).__name__) from None


@_retry_network
def _get(url: str, params: dict, timeout: float) -> tuple[int, str]:
    """یک GET ساده؛ پارامترها URL-encode می‌شوند (مثلاً + در شمارهٔ خط به %2B تبدیل می‌شود).

    مانند _post، متن خطای اصلی (که شامل رمز داخل آدرس است) بالا نمی‌رود.
    """
    full = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    request = urllib.request.Request(full, headers={"Accept": "*/*"}, method="GET")  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310  # nosec B310
            return response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read().decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            body = ""
        return exc.code, body
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise NetworkError(type(exc).__name__) from None


def _json(body: str) -> dict:
    try:
        data = json.loads(body)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


# --------------------------------------------------------------------------- سرویس‌دهنده‌ها
@dataclass
class SmsConfig:
    provider: str = ""
    api_key: str = ""
    sender: str = ""
    username: str = ""
    password: str = ""
    api_url: str = ""
    user_key: str = ""  # خالی = خودکار (uname برای getData.php، وگرنه user)
    timeout: float = 10.0
    ok_pattern: str = ""  # فقط parsian_url: عبارت منظم که پاسخ موفق باید با آن بخورد (خالی = هر پاسخ HTTP 200 غیرخالی)


class BaseBackend:
    name = "base"
    chunk_size = 100

    def __init__(self, config: SmsConfig):
        self.config = config

    def send_chunk(self, phones: list[str], text: str) -> ChunkResult:  # pragma: no cover - interface
        raise NotImplementedError


class ConsoleBackend(BaseBackend):
    """آزمایشی: چیزی ارسال نمی‌کند، فقط لاگ می‌گیرد."""

    name = "console"
    chunk_size = 1000

    def send_chunk(self, phones, text):
        logger.info("SMS(console) -> %d recipient(s), %d chars", len(phones), len(text))
        return ChunkResult(ok=True, ids={p: f"console-{i}" for i, p in enumerate(phones, 1)})


class KavenegarBackend(BaseBackend):
    """https://api.kavenegar.com/v1/{API_KEY}/sms/send.json"""

    name = "kavenegar"
    chunk_size = 100

    def send_chunk(self, phones, text):
        params = {"receptor": ",".join(phones), "message": text}
        if self.config.sender:
            params["sender"] = self.config.sender
        url = f"https://api.kavenegar.com/v1/{urllib.parse.quote(self.config.api_key, safe='')}/sms/send.json"
        try:
            status, body = _post(
                url, urllib.parse.urlencode(params).encode("utf-8"),
                {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
                self.config.timeout,
            )
        except NetworkError as exc:
            return ChunkResult(False, f"ارتباط با کاوه‌نگار برقرار نشد ({exc})", fatal=True)
        data = _json(body)
        ret = data.get("return") or {}
        if ret.get("status") != 200:
            return ChunkResult(False, f"کاوه‌نگار: {ret.get('message') or f'خطا (HTTP {status})'}"[:280])
        ids = {}
        entries = data.get("entries") or []
        if isinstance(entries, dict):
            entries = [entries]
        for entry in entries:
            phone = normalize_phone(entry.get("receptor"))
            if phone and entry.get("messageid") is not None:
                ids[phone] = str(entry["messageid"])
        return ChunkResult(True, ids=ids)


class SmsIrBackend(BaseBackend):
    """https://api.sms.ir/v1/send/bulk (هدر X-API-KEY)"""

    name = "smsir"
    chunk_size = 100

    def send_chunk(self, phones, text):
        try:
            line = int(re.sub(r"\D", "", self.config.sender))
        except ValueError:
            return ChunkResult(False, "شمارهٔ خط ارسال (SMS_SENDER) برای sms.ir باید عدد باشد.", fatal=True)
        payload = {"lineNumber": line, "messageText": text, "mobiles": phones, "sendDateTime": None}
        try:
            status, body = _post(
                "https://api.sms.ir/v1/send/bulk", json.dumps(payload).encode("utf-8"),
                {"Content-Type": "application/json", "Accept": "application/json", "X-API-KEY": self.config.api_key},
                self.config.timeout,
            )
        except NetworkError as exc:
            return ChunkResult(False, f"ارتباط با sms.ir برقرار نشد ({exc})", fatal=True)
        data = _json(body)
        if data.get("status") != 1:
            return ChunkResult(False, f"sms.ir: {data.get('message') or f'خطا (HTTP {status})'}"[:280])
        ids = {}
        message_ids = ((data.get("data") or {}).get("messageIds")) or []
        if isinstance(message_ids, list) and len(message_ids) == len(phones):
            ids = {phone: str(mid) for phone, mid in zip(phones, message_ids)}
        return ChunkResult(True, ids=ids)


class MelipayamakBackend(BaseBackend):
    """https://rest.payamak-panel.com/api/SendSMS/SendSMS"""

    name = "melipayamak"
    chunk_size = 100

    def send_chunk(self, phones, text):
        params = {
            "username": self.config.username, "password": self.config.password,
            "to": ",".join(phones), "from": self.config.sender, "text": text, "isFlash": "false",
        }
        try:
            status, body = _post(
                "https://rest.payamak-panel.com/api/SendSMS/SendSMS", urllib.parse.urlencode(params).encode("utf-8"),
                {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
                self.config.timeout,
            )
        except NetworkError as exc:
            return ChunkResult(False, f"ارتباط با ملی‌پیامک برقرار نشد ({exc})", fatal=True)
        data = _json(body)
        if data.get("RetStatus") != 1:
            return ChunkResult(False, f"ملی‌پیامک: {data.get('StrRetStatus') or f'خطا (HTTP {status})'}"[:280])
        value = str(data.get("Value") or "")
        return ChunkResult(True, ids={phone: value for phone in phones} if value else {})


PARSIAN_ERRORS = {
    # وبسرویس پیشرفته (راهنمای wbs4Help)
    -1: "نام کاربری یا رمز وبسرویس پارسیان پیامک درست نیست (کاربر شناسایی نشد).",
    -2: "تعداد شماره‌ها در یک درخواست از ۶۰ بیشتر است.",
    -3: "خطای ارسال از سمت پارسیان پیامک.",
    -4: "تعداد پارامترهای ارسالی یکسان نیست.",
    -5: "شمارهٔ ارسال (SMS_SENDER) متعلق به این حساب نیست.",
    # آدرس restful/getData.php (فایل help.txt پنل). کد ۱۰۹ عمداً نیست: متن خطا از خود پنل می‌آید.
    -100: "ساختار JSON درخواست برای پنل قابل تشخیص نیست.",
    -101: "نام کاربری در درخواست پیدا نشد (نام فیلد کاربر را بررسی کنید: SMS_PARSIAN_USER_KEY).",
    -102: "رمز عبور در درخواست پیدا نشد.",
    -103: "شمارهٔ ارسال در درخواست پیدا نشد (نام فیلد fromNum با پنل نمی‌خواند؟).",
    -104: "متن پیامک در درخواست پیدا نشد (نام فیلد messageContent با پنل نمی‌خواند؟).",
    -105: "گیرندگان در درخواست پیدا نشد (نام فیلد toNum با پنل نمی‌خواند؟).",
    -106: "نام کاربری یا رمز عبور پارسیان پیامک درست نیست.",
    -107: "حساب کاربری پارسیان پیامک غیرفعال است.",
    -108: "شمارهٔ ارسال (SMS_SENDER) متعلق به این حساب نیست.",
    -110: "خطای عملیاتی در پارسیان پیامک.",
}
# خطاهایی که برای همهٔ دسته‌ها یکسان‌اند و ادامهٔ ارسال بی‌فایده است (شناسایی کاربر/رمز/حساب/شمارهٔ ارسال/ساختار درخواست)
PARSIAN_FATAL = {-1, -5, -100, -101, -102, -103, -104, -106, -107, -108}


class ParsianBackend(BaseBackend):
    """پارسیان پیامک، متد SendSMS (یک متن به چند گیرنده) از «وبسرویس پیشرفته».

    درخواست JSON با کلیدهای user / pass / fromNum / toNum / messageContent به
    SMS_API_URL فرستاده می‌شود. ErrCode=0 یعنی موفق و result یک شناسه به ازای
    هر شماره (به ترتیب toNum) است. سقف مستندات: ۶۰ شماره در هر درخواست.
    """

    name = "parsian"
    chunk_size = 60

    def send_chunk(self, phones, text):
        cfg = self.config
        # آدرس restful/getData.php نام کاربری را uname می‌خواهد و وبسرویس پیشرفته user؛ با SMS_PARSIAN_USER_KEY قابل تغییر است.
        user_key = cfg.user_key or ("uname" if "getdata.php" in cfg.api_url.lower() else "user")
        payload = {
            user_key: cfg.username, "pass": cfg.password,
            "fromNum": cfg.sender, "toNum": phones, "messageContent": text,
        }
        try:
            status, body = _post(
                cfg.api_url, json.dumps(payload).encode("utf-8"),
                {"Content-Type": "application/json", "Accept": "application/json"}, cfg.timeout,
            )
        except NetworkError as exc:
            return ChunkResult(False, f"ارتباط با پارسیان پیامک برقرار نشد ({exc})", fatal=True)
        # پنل گاهی ErrCode و گاهی errCode برمی‌گرداند؛ کلیدها را بدون حساسیت به بزرگی و کوچکی می‌خوانیم.
        data = {str(k).lower(): v for k, v in _json(body).items()}
        if "errcode" not in data:
            return ChunkResult(False, f"پاسخ نامعتبر از پارسیان پیامک (HTTP {status}).")
        try:
            code = int(str(data.get("errcode")).strip())
        except ValueError:
            return ChunkResult(False, "پاسخ نامعتبر از پارسیان پیامک (ErrCode).")
        if code != 0:
            detail = PARSIAN_ERRORS.get(code) or (data.get("result") if isinstance(data.get("result"), str) else "") or f"خطا (کد {code})"
            # خطای شناسایی کاربر یا شمارهٔ ارسال برای همهٔ دسته‌ها یکسان است؛ ادامه بی‌فایده است.
            return ChunkResult(False, f"پارسیان پیامک: {detail}"[:280], fatal=code in PARSIAN_FATAL)
        result = data.get("result")
        ids = {}
        if isinstance(result, list) and len(result) == len(phones):
            ids = {phone: str(mid) for phone, mid in zip(phones, result)}
        return ChunkResult(True, ids=ids)


class ParsianUrlBackend(BaseBackend):
    """پارسیان پیامک، «سرویس URL» (درخواست GET) از بخش «خدمات وب سرویس» پنل.

    SMS_API_URL همان لینکی است که پنل نشان می‌دهد (بدون پارامترها). نوع پارامترها از روی آدرس تشخیص داده می‌شود:
      * آدرسی که send_url.php دارد:  from / to=98912... / msg / uname / pass
      * سامانهٔ URL (…/urlservice/send/ یا /newsend/):  from / to=0912... / message / username / password
    هر درخواست یک گیرنده دارد (در مستندات فقط یک شماره آمده)، پس chunk_size=1 است.
    پاسخ موفق پنل (var_dump پی‌اچ‌پی) state="done" و unique_ids دارد؛ غیر از آن ناموفق حساب می‌شود.
    اگر SMS_URL_OK_PATTERN تنظیم شود، به‌جای آن همان عبارت منظم روی پاسخ سنجیده می‌شود.
    """

    name = "parsian_url"
    chunk_size = 1

    def send_chunk(self, phones, text):
        cfg = self.config
        legacy = "send_url.php" in cfg.api_url.lower()
        phone = phones[0]
        if legacy:
            params = {"from": cfg.sender, "to": "98" + phone[1:], "msg": text, "uname": cfg.username, "pass": cfg.password}
        else:
            params = {"username": cfg.username, "password": cfg.password, "from": cfg.sender, "to": phone, "message": text}
        try:
            status, body = _get(cfg.api_url, params, cfg.timeout)
        except NetworkError as exc:
            return ChunkResult(False, f"ارتباط با پارسیان پیامک برقرار نشد ({exc})", fatal=True)
        snippet = re.sub(r"<[^>]*>", " ", body or "")
        snippet = re.sub(r"\s+", " ", snippet).strip()[:120]
        if status != 200 or not snippet:
            return ChunkResult(False, f"پارسیان پیامک: پاسخ ناموفق (HTTP {status}) {snippet}".strip()[:280])
        if cfg.ok_pattern:
            try:
                matched = re.search(cfg.ok_pattern, snippet) is not None
            except re.error:
                return ChunkResult(False, "SMS_URL_OK_PATTERN عبارت منظم معتبری نیست.", fatal=True)
            if not matched:
                return ChunkResult(False, f"پارسیان پیامک: {snippet}"[:280])
            return ChunkResult(True, ids={phone: snippet[:40]})
        # پاسخ پنل معمولاً خروجی var_dump پی‌اچ‌پی است (state="done")؛ JSON یا متن ساده هم پذیرفته می‌شود.
        def field(name):
            m = re.search(r'\["%s"\]=>\s*string\(\d+\)\s*"([^"]*)"' % name, body)
            if m:
                return m.group(1)
            data = {str(k).lower(): v for k, v in _json(body).items()}
            value = data.get(name.lower())
            return "" if value is None or isinstance(value, (dict, list)) else str(value)

        state = field("state").strip().lower()
        message = field("message").strip()
        errnum = field("errnum").strip()
        lowered = snippet.lower()
        done = state in ("done", "ok", "success", "sent") or (
            not state and ("added to queue" in lowered or lowered.startswith(("done", "success")))
        )
        if not done:
            detail = message or snippet
            return ChunkResult(False, f"پارسیان پیامک: {detail}{' (' + errnum + ')' if errnum else ''}"[:280])
        ids = re.search(r'\["unique_ids"\]=>\s*array\(\d+\)\s*\{\s*\[\d+\]=>\s*string\(\d+\)\s*"([^"]*)"', body)
        if ids:
            message_id = ids.group(1)
        else:
            unique = _json(body).get("unique_ids")
            message_id = str(unique[0]) if isinstance(unique, list) and unique else message[:40]
        return ChunkResult(True, ids={phone: message_id})


BACKENDS = {
    "console": ConsoleBackend,
    "kavenegar": KavenegarBackend,
    "smsir": SmsIrBackend,
    "melipayamak": MelipayamakBackend,
    "parsian": ParsianBackend,
    "parsian_url": ParsianUrlBackend,
}


def config_from_settings() -> SmsConfig:
    from django.conf import settings

    return SmsConfig(
        provider=str(getattr(settings, "SMS_PROVIDER", "") or "").strip().lower(),
        api_key=str(getattr(settings, "SMS_API_KEY", "") or "").strip(),
        sender=str(getattr(settings, "SMS_SENDER", "") or "").strip(),
        username=str(getattr(settings, "SMS_USERNAME", "") or "").strip(),
        password=str(getattr(settings, "SMS_PASSWORD", "") or ""),
        api_url=str(getattr(settings, "SMS_API_URL", "") or "").strip(),
        user_key=str(getattr(settings, "SMS_PARSIAN_USER_KEY", "") or "").strip(),
        timeout=float(getattr(settings, "SMS_TIMEOUT_SECONDS", 10) or 10),
        ok_pattern=str(getattr(settings, "SMS_URL_OK_PATTERN", "") or "").strip(),
    )


def get_backend(config: SmsConfig | None = None) -> BaseBackend:
    """سرویس‌دهندهٔ فعال را می‌سازد یا SmsError (با پیام فارسی) می‌دهد."""
    config = config or config_from_settings()
    if not config.provider:
        raise SmsError("سرویس پیامک هنوز تنظیم نشده است. مدیر فنی باید SMS_PROVIDER و کلید سرویس‌دهنده را در تنظیمات سرور وارد کند.")
    backend_cls = BACKENDS.get(config.provider)
    if backend_cls is None:
        raise SmsError(f"سرویس‌دهندهٔ پیامک «{config.provider}» پشتیبانی نمی‌شود.")
    if config.provider in ("kavenegar", "smsir") and not config.api_key:
        raise SmsError("کلید API سرویس پیامک (SMS_API_KEY) تنظیم نشده است.")
    if config.provider == "smsir" and not config.sender:
        raise SmsError("شمارهٔ خط ارسال (SMS_SENDER) برای sms.ir تنظیم نشده است.")
    if config.provider == "melipayamak" and not (config.username and config.password and config.sender):
        raise SmsError("نام کاربری، رمز و شمارهٔ ارسال ملی‌پیامک (SMS_USERNAME / SMS_PASSWORD / SMS_SENDER) تنظیم نشده است.")
    if config.provider == "parsian":
        if not (config.username and config.password and config.sender):
            raise SmsError("نام کاربری، رمز وبسرویس و شمارهٔ ارسال پارسیان پیامک (SMS_USERNAME / SMS_PASSWORD / SMS_SENDER) تنظیم نشده است.")
        if not config.api_url.lower().startswith(("http://", "https://")):
            raise SmsError("آدرس وبسرویس ارسال پارسیان پیامک (SMS_API_URL) تنظیم نشده است.")
    if config.provider == "parsian_url":
        if not (config.username and config.password and config.sender):
            raise SmsError("نام کاربری، رمز و شمارهٔ ارسال پارسیان پیامک (SMS_USERNAME / SMS_PASSWORD / SMS_SENDER) تنظیم نشده است.")
        if not config.api_url.lower().startswith(("http://", "https://")):
            raise SmsError("آدرس سرویس URL پارسیان پیامک (SMS_API_URL) تنظیم نشده است.")
    return backend_cls(config)


def provider_status(config: SmsConfig | None = None) -> dict:
    """وضعیت برای نمایش در صفحه: {ready, simulated, name, label, error}."""
    try:
        backend = get_backend(config)
    except SmsError as exc:
        return {"ready": False, "simulated": False, "name": "", "label": "", "error": str(exc)}
    return {
        "ready": True, "simulated": backend.name == "console", "name": backend.name,
        "label": PROVIDER_LABELS.get(backend.name, backend.name), "error": "",
    }


MAX_PARALLEL_CHUNKS = 8


def _safe_send_chunk(backend: BaseBackend, chunk: list[str], text: str) -> ChunkResult:
    try:
        return backend.send_chunk(chunk, text)
    except Exception as exc:  # noqa: BLE001 - هیچ خطای پیش‌بینی‌نشده‌ای نباید کل ارسال را بشکند
        logger.exception("SMS backend %s crashed", backend.name)
        return ChunkResult(False, f"خطای داخلی در ارسال ({type(exc).__name__})", fatal=True)


def send_bulk(backend: BaseBackend, phones: list[str], text: str) -> dict[str, RecipientResult]:
    """متن را برای شماره‌ها (بدون تکرار) دسته‌دسته می‌فرستد؛ نتیجه به ازای هر شماره.

    دسته‌ها هم‌زمان (حداکثر ۸ تا) فرستاده می‌شوند تا سرویس‌هایی که هر درخواستشان فقط یک شماره
    می‌پذیرد (مثل parsian_url) برای فهرست‌های بزرگ از زمان درخواست وب بیشتر نشوند.
    خطای API یک دسته فقط همان دسته را ناموفق می‌کند. خطای شبکه / خطای شناسایی (fatal)
    دسته‌هایی را که هنوز شروع نشده‌اند ناموفق می‌کند.
    """
    unique = list(dict.fromkeys(phones))
    results: dict[str, RecipientResult] = {}
    size = max(1, backend.chunk_size)
    chunks = [unique[start:start + size] for start in range(0, len(unique), size)]
    if not chunks:
        return results

    def apply(chunk, outcome):
        if outcome.ok:
            results.update({p: RecipientResult(True, message_id=outcome.ids.get(p, "")) for p in chunk})
        else:
            results.update({p: RecipientResult(False, outcome.error) for p in chunk})

    workers = 1 if len(chunks) == 1 else min(MAX_PARALLEL_CHUNKS, len(chunks))
    if workers == 1:
        aborted = ""
        for chunk in chunks:
            if aborted:
                results.update({p: RecipientResult(False, aborted) for p in chunk})
                continue
            outcome = _safe_send_chunk(backend, chunk, text)
            apply(chunk, outcome)
            if not outcome.ok and outcome.fatal:
                aborted = outcome.error
        return results

    aborted_flag = {"error": ""}

    def run(chunk):
        if aborted_flag["error"]:
            return ChunkResult(False, aborted_flag["error"])
        outcome = _safe_send_chunk(backend, chunk, text)
        if not outcome.ok and outcome.fatal:
            aborted_flag["error"] = outcome.error
        return outcome

    with ThreadPoolExecutor(max_workers=workers) as pool:
        outcomes = list(pool.map(run, chunks))
    for chunk, outcome in zip(chunks, outcomes):
        apply(chunk, outcome)
    return results
