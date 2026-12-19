from __future__ import annotations

from django import forms

from platform_core.models import TestItem, TestSubscale, TestVersion


class NewAssessmentForm(forms.Form):
    code = forms.RegexField(
        label="کد یکتای آزمون (اختیاری)",
        regex=r"^[A-Za-z0-9_-]+$",
        max_length=100,
        required=False,
        help_text="اگر خالی بگذارید خودکار ساخته می‌شود. فقط حروف انگلیسی، عدد، خط تیره و زیرخط؛ مانند STUDY_HABITS.",
    )
    title = forms.CharField(label="عنوان آزمون", max_length=300)
    description = forms.CharField(label="توضیح کوتاه برای کارکنان", required=False, widget=forms.Textarea(attrs={"rows": 3}))
    version = forms.RegexField(
        label="شماره نسخه",
        regex=r"^[A-Za-z0-9._-]+$",
        max_length=40,
        initial="1.0",
        required=False,
        help_text="اگر خالی بگذارید 1.0 ثبت می‌شود.",
    )
    source_pages = forms.CharField(label="صفحات منبع", max_length=80, required=False)
    instructions = forms.CharField(label="دستورالعمل نمایش به دانش‌آموز", required=False, widget=forms.Textarea(attrs={"rows": 4}))
    status = forms.ChoiceField(
        label="وضعیت اولیه",
        required=False,
        initial=TestVersion.Status.DRAFT,
        choices=(
            (TestVersion.Status.DRAFT, "پیش‌نویس"),
            (TestVersion.Status.NEEDS_EXPERT_REVIEW, "نیازمند بررسی متخصص"),
        ),
    )
    preset = forms.CharField(label="نوع گزینه‌های پاسخ", required=False, max_length=40)
    bulk_text = forms.CharField(
        label="سؤال‌ها (هر سؤال در یک خط)", required=False, max_length=200000,
        widget=forms.Textarea(attrs={"rows": 8, "placeholder": "هر سؤال را در یک خط بنویسید یا همه را یکجا اینجا بچسبانید…"}),
    )
    student_can_view_result = forms.BooleanField(
        label="نتیجه آزمون برای دانش‌آموز قابل مشاهده باشد",
        required=False,
        initial=False,
        help_text="اگر این گزینه فعال نباشد، دانش‌آموز نتیجه این آزمون را نمی‌بیند و فقط مشاور مجاز آن را می‌بیند.",
    )

    def clean_code(self):
        return (self.cleaned_data.get("code") or "").strip().upper()

    def clean_version(self):
        return (self.cleaned_data.get("version") or "").strip() or "1.0"

    def clean_status(self):
        return self.cleaned_data.get("status") or TestVersion.Status.DRAFT


class AssessmentMetadataForm(forms.Form):
    title = forms.CharField(label="عنوان آزمون", max_length=300)
    description = forms.CharField(label="توضیح کوتاه", required=False, widget=forms.Textarea(attrs={"rows": 3}))
    version = forms.RegexField(label="شماره نسخه", regex=r"^[A-Za-z0-9._-]+$", max_length=40)
    source_pages = forms.CharField(label="صفحات منبع", max_length=80, required=False)
    instructions = forms.CharField(label="دستورالعمل", required=False, widget=forms.Textarea(attrs={"rows": 4}))
    # Publication is a workflow status, not a lock: every status is selectable
    # by an authorized assessment administrator.
    status = forms.ChoiceField(label="وضعیت", choices=TestVersion.Status.choices)
    student_can_view_result = forms.BooleanField(
        label="نتیجه آزمون برای دانش‌آموز قابل مشاهده باشد",
        required=False,
        help_text="اگر این گزینه فعال نباشد، دانش‌آموز نتیجه این آزمون را نمی‌بیند و فقط مشاور مجاز آن را می‌بیند.",
    )


class OptionForm(forms.Form):
    value = forms.CharField(label="مقدار ذخیره‌شونده", max_length=50, help_text="مانند 1 یا always.")
    label = forms.CharField(label="متن گزینه", max_length=300)
    score = forms.IntegerField(label="امتیاز خام")
    order = forms.IntegerField(label="ترتیب نمایش", min_value=1)


class ItemForm(forms.Form):
    number = forms.IntegerField(label="شماره سؤال", min_value=1)
    text = forms.CharField(label="متن سؤال", widget=forms.Textarea(attrs={"rows": 3}))
    required = forms.BooleanField(label="پاسخ اجباری است", required=False, initial=True)
    is_reverse = forms.BooleanField(label="نمره‌گذاری معکوس", required=False)
    source_page = forms.CharField(label="صفحه منبع", max_length=40, required=False)


class SubscaleForm(forms.Form):
    name = forms.CharField(label="نام خرده‌مقیاس", max_length=200)
    code = forms.RegexField(label="کد خرده‌مقیاس", regex=r"^[A-Za-z0-9_-]+$", max_length=100)

    def clean_code(self):
        return self.cleaned_data["code"].strip().upper()


class SubscaleItemForm(forms.Form):
    subscale = forms.ModelChoiceField(label="خرده‌مقیاس", queryset=TestSubscale.objects.none())
    item = forms.ModelMultipleChoiceField(
        label="سؤال",
        queryset=TestItem.objects.none(),
        widget=forms.SelectMultiple(attrs={"size": 8}),
        help_text="برای انتخاب چند سؤال، کلید Ctrl (یا Cmd در مک) را نگه دارید و روی سؤال‌های موردنظر کلیک کنید.",
    )
    def __init__(self, *args, test_version: TestVersion, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["subscale"].queryset = test_version.subscales.order_by("name")
        self.fields["subscale"].label_from_instance = lambda subscale: f"{subscale.name} ({subscale.code})"
        self.fields["item"].queryset = test_version.items.order_by("number")
        self.fields["item"].label_from_instance = lambda item: f"سؤال {item.number}: {item.text[:80]}"


class ScoringRuleForm(forms.Form):
    rule_id = forms.RegexField(label="شناسه قانون", regex=r"^[A-Za-z0-9_-]+$", max_length=100)
    text = forms.CharField(label="شرح دقیق قانون تحلیل", widget=forms.Textarea(attrs={"rows": 3}))
    source_page = forms.CharField(label="صفحه منبع", max_length=40, required=False)

    def clean_rule_id(self):
        return self.cleaned_data["rule_id"].strip().upper()


class InterpretationBandForm(forms.Form):
    min_score = forms.IntegerField(label="حداقل امتیاز (شامل)")
    max_score_exclusive = forms.IntegerField(label="حداکثر امتیاز (غیرشامل)", required=False)
    label = forms.CharField(label="عنوان بازه", max_length=200)
    text = forms.CharField(label="متن تفسیر منبع", required=False, widget=forms.Textarea(attrs={"rows": 3}))
    source_page = forms.CharField(label="صفحه منبع", max_length=40, required=False)

    def clean(self):
        cleaned = super().clean()
        minimum = cleaned.get("min_score")
        maximum = cleaned.get("max_score_exclusive")
        if minimum is not None and maximum is not None and maximum <= minimum:
            self.add_error("max_score_exclusive", "حداکثر غیرشامل باید از حداقل بزرگ‌تر باشد.")
        return cleaned


class AnalysisSettingsForm(forms.Form):
    total_mode = forms.ChoiceField(
        label="روش نمره کل",
        choices=(("sum", "جمع همه سؤال‌ها"), ("none", "نمره کل تولید نشود")),
    )
    scoring_enabled = forms.BooleanField(label="منطق نمره‌گذاری کامل و قابل اجرا است", required=False)
    publication_eligible = forms.BooleanField(label="از نظر منبع آماده ارسال برای تأیید روان‌سنجی است", required=False)
    interpretation_text = forms.CharField(
        label="توضیح عمومی نتیجه بر اساس منبع",
        required=False,
        widget=forms.Textarea(attrs={"rows": 4}),
    )

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("publication_eligible") and not cleaned.get("scoring_enabled"):
            self.add_error("publication_eligible", "آزمون بدون فعال‌بودن منطق نمره‌گذاری نمی‌تواند آماده تأیید باشد.")
        return cleaned


class SubscaleItemWeightForm(forms.Form):
    """Edit the weight and per-subscale reverse-scoring of an existing subscale/question link."""

    weight = forms.IntegerField(label="وزن سؤال در خرده‌مقیاس", min_value=1)
    reverse_mode = forms.ChoiceField(
        label="نمره‌گذاری معکوس در همین خرده‌مقیاس",
        choices=(
            ("inherit", "پیش‌فرض (مطابق تنظیم کلی سؤال)"),
            ("reverse", "معکوس در این خرده‌مقیاس"),
            ("direct", "عادی در این خرده‌مقیاس"),
        ),
        required=False,
        initial="inherit",
        help_text="این تنظیم فقط روی محاسبه این خرده‌مقیاس اثر دارد؛ در خرده‌مقیاس‌های دیگر همین سؤال می‌تواند وضعیت متفاوتی داشته باشد.",
    )

    def clean_reverse_mode(self):
        value = self.cleaned_data.get("reverse_mode") or "inherit"
        return {"inherit": None, "reverse": True, "direct": False}[value]


class VersionStatusForm(forms.Form):
    """Move a version to any workflow status, including back from PUBLISHED."""

    status = forms.ChoiceField(label="وضعیت جدید", choices=TestVersion.Status.choices)
