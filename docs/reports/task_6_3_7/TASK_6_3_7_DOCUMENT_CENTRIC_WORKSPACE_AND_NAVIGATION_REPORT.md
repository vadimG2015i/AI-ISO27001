# TASK 6.3.7 — Document-Centric Workspace & Unified Analysis Navigation Report

Date: 2026-11-26  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Baseline: current uncommitted working tree after TASK 6.3.6 Stage 2  
Stages: 1 discovery, 2 read model, 3 UI integration. No database schema changes.

## Scope Note

The supplied task text ended during Stage 3 at “Findings — searchable”. The implementation covers the explicit Stage 1–3 requirements and the stated workspace sections: overview, processing history, searchable findings, evidence, related risks, related reports, and navigation to existing detail views.

## Stage 1 — Relationship Map

The full map is in:

`docs/reports/task_6_3_7/TASK_6_3_7_STAGE_1_ARCHITECTURE_DISCOVERY_AND_RELATIONSHIP_MAP.md`

Key findings:

- `Document -> SemanticAnalysisRun` is direct through nullable `SemanticAnalysisRun.document_id`.
- `SemanticAnalysisRun -> WorkflowRun` is direct through nullable `workflow_run_id`; no `WorkflowRun.document_id` exists.
- `SemanticAnalysisRun -> Finding` is direct through `Finding.analysis_id`, without a database foreign key.
- `Finding -> Evidence` is direct through `Evidence.finding_id`.
- `Evidence -> EvidenceSourceLocation` is direct through `evidence_id`.
- `Finding -> Risk` is JSON-based through `Risk.source_finding_ids_json`; no foreign key or join table exists.
- `Finding/Evidence -> AssessmentReport` is snapshot-based through `snapshot_json` and the report scope JSON fields; no foreign key exists.
- Legacy records may have missing links; the workspace treats missing relationships as unavailable.

## Stage 2 — Document Workspace Read Model

### New service

`src/iso_assistant/services/document_workspace_service.py`

Added `DocumentWorkspaceService.get_workspace`, which:

- revalidates trusted context, `VIEW_PROJECT`, and project access;
- loads the document through `DocumentService`;
- lists analyses through the existing repository;
- resolves workflow details through `WorkflowHistoryService`;
- lists current findings through `FindingsService.list_findings(document_id=...)`;
- lists evidence and source locations through existing findings service methods;
- lists related risks through `RiskAssessmentService.list_risks` and `get_risk`;
- lists related reports through `AssessmentReportService.list_reports` and `get_report_sources`;
- returns frozen DTOs only, with no ORM objects, credentials, or filesystem paths.

### Repository addition

`src/iso_assistant/analysis/persistence.py`

Added `SemanticAnalysisRepository.list_by_document`. No parallel repository or schema was introduced.

### DTOs

The read model exposes:

- document overview and content availability;
- analysis history with optional workflow status;
- current finding summaries and status counts;
- evidence summaries with source coordinates;
- related risks with treatment and review indicators;
- related reports with `matched_by` provenance (`document`, `finding`, `evidence`).

## Stage 3 — UI Integration

### New workspace page

`ui/document_workspace.py`

Added a document-oriented workspace with:

- header and document metadata;
- overview metrics;
- processing history and run-detail navigation;
- searchable findings and finding-detail navigation;
- evidence table with coordinates;
- related risks and risk-detail navigation;
- related reports and report-detail navigation;
- “Run another analysis” and “Back to Evidence” actions.

All navigation uses existing session-state handoff patterns and existing detail views. Missing relationships render as unavailable.

### Navigation entry point

`ui/evidence.py`

Added `Open document workspace` to the selected document details. The callback stores `workspace_document_id` and requests the `Document Workspace` page before widget creation.

### Application navigation

`ui/auth.py`

Added `Document Workspace` to the sidebar and render routing. The page is available to users with `VIEW_PROJECT`; workspace data access is still enforced by the service layer.

## Validation

### Focused workspace and affected UI tests

```text
.venv\Scripts\python.exe -m pytest tests\integration\services\test_document_workspace_service.py tests\integration\browser\test_task_6_3_5_browser_journeys.py tests\integration\test_task_05_6b_evidence_ui.py tests\integration\test_findings_review_ui.py tests\integration\test_assessment_reports_ui.py tests\integration\test_risk_register_ui.py tests\unit\test_automation_center_service.py -q
```

Result: `45 passed in 151.16s`.

### New workspace browser journey

```text
.venv\Scripts\python.exe -m pytest tests\integration\browser\test_task_6_3_5_browser_journeys.py::test_document_workspace_browser_journey -q
```

Result: `1 passed in 25.27s`.

The browser journey uploads a synthetic DOCX, runs the ISO workflow, generates a report, opens the document workspace, navigates to finding/report/run details, and verifies the workspace remains usable after returning.

Screenshots: `30_document_workspace.png` through `33_workspace_to_run.png`.

### Full regression

```text
.venv\Scripts\python.exe -m pytest -q
```

Result: `1447 passed, 7 skipped, 1 warning in 258.74s`.

The 7 skips are the previously documented live-LLM and symlink-privilege skips. The warning is the existing Pydantic `copy` deprecation in an unrelated automation test.

### Lint and formatting

```text
.venv\Scripts\python.exe -m ruff check <changed files>
.venv\Scripts\python.exe -m ruff format --check <changed files>
```

Result: `All checks passed!` and `7 files already formatted`.

Repository-wide Ruff still reports pre-existing findings in unrelated modules and test helpers; no unrelated files were changed.

## Acceptance Mapping

- Document is the navigation starting point: Evidence details now opens the workspace.
- Processing/analysis history is shown from persisted `SemanticAnalysisRun` rows.
- Findings reflect current persisted review states through `FindingsService`.
- Evidence and source locations preserve existing provenance semantics.
- Related risks appear only when a stored source finding ID belongs to the document.
- Related reports appear only when the stored snapshot contains the document or its findings/evidence.
- Existing Findings Review, Risk Register, Assessment Reports, and Automation Center detail views are reused.
- No new tables, no `WorkflowRun.document_id`, no report regeneration, and no schema migration.
- No raw ORM objects, credentials, filesystem paths, or storage locations are exposed by the workspace DTOs.

## Known Limitations

- The supplied task text was truncated during Stage 3; any additional Stage 3/4 requirements after “Findings — searchable” were not available.
- `soffice` remains absent, so real DOCX/XLSX visual rendering is still blocked.
- Live LLM integration remains NOT RUN.
- Manual human visual review remains separate from automated browser QA.