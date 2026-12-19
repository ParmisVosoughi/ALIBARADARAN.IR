import os
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import pytest
from django.core.cache import cache
from django.test import Client

from platform_core.models import (
    AuditEvent, CounselorStudentRelation, Organization, SmsMessage, SmsRecipient, StudentProfile, User, UserProfile,
)

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _sms_settings(settings):
    settings.SMS_PROVIDER = "console"
    settings.SMS_MAX_SENDS_PER_HOUR = 50
    cache.clear()  # کلیدهای محدودیت نرخ/ارسال تکراری بین تست‌ها نماند
    yield
    cache.clear()


def _org():
    org, _ = Organization.objects.get_or_create(slug="o", defaults={"name": "o"})
    return org


def _user(role, email):
    return User.objects.create_user(email=email, password="pass12345", name=email.split("@")[0], role=role, organization=_org())


def _login(user):
    client = Client()
    client.force_login(user)
    return client


def _student(counselor, phone, name=None):
    user = User.objects.create_user(email=phone, password="pass12345", name=name or f"S{phone[-4:]}", role=User.Role.STUDENT, organization=_org())
    profile = StudentProfile.objects.create(user=user, organization=_org(), student_code=f"STU-{user.id:05d}")
    if counselor is not None:
        CounselorStudentRelation.objects.create(organization=_org(), counselor=counselor, student=profile)
    return profile


def _grant(user, enabled=True):
    UserProfile.objects.update_or_create(user=user, defaults={"sms_access": enabled})


# ───────────────────────── دسترسی ─────────────────────────
def test_counselor_needs_access_and_students_never_get_in():
    c = _user(User.Role.COUNSELOR, "c@x.ir")
    cl = _login(c)
    assert cl.get("/sms").status_code == 403
    assert cl.get("/sms/history").status_code == 403
    assert cl.post("/sms/send", {"body": "x", "audience": "all"}).status_code == 403
    _grant(c)
    assert cl.get("/sms").status_code == 200
    assert cl.get("/sms/history").status_code == 200
    s = _user(User.Role.STUDENT, "09120000000")
    assert _login(s).get("/sms").status_code == 403


def test_supervisor_without_flag_denied_with_flag_allowed():
    sup = _user(User.Role.SUPERVISOR, "s@x.ir")
    assert _login(sup).get("/sms").status_code == 403
    _grant(sup)
    assert _login(sup).get("/sms").status_code == 200


def test_admin_always_has_access_and_can_grant_and_revoke():
    admin = _user(User.Role.TECH_ADMIN, "a@x.ir")
    c = _user(User.Role.COUNSELOR, "c@x.ir")
    assert _login(admin).get("/sms").status_code == 200
    assert _login(admin).post(f"/users/{c.id}/set-sms-access", {"sms_access": "on"}).status_code == 302
    assert UserProfile.objects.get(user=c).sms_access is True
    assert _login(c).get("/sms").status_code == 200
    assert _login(admin).post(f"/users/{c.id}/set-sms-access", {}).status_code == 302
    assert UserProfile.objects.get(user=c).sms_access is False
    assert _login(c).get("/sms").status_code == 403
    assert AuditEvent.objects.filter(action="user.sms_access_changed").count() == 2


def test_counselor_cannot_grant_access_to_self_or_others():
    c1, c2 = _user(User.Role.COUNSELOR, "c1@x.ir"), _user(User.Role.COUNSELOR, "c2@x.ir")
    _grant(c1)
    assert _login(c1).post(f"/users/{c1.id}/set-sms-access", {"sms_access": "on"}).status_code == 403
    assert _login(c1).post(f"/users/{c2.id}/set-sms-access", {"sms_access": "on"}).status_code == 403
    assert not UserProfile.objects.filter(user=c2, sms_access=True).exists()


def test_set_access_only_for_counselor_or_supervisor_targets():
    admin = _user(User.Role.TECH_ADMIN, "a@x.ir")
    s = _user(User.Role.STUDENT, "09120000000")
    assert _login(admin).post(f"/users/{s.id}/set-sms-access", {"sms_access": "on"}).status_code == 404


def test_nav_link_only_for_users_with_access():
    c = _user(User.Role.COUNSELOR, "c@x.ir")
    assert 'href="/sms"' not in _login(c).get("/counselor").content.decode()
    _grant(c)
    assert 'href="/sms"' in _login(c).get("/counselor").content.decode()


# ───────────────────────── ارسال ─────────────────────────
def test_counselor_sends_to_own_students_only():
    c1, c2 = _user(User.Role.COUNSELOR, "c1@x.ir"), _user(User.Role.COUNSELOR, "c2@x.ir")
    _grant(c1)
    mine = [_student(c1, "09120000001"), _student(c1, "09120000002")]
    foreign = _student(c2, "09120000003")
    resp = _login(c1).post("/sms/send", {
        "body": "جلسهٔ فردا ساعت ۱۶", "audience": "selected",
        "recipients": [str(mine[0].id), str(mine[1].id), str(foreign.id)],  # شناسهٔ دانش‌آموز مشاور دیگر باید نادیده گرفته شود
    })
    assert resp.status_code == 302
    msg = SmsMessage.objects.get()
    assert msg.sender_id == c1.id and msg.provider == "console"
    assert (msg.total_count, msg.sent_count, msg.failed_count) == (2, 2, 0)
    assert set(msg.recipients.values_list("phone", flat=True)) == {"09120000001", "09120000002"}
    assert resp["Location"] == f"/sms/history/{msg.id}"


def test_audience_all_means_all_of_my_students_only():
    c1, c2 = _user(User.Role.COUNSELOR, "c1@x.ir"), _user(User.Role.COUNSELOR, "c2@x.ir")
    _grant(c1)
    _student(c1, "09120000001")
    _student(c1, "09120000002")
    _student(c2, "09120000003")
    _login(c1).post("/sms/send", {"body": "سلام", "audience": "all"})
    assert SmsMessage.objects.get().total_count == 2


def test_admin_can_send_by_counselor_and_to_everyone():
    admin = _user(User.Role.TECH_ADMIN, "a@x.ir")
    c1, c2 = _user(User.Role.COUNSELOR, "c1@x.ir"), _user(User.Role.COUNSELOR, "c2@x.ir")
    _student(c1, "09120000001")
    _student(c2, "09120000002")
    _student(c2, "09120000003")
    cl = _login(admin)
    cl.post("/sms/send", {"body": "الف", "audience": "counselor", "counselor_id": str(c2.id)})
    assert SmsMessage.objects.get(body="الف").total_count == 2
    cl.post("/sms/send", {"body": "ب", "audience": "all"})
    assert SmsMessage.objects.get(body="ب").total_count == 3


def test_plain_counselor_cannot_use_counselor_audience():
    c1, c2 = _user(User.Role.COUNSELOR, "c1@x.ir"), _user(User.Role.COUNSELOR, "c2@x.ir")
    _grant(c1)
    _student(c2, "09120000003")
    _login(c1).post("/sms/send", {"body": "x", "audience": "counselor", "counselor_id": str(c2.id)})
    assert not SmsMessage.objects.exists()


def test_invalid_phone_and_disabled_students():
    c = _user(User.Role.COUNSELOR, "c@x.ir")
    _grant(c)
    ok = _student(c, "09120000001")
    bad = _student(c, "09120000002")
    User.objects.filter(pk=bad.user_id).update(email="not-a-phone@x.ir")  # حساب قدیمی با ایمیل
    off = _student(c, "09120000004")
    User.objects.filter(pk=off.user_id).update(is_disabled=True)
    _login(c).post("/sms/send", {"body": "سلام", "audience": "all"})
    msg = SmsMessage.objects.get()
    assert (msg.total_count, msg.sent_count, msg.failed_count) == (2, 1, 1)  # غیرفعال‌شده اصلاً در فهرست نیست
    failed = msg.recipients.get(status=SmsRecipient.Status.FAILED)
    assert failed.student_id == bad.user_id and "معتبر" in failed.error
    assert msg.recipients.get(status=SmsRecipient.Status.SENT).student_id == ok.user_id


def test_validation_errors_send_nothing_and_keep_text():
    c = _user(User.Role.COUNSELOR, "c@x.ir")
    _grant(c)
    _student(c, "09120000001")
    cl = _login(c)
    assert cl.post("/sms/send", {"body": "   ", "audience": "all"}).status_code == 200
    assert cl.post("/sms/send", {"body": "x", "audience": "selected"}).status_code == 200
    long = cl.post("/sms/send", {"body": "س" * 501, "audience": "all"})
    assert long.status_code == 200 and "بیش از حد طولانی" in long.content.decode()
    kept = cl.post("/sms/send", {"body": "این متن نباید گم شود", "audience": "selected"})
    assert "این متن نباید گم شود" in kept.content.decode()
    assert not SmsMessage.objects.exists()


def test_unconfigured_provider_refuses(settings):
    settings.SMS_PROVIDER = ""
    c = _user(User.Role.COUNSELOR, "c@x.ir")
    _grant(c)
    _student(c, "09120000001")
    resp = _login(c).post("/sms/send", {"body": "سلام", "audience": "all"})
    assert resp.status_code == 200 and not SmsMessage.objects.exists()
    assert "غیرفعال" in _login(c).get("/sms").content.decode()


def test_duplicate_submit_and_rate_limit(settings):
    settings.SMS_MAX_SENDS_PER_HOUR = 2
    c = _user(User.Role.COUNSELOR, "c@x.ir")
    _grant(c)
    _student(c, "09120000001")
    cl = _login(c)
    cl.post("/sms/send", {"body": "یک", "audience": "all"})
    cl.post("/sms/send", {"body": "یک", "audience": "all"})  # دابل‌کلیک
    assert SmsMessage.objects.count() == 1
    cl.post("/sms/send", {"body": "دو", "audience": "all"})
    cl.post("/sms/send", {"body": "سه", "audience": "all"})  # سقف ساعتی
    assert SmsMessage.objects.count() == 2


def test_recipient_cap(settings):
    settings.SMS_MAX_RECIPIENTS_PER_SEND = 1
    c = _user(User.Role.COUNSELOR, "c@x.ir")
    _grant(c)
    _student(c, "09120000001")
    _student(c, "09120000002")
    _login(c).post("/sms/send", {"body": "x", "audience": "all"})
    assert not SmsMessage.objects.exists()


def test_audit_event_has_counters_but_never_the_text():
    c = _user(User.Role.COUNSELOR, "c@x.ir")
    _grant(c)
    _student(c, "09120000001")
    _login(c).post("/sms/send", {"body": "متن محرمانهٔ پیامک", "audience": "all"})
    event = AuditEvent.objects.get(action="sms.sent")
    assert event.metadata["sent"] == 1 and "متن محرمانه" not in str(event.metadata)


def test_recipient_rows_snapshot_name_and_phone():
    """نام و شماره در خود ردیف ذخیره می‌شود تا با تغییر/حذف حساب، سابقه معنا داشته باشد."""
    c = _user(User.Role.COUNSELOR, "c@x.ir")
    _grant(c)
    s = _student(c, "09120000001", name="علی رضایی")
    _login(c).post("/sms/send", {"body": "سلام", "audience": "all"})
    rec = SmsMessage.objects.get().recipients.get()
    assert (rec.student_id, rec.name, rec.phone) == (s.user_id, "علی رضایی", "09120000001")


# ───────────────────────── سابقه ─────────────────────────
def test_history_scoping_and_detail_404():
    admin = _user(User.Role.TECH_ADMIN, "a@x.ir")
    c1, c2 = _user(User.Role.COUNSELOR, "c1@x.ir"), _user(User.Role.COUNSELOR, "c2@x.ir")
    _grant(c1)
    _grant(c2)
    _student(c1, "09120000001")
    _student(c2, "09120000002")
    _login(c1).post("/sms/send", {"body": "پیام-یک", "audience": "all"})
    _login(c2).post("/sms/send", {"body": "پیام-دو", "audience": "all"})
    m1, m2 = SmsMessage.objects.get(body="پیام-یک"), SmsMessage.objects.get(body="پیام-دو")
    page = _login(c1).get("/sms/history").content.decode()
    assert "پیام-یک" in page and "پیام-دو" not in page
    assert _login(c1).get(f"/sms/history/{m1.id}").status_code == 200
    assert _login(c1).get(f"/sms/history/{m2.id}").status_code == 404
    admin_page = _login(admin).get("/sms/history").content.decode()
    assert "پیام-یک" in admin_page and "پیام-دو" in admin_page
    assert _login(admin).get(f"/sms/history/{m2.id}").status_code == 200


def test_panel_lists_only_my_students():
    c1, c2 = _user(User.Role.COUNSELOR, "c1@x.ir"), _user(User.Role.COUNSELOR, "c2@x.ir")
    _grant(c1)
    _student(c1, "09120000001", name="دانش‌آموز-من")
    _student(c2, "09120000002", name="دانش‌آموز-دیگری")
    html = _login(c1).get("/sms").content.decode()
    assert "دانش‌آموز-من" in html and "دانش‌آموز-دیگری" not in html
    assert "09120000002" not in html


def test_status_property():
    m = SmsMessage(total_count=3, sent_count=3, failed_count=0)
    assert m.status == "sent"
    m = SmsMessage(total_count=3, sent_count=1, failed_count=2)
    assert m.status == "partial"
    m = SmsMessage(total_count=3, sent_count=0, failed_count=3)
    assert m.status == "failed"
