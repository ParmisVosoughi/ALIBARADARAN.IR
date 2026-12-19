import pytest
from django.test import Client

from platform_core.models import Organization, Seminar, User, UserProfile

pytestmark = pytest.mark.django_db


def _user(role, email):
    org, _ = Organization.objects.get_or_create(slug="o", defaults={"name": "o"})
    return User.objects.create_user(email=email, password="pass12345", name=email, role=role, organization=org)


def _login(user):
    c = Client()
    c.force_login(user)
    return c


def _post(title="سمینار"):
    return {
        "title": title, "description": "توضیح", "speaker": "مدرس", "grades": ["دهم"],
        "event_date": "1404/08/25", "start_time": "15:00", "end_time": "17:00", "mode": "online",
        "location": "https://x.ir", "capacity": "50", "action": "publish",
        "form_fields_json": '[{"label":"نام","type":"short_text","required":true,"help":"","options":[]}]',
    }


def test_counselor_needs_access():
    c = _user(User.Role.COUNSELOR, "c@x.ir")
    cl = _login(c)
    assert cl.get("/seminars").status_code == 403
    UserProfile.objects.update_or_create(user=c, defaults={"seminar_access": True})
    assert cl.get("/seminars").status_code == 200
    assert cl.get("/seminars/new").status_code == 200


def test_admin_grants_and_counselor_creates_own_only():
    admin = _user(User.Role.TECH_ADMIN, "a@x.ir")
    c1, c2 = _user(User.Role.COUNSELOR, "c1@x.ir"), _user(User.Role.COUNSELOR, "c2@x.ir")
    assert _login(admin).post(f"/users/{c1.id}/set-seminar-access", {"seminar_access": "on"}).status_code == 302
    UserProfile.objects.update_or_create(user=c2, defaults={"seminar_access": True})
    assert _login(c1).post("/seminars/new", _post()).status_code == 302
    s = Seminar.objects.get()
    assert s.status == "published" and s.created_by_id == c1.id
    assert _login(c2).get(f"/seminars/{s.id}/edit").status_code == 404
    assert _login(admin).get(f"/seminars/{s.id}/edit").status_code == 200
    assert _login(c1).post(f"/users/{c1.id}/set-seminar-access", {}).status_code == 403


def test_invalid_form_rerenders():
    """هیچ فیلدی اجباری نیست، ولی اگر مقداری وارد شود باید قالبش درست باشد."""
    admin = _user(User.Role.TECH_ADMIN, "a2@x.ir")
    data = _post()
    data["event_date"] = "تاریخ نامعتبر"
    r = _login(admin).post("/seminars/new", data)
    assert r.status_code == 200 and Seminar.objects.count() == 0


def test_seminar_can_be_saved_with_every_field_empty():
    admin = _user(User.Role.TECH_ADMIN, "a2b@x.ir")
    r = _login(admin).post("/seminars/new", {"action": "publish", "form_fields_json": "[]"})
    assert r.status_code == 302
    s = Seminar.objects.get()
    assert s.title == "" and s.event_date is None and s.start_time is None and s.capacity >= 100000
    assert s.form_fields == []


def test_end_before_start_and_late_deadline_are_not_errors():
    admin = _user(User.Role.TECH_ADMIN, "a2c@x.ir")
    data = _post()
    data.update({"end_time": "14:00", "registration_deadline": "1500/01/01"})
    assert _login(admin).post("/seminars/new", data).status_code == 302


def _paid_post(**extra):
    data = _post("سمینار پولی")
    data.update({"is_paid": "on", "fee_amount": "۲۵۰٬۰۰۰", "card_number": "6037 9972 0000 0000", "card_holder": "علی برادران"})
    data.update(extra)
    return data


def test_paid_seminar_saved_and_shown():
    admin = _user(User.Role.TECH_ADMIN, "a3@x.ir")
    assert _login(admin).post("/seminars/new", _paid_post()).status_code == 302
    s = Seminar.objects.get()
    assert s.is_paid and s.fee_amount == 250000 and s.card_number == "6037997200000000"
    assert s.card_number_display == "6037 9972 0000 0000"


def test_paid_amount_and_card_are_optional_but_checked_when_given():
    admin = _user(User.Role.TECH_ADMIN, "a4@x.ir")
    cl = _login(admin)
    assert cl.post("/seminars/new", _paid_post(card_number="123")).status_code == 200  # قالب غلط
    assert cl.post("/seminars/new", _paid_post(fee_amount="abc")).status_code == 200
    assert Seminar.objects.count() == 0
    assert cl.post("/seminars/new", _paid_post(fee_amount="", card_number="")).status_code == 302
    assert Seminar.objects.get().fee_amount == 0


def test_free_seminar_clears_fee():
    admin = _user(User.Role.TECH_ADMIN, "a5@x.ir")
    cl = _login(admin)
    cl.post("/seminars/new", _paid_post())
    s = Seminar.objects.get()
    data = _post("سمینار پولی")
    assert cl.post(f"/seminars/{s.id}/edit", data).status_code == 302
    s.refresh_from_db()
    assert not s.is_paid and s.fee_amount == 0 and s.card_number == ""


# ───────── ثبت‌نام عمومی و فیش واریزی ─────────
import io

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from platform_core.models import SeminarRegistration


def _png(name="r.png"):
    buf = io.BytesIO()
    Image.new("RGB", (20, 20), "white").save(buf, "PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


def _make_seminar(admin, paid, capacity=50, **kw):
    import datetime
    return Seminar.objects.create(
        title="س", description="د", speaker="م", grades="دهم", event_date=datetime.date.today() + datetime.timedelta(days=10),
        start_time=datetime.time(15), end_time=datetime.time(17), location="x", capacity=capacity, status="published",
        is_paid=paid, fee_amount=100000 if paid else 0, card_number="6037997200000000" if paid else "",
        form_fields=[{"label": "نام", "type": "short_text", "required": True, "help": "", "options": []},
                     {"label": "تلفن", "type": "phone", "required": True, "help": "", "options": []}],
        created_by=admin, **kw)


def _ident(n=1):
    """کد ملی و موبایل اجباری ثبت‌نام؛ n کدهای ملی متفاوت می‌سازد."""
    return {"national_id": f"{1234567890 + n}", "phone": "09123456789"}


def test_paid_registration_receipt_is_optional(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    admin = _user(User.Role.TECH_ADMIN, "p1@x.ir")
    s = _make_seminar(admin, paid=True)
    cl = Client()
    assert cl.get(f"/seminars/{s.id}/register").status_code == 200
    data = {"f_0": "علی", "f_1": "۰۹۱۲۳۴۵۶۷۸۹", **_ident()}
    r = cl.post(f"/seminars/{s.id}/register", data)  # بدون فیش هم ثبت می‌شود (در انتظار تأیید)
    assert r.status_code == 302
    assert SeminarRegistration.objects.get().receipt == ""
    r = cl.post(f"/seminars/{s.id}/register", {**data, **_ident(2), "receipt": _png()})
    assert r.status_code == 302
    reg = SeminarRegistration.objects.get(national_id=_ident(2)["national_id"])
    assert reg.status == "pending" and reg.receipt and reg.answers[1]["value"] == "09123456789"


def test_bad_receipt_file_rejected(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    admin = _user(User.Role.TECH_ADMIN, "p2@x.ir")
    s = _make_seminar(admin, paid=True)
    fake = SimpleUploadedFile("a.png", b"not an image", content_type="image/png")
    r = Client().post(f"/seminars/{s.id}/register", {"f_0": "علی", "f_1": "09123456789", "receipt": fake, **_ident()})
    assert r.status_code == 200 and SeminarRegistration.objects.count() == 0


def test_free_registration_and_capacity(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    admin = _user(User.Role.TECH_ADMIN, "p3@x.ir")
    s = _make_seminar(admin, paid=False, capacity=1)
    data = {"f_0": "علی", "f_1": "09123456789", **_ident(1)}
    assert Client().post(f"/seminars/{s.id}/register", data).status_code == 302
    assert SeminarRegistration.objects.get().status == "approved"
    # ظرفیت پر است: شخص دیگری (کد ملی دیگر) ثبت‌نام نمی‌شود
    assert Client().post(f"/seminars/{s.id}/register", {**data, **_ident(2)}).status_code == 200
    assert SeminarRegistration.objects.count() == 1


def test_manager_reviews_and_receipt_is_private(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    admin = _user(User.Role.TECH_ADMIN, "p4@x.ir")
    other = _user(User.Role.COUNSELOR, "p5@x.ir")
    UserProfile.objects.update_or_create(user=other, defaults={"seminar_access": True})
    s = _make_seminar(admin, paid=True)
    Client().post(f"/seminars/{s.id}/register", {"f_0": "علی", "f_1": "09123456789", "receipt": _png(), **_ident()})
    reg = SeminarRegistration.objects.get()
    assert Client().get(f"/seminars/registrations/{reg.id}/receipt").status_code in (302, 403)
    assert _login(other).get(f"/seminars/registrations/{reg.id}/receipt").status_code == 404
    assert _login(admin).get(f"/seminars/registrations/{reg.id}/receipt").status_code == 200
    assert _login(admin).get(f"/seminars/{s.id}/registrations").status_code == 200
    assert _login(admin).post(f"/seminars/registrations/{reg.id}/status", {"status": "approved"}).status_code == 302
    reg.refresh_from_db()
    assert reg.status == "approved"


def test_register_pages_use_public_design_with_admin_content(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    admin = _user(User.Role.TECH_ADMIN, "w1@x.ir")
    s = _make_seminar(admin, paid=True)
    html = Client().get(f"/seminars/{s.id}/register").content.decode()
    # public design system: ws-card, ws-form, ws-submit, public header, no inline styles
    for marker in ("ws-card", "ws-form", "ws-submit", "lp-header", "ثبت نهایی", "ثبت‌نام سمینار"):
        assert marker in html, marker
    assert "تعداد آیتم های این فرم" in html and "<style" not in html and ' style="' not in html
    # text/fields come from what the organiser entered
    assert 'name="f_0"' in html and 'name="f_1"' in html and 'name="receipt"' in html
    assert "6037 9972 0000 0000" in html.replace("۶", "6").replace("۰", "0").replace("۳", "3").replace("۷", "7").replace("۹", "9").replace("۲", "2") or "sem-ws-cardno" in html
    # done page: own template with a tracking code
    cl = Client()
    r = cl.post(f"/seminars/{s.id}/register", {"f_0": "علی", "f_1": "09123456789", "receipt": _png(), **_ident()})
    assert r.status_code == 302 and r["Location"].endswith("?ok=1")
    done = cl.get(r["Location"]).content.decode()
    reg = SeminarRegistration.objects.get()
    assert "ws-done" in done and "ثبت‌نام انجام شد" in done and reg.tracking_code in done and "در انتظار تأیید" in done
    assert reg.tracking_code == f"SM{s.id:03d}-{reg.pk:05d}"
    # another browser must not see someone else's tracking code
    assert reg.tracking_code not in Client().get(f"/seminars/{s.id}/register?ok=1").content.decode()


def test_registrations_page_filters_sort_and_exports(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    admin = _user(User.Role.TECH_ADMIN, "w2@x.ir")
    s = _make_seminar(admin, paid=False)
    for n, name in enumerate(("علی", "رضا"), start=1):
        Client().post(f"/seminars/{s.id}/register", {"f_0": name, "f_1": "09123456789", **_ident(n)})
    first = SeminarRegistration.objects.order_by("pk").first()
    first.status = "rejected"
    first.save()
    cl = _login(admin)
    page = cl.get(f"/seminars/{s.id}/registrations").content.decode()
    assert "ثبت‌نام‌های سمینار" in page and "دانلود اکسل" in page and "دانلود PDF" in page and "پرینت" not in page
    assert "علی" in page and "رضا" in page
    only = cl.get(f"/seminars/{s.id}/registrations?status=rejected").content.decode()
    assert first.tracking_code in only and "رضا" not in only
    found = cl.get(f"/seminars/{s.id}/registrations?q=رضا").content.decode()
    assert "رضا" in found and first.tracking_code not in found
    assert cl.get(f"/seminars/{s.id}/registrations?sort=status&dir=asc").status_code == 200
    xlsx = cl.get(f"/seminars/{s.id}/registrations/export.xlsx")
    assert xlsx.status_code == 200 and "spreadsheetml" in xlsx["Content-Type"]
    pytest.importorskip("pymupdf")
    pdf = cl.get(f"/seminars/{s.id}/registrations/export.pdf")
    assert pdf.status_code == 200 and pdf["Content-Type"] == "application/pdf" and pdf.content.startswith(b"%PDF-")
    # exports follow the same permission/scope rules as the page
    other = _user(User.Role.COUNSELOR, "w3@x.ir")
    UserProfile.objects.update_or_create(user=other, defaults={"seminar_access": True})
    assert _login(other).get(f"/seminars/{s.id}/registrations/export.xlsx").status_code == 404
    assert _login(other).get(f"/seminars/{s.id}/registrations/export.pdf").status_code == 404


# ───────── فیلد «انتخاب با عکس» (جزوه / کتاب) ─────────
def _img(color="red"):
    import io

    from django.core.files.uploadedfile import SimpleUploadedFile
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (60, 80), color).save(buf, "PNG")
    return SimpleUploadedFile("a.png", buf.getvalue(), content_type="image/png")


def _product_post(items, **extra):
    import json
    import datetime

    from webui.templatetags.jalali_tags import gregorian_to_jalali
    data = _post("ثبت سفارش جزوه")
    d = datetime.date.today() + datetime.timedelta(days=10)
    data["event_date"] = "%04d/%02d/%02d" % gregorian_to_jalali(d.year, d.month, d.day)
    data["form_fields_json"] = json.dumps([{"label": "کدام جزوه؟", "type": "product", "required": True, "help": "", "options": [], "items": items}])
    data.update(extra)
    return data


def test_product_field_upload_register_and_edit(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    admin = _user(User.Role.TECH_ADMIN, "p1@x.ir")
    cl = _login(admin)
    items = [{"uid": "u1", "name": "دفتر تمرین", "image": ""}, {"uid": "u2", "name": "جزوه VIP", "image": ""}]
    # بدون عکس رد می‌شود
    assert cl.post("/seminars/new", _product_post(items)).status_code == 200 and Seminar.objects.count() == 0
    assert cl.post("/seminars/new", {**_product_post(items), "pimg_u1": _img()}).status_code == 200
    r = cl.post("/seminars/new", {**_product_post(items), "pimg_u1": _img("red"), "pimg_u2": _img("blue")})
    assert r.status_code == 302
    s = Seminar.objects.get()
    f = s.form_fields[0]
    assert f["type"] == "product" and f["options"] == ["دفتر تمرین", "جزوه VIP"]
    imgs = [i["image"] for i in f["items"]]
    assert all(imgs) and all("uid" not in i for i in f["items"])
    # عکس عمومی است و نام دلخواه رد می‌شود
    anon = Client()
    assert anon.get(f"/seminars/{s.id}/product/{imgs[0]}").status_code == 200
    assert anon.get(f"/seminars/{s.id}/product/{'0' * 32}.jpg").status_code == 404
    # صفحه ثبت‌نام: کارت‌های عکس‌دار
    page = anon.get(f"/seminars/{s.id}/register").content.decode()
    assert page.count('class="ws-prod"') == 2 and f"/seminars/{s.id}/product/{imgs[1]}" in page
    # ثبت‌نام: انتخاب نامعتبر رد، معتبر ثبت می‌شود
    base = {"national_id": "0012345678", "phone": "09120000000", "f_0": "چیز دیگر"}
    assert anon.post(f"/seminars/{s.id}/register", base).status_code == 200
    assert s.registrations.count() == 0
    assert anon.post(f"/seminars/{s.id}/register", {**base, "f_0": "جزوه VIP"}).status_code in (200, 302)
    reg = s.registrations.get()
    assert any(a["value"] == "جزوه VIP" for a in (reg.answers if isinstance(reg.answers, list) else []))
    # ویرایش: حذف یک گزینه، عکس قدیمیِ حذف‌شده پاک می‌شود و عکس نگه‌داشته‌شده می‌ماند
    keep = [{"uid": "u1", "name": "دفتر تمرین", "image": imgs[0]}]
    assert cl.post(f"/seminars/{s.id}/edit", _product_post(keep)).status_code == 302
    s.refresh_from_db()
    assert [i["image"] for i in s.form_fields[0]["items"]] == [imgs[0]]
    assert (tmp_path / "seminars" / "products" / imgs[0]).exists() and not (tmp_path / "seminars" / "products" / imgs[1]).exists()
    # نام تکراری و عکس جعلی پذیرفته نمی‌شود
    dup = [{"uid": "a", "name": "x", "image": imgs[0]}, {"uid": "b", "name": "x", "image": imgs[0]}]
    assert cl.post(f"/seminars/{s.id}/edit", _product_post(dup)).status_code == 200
    fake = [{"uid": "a", "name": "x", "image": "f" * 32 + ".jpg"}]
    assert cl.post(f"/seminars/{s.id}/edit", _product_post(fake)).status_code == 200


def test_registration_form_fields_optional_identity_required_and_no_time_limit(settings, tmp_path):
    import datetime
    settings.MEDIA_ROOT = tmp_path
    admin = _user(User.Role.TECH_ADMIN, "p4@x.ir")
    s = _make_seminar(admin, paid=False)
    Seminar.objects.filter(pk=s.pk).update(event_date=datetime.date.today() - datetime.timedelta(days=30),
                                            registration_deadline=datetime.date.today() - datetime.timedelta(days=40),
                                            form_fields=[{**f, "required": False} for f in s.form_fields])
    cl = Client()
    assert cl.get(f"/seminars/{s.id}/register").context["closed"] == ""  # با گذشتنِ تاریخ و مهلت بسته نمی‌شود
    # فیلدهای فرم خالی باشند ولی کد ملی و موبایل (اجباری) پر باشند: ثبت می‌شود
    assert cl.post(f"/seminars/{s.id}/register", {**_ident(1)}).status_code == 302
    reg = SeminarRegistration.objects.get()
    assert reg.status == "approved" and [a["value"] for a in reg.answers] == ["", ""]
    # کد ملی و موبایل همچنان اجباری و معتبرند
    assert cl.post(f"/seminars/{s.id}/register", {}).status_code == 200
    assert cl.post(f"/seminars/{s.id}/register", {"national_id": "123", "phone": "09123456789"}).status_code == 200
    assert cl.post(f"/seminars/{s.id}/register", {"national_id": "1234567892", "phone": "abc"}).status_code == 200
    assert SeminarRegistration.objects.count() == 1


def test_required_form_fields_must_be_answered(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    admin = _user(User.Role.TECH_ADMIN, "p5@x.ir")
    s = _make_seminar(admin, paid=False)  # دو فیلد اجباری: نام و تلفن
    cl = Client()
    assert cl.post(f"/seminars/{s.id}/register", {**_ident(1)}).status_code == 200
    assert cl.post(f"/seminars/{s.id}/register", {**_ident(1), "f_0": "علی"}).status_code == 200
    assert SeminarRegistration.objects.count() == 0
    assert cl.post(f"/seminars/{s.id}/register", {**_ident(1), "f_0": "علی", "f_1": "09121234567"}).status_code == 302
    assert SeminarRegistration.objects.count() == 1


def test_form_without_speaker_location_grades_is_ok():
    admin = _user(User.Role.TECH_ADMIN, "p2@x.ir")
    data = _post("ثبت سفارش")
    data.update({"speaker": "", "location": "", "grades": []})
    assert _login(admin).post("/seminars/new", data).status_code == 302
    assert Seminar.objects.get().speaker == ""


# ───────── پیامک خودکار سمینار ─────────
def _sms_post(**extra):
    data = _post("سمینار پیامکی")
    data.update({
        "sms_enabled": "on",
        "sms_on_registered": "on", "sms_text_registered": "{name} عزیز ثبت‌نام شما در {title} انجام شد. کد: {code}",
        "sms_on_approved": "on", "sms_text_approved": "ثبت‌نام شما تأیید شد.",
        "sms_text_exam_done": "",
    })
    data.update(extra)
    return data


def test_sms_section_needs_sms_access():
    c = _user(User.Role.COUNSELOR, "sa1@x.ir")
    UserProfile.objects.update_or_create(user=c, defaults={"seminar_access": True})
    cl = _login(c)
    assert "sms-toggle" not in cl.get("/seminars/new").content.decode()
    # بدون دسترسی پیامک، فیلدهای پیامک نادیده گرفته می‌شوند
    assert cl.post("/seminars/new", _sms_post()).status_code == 302
    assert Seminar.objects.get().sms_auto == {}
    UserProfile.objects.update_or_create(user=c, defaults={"sms_access": True})
    assert "sms-toggle" in cl.get("/seminars/new").content.decode()


def test_sms_config_saved_and_validated():
    admin = _user(User.Role.TECH_ADMIN, "sa2@x.ir")
    cl = _login(admin)
    assert cl.post("/seminars/new", _sms_post()).status_code == 302
    s = Seminar.objects.get()
    assert s.sms_auto["enabled"] is True
    assert s.sms_auto["events"]["registered"]["on"] is True
    assert s.sms_auto["events"]["exam_done"]["on"] is False
    # متن خالی برای رویداد روشن => خطا و ذخیره نمی‌شود
    assert cl.post("/seminars/new", _sms_post(sms_text_registered="")).status_code == 200
    # هیچ رویدادی انتخاب نشده
    bad = _sms_post()
    bad.pop("sms_on_registered"); bad.pop("sms_on_approved")
    assert cl.post("/seminars/new", bad).status_code == 200
    assert Seminar.objects.count() == 1


def _sms_seminar(admin, paid=False, **cfg):
    events = {k: {"on": False, "text": ""} for k in ("registered", "approved", "exam_done")}
    events.update(cfg)
    return _make_seminar(admin, paid=paid, sms_auto={"enabled": True, "events": events})


def _use_console_sms(settings):
    settings.SMS_PROVIDER = "console"


def test_registration_sends_auto_sms_once(settings, tmp_path, django_capture_on_commit_callbacks):
    from platform_core.models import SmsMessage
    settings.MEDIA_ROOT = tmp_path
    _use_console_sms(settings)
    admin = _user(User.Role.TECH_ADMIN, "sa3@x.ir")
    s = _sms_seminar(admin, registered={"on": True, "text": "{name} عزیز، کد شما {code}"})
    data = {"f_0": "علی", "f_1": "09123456789", **_ident(1)}
    with django_capture_on_commit_callbacks(execute=True):
        assert Client().post(f"/seminars/{s.id}/register", data).status_code == 302
    reg = SeminarRegistration.objects.get()
    msg = SmsMessage.objects.get()
    assert msg.sent_count == 1 and msg.sender_id == admin.id
    assert "علی" in msg.body and reg.tracking_code in msg.body
    assert msg.recipients.get().phone == "09123456789"
    assert reg.sms_sent == ["registered"]
    # ارسال دوباره‌ی همان رویداد برای همان ثبت‌نام تکراری نیست
    from webui import seminar_sms
    assert seminar_sms.send_event(reg.pk, "registered") is False
    assert SmsMessage.objects.count() == 1


def test_no_sms_when_disabled_or_event_off(settings, tmp_path, django_capture_on_commit_callbacks):
    from platform_core.models import SmsMessage
    settings.MEDIA_ROOT = tmp_path
    _use_console_sms(settings)
    admin = _user(User.Role.TECH_ADMIN, "sa4@x.ir")
    s = _make_seminar(admin, paid=False)  # پیامک خودکار هیچ‌وقت تنظیم نشده: پیامک پیش‌فرض «ثبت‌نام انجام شد» می‌رود
    with django_capture_on_commit_callbacks(execute=True):
        Client().post(f"/seminars/{s.id}/register", {"f_0": "علی", "f_1": "09123456789", **_ident(1)})
    assert SmsMessage.objects.count() == 1
    SmsMessage.objects.all().delete()
    s2 = _sms_seminar(admin, approved={"on": True, "text": "تأیید شد"})  # فقط «تأیید» روشن است
    with django_capture_on_commit_callbacks(execute=True):
        Client().post(f"/seminars/{s2.id}/register", {"f_0": "رضا", "f_1": "09123456780", **_ident(2)})
    assert SmsMessage.objects.count() == 0


def test_registration_survives_sms_failure(settings, tmp_path, django_capture_on_commit_callbacks):
    from platform_core.models import SmsMessage
    settings.MEDIA_ROOT = tmp_path
    settings.SMS_PROVIDER = ""  # سرویس تنظیم نشده
    admin = _user(User.Role.TECH_ADMIN, "sa5@x.ir")
    s = _sms_seminar(admin, registered={"on": True, "text": "ثبت‌نام شد"})
    with django_capture_on_commit_callbacks(execute=True):
        r = Client().post(f"/seminars/{s.id}/register", {"f_0": "علی", "f_1": "09123456789", **_ident(1)})
    assert r.status_code == 302 and SeminarRegistration.objects.count() == 1
    msg = SmsMessage.objects.get()
    assert msg.sent_count == 0 and msg.failed_count == 1
    assert SeminarRegistration.objects.get().sms_sent == []  # بعداً قابل تلاش دوباره


def test_approval_sends_sms_only_on_transition(settings, tmp_path, django_capture_on_commit_callbacks):
    from platform_core.models import SmsMessage
    settings.MEDIA_ROOT = tmp_path
    _use_console_sms(settings)
    admin = _user(User.Role.TECH_ADMIN, "sa6@x.ir")
    s = _sms_seminar(admin, paid=True, approved={"on": True, "text": "فیش شما تأیید شد. {code}"})
    Client().post(f"/seminars/{s.id}/register", {"f_0": "علی", "f_1": "09123456789", "receipt": _png(), **_ident()})
    reg = SeminarRegistration.objects.get()
    cl = _login(admin)
    with django_capture_on_commit_callbacks(execute=True):
        cl.post(f"/seminars/registrations/{reg.id}/status", {"status": "approved"})
    assert SmsMessage.objects.count() == 1
    with django_capture_on_commit_callbacks(execute=True):
        cl.post(f"/seminars/registrations/{reg.id}/status", {"status": "approved"})  # بدون تغییر وضعیت
    assert SmsMessage.objects.count() == 1


def test_render_text_variables_and_unknown_braces(settings, tmp_path):
    from webui import seminar_sms
    admin = _user(User.Role.TECH_ADMIN, "sa7@x.ir")
    s = _make_seminar(admin, paid=False)
    reg = SeminarRegistration.objects.create(seminar=s, answers=[{"label": "نام", "value": "مریم"}], phone="09123456789")
    out = seminar_sms.render_text("{name} | {title} | {code} | {x} | {link}", reg, "https://e.ir/t")
    assert out == f"مریم | س | {reg.tracking_code} | {{x}} | https://e.ir/t"


def test_exam_done_event_sends_once(settings, tmp_path):
    from platform_core.models import SmsMessage
    from webui import seminar_sms
    settings.MEDIA_ROOT = tmp_path
    _use_console_sms(settings)
    admin = _user(User.Role.TECH_ADMIN, "sa8@x.ir")
    s = _sms_seminar(admin, exam_done={"on": True, "text": "آزمون {title} ثبت شد."})
    reg = SeminarRegistration.objects.create(seminar=s, answers=[{"label": "نام", "value": "علی"}], phone="09123456789", status="approved")
    assert seminar_sms.send_event(reg.pk, "exam_done") is True
    assert seminar_sms.send_event(reg.pk, "exam_done") is False
    assert SmsMessage.objects.count() == 1


# ───────── نتایج سمینار فقط برای دارندگان دسترسی ─────────
def test_results_only_for_seminar_access_holders():
    from platform_core.models import Test
    admin = _user(User.Role.TECH_ADMIN, "rs0@x.ir")
    holder = _user(User.Role.COUNSELOR, "rs1@x.ir")
    plain = _user(User.Role.COUNSELOR, "rs2@x.ir")
    UserProfile.objects.update_or_create(user=holder, defaults={"seminar_access": True})
    t = Test.objects.create(code="T-RES", title="آزمون")
    mine = _make_seminar(holder, paid=False, test=t)
    theirs = _make_seminar(admin, paid=False, test=t)
    # مشاور بدون دسترسی: نه صفحه، نه لینک
    pc = _login(plain)
    assert pc.get("/seminars/results").status_code == 403
    assert pc.get(f"/seminars/{mine.id}/results").status_code == 403
    assert "/seminars/results" not in pc.get("/counselor/home").content.decode()
    # دارندهٔ دسترسی: لینک هست و فقط سمینار خودش را می‌بیند
    hc = _login(holder)
    assert "/seminars/results" in hc.get("/counselor/home").content.decode()
    assert hc.get("/seminars/results").status_code == 200
    assert hc.get(f"/seminars/{mine.id}/results").status_code == 200
    assert hc.get(f"/seminars/{theirs.id}/results").status_code == 404
    # مدیر فنی همه را می‌بیند
    ac = _login(admin)
    assert ac.get(f"/seminars/{mine.id}/results").status_code == 200
    assert ac.get(f"/seminars/{theirs.id}/results").status_code == 200


def test_paid_registration_receipt_required_when_ticked(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    admin = _user(User.Role.TECH_ADMIN, "p2@x.ir")
    s = _make_seminar(admin, paid=True, receipt_required=True)
    cl = Client()
    data = {"f_0": "علی", "f_1": "09123456789", **_ident()}
    r = cl.post(f"/seminars/{s.id}/register", data)
    assert r.status_code == 200 and not SeminarRegistration.objects.exists()
    r = cl.post(f"/seminars/{s.id}/register", {**data, "receipt": _png()})
    assert r.status_code == 302 and SeminarRegistration.objects.get().receipt


def test_extra_phones_saved_normalized_and_validated():
    admin = _user(User.Role.TECH_ADMIN, "sx1@x.ir")
    cl = _login(admin)
    ok = cl.post("/seminars/new", _sms_post(sms_extra_phones="09121111111\n+989122222222, ۰۹۱۲۱۱۱۱۱۱۱"))
    assert ok.status_code == 302
    assert Seminar.objects.get().sms_auto["extra_phones"] == ["09121111111", "09122222222"]  # نرمال و بدون تکرار
    bad = cl.post("/seminars/new", _sms_post(sms_extra_phones="09121111111\nabc123"))
    assert bad.status_code == 200 and Seminar.objects.count() == 1
    assert "abc123" in bad.content.decode()


def test_extra_phones_receive_auto_sms_once(settings, tmp_path, django_capture_on_commit_callbacks):
    from platform_core.models import SmsMessage, SmsRecipient
    from webui import seminar_sms
    settings.MEDIA_ROOT = tmp_path
    _use_console_sms(settings)
    admin = _user(User.Role.TECH_ADMIN, "sx2@x.ir")
    events = {k: {"on": False, "text": ""} for k in ("registered", "approved", "exam_done")}
    events["registered"] = {"on": True, "text": "ثبت‌نام {name} انجام شد"}
    s = _make_seminar(admin, paid=False, sms_auto={
        "enabled": True, "events": events,
        "extra_phones": ["09121111111", "09123456789"]})  # شمارهٔ دوم همان ثبت‌نام‌کننده است
    with django_capture_on_commit_callbacks(execute=True):
        Client().post(f"/seminars/{s.id}/register", {"f_0": "علی", "f_1": "09123456789", **_ident(1)})
    phones = sorted(SmsRecipient.objects.values_list("phone", flat=True))
    assert phones == ["09121111111", "09123456789"]  # ثبت‌نام‌کننده فقط یک بار
    reg = SeminarRegistration.objects.get()
    assert reg.sms_sent == ["registered", "registered+extra"]
    assert seminar_sms.send_event(reg.pk, "registered") is False
    assert SmsMessage.objects.count() == 2



# ───── سؤال چندگزینه‌ای (radio / checkbox) در طراحی فرم ─────
def _choice_post(fields):
    import json
    return {**_post(), "form_fields_json": json.dumps(fields, ensure_ascii=False)}


def _choice_fields():
    return [
        {"label": "رشته", "type": "radio", "required": False, "help": "", "options": ["ریاضی", "تجربی", "انسانی"]},
        {"label": "علاقه‌مندی‌ها", "type": "checkbox", "required": False, "help": "", "options": ["مشاوره", "برنامه‌ریزی", "آزمون"]},
    ]


def test_designer_saves_radio_and_checkbox_fields():
    admin = _user(User.Role.TECH_ADMIN, "mc1@x.ir")
    cl = _login(admin)
    assert cl.post("/seminars/new", _choice_post(_choice_fields())).status_code == 302
    s = Seminar.objects.get()
    assert [(f["type"], f["options"]) for f in s.form_fields] == [
        ("radio", ["ریاضی", "تجربی", "انسانی"]), ("checkbox", ["مشاوره", "برنامه‌ریزی", "آزمون"])]
    # صفحهٔ طراحی فرم هر دو نوع را در فهرست نوع فیلد دارد
    page = cl.get(f"/seminars/{s.id}/edit").content.decode()
    assert 'value="radio"' in page and 'value="checkbox"' in page


def test_designer_rejects_bad_choice_fields():
    admin = _user(User.Role.TECH_ADMIN, "mc2@x.ir")
    cl = _login(admin)
    one = [{"label": "q", "type": "radio", "options": ["فقط یکی"]}]
    dup = [{"label": "q", "type": "checkbox", "options": ["الف", "الف"]}]
    none = [{"label": "q", "type": "radio", "options": []}]
    for bad in (one, dup, none):
        assert cl.post("/seminars/new", _choice_post(bad)).status_code == 200
    assert Seminar.objects.count() == 0


def test_register_page_renders_radio_and_checkbox():
    admin = _user(User.Role.TECH_ADMIN, "mc3@x.ir")
    s = _make_seminar(admin, paid=False)
    Seminar.objects.filter(pk=s.pk).update(form_fields=_choice_fields())
    page = Client().get(f"/seminars/{s.id}/register").content.decode()
    assert page.count('type="radio" name="f_0"') == 3
    assert page.count('type="checkbox" name="f_1"') == 3


def test_register_stores_single_and_multiple_choice_answers():
    admin = _user(User.Role.TECH_ADMIN, "mc4@x.ir")
    s = _make_seminar(admin, paid=False)
    Seminar.objects.filter(pk=s.pk).update(form_fields=_choice_fields())
    anon = Client()
    # گزینهٔ نامعتبر رد می‌شود
    assert anon.post(f"/seminars/{s.id}/register", {**_ident(7), "f_0": "هنر"}).status_code == 200
    assert anon.post(f"/seminars/{s.id}/register", {**_ident(7), "f_1": ["آزمون", "نامعتبر"]}).status_code == 200
    assert s.registrations.count() == 0
    # چند گزینه‌ای با ترتیب گزینه‌ها ذخیره می‌شود
    r = anon.post(f"/seminars/{s.id}/register", {**_ident(7), "f_0": "تجربی", "f_1": ["آزمون", "مشاوره"]})
    assert r.status_code == 302
    reg = s.registrations.get()
    assert [a["value"] for a in reg.answers] == ["تجربی", "مشاوره، آزمون"]


def test_unanswered_choice_questions_are_allowed():
    admin = _user(User.Role.TECH_ADMIN, "mc5@x.ir")
    s = _make_seminar(admin, paid=False)
    Seminar.objects.filter(pk=s.pk).update(form_fields=_choice_fields())
    assert Client().post(f"/seminars/{s.id}/register", _ident(8)).status_code == 302
    assert [a["value"] for a in s.registrations.get().answers] == ["", ""]


# ───── کادر «دلیل/توضیح» برای سؤال‌های چندگزینه‌ای ─────
def _why_seminar(admin, **fu):
    import datetime
    followup = {"enabled": True, "triggers": ["بله"], "prompt": "چرا؟", "required": True, **fu}
    return Seminar.objects.create(
        title="س", description="د", speaker="م", grades="دهم", event_date=datetime.date.today() + datetime.timedelta(days=10),
        start_time=datetime.time(15), end_time=datetime.time(17), location="x", capacity=50, status="published",
        form_fields=[{"label": "قبلاً شرکت کرده‌اید؟", "type": "radio", "required": True, "help": "", "options": ["بله", "خیر"], "items": [], "followup": followup},
                     {"label": "بدون دلیل", "type": "radio", "required": False, "help": "", "options": ["الف", "ب"], "items": []}],
        created_by=admin)


def test_followup_saved_and_cleaned_by_builder():
    import json
    admin = _user(User.Role.TECH_ADMIN, "w0@x.ir")
    fields = [
        {"label": "q1", "type": "radio", "options": ["بله", "خیر"], "followup": {"enabled": True, "triggers": ["بله", "نامعتبر"], "prompt": "", "required": False}},
        {"label": "q2", "type": "select", "options": ["الف"], "followup": {"enabled": True, "triggers": []}},
        {"label": "q3", "type": "short_text", "options": [], "followup": {"enabled": True, "triggers": ["x"]}},
    ]
    r = _login(admin).post("/seminars/new", {**_post(), "form_fields_json": json.dumps(fields)})
    assert r.status_code == 302
    f1, f2, f3 = Seminar.objects.get().form_fields
    assert f1["followup"] == {"enabled": True, "triggers": ["بله"], "prompt": "لطفاً دلیل خود را بنویسید", "required": False}
    assert "followup" not in f2 and "followup" not in f3  # بدون گزینهٔ محرک / نوع غیرچندگزینه‌ای


def test_followup_required_when_trigger_picked(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    s = _why_seminar(_user(User.Role.TECH_ADMIN, "w1@x.ir"))
    cl = Client()
    page = cl.get(f"/seminars/{s.id}/register").content.decode()
    assert "data-why" in page and page.count("data-why-triggers") == 1  # فقط سؤالِ دارای تنظیم
    r = cl.post(f"/seminars/{s.id}/register", {"f_0": "بله", **_ident()})
    assert r.status_code == 200 and SeminarRegistration.objects.count() == 0
    assert "نوشتن توضیح" in r.content.decode()
    r = cl.post(f"/seminars/{s.id}/register", {"f_0": "بله", "f_0_why": "چون سال پیش بودم", **_ident()})
    assert r.status_code == 302
    reg = SeminarRegistration.objects.get()
    assert reg.answers[0] == {"label": "قبلاً شرکت کرده‌اید؟", "value": "بله", "detail": "چون سال پیش بودم"}


def test_followup_ignored_for_other_option_and_other_fields(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    s = _why_seminar(_user(User.Role.TECH_ADMIN, "w2@x.ir"))
    r = Client().post(f"/seminars/{s.id}/register", {"f_0": "خیر", "f_0_why": "نباید ذخیره شود", "f_1": "الف", "f_1_why": "x", **_ident()})
    assert r.status_code == 302
    reg = SeminarRegistration.objects.get()
    assert all("detail" not in a for a in reg.answers)


def test_followup_optional_and_too_long(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    s = _why_seminar(_user(User.Role.TECH_ADMIN, "w3@x.ir"), required=False)
    cl = Client()
    assert cl.post(f"/seminars/{s.id}/register", {"f_0": "بله", "f_0_why": "ا" * 501, **_ident(1)}).status_code == 200
    assert cl.post(f"/seminars/{s.id}/register", {"f_0": "بله", **_ident(2)}).status_code == 302  # اختیاری: خالی هم می‌شود
    admin = _user(User.Role.TECH_ADMIN, "w4@x.ir")
    assert cl.post(f"/seminars/{s.id}/register", {"f_0": "بله", "f_0_why": "دلیل من", **_ident(3)}).status_code == 302
    r = _login(admin).get(f"/seminars/{s.id}/registrations")
    assert "بله — دلیل من" in r.content.decode()
