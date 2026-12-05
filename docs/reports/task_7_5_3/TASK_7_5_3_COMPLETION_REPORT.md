# TASK 7.5.3 Completion Report

## 1. Objective

Deliver governed risk appetite profiles, versioned acceptance criteria and versioned scoring methodologies on top of the existing risk assessment, acceptance and reporting architecture. The implementation must preserve historical assessments and snapshots, reuse existing RBAC/audit/project isolation, and avoid creating a parallel Risk Engine.

## 2. Existing architecture analysis

### 2.1 Already implemented and reused

- `RiskAssessmentService` already owns risk creation, assessment, treatment, residual assessment, acceptance and review workflows.
- `iso_assistant.risk.profiles` already provides a deterministic, versioned `RiskAssessmentProfile` and `calculate_risk_level`.
- `Risk` already stores `assessment_methodology_id` and `assessment_methodology_version`.
- `RiskResidualAssessment` already stores the methodology id/version used for the residual assessment.
- `RiskAcceptanceDecision` already stores residual values, criterion text, rationale, evidence, submitter and decision metadata.
- `RiskReassessmentTrigger` already supports event-driven reassessment with dedupe keys.
- `AssessmentReportSnapshot` already supports versioned, immutable report snapshots and legacy readers.
- RBAC, trusted `UserContext`, project membership checks and `AuditLogger` are already centralized.

### 2.2 Gaps addressed

- No governed lifecycle existed for risk appetite profiles or acceptance criteria.
- Scoring methodologies existed only as static code profiles; there was no governed, project-selectable version history.
- Acceptance decisions did not record the approved criterion version, methodology version or machine-evaluated criterion result.
- Report snapshots did not expose methodology/appetite/criterion provenance.
- Changes to approved criteria/methodologies did not create selective reassessment triggers.

## 3. New and changed files

### Source

- `src/iso_assistant/risk/contracts.py`
- `src/iso_assistant/db/models.py`
- `src/iso_assistant/db/migrations.py`
- `src/iso_assistant/services/risk_assessment_service.py`
- `src/iso_assistant/services/risk_governance_service.py`
- `src/iso_assistant/reports/contracts.py`
- `src/iso_assistant/services/assessment_report_service.py`
- `src/iso_assistant/reports/export_renderers.py`
- `ui/risk_register.py`

### Tests

- `tests/integration/services/test_risk_governance_service.py`
- `tests/unit/test_risk_treatment_migration.py`
- `tests/unit/reports/test_report_snapshot_7_5_3.py`

### Source appendices

- `docs/reports/task_7_5_3/source_appendices/A1_risk_contracts.py`
- `docs/reports/task_7_5_3/source_appendices/A2_db_models.py`
- `docs/reports/task_7_5_3/source_appendices/A3_db_migrations.py`
- `docs/reports/task_7_5_3/source_appendices/A4_risk_assessment_service.py`
- `docs/reports/task_7_5_3/source_appendices/A5_risk_governance_service.py`
- `docs/reports/task_7_5_3/source_appendices/A6_report_contracts.py`
- `docs/reports/task_7_5_3/source_appendices/A7_assessment_report_service.py`
- `docs/reports/task_7_5_3/source_appendices/A8_export_renderers.py`
- `docs/reports/task_7_5_3/source_appendices/A9_ui_risk_register.py`
- `docs/reports/task_7_5_3/source_appendices/T1_integration_risk_governance_service.py`
- `docs/reports/task_7_5_3/source_appendices/T2_unit_risk_treatment_migration.py`
- `docs/reports/task_7_5_3/source_appendices/T3_unit_report_snapshot_7_5_3.py`

## 4. Implementation summary

### 4.1 Risk appetite profiles

Added `RiskAppetiteProfile` with project scope, profile key, version, name, scope, description, status, author, approver, approval time, effective date and supersedes linkage. Lifecycle: `DRAFT`, `SUBMITTED`, `APPROVED`, `REJECTED`, `SUPERSEDED`, `RETIRED`.

Approved profiles are immutable. Editing is restricted to drafts. Approval requires `ACCEPT_RISK`, cannot be performed by the author, supersedes the previous approved version and creates selective reassessment triggers for risks whose acceptance decisions used the old profile version.

### 4.2 Acceptance criteria governance

Added `RiskAcceptanceCriterion` linked to an appetite profile. Criteria store meaning, applicability, rule type, rule value, basis, source, status, author, approver, approval time, effective date and supersedes linkage.

Supported rule types:

- `MAX_RESIDUAL_LEVEL`;
- `MIN_RESIDUAL_CONFIDENCE`;
- `QUALITATIVE`.

Criteria follow the same governed lifecycle as profiles. A criterion can only be submitted when its parent profile is approved. Approval is author/approver separated and supersedes the previous approved criterion version.

### 4.3 Scoring methodology versioning

Added `RiskScoringMethodologyVersion` with methodology id, version, scales, thresholds, calculation rule, algorithm version, scope, status, active flag, author, approver and supersedes linkage.

`RiskAssessmentService` now resolves a risk methodology from the governed database version first and falls back to the existing static `DEMO_5X5` profile. New risks and residual assessments store the resolved methodology id/version. Changing a methodology does not rewrite old risks or old assessments.

### 4.4 Acceptance integration

`submit_risk_acceptance` now accepts an optional approved criterion and can enforce `require_approved_criterion`. When a criterion is supplied, the service:

- verifies the criterion is approved and project-scoped;
- evaluates the criterion against the residual level/confidence;
- stores criterion id/version, profile id/version, methodology id/version, criterion status and criterion result on the immutable decision;
- derives `residual_acceptable` from the criterion result.

Missing or unapproved criteria fail closed when required. Legacy callers that do not supply a criterion remain compatible and record `NOT_AVAILABLE` / `NOT_EVALUATED`.

### 4.5 Selective reassessment

Approval of a new profile, criterion or methodology version supersedes only the previous approved version and creates triggers only for risks/decisions that reference the old version. Trigger records include old and new version and set the affected risk to `review_required`. Historical assessments and decisions are not modified.

### 4.6 Reporting and UI

- Report snapshot version is now `9.0.0`; version `8.0.0` remains readable as a legacy governance-less snapshot.
- Report risk rows include methodology, appetite profile, criterion and criterion result.
- PDF, DOCX and XLSX risk tables display the new provenance fields.
- Risk Register adds an `Appetite & criteria` tab for profile, criterion and methodology lifecycle management, version history, linked-risk counts, previous decisions and risks awaiting reassessment.

## 5. Migration

Schema version is now `11`.

Migration `11` (`risk_governance`) creates:

- `risk_appetite_profiles`;
- `risk_acceptance_criteria`;
- `risk_scoring_methodology_versions`;

and adds governance columns to `risks`, `risk_acceptance_decisions` and `risk_reassessment_triggers`. The migration is idempotent.

## 6. Verification

### 6.1 New governance tests

```text
python -m pytest tests/integration/services/test_risk_governance_service.py -q
```

Result: **4 passed**.

Covered:

- profile and criterion lifecycle;
- approved-version immutability;
- acceptance against an approved criterion;
- fail-closed behavior for missing/unapproved criteria;
- methodology versioning and selective trigger creation;
- preservation of old assessments;
- RBAC and project isolation.

### 6.2 Migration and report tests

```text
python -m pytest tests/unit/test_risk_treatment_migration.py tests/unit/test_migrations.py tests/unit/test_migration_and_safety.py tests/unit/reports/test_report_snapshot_7_5_3.py tests/unit/reports/test_report_snapshot_7_5_1.py tests/unit/reports/test_export_renderers.py -q
```

Result: **41 passed, 2 skipped**.

### 6.3 Affected risk suites

```text
python -m pytest tests/integration/services/test_risk_assessment_service.py tests/integration/services/test_risk_treatment_effectiveness_service.py tests/integration/services/test_risk_review_workflow_service.py tests/integration/services/test_risk_governance_service.py -q
```

Result: **16 passed**.

### 6.4 Compilation and whitespace

- `python -m compileall -q src ui tests/integration/services/test_risk_governance_service.py tests/unit/reports/test_report_snapshot_7_5_3.py tests/unit/test_risk_treatment_migration.py`: **PASS**.
- `git diff --check`: **PASS** (only informational CRLF warnings).

### 6.5 Full regression attempt

```text
python -m pytest -q --continue-on-collection-errors
```

Result: **1782 passed, 17 skipped, 8 failed, 27 errors**.

All failures/errors are environment-related:

- `ModuleNotFoundError: No module named 'streamlit'`;
- `ModuleNotFoundError: No module named 'httpx'`;
- missing legacy evidence harness file;
- browser tests requiring a runnable Streamlit server.

No TASK 7.5.3 test failed.

### 6.6 Ruff

```text
python -m ruff check ...
```

Result: **NOT VERIFIED**. `ruff` is not installed (`No module named ruff`). Dependencies were not installed because installation requires approval.

### 6.7 UI runtime

Browser/UI runtime tests are **NOT VERIFIED** because Streamlit is not installed. The UI module compiles and all governance mutations are covered at the service layer.

## 7. Known limitations

- Full regression and browser UI execution are blocked by missing optional environment dependencies.
- Ruff is unavailable.
- The governance UI is implemented but could not be rendered in this environment.
- Existing static `DEMO_5X5` remains available for backward compatibility; governed project methodologies are optional and versioned.
- Historical assessments, decisions and snapshots are never rewritten.

## 8. Acceptance criteria

| Criterion | Status |
|---|---|
| Risk appetite profile lifecycle | PASS |
| Acceptance criteria versioning and approval | PASS |
| Scoring methodology explicit version | PASS |
| New assessments record methodology version | PASS |
| Acceptance validated against approved criteria | PASS |
| Missing/unapproved criterion fails closed when required | PASS |
| Selective reassessment triggers on version change | PASS |
| Historical assessments/decisions immutable | PASS |
| UI for profiles, criteria and versions | PASS (source/compile) |
| Reports show methodology and criterion | PASS |
| RBAC, audit and project isolation | PASS |
| Migration compatibility | PASS |
| UI runtime/browser verification | NOT VERIFIED (Streamlit missing) |
| Full regression suite | NOT VERIFIED (environment dependencies missing) |
| Ruff | NOT VERIFIED (ruff not installed) |

## 9. Conclusion

TASK 7.5.3 is implemented at the service, persistence, reporting and UI source levels. Risk appetite, acceptance criteria and scoring methodologies are governed, versioned and selectively reassessed without rewriting history. Remaining unverified items are environment-dependent UI execution, full regression and Ruff.