# TASK 6.3.6 — Stage 1 Trusted Document Context & Traceability Implementation Report

Date: 2026-11-26  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Baseline HEAD: `6616788`  
Stage: 1 implementation. No database schema changes.

## Objective

Close the Stage 0 gap between a persisted Evidence document and the ISO 27001 workflow:

`Document -> trusted service validation -> workflow execution context -> SemanticAnalysisRun -> Finding -> Evidence -> EvidenceSourceLocation`

The implementation reuses the existing entities and services. It does not add a second document repository, findings system, evidence system, RBAC mechanism, or generic Automation Core document field.

## Implementation Map

1. `DocumentService.read_document_bytes` loads persisted source bytes after trusted-context, `VIEW_PROJECT`, project-access, and upload-directory path checks.
2. `AutomationCenterService.get_document_context` validates a selected document and returns a safe `DocumentContext` DTO.
3. `AutomationCenterService.execute_workflow` accepts the existing optional `document_id`; when present it:
   - validates the document and project;
   - rejects workflows that do not declare the `filename` + `content_b64` contract;
   - loads persisted content through `DocumentService`;
   - builds external inputs from the persisted document, ignoring caller-supplied values;
   - publishes the validated ID through the existing `use_document_id` ContextVar.
4. Existing `SemanticDocumentAnalyzer`, collector, `SemanticAnalysisRepository`, and `FindingsService` persist the document/analysis/workflow links.
5. `WorkflowHistoryService` resolves the linked document through `SemanticAnalysisRun` for run details.
6. `FindingView` exposes safe document filename, analysis ID, and workflow run ID.
7. Evidence and Automation Center UIs use the existing selected-document state and service layer.

## Production Changes

### Document service

`src/iso_assistant/services/document_service.py`

- Added `read_document_bytes`.
- Reuses existing `DocumentRepository`, `require_trusted_context`, `VIEW_PROJECT`, and project access.
- Resolves the stored path inside `settings.upload_dir`; rejects missing files and paths outside the upload directory.
- Raises only generic `DocumentValidationError` messages.

### Automation Center service

`src/iso_assistant/services/automation_center_service.py`

- Added `DocumentContext`, `DocumentContextError`, and `get_document_context`.
- Added persisted-document input construction.
- `execute_workflow` now uses persisted content when `document_id` is supplied.
- Legacy `filename` + `content_b64` behavior is unchanged when no document ID is supplied.
- No generic Automation Core model was changed.

### Workflow history

`src/iso_assistant/services/workflow_history_service.py`

- `WorkflowRunDetail` now has optional `document_id` and `document_filename`.
- `get_workflow_run` resolves the document through the newest `SemanticAnalysisRun` for the run.
- No `document_id` column was added to `WorkflowRun`.

### Findings and evidence

`src/iso_assistant/services/findings_service.py`

- `persist_from_analysis` now rejects a document or workflow-run reference that does not belong to the execution project.
- `FindingView` now includes `document_filename` and `workflow_run_id`.
- Existing `Finding`, `Evidence`, and `EvidenceSourceLocation` persistence is unchanged.

`src/iso_assistant/analysis/findings.py`

- Added optional `document_filename` and `workflow_run_id` fields to `FindingView`.

`src/iso_assistant/analysis/persistence.py`

- Added `find_by_workflow_run` for safe run-to-analysis resolution.

### UI

`ui/evidence.py`

- Shows the project name.
- Adds `Open in Automation Center` for the selected persisted document.
- Uses the existing `evidence_selected_id` state and navigates through the existing sidebar selection.

`ui/automation_center.py`

- Reads the selected Evidence document.
- Displays the document name and project.
- Passes the document ID to the service.
- Skips manual external-input validation when the service will load persisted content.
- Shows linked document metadata in run details, or a neutral message for legacy runs.

`ui/findings_review.py`

- Finding details show document filename, analysis ID, and workflow run ID.
- Evidence rows show the document filename or safe document ID.

`ui/auth.py`

- Navigation radio now has a stable key so the Evidence page can open Automation Center in the selected-document context.

## RBAC and Isolation

- Document access is validated by `DocumentService` using the existing trusted context, `VIEW_PROJECT`, and project membership.
- Cross-project and inaccessible document references are normalized to `DocumentContextError` without exposing existence or content.
- Workflow external inputs cannot override the validated document context.
- Document identity is never inferred from filename or content hash.
- The per-execution `ContextVar` remains scoped to one workflow execution; no module-level mutable document state was introduced.
- No credentials or session secrets are placed in workflow context.

## Compatibility

- No schema migration.
- Existing workflows without `document_id` still use `filename` + `content_b64`.
- Historical runs and findings remain readable.
- `WorkflowRun` still has no document column; the persisted link is through `SemanticAnalysisRun`.
- Assessment report snapshots were not modified.
- Existing browser journey and export tests pass unchanged.

## Validation

### Focused tests

```text
.venv\Scripts\python.exe -m pytest tests\unit\test_automation_center_service.py tests\unit\services\test_findings_service.py tests\unit\test_workflow_history_and_concurrency.py tests\integration\services\test_findings_persistence.py tests\integration\services\test_source_locations.py -q
```

Result: `54 passed in 5.88s`.

### Affected UI tests

```text
.venv\Scripts\python.exe -m pytest tests\integration\test_task_05_6b_evidence_ui.py tests\integration\test_findings_review_ui.py tests\integration\test_assessment_reports_ui.py -q
```

Result: `16 passed in 20.84s`.

### Existing browser regression

```text
.venv\Scripts\python.exe -m pytest tests\integration\browser\test_task_6_3_5_browser_journeys.py -q
```

Result: `2 passed in 82.57s`.

### Full regression

```text
.venv\Scripts\python.exe -m pytest -q
```

Result: `1438 passed, 7 skipped, 1 warning in 211.78s`.

The 7 skips are the previously documented live-LLM and symlink-privilege skips.

### Lint

Changed production and test files pass:

```text
.venv\Scripts\python.exe -m ruff check <changed files>
```

Result: `All checks passed!`.

Repository-wide `ruff check .` still reports pre-existing findings in unrelated modules and test helpers; no unrelated files were changed in this stage.

## Acceptance Mapping

- Persisted documents can be selected from Evidence and opened in Automation Center.
- Document ID is passed through `AutomationCenterService`, not directly from the browser.
- Project ownership and permissions are validated in the service layer.
- Persisted content is loaded by the service; no duplicate Document row is created.
- `SemanticAnalysisRun`, `Finding`, `Evidence`, and `EvidenceSourceLocation` receive the validated document ID.
- Workflow history and findings expose safe document/analysis/workflow references.
- Legacy filename/content workflows remain functional.
- No schema change or report snapshot mutation.

## Remaining Stage 2 Scope

Comprehensive browser E2E, revoked-membership scenarios, source-viewer behavior, and broader concurrency stress remain Stage 2 verification. No new viewer was introduced; source metadata and coordinates are shown instead.