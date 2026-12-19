"""سمینارها: افزودن/ویرایش سمینار توسط مدیر فنی یا مشاور دارای دسترسی."""
from __future__ import annotations

from django.views.decorators.csrf import csrf_exempt
import datetime as _dt
import io
import json
import logging
import re
import uuid
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import FileResponse, Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from platform_core.audit import audit, client_ip, security_event
from platform_core.models import Seminar, SeminarAttempt, SeminarRegistration, Test, User, UserProfile
from platform_core.permissions import seminar_access_for
from platform_core.sms import provider_status as sms_provider_status

from . import seminar_sms
from . import seminar_test as seminar_test_mod

from . import profile as profile_tools
from .profile import GRADE_CHOICES
from .templatetags.jalali_tags import gregorian_to_jalali, parse_jalali_date

logger = logging.getLogger(__name__)
POSTER_MAX_BYTES = 5 * 1024 * 1024
FIELD_TYPES = {
    "short_text": "متن کوتاه", "long_text": "متن بلند", "phone": "شماره تلفن",
    "number": "عدد", "select": "فهرست انتخابی",
    "radio": "چندگزینه‌ای (انتخاب یک گزینه)", "checkbox": "چندگزینه‌ای (انتخاب چند گزینه)",
    "product": "انتخاب با عکس (جزوه، کتاب، محصول)",
}
PRODUCT_MAX_ITEMS = 12
MAX_FORM_FIELDS = 200  # حداکثر تعداد فیلد/سؤال در یک فرم
CHOICE_TYPES = ("select", "radio", "checkbox")  # انواعی که فهرست گزینهٔ متنی دارند
MULTI_MIN_OPTIONS = 2  # سؤال چندگزینه‌ای حداقل دو گزینه لازم دارد
_IMG_NAME_RE = re.compile(r"[0-9a-f]{32}\.jpg")
NO_LIMIT = 100000  # «ظرفیت» خالی یعنی نامحدود
DEFAULT_FIELDS = [
    {"label": "نام و نام خانوادگی", "type": "short_text", "required": False, "help": "", "options": []},
    {"label": "پایه تحصیلی", "type": "select", "required": False, "help": "", "options": list(GRADE_CHOICES)},
]
_DIGITS = "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩"


def _ascii(raw: str) -> str:
    return (raw or "").translate(str.maketrans(_DIGITS, "01234567890123456789"))


def _require_access(request: HttpRequest):
    if not seminar_access_for(request.user):
        security_event(request, "ROLE_ACCESS_DENIED")
        raise PermissionDenied("Access denied")


def _is_admin(user) -> bool:
    return user.role == User.Role.TECH_ADMIN


def _scoped(request: HttpRequest):
    qs = Seminar.objects.select_related("created_by")
    return qs if _is_admin(request.user) else qs.filter(created_by=request.user)


def _poster_dir() -> Path:
    path = Path(settings.MEDIA_ROOT) / "seminars"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _card_dir() -> Path:
    path = Path(settings.MEDIA_ROOT) / "seminars" / "cards"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _product_dir() -> Path:
    path = Path(settings.MEDIA_ROOT) / "seminars" / "products"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _delete_product_image(name: str):
    if name and _IMG_NAME_RE.fullmatch(name):
        path = _product_dir() / name
        try:
            path.unlink()
        except OSError:
            pass


def _product_images(fields) -> set:
    return {it.get("image") for f in (fields or []) if f.get("type") == "product" for it in f.get("items", []) if it.get("image")}


def _save_poster(upload, target: Path | None = None, what: str = "پوستر") -> str:
    from PIL import Image, ImageOps, UnidentifiedImageError

    if upload.size > POSTER_MAX_BYTES:
        raise ValueError(f"حجم {what} نباید بیشتر از ۵ مگابایت باشد.")
    try:
        upload.seek(0)
        probe = Image.open(upload)
        if (probe.format or "").upper() not in {"JPEG", "PNG"}:
            raise ValueError("فقط فرمت JPG یا PNG مجاز است.")
        if probe.width * probe.height > 40_000_000:
            raise ValueError("ابعاد عکس بیش از حد بزرگ است.")
        probe.verify()
        upload.seek(0)
        image = Image.open(upload)
        image.load()
    except ValueError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError):
        raise ValueError("این فایل یک عکس سالم نیست.")
    image = ImageOps.exif_transpose(image).convert("RGB")
    image.thumbnail((1200, 1200))
    name = f"{uuid.uuid4().hex}.jpg"
    buf = io.BytesIO()
    image.save(buf, "JPEG", quality=85, optimize=True)
    target_path = (target or _poster_dir()) / name
    target_path.write_bytes(buf.getvalue())
    return name


def _conf_dir() -> Path:
    from conference.views import media_dir
    return media_dir()


def _delete_poster(name: str, kind: str = "seminar"):
    if name:
        try:
            ((_conf_dir() if kind == "conference" else _poster_dir()) / Path(name).name).unlink()
        except OSError:
            pass


def _receipt_dir() -> Path:
    path = Path(settings.MEDIA_ROOT) / "seminars" / "receipts"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _delete_receipt(name: str):
    if name:
        try:
            (_receipt_dir() / Path(name).name).unlink()
        except OSError:
            pass


def _delete_card(name: str):
    if name:
        try:
            (_card_dir() / Path(name).name).unlink()
        except OSError:
            pass


def _clean_fields(raw: str):
    try:
        data = json.loads(raw or "[]")
    except ValueError:
        return None
    if not isinstance(data, list) or len(data) > MAX_FORM_FIELDS:
        return None
    out = []
    for f in data:
        if not isinstance(f, dict):
            return None
        label = re.sub(r"\s+", " ", str(f.get("label", ""))).strip()[:80]
        ftype = f.get("type")
        if ftype not in FIELD_TYPES:
            return None
        if not label:
            continue  # فیلدِ بدون عنوان نادیده گرفته می‌شود (هیچ فیلدی اجباری نیست)
        opts, items = [], []
        if ftype == "product":
            for it in (f.get("items") or [])[:PRODUCT_MAX_ITEMS]:
                if not isinstance(it, dict):
                    return None
                name = re.sub(r"\s+", " ", str(it.get("name", ""))).strip()[:80]
                if not name:
                    return None
                uid = re.sub(r"[^A-Za-z0-9_-]", "", str(it.get("uid", "")))[:32]
                image = str(it.get("image", ""))
                items.append({"uid": uid, "name": name, "image": image if _IMG_NAME_RE.fullmatch(image) else ""})
            if not items or len({i["name"] for i in items}) != len(items):
                return None
            opts = [i["name"] for i in items]
        if ftype in CHOICE_TYPES:
            opts = [re.sub(r"\s+", " ", str(o)).strip()[:60] for o in (f.get("options") or [])][:30]
            opts = [o for o in opts if o]
            if not opts or len(set(opts)) != len(opts):
                return None
            if ftype != "select" and len(opts) < MULTI_MIN_OPTIONS:
                return None
        entry = {"label": label, "type": ftype, "required": bool(f.get("required")),
                 "help": str(f.get("help", "")).strip()[:200], "options": opts, "items": items}
        fu = _clean_followup(f.get("followup"), opts) if ftype in CHOICE_TYPES else None
        if fu:
            entry["followup"] = fu
        out.append(entry)
    return out


FOLLOWUP_DEFAULT_PROMPT = "لطفاً دلیل خود را بنویسید"
FOLLOWUP_MAX_CHARS = 500


def _clean_followup(raw, options: list[str]):
    """تنظیم «کادر توضیح/دلیل» یک سؤال چندگزینه‌ای: اگر کاربر یکی از ``triggers`` را انتخاب کند
    کادر متن باز می‌شود. اگر خاموش باشد یا هیچ گزینه‌ای برای باز شدن انتخاب نشده باشد، None برمی‌گردد."""
    if not isinstance(raw, dict) or not raw.get("enabled"):
        return None
    triggers = raw.get("triggers") or []
    if not isinstance(triggers, list):
        return None
    triggers = [o for o in options if o in {str(t).strip() for t in triggers}]  # ترتیب گزینه‌ها حفظ می‌شود
    if not triggers:
        return None
    prompt = re.sub(r"\s+", " ", str(raw.get("prompt", ""))).strip()[:120] or FOLLOWUP_DEFAULT_PROMPT
    return {"enabled": True, "triggers": triggers, "prompt": prompt, "required": raw.get("required", True) is not False}


def _answer_text(a) -> str:
    """متن پاسخ برای جدول، خروجی و نتیجه: مقدار انتخابی + (در صورت وجود) دلیل نوشته‌شده."""
    value = str((a or {}).get("value", "") or "")
    detail = str((a or {}).get("detail", "") or "").strip()
    return f"{value} — {detail}" if value and detail else value


def _jalali_str(d) -> str:
    return "" if not d else "%04d/%02d/%02d" % gregorian_to_jalali(d.year, d.month, d.day)


def _time(raw: str):
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", _ascii(raw).strip())
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    return _dt.time(h, mi) if h < 24 and mi < 60 else None


def _parse(request: HttpRequest, instance: Seminar | None):
    """Returns (values, errors, poster_upload)."""
    p = request.POST
    errors: dict[str, str] = {}

    def on(key: str) -> bool:
        # بخش‌های اختیاری با کلید «نمایش/فعال‌سازی» روشن می‌شوند؛ بدون نشانهٔ toggles رفتار قدیمی حفظ می‌شود
        return p.get("toggles") != "1" or p.get(f"use_{key}") == "on"

    v = {
        "title": profile_tools.clean_text(p.get("title", "")),
        "description": (p.get("description") or "").strip(),
        "speaker": profile_tools.clean_text(p.get("speaker", "")) if on("speaker") else "",
        "location": profile_tools.clean_text(p.get("location", "")) if on("place") else "",
        "mode": p.get("mode") if on("place") and p.get("mode") in Seminar.Mode.values else "in_person",
    }
    if len(v["description"]) > 1000:
        errors["description"] = "توضیحات حداکثر ۱۰۰۰ نویسه باشد."
    grades = []
    for g in p.getlist("grades") if on("grades") else []:
        g = re.sub(r"[\s,،]+", " ", str(g)).strip()[:40]  # پایهٔ دستی هم مجاز است (بدون ویرگول)
        if g and g not in grades:
            grades.append(g)
    v["grades"] = ",".join(grades[:20])
    # فیلدهای انتخاب‌شده به‌عنوان «اجباری» باید پر شوند؛ بقیه فقط اگر مقداری دارند باید قالبشان درست باشد
    raw_date = (p.get("event_date") or "").strip() if on("date") else ""
    v["event_date"] = parse_jalali_date(raw_date) if raw_date else None
    if raw_date and not v["event_date"]:
        errors["event_date"] = "تاریخ را به‌صورت ۱۴۰۴/۰۸/۲۵ وارد کنید."
    raw_start, raw_end = ((p.get("start_time") or "").strip(), (p.get("end_time") or "").strip()) if on("time") else ("", "")
    v["start_time"], v["end_time"] = (_time(raw_start) if raw_start else None), (_time(raw_end) if raw_end else None)
    if (raw_start and not v["start_time"]) or (raw_end and not v["end_time"]):
        errors["time"] = "ساعت را مثل ۱۵:۰۰ وارد کنید."
    raw_cap = _ascii(p.get("capacity", "")).strip() if on("capacity") else ""
    v["capacity"] = NO_LIMIT
    if raw_cap:
        try:
            v["capacity"] = int(raw_cap)
            if not 1 <= v["capacity"] <= NO_LIMIT:
                raise ValueError
        except ValueError:
            v["capacity"] = NO_LIMIT
            errors["capacity"] = "ظرفیت را خالی بگذارید (نامحدود) یا عددی بین ۱ تا ۱۰۰۰۰۰ بنویسید."
    raw_deadline = (p.get("registration_deadline") or "").strip() if on("deadline") else ""
    v["registration_deadline"] = parse_jalali_date(raw_deadline) if raw_deadline else None
    if raw_deadline and not v["registration_deadline"]:
        errors["registration_deadline"] = "تاریخ را به‌صورت ۱۴۰۴/۰۸/۲۰ وارد کنید."
    fields = _clean_fields(p.get("form_fields_json", ""))
    if fields is None:
        errors["form_fields"] = "فرم معتبر نیست (فهرست انتخابی حداقل یک گزینه، سؤال چندگزینه‌ای حداقل دو گزینه، و نام گزینه‌ها یکتا باشد)."
        fields = []
    v["form_fields"] = fields
    v["status"] = Seminar.Status.PUBLISHED if p.get("action") == "publish" else Seminar.Status.DRAFT
    # آزمون اختیاری سمینار
    v["test"], v["test_enabled"] = None, False
    raw_test = (p.get("test") or "").strip()
    if raw_test:
        allowed = seminar_test_mod.selectable_tests(instance.test_id if instance else None)
        chosen = allowed.filter(pk=raw_test).first() if raw_test.isdigit() else None
        if chosen is None:
            errors["test"] = "آزمون انتخاب‌شده معتبر نیست."
        else:
            v["test"] = chosen
            v["test_enabled"] = p.get("test_enabled") == "on"
    v["test_required"] = bool(v["test"]) and p.get("test_required") == "on"
    v["receipt_required"] = p.get("receipt_required") == "on"
    # پیامک خودکار (اختیاری): فقط کاربری که «دسترسی پنل پیامک» دارد می‌تواند تغییرش بدهد
    if seminar_sms.can_edit(request.user):
        kind_raw = instance.kind if instance else (p.get("kind") or request.GET.get("kind") or "")
        v["sms_auto"], sms_errors = seminar_sms.parse_post(p, instance.sms_auto if instance else None, kind_raw)
        errors.update(sms_errors)
    # هزینه (اختیاری)
    v["is_paid"] = p.get("is_paid") == "on"
    v["fee_amount"], v["card_number"], v["card_holder"] = 0, "", ""
    card_upload = request.FILES.get("card_image")
    remove_card = p.get("remove_card_image") == "on"
    if v["is_paid"]:
        raw_fee = re.sub(r"[,٬،\s]", "", _ascii(p.get("fee_amount", "")))
        if raw_fee:
            if raw_fee.isdigit() and int(raw_fee) <= 100_000_000_000:
                v["fee_amount"] = int(raw_fee)
            else:
                errors["fee_amount"] = "مبلغ هزینه را به تومان و به‌صورت عدد وارد کنید."
        raw_card = re.sub(r"[\s-]", "", _ascii(p.get("card_number", "")))
        if raw_card and not (raw_card.isdigit() and len(raw_card) == 16):
            errors["card_number"] = "شماره کارت باید ۱۶ رقم باشد."
        else:
            v["card_number"] = raw_card
        v["card_holder"] = profile_tools.clean_text(p.get("card_holder", ""))[:120]
    return v, errors, (request.FILES.get("poster"), card_upload, remove_card or not v["is_paid"])


def _form_ctx(request, seminar, values, errors, kind="seminar"):
    s = seminar
    kind = seminar.kind if seminar else kind
    form = values or ({
        "title": s.title, "description": s.description, "speaker": s.speaker, "location": s.location,
        "mode": s.mode, "grades": s.grades, "capacity": s.capacity, "form_fields": s.form_fields,
        "event_date": s.event_date, "start_time": s.start_time, "end_time": s.end_time,
        "registration_deadline": s.registration_deadline, "status": s.status,
        "is_paid": s.is_paid, "fee_amount": s.fee_amount, "card_number": s.card_number,
        "card_holder": s.card_holder, "card_image": s.card_image,
        "test": s.test, "test_enabled": s.test_enabled, "sms_auto": s.sms_auto,
        "test_required": s.test_required, "receipt_required": s.receipt_required,
    } if s else {"mode": "in_person", "capacity": 50, "grades": "", "form_fields": [], "status": "draft", "receipt_required": False, "test_required": False})
    form = dict(form)
    if str(form.get("capacity") or "").isdigit() and int(form["capacity"]) >= NO_LIMIT:
        form["capacity"] = ""
    sms_cfg = seminar_sms.normalize_config(form.get("sms_auto"), kind)
    form["sms"] = {"enabled": sms_cfg["enabled"], "events": [
        {"key": key, "label": label, "error": errors.get(f"sms_{key}", ""), **sms_cfg["events"][key]}
        for key, label in seminar_sms.events_for(kind).items()],
        "extra_text": (request.POST.get("sms_extra_phones", "") if request.method == "POST"
                       else "\n".join(sms_cfg["extra_phones"])),
        "extra_error": errors.get("sms_extra_phones", "")}
    form["grade_set"] = set((form.get("grades") or "").split(","))
    if request.method == "POST" and request.POST.get("toggles") == "1":
        form["use_poster"] = request.POST.get("use_poster") == "on"
        for k in ("speaker", "grades", "date", "time", "place", "capacity", "deadline"):
            form[f"use_{k}"] = request.POST.get(f"use_{k}") == "on"
    else:
        form["use_poster"] = bool(s and s.poster)
        form["use_speaker"], form["use_grades"] = bool(form.get("speaker")), bool(form.get("grades"))
        form["use_date"], form["use_time"] = bool(form.get("event_date")), bool(form.get("start_time") or form.get("end_time"))
        form["use_place"] = bool(form.get("location")) or (bool(s) and form.get("mode") == "online")
        form["use_capacity"] = bool(s) and str(form.get("capacity") or "") not in ("", "0")
        form["use_deadline"] = bool(form.get("registration_deadline"))
    form["test_id"] = getattr(form.get("test"), "id", None)
    post = request.POST if request.method == "POST" else None
    form["fee_fa"] = post.get("fee_amount", "") if post else (str(form.get("fee_amount") or "") if form.get("is_paid") else "")
    form["card_number_fa"] = post.get("card_number", "") if post else (form.get("card_number") or "")
    form["event_date_fa"] = post.get("event_date", "") if post else _jalali_str(form.get("event_date"))
    form["deadline_fa"] = post.get("registration_deadline", "") if post else _jalali_str(form.get("registration_deadline"))
    form["start_fa"] = post.get("start_time", "") if post else (form["start_time"].strftime("%H:%M") if form.get("start_time") else "")
    form["end_fa"] = post.get("end_time", "") if post else (form["end_time"].strftime("%H:%M") if form.get("end_time") else "")
    return {"seminar": s, "form": form, "errors": errors, "grade_choices": GRADE_CHOICES,
            "extra_grades": [g for g in (form.get("grades") or "").split(",") if g and g not in GRADE_CHOICES],
            "max_fields": MAX_FORM_FIELDS, "field_types": FIELD_TYPES, "types_json": json.dumps(FIELD_TYPES, ensure_ascii=False),
            "tests": seminar_test_mod.selectable_tests(form["test_id"]), "active": "seminars",
            "can_sms": seminar_sms.can_edit(request.user), "sms_placeholders": seminar_sms.placeholders_for(kind),
            "sms_max_len": seminar_sms.max_len(), "sms_provider": sms_provider_status(),
            "added_seminars": _scoped(request)}


@login_required
def seminars_list(request: HttpRequest):
    _require_access(request)
    ctx = {"seminars": _scoped(request).annotate(reg_count=Count("registrations", distinct=True), conf_count=Count("conference_registrations", filter=~Q(conference_registrations__status="rejected"), distinct=True)), "active": "seminars", "is_admin": _is_admin(request.user)}
    return render(request, "webui/seminars.html", ctx)


@login_required
def seminar_edit(request: HttpRequest, seminar_id: int | None = None):
    _require_access(request)
    seminar = get_object_or_404(_scoped(request), pk=seminar_id) if seminar_id else None
    raw_kind = (request.POST.get("kind") or request.GET.get("kind") or "").strip()
    kind = seminar.kind if seminar else (raw_kind if raw_kind in Seminar.Kind.values else Seminar.Kind.SEMINAR)
    is_conf = kind == Seminar.Kind.CONFERENCE
    values, errors = None, {}
    if request.method == "POST":
        values, errors, (upload, card_upload, drop_card) = _parse(request, seminar)
        if is_conf:  # فرم ثبت‌نام همایش ثابت است؛ آزمونِ فرم سمینار برای همایش کاربرد ندارد (پیامک مثل سمینار کار می‌کند)
            values.update({"test": None, "test_enabled": False, "test_required": False,
                           "receipt_required": bool(values.get("is_paid"))})  # فیش واریزی همایش پولی همیشه الزامی است
            for f in values["form_fields"]:  # فیلد اضافهٔ همایش: بدون عکس‌دار و بدون کادر دلیل
                f.pop("followup", None)
            if any(f["type"] == "product" for f in values["form_fields"]):
                errors["form_fields"] = "نوع «انتخاب با عکس» برای همایش پشتیبانی نمی‌شود."
            conf_address = profile_tools.clean_text(request.POST.get("conf_address", ""))[:300]
            conf_extra = profile_tools.clean_text(request.POST.get("conf_extra", ""))[:300]
            card_upload = None
        poster_off = request.POST.get("toggles") == "1" and request.POST.get("use_poster") != "on"
        if poster_off:
            upload = None
        new_poster = new_card = ""
        if upload:
            try:
                new_poster = _save_poster(upload, _conf_dir() if is_conf else None)
            except ValueError as exc:
                errors["poster"] = str(exc)
        if card_upload and values["is_paid"]:
            try:
                new_card = _save_poster(card_upload, _card_dir(), "عکس کارت")
            except ValueError as exc:
                errors["card_image"] = str(exc)
        new_products: list[str] = []
        if not errors:
            old_images = _product_images(seminar.form_fields) if seminar else set()
            for f in values["form_fields"]:
                if f["type"] != "product":
                    continue
                for it in f["items"]:
                    up = request.FILES.get(f"pimg_{it['uid']}") if it["uid"] else None
                    if up:
                        try:
                            it["image"] = _save_poster(up, _product_dir(), "عکس گزینه")
                            new_products.append(it["image"])
                        except ValueError as exc:
                            errors["form_fields"] = f"«{it['name']}»: {exc}"
                    elif it["image"] not in old_images:
                        it["image"] = ""
                    if not it["image"] and "form_fields" not in errors:
                        errors["form_fields"] = f"برای گزینهٔ «{it['name']}» عکس بارگذاری کنید."
                    it.pop("uid", None)
        if not errors:
            data = {k: val for k, val in values.items()}
            if seminar is None:
                seminar = Seminar.objects.create(created_by=request.user, poster=new_poster, card_image=new_card, kind=kind, **data)
                audit(request, "seminar.created", "Seminar", seminar, metadata={"status": seminar.status, "is_paid": seminar.is_paid})
            else:
                if new_poster:
                    _delete_poster(seminar.poster, seminar.kind)
                    seminar.poster = new_poster
                elif poster_off and seminar.poster:
                    _delete_poster(seminar.poster, seminar.kind)
                    seminar.poster = ""
                if new_card or drop_card:
                    _delete_card(seminar.card_image)
                    seminar.card_image = new_card
                for k, val in data.items():
                    setattr(seminar, k, val)
                seminar.save()
                for gone in old_images - _product_images(seminar.form_fields):
                    _delete_product_image(gone)
                audit(request, "seminar.updated", "Seminar", seminar, metadata={"status": seminar.status, "is_paid": seminar.is_paid})
            if is_conf:
                from conference.models import ConferenceInfo
                ConferenceInfo.objects.update_or_create(seminar=seminar, defaults={"address": conf_address, "extra": conf_extra})
            messages.success(request, "فرم منتشر شد." if seminar.status == "published" else "پیش‌نویس فرم ذخیره شد.")
            return redirect("seminars")
        _delete_poster(new_poster, kind)
        _delete_card(new_card)
        for name in new_products:
            _delete_product_image(name)
        messages.error(request, "لطفاً خطاهای فرم را اصلاح کنید: " + " | ".join(dict.fromkeys(errors.values())))
    ctx = _form_ctx(request, seminar, values, errors, kind)
    ctx["kind"] = kind
    ctx["is_conf"] = is_conf
    if is_conf:
        from conference.models import ConferenceInfo
        info = ConferenceInfo.objects.filter(seminar=seminar).first() if seminar else None
        ctx["conf_address"] = request.POST.get("conf_address", "") if request.method == "POST" else (info.address if info else "")
        ctx["conf_extra"] = request.POST.get("conf_extra", "") if request.method == "POST" else (info.extra if info else "")
    return render(request, "webui/seminar_form.html", ctx)


@require_POST
@login_required
def seminar_delete(request: HttpRequest, seminar_id: int):
    _require_access(request)
    seminar = get_object_or_404(_scoped(request), pk=seminar_id)
    if seminar.conference_registrations.filter(checked_in_at__isnull=False).exists():
        messages.error(request, "برای این همایش حضور ثبت شده است؛ برای حفظ آمار، حذف آن ممکن نیست.")
        return redirect("seminars")
    audit(request, "seminar.deleted", "Seminar", seminar)
    _delete_poster(seminar.poster, seminar.kind)
    _delete_card(seminar.card_image)
    for name in _product_images(seminar.form_fields):
        _delete_product_image(name)
    for name in seminar.registrations.values_list("receipt", flat=True):
        _delete_receipt(name)
    for name in set(seminar.conference_registrations.exclude(receipt="").values_list("receipt", flat=True)):
        _delete_receipt(name)
    seminar.delete()
    messages.success(request, "فرم حذف شد.")
    return redirect("seminars")


@require_POST
@login_required
def seminar_toggle(request: HttpRequest, seminar_id: int):
    _require_access(request)
    seminar = get_object_or_404(_scoped(request), pk=seminar_id)
    seminar.status = Seminar.Status.DRAFT if seminar.status == Seminar.Status.PUBLISHED else Seminar.Status.PUBLISHED
    seminar.save(update_fields=["status", "updated_at"])
    audit(request, "seminar.status_changed", "Seminar", seminar, metadata={"status": seminar.status})
    messages.success(request, "وضعیت سمینار تغییر کرد.")
    return redirect("seminars")


def seminar_poster(request: HttpRequest, seminar_id: int):
    """پوستر سمینار منتشرشده برای همه (لندینگ)؛ پوستر پیش‌نویس فقط برای سازنده و مدیر فنی."""
    seminar = get_object_or_404(Seminar, pk=seminar_id)
    public = seminar.status == Seminar.Status.PUBLISHED
    if not public:
        user = request.user
        if not (user.is_authenticated and (_is_admin(user) or seminar.created_by_id == user.id)):
            raise Http404()
    path = (_conf_dir() if seminar.kind == "conference" else _poster_dir()) / Path(seminar.poster or "x").name
    if not seminar.poster or not path.is_file():
        raise Http404()
    response = FileResponse(open(path, "rb"), content_type="image/jpeg")
    response["Cache-Control"] = "public, max-age=300" if public else "private, max-age=3600"
    response["X-Content-Type-Options"] = "nosniff"
    return response


def seminar_card(request: HttpRequest, seminar_id: int):
    """عکس کارت بانکی سمینار پولی؛ برای منتشرشده عمومی، برای پیش‌نویس فقط سازنده و مدیر فنی."""
    seminar = get_object_or_404(Seminar, pk=seminar_id, is_paid=True)
    public = seminar.status == Seminar.Status.PUBLISHED
    if not public:
        user = request.user
        if not (user.is_authenticated and (_is_admin(user) or seminar.created_by_id == user.id)):
            raise Http404()
    path = _card_dir() / Path(seminar.card_image or "x").name
    if not seminar.card_image or not path.is_file():
        raise Http404()
    response = FileResponse(open(path, "rb"), content_type="image/jpeg")
    response["Cache-Control"] = "public, max-age=300" if public else "private, max-age=3600"
    response["X-Content-Type-Options"] = "nosniff"
    return response


def seminar_product_image(request: HttpRequest, seminar_id: int, name: str):
    """عکس گزینه‌های «انتخاب با عکس»؛ برای منتشرشده عمومی، برای پیش‌نویس فقط سازنده و مدیر فنی."""
    seminar = get_object_or_404(Seminar, pk=seminar_id)
    if name not in _product_images(seminar.form_fields) or not _IMG_NAME_RE.fullmatch(name):
        raise Http404()
    public = seminar.status == Seminar.Status.PUBLISHED
    if not public:
        user = request.user
        if not (user.is_authenticated and (_is_admin(user) or seminar.created_by_id == user.id)):
            raise Http404()
    path = _product_dir() / name
    if not path.is_file():
        raise Http404()
    response = FileResponse(open(path, "rb"), content_type="image/jpeg")
    response["Cache-Control"] = "public, max-age=300" if public else "private, max-age=3600"
    response["X-Content-Type-Options"] = "nosniff"
    return response


@require_POST
@login_required
def seminar_set_access(request: HttpRequest, user_id: int):
    """مدیر فنی: دادن/گرفتن دسترسی افزودن سمینار به مشاور یا مشاور ناظر."""
    if request.user.role != User.Role.TECH_ADMIN or request.user.is_disabled:
        security_event(request, "ROLE_ACCESS_DENIED")
        raise PermissionDenied("Access denied")
    target = get_object_or_404(User, pk=user_id, role__in=(User.Role.COUNSELOR, User.Role.SUPERVISOR))
    enabled = request.POST.get("seminar_access") == "on"
    extra = profile_tools.get_extra(target)
    extra.seminar_access = enabled
    extra.save(update_fields=["seminar_access", "updated_at"])
    audit(request, "user.seminar_access_changed", "User", target, metadata={"seminar_access": enabled})
    messages.success(request, f"دسترسی افزودن سمینار برای «{target.name or target.email}» {'فعال' if enabled else 'غیرفعال'} شد.")
    return redirect("staff_access")


# ───────────────────────── ثبت‌نام عمومی (با فیش واریزی برای سمینار پولی) ─────────────────────────
_PHONE_RE = re.compile(r"\+?\d{8,15}")


def _safe_ip(request: HttpRequest):
    import ipaddress
    raw = client_ip(request)
    try:
        return str(ipaddress.ip_address((raw or "").strip())) if raw else None
    except ValueError:
        return None


def _active_count(seminar: Seminar) -> int:
    if seminar.kind == Seminar.Kind.CONFERENCE:
        return seminar.conference_registrations.exclude(status="rejected").count()
    return seminar.registrations.exclude(status=SeminarRegistration.Status.REJECTED).count()


def _closed_reason(seminar: Seminar) -> str:
    """فقط پر شدن ظرفیت ثبت‌نام را می‌بندد؛ تاریخ برگزاری و مهلت ثبت‌نام دیگر محدودیتی ایجاد نمی‌کنند."""
    if _active_count(seminar) >= seminar.capacity:
        return "ظرفیت این سمینار تکمیل شده است."
    return ""


def _validate_answers(seminar: Seminar, post, prefix: str = ""):
    """برمی‌گرداند (fields_ctx, answers, ok). نام ورودی هر فیلد f_<index> است."""
    fields_ctx, answers, ok = [], [], True
    for i, f in enumerate(seminar.form_fields or []):
        name = f"{prefix}f_{i}"
        raw = (post.get(name) or "").strip() if post is not None else ""
        value, err = raw, ""
        picked: list[str] = []
        if post is not None and f["type"] == "checkbox":
            opts = f.get("options", [])
            sent = {str(x).strip() for x in post.getlist(name)}
            picked = [o for o in opts if o in sent]  # ترتیب گزینه‌ها حفظ می‌شود
            raw = value = "، ".join(picked)
            if sent - set(opts):
                err = "یکی از گزینه‌ها را انتخاب کنید."
        if post is not None and not err:
            if f["type"] in ("phone", "number"):
                value = re.sub(r"[\s-]", "", _ascii(raw))
            if not raw:
                if f.get("required"):
                    err = "پاسخ به این سؤال اجباری است."
            elif f["type"] == "phone" and not _PHONE_RE.fullmatch(value):
                err = "شماره تلفن معتبر وارد کنید."
            elif f["type"] == "number" and not value.isdigit():
                err = "فقط عدد وارد کنید."
            elif f["type"] in ("select", "radio", "product") and raw not in f.get("options", []):
                err = "یکی از گزینه‌ها را انتخاب کنید."
            elif f["type"] == "long_text" and len(raw) > 1000:
                err = "حداکثر ۱۰۰۰ نویسه."
            elif f["type"] not in ("long_text", "checkbox") and len(raw) > 200:
                err = "حداکثر ۲۰۰ نویسه."
        selected = picked or ([raw] if raw else [])
        fu = f.get("followup") if f["type"] in CHOICE_TYPES else None
        why_name, why_raw, why_err, why_open = f"{name}_why", "", "", False
        if fu and fu.get("enabled"):
            why_open = any(o in fu.get("triggers", []) for o in selected)
            if post is not None and why_open and not err:
                why_raw = re.sub(r"[ \t]+", " ", (post.get(why_name) or "")).strip()
                if not why_raw:
                    if fu.get("required", True):
                        why_err = "نوشتن توضیح برای این گزینه اجباری است."
                elif len(why_raw) > FOLLOWUP_MAX_CHARS:
                    why_err = f"حداکثر {FOLLOWUP_MAX_CHARS} نویسه."
            elif post is not None and why_open:
                why_raw = (post.get(why_name) or "").strip()[:FOLLOWUP_MAX_CHARS]
        ok = ok and not err and not why_err
        answer = {"label": f["label"], "value": value}
        if why_open and why_raw and not why_err:
            answer["detail"] = why_raw
        answers.append(answer)
        fields_ctx.append({**f, "required": bool(f.get("required")), "name": name, "value": raw, "selected": selected, "error": err,
                           "why_name": why_name, "why_value": why_raw, "why_error": why_err, "why_open": why_open,
                           "why_triggers_json": json.dumps(fu["triggers"], ensure_ascii=False) if fu else ""})
    return fields_ctx, answers, ok


def _validate_identity(seminar: Seminar, post):
    """کد ملی و موبایل برای همهٔ سمینارها اجباری است و خودکار در فرم ثبت‌نام می‌آید. برمی‌گرداند dict با مقدارها و خطاها."""
    ident = {"national_id": "", "phone": "", "errors": {}}
    from . import views as _v  # lazy: جلوگیری از import حلقوی
    if post is None:
        return ident
    ident["national_id"] = re.sub(r"\D", "", _v._ascii_digits(post.get("national_id", "")))
    ident["phone"] = _v._normalize_student_phone(post.get("phone", ""))
    if not ident["national_id"]:
        ident["errors"]["national_id"] = "کد ملی را وارد کنید."
    elif len(ident["national_id"]) != 10:
        ident["errors"]["national_id"] = "کد ملی باید ۱۰ رقم باشد."
    if not ident["phone"]:
        ident["errors"]["phone"] = "شماره موبایل را وارد کنید."
    elif not _v.PHONE_RE.match(ident["phone"]):
        ident["errors"]["phone"] = "شماره موبایل معتبر نیست (مثل 09xxxxxxxxx)."
    return ident


def _db_error_code(exc) -> str:
    """کد کوتاه خطا برای عیب‌یابی: نوع خطا + نام constraint/ستون (اگر دیتابیس بدهد). اطلاعات حساس ندارد."""
    cause = getattr(exc, "__cause__", None)
    diag = getattr(cause, "diag", None)
    parts = [type(cause or exc).__name__]
    for attr in ("constraint_name", "column_name", "table_name"):
        v = getattr(diag, attr, None) if diag else None
        if v:
            parts.append(str(v))
    if len(parts) == 1:
        parts.append(str(exc)[:80].replace("\n", " "))
    return " / ".join(parts)


@csrf_exempt  # فرم عمومی بدون ورود؛ کوکی/توکن قدیمی نباید ثبت‌نام را با 403 رد کند
def seminar_register(request: HttpRequest, seminar_id: int):
    seminar = get_object_or_404(Seminar, pk=seminar_id, status=Seminar.Status.PUBLISHED)
    if seminar.kind == Seminar.Kind.CONFERENCE:
        from conference.views import register as conference_register
        return conference_register(request, seminar)
    closed = _closed_reason(seminar)
    receipt_error, form_error = "", ""
    post = request.POST if request.method == "POST" else None
    fields_ctx, answers, ok = _validate_answers(seminar, post)
    ident = _validate_identity(seminar, post)
    ok = ok and not ident["errors"]
    if post is not None and not closed:
        ip = client_ip(request) or "?"
        rl_key = f"sem-reg:{ip}"
        hits = int(cache.get(rl_key, 0))
        if hits >= 60:
            form_error = "تعداد تلاش‌های شما زیاد بود؛ کمی بعد دوباره امتحان کنید."
        else:
            if ok:  # فقط تلاش‌های معتبر شمرده می‌شود؛ خطای فرم (فیلد خالی و ...) سهمیهٔ کاربر/IP مشترک را نمی‌سوزاند
                cache.set(rl_key, hits + 1, timeout=3600)
            receipt_file = request.FILES.get("receipt")
            if seminar.is_paid and seminar.receipt_required and not receipt_file:
                receipt_error = "بارگذاری عکس فیش واریزی الزامی است."
            if ok and not receipt_error:
                saved = ""
                if seminar.is_paid and receipt_file:
                    try:
                        saved = _save_poster(receipt_file, _receipt_dir(), "فیش واریزی")
                    except ValueError as exc:
                        receipt_error = str(exc)
                    except Exception:
                        logger.exception("seminar receipt save failed (seminar=%s)", seminar.pk)
                        receipt_error = "ذخیرهٔ عکس فیش انجام نشد؛ دوباره تلاش کنید یا عکس دیگری انتخاب کنید."
                if not receipt_error:
                    try:
                        with transaction.atomic():
                            locked = Seminar.objects.select_for_update().get(pk=seminar.pk)
                            existing = locked.registrations.filter(national_id=ident["national_id"]).first() if ident["national_id"] else None
                            # ثبت‌نامِ ردشده نباید جلوی ثبت‌نام دوباره را بگیرد؛ همان ردیف دوباره فعال می‌شود (قید یکتایی seminar+national_id حفظ می‌ماند)
                            revive = existing is not None and existing.status == SeminarRegistration.Status.REJECTED
                            if existing is not None and not revive:
                                _delete_receipt(saved)
                                if existing.phone == ident["phone"]:
                                    # همین شخص قبلاً ثبت‌نام شده (مثلاً بعد از یک خطا دوباره فرم را فرستاده): صفحهٔ موفقیت قبلی را نشان بده
                                    request.session["sem_reg_done"] = {"seminar": seminar.id, "code": existing.tracking_code, "token": str(existing.public_id)}
                                    return redirect(f"/seminars/{seminar.id}/register?ok=1")
                                ident["errors"]["national_id"] = "این کد ملی قبلاً با شمارهٔ موبایل دیگری در این سمینار ثبت‌نام شده است."
                            elif _active_count(locked) >= locked.capacity:
                                _delete_receipt(saved)
                                closed = "ظرفیت این سمینار تکمیل شده است."
                            elif revive:
                                old_receipt = existing.receipt
                                existing.answers = answers
                                existing.receipt = saved
                                existing.ip_address = _safe_ip(request)
                                existing.phone = ident["phone"]
                                existing.status = SeminarRegistration.Status.PENDING if seminar.is_paid else SeminarRegistration.Status.APPROVED
                                existing.save()
                                if old_receipt and old_receipt != saved:
                                    _delete_receipt(old_receipt)
                                seminar_sms.send_after_commit(existing.pk, "registered", request)
                                request.session["sem_reg_done"] = {"seminar": seminar.id, "code": existing.tracking_code, "token": str(existing.public_id)}
                                return redirect(f"/seminars/{seminar.id}/register?ok=1")
                            else:
                                reg = SeminarRegistration.objects.create(
                                    seminar=seminar, answers=answers, receipt=saved, ip_address=_safe_ip(request),
                                    national_id=ident["national_id"], phone=ident["phone"],
                                    status=SeminarRegistration.Status.PENDING if seminar.is_paid else SeminarRegistration.Status.APPROVED,
                                )
                                try:
                                    with transaction.atomic():  # savepoint: خطای لاگ نباید تراکنش ثبت‌نام را خراب کند
                                        audit(request, "seminar.registered", "Seminar", seminar, metadata={"registration_id": reg.pk, "paid": seminar.is_paid})
                                except Exception:  # ثبت لاگ نباید جلوی ثبت‌نام را بگیرد
                                    logger.exception("seminar audit failed (seminar=%s)", seminar.pk)
                                seminar_sms.send_after_commit(reg.pk, "registered", request)
                                request.session["sem_reg_done"] = {"seminar": seminar.id, "code": reg.tracking_code, "token": str(reg.public_id)}
                                return redirect(f"/seminars/{seminar.id}/register?ok=1")
                    except IntegrityError as exc:
                        _delete_receipt(saved)
                        # فقط اگر واقعاً در همین سمینار ردیفی با این کد ملی هست پیام «تکراری» بده؛ هر خطای دیگر دیتابیس را لاگ کن
                        if ident["national_id"] and SeminarRegistration.objects.filter(seminar=seminar, national_id=ident["national_id"]).exists():
                            ident["errors"]["national_id"] = "با این کد ملی قبلاً در این سمینار ثبت‌نام شده است."
                        else:
                            code = _db_error_code(exc)
                            logger.exception("seminar registration IntegrityError (seminar=%s): %s", seminar.pk, code)
                            form_error = f"ثبت‌نام انجام نشد؛ لطفاً چند لحظه بعد دوباره تلاش کنید. (کد خطا: {code})"
                    except Exception as exc:
                        code = _db_error_code(exc)
                        logger.exception("seminar registration failed (seminar=%s): %s", seminar.pk, code)
                        _delete_receipt(saved)
                        form_error = f"ثبت‌نام انجام نشد؛ لطفاً چند لحظه بعد دوباره تلاش کنید. (کد خطا: {code})"
    ctx = {"seminar": seminar, "fields": fields_ctx, "closed": closed, "receipt_error": receipt_error,
           "form_error": form_error, "grade_names": seminar.grade_list,
           "item_count": len(fields_ctx) + (1 if seminar.is_paid else 0) + 2, "ident": ident,
           "has_errors": any(f["error"] or f["why_error"] for f in fields_ctx) or bool(receipt_error) or bool(ident["errors"])}
    if request.GET.get("ok") == "1" and post is None:
        done = request.session.get("sem_reg_done") or {}
        same = done.get("seminar") == seminar.id
        ctx["code"] = done.get("code", "") if same else ""
        ctx["test_token"] = done.get("token", "") if same and seminar.test_id else ""
        return render(request, "webui/seminar_done.html", ctx)
    return render(request, "webui/seminar_register.html", ctx)


_SORT_KEYS = ("date", "status", "code")
_STATUS_ORDER = {"approved": 0, "pending": 1, "rejected": 2}


def _registrations_state(request: HttpRequest, seminar: Seminar):
    """Rows + filter/sort state shared by the registrations page and its exports."""
    fields = seminar.form_fields or []
    all_rows = []
    for reg in seminar.registrations.select_related("test_attempt"):
        by_label = {a.get("label"): _answer_text(a) for a in (reg.answers or [])}
        all_rows.append({"reg": reg, "attempt": getattr(reg, "test_attempt", None), "cells": [{"label": f["label"], "value": by_label.get(f["label"]) or "—"} for f in fields]})
    status = request.GET.get("status", "all")
    if status not in ("all", *SeminarRegistration.Status.values):
        status = "all"
    query = request.GET.get("q", "")[:100].strip()
    rows = all_rows
    if status != "all":
        rows = [r for r in rows if r["reg"].status == status]
    if query:
        q = _ascii(query).lower()
        rows = [r for r in rows if q in r["reg"].tracking_code.lower()
                or q in (r["reg"].national_id or "") or q in (r["reg"].phone or "")
                or any(q in _ascii(str(c["value"])).lower() for c in r["cells"])]
    sort = request.GET.get("sort", "date")
    if sort not in _SORT_KEYS:
        sort = "date"
    is_desc = request.GET.get("dir", "desc") != "asc"
    keyfn = {"date": lambda r: r["reg"].created_at, "status": lambda r: _STATUS_ORDER.get(r["reg"].status, 9),
             "code": lambda r: r["reg"].pk}[sort]
    rows = sorted(rows, key=keyfn, reverse=is_desc)
    return fields, all_rows, rows, status, query, sort, is_desc


def _registration_summary(all_rows) -> dict:
    summary = {"registered": len(all_rows)}
    summary["tests_done"] = sum(1 for r in all_rows if r.get("attempt") and r["attempt"].submitted_at)
    for st in SeminarRegistration.Status.values:
        summary[st] = sum(1 for r in all_rows if r["reg"].status == st)
    return summary


@login_required
def seminar_registrations(request: HttpRequest, seminar_id: int):
    _require_access(request)
    seminar = get_object_or_404(_scoped(request), pk=seminar_id)
    if seminar.kind == Seminar.Kind.CONFERENCE:
        return redirect(f"/conference/{seminar.id}/registrations")
    from urllib.parse import urlencode
    fields, all_rows, rows, status, query, sort, is_desc = _registrations_state(request, seminar)
    resolved_dir = "desc" if is_desc else "asc"
    base = f"/seminars/{seminar.id}/registrations"

    def sort_url(key):
        params = {"sort": key, "dir": "asc" if (sort == key and is_desc) else "desc"}
        if status != "all":
            params["status"] = status
        if query:
            params["q"] = query
        return f"{base}?{urlencode(params)}"

    export_params = {k: v for k, v in (("status", status if status != "all" else ""), ("q", query),
                                         ("sort", sort), ("dir", resolved_dir)) if v}
    return render(request, "webui/seminar_registrations.html", {
        "seminar": seminar, "fields": fields, "rows": rows, "summary": _registration_summary(all_rows),
        "status": status, "q": query, "sort": sort, "dir": resolved_dir, "shown": len(rows),
        "sort_links": {key: {"url": sort_url(key), "active": sort == key} for key in _SORT_KEYS},
        "export_query": urlencode(export_params), "page_url": base,
        "xlsx_url": f"{base}/export.xlsx", "pdf_url": f"{base}/export.pdf",
        "status_choices": SeminarRegistration.Status.choices, "active": "seminars"})


def _export_payload(request: HttpRequest, seminar: Seminar):
    from platform_core.reports import _jalali_stamp
    fields, all_rows, rows, *_ = _registrations_state(request, seminar)
    labels = ["کد ملی", "موبایل"] + [f["label"] for f in fields]
    data = [{"code": r["reg"].tracking_code, "registered_at": r["reg"].created_at,
             "status": r["reg"].get_status_display(), "has_receipt": bool(r["reg"].receipt),
             "values": [r["reg"].national_id or "—", r["reg"].phone or "—"] + [c["value"] for c in r["cells"]]} for r in rows]
    summary = _registration_summary(all_rows)
    summary["labels"] = {st: label for st, label in SeminarRegistration.Status.choices}
    return labels, summary, data


@login_required
def seminar_registrations_export_xlsx(request: HttpRequest, seminar_id: int):
    _require_access(request)
    seminar = get_object_or_404(_scoped(request), pk=seminar_id)
    from platform_core.downloads import download_response
    from platform_core.reports import build_seminar_xlsx
    labels, summary, data = _export_payload(request, seminar)
    buffer = build_seminar_xlsx(title=f"ثبت‌نام‌های {seminar.title}", labels=labels, summary=summary,
                                rows=data, is_paid=seminar.is_paid)
    audit(request, "seminar.export_xlsx", "Seminar", seminar)
    response = download_response(buffer, f"seminar-{seminar.id}-registrations.xlsx",
                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Cache-Control"] = "no-store, private"
    return response


@login_required
def seminar_registrations_export_pdf(request: HttpRequest, seminar_id: int):
    _require_access(request)
    seminar = get_object_or_404(_scoped(request), pk=seminar_id)
    from platform_core.downloads import download_response
    from platform_core.pdf_reports import PdfUnavailable, build_seminar_pdf
    labels, summary, data = _export_payload(request, seminar)
    try:
        buffer = build_seminar_pdf(title=f"ثبت‌نام‌های {seminar.title}", labels=labels, summary=summary,
                                   rows=data, is_paid=seminar.is_paid)
    except PdfUnavailable as exc:
        return HttpResponse(str(exc), status=503, content_type="text/plain; charset=utf-8")
    audit(request, "seminar.export_pdf", "Seminar", seminar)
    response = download_response(buffer, f"seminar-{seminar.id}-registrations.pdf", "application/pdf")
    response["Cache-Control"] = "no-store, private"
    return response


def _scoped_registration(request: HttpRequest, reg_id: int) -> SeminarRegistration:
    reg = get_object_or_404(SeminarRegistration.objects.select_related("seminar"), pk=reg_id)
    if not _is_admin(request.user) and reg.seminar.created_by_id != request.user.id:
        raise Http404()
    return reg


@require_POST
@login_required
def seminar_registration_status(request: HttpRequest, reg_id: int):
    _require_access(request)
    reg = _scoped_registration(request, reg_id)
    new = request.POST.get("status")
    if new not in SeminarRegistration.Status.values:
        raise Http404()
    with transaction.atomic():
        locked_seminar = Seminar.objects.select_for_update().get(pk=reg.seminar_id)
        reg = SeminarRegistration.objects.select_for_update().get(pk=reg.pk)
        previous = reg.status
        if previous == new:
            messages.info(request, "این ثبت‌نام قبلاً در همین وضعیت بوده است.")
            return redirect(f"/seminars/{reg.seminar_id}/registrations")
        if previous == SeminarRegistration.Status.REJECTED and new != previous and _active_count(locked_seminar) >= locked_seminar.capacity:
            messages.error(request, "ظرفیت سمینار تکمیل است؛ فعال‌کردن دوبارهٔ این ثبت‌نام ممکن نیست.")
            return redirect(f"/seminars/{reg.seminar_id}/registrations")
        reg.status = new
        reg.save(update_fields=["status", "updated_at"])
        if new == SeminarRegistration.Status.APPROVED:
            seminar_sms.send_after_commit(reg.pk, "approved", request)
    audit(request, "seminar.registration_status", "Seminar", reg.seminar, metadata={"registration_id": reg.pk, "status": new})
    messages.success(request, "وضعیت ثبت‌نام تغییر کرد.")
    return redirect(f"/seminars/{reg.seminar_id}/registrations")


@login_required
def seminar_receipt(request: HttpRequest, reg_id: int):
    """فیش واریزی فقط برای سازندهٔ سمینار و مدیر فنی قابل مشاهده است."""
    _require_access(request)
    reg = _scoped_registration(request, reg_id)
    path = _receipt_dir() / Path(reg.receipt or "x").name
    if not reg.receipt or not path.is_file():
        raise Http404()
    response = FileResponse(open(path, "rb"), content_type="image/jpeg")
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


# ───────────────────────── صفحهٔ عمومی فهرست سمینارها (برای همه، حتی کاربر واردشده) ─────────────────────────
def seminars_public(request: HttpRequest):
    items = list(Seminar.objects.filter(status=Seminar.Status.PUBLISHED).order_by("-created_at", "-id"))
    for sem in items:
        sem.grade_names = sem.grade_list
        sem.closed_reason = _closed_reason(sem)
    return render(request, "webui/seminars_public.html", {"seminars": items})


# ───────────────────────── آزمون سمینار ─────────────────────────
@require_POST
@login_required
def seminar_test_toggle(request: HttpRequest, seminar_id: int):
    """فعال/غیرفعال‌کردن آزمون سمینار توسط مسئول؛ تا فعال نشود ثبت‌نام‌شدگان نمی‌توانند آزمون بدهند."""
    _require_access(request)
    seminar = get_object_or_404(_scoped(request), pk=seminar_id)
    if seminar.test_id is None:
        messages.error(request, "برای این سمینار آزمونی انتخاب نشده است.")
        return redirect(f"/seminars/{seminar.id}/registrations")
    seminar.test_enabled = not seminar.test_enabled
    seminar.save(update_fields=["test_enabled", "updated_at"])
    audit(request, "seminar.test_toggled", "Seminar", seminar, metadata={"test_enabled": seminar.test_enabled})
    messages.success(request, "آزمون سمینار فعال شد." if seminar.test_enabled else "آزمون سمینار غیرفعال شد.")
    return redirect(f"/seminars/{seminar.id}/registrations")


@csrf_exempt  # صفحهٔ عمومی؛ اعتبار با شناسهٔ غیرقابل‌حدس ثبت‌نام است
@require_http_methods(["GET", "POST"])
def seminar_test(request: HttpRequest, token):
    """صفحهٔ آزمون یک ثبت‌نام‌کنندهٔ سمینار (بدون ورود؛ شناسهٔ غیرقابل‌حدس ثبت‌نام همان اعتبار است)."""
    reg = get_object_or_404(SeminarRegistration.objects.select_related("seminar", "seminar__test"), public_id=token)
    seminar = reg.seminar
    if seminar.status != Seminar.Status.PUBLISHED or seminar.test_id is None:
        raise Http404()

    def page(template: str, ctx: dict, status: int = 200):
        response = render(request, template, {"reg": reg, "seminar": seminar, "test": seminar.test, **ctx}, status=status)
        response["Cache-Control"] = "no-store, private"
        return response

    attempt = SeminarAttempt.objects.select_related("test_version__test").filter(registration=reg).first()
    if attempt is not None and attempt.submitted_at is not None:
        result = seminar_test_mod.result_context(attempt)
        if result:
            return page("webui/seminar_test_result.html", {"attempt": attempt, **result})
        return page("webui/seminar_test.html", {"state": "done"})
    if reg.status == SeminarRegistration.Status.REJECTED:
        return page("webui/seminar_test.html", {"state": "rejected"}, 403)
    if not seminar.test_enabled:
        return page("webui/seminar_test.html", {"state": "not_open"})
    version = seminar_test_mod.published_version(seminar.test)
    if version is None:
        return page("webui/seminar_test.html", {"state": "unavailable"}, 503)
    attempt = seminar_test_mod.get_or_start(reg, version)
    definition = attempt.execution_snapshot
    ctx = {"state": "form", "definition": definition, "existing_responses": {}}
    if request.method == "POST":
        responses = {int(k[2:]): v for k, v in request.POST.items() if k.startswith("q_") and k[2:].isdigit()}
        try:
            seminar_test_mod.submit(reg, responses)
        except ValidationError as exc:
            ctx.update(error="; ".join(exc.messages), existing_responses={n: str(v) for n, v in responses.items()})
            return page("webui/seminar_test.html", ctx, 400)
        seminar_sms.run_in_background(seminar_sms.send_event, reg.pk, "exam_done")  # پیامک نباید ثبت نتیجهٔ آزمون را کند کند
        return redirect("seminar_test", token=reg.public_id)
    return page("webui/seminar_test.html", ctx)


@csrf_exempt
@require_http_methods(["GET", "POST"])
def seminar_test_entry(request: HttpRequest):
    """ورود دوبارهٔ ثبت‌نام‌کننده به آزمون سمینار با کد ملی و موبایل؛ محدودیت تلاش برای هر IP."""
    from . import views as _v
    ctx = {"values": {}, "error": "", "choices": []}

    def page(status: int = 200):
        response = render(request, "webui/seminar_test_entry.html", ctx, status=status)
        response["Cache-Control"] = "no-store, private"
        return response

    if request.method != "POST":
        return page()
    key = f"sem-test-lookup:{client_ip(request) or '?'}"
    tries = int(cache.get(key, 0))
    if tries >= 10:
        ctx["error"] = "تعداد تلاش‌ها بیش از حد مجاز است. بعداً دوباره امتحان کنید."
        return page(429)
    national_id = re.sub(r"\D", "", _v._ascii_digits(request.POST.get("national_id", "")))
    phone = _v._normalize_student_phone(request.POST.get("phone", ""))
    regs = []
    if national_id and phone:
        regs = list(SeminarRegistration.objects.filter(
            national_id=national_id, phone=phone, seminar__status=Seminar.Status.PUBLISHED, seminar__test__isnull=False,
        ).exclude(status=SeminarRegistration.Status.REJECTED).select_related("seminar", "seminar__test").order_by("-created_at"))
    if len(regs) == 1:
        return redirect("seminar_test", token=regs[0].public_id)
    if len(regs) > 1:
        ctx["choices"] = regs
        return page()
    cache.set(key, tries + 1, timeout=900)
    ctx.update(values={"national_id": national_id, "phone": phone}, error="ثبت‌نامی با این کد ملی و شماره موبایل پیدا نشد.")
    return page(400)


# ───────────────────────── نتیجهٔ آزمون ثبت‌نام‌کننده‌ها برای مسئول سمینار و مشاوران ─────────────────────────
def _results_allowed(user) -> bool:
    """نتایج فقط برای کسانی است که «دسترسی فرم‌ها و سمینارها» دارند (مدیر فنی همیشه)؛
    مشاور بدون این دسترسی دیگر نتایج را نه می‌بیند و نه لینکش را."""
    return seminar_access_for(user)


def _require_results_access(request: HttpRequest):
    if not _results_allowed(request.user):
        security_event(request, "ROLE_ACCESS_DENIED")
        raise PermissionDenied("Access denied")


def _results_scope(request: HttpRequest):
    """مدیر فنی همهٔ سمینارهای دارای آزمون را می‌بیند؛ بقیه (دارندگان دسترسی) فقط سمینارهای خودشان را."""
    qs = Seminar.objects.select_related("created_by").filter(test__isnull=False)
    if _is_admin(request.user):
        return qs
    return qs.filter(created_by=request.user)


def _can_see_identity(request: HttpRequest, seminar: Seminar) -> bool:
    return _is_admin(request.user) or seminar.created_by_id == request.user.id


def _result_summary(attempt) -> str:
    from .profile_tests import DISC_TEST_CODE
    rows, _ = seminar_test_mod.score_rows(attempt)
    if (attempt.test_version.test.code or "").upper() == DISC_TEST_CODE:
        from .profile_tests import disc_profile_label
        label = disc_profile_label(rows)
        if label != "—":
            return f"تیپ {label}"
    return f"نمره کل: {attempt.total_score}" if attempt.total_score is not None else "—"


def _result_rows(seminar: Seminar):
    fields = seminar.form_fields or []
    rows = []
    regs = (seminar.registrations.exclude(status=SeminarRegistration.Status.REJECTED)
            .select_related("test_attempt__test_version__test").order_by("-created_at"))
    for reg in regs:
        attempt = getattr(reg, "test_attempt", None)
        done = bool(attempt and attempt.submitted_at)
        by_label = {a.get("label"): _answer_text(a) for a in (reg.answers or [])}
        rows.append({"reg": reg, "done": done, "summary": _result_summary(attempt) if done else "",
                     "submitted_at": attempt.submitted_at if done else None,
                     "cells": [{"label": f["label"], "value": by_label.get(f["label"]) or "—"} for f in fields]})
    rows.sort(key=lambda r: not r["done"])
    return fields, rows


def _results_active(request: HttpRequest) -> str:
    return "seminar_results" if request.user.role == User.Role.COUNSELOR else "seminars"


@login_required
def seminar_results_index(request: HttpRequest):
    _require_results_access(request)
    seminars = _results_scope(request).annotate(
        reg_count=Count("registrations", distinct=True),
        done_count=Count("registrations", filter=Q(registrations__test_attempt__submitted_at__isnull=False), distinct=True),
    ).order_by("-event_date", "-id")
    return render(request, "webui/seminar_results_index.html", {"seminars": seminars, "active": _results_active(request)})


@login_required
def seminar_results(request: HttpRequest, seminar_id: int):
    _require_results_access(request)
    seminar = get_object_or_404(_results_scope(request), pk=seminar_id)
    fields, rows = _result_rows(seminar)
    return render(request, "webui/seminar_results.html", {
        "seminar": seminar, "fields": fields, "rows": rows, "total": len(rows),
        "done": sum(1 for r in rows if r["done"]), "show_ids": _can_see_identity(request, seminar),
        "active": _results_active(request)})


@login_required
def seminar_registration_result(request: HttpRequest, reg_id: int):
    _require_results_access(request)
    reg = get_object_or_404(
        SeminarRegistration.objects.select_related("seminar", "test_attempt__test_version__test"),
        pk=reg_id, seminar_id__in=_results_scope(request).values("pk"))
    seminar = reg.seminar
    attempt = getattr(reg, "test_attempt", None)
    by_label = {a.get("label"): _answer_text(a) for a in (reg.answers or [])}
    ctx = {"seminar": seminar, "reg": reg, "attempt": attempt, "active": _results_active(request),
           "show_ids": _can_see_identity(request, seminar),
           "cells": [{"label": f["label"], "value": by_label.get(f["label"]) or "—"} for f in (seminar.form_fields or [])]}
    if attempt is not None and attempt.submitted_at is not None:
        ctx.update(seminar_test_mod.result_context(attempt, staff=True))
        ctx["submitted"] = True
        try:
            audit(request, "seminar.result_view", "Seminar", seminar, metadata={"registration_id": reg.pk})
        except Exception:
            logger.exception("seminar result audit failed (seminar=%s)", seminar.pk)
    response = render(request, "webui/seminar_registration_result.html", ctx)
    response["Cache-Control"] = "no-store, private"
    return response
