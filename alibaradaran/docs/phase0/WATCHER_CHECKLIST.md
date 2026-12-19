# WATCHER CHECKLIST

## Source fidelity
- [ ] هر 78 صفحه rendered و بازبینی شده است.
- [ ] تعداد سؤال هر فرم با catalog برابر است.
- [ ] متن گزینه‌ها، تعداد ستون و ترتیب با تصویر کنترل شده است.
- [ ] direct/reverse key با صفحه نمره‌گذاری تطبیق دارد.
- [ ] هر item در subscale درست است؛ missing/duplicate گزارش شده است.
- [ ] theoretical min/max با option values و reverse mapping محاسبه شده است.
- [ ] total فقط در صورت تعریف منبع وجود دارد.
- [ ] bands overlap ندارند؛ قرارداد موقت به‌وضوح non-publishable است.

## Psychometric governance
- [ ] هر ambiguity شناسه، صفحه، اثر، expert question و workaround دارد.
- [ ] Draft/NeedsExpertReview قابل assign/publish نیست.
- [ ] Verified شدن نیازمند Psychometric Approver و hashes است.
- [ ] هیچ قانون از نسخه رایج یا دانش عمومی افزوده نشده است.

## Access control
- [ ] Student result absolute deny در UI/API/service/query/DTO/test وجود دارد.
- [ ] Counselor فقط active related students.
- [ ] Supervisor فقط subordinate counselors/students.
- [ ] Technical Admin content default deny.
- [ ] Psychometric Approver دسترسی تعریف دارد، نه دسترسی ضمنی پرونده واقعی.

## Data/versioning
- [ ] Assignment test/scoring version را pin می‌کند.
- [ ] Submitted response immutable است.
- [ ] تغییر نسخه نتایج قدیمی را تغییر نمی‌دهد.
- [ ] active relation uniqueness و tenant consistency enforce شده است.
- [ ] AuditEvent و SecurityEvent برای عملیات حساس وجود دارد.

## Security/privacy
- [ ] پاسخ/نمره در URL/log/analytics نیست.
- [ ] 403 و IDOR attempts ثبت می‌شوند.
- [ ] report watermark و short-lived download دارد.
- [ ] dev/test فقط synthetic data.
- [ ] هیچ diagnosis/treatment/ranking/trend/prediction تولید نمی‌شود.

## Deliverable quality
- [ ] ده فایل درخواستی موجود و غیرخالی است.
- [ ] WATCHER_REPORT.md و watcher-report.json معتبر هستند.
- [ ] JSON catalog parse و validation tests pass.
- [ ] backend schema/policy/scoring skeleton با docs سازگار است.
- [ ] Critical/High Actor defects در round 2 صفر است.
