# TASK 6.3.8 — Stage 0 Operator Workflow Discovery

Date: 2026-11-27  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Baseline: current uncommitted working tree after TASK 6.3.7  
Stage: 0 discovery only. No production code changes.

## 1. Current Operator Journey

The current operator journey is document-centric but not yet a single guided workflow:

1. The operator opens **Evidence** and uploads or selects a document.
2. The operator opens **Document details** and can:
   - open the **Document Workspace**;
   - open **Automation Center** with the document preselected.
3. In **Automation Center**, the operator runs the ISO workflow and reviews history/run details.
4. The operator leaves the workspace to **Findings Review** to inspect and decide findings.
5. The operator leaves again to **Risk Register** to create or update risks and treatment.
6. The operator leaves again to **Assessment Reports** to generate, export, and inspect reports.
7. The operator returns to the Document Workspace to see the updated counts and links.

The workspace is the central entry point, but the operator must manually navigate between top-level pages and remember which page owns the next action.

## 2. Existing Navigation Paths

### Evidence

`ui/evidence.py`

- Upload document.
- Select a document.
- Open document details.
- Open Document Workspace.
- Open Automation Center with the selected document.

### Document Workspace

`ui/document_workspace.py`

- Shows overview, processing history, findings, evidence, related risks, and related reports.
- Navigates to:
  - workflow run details;
  - finding details;
  - risk detail;
  - report detail;
  - Automation Center for a new analysis;
  - Evidence.

### Automation Center

`ui/automation_center.py`

- Workflow catalogue and execution.
- History and run details.
- Embedded Findings Review, Assessment Reports, and Risk Register views.
- The top-level radio has: Workflows, History, Run detail, Findings Review, Assessment Reports, Risk Register.

### Findings Review

`ui/findings_review.py`

- Filter/search findings.
- Open finding details.
- Apply human review decisions.
- Evidence and source-location details are shown inside the finding detail.

### Risk Register

`ui/risk_register.py`

- List/create/assess/treat/detail views.
- Create risk, link findings, assess risk, plan treatment, start treatment, record review, accept/close risk.
- Detail view includes treatment actions, reviews, residual risk, escalation, and history.

### Assessment Reports

`ui/assessment_reports.py`

- List reports.
- Generate report from document/analysis scope.
- Open report detail.
- Export PDF/DOCX/XLSX and inspect stored exports.

### Sidebar

`ui/auth.py`

- Project dashboard.
- Evidence.
- Document Workspace.
- Automation Center.
- Risk Register.
- Assessment Reports.
- Team & Access.
- Settings.

## 3. Existing Service Operations and Contracts

### DocumentWorkspaceService

`src/iso_assistant/services/document_workspace_service.py`

- `get_workspace(db, user_context, project_id, document_id) -> DocumentWorkspace`.
- Revalidates trusted context, `VIEW_PROJECT`, and project access.
- Loads the document through `DocumentService`.
- Lists analyses through `SemanticAnalysisRepository.list_by_document`.
- Resolves workflow details through `WorkflowHistoryService`.
- Lists findings/evidence/source locations through `FindingsService`.
- Lists related risks through `RiskAssessmentService`.
- Lists related reports through `AssessmentReportService`.
- Returns frozen DTOs only.

### AutomationCenterService

`src/iso_assistant/services/automation_center_service.py`

- `list_workflows`.
- `get_document_context`.
- `execute_workflow`.
- Persisted-document context is validated and loaded by the service; caller-supplied filename/content cannot override it.
- Legacy `filename` + `content_b64` remains supported.

### FindingsService

`src/iso_assistant/services/findings_service.py`

- `list_findings` with project, status, category, document, requirement, search, sort, and pagination.
- `get_finding`.
- `list_evidence`.
- `list_source_locations`.
- `persist_from_analysis`.
- `apply_review_decision` with human confirmation and audit logging.

### RiskAssessmentService

`src/iso_assistant/services/risk_assessment_service.py`

- `list_risks`, `get_risk`, `get_risk_history`.
- `create_risk`, `link_findings`, `unlink_finding`.
- `assess_risk`, `plan_treatment`, `start_treatment`, `submit_for_review`, `record_review`, `accept_risk`, `close_risk`.
- Treatment actions, review scheduling/performance, residual risk, escalation, and notification services.
- Source findings are stored in `Risk.source_finding_ids_json`.

### AssessmentReportService

`src/iso_assistant/services/assessment_report_service.py`

- `list_scope_options`.
- `generate_report`.
- `list_reports`.
- `get_report`.
- `get_report_sources`.
- Reports are immutable snapshots; generation creates a new version.

### WorkflowHistoryService

`src/iso_assistant/services/workflow_history_service.py`

- `list_workflow_runs`.
- `get_workflow_run`.
- Run detail includes status, timing, node runs, and optional document metadata resolved through `SemanticAnalysisRun`.

### DocumentService

`src/iso_assistant/services/document_service.py`

- `list_documents`, `get_document`, `ingest_document`, `read_document_bytes`, `delete_document`.
- Revalidates trusted context, `VIEW_PROJECT`, project access, and upload-directory path safety.

## 4. Persisted Relationships

- `Document -> SemanticAnalysisRun`: direct via nullable `SemanticAnalysisRun.document_id`.
- `SemanticAnalysisRun -> WorkflowRun`: direct via nullable `workflow_run_id`.
- `SemanticAnalysisRun -> Finding`: direct via `Finding.analysis_id` (no FK).
- `Finding -> Evidence`: direct via `Evidence.finding_id`.
- `Evidence -> EvidenceSourceLocation`: direct via `evidence_id`.
- `Finding -> Risk`: JSON array `Risk.source_finding_ids_json` (no FK/join table).
- `Finding/Evidence -> AssessmentReport`: immutable snapshot JSON and report scope JSON fields (no FK).
- Legacy records may have missing links. The workspace already treats missing relationships as unavailable.

No new `Case` or `AssessmentCase` entity is required for the current relationships. A case entity would duplicate existing project/document/analysis/finding/risk/report scopes.

## 5. RBAC Requirements

Permissions are defined in `src/iso_assistant/constants.py`.

| Operation | Permission |
|---|---|
| Open workspace/document/analysis/finding/evidence | `VIEW_PROJECT` |
| Upload document | `UPLOAD_DOCUMENT` |
| Delete document | `DELETE_DOCUMENT` |
| Run workflow/analysis | `RUN_ANALYSIS` |
| Human finding review | `REVIEW_GAP_ASSESSMENT` / `APPROVE_GAP_ASSESSMENT` as enforced by `FindingsService` |
| Create risk | `CREATE_RISK` |
| Update/link risk findings | `UPDATE_RISK` |
| Accept risk | `ACCEPT_RISK` |
| Generate/export report | `VIEW_PROJECT` plus report service checks |
| Team/access administration | `ADMIN_CONFIG` |

All services revalidate trusted context and project membership. UI must not duplicate or weaken these checks.

## 6. Existing Audit Events

Relevant audit actions include:

- `DOCUMENT_UPLOAD`, `DOCUMENT_DELETE`.
- `ASSESSMENT_AI_GENERATED`.
- `ASSESSMENT_HUMAN_APPROVED`, `ASSESSMENT_HUMAN_REJECTED`, `ASSESSMENT_HUMAN_REVISED`.
- `WORKFLOW_STARTED`, `WORKFLOW_COMPLETED`, `WORKFLOW_FAILED`, `WORKFLOW_RECOVERED`.
- `RISK_CREATED`, `RISK_FINDING_LINKED`, `RISK_FINDING_UNLINKED`, `RISK_ASSESSED`.
- `RISK_TREATMENT_PLANNED`, `RISK_SUBMITTED_FOR_REVIEW`, `RISK_TREATMENT_REVIEWED`.
- `RISK_ACCEPTED`, `RISK_CLOSED`, `RISK_REVIEW_SCHEDULED`, `RISK_REVIEW_PERFORMED`.
- `RESIDUAL_RISK_ASSESSED`, `RISK_ACCEPTANCE_REVIEWED`, `RISK_ESCALATED`, `RISK_ESCALATION_RESOLVED`.
- `TREATMENT_ACTION_CREATED`, `TREATMENT_ACTION_UPDATED`, `TREATMENT_ACTION_ASSIGNED`, `TREATMENT_ACTION_STATUS_CHANGED`, `TREATMENT_ACTION_COMPLETED`, `TREATMENT_ACTION_BLOCKED`.
- `ASSESSMENT_REPORT_GENERATED`, `ASSESSMENT_REPORT_EXPORTED`, `ASSESSMENT_REPORT_EXPORT_DOWNLOADED`, `ASSESSMENT_REPORT_EXPORT_FAILED`.

The unified workflow must rely on these existing audit events; it must not create a parallel audit trail.

## 7. Missing Workflow Transitions or Navigation Handoffs

1. The workspace does not expose a single “current stage” or progress model.
2. The workspace does not provide a direct “Review findings” action; the operator must navigate to Automation Center/Findings Review manually.
3. The workspace does not provide a direct “Create/update risk” action from a finding or document.
4. The workspace does not provide a direct “Generate report” action.
5. The workspace does not provide a direct “Export report” action.
6. The workspace does not show whether human review is pending, risks are overdue, or reports are current.
7. Returning from a detail page to the workspace requires using the sidebar; there is no contextual “Back to document” action on every detail page.
8. The workspace does not show the next recommended action based on persisted state.

## 8. Duplicate or Confusing UI Operations

1. Automation Center embeds Findings Review, Assessment Reports, and Risk Register while the sidebar also exposes them as top-level pages.
2. The workspace and Automation Center both show analyses, findings, risks, and reports, but with different levels of detail.
3. “Run another analysis” in the workspace always opens the Workflows view; it does not distinguish between a new run and an existing run.
4. Report generation is available in Assessment Reports, but the workspace only links to existing reports.
5. Risk creation is available in Risk Register, but the workspace does not link a selected finding to risk creation.
6. Evidence details are embedded in Findings Review, while the workspace shows an evidence table; the operator may not know which view is authoritative for source coordinates.

## 9. Existing Test Coverage

- `tests/integration/services/test_document_workspace_service.py`: workspace aggregation, cross-project rejection, legacy unlinked document.
- `tests/integration/browser/test_task_6_3_5_browser_journeys.py`: persisted-document journey, workspace journey, RBAC/negative browser scenarios.
- `tests/integration/test_task_05_6b_evidence_ui.py`: Evidence UI.
- `tests/integration/test_findings_review_ui.py`: Findings Review UI and human decisions.
- `tests/integration/test_risk_register_ui.py`: Risk Register UI.
- `tests/integration/test_assessment_reports_ui.py`: report generation/detail/export UI.
- `tests/integration/services/test_findings_persistence.py`: persisted document/analysis/finding/evidence chain.
- `tests/unit/test_workflow_history_and_concurrency.py`: run history and concurrency.
- `tests/integration/test_e2e_assessment_pipeline.py`: end-to-end assessment pipeline.
- `tests/integration/test_risk_e2e_journey.py`: risk lifecycle journey.

Coverage is strong per page/service, but there is no single test that proves the complete operator journey from document upload through review, risk, report, export, and return to workspace.

## 10. Proposed Target Operator Journey

1. Operator opens **Evidence**, selects/uploads a document, and opens **Document Workspace**.
2. Workspace shows a stage progress model:
   - Document;
   - Processing;
   - Analysis;
   - Findings;
   - Review;
   - Risks;
   - Treatment;
   - Report;
   - Export.
3. Workspace shows the next recommended action and a primary action button.
4. Operator starts a new analysis or opens the latest run.
5. Operator reviews findings and applies human decisions from the workspace or a linked detail view.
6. Operator creates/updates risks from a finding or the workspace.
7. Operator plans/monitors treatment and reviews residual risk.
8. Operator generates a report from the workspace.
9. Operator exports and inspects the report.
10. Operator returns to the workspace and sees updated stage progress and counts.

The target journey reuses existing services, pages, permissions, audit events, and persistence. It does not introduce a new case entity or workflow engine.