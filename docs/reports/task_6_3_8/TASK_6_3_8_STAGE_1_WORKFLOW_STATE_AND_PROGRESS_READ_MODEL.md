# TASK 6.3.8 — Stage 1 Unified Workflow State & Progress Read Model

Date: 2026-11-27  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Baseline: current uncommitted working tree after TASK 6.3.7  
Stage: 1 read-model implementation. No database schema changes.

## Objective

Extend the existing `DocumentWorkspaceService` with a factual operator progress model for one document. The model describes persisted state only; it does not infer approval, acceptance, or completion that has not been recorded.

## Design

### No new service or entity

The existing `DocumentWorkspaceService` is extended. No `Case`, `AssessmentCase`, parallel workflow service, or new table was introduced.

### New DTOs

`src/iso_assistant/services/document_workspace_service.py`

Added:

- `WorkflowStageEntry`
  - `stage`
  - `status` (`COMPLETE`, `CURRENT`, `PENDING`)
  - `detail`
  - optional `action_label`
  - optional `action_target`
  - optional `action_id`
- `DocumentWorkflowProgress`
  - `stages`
  - `current_stage`
  - `next_action_label`
  - `next_action_target`
  - `next_action_id`
  - `export_count`

`DocumentWorkspace` now also exposes:

- `export_count`
- `workflow`

### Stage model

The progress model contains nine stages:

1. **Document** — the persisted document is accessible.
2. **Processing** — content availability and extraction status.
3. **Analysis** — semantic analysis executions and latest status.
4. **Findings** — current persisted findings.
5. **Review** — findings still in `NEW` status.
6. **Risks** — risks linked to the document’s findings.
7. **Treatment** — risk treatment status.
8. **Report** — stored report snapshots that include the document.
9. **Export** — stored report exports for related reports.

### Status rules

- `COMPLETE` only when the persisted state demonstrates completion.
- `CURRENT` for the first stage that needs operator action.
- `PENDING` for later stages whose prerequisites are not present.
- `current_stage` is the first `CURRENT` stage, or `Complete` when all stages are complete.
- `next_action_*` comes from the current stage and is safe to use for navigation.

### Export count

`export_count` is the sum of stored exports for reports related to the document, loaded through `AssessmentReportExportService.list_exports`. The workspace does not read export files or expose storage paths.

## Relationships Used

- Document -> analyses: `SemanticAnalysisRepository.list_by_document`.
- Analyses -> workflow details: `WorkflowHistoryService`.
- Document -> findings/evidence: `FindingsService`.
- Findings -> risks: `RiskAssessmentService` source finding IDs.
- Findings/evidence -> reports: `AssessmentReportService.get_report_sources`.
- Reports -> exports: `AssessmentReportExportService.list_exports`.

## RBAC and Safety

- The service revalidates trusted context, `VIEW_PROJECT`, and project access.
- Cross-project document access is normalized to `DocumentWorkspaceNotFoundError`.
- No raw ORM objects, credentials, filesystem paths, or storage locations are returned.
- No human review, risk acceptance, or report generation is performed by the read model.

## Validation

### Focused service tests

```text
.venv\Scripts\python.exe -m pytest tests\integration\services\test_document_workspace_service.py -q
```

Result: `3 passed in 1.84s`.

The aggregation test now creates a finding, risk, report, export, and accepted finding, then verifies:

- `export_count == 1`;
- nine workflow stages;
- `current_stage == "Treatment"`;
- `next_action_target == "Risk Register"`.

### Workspace browser regression

```text
.venv\Scripts\python.exe -m pytest tests\integration\browser\test_task_6_3_5_browser_journeys.py::test_document_workspace_browser_journey -q
```

Result: `1 passed in 24.80s`.

### Lint

Changed files pass Ruff check and formatting.

## Remaining Work

The supplied task text was truncated during Stage 1. The next stages should use this read model to render progress and next-action guidance in the Document Workspace, then verify the complete operator journey. No production UI changes were made in this stage.