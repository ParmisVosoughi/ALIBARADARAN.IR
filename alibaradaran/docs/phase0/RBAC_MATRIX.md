# RBAC Matrix

## علائم
- **A**: مجاز بدون شرط اضافی دامنه‌ای.
- **S**: مجاز فقط برای رکوردهای متعلق به خود کاربر.
- **R**: مجاز فقط با رابطه فعال و همان Organization.
- **P**: مجاز با permission ویژه، reason و Audit.
- **N**: غیرمجاز؛ API باید 403 بدهد، نه داده خالی گمراه‌کننده.

## ماتریس عملیات

| Operation / API permission | Student | Counselor | Supervisor Counselor | Technical Admin | Psychometric Approver | Record/API enforcement |
|---|---:|---:|---:|---:|---:|---|
| Login/logout/refresh own session | S | S | S | S | S | own identity only |
| View own profile | S | S | S | S | S | `/me` |
| View assigned tests | S | N | N | P | N | Student own assignment only |
| Start/autosave own attempt | S | N | N | N | N | assignment Student ID + state check |
| Submit own attempt | S | N | N | N | N | complete answers, atomic submit |
| Read own submitted raw answers | N | N | N | N | N | no Student endpoint; professional raw access separately permissioned |
| Read any score/result as Student | **N** | — | — | — | — | hard deny before DB; 403 + SecurityEvent |
| List own students | N | R | R via subordinate counselor | P | N | active relation + org |
| View student profile | N | R | R | P | N | no cross-counselor access |
| Assign Published test | N | R | N | P | N | counselor-student relation + Published status |
| Cancel unstarted assignment | N | R | N | P | N | only ASSIGNED, Audit |
| Reopen submitted attempt | N | P | P | P | N | dedicated permission, reason, revision |
| View raw answers | N | R+permission | R+permission | N default/P exceptional | N | field-level permission |
| View total/subscale/band | N | R | R | N default/P exceptional | N | result scope relation |
| View calculation trace | N | R+permission | R+permission | N | P on synthetic/approval context | highly restricted |
| Approve/reject auto result | N | R | N | N | N | assigned counselor only |
| Add counselor note | N | R | N | N | N | append-only own review |
| Edit counselor note | N | own draft only | N | N | N | supervisor cannot edit |
| Add supervisor note | N | N | R | N | N | subordinate scope |
| Mark needs supervisory review | N | R | R | N | N | Audit |
| Export confidential result PDF | N | R+permission | R+permission | N default/P exceptional | N | watermark + export event |
| View audit history for student | N | R limited | R limited | A metadata | N | content minimization |
| Create/disable users | N | N | N | A | N | Technical Admin |
| Manage roles/permissions | N | N | N | A | N | separation of duties |
| Link supervisor-counselor | N | N | N | A | N | same org; one active |
| Link/transfer student-counselor | N | N | N | A | N | reason + history |
| Create Draft TestVersion | N | N | N | A | P | definition permission |
| Edit Draft TestVersion | N | N | N | A | P | no edits after Verified |
| Mark NeedsExpertReview | N | N | N | A | A | open ambiguity required |
| Verify psychometric version | N | N | N | N | A | approver identity + hashes |
| Publish Verified version | N | N | N | A | co-sign/approval required | cannot publish with open blocker |
| Retire version | N | N | N | A | P | old assignments/results retained |
| View real psychological content | N | R | R | N default/P exceptional | N default | least privilege |
| View source definitions and scoring rules | N | R read | R read | A | A | no student data required |
| Resolve source ambiguity | N | N | N | N | A | answer + evidence attachment |

## Enforcement layers

1. **UI**: عناصر غیرمجاز نمایش داده نمی‌شوند؛ این فقط convenience است.
2. **API guard**: role/permission و explicit Student-result deny.
3. **Service policy**: state machine، relationship scope و purpose validation.
4. **Repository query**: `organization_id` و relation joins در هر query.
5. **Database**: FK tenant consistency، unique active relations و PostgreSQL RLS در production.
6. **Field serialization**: DTO Student هیچ فیلد result ندارد؛ endpoint submit فقط receipt برمی‌گرداند.
7. **Audit/Security**: 403 و access به result حساس ثبت می‌شود.

## Policyهای صریح

```text
DENY Student -> ScoreResult:* (absolute, non-overridable)
DENY TechnicalAdmin -> PsychologicalContent:* (default)
ALLOW Counselor -> ScoreResult:read WHEN active CounselorStudentRelation
ALLOW Supervisor -> ScoreResult:read WHEN active SupervisorCounselorRelation AND active CounselorStudentRelation
ALLOW PsychometricApprover -> TestDefinition/ScoringDefinition:approve; no implied student-record permission
```
