# Product Requirements — پلتفرم آزمون‌های روان‌شناختی و تحصیلی

## 1. هدف و محدوده

سامانه یک پلتفرم فارسی، راست‌چین، چندسازمانی و نسخه‌پذیر برای تخصیص، اجرای امن، ذخیره پاسخ، نمره‌گذاری مبتنی بر منبع و بازبینی انسانی آزمون‌های پیوست است. سامانه **ابزار تشخیص پزشکی یا روان‌پزشکی نیست** و حق تولید تشخیص، توصیه درمانی، استنباط خطر، رتبه‌بندی دانش‌آموزان یا تفسیر خارج از متن صریح PDF را ندارد.

مرحله حاضر شامل تحلیل منبع، معماری، مدل داده، RBAC، کاتالوگ آزمون، قواعد نمره‌گذاری، ابهام‌ها، امنیت، تست پذیرش و اسکلت Backend است. طراحی نهایی UI در این مرحله انجام نمی‌شود.

## 2. اصول غیرقابل مذاکره

1. PDF منبع اصلی متن، گزینه‌ها، کلید و تفسیر است؛ OCR فقط ابزار کمکی است.
2. هیچ قاعده روان‌سنجی با دانش عمومی، نسخه رایج یا حدس تکمیل نمی‌شود.
3. فقط TestVersion دارای `verification_status=VERIFIED` و سپس `lifecycle_status=PUBLISHED` قابل تخصیص است.
4. دانش‌آموز هرگز نمره کل، خرده‌مقیاس، band، تفسیر، پاسخ خام، یادداشت یا نمودار نتیجه را دریافت نمی‌کند؛ API نتیجه برای Student همیشه 403 است.
5. نمره‌گذاری فقط در Backend و با نسخه قفل‌شده انجام می‌شود.
6. نتیجه قدیمی همیشه با همان `test_version_id` و `scoring_version_id` بازسازی می‌شود و با انتشار نسخه جدید تغییر نمی‌کند.
7. هیچ تحلیل روند، پیشرفت، پسرفت، مقایسه زمانی، پیش‌بینی یا مقایسه با دیگران ایجاد نمی‌شود.
8. تفسیر خودکار فقط بازنمایی deterministic قواعد صریح PDF است و با برچسب «نیازمند بررسی مشاور» ذخیره می‌شود.

## 3. نقش‌ها

- **Student**: مشاهده و تکمیل Assignmentهای خودش؛ عدم دسترسی مطلق به نتیجه.
- **Counselor**: دسترسی فقط به دانش‌آموزانی که رابطه فعال با او دارند؛ تخصیص نسخه Published؛ مشاهده نتیجه و ثبت بازبینی.
- **Supervisor Counselor**: دسترسی فقط به مشاوران زیرمجموعه فعال و دانش‌آموزان آنان؛ یادداشت نظارتی مستقل.
- **Technical Admin**: مدیریت فنی کاربران، روابط، نسخه‌ها و Audit؛ بدون دسترسی پیش‌فرض به محتوای روان‌سنجی.
- **Psychometric Approver**: بررسی منبع، تأیید هش سؤال‌ها و قواعد، تغییر وضعیت Verified؛ امکان مشاهده تعریف آزمون و داده ساختگی، نه لزوماً پرونده واقعی دانش‌آموز.

## 4. نیازمندی‌های کارکردی

### 4.1 مدیریت سازمان و روابط
- Organization tenant boundary اجباری است.
- هر Counselor در هر زمان حداکثر یک Supervisor فعال دارد.
- هر Student در هر زمان حداکثر یک Counselor فعال دارد.
- انتقال رابطه تاریخچه را حفظ و AuditEvent تولید می‌کند.
- دسترسی رکوردی با رابطه فعال و بازه زمانی کنترل می‌شود، نه فقط role.

### 4.2 تعریف و نسخه‌بندی آزمون
- Test هویت پایدار ابزار و TestVersion snapshot غیرقابل‌ویرایش سؤال‌ها، گزینه‌ها و دستورالعمل است.
- ScoringVersion snapshot مستقل قواعد محاسبه، band و `calculation_trace_schema` است.
- تغییر متن سؤال، ترتیب، گزینه، score، کلید معکوس، خرده‌مقیاس، cutoff، تفسیر یا دستورالعمل نسخه جدید می‌سازد.
- هر نسخه دارای هش منبع، هش محتوای آزمون و هش قواعد است.
- نسخه دارای ambiguity حل‌نشده نمی‌تواند Verified یا Published شود.

### 4.3 تخصیص و اجرای آزمون
- Counselor فقط نسخه Published را به Student متعلق به خود تخصیص می‌دهد.
- هر Assignment فقط یک Attempt فعال دارد.
- Autosave قبل از Submit مجاز است؛ Submit اتمیک و پاسخ‌ها پس از آن immutable است.
- Reopen فقط با permission، علت، AuditEvent و ایجاد revision lineage مجاز است.
- Student بعد از Submit فقط رسید «پاسخ‌های شما با موفقیت ثبت شد» می‌بیند.

### 4.4 نمره‌گذاری و بازبینی
- Scoring job در transaction بعد از Submit اجرا می‌شود.
- خروجی شامل item score، subscale score، total فقط در صورت تعریف منبع، band فقط در صورت قاعده تأییدشده، source pages و calculation trace است.
- وضعیت نتیجه پس از محاسبه `PENDING_COUNSELOR_REVIEW` است.
- Counselor می‌تواند approve/reject/needs revision ثبت کند؛ نتیجه خودکار از یادداشت انسانی جداست.
- Supervisor یادداشت اصلی Counselor را ویرایش نمی‌کند.

### 4.5 گزارش
- گزارش PDF محرمانه فقط برای کاربران مجاز، با watermark، شناسه دانلودکننده، زمان و AuditEvent.
- هیچ گزارش Student-facing شامل نتیجه وجود ندارد.
- داشبوردها فقط آمار عملیاتی مانند تعداد Assigned/Submitted/Pending Review دارند، نه میانگین روان‌شناختی یا رتبه‌بندی.

## 5. وضعیت‌های دامنه

### TestVersion lifecycle
`DRAFT -> NEEDS_EXPERT_REVIEW -> VERIFIED -> PUBLISHED -> RETIRED`

### Assignment/Attempt workflow
`DRAFT -> ASSIGNED -> STARTED -> SUBMITTED -> AUTO_SCORED -> PENDING_COUNSELOR_REVIEW -> COUNSELOR_APPROVED | NEEDS_REVISION -> SUPERVISOR_REVIEWED -> ARCHIVED` و `CANCELLED` فقط پیش از Start.

## 6. نیازمندی‌های غیرکارکردی

- PostgreSQL، Prisma، Backend TypeScript/NestJS، OpenAPI و validation برای همه ورودی‌ها.
- Integer scoring؛ Float برای نمره‌گذاری ممنوع مگر منبع بعدی صریحاً نیاز داشته باشد.
- Row-level authorization در service/repository و defense-in-depth با PostgreSQL RLS پیشنهادی.
- encryption in transit، secure password hashing، MFA برای نقش‌های حرفه‌ای، session کوتاه‌عمر، rate limit و brute-force defense.
- Structured log بدون پاسخ یا نتیجه روان‌شناختی؛ SecurityEvent جداگانه برای 403 و تلاش IDOR.
- داده Development/Test کاملاً ساختگی.
- migration، backup/restore، retention، legal hold و soft delete برای داده حساس.

## 7. معیارهای پذیرش مرحله صفر

- هر 78 صفحه PDF به‌صورت تصویری و متنی بازبینی شده است.
- هر 13 ابزار دارای رکورد کاتالوگ، صفحات منبع و وضعیت انتشار است.
- همه ابهام‌ها دارای شناسه، اثر، سؤال متخصص و workaround بدون حدس هستند.
- ماتریس RBAC شامل UI، API و record scope است.
- ERD شامل versioning، immutable snapshots، AuditEvent و SecurityEvent است.
- تست‌های Given/When/Then محدودیت Student و isolation روابط را پوشش می‌دهند.
- گزارش دور دوم Watcher هیچ خطای باز Critical/High مربوط به خروجی Actor ندارد؛ ابهام‌های منبع به‌صورت blockers کنترل‌شده باقی می‌مانند.
