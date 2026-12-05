# TASK 6.3.8 — Stage 3 Final E2E Verification, Data Integrity & Closure

Date: 2026-11-27  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Baseline: current uncommitted working tree after TASK 6.3.8 Stage 2  
Stage: 3 final verification and closure. No new product features.

## 1. Objective and Baseline

Verify that the Document-Centric Workspace and its nine-stage operator workflow accurately reflect persisted state, preserve project/document context, enforce existing RBAC, and maintain report/export integrity.

The baseline includes the Stage 2 workspace progress UI and all prior uncommitted TASK 6.3.x work. No commits, pushes, resets, checkouts, cleans, stashes, restores, package installs, or schema migrations were performed.

## 2. Files Inspected

- `src/iso_assistant/services/document_workspace_service.py`
- `ui/document_workspace.py`
- `ui/evidence.py`
- `ui/automation_center.py`
- `ui/findings_review.py`
- `ui/risk_register.py`
- `ui/assessment_reports.py`
- `ui/auth.py`
- `src/iso_assistant/services/automation_center_service.py`
- `src/iso_assistant/services/findings_service.py`
- `src/iso_assistant/services/risk_assessment_service.py`
- `src/iso_assistant/services/assessment_report_service.py`
- `src/iso_assistant/services/assessment_report_export_service.py`
- `src/iso_assistant/services/workflow_history_service.py`
- Existing TASK 6.3.5–6.3.8 service and browser tests.

## 3. Actual Nine-Stage Progress Semantics

The status contract remains `COMPLETE`, `CURRENT`, and `PENDING`. No `BLOCKED` status was introduced.

| Stage | Persisted-state rule |
|---|---|
| Document | Document exists and belongs to the selected project. |
| Processing | `COMPLETE` only when content is available and `extraction_status == SUCCESS`; otherwise `CURRENT`. |
| Analysis | `COMPLETE` only when the latest analysis status is `COMPLETED`; failed or missing latest analysis is `CURRENT`. |
| Findings | `COMPLETE` when at least one finding is linked to the document; otherwise `CURRENT`. |
| Review | `COMPLETE` only when all findings are `ACCEPTED` or `REJECTED`; `NEW`, `UNDER_REVIEW`, and `NEEDS_MORE_EVIDENCE` remain `CURRENT`. |
| Risks | `COMPLETE` when a related risk exists; otherwise `CURRENT` if findings exist, else `PENDING`. |
| Treatment | `COMPLETE` only for `ACCEPTED`/`CLOSED` risks, or `TREATED` with 100% treatment progress; otherwise `CURRENT` when risks exist. |
| Report | `COMPLETE` when a stored report snapshot includes the document; otherwise `CURRENT` if findings exist. |
| Export | `COMPLETE` when a stored export exists for a related report; otherwise `CURRENT` if reports exist. An export does not imply download or human verification. |

Legacy records with nullable document/workflow/evidence/risk/report links remain readable and are shown as unavailable rather than fabricated.

## 4. Defects Fixed During Verification

Two progress-state defects directly within TASK 6.3.8 scope were corrected in `DocumentWorkspaceService`:

1. A failed latest analysis previously marked the Analysis stage `COMPLETE`. It now remains `CURRENT` with a `Run analysis` action.
2. `UNDER_REVIEW` and `NEEDS_MORE_EVIDENCE` findings previously marked Review `COMPLETE`. Review now completes only when all findings are `ACCEPTED` or `REJECTED`.

Treatment completion now also requires 100% progress for `TREATED` risks; `ACCEPTED` and `CLOSED` risks remain complete.

No UI redesign, new service, new entity, migration, or RBAC change was introduced.

## 5. Test Scenarios Executed

### Service and integration

`tests/integration/services/test_document_workspace_service.py`

Covered:

- new document without analysis;
- processing failure;
- failed semantic analysis;
- rejected finding;
- `UNDER_REVIEW` finding;
- `NEEDS_MORE_EVIDENCE` finding;
- multiple findings with mixed review states;
- risk without treatment;
- treatment in progress;
- `TREATED` risk without 100% progress;
- accepted risk completing treatment;
- report without export;
- all stages complete with export;
- legacy unlinked document;
- cross-project document rejection.

`tests/integration/test_task_6_3_8_operator_journey.py`

Added a complete service-layer operator journey:

- administrator login context;
- synthetic DOCX upload;
- initial workspace state;
- persisted-document workflow execution;
- analysis/workflow/document linkage;
- human finding acceptance with audit;
- risk creation and assessment;
- treatment plan and action lifecycle;
- risk review;
- report generation;
- PDF export;
- all nine stages complete;
- repeated workspace reads do not duplicate findings/exports;
- report snapshot remains unchanged;
- export/report-version linkage;
- audit records for review, treatment, report, and export;
- cross-project workspace rejection.

### Browser

`tests/integration/browser/test_task_6_3_5_browser_journeys.py`

- persisted-document workspace journey;
- all nine stage names;
- next-action navigation to Findings Review;
- report generation and PDF export;
- return to workspace with document/project context;
- read-only auditor scenario with protected actions unavailable;
- existing RBAC and negative browser scenarios.

Screenshots were generated under `docs/reports/task_6_3_5/screenshots/`; historical screenshots were not modified.

## 6. Browser Journey Results

- `test_document_workspace_browser_journey`: passed.
- `test_document_workspace_read_only_browser_scenario`: passed.
- `test_rbac_and_negative_browser_scenarios`: passed in isolation and in the final full run.

The first full-suite attempt had one timeout in `test_rbac_and_negative_browser_scenarios`; the test passed immediately in isolation and the second full run passed completely. This was a browser timing flake, not a product defect.

## 7. RBAC Results

- Cross-project document workspace access is rejected and normalized to `DocumentWorkspaceNotFoundError`.
- Revoked membership and cross-project cases are covered by existing service tests.
- Read-only auditor can inspect workspace progress but cannot run analysis or generate reports.
- Existing browser tests verify auditor risk-create denial and analyst invalid-input handling.
- No RBAC rules were weakened or duplicated in the UI.

## 8. Persistence and Relationship Checks

The operator journey verifies:

- document/project ownership;
- `SemanticAnalysisRun.document_id`;
- `SemanticAnalysisRun.workflow_run_id` and `WorkflowRun.project_id`;
- finding/analysis/document linkage;
- evidence/finding linkage;
- evidence source-location linkage;
- risk/source-finding JSON relationship;
- report snapshot document/finding scope;
- export/report-version linkage;
- audit records for human review, treatment, report generation, and export;
- no duplicate findings or exports after repeated workspace reads;
- unchanged report snapshot after workspace reads;
- no cross-project data exposure.

## 9. Regression Results

### Focused verification

```powershell
.\.venv\Scripts\python.exe -m pytest tests\integration\test_task_6_3_8_operator_journey.py tests\integration\services\test_document_workspace_service.py tests\integration\browser\test_task_6_3_5_browser_journeys.py tests\integration\test_task_05_6b_evidence_ui.py tests\integration\test_findings_review_ui.py tests\integration\test_risk_register_ui.py tests\integration\test_assessment_reports_ui.py -q
```

Result: `42 passed in 173.47s`.

### Full regression

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Final result: `1461 passed, 7 skipped, 1 warning in 277.67s`.

The 7 skips are the previously documented live-LLM and symlink-privilege skips. The warning is the existing Pydantic `copy` deprecation in an unrelated automation test.

### Lint and formatting

```powershell
.\.venv\Scripts\python.exe -m ruff check <changed files>
.\.venv\Scripts\python.exe -m ruff format --check <changed files>
```

Result: `All checks passed!` and `3 files already formatted`.

## 10. Known Limitations

- `soffice` is not installed; real DOCX/XLSX visual rendering remains blocked. PDF text extraction and structural export checks are available.
- Live LLM integration remains NOT RUN; all deterministic tests use fake/scripted clients.
- Manual human visual inspection was not performed.
- Export parsing is automated; visual rendering of exported PDF/DOCX/XLSX was not manually inspected.
- The progress contract intentionally has no `BLOCKED` status; pending reasons are shown through stage detail text.
- An export record does not prove the user downloaded or verified the file.

## 11. Outstanding Defects

No blocking defects remain within TASK 6.3.8 scope.

## 12. Final Acceptance Decision

**PASS WITH LIMITATIONS**

All nine stages reflect persisted state, the complete operator journey passes, project/document context is preserved, RBAC and audit behavior remain intact, cross-project access is denied, legacy incomplete relationships are handled safely, and reports/exports remain correctly linked. Remaining limitations are environmental or explicitly out of scope for automated verification.