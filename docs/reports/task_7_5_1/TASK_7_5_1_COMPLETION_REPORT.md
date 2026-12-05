# TASK 7.5.1 Completion Report

## 1. Objective

Implement a complete risk treatment effectiveness and residual risk monitoring cycle on top of the existing Risk Engine, without creating a parallel risk subsystem.

No commit, push, branch change, destructive Git operation, dependency installation, legacy deletion, or historical snapshot rewrite was performed.

## 2. Existing architecture analysis

### Already present and reused

- `Risk`, `RiskTreatment`, `RiskTreatmentAction`, `RiskReview`, `RiskReviewRecord`.
- Inherent/current/residual risk fields on `Risk`.
- `RiskAssessmentService` lifecycle, treatment plans, actions, reviews, residual history and acceptance.
- Risk scoring profiles and `calculate_risk_level`.
- Explicit SoA `risk_ids` / `treatment_ids` links.
- `ControlImplementationService` and assessment snapshot fingerprints.
- Immutable assessment report snapshots and PDF/DOCX/XLSX renderers.
- RBAC permissions and `AuditLogger`.

### Missing before this task

- Treatment-level effectiveness reviews separate from action completion.
- Immutable residual reassessment records with methodology, evidence and confidence.
- Formal acceptance workflow with submit/approve/reject/return and review-required state.
- Risk monitoring dashboard.
- Risk fields in report snapshots and exports.
- Risk-state invalidation of linked control implementation fingerprints.

No duplicate Risk or RiskTreatment entity was created.

## 3. New and changed models

New immutable models:

- `RiskTreatmentEffectivenessReview`
- `RiskResidualAssessment`
- `RiskAcceptanceDecision`

Extended:

- `RiskTreatment`: `blocked_reason`, `status_reason`, `completed_at`.
- `Risk`: relationships to the three new histories.
- `ReportRisk`: residual likelihood/impact, confidence, effectiveness, acceptance, residual assessment time and evidence ids.

## 4. Schema and migration

Schema version is now **9**.

Migration `risk_treatment_effectiveness`:

- adds treatment reason/completion columns when `risk_treatments` exists;
- creates the three new tables and indexes;
- is idempotent;
- is guarded for clean migration databases that do not contain risk tables.

No legacy table or data is removed.

## 5. Service changes

`RiskAssessmentService` now provides:

- `assign_treatment_owner`
- `update_treatment_plan`
- `update_treatment_progress` with blocked reason and audit
- `record_treatment_effectiveness`
- `list_treatment_effectiveness`
- `assess_residual_risk` with methodology, evidence, effectiveness reviews and confidence
- `list_residual_assessments`
- `submit_risk_acceptance`
- `decide_risk_acceptance`
- `list_acceptance_decisions`
- `monitor_risks`

Residual confidence is derived from linked effectiveness reviews:

- `SUPPORTED` only when all selected reviews are effective;
- `PARTIALLY_SUPPORTED` when at least one effective/partial review exists;
- `INSUFFICIENT_EVIDENCE` otherwise.

Acceptance requires a saved residual assessment, criterion and rationale. The submitter cannot decide their own request. Approval requires `ACCEPT_RISK`; rejection/return requires `UPDATE_RISK`. Material residual reassessment or effectiveness review marks an approved acceptance as requiring review.

## 6. Integration

- **SoA:** existing explicit risk/treatment links are used; no name matching.
- **Control Implementation:** implementation fingerprint now includes linked risk state, treatment status, residual confidence, effectiveness and acceptance state. A risk change invalidates only linked controls.
- **Assessment:** existing snapshot staleness uses the implementation fingerprint.
- **Reports:** snapshot version is now `8.0.0`; legacy `7.0.0` remains readable. Risk overview includes inherent/current/residual, confidence, treatment effectiveness, acceptance and evidence. PDF/DOCX/XLSX render the risk overview.
- **UI:** `ui/risk_register.py` adds `Effectiveness & acceptance` and `Monitor` views with filters, metrics, histories and service-layer actions.

## 7. RBAC and audit

All operations use `require_trusted_context`, project access checks and permissions:

- treatment changes: `UPDATE_RISK`;
- effectiveness review: `UPDATE_RISK`;
- residual reassessment: `UPDATE_RISK`;
- acceptance submission: `UPDATE_RISK`;
- acceptance approval: `ACCEPT_RISK`;
- rejection/return: `UPDATE_RISK`.

Audit events include risk updates, treatment review, residual assessment and acceptance review. Project isolation and self-approval rejection are covered by tests.

## 8. Changed and new files

### Source

- `src/iso_assistant/risk/contracts.py`
- `src/iso_assistant/db/models.py`
- `src/iso_assistant/db/migrations.py`
- `src/iso_assistant/services/risk_assessment_service.py`
- `src/iso_assistant/soa/implementation_service.py`
- `src/iso_assistant/services/assessment_report_service.py`
- `src/iso_assistant/reports/contracts.py`
- `src/iso_assistant/reports/export_renderers.py`
- `ui/risk_register.py`

### Tests

- `tests/integration/services/test_risk_treatment_effectiveness_service.py`
- `tests/unit/test_risk_treatment_migration.py`
- `tests/unit/reports/test_report_snapshot_7_5_1.py`
- `tests/unit/reports/test_export_renderers.py`
- `tests/integration/test_e2e_assessment_pipeline.py`

### Full source appendices

- `docs/reports/task_7_5_1/source_appendices/A1_risk_contracts.py`
- `docs/reports/task_7_5_1/source_appendices/A2_db_models.py`
- `docs/reports/task_7_5_1/source_appendices/A3_db_migrations.py`
- `docs/reports/task_7_5_1/source_appendices/A4_risk_assessment_service.py`
- `docs/reports/task_7_5_1/source_appendices/A5_soa_implementation_service.py`
- `docs/reports/task_7_5_1/source_appendices/A6_assessment_report_service.py`
- `docs/reports/task_7_5_1/source_appendices/A7_report_contracts.py`
- `docs/reports/task_7_5_1/source_appendices/A8_export_renderers.py`
- `docs/reports/task_7_5_1/source_appendices/A9_ui_risk_register.py`
- `docs/reports/task_7_5_1/source_appendices/T1_integration_risk_treatment_effectiveness.py`
- `docs/reports/task_7_5_1/source_appendices/T2_unit_risk_treatment_migration.py`
- `docs/reports/task_7_5_1/source_appendices/T3_unit_report_snapshot_7_5_1.py`
- `docs/reports/task_7_5_1/source_appendices/T4_unit_export_renderers.py`
- `docs/reports/task_7_5_1/source_appendices/T5_integration_e2e_assessment_pipeline.py`

## 9. Verification

### New tests

```text
python -m pytest tests/integration/services/test_risk_treatment_effectiveness_service.py -q
```

Result: **4 passed**.

```text
python -m pytest tests/unit/test_risk_treatment_migration.py -q
```

Result: **1 passed**.

```text
python -m pytest tests/unit/reports/test_report_snapshot_7_5_1.py -q
```

Result: **3 passed**.

### Affected suites

```text
python -m pytest tests/integration/services/test_risk_assessment_service.py tests/integration/services/test_risk_monitoring_service.py tests/integration/test_risk_e2e_journey.py tests/integration/services/test_risk_treatment_effectiveness_service.py tests/integration/services/test_compliance_assessment_report_integration.py tests/unit/reports/test_report_snapshot_7_4_2.py tests/unit/reports/test_report_snapshot_7_5_1.py tests/unit/reports/test_export_renderers.py tests/unit/test_soa_lifecycle.py tests/integration/test_soa_assessment_integration.py tests/unit/test_migrations.py tests/unit/test_migration_and_safety.py tests/unit/test_risk_treatment_migration.py -q
```

Result: **76 passed, 2 skipped**.

### Full regression

```text
python -m pytest -q
```

Collection is blocked by missing optional dependencies and legacy harness files.

```text
python -m pytest -q --continue-on-collection-errors
```

Result before the final XLSX expectation fix: **1766 passed, 17 skipped, 8 failed, 27 errors**. The only non-environment failure was the XLSX sheet-list expectation, which was updated and the E2E test then passed. Remaining failures/errors are:

- `ModuleNotFoundError: No module named 'httpx'`
- `ModuleNotFoundError: No module named 'streamlit'`
- missing `docs/reports/evidence_05_6b_e2e_stabilization/harness.py`
- browser tests requiring a runnable Streamlit server

No TASK 7.5.1 test failed.

### Compilation and whitespace

- `python -m compileall -q src ui`: **PASS**.
- `python -m py_compile ui/risk_register.py`: **PASS**.
- `git diff --check`: **PASS** (only informational CRLF warnings).

### Ruff

```text
python -m ruff check ...
```

Result: **NOT VERIFIED**. `ruff` is not installed. Dependencies were not installed because installation requires approval.

### UI runtime

Browser/UI runtime is **NOT VERIFIED** because Streamlit is not installed. The risk UI compiles and all UI actions delegate to the service layer.

## 10. Known limitations

- Full regression and browser UI execution are blocked by missing optional environment dependencies.
- Ruff is unavailable.
- The acceptance criterion is stored as provided by the acceptor; no new numeric acceptance threshold or formula was introduced.
- The UI is implemented but could not be rendered in this environment.
- Historical snapshots and legacy report versions remain unchanged.

## 11. Acceptance criteria

| Criterion | Status |
|---|---|
| Risk Treatment lifecycle with owner, plan, due date, status, block reason | PASS |
| Treatment effectiveness separate from action completion | PASS |
| Effectiveness evidence and history | PASS |
| Residual reassessment with methodology and immutable history | PASS |
| Residual confidence prevents unsupported reduction claims | PASS |
| Risk acceptance submit/approve/reject/return | PASS |
| Submitter cannot approve own request | PASS |
| Material change marks acceptance for review | PASS |
| Monitoring dashboard and filters | PASS |
| SoA explicit links used | PASS |
| Control implementation invalidation limited to linked controls | PASS |
| Assessment staleness uses implementation fingerprint | PASS |
| Report snapshot 8 risk fields | PASS |
| Legacy report snapshot 7 readable | PASS |
| PDF/DOCX/XLSX risk overview | PASS |
| RBAC and project isolation | PASS |
| Audit events | PASS |
| Migration clean database | PASS |
| Migration existing database/idempotency | PASS |
| Full regression suite | NOT VERIFIED (environment dependencies) |
| Ruff | NOT VERIFIED (ruff not installed) |
| UI runtime/browser | NOT VERIFIED (Streamlit missing) |

## 12. Conclusion

TASK 7.5.1 is functionally complete at the service, migration, report and UI source level. Risk treatment effectiveness, residual risk confidence and formal acceptance are now explicit, auditable and integrated with SoA, Control Implementation, Assessment and Reports. Remaining unverified items are environment-dependent full regression, Ruff and browser UI execution.