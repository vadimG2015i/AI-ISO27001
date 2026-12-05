# TASK 6.3.2 — Risk Treatment Monitoring, Continuous Review & Residual Risk Lifecycle

Status: **PASS (deterministic tests); live LLM not involved; no commits**
Date: 2026-11-26
Scope: extends TASK 6.3.1; no parallel risk system, no new permissions, no new
dependencies, no external notification delivery.

## 1. Existing-state map and extension points

Verified before coding:

* `Risk`, `RiskTreatment`, `RiskReview` and `RiskAssessmentService` from 6.3.1.
* `RiskAssessmentProfile` / `DEMO_5X5` scales and deterministic level calculation.
* Existing `UserContext`, `Permission`, `ROLE_PERMISSIONS`, `AuditLogger`.
* Existing Risk Register UI and `RiskOverview` in assessment reports.
* No pre-existing Notification Service; a minimal internal mechanism was added.
* Existing additive migration style in `db/connection.py` (`checkfirst`).

Decision: extend the existing `Risk` row and `RiskAssessmentService`; add child
tables for actions, review records, notifications and escalations. No duplicate
RBAC or audit mechanism.

## 2. Contracts

`src/iso_assistant/risk/contracts.py` adds:

* `TreatmentActionStatus`: PLANNED, IN_PROGRESS, BLOCKED, COMPLETED, CANCELLED.
* `ActionPriority`, `ReviewFrequency`, `ReviewType`, `NotificationType`,
  `NotificationStatus`, `EscalationStatus`.
* Views: `RiskTreatmentActionView`, `RiskReviewRecordView`,
  `RiskNotificationView`, `RiskEscalationView`, `TreatmentProgressView`.
* `RiskView` now carries initial/current/residual values, review schedule and
  child collections; `RiskSummary` carries monitoring columns.

## 3. Persistence

`Risk` gains current/residual assessment fields, review scheduling fields and
residual action links.

New tables:

* `risk_treatment_actions` — project/risk FKs, type, owner, planned start, due,
  completed, priority, status, progress, comment, blocked reason, timestamps.
* `risk_review_records` — immutable review history with previous/new likelihood,
  impact, level, strategy, action results, decision.
* `risk_notifications` — internal notification with unique
  `(project_id, dedupe_key)` to prevent duplicates.
* `risk_escalations` — internal escalation with optional action/review links.

Indexes cover `project_id`, `risk_id`, `status`, `due_date`, `next_review_at`.
`db/connection.py` creates the four tables additively with `checkfirst`.

## 4. Service layer

All operations are on `RiskAssessmentService`:

* Actions: create, update, assign, transition, list, get, progress.
* Reviews: schedule, perform, list, overdue, reschedule.
* Residual: assess, history, compare initial/current/residual.
* Notifications: generate due, list, mark read, list overdue treatments.
* Escalations: create, list, resolve.

Rules:

* Action transitions are validated; COMPLETED sets `completed_at` and 100%;
  BLOCKED requires a reason; CANCELLED requires a comment.
* Risk progress is the mean progress of non-cancelled actions; it cannot be set
  manually. Overdue is computed from `due_date` and status, never assigned.
* Review frequency is versioned per risk; CUSTOM requires interval days.
* Residual risk is a separate assessment using the existing profile; completing
  an action does not automatically lower residual risk.
* Initial likelihood/impact/level are never rewritten by residual assessment.
* Acceptance remains human-only (`ACCEPT_RISK`); accepted risks get a next review
  date and periodic review record.
* Notifications are internal only; no email/SMS/push integration.

## 5. RBAC and audit

Existing permissions only:

* `VIEW_PROJECT` for reads.
* `UPDATE_RISK` for actions, reviews, residual assessment and escalations.
* `ACCEPT_RISK` for acceptance decisions.

New audit actions: `TREATMENT_ACTION_CREATED`, `TREATMENT_ACTION_UPDATED`,
`TREATMENT_ACTION_ASSIGNED`, `TREATMENT_ACTION_STATUS_CHANGED`,
`TREATMENT_ACTION_COMPLETED`, `TREATMENT_ACTION_BLOCKED`,
`RISK_REVIEW_SCHEDULED`, `RISK_REVIEW_PERFORMED`, `RESIDUAL_RISK_ASSESSED`,
`RISK_ACCEPTANCE_REVIEWED`, `RISK_ESCALATED`, `RISK_ESCALATION_RESOLVED`.

## 6. UI

`ui/risk_register.py` now shows initial/current/residual, progress, owner, next
review, review status and overdue indicator. Detail includes treatment actions,
reviews, residual comparison, notifications/escalations and history. All access
is through the service layer.

`ui/assessment_reports.py` shows the extended risk overview columns.

## 7. Tests

New: `tests/integration/services/test_risk_monitoring_service.py` covers action
lifecycle, progress, overdue computation, review scheduling/performance,
residual immutability, notification dedupe/read, escalation lifecycle, RBAC and
project isolation.

Existing risk/report/UI/E2E tests were rerun.

```
pytest tests/unit/risk tests/integration/services/test_risk_assessment_service.py \
       tests/integration/services/test_risk_monitoring_service.py \
       tests/integration/test_risk_register_ui.py tests/unit/reports \
       tests/integration/services/test_assessment_report_service.py \
       tests/integration/test_assessment_reports_ui.py \
       tests/integration/test_e2e_assessment_pipeline.py tests/unit/analysis \
       tests/integration/analysis \
       tests/integration/automation/test_iso_document_processing_workflow.py \
       tests/unit/test_provenance_extraction.py
-> 156 passed, 1 skipped

ruff check <changed files>
-> All checks passed
```

The skipped test is the opt-in live LLM smoke test (`NOT RUN`).

## 8. Discrepancies / limitations

* No existing Notification Service was found; the task's minimal internal
  mechanism was implemented without external delivery.
* Manual browser/Playwright verification was **not performed**.
* Live LLM is not used and was **NOT RUN**.
* Existing legacy `RiskItem`/`risk_items` model is untouched; 6.3.1/6.3.2 use
  the newer `Risk` model.

## 9. Changed / new files

New: `tests/integration/services/test_risk_monitoring_service.py`, this report.

Modified: risk contracts, `RiskAssessmentService`, `Risk`/new models,
`db/connection.py`, `constants.py`, report contracts/builder, Risk Register UI,
Assessment Reports UI, existing tests.

No git reset/checkout/clean/stash/restore, no commit/push, no dependency installs.

## 10. Conclusion

Risk treatment monitoring is now part of the existing risk engine: actions,
reviews, residual risk, notifications and escalations are persisted, audited,
project-isolated and visible in the Risk Register and report overview. Manual
UI and live LLM checks remain explicitly NOT RUN / not performed.