# Roles and Access Control

## Student

May view assigned/started/completed assessment cards, start/continue an assignable attempt, autosave responses, and submit. The post-submit API and UI expose a receipt only. Student access to results, scores, classifications, interpretations, subscales, notes, traces, metadata, and PDFs is an absolute 403 and records a SecurityEvent.

## Counselor

May access only students linked by an active counselor–student relation in the same organization. May create synthetic/real accounts according to institutional policy, assign published assessments, view scoped professional results, add a counselor note/review, cancel an unstarted assignment, and formally reopen a submitted attempt with a reason. A previous counselor loses access to new data after transfer.

## Supervising counselor

May access only counselors linked by an active supervisor–counselor relation and the students actively linked to those counselors. May view scoped results, create an independent supervisory review/note, and mark re-review. Cannot edit the counselor's note.

## Technical administrator

May manage organization users, links, transfers, versions, and audit/security administration. Result content is denied by default; `result_content_permission` is an explicit exceptional flag and must be governed as break-glass access outside ordinary operations. Students and records remain organization-scoped.

## Psychometric approver

May approve/publish a source-verified assessment version with definition/scoring hashes. Publication does not occur for ambiguous definitions. This role does not automatically provide student-folder/result access.

## Enforcement layers

1. Authentication and disabled-account middleware.
2. Role checks.
3. Organization filter.
4. Active hierarchical relationship filter.
5. Workflow-state validation.
6. Object-level query scope and generic denial.
7. SecurityEvent/AuditEvent evidence without psychological payloads.


## تغییر نقش و نوع پنل مشاور (مدیر فنی)

**تغییر نقش** — «مدیریت کاربران» ← ستون عملیات ← «تغییر نقش»: بین مشاور، مشاور ناظر و مدیر ناظر.
- دانش‌آموز و مدیر فنی از این مسیر تغییر نمی‌کنند و نقش حساب خودتان هم قابل تغییر نیست.
- اگر مشاور دانش‌آموز فعال دارد، باید «مشاور جایگزین» انتخاب شود تا همهٔ دانش‌آموزان با `transfer_student` (با حفظ تاریخچه) منتقل شوند؛ بدون آن تغییر انجام نمی‌شود.
- پیوندهای فعال ناظر↔مشاور آن حساب پایان می‌یابد (سابقه می‌ماند). «نوع پنل» با خروج از نقش مشاور پاک می‌شود.
- در لاگ ممیزی: `user.role_changed`.

**نوع پنل** — همان‌جا برای مشاور: «انتقال به پنل». نقش مشاور می‌ماند (همهٔ قابلیت‌ها و دسترسی‌ها یکسان) و فقط صفحات ظاهری با قالب‌های اختصاصی پنل ساخته می‌شود (`UserProfile.panel`، `webui/panels.py`، قالب `*_alt.html`، `static/panel_alt.css`). لاگ: `user.panel_changed`. مایگریشن: `0042_userprofile_panel`.
