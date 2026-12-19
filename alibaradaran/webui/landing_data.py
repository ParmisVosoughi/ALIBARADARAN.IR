"""محتوای صفحه معرفی (landing): مشاوران، افتخارآفرینان و دلایل انتخاب مؤسسه.

منبع: «کاتالوگ معرفی مشاورین موسسه آموزشی برادران». عکس مشاوران در static/img/team/ است.
"""
from __future__ import annotations

CREDENTIAL = "دارای مدرک معتبر مشاوره از موسسات برتر"
YEARS4 = "بیش از چهار سال سابقه مشاوره و فعالیت در مجموعه"
MOTIV = "مشاور تحصیلی و انگیزشی"

# name, role, edu, extra
_COUNSELORS = [
    ("محمدرضا کریمی", "مدیر داخلی موسسه", "دانشجوی پزشکی، علوم پزشکی اصفهان",
     [YEARS4, "دارای مدارک معتبر مشاوره تحصیلی و روان‌شناختی"]),
    ("نازنین علیان", "مدیر گروه رشته ریاضی", "فارغ‌التحصیل صنایع غذایی",
     ["بیش از پنج سال سابقه مشاوره و فعالیت در مجموعه",
      "مشاور رتبه‌های برتر کنکور ریاضی، تجربی و انسانی از سال ۱۴۰۰", CREDENTIAL]),
    ("عرفان افشاری", "مدیر اجرایی موسسه", "فارغ‌التحصیل پرستاری، دانشگاه شهرکرد",
     [YEARS4, "مولف و مدرس کتاب «تربیت مشاور تحصیلی»",
      "دارای دو مدرک معتبر مشاوره از دانشگاه خوارزمی و بهشتی تهران"]),
    ("رضا فرقانی", "مدیر اداری موسسه", "فارغ‌التحصیل رادیولوژی، علوم پزشکی اصفهان",
     [YEARS4, "دارای دو مدرک معتبر مشاوره از موسسات برتر", "مدرس ریاضیات و حسابان متوسطه دوم"]),
    ("مهتاب علائی", "مدیر گروه رشته انسانی", "فارغ‌التحصیل صنایع غذایی",
     ["بیش از چهار سال سابقه مشاوره",
      "مشاور رتبه‌های برتر کنکور ریاضی، تجربی و انسانی از سال ۱۴۰۰", CREDENTIAL]),
    ("امیرحسین ابراهیمیان", "سرپرست آزمون اختصاصی «بوستر»", "فارغ‌التحصیل رادیولوژی، علوم پزشکی اصفهان",
     [YEARS4, CREDENTIAL]),
    ("سلمان بستانی", "مدرس شیمی متوسطه دوم", "دانشجوی دندان‌پزشکی، علوم پزشکی اصفهان",
     ["بیش از سه سال سابقه مشاوره و فعالیت در مجموعه", CREDENTIAL]),
    ("طناز تیموری", "مدرس زیست‌شناسی", "دانشجوی پزشکی، علوم پزشکی شهرکرد",
     ["درصد ۷۰ زیست‌شناسی کنکور", MOTIV, CREDENTIAL]),
    ("امیررضا طیبی", MOTIV, "دانشجوی پزشکی، علوم پزشکی اصفهان", [CREDENTIAL]),
    ("شایان پویا", "مدرس و پشتیبان فیزیک", "دانشجوی مهندسی برق، دانشگاه صنعتی اصفهان", [MOTIV, CREDENTIAL]),
    ("نگار پارسا", "مدرس ریاضیات تخصصی رشته ریاضی", "دانشجوی مهندسی ایمنی، علوم پزشکی اصفهان", [MOTIV, CREDENTIAL]),
    ("شایان مقضی", MOTIV, "دانشجوی مهندسی برق، دانشگاه صنعتی اصفهان", [CREDENTIAL]),
    ("محمدرضا ابراهیمی‌میر", "پشتیبان و مدرس فیزیک", "دانشجوی پزشکی، علوم پزشکی اصفهان",
     ["درصد ۹۵ کنکور", MOTIV, CREDENTIAL]),
    ("سارا صفری", MOTIV, "دانشجوی دندان‌پزشکی، علوم پزشکی شهرکرد", ["رتبه ۳۹۸ کنکور ۱۴۰۳", CREDENTIAL]),
    ("محمدجواد عابدی", MOTIV, "دانشجوی پرستاری، علوم پزشکی اصفهان", [CREDENTIAL]),
    ("عادل عسگری‌فر", MOTIV, "دانشجوی دندان‌پزشکی، علوم پزشکی آزاد اصفهان", [CREDENTIAL]),
    ("ریحانه عبدی", MOTIV, "دانشجوی علوم آزمایشگاهی، علوم پزشکی شهرکرد", [CREDENTIAL]),
    ("ابوالفضل آقا امینی", MOTIV, "دانشجوی پزشکی، علوم پزشکی اصفهان", [CREDENTIAL]),
    ("علی‌اکبر امینی", MOTIV, "دانشجوی ارشد روان‌شناسی",
     ["دارای مدرک معتبر مشاوره و روان‌درمانگر کودک و نوجوان از موسسات برتر"]),
    ("آریسا صالحی", MOTIV, "دانشجوی مهندسی کامپیوتر، دانشگاه اصفهان", [CREDENTIAL]),
    ("مرتضی مونسیان", MOTIV, "دانشجوی فقه و حقوق، دانشگاه اصفهان", [CREDENTIAL]),
    ("محمد کاویانی‌نژاد", MOTIV, "دانشجوی مهندسی مواد و متالورژی، دانشگاه صنعتی اصفهان", [CREDENTIAL]),
    ("غزل معینی", MOTIV, "دانشجوی دندان‌پزشکی، علوم پزشکی اصفهان", [CREDENTIAL]),
    ("مهدی عباس‌پور", MOTIV, "دانشجوی پزشکی، دانشگاه آزاد نجف‌آباد", [CREDENTIAL]),
    ("اشکان قاسمی", MOTIV, "دانشجوی پزشکی، علوم پزشکی اصفهان", [CREDENTIAL]),
    ("یاسمین زهری", MOTIV, "دانشجوی پرستاری، علوم پزشکی آزاد اصفهان", [CREDENTIAL]),
    ("آراد قندهاری", MOTIV, "دانشجوی پزشکی، علوم پزشکی اصفهان", [CREDENTIAL]),
    ("الناز طاهری", MOTIV, "دانشجوی پزشکی، علوم پزشکی اصفهان", [CREDENTIAL]),
    ("معیدا رنجکش", MOTIV, "دانشجوی دندان‌پزشکی، علوم پزشکی شهرکرد", [CREDENTIAL]),
]

_CTONES = ["t-purple", "t-blue", "t-green", "t-pink", "t-teal"]


COUNSELORS = [
    {"id": i, "name": n, "role": r, "edu": e, "extra": x, "photo": f"img/team/baradaran-academy-counselor-{i:02d}.webp", "tone": _CTONES[(i - 1) % len(_CTONES)]}
    for i, (n, r, e, x) in enumerate(_COUNSELORS, start=1)
]

# افتخارآفرینان کنکور سراسری: (نام، رشته و دانشگاه) به ترتیب خواندن کاتالوگ
_HONOREES = [
    # صفحه ۱۲
    ("سید علی سید", "دندان‌پزشکی آزاد اصفهان"), ("فاطمه حیدری", "دندان‌پزشکی آزاد اصفهان"), ("ملیکا عابدی‌فر", "دندان‌پزشکی همدان"),
    ("محمد سجاد مقامی", "دندان‌پزشکی اهواز"), ("بهاره شبان", "داروسازی اصفهان"), ("سمانه سلیمی", "پزشکی تهران"),
    ("گلنار تقی‌زاده", "پزشکی اصفهان"), ("محمدرضا کریمی", "پزشکی اصفهان"), ("ساقی شریفی", "پزشکی اصفهان"),
    ("نجمه‌سادات میرصفایی", "پزشکی کاشان"), ("مهلا مهربان", "پزشکی کاشان"), ("مرتضی صابری", "پزشکی اصفهان"),
    ("عارفه طباطبایی", "پزشکی شهرکرد"), ("یگانه علیمرادی", "پزشکی سمنان"), ("محمد مهدی دادخواه", "پزشکی البرز"),
    ("ریحانه سادات قریشی", "پزشکی یزد"), ("امیرحسین محمدی", "پزشکی آزاد نجف‌آباد"), ("مرضیه بنیادی", "پزشکی آزاد نجف‌آباد"),
    ("مائده آقایی", "پزشکی آزاد نجف‌آباد"), ("مهرسا همت", "پزشکی آزاد نجف‌آباد"), ("زهرا کاظمی", "پرستاری اصفهان"),
    ("مبین قائد امینی", "پرستاری اهواز"), ("احمدرضا محمدی", "پرستاری کاشان"), ("محمد حسین نبی", "پرستاری کاشان"),
    ("علی جیهانی", "پرستاری کاشان"), ("محمد جیهانی", "پرستاری شهرکرد"), ("ملیکا شبان", "پرستاری دهاقان"),
    ("سمانه رهائی", "پرستاری بهبهان"), ("نرگس کاوسی", "پرستاری آزاد نجف‌آباد"), ("سما رئیسی", "پرستاری آزاد آباده"),
    ("مهلا کیانی", "مامایی کاشان"), ("مینا شریف‌نژاد", "مامایی"), ("زهرا براتی", "مامایی"),
    # صفحه ۱۳
    ("رضا فرقانی", "رادیولوژی اصفهان"), ("زهرا صادقیان", "فیزیوتراپی اصفهان"), ("امیررضا هاشم‌پور", "فیزیوتراپی اصفهان"),
    ("نگین کورنگ بهشتی", "کاردرمانی اصفهان"), ("زهرا یوسفی", "کاردرمانی شیراز"), ("ملیکا معصومی", "شنوایی‌سنجی اصفهان"),
    ("ملیکا شکریان", "اتاق عمل"), ("زینب آزادی", "هوشبری جهرم"), ("مانا شجاعی", "دامپزشکی آزاد شهرکرد"),
    ("بیتا زارعی", "تکنولوژی اتاق عمل اصفهان"), ("ستایش عکاف‌زاده", "فوریت‌های پزشکی آزاد اصفهان"), ("سارا جبار زارع", "میکروبیولوژی تهران"),
    ("درسا همت", "اعضای مصنوعی و وسایل کمکی"), ("کیمیا رحیم‌زاده", "حقوق یزد"), ("نرگس سبحانی", "حقوق کاشان"),
    ("مطهره زمانی", "مشاوره اصفهان"), ("مهدیه قائدی", "مشاوره فرهنگیان"), ("فاطمه سادات کسائی", "مشاوره علامه طباطبایی تهران"),
    ("مبینا پاکدل", "مشاوره همدان"), ("پرنیان سواری", "مشاوره شهرکرد"), ("سالار علایی", "روان‌شناسی کاشان"),
    ("کیمیا کاشفی", "روان‌شناسی اصفهان"), ("زینب درخشان", "روان‌شناسی اصفهان"), ("فرناز آقاجانی", "فرهنگیان اصفهان"),
    ("سید حسین موسوی", "آموزش ابتدایی باهنر اصفهان"), ("زهرا رئیسی", "آموزش ابتدایی فاطمه‌الزهرا اصفهان"), ("نرگس باوفا", "آموزش علوم اجتماعی فاطمه‌الزهرا اصفهان"),
    ("علی عموشاهی", "آموزش فیزیک باهنر اصفهان"), ("محمدعلی بهمن‌زیاری", "آموزش فیزیک باهنر اصفهان"), ("شیوا معظم", "جامعه‌شناسی اصفهان"),
    ("سارا اسکندری", "علوم تربیتی اراک"), ("سارا عباسی", "علوم ورزشی اراک"), ("فاطمه غریبی", "مدیریت صنعتی اراک"),
    # صفحه ۱۴
    ("فاطمه زمانی", "مدیریت صنعتی اصفهان"), ("پرنیا جواهری", "مهندسی هوافضا آزاد تهران"), ("زهرا جعفرزاده", "مهندسی برق شهید بهشتی"),
    ("علی حاج تقی", "مهندسی برق اصفهان"), ("حدیثه رفیعی", "مهندسی برق شهرکرد"), ("پریچهر داوری", "مهندسی برق کاشان"),
    ("فاطمه دهقان‌ضاد", "مهندسی کامپیوتر اصفهان"), ("شنتیا سلطانی", "مهندسی کامپیوتر صنعتی اصفهان"), ("معصومه براتی", "مهندسی کامپیوتر اصفهان"),
    ("ساینا رهنماپور", "مهندسی کامپیوتر یزد"), ("میثاق شاکرین", "مهندسی کامپیوتر یزد"), ("کیانا رهنماپور", "مهندسی کامپیوتر یزد"),
    ("شهاب درگزنی", "مهندسی حرفه‌ای کامپیوتر مهاجر"), ("علیرضا رئیسی", "مهندسی کامپیوتر مازندران"), ("زهرا آقالر", "علوم کامپیوتر اصفهان"),
    ("سوگل کوفی‌گیر", "مهندسی کامپیوتر یاسوج"), ("پانته‌آ نوری", "مهندسی مکانیک امیرکبیر تهران"), ("علیرضا آقاکوچک", "مهندسی مکانیک صنعتی خواجه نصیر"),
    ("مظاهر صادقی", "مهندسی مکانیک اصفهان"), ("مهدی احسانی", "مهندسی مکانیک صنعتی اصفهان"), ("جواد احمدی", "مهندسی مکانیک اصفهان"),
    ("لیلا پناهی", "مهندسی مکانیک صنعتی شیراز"), ("ایلیا شاهین", "مهندسی مکانیک شهرکرد"), ("محسن کشکولی", "مهندسی مکانیک یاسوج"),
    ("عرشیا مرادی", "مهندسی مکانیک بروجرد"), ("سید امیر محمد موسوی", "مهندسی عمران امیرکبیر"), ("متینه حجتی", "مهندسی عمران اصفهان"),
    ("فاطمه خاشعی", "مهندسی عمران شهرکرد"), ("حسام کوه‌کن", "مهندسی عمران اردکان"), ("آرین موسی‌عرب", "مهندسی عمران اهواز"),
    ("ستایش الماسی", "مهندسی عمران یزد"), ("سعید جلالی", "مهندسی عمران گرگان"), ("زهرا شاملی", "حسابداری همدان"),
    # صفحه ۱۵
    ("ترانه شیرزادی", "مهندسی شهرسازی هنر اصفهان"), ("ملیکا دانایی", "مهندسی شهرسازی شهرکرد"), ("محمد علی ایزدی", "مهندسی شهرسازی سبزوار"),
    ("صبا کنگازیان", "مهندسی نقشه‌برداری اصفهان"), ("کمیل ابراهیمی", "مهندسی حرفه‌ای معماری مهاجر"), ("علی غیور", "مهندسی پلیمر تهران"),
    ("مهدیه قربانی", "مهندسی پلیمر صنعتی اصفهان"), ("زهرا زمانی", "شیمی کاربردی صنعتی اصفهان"), ("امیر علی امیری", "مهندسی شیمی اصفهان"),
    ("النا مونسیان", "مهندسی شیمی یزد"), ("زهرا افلاکی", "مهندسی شیمی صنعتی ارومیه"), ("صادق بهارلوئی", "مهندسی صنایع یزد"),
    ("علیرضا جوادی", "مهندسی صنایع گلپایگان"), ("منصوره حاجیان", "ریاضی اصفهان"), ("حسین روشن", "فیزیک کاشان"),
    ("زهرا نصر اصفهانی", "ریاضیات و کاربردها اصفهان"), ("کیانا یوسف‌زاده", "ریاضیات و کاربردها صنعتی اصفهان"), ("سارا داوری", "ریاضیات و کاربردها صنعتی اصفهان"),
    ("امیرحسین نظام", "اقتصاد اصفهان"), ("ایمان اباذری", "اقتصاد اصفهان"), ("نرجس عابدی", "آمار اصفهان"),
    ("ثمین ترابی", "آمار صنعتی اصفهان"), ("آروین حسین‌پور", "شیمی کاربردی صنعتی اصفهان"), ("شادان نیازی", "علوم مهندسی اصفهان"),
    ("آرمان کریمی", "مهندسی علم و مواد صنعتی اصفهان"), ("مهسا رحیم‌پور", "مهندسی نساجی صنعتی اصفهان"), ("نگار پارسا", "مهندسی بهداشت حرفه‌ای و ایمنی کار اصفهان"),
    ("آروین حسین‌پور", "مهندسی مواد و متالورژی صنعتی اصفهان"), ("پرنیا عسگری", "علوم مهندسی شیلات صنعتی اصفهان"), ("یوسف قادری", "مهندسی نفت اهواز"),
    ("فاطمه رحیمی", "علوم مهندسی محیط زیست صنعتی اصفهان"),
]

# قبولی‌های کنکور ۱۴۰۴ (بنر «از تلاش تا افتخار»): (نام، رشته و دانشگاه) به ترتیب خواندن بنر، ردیف به ردیف
_HONOREES_1404 = [
    ("هانا علی‌پور", "ریاضیات و کاربردها اصفهان"), ("مهسا ملکی", "مهندسی صنایع یزد"), ("علی حیدری", "مهندسی برق اراک"),
    ("سید سینا سید", "مهندسی مکانیک اراک"), ("محمد احسان هاشمی", "مهندسی حرفه‌ای کامپیوتر اصفهان"), ("محمد حسین متقیان", "پزشکی آزاد"),
    ("مارال کاظمی", "پزشکی شاهرود"), ("مهدی عباس‌پور", "پزشکی نجف‌آباد"), ("بیتا زارعی", "پزشکی سمنان"),
    ("مبینا اسفندیاری", "پزشکی کاشان"), ("مهشاد جدیدی", "پزشکی اصفهان"), ("یسنا قاسمی", "پزشکی اصفهان"),
    ("سارا صفری", "دندان‌پزشکی شهرکرد"),
    ("آیه قربانی", "علوم کامپیوتر شهرکرد"), ("سامان کریمی", "مهندسی علم و مواد شهرکرد"), ("ملیکا اسدی", "مهندسی برق شهرکرد"),
    ("سعید صالحی", "فوریت پزشکی شهرکرد"), ("کوثر صابری", "علوم آزمایشگاهی کاشان"), ("فاطمه الماسی", "پرستاری خمینی‌شهر"),
    ("محمد ولی‌زاده", "پرستاری اصفهان"), ("حدیثه باباصفری", "مدیریت آموزشی اصفهان"), ("صبا رمضانی", "هوافضا اصفهان"),
    ("سارینا باقری", "مهندسی پلیمر صنعتی اصفهان"), ("صبا طلاکش", "مهندسی علوم و مواد صنعتی اصفهان"), ("ملیکا عباسی", "مهندسی برق تهران"),
    ("فرزاد افیونی", "مهندسی کامپیوتر علم و صنعت تهران"),
    ("ستایش میرزازاده", "فیزیک اصفهان"), ("امیر محمد رحیمی", "مهندسی برق صنعتی بابل"), ("یاسین جعفری", "مهندسی مکانیک اصفهان"),
    ("ایمان علیدوستی", "فوریت پزشکی آمل"), ("ریحانه عبدی", "علوم آزمایشگاهی شهرکرد"), ("سارا نصیری‌فر", "پرستاری کرمان"),
    ("زهرا رحیمی", "پرستاری نجف‌آباد"), ("امیرحسین مولائی", "فرهنگیان اصفهان"), ("مجتبی حاج تقی", "مهندسی مکانیک اصفهان"),
    ("شیما نساجی", "مهندسی شیمی صنعتی اصفهان"), ("فرحان خلیلی", "مهندسی علوم و مواد صنعتی اصفهان"), ("متین کرم‌زاده", "مهندسی صنایع تهران"),
    ("کیانا کیانی‌مهر", "مهندسی صنایع صنعتی شریف تهران"),
    ("نرگس صالحی", "آمار اصفهان"), ("یگانه وفابین", "مهندسی معماری اردبیل"), ("زهرا نوروزی", "مهندسی مکانیک شهرکرد"),
    ("فاطمه رحیمی", "مهندسی صنایع صنعتی"), ("فاطمه اکبری", "علوم آزمایشگاهی استهبان"), ("ابوالفضل تحیتی", "تکنولوژی اتاق عمل یزد"),
    ("هانیه صالحی", "پرستاری فلاورجان"), ("نازنین زهرا مهرورزان", "فرهنگیان اصفهان"), ("شیدا محزونیه", "حسابداری اصفهان"),
    ("مبینا امیرخانی", "مهندسی برق صنعتی اصفهان"), ("محمد کاویانی‌نژاد", "مهندسی علوم و مواد صنعتی اصفهان"),
    ("پرنیان حاجیان", "مهندسی کامپیوتر صنعتی اصفهان"), ("زهرا انجمنی", "مهندسی علوم و مواد صنعتی شریف"),
]

HONOR_GROUPS = [
    ("med", "پزشکی و دندان‌پزشکی", "t-pink"),
    ("para", "پرستاری و پیراپزشکی", "t-teal"),
    ("eng", "مهندسی", "t-blue"),
    ("other", "علوم پایه، انسانی و سایر", "t-yellow"),
]
_TONE = {k: t for k, _, t in HONOR_GROUPS}

_MED = ("پزشکی", "دندان‌پزشکی", "داروسازی", "دامپزشکی")
_PARA = ("پرستاری", "مامایی", "رادیولوژی", "فیزیوتراپی", "کاردرمانی", "شنوایی", "اتاق عمل",
         "تکنولوژی اتاق عمل", "هوشبری", "فوریت", "اعضای مصنوعی", "میکروبیولوژی")


def _group(major: str) -> str:
    if major.startswith(_MED):
        return "med"
    if major.startswith(_PARA):
        return "para"
    if major.startswith(("مهندسی", "علوم مهندسی")):
        return "eng"
    return "other"


def _honoree(n: str, m: str) -> dict:
    return {"name": n, "major": m, "g": _group(m), "tone": _TONE[_group(m)]}


# فهرست کامل (برای صفحهٔ /honorees): قبولی‌های قبلی + ۱۴۰۴
HONOREES_1404 = [_honoree(n, m) for n, m in _HONOREES_1404]
HONOREES = [_honoree(n, m) for n, m in _HONOREES] + HONOREES_1404

# مقدار اولیهٔ دیتابیس: بیشتر قبولی‌ها در استوانهٔ چرخان و فقط تعداد کمی (آخرین ردیف‌های فهرست قبلی‌ها)
# در «قبولی‌های دیگر». بعد از ساخته‌شدن جدول، همه‌چیز از «مدیریت لندینگ ← قبولی‌ها» تغییر می‌کند.
HONOR_OTHER_COUNT = 30

WHY_US = [
    "برنامه‌ریزی تخصصی و شخصی‌سازی‌شده",
    "پیگیری روزانه دانش‌آموز و بررسی عملکرد او در طول روز",
    "کارشناسی منابع آموزشی داوطلب",
    "آزمون‌های منظم هفتگی و ماهیانه و تحلیل آزمون‌ها",
    "رفع اشکال درسی حضوری با تدریس و تحلیل دروس",
    "آموزش روش مطالعه دروس، مدیریت آزمون و ...",
    "بررسی تکالیف هفتگی در جلسات مشاوره",
    "کارگاه‌ها و جلسات انگیزشی",
    "ارتباط هفتگی با اولیا",
]
_TONES = ["t-purple", "t-yellow", "t-green", "t-pink", "t-blue", "t-teal"]


def _fa(n: int) -> str:
    return str(n).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


def get_team(static_url: str = "/static/") -> list[dict]:
    """مشاوران لندینگ از دیتابیس (بار اول از لیست پیش‌فرض ساخته می‌شود)؛ اگر دیتابیس در دسترس نبود، لیست پیش‌فرض."""
    try:
        from platform_core.models import TeamMember
        rows = list(TeamMember.objects.all())
        if not rows:
            TeamMember.objects.bulk_create([
                TeamMember(name=c["name"], role=c["role"], edu=c["edu"], extra=list(c["extra"]), photo=c["photo"], position=c["id"])
                for c in COUNSELORS])
            rows = list(TeamMember.objects.all())
    except Exception:
        return [dict(c, photo_url=static_url + c["photo"]) for c in COUNSELORS]
    out = []
    for i, m in enumerate(rows):
        url = static_url + m.photo if m.photo.startswith("img/") else (f"/team/photo/{m.pk}" if m.photo else static_url + "img/logo.png")
        out.append({"id": m.pk, "name": m.name, "role": m.role, "edu": m.edu, "extra": list(m.extra or []),
                    "photo": m.photo, "photo_url": url, "tone": _CTONES[i % len(_CTONES)]})
    return out


def honor_group_label(major: str) -> str:
    key = _group(major)
    return next(label for k, label, _ in HONOR_GROUPS if k == key)


def get_honorees() -> list[dict]:
    """قبولی‌های لندینگ از دیتابیس (بار اول از فهرست پیش‌فرض ساخته می‌شود)؛ اگر دیتابیس در دسترس نبود، فهرست پیش‌فرض."""
    n_old = len(_HONOREES)
    try:
        from platform_core.models import Honoree
        found = list(Honoree.objects.all())
        if not found:
            Honoree.objects.bulk_create([
                Honoree(name=h["name"], major=h["major"], position=i,
                        in_cylinder=not (i <= n_old and i > n_old - HONOR_OTHER_COUNT))
                for i, h in enumerate(HONOREES, 1)])
            found = list(Honoree.objects.all())
        rows = [(h.name, h.major, h.in_cylinder) for h in found]
    except Exception:
        rows = [(h["name"], h["major"], not (i < n_old and i >= n_old - HONOR_OTHER_COUNT)) for i, h in enumerate(HONOREES)]
    out = []
    for name, major, cyl in rows:
        d = _honoree(name, major)
        d["cyl"] = cyl
        out.append(d)
    return out


def landing_context(base: str = "", static_url: str = "/static/") -> dict:
    COUNSELORS = get_team(static_url)
    honorees = get_honorees()
    cyl = [h for h in honorees if h["cyl"]]
    other = [h for h in honorees if not h["cyl"]]
    groups = []
    for key, label, tone in HONOR_GROUPS:
        cnt = sum(1 for h in other if h["g"] == key)
        if cnt:
            groups.append({"key": key, "label": label, "tone": tone, "count": _fa(cnt)})
    return {
        "team_rows": [COUNSELORS[: (len(COUNSELORS) + 1) // 2], COUNSELORS[(len(COUNSELORS) + 1) // 2:]],
        "team_all": COUNSELORS,
        "team_count": len(COUNSELORS), "team_count_fa": _fa(len(COUNSELORS)),
        "honorees": honorees,
        "honorees_cyl": cyl, "honorees_other": other,
        "honor_count": len(honorees), "honor_count_fa": _fa(len(honorees)),
        "honor_groups": groups,
        "why_us": [{"text": t, "tone": _TONES[i % len(_TONES)]} for i, t in enumerate(WHY_US)],
        "faq": [{"q": q, "a": a} for q, a in FAQ],
        "jsonld": landing_jsonld(base, static_url, COUNSELORS) if base else "",
    }



# ---------------------------------------------------------------- سئو
BRAND_FA = "مؤسسه آموزشی برادران"
BRAND_FA_PLAIN = "موسسه آموزشی برادران"      # بدون همزه؛ بیشتر کاربران همین‌طور جستجو می‌کنند
BRAND_ACADEMY = "آکادمی برادران"
BRAND_MAZ = "نمایندگی ماز اصفهان"
BRAND_EN = "Baradaran Academy"
FOUNDER = "دکتر علی برادران"
FOUNDER_PLAIN = "علی برادران"
IMG_KW = f"{FOUNDER} | {BRAND_FA} اصفهان"

PUBLIC_PAGES = [
    {"slug": "about", "path": "/about", "label": "درباره ما",
     "title": f"{FOUNDER} | درباره {BRAND_FA} اصفهان – {BRAND_ACADEMY}",
     "h1": f"درباره {BRAND_FA} و {FOUNDER}",
     "desc": f"{FOUNDER}، موسس و مدیر {BRAND_FA} ({BRAND_ACADEMY})، {BRAND_MAZ}؛ تنها مرکز مشاوره تحصیلی بر مبنای آنالیز رفتاری در اصفهان."},
    {"slug": "counselors", "path": "/counselors", "label": "مشاوران",
     "title": f"مشاوران {BRAND_FA} اصفهان | تیم مشاوره {FOUNDER}",
     "h1": f"مشاوران {BRAND_FA} اصفهان",
     "desc": f"معرفی مشاوران انحصاری {BRAND_FA} ({BRAND_ACADEMY})، {BRAND_MAZ} به مدیریت {FOUNDER}."},
    {"slug": "honorees", "path": "/honorees", "label": "افتخارآفرینان",
     "title": f"افتخارآفرینان کنکور {BRAND_FA} اصفهان | {FOUNDER}",
     "h1": f"افتخارآفرینان کنکور سراسری {BRAND_FA}",
     "desc": f"فهرست قبولی‌ها و افتخارآفرینان کنکور سراسری دانش‌آموزان {BRAND_FA} ({BRAND_ACADEMY}) اصفهان، {FOUNDER}."},
    {"slug": "faq", "path": "/faq", "label": "پرسش‌های پرتکرار",
     "title": f"پرسش‌های پرتکرار {BRAND_FA} اصفهان | {FOUNDER}",
     "h1": f"پرسش‌های پرتکرار {BRAND_FA}",
     "desc": f"پاسخ پرسش‌های پرتکرار دربارهٔ {BRAND_FA} ({BRAND_ACADEMY})، {BRAND_MAZ}: خدمات، آدرس و تماس."},
    {"slug": "contact", "path": "/contact", "label": "تماس با ما",
     "title": f"تماس با {BRAND_FA} اصفهان | آدرس و تلفن {BRAND_ACADEMY}",
     "h1": f"تماس با {BRAND_FA} ({BRAND_ACADEMY})",
     "desc": f"آدرس و شماره تماس {BRAND_FA} ({BRAND_ACADEMY})، {BRAND_MAZ}: اصفهان، میدان آزادی، خیابان سعادت‌آباد، نبش ملاصدرا ۱."},
]
PUBLIC_PAGES_BY_SLUG = {p["slug"]: p for p in PUBLIC_PAGES}
# لینک‌های ناوبری عمومی (هدر/فوتر): صفحه‌های بالا + سمینارها
PUBLIC_NAV = [{"path": "/seminar", "label": "سمینارها"}] + [{"path": p["path"], "label": p["label"]} for p in PUBLIC_PAGES]

FAQ = [
    ("چطور حساب کاربری بگیرم؟", "ثبت‌نام آزاد نیست؛ حساب دانش‌آموز را مشاور و حساب مشاوران را مدیر مجموعه می‌سازد."),
    ("با چه چیزی وارد شوم؟", "دانش‌آموزان با شماره موبایل و سایر کاربران با ایمیل ثبت‌شده. رمز را مدیر سامانه تعیین می‌کند."),
    ("چطور با آکادمی برادران تماس بگیرم؟", "با شماره‌های \u2066۰۹۹۲ ۳۲۶ ۹۶۰۱\u2069 و \u2066۰۳۱ ۳۶۶۸ ۴۰۵۱\u2069 تماس بگیرید یا از دکمه پشتیبانی گوشه صفحه برایمان پیام بنویسید."),
    ("آدرس مؤسسه کجاست؟", "اصفهان، میدان آزادی، خیابان سعادت‌آباد، نبش ملاصدرا ۱؛ آکادمی برادران، نمایندگی ماز اصفهان."),
    ("چطور با مشاور یا پشتیبانی در ارتباط باشم؟", "دکمه گفتگوی پشتیبانی در گوشه هر صفحه است؛ پیام‌تان را همان‌جا بنویسید تا پاسخ بگیرید."),
    ("خدمات مؤسسه شامل چه چیزهایی است؟", "برنامه‌ریزی شخصی‌سازی‌شده، پیگیری روزانه، آزمون‌های هفتگی و ماهیانه، رفع اشکال درسی، آموزش روش مطالعه، کارگاه‌های انگیزشی و ارتباط هفتگی با اولیا."),
]


def landing_jsonld(base: str, static_url: str = "/static/", team: list | None = None) -> str:
    """داده ساخت‌یافته (schema.org) صفحه معرفی: سازمان، وب‌سایت، صفحه، عکس‌ها، مشاوران و پرسش‌های پرتکرار."""
    import json
    team = team if team is not None else get_team(static_url)

    def abs_static(path: str) -> str:
        return f"{base}{static_url}{path}"

    org_id, site_id, page_id = f"{base}/#org", f"{base}/#site", f"{base}/#webpage"
    logo = {"@type": "ImageObject", "@id": f"{base}/#logo", "url": abs_static("img/logo.png"),
            "contentUrl": abs_static("img/logo.png"), "width": 1800, "height": 609,
            "name": f"لوگوی {BRAND_FA} – {FOUNDER}", "caption": f"لوگوی {BRAND_FA} – {BRAND_ACADEMY}، {BRAND_MAZ} | {FOUNDER}"}
    hero = {"@type": "ImageObject", "@id": f"{base}/#hero-image",
            "url": abs_static("img/baradaran-academy-student-counseling-isfahan.webp"),
            "contentUrl": abs_static("img/baradaran-academy-student-counseling-isfahan.webp"),
            "width": 705, "height": 358,
            "name": f"مشاوره تحصیلی {BRAND_FA} اصفهان – {FOUNDER}", "caption": f"دانش‌آموز {BRAND_FA} ({BRAND_ACADEMY}) اصفهان هنگام برنامه‌ریزی تحصیلی | {FOUNDER}"}
    cover = {"@type": "ImageObject", "@id": f"{base}/#og-image", "url": abs_static("img/baradaran-academy-og.jpg"),
             "contentUrl": abs_static("img/baradaran-academy-og.jpg"), "width": 1200, "height": 630,
             "name": f"{BRAND_FA} – {FOUNDER}", "caption": f"{BRAND_FA} | {BRAND_ACADEMY} – {BRAND_MAZ} | {FOUNDER}"}

    org = {
        "@type": ["EducationalOrganization", "LocalBusiness"],
        "@id": org_id,
        "name": BRAND_FA,
        "alternateName": [BRAND_FA_PLAIN, BRAND_ACADEMY, BRAND_MAZ, "ماز اصفهان", BRAND_EN],
        "description": f"{BRAND_FA} ({BRAND_ACADEMY})، {BRAND_MAZ}؛ تنها مرکز مشاوره بر مبنای آنالیز رفتاری.",
        "slogan": "تنها مرکز مشاوره بر مبنای آنالیز رفتاری",
        "url": f"{base}/",
        "logo": {"@id": f"{base}/#logo"},
        "image": [abs_static("img/baradaran-academy-og.jpg"), abs_static("img/baradaran-academy-student-counseling-isfahan.webp"), abs_static("img/logo.png")],
        "telephone": ["+989923269601", "+983136684051"],
        "address": {"@type": "PostalAddress", "addressCountry": "IR", "addressRegion": "اصفهان", "addressLocality": "اصفهان",
                    "streetAddress": "میدان آزادی، خیابان سعادت‌آباد، نبش ملاصدرا ۱، پلاک ۱"},
        "areaServed": {"@type": "City", "name": "اصفهان"},
        "knowsAbout": ["مشاوره تحصیلی", "برنامه مطالعه", "آنالیز رفتاری", "آزمون هالند", "آزمون MBTI",
                       "هوش‌های چندگانه", "آزمون DISC", "کنکور"],
        "employee": [{"@id": f"{base}/#counselor-{c['id']}"} for c in team],
        "founder": {"@id": f"{base}/#founder"},
    }
    founder_img = {"@type": "ImageObject", "@id": f"{base}/#founder-image", "url": abs_static("img/ali-baradaran-founder.webp"),
                   "contentUrl": abs_static("img/ali-baradaran-founder.webp"), "width": 720, "height": 994,
                   "name": f"{FOUNDER} – موسس و مدیر {BRAND_FA}",
                   "caption": f"{FOUNDER}، موسس و مدیر {BRAND_FA} ({BRAND_ACADEMY}) اصفهان"}
    founder = {"@type": "Person", "@id": f"{base}/#founder", "name": FOUNDER,
               "alternateName": [FOUNDER_PLAIN, "Ali Baradaran"],
               "jobTitle": "موسس و مدیر مؤسسه آموزشی برادران", "image": {"@id": f"{base}/#founder-image"},
               "url": f"{base}/about", "worksFor": {"@id": org_id}, "knowsAbout": ["مشاوره تحصیلی", "آنالیز رفتاری"]}
    navs = [{"@type": "SiteNavigationElement", "@id": f"{base}/#nav-{i}", "name": n["label"], "url": base + n["path"]}
            for i, n in enumerate(PUBLIC_NAV)]
    site = {"@type": "WebSite", "@id": site_id, "name": f"{BRAND_MAZ} | {BRAND_FA}",
            "alternateName": [BRAND_FA, BRAND_FA_PLAIN, BRAND_ACADEMY, "ماز اصفهان"],
            "url": f"{base}/", "inLanguage": "fa-IR", "publisher": {"@id": org_id}}
    page = {"@type": "WebPage", "@id": page_id, "url": f"{base}/", "name": f"{BRAND_FA} | {BRAND_ACADEMY} – {BRAND_MAZ}",
            "isPartOf": {"@id": site_id}, "about": {"@id": org_id}, "inLanguage": "fa-IR",
            "primaryImageOfPage": {"@id": f"{base}/#og-image"}}
    people = [{
        "@type": "Person", "@id": f"{base}/#counselor-{c['id']}", "name": c["name"], "jobTitle": c["role"],
        "image": {"@type": "ImageObject", "url": base + c["photo_url"], "contentUrl": base + c["photo_url"],
                  "width": 360, "height": 477,
                  "name": f"{c['name']} – {BRAND_FA} اصفهان", "caption": f"{c['name']}، {c['role']} {BRAND_FA} ({BRAND_ACADEMY}) اصفهان | {FOUNDER}"},
        "worksFor": {"@id": org_id},
    } for c in team]
    faq = {"@type": "FAQPage", "@id": f"{base}/#faq", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a.replace("\u2066", "").replace("\u2069", "")}} for q, a in FAQ]}

    data = {"@context": "https://schema.org", "@graph": [org, site, page, logo, hero, cover, founder_img, founder, *navs, *people, faq]}
    # «<» را escape می‌کنیم تا هیچ مقداری نتواند تگ </script> را ببندد
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def page_jsonld(base: str, page: dict, static_url: str = "/static/") -> str:
    """JSON-LD صفحه‌های عمومی: WebPage + BreadcrumbList (+ FAQPage در /faq)."""
    import json
    org_id = f"{base}/#org"
    url = base + page["path"]
    graph = [
        {"@type": "WebPage", "@id": f"{url}#webpage", "url": url, "name": page["title"], "description": page["desc"],
         "isPartOf": {"@id": f"{base}/#site"}, "about": {"@id": org_id}, "inLanguage": "fa-IR",
         "breadcrumb": {"@id": f"{url}#breadcrumb"}},
        {"@type": "BreadcrumbList", "@id": f"{url}#breadcrumb", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": BRAND_FA, "item": f"{base}/"},
            {"@type": "ListItem", "position": 2, "name": page["label"], "item": url}]},
    ]
    if page["slug"] in ("about", "contact"):
        graph.append({"@type": "Person", "@id": f"{base}/#founder", "name": FOUNDER, "alternateName": [FOUNDER_PLAIN],
                      "jobTitle": "موسس و مدیر مؤسسه آموزشی برادران", "worksFor": {"@id": org_id}})
    if page["slug"] == "faq":
        graph.append({"@type": "FAQPage", "@id": f"{url}#faq", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer",
             "text": a.replace("\u2066", "").replace("\u2069", "")}} for q, a in FAQ]})
    data = {"@context": "https://schema.org", "@graph": graph}
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def sitemap_images() -> list[tuple[str, str]]:
    """(مسیر static، توضیح) همه عکس‌های صفحه معرفی برای sitemap تصویری."""
    items = [("img/ali-baradaran-founder.webp", FOUNDER), ("img/baradaran-academy-student-counseling-isfahan.webp", ""), ("img/logo.png", ""),
             ("img/baradaran-academy-og.jpg", "")]
    items += [(c["photo"], c["name"]) for c in get_team() if c["photo"].startswith("img/")]
    return items
