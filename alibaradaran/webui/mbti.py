"""MBTI result presentation (personality type + suitable careers), shown to the
student and to the counselor -- ONLY for the test whose code is ``MBTI``.

Nothing here touches scoring: the stored subscale scores are read and turned
into four 0-100 percentages (E/I, S/N, T/F, J/P), a four-letter type and the
matching profile text. Two subscale layouts are understood:

* four "axis" subscales -- each one already combines both poles, with the
  opposite-pole questions reverse-scored, so a HIGH score means E, S, T or J
  (this is the layout of the scoring key: ``نمره معکوس = ۶ − نمره خام``). The
  name may contain one or both poles: ``E``, ``E/I``, ``برون‌گرایی``,
  ``برون‌گرایی - درون‌گرایی`` ...
* eight "pole" subscales -- E, I, S, N, T, F, J, P scored separately.

If the subscales of the test do not map cleanly onto the four axes, ``None`` is
returned and the page falls back to the ordinary score panel. A wrong type is
never shown.
"""
from __future__ import annotations

import re

MBTI_TEST_CODE = "MBTI"


def is_mbti_test_code(code) -> bool:
    return str(code or "").strip().upper() == MBTI_TEST_CODE


# --------------------------------------------------------------------- poles
# `keywords` only recognise which pole/axis a subscale name refers to. They are
# matched against the normalised name (ZWNJ -> space, Arabic ya/kaf -> Persian,
# lower-case). Single letters (E, I, ...) are matched as whole tokens.
POLES = {
    "E": {
        "name": "برون‌گرا", "keywords": ("برون", "extra", "extro"),
        "explain": "افراد برون‌گرا انرژی خود را بیشتر از ارتباط با دیگران، فعالیت و محیط بیرونی می‌گیرند. معمولاً در جمع راحت‌ترند، با گفت‌وگو فکر می‌کنند و از تجربه‌های تازه و کارهای گروهی سرحال می‌شوند.",
    },
    "I": {
        "name": "درون‌گرا", "keywords": ("درون", "intro"),
        "explain": "افراد درون‌گرا انرژی خود را بیشتر از خلوت و دنیای درونی می‌گیرند. معمولاً پیش از صحبت کردن فکر می‌کنند، رابطه‌های عمیق و محدود را ترجیح می‌دهند و برای تمرکز به زمان تنهایی نیاز دارند.",
    },
    "S": {
        "name": "حسی", "keywords": ("حسی", "حس گرا", "نکته بین", "sensing", "sensation"),
        "explain": "افراد حسی (نکته‌بین) بیشتر به واقعیت‌های ملموس، جزئیات و تجربه‌ی مستقیم توجه می‌کنند. روش‌های آزمون‌شده و راه‌حل‌های عملی را ترجیح می‌دهند و قدم‌به‌قدم پیش می‌روند.",
    },
    "N": {
        "name": "شهودی", "keywords": ("شهود", "intuit"),
        "explain": "افراد شهودی بیشتر به الگوها، معنا و امکان‌های آینده توجه می‌کنند. ایده‌های تازه و تصویر کلی برایشان جذاب‌تر از جزئیات است و از فکر کردن به «چه می‌شود اگر…» لذت می‌برند.",
    },
    "T": {
        "name": "تفکری", "keywords": ("تفکر", "منطق", "thinking"),
        "explain": "افراد تفکری (منطقی) در تصمیم‌گیری بیشتر به تحلیل عینی و معیارهای روشن تکیه می‌کنند. انصاف را در قاعده‌ی یکسان برای همه می‌بینند و نقد صریح را ابزار پیشرفت می‌دانند.",
    },
    "F": {
        "name": "احساسی", "keywords": ("احساس", "عاطف", "feeling"),
        "explain": "افراد احساسی در تصمیم‌گیری بیشتر ارزش‌ها و اثر انتخاب بر آدم‌ها را در نظر می‌گیرند. هماهنگی و همدلی برایشان مهم است و به احساس خود و دیگران توجه ویژه دارند.",
    },
    "J": {
        "name": "قضاوت‌گر", "keywords": ("قضاوت", "منظم", "judging", "judgin"),
        "explain": "افراد قضاوت‌گر (منظم) دوست دارند زندگی و کار برنامه‌ریزی‌شده و قابل‌پیش‌بینی باشد. تکلیف را زود تمام می‌کنند، به مهلت‌ها پایبندند و تصمیم قطعی را به وضعیت باز و معلق ترجیح می‌دهند.",
    },
    "P": {
        "name": "ادراکی", "keywords": ("ادراک", "جستجوگر", "انعطاف", "perceiv"),
        "explain": "افراد ادراکی (جستجوگر) انعطاف و آزادی عمل را دوست دارند و ترجیح می‌دهند گزینه‌ها تا آخرین لحظه باز بمانند. با تغییر برنامه راحت‌اند، خودجوش عمل می‌کنند و زیر فشار مهلت بهتر کار می‌کنند.",
    },
}

# `first` is the pole a HIGH score stands for; `second` is the pole that wins a
# tie (the standard MBTI tie-break: I, N, F, P). `left`/`right` only decide the
# side of the bar the pole is drawn on -- the same layout as the reference page.
AXES = (
    {"css": "ei", "title": "منبع انرژی", "first": "E", "second": "I", "left": "E", "right": "I"},
    {"css": "sn", "title": "درک اطلاعات", "first": "S", "second": "N", "left": "N", "right": "S"},
    {"css": "tf", "title": "تصمیم‌گیری", "first": "T", "second": "F", "left": "T", "right": "F"},
    {"css": "jp", "title": "سبک زندگی", "first": "J", "second": "P", "left": "J", "right": "P"},
)

BORDERLINE_MAX = 55  # dominant pole at or below this % = "close to the border"


# ------------------------------------------------------------------- profiles
TYPES = {
    "ISTJ": {
        "name": "لجستیک",
        "summary": "فردی واقع‌گرا، منظم و قابل‌اعتماد که به وظیفه و قاعده پایبند است. کارها را قدم‌به‌قدم، با دقت و تا پایان پیش می‌برد و به تجربه و واقعیت‌های سنجیده بیشتر از حدس و گمان اعتماد می‌کند.",
        "strengths": ["دقیق", "مسئولیت‌پذیر", "منظم", "قابل‌اعتماد", "صبور"],
        "jobs": ["حسابدار و حسابرس", "مهندس عمران", "مهندس صنایع", "کارشناس بانکداری و امور مالی", "برنامه‌ریز لجستیک و زنجیره‌ی تأمین", "داروساز", "کارشناس حقوقی و قضایی", "بازرس کنترل کیفیت", "مدیر اداری و اجرایی"],
        "environment": "محیط منظم با وظایف روشن، قواعد مشخص و نتیجه‌ی قابل‌اندازه‌گیری.",
    },
    "ISFJ": {
        "name": "مدافع",
        "summary": "فردی گرم، وظیفه‌شناس و دلسوز که با آرامش و توجه به جزئیات از دیگران مراقبت می‌کند. وفادار و کمک‌رسان است و ترجیح می‌دهد بی‌هیاهو کار مفیدی انجام دهد.",
        "strengths": ["دلسوز", "وفادار", "دقیق", "صبور", "حمایت‌گر"],
        "jobs": ["پرستار", "معلم دوره‌ی ابتدایی", "مددکار اجتماعی", "داروساز", "کارشناس تغذیه", "ماما", "مدیر دفتر و منشی اجرایی", "کارشناس منابع انسانی", "کتابدار"],
        "environment": "محیط آرام و حمایتی با روابط پایدار که در آن کمک به دیگران دیده شود.",
    },
    "INFJ": {
        "name": "حامی",
        "summary": "فردی آرمان‌گرا، عمیق و شهودی که معنای پشت رویدادها و انگیزه‌ی آدم‌ها را می‌بیند. آرام است اما ارزش‌های محکمی دارد و می‌خواهد کارش تغییری واقعی در زندگی دیگران ایجاد کند.",
        "strengths": ["همدل", "بینش عمیق", "آرمان‌گرا", "خلاق", "متعهد"],
        "jobs": ["روان‌شناس و مشاور", "مددکار اجتماعی", "نویسنده و ویراستار", "معلم و مربی", "پژوهشگر علوم انسانی", "طراح محتوای آموزشی", "کارشناس منابع انسانی", "مترجم", "مربی توسعه‌ی فردی"],
        "environment": "محیط آرام و معنادار با فرصت فکر عمیق و کار یک‌به‌یک با آدم‌ها.",
    },
    "INTJ": {
        "name": "معمار",
        "summary": "فردی راهبردی، مستقل و تحلیل‌گر که با دیدی بلندمدت به مسائل پیچیده نگاه می‌کند. برای رسیدن به هدف برنامه‌ی دقیق می‌ریزد و معیارهای بالایی برای خود و کارش دارد.",
        "strengths": ["تحلیل‌گر", "برنامه‌ریز", "مستقل", "هدفمند", "نوآور"],
        "jobs": ["مهندس نرم‌افزار", "دانشمند داده", "پژوهشگر و محقق", "مهندس سیستم‌ها", "تحلیل‌گر مالی و سرمایه‌گذاری", "پزشک متخصص", "عضو هیئت علمی دانشگاه", "مشاور راهبردی", "معمار سازمانی و طراح سیستم"],
        "environment": "محیط مستقل با آزادی عمل، مسائل چالشی و کمترین جلسه‌ی بی‌نتیجه.",
    },
    "ISTP": {
        "name": "صنعتگر",
        "summary": "فردی خونسرد، عمل‌گرا و کنجکاو که دوست دارد ببیند چیزها چگونه کار می‌کنند. در موقعیت‌های بحرانی آرام می‌ماند و با دست‌به‌کار شدن مشکل را حل می‌کند.",
        "strengths": ["عمل‌گرا", "خونسرد", "منعطف", "مهارت فنی", "مستقل"],
        "jobs": ["مهندس مکانیک", "مهندس برق و الکترونیک", "تکنسین و مکانیک خودرو", "کارشناس شبکه و امنیت اطلاعات", "خلبان", "تکنسین اورژانس و فوریت‌های پزشکی", "طراح صنعتی", "مربی ورزشی", "کارشناس صنایع دستی و ساخت"],
        "environment": "محیط عملی با ابزار و تجهیزات، آزادی در روش کار و مسائل واقعی برای حل کردن.",
    },
    "ISFP": {
        "name": "ماجراجو",
        "summary": "فردی آرام، حساس و هنرمند که در لحظه زندگی می‌کند و زیبایی را در جزئیات می‌بیند. آزادی و صداقت برایش مهم است و احساسش را بیشتر با عمل نشان می‌دهد تا با حرف.",
        "strengths": ["هنری", "مهربان", "انعطاف‌پذیر", "صادق", "حساس به زیبایی"],
        "jobs": ["طراح گرافیک", "طراح داخلی و لباس", "عکاس", "آشپز و شیرینی‌پز", "پرستار", "فیزیوتراپیست", "طراح فضای سبز", "نوازنده و هنرمند", "مربی هنرهای کاربردی"],
        "environment": "محیط خلاق و آرام، بدون فشار زیاد، با فرصت ابراز خود و کار عملی.",
    },
    "INFP": {
        "name": "میانجی",
        "summary": "فردی آرمان‌گرا، خیال‌پرداز و باوجدان که با ارزش‌های درونی‌اش زندگی می‌کند. به دنبال معنا و اصالت است و می‌خواهد کارش با باورهایش هم‌راستا باشد.",
        "strengths": ["خلاق", "همدل", "آرمان‌گرا", "انعطاف‌پذیر", "صادق"],
        "jobs": ["نویسنده و شاعر", "روان‌شناس و مشاور", "مترجم", "طراح و هنرمند", "فیلم‌نامه‌نویس و فیلم‌ساز", "مددکار و فعال اجتماعی", "معلم ادبیات و هنر", "پژوهشگر و کتابدار", "هنردرمانگر"],
        "environment": "محیط آزاد و خلاق که با ارزش‌های فرد هم‌خوان باشد و به استقلال او احترام بگذارد.",
    },
    "ESTP": {
        "name": "کارآفرین",
        "summary": "فردی پرانرژی، اهل عمل و واقع‌بین که در لحظه تصمیم می‌گیرد و از ریسک حساب‌شده نمی‌ترسد. با آدم‌ها راحت ارتباط می‌گیرد و در موقعیت‌های پرتنش می‌درخشد.",
        "strengths": ["جسور", "سریع‌عمل", "اهل ارتباط", "واقع‌بین", "مذاکره‌گر"],
        "jobs": ["کارآفرین و صاحب کسب‌وکار", "فروشنده و بازاریاب حرفه‌ای", "مربی ورزشی و ورزشکار", "آتش‌نشان و امدادگر", "کارآگاه و مأمور انتظامی", "مشاور املاک", "کارگزار بورس و معامله‌گر", "تکنسین اورژانس", "مجری برگزاری رویداد"],
        "environment": "محیط پویا و پرتحرک با نتیجه‌ی سریع، تعامل زیاد و کمترین کار پشت میز.",
    },
    "ESFP": {
        "name": "سرگرم‌کننده",
        "summary": "فردی شاداب، اجتماعی و خودجوش که فضا را گرم می‌کند. از تجربه‌ی مستقیم و تعامل با آدم‌ها انرژی می‌گیرد و دوست دارد زندگی را لذت‌بخش و پرتحرک کند.",
        "strengths": ["خوش‌برخورد", "شاداب", "انعطاف‌پذیر", "مشاهده‌گر", "الهام‌بخش"],
        "jobs": ["مجری و بازیگر", "راهنمای گردشگری", "مهماندار هواپیما", "برگزارکننده مراسم و رویداد", "کارشناس روابط‌عمومی", "متخصص زیبایی و آرایشگر", "مربی کودک و معلم پیش‌دبستانی", "مشاور فروش و مشتریان", "مربی ورزشی"],
        "environment": "محیط اجتماعی، پرانرژی و متنوع که هر روز با آدم‌های تازه سروکار داشته باشد.",
    },
    "ENFP": {
        "name": "فعال",
        "summary": "فردی پرشور، خلاق و اجتماعی که ایده‌های تازه و امکان‌های ناشناخته را دوست دارد. آدم‌ها را الهام می‌بخشد، اما برای ماندن روی یک مسیر به علاقه و تنوع نیاز دارد.",
        "strengths": ["خلاق", "پرشور", "الهام‌بخش", "اهل ارتباط", "انعطاف‌پذیر"],
        "jobs": ["مشاور و روان‌شناس", "روزنامه‌نگار و تولیدکننده‌ی محتوا", "کارشناس تبلیغات و برندینگ", "معلم و مدرس", "کارآفرین استارتاپی", "کارگردان و بازیگر", "کارشناس منابع انسانی", "فعال اجتماعی و مدیر سازمان مردم‌نهاد", "طراح تجربه‌ی کاربری"],
        "environment": "محیط خلاق و آزاد با تنوع کار، ایده‌پردازی گروهی و ارتباط زیاد با آدم‌ها.",
    },
    "ENTP": {
        "name": "مناظره‌گر",
        "summary": "فردی کنجکاو، بدیهه‌گو و نوآور که از بحث و به‌چالش کشیدن ایده‌ها لذت می‌برد. مسائل را از زاویه‌های غیرمنتظره می‌بیند و همیشه دنبال راه‌حل تازه است.",
        "strengths": ["نوآور", "سریع‌فکر", "مناظره‌گر", "کنجکاو", "مبتکر"],
        "jobs": ["کارآفرین و بنیان‌گذار استارتاپ", "وکیل", "مشاور مدیریت", "متخصص بازاریابی و تبلیغات", "مدیر محصول", "مهندس توسعه‌ی محصول", "روزنامه‌نگار و مفسر", "برنامه‌نویس و توسعه‌دهنده", "تحلیل‌گر اقتصادی"],
        "environment": "محیط نوآور و پرچالش که در آن بحث آزاد و امتحان کردن ایده‌های تازه ممکن باشد.",
    },
    "ESTJ": {
        "name": "مدیر",
        "summary": "فردی سازمان‌دهنده، قاطع و عمل‌گرا که نظم و قانون را دوست دارد. مسئولیت می‌پذیرد، برنامه‌ی روشن می‌چیند و دیگران را برای رسیدن به نتیجه هماهنگ می‌کند.",
        "strengths": ["سازمان‌دهنده", "قاطع", "مسئولیت‌پذیر", "عمل‌گرا", "رهبر"],
        "jobs": ["مدیر اجرایی و مدیر پروژه", "مدیر مالی و حسابدار", "افسر نیروهای مسلح و انتظامی", "قاضی و وکیل", "مدیر مدرسه و مدیر آموزشی", "مهندس صنایع", "کارشناس بانک", "مدیر فروش", "مدیر عملیات و ساخت‌وساز"],
        "environment": "محیط ساختارمند با سلسله‌مراتب و اهداف روشن که رهبری و پاسخ‌گویی در آن ارزش داشته باشد.",
    },
    "ESFJ": {
        "name": "کنسول",
        "summary": "فردی اجتماعی، دلسوز و هماهنگ‌کننده که به آسایش و هماهنگی جمع اهمیت می‌دهد. مهربان و مسئولیت‌پذیر است و دوست دارد نیاز دیگران را ببیند و برطرف کند.",
        "strengths": ["اجتماعی", "دلسوز", "سازمان‌یافته", "وفادار", "همکاری‌پذیر"],
        "jobs": ["پرستار و ماما", "معلم و مربی", "مددکار اجتماعی", "کارشناس منابع انسانی", "مدیر دفتر و روابط‌عمومی", "پزشک عمومی و پزشک خانواده", "کارشناس تغذیه", "برگزارکننده مراسم و رویداد", "مسئول فنی داروخانه"],
        "environment": "محیط گرم و تیمی که در آن همکاری، قدردانی و کمک مستقیم به آدم‌ها دیده شود.",
    },
    "ENFJ": {
        "name": "قهرمان",
        "summary": "فردی الهام‌بخش، همدل و کاریزماتیک که استعداد دیگران را می‌بیند و آن‌ها را به رشد تشویق می‌کند. رهبری‌اش بر پایه‌ی ارتباط و ارزش‌هاست و دوست دارد اثری مثبت بگذارد.",
        "strengths": ["الهام‌بخش", "همدل", "ارتباط‌گر", "رهبر", "متقاعدکننده"],
        "jobs": ["معلم و مدرس", "مشاور و روان‌شناس", "مربی توسعه‌ی فردی", "مدیر منابع انسانی", "دیپلمات و کارشناس روابط بین‌الملل", "مدیر سازمان‌های غیرانتفاعی", "سخنران و مجری", "مدیر آموزشی", "روزنامه‌نگار"],
        "environment": "محیط همکاری‌محور که امکان راهنمایی، آموزش و اثرگذاری مثبت بر دیگران را بدهد.",
    },
    "ENTJ": {
        "name": "فرمانده",
        "summary": "فردی قاطع، هدفمند و رهبر که ساختار و راهبرد را دوست دارد. مسائل را سریع تحلیل می‌کند، تصمیم می‌گیرد و آدم‌ها و منابع را برای رسیدن به هدفی بزرگ سازمان می‌دهد.",
        "strengths": ["رهبر", "راهبردی", "قاطع", "کارآمد", "جاه‌طلب"],
        "jobs": ["مدیرعامل و مدیر ارشد", "مشاور مدیریت", "وکیل و حقوق‌دان", "کارآفرین", "مدیر پروژه", "مدیر سرمایه‌گذاری و تحلیل‌گر مالی", "مدیر تولید و مهندس صنایع", "مدیر بازاریابی و کسب‌وکار", "سیاست‌گذار"],
        "environment": "محیط رقابتی و هدف‌محور با اختیار تصمیم‌گیری و امکان رهبری تیم‌های بزرگ.",
    },
    "INTP": {
        "name": "منطق‌دان",
        "summary": "فردی کنجکاو، تحلیل‌گر و مفهوم‌محور که دنبال فهمیدن منطق پشت چیزهاست. فکر کردن به مسائل انتزاعی را دوست دارد و ناسازگاری‌ها را با دقت نظری پیدا می‌کند.",
        "strengths": ["تحلیل‌گر", "کنجکاو", "منطقی", "مبتکر", "مستقل"],
        "jobs": ["برنامه‌نویس و مهندس نرم‌افزار", "پژوهشگر و دانشمند (ریاضی، فیزیک)", "تحلیل‌گر داده", "متخصص هوش مصنوعی", "طراح بازی رایانه‌ای", "ریاضی‌دان و آمارشناس", "اقتصاددان", "عضو هیئت علمی دانشگاه", "معمار سیستم"],
        "environment": "محیط آرام و مستقل که فرصت تمرکز طولانی و حل مسائل پیچیده را بدهد.",
    },
}


# ------------------------------------------------------------- name matching
def _normalise(name) -> str:
    text = str(name or "").replace("\u200c", " ").replace("ي", "ی").replace("ك", "ک").lower()
    return " ".join(text.split())


_PAIR_TOKENS = {
    "ei": {"E", "I"}, "ie": {"E", "I"}, "sn": {"S", "N"}, "ns": {"S", "N"},
    "tf": {"T", "F"}, "ft": {"T", "F"}, "jp": {"J", "P"}, "pj": {"J", "P"},
}


def poles_in_name(subscale_name) -> set[str]:
    """Set of MBTI poles (E/I/S/N/T/F/J/P) a subscale name refers to."""
    name = _normalise(subscale_name)
    found = {letter for letter, pole in POLES.items() if any(word in name for word in pole["keywords"])}
    for token in re.findall(r"[a-z]+", name):
        if len(token) == 1 and token.upper() in POLES:
            found.add(token.upper())
        elif token in _PAIR_TOKENS:
            found |= _PAIR_TOKENS[token]
    return found


# ------------------------------------------------------------------ scoring
def _round_half_up(value: float) -> int:
    return int(value + 0.5)


def _strength_label(pct: int) -> str:
    if pct <= 50:
        return "برابر"
    if pct < 60:
        return "کم‌شدت"
    if pct < 70:
        return "متوسط"
    if pct < 80:
        return "واضح"
    return "بسیار واضح"


def _normalised_score(row_name, score, snapshot) -> float | None:
    """Score of one subscale rescaled to 0..1 using the option scores and the
    number of questions of that subscale in the executed definition."""
    options = snapshot.get("options") or []
    numbers = (snapshot.get("subscales") or {}).get(row_name)
    if not options or not numbers:
        return None
    option_scores = [int(option["score"]) for option in options]
    low, high = min(option_scores), max(option_scores)
    span = (high - low) * len(numbers)
    if span <= 0:
        return None
    value = (int(score) - low * len(numbers)) / span
    return min(1.0, max(0.0, value))


def _axis_first_pct(axis, rows, snapshot) -> float | None:
    """Percentage (0..100) of the axis' `first` pole (E, S, T or J), or None
    when the rows do not describe the axis unambiguously."""
    first, second = axis["first"], axis["second"]
    pair = [r for r in rows if poles_in_name(r["name"]) == {first, second}]
    only_first = [r for r in rows if poles_in_name(r["name"]) == {first}]
    only_second = [r for r in rows if poles_in_name(r["name"]) == {second}]

    if len(pair) == 1 and not only_first and not only_second:
        norm = _normalised_score(pair[0]["name"], pair[0]["score"], snapshot)
        return None if norm is None else norm * 100
    if not pair and len(only_first) == 1 and len(only_second) == 1:
        norm_first = _normalised_score(only_first[0]["name"], only_first[0]["score"], snapshot)
        norm_second = _normalised_score(only_second[0]["name"], only_second[0]["score"], snapshot)
        if norm_first is None or norm_second is None:
            return None
        return 50 + 50 * (norm_first - norm_second)
    if not pair and len(only_first) == 1 and not only_second:
        norm = _normalised_score(only_first[0]["name"], only_first[0]["score"], snapshot)
        return None if norm is None else norm * 100
    if not pair and len(only_second) == 1 and not only_first:
        norm = _normalised_score(only_second[0]["name"], only_second[0]["score"], snapshot)
        return None if norm is None else 100 - norm * 100
    return None


def build_mbti_result(snapshot, subscale_rows) -> dict | None:
    """Everything the result page needs, or None when the result cannot be
    mapped to an MBTI type with certainty (the caller then shows the ordinary
    score panel). ``subscale_rows`` are dicts with ``name`` and ``score``."""
    try:
        rows = [{"name": row["name"], "score": row["score"]} for row in subscale_rows]
        # A row that mentions poles of two different axes is ambiguous.
        for row in rows:
            poles = poles_in_name(row["name"])
            if poles and not any(poles <= {a["first"], a["second"]} for a in AXES):
                return None

        axes = []
        for axis in AXES:
            first_pct = _axis_first_pct(axis, rows, snapshot or {})
            if first_pct is None:
                return None
            first_pct = min(100.0, max(0.0, first_pct))
            if abs(first_pct - 50) < 1e-9:
                letter, dominant_pct, tie = axis["second"], 50, True
            elif first_pct > 50:
                letter, dominant_pct, tie = axis["first"], _round_half_up(first_pct), False
            else:
                letter, dominant_pct, tie = axis["second"], _round_half_up(100 - first_pct), False

            right_pct = _round_half_up(first_pct if axis["first"] == axis["right"] else 100 - first_pct)
            left_letter, right_letter = axis["left"], axis["right"]
            borderline = dominant_pct <= BORDERLINE_MAX
            axes.append({
                "css": axis["css"],
                "title": axis["title"],
                "pair": f"{axis['first']}/{axis['second']}",
                "letter": letter,
                "dominant_name": POLES[letter]["name"],
                "pct": dominant_pct,
                "pos": right_pct,  # marker position from the left end of the bar
                "left": {"letter": left_letter, "name": POLES[left_letter]["name"]},
                "right": {"letter": right_letter, "name": POLES[right_letter]["name"]},
                "explain": POLES[letter]["explain"],
                "strength": _strength_label(dominant_pct),
                "is_tie": tie,
                "is_borderline": borderline,
            })
    except (KeyError, TypeError, ValueError, AttributeError):
        return None

    code = "".join(axis["letter"] for axis in axes)
    profile = TYPES[code]
    return {
        "code": code,
        "letters": [{"letter": axis["letter"], "css": axis["css"]} for axis in axes],
        "name": profile["name"],
        "summary": profile["summary"],
        "strengths": profile["strengths"],
        "jobs": profile["jobs"],
        "environment": profile["environment"],
        "axes": axes,
        "borderline": [f"{axis['title']} ({axis['pair']})" for axis in axes if axis["is_borderline"]],
    }
