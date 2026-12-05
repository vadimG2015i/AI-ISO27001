# TASK 6.3.1 — Risk Assessment & Treatment Engine

Status: **PASS (deterministic tests); live LLM not involved; no commits**
Date: 2026-11-26
Scope: risk assessment and treatment on top of the existing RBAC, project
isolation, audit and reporting layers. No new dependencies, no destructive git
operations, no LLM call in risk/report paths.

## 1. Objective and boundaries

A Risk is a user-created assessment, independent from a Finding. Findings may be
linked for traceability, but the finding remains the source of truth. The engine
uses the existing `UserContext`/RBAC/`AuditLogger` and project-scoped queries; it
does not create a parallel role or audit system.

The numeric methodology is data, not hidden business logic: a versioned
`RiskAssessmentProfile` defines scales, thresholds and required fields. The
bundled `DEMO_5X5` profile is explicitly marked as an example and is not
presented as an ISO-mandated matrix.

## 2. New contracts and profile engine

`src/iso_assistant/risk/contracts.py`:

* `RiskLifecycleStatus`: DRAFT, ASSESSED, TREATMENT_PLANNED, IN_PROGRESS,
  PENDING_REVIEW, TREATED, ACCEPTED, CLOSED.
* `TreatmentOption`: MODIFY, AVOID, SHARE, RETAIN.
* `ImplementationStatus`: PLANNED, IN_PROGRESS, COMPLETED, CANCELLED.
* `RiskLevel`: LOW, MEDIUM, HIGH, CRITICAL.
* Closed Pydantic v2 views: `RiskView`, `RiskSummary`, `RiskTreatmentView`,
  `RiskReviewView`, `RiskHistoryEntry`.
* Errors: `RiskError`, `RiskNotFoundError`, `RiskIntegrityError`,
  `RiskTransitionError`, `RiskAcceptanceError`.

`src/iso_assistant/risk/profiles.py`:

* `RiskAssessmentProfile` with id/version, scales, thresholds and
  `required_fields`.
* `DEMO_5X5_PROFILE` (`is_example=True`, explicit non-ISO-mandate note).
* `get_profile`, `list_profiles`, `calculate_risk_level`, `risk_score`.
* Deterministic score = likelihood × impact; invalid/non-integer ratings fail
  closed.

## 3. Persistence

`src/iso_assistant/db/models.py` adds:

* `Risk` (`risks`): project FK, title/category/description, source finding ids
  and affected assets as JSON-as-Text, methodology id/version, likelihood,
  impact, inherent level, treatment status, owner, created/updated timestamps.
* `RiskTreatment` (`risk_treatments`): option, plan, responsible user, due date,
  implementation status, expected residual likelihood/impact and residual level.
* `RiskReview` (`risk_reviews`): reviewer, previous/new state, decision, comment,
  reviewed timestamp.

`src/iso_assistant/db/connection.py` creates the three tables additively with
`checkfirst`; existing tables and data are not altered.

`src/iso_assistant/constants.py` adds the required audit actions:
`RISK_CREATED`, `RISK_ASSESSED`, `RISK_TREATMENT_PLANNED`,
`RISK_SUBMITTED_FOR_REVIEW`, `RISK_TREATMENT_REVIEWED`, `RISK_ACCEPTED`,
`RISK_CLOSED`, `RISK_FINDING_LINKED`, `RISK_FINDING_UNLINKED`. Duplicate legacy
`RISK_CREATED`/`RISK_ACCEPTED` enum members were removed.

## 4. Service layer

`src/iso_assistant/services/risk_assessment_service.py` implements:

* `create_risk`, `link_findings`, `unlink_finding`.
* `calculate_risk_level`, `assess_risk`.
* `create_treatment_plan`, `update_treatment_progress`, `submit_for_review`,
  `review_treatment`, `accept_risk`, `close_risk`.
* `get_risk`, `list_risks`, `get_risk_history`.

Rules enforced:

* every operation revalidates trusted context, permission and project access;
* source findings must belong to the same project;
* lifecycle transitions are validated against an explicit transition map;
* acceptance requires `ACCEPT_RISK`, a non-empty justification and a saved
  residual level from a treatment plan;
* closure requires an owner, at least one treatment, and an acceptance review
  when the risk is accepted;
* the LLM never changes risk state and never accepts a risk;
* audit rows are written in the caller transaction and committed with the change.

## 5. UI

`ui/risk_register.py` adds a presentation-only Risk Register:

* List, Create, Assess & treat, Detail views.
* All reads/writes go through `RiskAssessmentService`; no direct SQL and no
  `UserContext` construction.
* The create view exposes the profile registry and labels the 5x5 profile as an
  example.
* The detail view renders treatments, reviews and history.

`ui/automation_center.py` adds the `Risk Register` navigation entry.

## 6. Assessment Report integration

`src/iso_assistant/reports/contracts.py` adds `ReportRisk` and `RiskOverview`;
`AssessmentReportSnapshot` gains an optional `risk_overview` field. It is optional
so previously stored snapshots without the field remain valid.

`AssessmentReportService` now loads project risks and the builder emits a
deterministic overview (total, level counts, status counts, per-risk rows and
residual level). Existing snapshots are never rewritten; a new report version is
a new row.

`ui/assessment_reports.py` renders the risk overview when present, with the same
example-profile caveat. Export formats and their schemas are unchanged.

## 7. Defects found and fixed

1. **Duplicate audit enum members** prevented import (`RISK_CREATED` defined
   twice); removed the duplicates.
2. **Transition validation did not persist the new status**; `_transition` now
   sets `risk.treatment_status`.
3. **Stale relationship caches** made newly added treatments/reviews invisible to
   the returned view; child collections are expired before building the view.
4. **Naive/aware datetime comparison** from SQLite could raise `TypeError`;
   timestamps are normalized for deterministic sorting.
5. **Submit-for-review accepted `TREATMENT_PLANNED`** although the transition map
   only allowed `IN_PROGRESS`; the service now requires `IN_PROGRESS`.
6. **UI passed a trusted session where a `UserContext` was expected** in the
   action view; corrected.

## 8. Tests

New tests:

* `tests/unit/risk/test_risk_profiles.py` — profile registry, example marking,
  deterministic thresholds, invalid ratings.
* `tests/integration/services/test_risk_assessment_service.py` — creation,
  linkage, assessment, full treatment lifecycle, rework, acceptance/closure
  preconditions, RBAC, project isolation, history/audit, filters.
* `tests/integration/test_risk_register_ui.py` — empty/create/assess/detail views
  and pure row builders using a fake Streamlit module.
* `tests/integration/services/test_assessment_report_service.py` — added risk
  overview and legacy-snapshot compatibility coverage.

Exact commands and results:

```
pytest tests/unit/risk tests/integration/services/test_risk_assessment_service.py \
       tests/integration/test_risk_register_ui.py tests/unit/reports \
       tests/integration/services/test_assessment_report_service.py \
       tests/integration/test_assessment_reports_ui.py \
       tests/integration/test_e2e_assessment_pipeline.py tests/unit/analysis \
       tests/integration/analysis \
       tests/integration/automation/test_iso_document_processing_workflow.py \
       tests/unit/test_provenance_extraction.py
-> 144 passed, 1 skipped

ruff check <changed risk/report/UI/test files>
-> All checks passed
```

The skipped test is the opt-in live LLM smoke test (`NOT RUN`).

## 9. Live LLM and manual checks

* Live LLM: **NOT RUN**. Risk assessment and reporting are deterministic and do
  not call a provider.
* Manual browser/Playwright UI verification: **NOT performed**.
* PDF visual inspection: **NOT performed** (unchanged from TASK 6.2.7).

## 10. Changed / new files

New:

* `src/iso_assistant/risk/__init__.py`
* `src/iso_assistant/risk/contracts.py`
* `src/iso_assistant/risk/profiles.py`
* `src/iso_assistant/services/risk_assessment_service.py`
* `ui/risk_register.py`
* `tests/unit/risk/test_risk_profiles.py`
* `tests/integration/services/test_risk_assessment_service.py`
* `tests/integration/test_risk_register_ui.py`
* this report.

Modified:

* `src/iso_assistant/constants.py`
* `src/iso_assistant/db/models.py`
* `src/iso_assistant/db/connection.py`
* `src/iso_assistant/services/__init__.py`
* `src/iso_assistant/reports/contracts.py`
* `src/iso_assistant/services/assessment_report_service.py`
* `ui/assessment_reports.py`
* `ui/automation_center.py`
* `tests/integration/services/test_assessment_report_service.py`.

No git reset/checkout/clean/stash/restore, no commit/push, no dependency installs,
no deletion of existing artifacts or user data.

## 11. Conclusion

The risk engine is deterministic, project-isolated, RBAC-guarded and audited. It
supports the full lifecycle from draft through treatment, review, acceptance and
closure, and it feeds an immutable report overview without mutating historical
snapshots. Live LLM and manual UI checks are explicitly marked NOT RUN rather
than claimed.