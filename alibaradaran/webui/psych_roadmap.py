"""نقشهٔ راه روانشناختی ترکیبی برای هر دانش‌آموز.

نمره‌های «آخرین تلاش تکمیل‌شدهٔ» همهٔ آزمون‌های دانش‌آموز (کمال‌گرایی، اضطراب، استرس،
فرسودگی، اهمال‌کاری، ...) خوانده، به یک مقیاس مشترک ۰ تا ۱۰ برده و در سه سطح
«سطحی/مهارتی»، «روان‌شناختی» و «بنیادین» (مثل کارنامهٔ آسیب‌شناسی) کنار هم گذاشته می‌شوند.
از روی آن یک مسیر مرحله‌به‌مرحله ساخته می‌شود.

مرز ایمنی (مطابق README پروژه):
* هیچ نمره‌ای ساخته نمی‌شود؛ فقط نمرهٔ ثبت‌شدهٔ خود سامانه به درصدِ جایگاه در دامنهٔ ممکن
  تبدیل می‌شود. این «تشخیص بالینی» نیست و فقط برای تصمیم مشاور و برنامه‌ریزی است.
* آزمونی که جهت خوب/بد نمره‌اش مشخص نیست (``direction = none``) هرگز در شدت دخالت
  نمی‌کند و فقط به‌صورت «اطلاعات تکمیلی» دیده می‌شود.
* نسخهٔ دانش‌آموز هیچ عدد، برچسب بالینی یا نام اختلال ندارد؛ فقط قدم‌های کوچک.

جهت نمره‌ها از ``data/psych_roadmap_overrides.json`` (در صورت وجود) خوانده می‌شود:
``{"کد_آزمون": {"factor": "anxiety", "direction": "higher_worse|higher_better|none"}}``
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from django.conf import settings

from platform_core.models import TestAttempt

HIGHER_WORSE = "higher_worse"
HIGHER_BETTER = "higher_better"
NO_DIRECTION = "none"

LEVELS = {
    "foundation": {"title": "عوامل بنیادین و زیربنایی", "css": "foundation", "bonus": 0.6},
    "psycho": {"title": "عوامل اختلالی و روان‌شناختی", "css": "psycho", "bonus": 0.4},
    "surface": {"title": "عوامل سطحی و مهارتی", "css": "surface", "bonus": 0.0},
}

# بازه‌ها مثل کارنامهٔ نمونه: ۴٫۰ «نیازمند توجه»، ۵٫۰ «نگران‌کننده»، ≥۷٫۵ «بحرانی».
BANDS = (
    (7.0, "critical", "بحرانی", "فوری"),
    (5.0, "worry", "نگران‌کننده", "زیاد"),
    (3.0, "watch", "نیازمند توجه", "متوسط"),
    (0.0, "ok", "در محدودهٔ مطلوب", "کم"),
)


def band_for(load: float) -> tuple[str, str, str]:
    for minimum, key, label, priority in BANDS:
        if load >= minimum:
            return key, label, priority
    return BANDS[-1][1:]


# ------------------------------------------------------------------ محتوا
def _f(title, student_title, level, keywords, counselor, steps, *, refer=False, default=HIGHER_WORSE):
    return {
        "title": title, "student_title": student_title, "level": level, "keywords": keywords,
        "counselor": counselor, "steps": steps, "refer": refer, "default_direction": default,
    }


# ترتیب مهم است: اولین کلیدواژهٔ منطبق (روی عنوان و کد آزمون) برنده است.
FACTORS: dict[str, dict] = {
    "screen": _f("وابستگی به بازی، اینترنت و شبکه‌های اجتماعی", "مدیریت زمان گوشی و بازی", "surface",
        ("اینترنت", "بازی", "موبایل", "شبکه‌های اجتماعی", "شبکه های اجتماعی", "internet", "gaming", "smartphone"),
        "برچسب «اعتیاد» نزنید؛ مکث آگاهانه، تغییر محیطی ملایم (خاموش‌کردن اعلان‌ها، زمان‌سنج) و جایگزین‌های جذاب را تمرین کنید. اگر پشت آن اضطراب، تنهایی یا افسردگی است، همان را هدف قرار دهید.",
        ["قبل از برداشتن گوشی از خودت بپرس: «الان چه حسی دارم؟»", "برای بازی و شبکه‌ها زمان‌سنج بگذار و وقتی زنگ زد همان‌جا تمامش کن", "یک فهرست کوتاه از کارهای جذاب جایگزین بساز و هر بار ۱۵ دقیقه یکی را امتحان کن"]),
    "substance": _f("آمادگی برای وابستگی به مواد", "مراقبت از خودت در برابر فشار", "surface",
        ("اعتیاد", "مواد", "addiction", "substance"),
        "این شاخص آمادگی روانی است، نه تشخیص مصرف. تمرکز: پذیرش هیجان دشوار بدون قضاوت، مهارت مقابله و در صورت لزوم ارجاع؛ از نصیحت و هشدار قاطعانه و برچسب پرهیز کنید.",
        ["فشار را با «من تحت فشارم» توصیف کن، نه «من ضعیفم»", "سه کار حداقلی را هر روز نگه دار: خواب قابل‌قبول، یک غذای ساده، ۱۰ دقیقه حرکت", "با یک بزرگسال قابل‌اعتماد یا مشاور دربارهٔ فشارهایت حرف بزن"], refer=True),
    "sleep": _f("مشکلات خواب", "خواب و استراحت", "surface",
        ("خواب", "sleep", "insomnia"),
        "کم‌خوابی یا بی‌خوابی تمرکز و خلق را مستقیم تحت تأثیر می‌گذارد. بی‌خوابی طولانی‌مدت تنبلی نیست؛ در سطح شدید ارجاع به روان‌شناس/پزشک لازم است.",
        ["ساعت خواب و بیداری را هر روز تقریباً ثابت نگه دار", "یک ساعت قبل از خواب صفحه‌ها را کنار بگذار", "اگر هفته‌هاست خوابت به‌هم ریخته، موضوع را با مشاور یا یک بزرگسال امن در میان بگذار"], refer=True),
    "procrastination": _f("اهمال‌کاری", "شروع کردن", "surface",
        ("اهمال", "تعلل", "procrastination"),
        "اهمال‌کاری اغلب رفتار اجتنابی برای کم‌کردن اضطراب است، نه تنبلی. اول گام بسیار کوچک و شروع بدون شرط، بعد ریشه (کمال‌گرایی، اضطراب، بی‌انگیزگی).",
        ["فقط ۵ دقیقه شروع کن؛ اجازه داری بعدش ادامه ندهی", "کار را به سه گام کوچک تقسیم کن و فقط اولی را بنویس", "شروعِ ناقص را بر انتظار «زمان مناسب» ترجیح بده"]),
    "study_skills": _f("مهارت‌ها و عادت‌های مطالعه", "روش مطالعه", "surface",
        ("عادت‌های مطالعه", "عادت های مطالعه", "عادت مطالعه", "مهارت مطالعه", "study"),
        "به کارنامهٔ سبک مطالعاتی مراجعه کنید و راهکار را متناسب با مهارت‌های ضعیف‌تر انتخاب کنید.",
        ["یک مبحث کوچک را با روش «خواندن، بستن کتاب، بازگو کردن» مرور کن", "برنامهٔ روزانه را روی حدود ۵۰٪ ظرفیتت ببند", "اشتباهات تست را در یک دفترچهٔ کوتاه یادداشت و هفته‌ای یک بار مرور کن"], default=HIGHER_BETTER),
    "goal": _f("هدف‌گزینی", "روشن کردن هدف", "surface",
        ("هدف‌گزینی", "هدف گزینی", "هدف", "goal", "smart"),
        "هدف مبهم انگیزه را پایین می‌آورد. با دانش‌آموز هدف را مشخص، اندازه‌پذیر و زمان‌دار کنید و بر «فرایند امروز» تأکید کنید، نه فقط نتیجهٔ نهایی.",
        ["هدف این ماه را در یک جمله بنویس (چی، تا کِی، چقدر)", "هدف را به یک کار قابل‌انجام برای امروز تبدیل کن", "آخر هفته ببین چقدر پیش رفتی و بدون سرزنش اصلاحش کن"], default=HIGHER_BETTER),
    "focus": _f("تمرکز", "تمرکز", "surface",
        ("تمرکز", "focus", "attention"),
        "اگر تمرکز پایین با اضطراب، کم‌خوابی یا بیش‌فعالی همراه است، ابتدا همان عوامل را بررسی کنید.",
        ["جلسه‌های ۲۵ دقیقه‌ای مطالعه با ۵ دقیقه استراحت امتحان کن", "گوشی را از دید و دسترس خارج کن", "قبل از شروع، هدف همان جلسه را در یک خط بنویس"], default=HIGHER_BETTER),
    "anxiety": _f("اضطراب", "آرامش و اضطراب", "psycho",
        ("اضطراب", "anxiety", "نگرانی"),
        "اضطراب شدید با کوچک‌شماری یا توصیه به تحمل بیشتر بدتر می‌شود. گفتگو کوتاه، امن و حمایتی؛ در سطح بالا درگیر کردن یک بزرگسال امن و ارجاع قاطع به روان‌شناس.",
        ["نفس آهسته: ۴ ثانیه دم، ۶ ثانیه بازدم، ۵ بار", "نگرانی را بنویس و یک گام کوچکِ قابل‌انجام کنارش بگذار", "اضطرابت را پنهان نکن؛ دست‌کم یک نفر امن باید بداند"], refer=True),
    "stress": _f("استرس و فشار", "فشار و سرعت زندگی", "psycho",
        ("استرس", "stress", "فشار روانی"),
        "الگوی عجله، رقابت و فشار زمانی را با برنامه‌ریزی واقع‌بینانه و استراحت بدون عذاب وجدان تعدیل کنید.",
        ["برای استراحت در برنامه‌ات زمان بگذار؛ استراحت یک حق است", "فهرست کارهای امروز را به ۳ مورد مهم کم کن", "هر روز ۱۰ دقیقه حرکت یا قدم‌زدن داشته باش"]),
    "depression": _f("افسردگی / خلق پایین", "حال و انرژی", "psycho",
        ("افسردگ", "depress"),
        "در سطح بالا، وضعیت بالینی جدی ممکن است و نیازمند ارزیابی تخصصی است. شفاف، آرام و بدون توصیهٔ انگیزشی سطحی؛ مطمئن شوید دانش‌آموز تنها نیست و یک بزرگسال امن در جریان است.",
        ["یک کار بسیار کوچک و ساده برای امروز انتخاب کن", "حداقل یک نفرِ امن بداند حالت خوب نیست", "مراقبت از خودت (غذا، خواب، حرکت) را هم جزو کارهای امروز حساب کن"], refer=True),
    "ocd": _f("وسواس", "افکار تکراری", "psycho",
        ("وسواس", "obsess"),
        "هدف حذف اضطراب نیست؛ تجربهٔ آن بدون انجام اجبار است. آموزش مواجهه تدریجی و خودشفقتی؛ در سطح متوسط به بالا ارجاع منطقی است.",
        ["به فکر اجازه بده باشد، بدون اینکه از آن اطاعت کنی", "فکر را «یک فکر» بنامش، نه «یک حقیقت»", "اگر درگیری ادامه دارد، با یک متخصص صحبت کن"], refer=True),
    "burnout": _f("فرسودگی تحصیلی", "خستگی تحصیلی", "psycho",
        ("فرسودگی", "burnout"),
        "فرسودگی با فشار پیوسته و کم‌شدن حس کارآمدی همراه است. بار را کم و استراحت را برنامه‌ریزی‌شده کنید؛ معنا و موفقیت‌های کوچک را برجسته کنید.",
        ["یک روز در هفته را بدون درس برنامه‌ریزی کن", "برای یک موفقیت کوچک امروز به خودت آفرین بگو", "درباره‌ی چیزی که خسته‌ات کرده با مشاور حرف بزن"]),
    "self_belief": _f("اعتماد به نفس و خودکارآمدی", "باور به توانایی‌هایت", "psycho",
        ("اعتماد به نفس", "عزت نفس", "خودکارآمدی", "self-esteem", "self esteem", "efficacy"),
        "نصیحت و تشویق افراطی مقاومت می‌سازد. با موفقیت‌های کوچک تکرارشونده و فاصله‌گرفتن از افکار خودانتقادی کار کنید.",
        ["هدف را آن‌قدر کوچک بگذار که حتماً موفق شوی و بعدش به خودت بگو «انجامش دادم»", "هر وقت خودت را سرزنش کردی بپرس: «به یک دوست چه می‌گفتم؟»", "هر شب یک کار کوچکِ انجام‌شده را یادداشت کن"], default=HIGHER_BETTER),
    "motivation": _f("انگیزش تحصیلی", "انگیزه", "psycho",
        ("انگیزش", "انگیزه", "motivation"),
        "بی‌انگیزگی اغلب نشانهٔ هشدار است (اضطراب، افسردگی یا فرسودگی)، نه ضعف شخصیت. اعتبار‌بخشی به تجربه، گام‌های بسیار کوچک و مصاحبهٔ انگیزشی.",
        ["بگو: «می‌فهمم سخته؛ چه یک کار کوچک امروز ممکن است؟» و همان را انجام بده", "هدفت را به ارزش‌هایی که برایت مهم‌اند وصل کن", "اگر چند هفته است ادامه دارد، با یک روان‌شناس هم صحبت کن"], default=HIGHER_BETTER),
    "rumination": _f("نشخوار فکری", "فکرهای تکراری", "psycho",
        ("نشخوار", "rumination"),
        "تمایز بین تأمل سازنده و در فکر فرو رفتن مهم است؛ جهت نمره را مشاور تعیین کند.",
        ["وقتی درگیر یک فکر تکراری شدی، به یک کار حسی کوتاه برگرد (آب، قدم، موسیقی)", "فکر را بنویس و یک زمان ۱۰ دقیقه‌ای برای فکر کردن بگذار", "اگر آزاردهنده شد، با مشاور صحبت کن"]),
    "resilience": _f("تاب‌آوری", "توان بازگشت", "psycho",
        ("تاب‌آوری", "تاب آوری", "resilience"),
        "تاب‌آوری عامل محافظ است؛ با حمایت اجتماعی، معنا و تجربه‌های کوچک موفقیت تقویتش کنید.",
        ["به یاد بیاور چه چیزی تو را در سختی قبلی کمک کرد و دوباره از آن استفاده کن", "با یک آدم امن ارتباط منظم داشته باش", "هر هفته یک چالش کوچک انتخاب کن و تمامش کن"], default=HIGHER_BETTER),
    "perfectionism": _f("کمال‌گرایی", "سخت‌گیری با خود", "foundation",
        ("کمال‌گرا", "کمال گرا", "perfection"),
        "هدف حذف کمال‌گرایی نیست؛ کم کردن قدرت صدای منتقد درونی و عمل بر پایهٔ ارزش‌هاست. نه تأیید فشار («حق داری سخت بگیری») نه انکار آن («این‌قدر سخت نگیر»). تکنیک‌ها: زمان‌بندی، نسخهٔ بتا، قانون ۷۰٪، سنجش با «نسخهٔ قبلیِ خود».",
        ["هر کار را اول با «نسخهٔ بتا» شروع کن؛ لازم نیست عالی باشد", "برای هر کار یک سقف زمانی بگذار و وقتی تمام شد، رهایش کن", "خودت را فقط با نسخهٔ قبلیِ خودت مقایسه کن، نه با دیگران"]),
    "adhd": _f("بیش‌فعالی و کم‌تمرکزی", "انرژی و توجه", "foundation",
        ("بیش‌فعالی", "بیش فعالی", "adhd"),
        "موضوع عصب‌تحولی است و بدون مداخلهٔ تخصصی بهبود نمی‌یابد. برچسب‌های بی‌نظم/شیطان/بی‌توجه آسیب‌زاست؛ ارجاع همزمان به روان‌شناس و روان‌پزشک، کاهش فشار تحصیلی و حفظ رابطهٔ امن.",
        ["جلسه‌های کوتاه با استراحت حرکتی بین‌شان بگذار", "کارها را بنویس و یکی‌یکی خط بزن", "تو مقصر نیستی؛ این موضوع قابل‌مدیریت است و کمک گرفتن کمک‌کننده است"], refer=True),
    "trauma": _f("تجربهٔ ترومای دوران کودکی", "تجربه‌های سخت گذشته", "foundation",
        ("تروما", "trauma", "ptsd"),
        "نقش مشاور درمانگری نیست، ایجاد پل امن برای ارجاع است. بدون کنجکاوی دربارهٔ جزئیات، با تأکید بر بی‌تقصیر بودن دانش‌آموز؛ جملهٔ «فراموش کن/ببخش» ممنوع. اگر خطر وجود دارد اولویت مطلق با ایمنی است.",
        ["با خودت مهربان باش؛ تو تقصیری نداشتی", "با یک روان‌شناس صحبت کن؛ لازم نیست چیزی را مجبور شوی تعریف کنی", "برای روزهای سخت یک کار آرام‌کننده آماده داشته باش"], refer=True),
    "family": _f("مشکلات خانوادگی", "فضای خانه", "foundation",
        ("خانواده", "family"),
        "تجربهٔ دانش‌آموز را اعتباربخشی کنید بدون تثبیت نقش قربانی؛ از او نخواهید مسئول آرام‌کردن والدین باشد. مرزبندی، خروج ایمن از تنش و در صورت امکان ارجاع به خانواده‌درمانی.",
        ["در لحظهٔ تنش یک «ترمز کوچک» بگذار: «الان آمادهٔ بحث نیستم، بعداً حرف می‌زنیم»", "بین چیزهایی که در کنترل توست و چیزهایی که نیست، فرق بگذار", "اگر ترس یا تهدید جدی هست، با مشاور یا یک بزرگسال امن در میان بگذار"], refer=True),
    "interpersonal": _f("مشکلات بین‌فردی", "ارتباط با دیگران", "foundation",
        ("بین‌فردی", "بین فردی", "روابط", "interpersonal"),
        "الگوهای تکراری رابطه را بدون شرم بررسی کنید و مهارت‌های ارتباطی (ترمز کوچک، «من-پیام»، نه‌گفتن محترمانه) را تمرین کنید.",
        ["وسط بحث بگو «دو دقیقه صبر کنیم؟»", "به جای سرزنش، بگو چه دیدی، چه حس کردی و چه می‌خواهی", "در رابطه‌ها لحظه‌های مثبت کوچک (تشکر، تعریف، پیام ساده) را زیاد کن"]),
}

# مقادیر پیش‌فرض برای آزمون‌های کتاب‌چهٔ پروژه؛ با فایل data/psych_roadmap_overrides.json قابل‌تغییر است.
DEFAULT_OVERRIDES: dict[str, dict] = {
    "FOCUS_SAVARI": {"factor": "focus", "direction": NO_DIRECTION},
    "STUDY_HABITS_PSSHI": {"factor": "study_skills", "direction": HIGHER_BETTER},
    "STRESS_EVERLY_GIRDANO": {"factor": "stress", "direction": HIGHER_WORSE},
    "TEST_ANXIETY_FRIEDMAN": {"factor": "anxiety", "direction": HIGHER_BETTER},
    "ACADEMIC_BURNOUT_BRESO": {"factor": "burnout", "direction": HIGHER_WORSE},
    "ACADEMIC_MOTIVATION_HARTER": {"factor": "motivation", "direction": HIGHER_BETTER},
    "PROCRASTINATION_TUCKMAN": {"factor": "procrastination", "direction": HIGHER_WORSE},
    "ACADEMIC_PROCRASTINATION_SOLOMON": {"factor": "procrastination", "direction": NO_DIRECTION},
    "SMART_GOAL_CHECKLIST": {"factor": "goal", "direction": HIGHER_BETTER},
    "STUDENT_SELF_EFFICACY_JINKS_MORGAN": {"factor": "self_belief", "direction": NO_DIRECTION},
    "PERFECTIONISM_HILL": {"factor": "perfectionism", "direction": HIGHER_WORSE},
    "RUMINATION_REFLECTION_RSS": {"factor": "rumination", "direction": NO_DIRECTION},
    "RESILIENCE_CD_RISC": {"factor": "resilience", "direction": NO_DIRECTION},
}

OVERRIDES_PATH = Path(__file__).resolve().parent.parent / "data" / "psych_roadmap_overrides.json"


def _overrides() -> dict[str, dict]:
    merged = {k.upper(): dict(v) for k, v in DEFAULT_OVERRIDES.items()}
    try:
        extra = json.loads(OVERRIDES_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        extra = {}
    if isinstance(extra, dict):
        for code, cfg in extra.items():
            if isinstance(cfg, dict):
                merged[str(code).strip().upper()] = {**merged.get(str(code).strip().upper(), {}), **cfg}
    return merged


def classify_test(code: str, title: str) -> tuple[str | None, str]:
    """(factor_key | None, direction) برای یک آزمون."""
    cfg = _overrides().get(str(code or "").strip().upper())
    if cfg and cfg.get("factor") in FACTORS:
        factor = cfg["factor"]
        direction = cfg.get("direction") or FACTORS[factor]["default_direction"]
        if direction not in (HIGHER_WORSE, HIGHER_BETTER, NO_DIRECTION):
            direction = NO_DIRECTION
        return factor, direction
    haystack = f"{title or ''} {code or ''}".lower()
    for key, factor in FACTORS.items():
        if any(word.lower() in haystack for word in factor["keywords"]):
            direction = (cfg or {}).get("direction") or factor["default_direction"]
            if direction not in (HIGHER_WORSE, HIGHER_BETTER, NO_DIRECTION):
                direction = factor["default_direction"]
            return key, direction
    return None, NO_DIRECTION


# ------------------------------------------------------------------ اندازه‌گیری
def measure_attempt(attempt) -> dict | None:
    """جایگاه نمره در دامنهٔ ممکن (۰ تا ۱)، فقط از خود تعریف و نمرهٔ ثبت‌شده؛ None اگر ممکن نباشد."""
    result = getattr(attempt, "score_result", None)
    snapshot = attempt.execution_snapshot or {}
    items, options = snapshot.get("items") or [], snapshot.get("options") or []
    if result is None or not items or not options:
        return None
    try:
        scores = [int(option["score"]) for option in options]
    except (KeyError, TypeError, ValueError):
        return None
    low, high = min(scores), max(scores)
    if high <= low:
        return None
    parts = []
    sub_defs = snapshot.get("subscales") or {}
    for sub in result.subscale_results.all():
        count = len(sub_defs.get(sub.name) or [])
        if count:
            span = count * (high - low)
            parts.append({"name": sub.name, "norm": min(1.0, max(0.0, (sub.score - count * low) / span))})
    total_mode = snapshot.get("totalMode", "sum")
    if result.total_score is not None and total_mode not in ("none", "disabled"):
        span = len(items) * (high - low)
        norm = min(1.0, max(0.0, (result.total_score - len(items) * low) / span))
        return {"norm": norm, "basis": "total", "parts": parts}
    if parts:
        return {"norm": sum(p["norm"] for p in parts) / len(parts), "basis": "subscales", "parts": parts}
    return None


@dataclass
class Station:
    key: str
    title: str
    student_title: str
    level: str
    level_title: str
    load: float | None
    band: str
    band_label: str
    priority: str
    sources: list = field(default_factory=list)
    counselor: str = ""
    steps: list = field(default_factory=list)
    refer: bool = False
    needs_referral: bool = False

    @property
    def load_text(self) -> str:
        return "—" if self.load is None else f"{self.load:.1f}".replace(".", "٫")


def latest_attempts(student) -> list:
    attempts = (
        TestAttempt.objects.filter(assignment__student=student, submitted_at__isnull=False, reopened_at__isnull=True)
        .select_related("assignment__test_version__test", "score_result")
        .prefetch_related("score_result__subscale_results")
        .order_by("-submitted_at", "-id")
    )
    seen, latest = set(), []
    for attempt in attempts:
        code = attempt.assignment.test_version.test.code
        if code in seen or not hasattr(attempt, "score_result"):
            continue
        seen.add(code)
        latest.append(attempt)
    return latest


def _insights(loads: dict[str, float]) -> list[dict]:
    def hi(key, limit=5.0):
        return loads.get(key, 0.0) >= limit

    out = []
    if hi("perfectionism") and hi("procrastination"):
        out.append({"tone": "link", "title": "چرخهٔ کمال‌گرایی ← اضطراب ← اجتناب",
                    "text": "کمال‌گرایی و اهمال‌کاری هم‌زمان بالا هستند؛ احتمالاً تعویق کار راهی برای فرار از ترس شکست/قضاوت است. اول «شروع ناقص»، نسخهٔ بتا و قانون ۸۰٪ در آزمون‌ها، بعد بحث دربارهٔ استاندارد."})
    elif hi("perfectionism") and hi("anxiety"):
        out.append({"tone": "link", "title": "کمال‌گرایی و اضطراب عملکرد",
                    "text": "استانداردهای سخت‌گیرانه با اضطراب همراه است. روی پذیرش نقص، ارزش‌محوری و جدا کردن ارزش شخصی از نمره کار کنید."})
    if hi("anxiety") and hi("sleep"):
        out.append({"tone": "link", "title": "اضطراب و خواب",
                    "text": "اضطراب و مشکل خواب هم‌زمان بالا هستند و یکدیگر را تشدید می‌کنند؛ تنظیم خواب را همزمان با کار روی اضطراب جلو ببرید."})
    if hi("burnout") and hi("stress"):
        out.append({"tone": "link", "title": "فشار پیوسته و فرسودگی",
                    "text": "پیش از افزودن هر برنامهٔ جدید، بار را سبک و استراحت را رسمی کنید."})
    if hi("motivation") and (hi("depression") or hi("anxiety") or hi("burnout")):
        out.append({"tone": "link", "title": "بی‌انگیزگی ممکن است نشانهٔ هشدار باشد",
                    "text": "کم‌انگیزگی همراه با عامل روان‌شناختی بالا را تنبلی تفسیر نکنید؛ ریشه را همزمان بررسی کنید و گام‌ها را بسیار کوچک بگیرید."})
    if hi("goal") and hi("motivation"):
        out.append({"tone": "link", "title": "هدف مبهم و انگیزهٔ پایین",
                    "text": "روشن‌کردن هدف کوتاه‌مدت و اتصال آن به ارزش‌های دانش‌آموز می‌تواند اولین گام باشد."})
    if hi("screen") and (hi("anxiety") or hi("depression")):
        out.append({"tone": "link", "title": "بازی/گوشی به‌عنوان فرار",
                    "text": "مصرف زیاد گوشی/بازی ممکن است راهی برای فرار از اضطراب یا خلق پایین باشد؛ فقط محدودکردن کافی نیست."})
    if hi("depression", 7.0) or hi("trauma", 7.0):
        out.append({"tone": "safety", "title": "ملاحظهٔ ایمنی",
                    "text": "در این سطح با آرامش و مستقیم از وضعیت روانی و احتمال افکار آسیب به خود بپرسید، مطمئن شوید دانش‌آموز تنها نیست و یک بزرگسال امن در جریان قرار می‌گیرد، و ارجاع فوری به روان‌شناس/روان‌پزشک را پیگیری کنید."})
    severe_psycho = [k for k, v in loads.items() if v >= 7.0 and FACTORS[k]["level"] in ("psycho", "foundation")]
    if len(severe_psycho) >= 2:
        out.append({"tone": "safety", "title": "هم‌زمانی چند عامل شدید",
                    "text": "چند عامل روان‌شناختی/بنیادین هم‌زمان در سطح بحرانی است. راهکارهای آموزشی به‌تنهایی کافی نیست؛ ارجاع هم‌زمان و درگیر کردن خانواده/بزرگسال امن لازم است."})
    return out


def build_roadmap(student) -> dict:
    attempts = latest_attempts(student)
    grouped: dict[str, dict] = {}
    info_only, unmapped = [], []
    for attempt in attempts:
        test = attempt.assignment.test_version.test
        title = attempt.execution_snapshot.get("title") or test.title
        factor, direction = classify_test(test.code, title)
        measured = measure_attempt(attempt)
        if measured is None:
            unmapped.append({"title": title, "reason": "نمرهٔ قابل‌تبدیل ندارد"})
            continue
        if factor is None:
            unmapped.append({"title": title, "reason": "به هیچ عامل نقشه‌راه نگاشت نشده است", "percent": round(measured["norm"] * 100)})
            continue
        if direction == NO_DIRECTION:
            info_only.append({"title": title, "factor": FACTORS[factor]["title"], "percent": round(measured["norm"] * 100),
                              "parts": [{"name": p["name"], "percent": round(p["norm"] * 100)} for p in measured["parts"]]})
            continue
        load = (measured["norm"] if direction == HIGHER_WORSE else 1 - measured["norm"]) * 10
        entry = grouped.setdefault(factor, {"loads": [], "sources": []})
        entry["loads"].append(load)
        entry["sources"].append({
            "title": title, "load": round(load, 1), "percent": round(measured["norm"] * 100),
            "direction": direction, "submitted_at": attempt.submitted_at,
            "attempt_id": attempt.id,
            "parts": [{"name": p["name"], "percent": round(p["norm"] * 100)} for p in measured["parts"]],
        })
    stations: list[Station] = []
    loads: dict[str, float] = {}
    for key, entry in grouped.items():
        factor = FACTORS[key]
        load = sum(entry["loads"]) / len(entry["loads"])
        loads[key] = load
        band, label, priority = band_for(load)
        stations.append(Station(
            key=key, title=factor["title"], student_title=factor["student_title"], level=factor["level"],
            level_title=LEVELS[factor["level"]]["title"], load=round(load, 2), band=band, band_label=label,
            priority=priority, sources=entry["sources"], counselor=factor["counselor"], steps=list(factor["steps"]),
            refer=factor["refer"], needs_referral=bool(factor["refer"] and load >= 7.0),
        ))
    stations.sort(key=lambda s: -(s.load + LEVELS[s.level]["bonus"]))
    phases = [
        {"key": "urgent", "title": "مرحلهٔ ۱ — اول از همه", "hint": "همین هفته‌های اول؛ اولویت با ایمنی، ارجاع و کم‌کردن فشار", "items": [s for s in stations if s.band == "critical"]},
        {"key": "focus", "title": "مرحلهٔ ۲ — در ادامه", "hint": "یکی‌دو ماه بعد؛ با قدم‌های کوچک و پیگیری مشاور", "items": [s for s in stations if s.band == "worry"]},
        {"key": "watch", "title": "مرحلهٔ ۳ — مراقبت و تقویت", "hint": "پایش و پیشگیری از تشدید", "items": [s for s in stations if s.band == "watch"]},
        {"key": "strength", "title": "نقاط قوت و پشتوانه", "hint": "از این بخش‌ها برای پیش‌بردن بقیه کمک بگیرید", "items": [s for s in stations if s.band == "ok"]},
    ]
    by_level = {key: [s for s in stations if s.level == key] for key in LEVELS}
    return {
        "attempts_count": len(attempts),
        "factors_count": len(stations),
        "stations": stations,
        "path": [s for ph in phases for s in ph["items"]],
        "phases": phases,
        "by_level": [{"key": key, "title": LEVELS[key]["title"], "items": by_level[key]} for key in ("surface", "psycho", "foundation")],
        "insights": _insights(loads),
        "info_only": info_only,
        "unmapped": unmapped,
        "needs_referral": [s for s in stations if s.needs_referral],
        "has_critical": any(s.band == "critical" for s in stations),
        "preliminary": len(stations) < 3,
        "ready": bool(stations),
    }


# ------------------------------------------------------------------ انتشار برای دانش‌آموز
def _release_path() -> Path:
    return Path(settings.DATA_ROOT) / "psych_roadmap" / "released.json"


def is_released(student_id: int) -> bool:
    from platform_core.filedata import read_json

    return str(student_id) in (read_json(_release_path(), {}) or {})


def set_released(student_id: int, released: bool) -> None:
    from django.utils import timezone

    from platform_core.filedata import file_lock, read_json, write_json

    path = _release_path()
    with file_lock(path):
        data = read_json(path, {}) or {}
        if released:
            data[str(student_id)] = timezone.now().isoformat()
        else:
            data.pop(str(student_id), None)
        write_json(path, data)
