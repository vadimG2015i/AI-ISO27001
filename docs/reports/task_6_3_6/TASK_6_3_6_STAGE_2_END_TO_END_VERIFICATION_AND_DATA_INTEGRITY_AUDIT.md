# TASK 6.3.6 — Stage 2 End-to-End Verification & Data-Integrity Audit Report

Date: 2026-11-26  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Baseline HEAD: `6616788`  
Stage: 2 verification. No database schema changes.

## Objective

Verify the Stage 1 persisted-document traceability path end to end:

`Document -> trusted service validation -> workflow execution context -> SemanticAnalysisRun -> Finding -> Evidence -> EvidenceSourceLocation`

The verification covers the real Chromium/Streamlit browser path, RBAC and membership revocation, cross-project isolation, concurrent executions, database integrity, and legacy compatibility.

## Stage 2 Test Additions

### Service and integration tests

`tests/integration/services/test_stage2_document_traceability.py`

Added four tests:

1. `test_concurrent_persisted_documents_keep_context_and_integrity`
   - Two projects, two users, two persisted DOCX documents.
   - Two concurrent workflow executions with a deterministic barrier-synchronized fake LLM.
   - Caller-supplied `filename` and `content_b64` overrides are present but ignored.
   - Asserts per-thread document context, run ownership, and the full database chain:
     `Document -> SemanticAnalysisRun -> Finding -> Evidence -> EvidenceSourceLocation`.
   - Asserts `SemanticAnalysisRun.workflow_run_id` and `Finding.workflow_run_id` match the persisted `WorkflowRun`.

2. `test_revoked_membership_blocks_persisted_document_context`
   - Uploads a document, revokes the project membership, then verifies that both `get_document_context` and `execute_workflow` fail with `DocumentContextError`.
   - Asserts no analysis or finding rows are created.

3. `test_cross_project_document_context_is_rejected_without_findings`
   - A user with access to project A selects a document in project B.
   - Both context lookup and execution fail with `DocumentContextError`.
   - Asserts no analysis or finding rows are created.

4. `test_legacy_external_input_workflow_remains_unlinked`
   - Executes the workflow with legacy `filename` + `content_b64` inputs.
   - Asserts the analysis, finding, and run detail remain unlinked from any persisted document.

### Browser test

`tests/integration/browser/test_task_6_3_5_browser_journeys.py`

Added `test_persisted_document_browser_journey`:

- Logs in as administrator.
- Uploads a synthetic DOCX through Evidence.
- Uses `Open in Automation Center` to select the persisted document.
- Confirms the Automation Center displays the persisted-document context.
- Fills `filename` and `content_b64` with override values and runs the workflow.
- Confirms the run succeeds and the run detail shows `Source document: policy.docx`.
- Confirms Findings Review shows the document and workflow-run references.
- Generates an assessment report and confirms the report detail renders.
- Verifies the database directly:
  - exactly one `Document` row with filename `policy.docx`;
  - no `override.docx` row;
  - one `SemanticAnalysisRun` linked to the document;
  - one `Finding` linked to the document and analysis;
  - evidence and source locations linked to the document;
  - persisted `WorkflowRun` ownership matches the document project.
- Screenshots: `20_persisted_document_selected.png` through `24_persisted_document_report.png`.

## Production Defect Found and Fixed

The first Stage 2 browser run exposed a real UI defect in the Stage 1 handoff:

`StreamlitWidgetAlreadyInstantiatedError: st.session_state['nav_selection'] cannot be modified after the widget with that key is instantiated.`

### Fix

`ui/evidence.py`

- `Open in Automation Center` now uses an `on_click` callback.
- The callback sets `evidence_selected_id`, `automation_view`, and a new `nav_requested` state key.
- It no longer mutates the instantiated `nav_selection` widget key or calls `st.rerun()` from the button body.

`ui/auth.py`

- `render_sidebar` consumes `nav_requested` before creating the navigation radio.
- The requested page is applied to `nav_selection` before widget instantiation.

This was a confirmed browser-only lifecycle defect, not a test-harness issue. No business logic or RBAC rule was changed.

## Validation

### Focused Stage 2 and affected UI/service tests

```text
.venv\Scripts\python.exe -m pytest tests\integration\services\test_stage2_document_traceability.py tests\integration\browser\test_task_6_3_5_browser_journeys.py tests\integration\test_task_05_6b_evidence_ui.py tests\integration\test_findings_review_ui.py tests\integration\test_assessment_reports_ui.py tests\unit\test_automation_center_service.py tests\integration\services\test_findings_persistence.py -q
```

Result: `45 passed in 124.18s`.

### New persisted-document browser journey

```text
.venv\Scripts\python.exe -m pytest tests\integration\browser\test_task_6_3_5_browser_journeys.py::test_persisted_document_browser_journey -q
```

Result: `1 passed in 21.26s`.

### Full regression

```text
.venv\Scripts\python.exe -m pytest -q
```

Result: `1443 passed, 7 skipped, 1 warning in 232.89s`.

The 7 skips are the previously documented live-LLM and symlink-privilege skips. The warning is the existing Pydantic `copy` deprecation in an unrelated automation test.

### Lint and formatting

```text
.venv\Scripts\python.exe -m ruff check ui\auth.py ui\evidence.py tests\integration\browser\test_task_6_3_5_browser_journeys.py tests\integration\services\test_stage2_document_traceability.py
.venv\Scripts\python.exe -m ruff format --check ui\auth.py ui\evidence.py tests\integration\browser\test_task_6_3_5_browser_journeys.py tests\integration\services\test_stage2_document_traceability.py
```

Result: `All checks passed!` and `4 files already formatted`.

Repository-wide Ruff still reports pre-existing findings in unrelated modules and test helpers; no unrelated files were changed in this stage.

## Acceptance Mapping

- Persisted document browser E2E: covered by the new Chromium/Streamlit journey.
- Service-loaded content: proven by the browser override attempt and service tests.
- RBAC and revocation: covered by revoked-membership and cross-project tests.
- Concurrency and context isolation: covered by the barrier-synchronized two-project test.
- Database integrity: covered by direct assertions across the full traceability chain.
- Legacy compatibility: covered by the legacy external-input test and existing regression suite.
- No schema change: no migration or new table was added.
- No `WorkflowRun.document_id`: the link remains through `SemanticAnalysisRun`.
- No live LLM or real user document: all browser and service tests use synthetic DOCX and deterministic fake LLM responses.
- No weakened assertions: the new tests assert exact document IDs, project ownership, and absence of override documents.

## Known Limitations

- `soffice` is not installed, so real DOCX/XLSX visual rendering remains blocked; PDF text extraction and structural export checks remain available.
- Live LLM integration remains NOT RUN.
- Manual human visual review remains separate from automated browser QA.
- The browser test verifies the persisted-document path and database links; it does not introduce a new source viewer.