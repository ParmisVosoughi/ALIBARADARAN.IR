# ACCEPTANCE TESTS — Given / When / Then

## AT-001 Student cannot retrieve result via API
**Given** یک Student مالک Attempt ارسال‌شده و ScoreResult موجود است  
**When** `GET /v1/results/{id}` یا URL مستقیم report را فراخوانی می‌کند  
**Then** API باید 403 بدهد، body هیچ score/وجود رکوردی افشا نکند و SecurityEvent ثبت شود.

## AT-002 Submit receipt contains no result
**Given** Student همه پاسخ‌ها را کامل کرده است  
**When** Attempt را Submit می‌کند  
**Then** response فقط receipt id/status/message دارد و total/subscale/band/trace در JSON وجود ندارد.

## AT-003 Counselor isolation
**Given** Student-A رابطه فعال با Counselor-A دارد  
**When** Counselor-B پروفایل، پاسخ یا نتیجه Student-A را با ID مستقیم درخواست می‌کند  
**Then** 403 و SecurityEvent؛ repository نباید رکورد را بدون relation join بخواند.

## AT-004 Supervisor isolation
**Given** Counselor-A زیرمجموعه Supervisor-A و Counselor-B زیرمجموعه Supervisor-B است  
**When** Supervisor-A داده Student متعلق به Counselor-B را درخواست می‌کند  
**Then** 403 و هیچ metadata روان‌سنجی برگردانده نمی‌شود.

## AT-005 Historical result is stable after new version
**Given** Attempt-1 با TestVersion-1 و ScoringVersion-1 نمره‌گذاری شده است  
**When** TestVersion-2 یا ScoringVersion-2 منتشر می‌شود  
**Then** ScoreResult Attempt-1، hashes، item scores و interpretation آن بدون تغییر باقی می‌مانند.

## AT-006 Ambiguous test cannot be published
**Given** TestVersion دارای SourceAmbiguity باز با `blocks_publication=true` است  
**When** Technical Admin درخواست publish می‌دهد  
**Then** transaction با `OPEN_SOURCE_AMBIGUITY` رد و AuditEvent ثبت می‌شود.

## AT-007 Reverse-scored item
**Given** Harter candidate و سؤال 3 معکوس است  
**When** پاسخ «هیچ وقت» انتخاب می‌شود  
**Then** item score باید 5 باشد؛ پاسخ «تقریباً همیشه» باید 1 باشد؛ trace باید mapping و صفحه 48 را نشان دهد.

## AT-008 Non-reverse item
**Given** Harter سؤال 1 مستقیم است  
**When** پاسخ «هیچ وقت» انتخاب می‌شود  
**Then** item score برابر 1 است.

## AT-009 Interpretation bands do not overlap
**Given** هر ScoringVersion دارای InterpretationBand است  
**When** migration/import اجرا می‌شود  
**Then** DB exclusion constraint و validator هر overlap/gap غیرمجاز را رد می‌کنند؛ هر score حداکثر یک band دارد.

## AT-010 Submitted responses are immutable
**Given** Attempt در وضعیت SUBMITTED است  
**When** Student یا Counselor endpoint update response را فراخوانی می‌کند  
**Then** 409/403 و هیچ UPDATE انجام نمی‌شود؛ reopen فقط permission + reason + revision دارد.

## AT-011 Only Published test is assignable
**Given** TestVersion وضعیت DRAFT یا NEEDS_EXPERT_REVIEW یا VERIFIED ولی نه PUBLISHED دارد  
**When** Counselor آن را assign می‌کند  
**Then** 422 `TEST_VERSION_NOT_PUBLISHED`.

## AT-012 Study habits missing item 39 is detected
**Given** importer نگاشت صفحه 8 را دریافت می‌کند  
**When** coverage validation اجرا می‌شود  
**Then** missing item 39 گزارش، version non-publishable و subscale scoring disabled می‌شود.

## AT-013 Jinks item 27/malformed reverse key blocks scoring
**Given** candidate جینک و مورگان 30 item دارد  
**When** scoring validation اجرا می‌شود  
**Then** uncovered item 27 و incomplete bijective option mapping خطا می‌دهد و هیچ ScoreResult تولید نمی‌شود.

## AT-014 Technical Admin default deny
**Given** Technical Admin مجوز فنی معمول دارد  
**When** result content را درخواست می‌کند  
**Then** 403؛ فقط با break-glass ثبت‌شده و محدود امکان دسترسی است.

## AT-015 Counselor note separation
**Given** Counselor note و Supervisor note موجود است  
**When** Supervisor تلاش به ویرایش Counselor note می‌کند  
**Then** 403؛ فقط SupervisorNote مستقل می‌تواند اضافه کند.

## AT-016 No longitudinal analytics
**Given** یک Student چند Attempt از یک Test دارد  
**When** پرونده باز می‌شود  
**Then** فقط فهرست مستقل بر اساس تاریخ نمایش داده می‌شود و API هیچ trend/delta/prediction field ندارد.

## AT-017 No external AI interpretation
**Given** ScoreResult آماده است  
**When** auto interpretation ساخته می‌شود  
**Then** متن باید دقیقاً از InterpretationBand نسخه قفل‌شده باشد؛ هر متن آزاد یا توصیه درمانی تست را fail می‌کند.

## AT-018 Audit on sensitive view/export
**Given** Counselor مجاز result را مشاهده یا export می‌کند  
**When** عملیات موفق است  
**Then** AuditEvent شامل actor/resource/action/time ثبت می‌شود، بدون ذخیره raw answer در payload عمومی.
