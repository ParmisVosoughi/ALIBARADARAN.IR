# Database ERD

## 1. اصول مدل‌سازی

- همه جدول‌های دامنه دارای `id UUID PK`, `organization_id UUID FK`, `created_at`, `updated_at` و برای رکوردهای حساس `created_by` هستند.
- داده آزمون و نمره‌گذاری append-only/versioned است؛ تغییر در نسخه Published ممنوع.
- پاسخ Submitted و ScoreResult immutable هستند؛ اصلاح با نسخه/رکورد جانشین انجام می‌شود.
- تمام FKهای tenant-scoped با constraint یا trigger باید یک `organization_id` مشترک داشته باشند.
- حذف فیزیکی داده حساس فقط در job رسمی retention؛ عملیات عادی soft-delete/status transition است.

## 2. ERD مفهومی

```mermaid
erDiagram
  ORGANIZATION ||--o{ USER : contains
  USER ||--o{ USER_ROLE : has
  ROLE ||--o{ USER_ROLE : grants
  ROLE ||--o{ ROLE_PERMISSION : includes
  PERMISSION ||--o{ ROLE_PERMISSION : maps

  USER ||--o{ SUPERVISOR_COUNSELOR_RELATION : supervisor
  USER ||--o{ SUPERVISOR_COUNSELOR_RELATION : counselor
  USER ||--o{ COUNSELOR_STUDENT_RELATION : counselor
  STUDENT_PROFILE ||--o{ COUNSELOR_STUDENT_RELATION : student
  USER ||--|| STUDENT_PROFILE : account

  TEST ||--o{ TEST_VERSION : versions
  TEST_VERSION ||--o{ TEST_ITEM : contains
  TEST_VERSION ||--o{ TEST_SUBSCALE : defines
  TEST_SUBSCALE ||--o{ TEST_SUBSCALE_ITEM : maps
  TEST_ITEM ||--o{ TEST_SUBSCALE_ITEM : belongs
  TEST_VERSION ||--o{ OPTION_SET : uses
  OPTION_SET ||--o{ TEST_OPTION : contains
  TEST_VERSION ||--o{ SCORING_VERSION : scored_by
  SCORING_VERSION ||--o{ SCORING_RULE : contains
  SCORING_VERSION ||--o{ INTERPRETATION_BAND : contains
  TEST_VERSION ||--o{ TEST_APPROVAL : approvals

  STUDENT_PROFILE ||--o{ TEST_ASSIGNMENT : receives
  TEST_VERSION ||--o{ TEST_ASSIGNMENT : pins
  SCORING_VERSION ||--o{ TEST_ASSIGNMENT : pins
  TEST_ASSIGNMENT ||--o{ TEST_ATTEMPT : attempts
  TEST_ATTEMPT ||--o{ TEST_RESPONSE : answers
  TEST_ATTEMPT ||--o| SCORE_RESULT : produces
  SCORE_RESULT ||--o{ SUBSCALE_RESULT : includes
  SCORE_RESULT ||--o{ COUNSELOR_REVIEW : reviewed
  SCORE_RESULT ||--o{ SUPERVISOR_REVIEW : supervised
  COUNSELOR_REVIEW ||--o{ COUNSELOR_NOTE : notes
  SUPERVISOR_REVIEW ||--o{ SUPERVISOR_NOTE : notes

  USER ||--o{ AUDIT_EVENT : actor
  USER ||--o{ SECURITY_EVENT : actor
  USER ||--o{ NOTIFICATION : recipient
```

## 3. موجودیت‌ها و کلیدها

### Identity و tenancy

| Table | PK/FK مهم | محدودیت‌های کلیدی |
|---|---|---|
| `organization` | `id PK` | `slug UNIQUE`, `status` |
| `user` | `id PK`, `organization_id FK` | `email` unique per org، `status`, `password_hash`, `mfa_enabled` |
| `role` | `id PK` | system roles immutable |
| `permission` | `id PK` | `code UNIQUE` |
| `user_role` | `user_id FK`, `role_id FK` | unique active pair، effective dates |
| `role_permission` | composite PK | permission catalog |
| `student_profile` | `id PK`, `user_id FK UNIQUE` | school grade، optional norm sex only when required |

### Hierarchy relations

| Table | Keys | Constraints |
|---|---|---|
| `supervisor_counselor_relation` | `supervisor_id`, `counselor_id` | exclusion/partial unique: one active supervisor per counselor; both roles validated; same org |
| `counselor_student_relation` | `counselor_id`, `student_profile_id` | partial unique: one active counselor per student; transfer preserves old row |

هر رابطه `valid_from`, `valid_to`, `status`, `created_by`, `transfer_reason` دارد. Query authorization باید زمان رخداد را نیز در دسترسی به داده قدیمی لحاظ کند.

### Test definition و versioning

| Table | Keys | Constraints |
|---|---|---|
| `test` | `id PK` | `code UNIQUE per org/global`, stable identity |
| `test_version` | `id PK`, `test_id FK` | unique `(test_id, version_number)`؛ lifecycle و verification جدا؛ immutable after Verified |
| `option_set` | `id PK`, `test_version_id FK` | reusable within one version only |
| `test_option` | `id PK`, `option_set_id FK` | unique order/code؛ `raw_value` و `score_value` integer/nullable for Draft |
| `test_item` | `id PK`, `test_version_id FK`, `option_set_id FK` | unique `(test_version_id,item_number)`؛ source page |
| `test_subscale` | `id PK`, `test_version_id FK` | min/max nullable until verified |
| `test_subscale_item` | composite FK | unique item per subscale؛ coverage validator detects missing/duplicate |
| `scoring_version` | `id PK`, `test_version_id FK` | version and hash unique؛ immutable after approval |
| `scoring_rule` | `id PK`, `scoring_version_id FK` | deterministic JSON expression; source page mandatory |
| `interpretation_band` | `id PK`, `scoring_version_id FK` | PostgreSQL range with exclusion constraint preventing overlap |
| `test_approval` | `id PK`, version FKs | approver role, timestamps, source artifact hash, decision |
| `source_ambiguity` | `id PK`, optional version FK | severity, blocker, status, expert question |

### Execution

| Table | Keys | Constraints |
|---|---|---|
| `test_assignment` | `id PK`, student/test/scoring version FKs | only Published version; counselor relation active; due date |
| `test_attempt` | `id PK`, assignment FK | partial unique one active attempt; state machine; submitted_at |
| `test_response` | `id PK`, attempt/item FKs | unique `(attempt_id,item_id)`؛ immutable after submit |
| `score_result` | `id PK`, attempt FK UNIQUE, scoring_version FK | raw total nullable if source has no total; verification snapshot; calculation trace encrypted/restricted |
| `subscale_result` | `id PK`, score_result/subscale FKs | unique per subscale |
| `counselor_review` | `id PK`, score_result/counselor FKs | separate from auto result; decision enum |
| `supervisor_review` | `id PK`, score_result/supervisor FKs | independent supervisory outcome |
| `counselor_note` / `supervisor_note` | review FK | append-only revisions; no cross-edit |

### Audit, security, notifications

| Table | Key fields | Notes |
|---|---|---|
| `audit_event` | actor, action, entity_type/id, before/after hash, request_id, occurred_at | no raw psychological answers in generic payload |
| `security_event` | actor nullable, event_type, resource, reason, IP hash, user_agent hash | all 403/IDOR attempts recorded |
| `notification` | recipient, type, non-sensitive payload, read_at | Student notification never contains result |
| `report_export` | result FK, requester, watermark id, expires_at | download/print audit |

## 4. Constraints مهم

```sql
-- one active counselor per student
CREATE UNIQUE INDEX uq_active_student_counselor
ON counselor_student_relation(student_profile_id)
WHERE status = 'ACTIVE' AND valid_to IS NULL;

-- one active supervisor per counselor
CREATE UNIQUE INDEX uq_active_counselor_supervisor
ON supervisor_counselor_relation(counselor_id)
WHERE status = 'ACTIVE' AND valid_to IS NULL;

-- immutable submitted answers is enforced by trigger/service
-- interpretation bands cannot overlap for one scoring version
ALTER TABLE interpretation_band
ADD CONSTRAINT no_overlapping_bands
EXCLUDE USING gist (scoring_version_id WITH =, score_range WITH &&);
```

## 5. Versioning و reproducibility

- Assignment هر دو FK `test_version_id` و `scoring_version_id` را pin می‌کند.
- ScoreResult علاوه بر FK، `test_content_hash`, `scoring_hash`, `source_pages_snapshot` و `verification_status_snapshot` را ذخیره می‌کند.
- Re-score خودکار نتایج قدیمی ممنوع است. عملیات رسمی re-score یک `score_result_revision` جدید با `supersedes_score_result_id` و Audit می‌سازد.
- نسخه جدید TestVersion یا ScoringVersion هیچ UPDATE روی response/result قبلی اجرا نمی‌کند.

## 6. Query authorization

Repositoryها هیچ `findUnique(id)` بدون tenant/scope ندارند. الگوی مجاز:

```sql
SELECT sr.*
FROM score_result sr
JOIN test_attempt ta ON ta.id = sr.attempt_id
JOIN test_assignment a ON a.id = ta.assignment_id
JOIN counselor_student_relation csr
  ON csr.student_profile_id = a.student_profile_id
WHERE sr.id = :result_id
  AND sr.organization_id = :organization_id
  AND csr.counselor_id = :current_user_id
  AND csr.status = 'ACTIVE';
```

برای Student هیچ query path به `score_result` تعریف نمی‌شود و guard پیش از repository پاسخ 403 می‌دهد.
