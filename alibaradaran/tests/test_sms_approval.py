import os
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import pytest
from django.core.cache import cache
from django.test import Client

from platform_core.models import (
    CounselorStudentRelation, Notification, Organization, SmsMessage, SmsRecipient, StudentProfile, User, UserProfile,
)

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _sms_settings(settings):
    settings.SMS_PROVIDER = "console"
    settings.SMS_MAX_SENDS_PER_HOUR = 50
    cache.clear()
    yield
    cache.clear()


def _org():
    return Organization.objects.get_or_create(slug="o", defaults={"name": "o"})[0]


def _user(role, email):
    return User.objects.create_user(email=email, password="pass12345", name=email.split("@")[0], role=role, organization=_org())


def _login(user):
    c = Client()
    c.force_login(user)
    return c


def _student(counselor, phone):
    u = User.objects.create_user(email=phone, password="pass12345", name=f"S{phone[-4:]}", role=User.Role.STUDENT, organization=_org())
    sp = StudentProfile.objects.create(user=u, organization=_org(), student_code=f"STU-{u.id:05d}")
    CounselorStudentRelation.objects.create(organization=_org(), counselor=counselor, student=sp)
    return sp


def _setup():
    approver = _user(User.Role.COUNSELOR, "ap@x.ir")
    UserProfile.objects.update_or_create(user=approver, defaults={"panel": "alt"})
    sender = _user(User.Role.COUNSELOR, "sd@x.ir")
    UserProfile.objects.update_or_create(user=sender, defaults={"sms_access": True})
    sp = _student(sender, "09121110001")
    return approver, sender, sp


def _send(client, sp, body="سلام"):
    return client.post("/sms/send", {"body": body, "audience": "selected", "recipients": [str(sp.id)]})


def test_counselor_sms_waits_for_approval_then_is_sent_on_approve():
    approver, sender, sp = _setup()
    r = _send(_login(sender), sp)
    assert r.status_code == 302
    msg = SmsMessage.objects.get()
    assert msg.approval_status == "pending" and msg.sent_count == 0
    assert msg.recipients.get().status == SmsRecipient.Status.PENDING
    assert Notification.objects.filter(recipient=approver, kind="SMS_APPROVAL").exists()
    # خود فرستنده نمی‌تواند تأیید کند
    assert _login(sender).post(f"/sms/{msg.id}/approve").status_code == 403
    assert _login(approver).post(f"/sms/{msg.id}/approve").status_code == 302
    msg.refresh_from_db()
    assert msg.approval_status == "approved" and msg.approved_by_id == approver.id
    assert msg.sent_count == 1 and msg.recipients.get().status == SmsRecipient.Status.SENT
    assert Notification.objects.filter(recipient=sender, kind="SMS_DECISION").exists()
    # تأیید دوباره، ارسال دوباره نمی‌سازد
    _login(approver).post(f"/sms/{msg.id}/approve")
    msg.refresh_from_db()
    assert msg.sent_count == 1


def test_reject_sends_nothing():
    approver, sender, sp = _setup()
    _send(_login(sender), sp)
    msg = SmsMessage.objects.get()
    _login(approver).post(f"/sms/{msg.id}/reject", {"reason": "متن مناسب نیست"})
    msg.refresh_from_db()
    assert msg.approval_status == "rejected" and msg.sent_count == 0 and msg.reject_reason == "متن مناسب نیست"
    assert msg.recipients.get().status == SmsRecipient.Status.FAILED
    assert _login(approver).post(f"/sms/{msg.id}/approve").status_code == 302
    msg.refresh_from_db()
    assert msg.approval_status == "rejected"


def test_only_approver_or_admin_can_decide_and_see_queue():
    approver, sender, sp = _setup()
    _send(_login(sender), sp)
    msg = SmsMessage.objects.get()
    other = _user(User.Role.COUNSELOR, "ot@x.ir")
    assert _login(other).get("/sms/approvals").status_code == 403
    assert _login(sender).get("/sms/approvals").status_code == 403
    assert _login(other).post(f"/sms/{msg.id}/approve").status_code == 403
    assert _login(approver).get("/sms/approvals").status_code == 200
    assert _login(approver).get(f"/sms/history/{msg.id}").status_code == 200


def test_admin_and_approver_send_directly_and_no_approver_means_direct():
    approver, sender, sp = _setup()
    admin = _user(User.Role.TECH_ADMIN, "ad@x.ir")
    assert _send(_login(admin), sp, "الف").status_code == 302
    assert SmsMessage.objects.get(body="الف").approval_status == ""
    # بدون تأییدکنندهٔ فعال، ارسال مشاور مستقیم است
    UserProfile.objects.filter(user=approver).update(panel="")
    cache.clear()
    _send(_login(sender), sp, "ب")
    assert SmsMessage.objects.get(body="ب").approval_status == ""


def test_admin_clears_history_but_keeps_pending():
    approver, sender, sp = _setup()
    admin = _user(User.Role.TECH_ADMIN, "ad2@x.ir")
    _send(_login(admin), sp, "یک")
    cache.clear()
    _send(_login(sender), sp, "دو")  # pending
    assert SmsMessage.objects.count() == 2
    assert _login(sender).post("/sms/history/clear").status_code == 403
    assert _login(approver).post("/sms/history/clear").status_code == 403
    assert _login(admin).post("/sms/history/clear").status_code == 302
    assert list(SmsMessage.objects.values_list("approval_status", flat=True)) == ["pending"]
    assert SmsRecipient.objects.filter(message__body="یک").count() == 0
