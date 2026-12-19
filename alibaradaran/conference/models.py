"""همایش‌ها: همهٔ داده‌های اختصاصی همایش (ثبت‌نام‌ها، اطلاعات تکمیلی) در جدول‌های همین ماژول و فایل‌ها در MEDIA_ROOT/conference نگهداری می‌شود.
رکورد اصلی رویداد همان Seminar با kind=conference است تا فرم ساخت و مدیریت یکسان بماند."""
import secrets

from django.conf import settings
from django.db import models


def new_reg_number() -> str:
    return str(secrets.randbelow(9_000_000_000) + 1_000_000_000)  # ۱۰ رقم


def new_token() -> str:
    return secrets.token_urlsafe(24)  # ۳۲ نویسهٔ غیرقابل‌حدس؛ داخل QR قرار می‌گیرد


class ConferenceInfo(models.Model):
    seminar = models.OneToOneField("platform_core.Seminar", on_delete=models.CASCADE, related_name="conference_info")
    address = models.CharField(max_length=300, blank=True)
    extra = models.CharField(max_length=300, blank=True, help_text="Any other info printed on the ticket")

    def __str__(self):
        return f"info:{self.seminar_id}"


class ConferenceRegistration(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "در انتظار تأیید"
        APPROVED = "approved", "تأییدشده"
        REJECTED = "rejected", "ردشده"

    GRADES = ["دهم", "یازدهم", "دوازدهم"]
    FIELDS = ["علوم تجربی", "ریاضی", "انسانی", "هنر"]

    seminar = models.ForeignKey("platform_core.Seminar", on_delete=models.CASCADE, related_name="conference_registrations")
    full_name = models.CharField(max_length=120)
    phone = models.CharField(max_length=11)
    grade = models.CharField(max_length=20)
    field = models.CharField(max_length=30)
    city = models.CharField(max_length=80, blank=True)
    companions = models.PositiveSmallIntegerField(default=1, help_text="Accompanying people, excluding the student")
    reg_number = models.CharField(max_length=12, unique=True, default=new_reg_number)
    token = models.CharField(max_length=64, unique=True, default=new_token)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    group = models.CharField(max_length=32, blank=True, db_index=True, help_text="Same value for people registered together in one order")
    discount_code = models.CharField(max_length=80, blank=True)
    discount_percent = models.PositiveSmallIntegerField(default=0)
    price = models.PositiveBigIntegerField(default=0, help_text="Toman, this person, after discount")
    # پرداخت: یک فیش و یک وضعیت برای کل سفارش (همهٔ ردیف‌های هم‌گروه)؛ فیش و بلیط/QR فقط روی ردیف اصلی (is_lead) است
    is_lead = models.BooleanField(default=True, help_text="First person of the order; owns the ticket/QR and the receipt")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    receipt = models.CharField(max_length=120, blank=True, help_text="File name inside MEDIA_ROOT/seminars/receipts")
    sms_sent_at = models.DateTimeField(null=True, blank=True, help_text="When the registration SMS (ticket link) was sent; set on the lead row")
    sms_sent = models.JSONField(default=list, blank=True, help_text="Auto-SMS events already sent for this order (lead row): registered / approved (+extra)")
    extra_answers = models.JSONField(default=list, blank=True, help_text="[{label, value}] answers to organizer-defined extra fields")
    checked_in_at = models.DateTimeField(null=True, blank=True)
    checked_in_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["seminar", "phone", "full_name"], name="conf_seminar_phone_name_idx")]

    @property
    def order_rows(self):
        """همهٔ افراد همین سفارش (شامل خودش)، به ترتیب ثبت."""
        if not self.group:
            return [self]
        return list(ConferenceRegistration.objects.filter(group=self.group).order_by("id"))

    @property
    def lead(self):
        if self.is_lead or not self.group:
            return self
        return ConferenceRegistration.objects.filter(group=self.group, is_lead=True).order_by("id").first() or self

    def __str__(self):
        return f"{self.reg_number} {self.full_name}"
