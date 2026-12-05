# TASK 7.5.2 Completion Report

## 1. Objective

Deliver a risk review and reassessment workflow on top of the existing risk treatment and effectiveness services. The workflow provides scheduled, event-driven and manual reviews, review task lifecycle management, reassessment triggers, escalation queues, report visibility and UI management without changing historical snapshots.

## 2. Architecture

### 2.1 Domain and persistence

- Added review task states and reassessment trigger states to `iso_assistant.risk.contracts`.
- Extended `RiskReview` with review type, status, owner, due/start/complete timestamps, reason and source event fields.
- Added `RiskReassessmentTrigger` with a project-scoped dedupe key, event source, required action, status and resolution fields.
- Added `Risk.review_required`, `Risk.review_reason`, `Risk.last_review_at` and `Risk.reassessment_triggers`.
- Added schema version 10 migration `risk_review_workflow`; the migration is idempotent and creates the trigger table and indexes.

### 2.2 Service behavior

`RiskAssessmentService` now owns:

- `schedule_review`, `start_review`, `complete_review`, `return_review` and `reschedule_review`;
- `list_review_tasks` and `review_queue`;
- `list_reassessment_triggers`, `acknowledge_trigger` and `resolve_trigger`;
- `escalation_queue`.

All mutations require trusted context, project access and `UPDATE_RISK`; reads require `VIEW_PROJECT`. Review completion writes an immutable `RiskReviewRecord` and audit events. Completed reviews cannot be rescheduled or returned.

`ControlImplementationService` emits `CONTROL_EFFECTIVENESS_CHANGED` and `SOA_CONTROL_CHANGED` reassessment triggers for linked risks. Trigger creation is deduplicated by project, risk and source event.

### 2.3 Reporting and UI

- Report risk rows now include last review, next review, review-required, review reason and reassessment-required fields.
- PDF, DOCX and XLSX risk tables expose the new review fields.
- `ui/risk_register.py` adds review queue, review task actions, reassessment trigger acknowledgement/resolution and escalation views.
- Existing report snapshots remain immutable; new reports use the current snapshot version.

## 3. Changed and new files

### Source

- `src/iso_assistant/risk/contracts.py`
- `src/iso_assistant/db/models.py`
- `src/iso_assistant/db/migrations.py`
- `src/iso_assistant/services/risk_assessment_service.py`
- `src/iso_assistant/soa/implementation_service.py`
- `src/iso_assistant/soa/service.py`
- `src/iso_assistant/reports/contracts.py`
- `src/iso_assistant/services/assessment_report_service.py`
- `src/iso_assistant/reports/export_renderers.py`
- `ui/risk_register.py`

### Tests

- `tests/integration/services/test_risk_review_workflow_service.py`
- `tests/unit/test_risk_treatment_migration.py`

### Source appendices

- `docs/reports/task_7_5_2/source_appendices/A1_risk_contracts.py`
- `docs/reports/task_7_5_2/source_appendices/A2_db_models.py`
- `docs/reports/task_7_5_2/source_appendices/A3_db_migrations.py`
- `docs/reports/task_7_5_2/source_appendices/A4_risk_assessment_service.py`
- `docs/reports/task_7_5_2/source_appendices/A5_soa_implementation_service.py`
- `docs/reports/task_7_5_2/source_appendices/A6_soa_service.py`
- `docs/reports/task_7_5_2/source_appendices/A7_report_contracts.py`
- `docs/reports/task_7_5_2/source_appendices/A8_assessment_report_service.py`
- `docs/reports/task_7_5_2/source_appendices/A9_export_renderers.py`
- `docs/reports/task_7_5_2/source_appendices/A10_ui_risk_register.py`
- `docs/reports/task_7_5_2/source_appendices/T1_integration_risk_review_workflow_service.py`
- `docs/reports/task_7_5_2/source_appendices/T2_unit_risk_treatment_migration.py`

## 4. Verification

### 4.1 New workflow tests

```text
python -m pytest tests/integration/services/test_risk_review_workflow_service.py -q
```

Result: **4 passed**.

Covered:

- schedule, start, complete and queue behavior;
- review scheduling RBAC;
- trigger acknowledgement and resolution;
- control effectiveness change creating a reassessment trigger.

### 4.2 Migration tests

```text
python -m pytest tests/unit/test_risk_treatment_migration.py tests/unit/test_migrations.py tests/unit/test_migration_and_safety.py -q
```

Result: **29 passed, 2 skipped**.

### 4.3 Affected suites

```text
python -m pytest tests/unit/test_control_monitoring_service.py tests/unit/test_control_implementation_service.py tests/integration/test_control_implementation_chain.py tests/unit/test_control_implementation_migration.py tests/integration/services/test_risk_review_workflow_service.py tests/unit/test_risk_treatment_migration.py tests/integration/services/test_risk_treatment_effectiveness_service.py tests/unit/reports/test_report_snapshot_7_5_1.py tests/unit/reports/test_export_renderers.py tests/integration/test_e2e_assessment_pipeline.py -q
```

Result: **39 passed, 1 skipped**.

### 4.4 Compilation and whitespace

- `python -m compileall -q src ui tests/unit/test_control_monitoring_service.py tests/integration/services/test_risk_review_workflow_service.py tests/unit/test_risk_treatment_migration.py`: **PASS**.
- `git diff --check`: **PASS** (only informational CRLF warnings).

### 4.5 Full regression attempt

```text
python -m pytest -q --continue-on-collection-errors
```

Result: **1774 passed, 17 skipped, 8 failed, 27 errors**.

All failures/errors are environment-related:

- `ModuleNotFoundError: No module named 'streamlit'`;
- `ModuleNotFoundError: No module named 'httpx'`;
- missing legacy evidence harness file;
- browser tests requiring a runnable Streamlit server.

No TASK 7.5.2 test failed.

### 4.6 Ruff

```text
python -m ruff check ...
```

Result: **NOT VERIFIED**. `ruff` is not installed (`No module named ruff`). Dependencies were not installed because installation requires approval.

### 4.7 UI runtime

Browser/UI runtime tests are **NOT VERIFIED** because Streamlit is not installed. The UI modules compile, and service-level workflow behavior is covered by tests.

## 5. Known limitations

- Full regression and browser UI execution are blocked by missing optional environment dependencies.
- Ruff is unavailable.
- The review and trigger UI is implemented but could not be rendered in this environment.
- Historical snapshots and reports are not rewritten.

## 6. Acceptance criteria

| Criterion | Status |
|---|---|
| Review task lifecycle service methods | PASS |
| Review queue and escalation queue | PASS |
| Reassessment trigger creation, acknowledgement and resolution | PASS |
| RBAC and project isolation | PASS |
| Audit events for review and trigger mutations | PASS |
| Migration 10 and trigger schema | PASS |
| Report fields and exports | PASS |
| UI review and trigger management | PASS (source/compile) |
| UI runtime/browser verification | NOT VERIFIED (Streamlit missing) |
| Full regression suite | NOT VERIFIED (environment dependencies missing) |
| Ruff | NOT VERIFIED (ruff not installed) |

## 7. Conclusion

TASK 7.5.2 is implemented at the service, persistence, reporting and UI source levels. Review scheduling and lifecycle actions, reassessment triggers, escalation queues and report visibility are covered by tests. Remaining unverified items are environment-dependent UI execution, full regression and Ruff.