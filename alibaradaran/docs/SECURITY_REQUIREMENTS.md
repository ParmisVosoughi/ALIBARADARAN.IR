# SECURITY REQUIREMENTS

## 1. Data classification
- پاسخ‌ها، ScoreResult، notes و calculation trace: **Highly Sensitive Psychological/Educational Data**.
- مشخصات هویتی و روابط: Sensitive PII.
- Audit/Security metadata: Confidential.
- هیچ پاسخ یا نمره‌ای در URL، analytics، generic log یا error tracking payload قرار نمی‌گیرد.

## 2. Authentication
- Argon2id/bcrypt مناسب برای password hashing؛ هیچ رمز plaintext.
- MFA اجباری برای Technical Admin و Psychometric Approver، قابل‌اجبار برای Counselor/Supervisor.
- session کوتاه‌عمر، rotating refresh token، secure/httpOnly/sameSite cookies یا token storage امن.
- session revocation، device list و immediate account disable.
- rate limiting و progressive delay برای login؛ SecurityEvent برای brute force.

## 3. Authorization
- default deny؛ permission + organization + record relationship + workflow state.
- absolute deny Student برای هر ScoreResult/Review/Note/Report endpoint.
- Technical Admin بدون permission break-glass حق محتوای روان‌سنجی ندارد.
- break-glass نیازمند reason، محدوده زمانی کوتاه، approval و audit alert است.
- IDOR prevention: opaque UUID کافی نیست؛ هر query با tenant/relation join.

## 4. Database
- TLS connection، encryption-at-rest زیرساخت و field encryption برای raw answers/notes/trace در صورت امکان.
- PostgreSQL RLS به‌عنوان defense-in-depth.
- immutable submitted response و approved definition با trigger/policy.
- least-privilege DB users: migration، app، read-only audit جدا.
- backup encrypted، restore test و key rotation.

## 5. API
- Schema validation و reject unknown fields.
- CSRF protection برای cookie sessions؛ CORS allow-list.
- request size limits، rate limits، idempotency key برای submit.
- consistent 401/403/404 strategy بدون افشای وجود رکورد؛ درخواست Student به result صریحاً 403 و SecurityEvent.
- OpenAPI باید Student DTO را بدون result fields تعریف کند.

## 6. Application logging/audit
- Structured logs با request_id و actor_id pseudonymous؛ بدون item answer، score، interpretation یا note text.
- AuditEvent برای login/logout، role changes، relation transfer، assignment، submit، result view، review، export، publish/retire.
- SecurityEvent برای 403، IDOR pattern، brute force، invalid token و mass enumeration.
- audit append-only و tamper-evident hash chain پیشنهادی.

## 7. Reports/files
- PDF export server-side، watermark «محرمانه»، recipient/user/time/report id.
- short-lived signed download، no public bucket، content-disposition attachment، cache-control no-store.
- export/download/print event logged.

## 8. Privacy/ethics
- data minimization؛ جنسیت فقط برای آزمون‌هایی که norm منبع وابسته دارد و با policy مصوب.
- retention schedule و deletion workflow با legal hold.
- no external AI/analytics processing of responses without explicit approval and DPA.
- no real student data in dev/test; synthetic data only.
- no automated admission, punishment, diagnosis, treatment or self-harm inference.

## 9. Secure SDLC
- dependency lock، SCA، secret scan، SAST، migration check، unit/integration/e2e.
- code review اجباری برای authz/scoring/schema changes.
- threat model: IDOR، confused deputy، privilege escalation، tenant escape، stale relation، result leakage، version mutation.
- incident response playbook و immediate credential/session revocation.

## 10. Security acceptance gates
- تمام Student result paths 403.
- cross-counselor/supervisor tests pass.
- no open Critical/High Actor defect.
- no open ambiguity can be bypassed to Published.
- log inspection confirms no sensitive payload.
