# TASK 6.3.7 — Stage 1 Architecture Discovery & Relationship Map

Date: 2026-11-26  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Baseline: current uncommitted working tree after TASK 6.3.6 Stage 2  
Stage: 1 discovery only. No production code changes.

## Scope

Map the actual persisted relationships that a document-centric workspace can use. No relationship is inferred unless a stored column, JSON field, or service contract demonstrates it.

## Relationship Map

### Document -> SemanticAnalysisRun

- Source model: `Document`, `SemanticAnalysisRun`.
- Stored link: `SemanticAnalysisRun.document_id` -> `documents.id`, nullable, `ON DELETE SET NULL`.
- Existing repository: `SemanticAnalysisRepository` in `src/iso_assistant/analysis/persistence.py`.
- Existing methods: `find_by_analysis`, `find_by_workflow_run`, `get`. No list-by-document method exists yet.
- Service access: `FindingsService` and `AssessmentReportService` read analyses indirectly; no document workspace read model exists.
- Project ownership: `SemanticAnalysisRun.project_id`; repository lookups are project-scoped where provided.
- Permission: `VIEW_PROJECT` is the established read permission.
- Directness: direct.
- Legacy: `document_id` is nullable; legacy analyses may be unlinked.

### SemanticAnalysisRun -> WorkflowRun

- Source model: `SemanticAnalysisRun`, `WorkflowRun`.
- Stored link: `SemanticAnalysisRun.workflow_run_id` -> `workflow_runs.run_id`, nullable, `ON DELETE SET NULL`.
- Existing repository: `SemanticAnalysisRepository.find_by_workflow_run`.
- Existing service: `WorkflowHistoryService.get_workflow_run` resolves the newest analysis for a run and exposes optional document metadata.
- Project ownership: both rows carry `project_id`; history service scopes by project.
- Permission: `VIEW_PROJECT`.
- Directness: direct, but optional.
- Legacy: older analyses may have no workflow run.

### SemanticAnalysisRun -> Finding

- Source model: `SemanticAnalysisRun`, `Finding`.
- Stored link: `Finding.analysis_id` -> `SemanticAnalysisRun.analysis_id`; no database foreign key.
- Existing service: `FindingsService.list_findings` filters by `document_id` and returns current persisted review status.
- Project ownership: `Finding.project_id`; service requires project access.
- Permission: `VIEW_PROJECT`.
- Directness: direct by analysis identifier.
- Legacy: findings without `document_id` remain readable but will not appear in a document workspace.

### Finding -> Evidence

- Source model: `Finding`, `Evidence`.
- Stored link: `Evidence.finding_id` -> `findings.id`, `ON DELETE CASCADE`.
- Existing service: `FindingsService.list_evidence`, `FindingsService.get_finding` (returns evidence views).
- Project ownership: `Evidence.project_id`; service scopes through the finding.
- Permission: `VIEW_PROJECT`.
- Directness: direct.
- Legacy: evidence may have nullable `document_id`; the workspace must use the finding/document link rather than assuming evidence document IDs are always present.

### Evidence -> EvidenceSourceLocation

- Source model: `Evidence`, `EvidenceSourceLocation`.
- Stored link: `EvidenceSourceLocation.evidence_id` -> `evidence.id`, `ON DELETE CASCADE`.
- Existing service: `FindingsService.list_source_locations`.
- Project ownership: resolved through the finding and evidence project scope.
- Permission: `VIEW_PROJECT`.
- Directness: direct.
- Legacy: source locations may be absent when provenance could not be determined; coordinates must remain unavailable rather than fabricated.

### Finding -> Risk

- Source model: `Finding`, `Risk`.
- Stored link: `Risk.source_finding_ids_json` JSON array of finding IDs. No foreign key and no join table.
- Existing service: `RiskAssessmentService.get_risk` returns `RiskView.source_finding_ids`; `list_risks` returns summaries with `source_finding_count`.
- Project ownership: `Risk.project_id`; service requires project access.
- Permission: `VIEW_PROJECT`.
- Directness: direct but JSON-based.
- Legacy: `source_finding_ids_json` may be empty. A risk must not be shown in a document workspace unless a source finding ID belongs to the selected document.

### Finding / Evidence -> AssessmentReport

- Source model: `Finding`, `Evidence`, `AssessmentReport`.
- Stored link: `AssessmentReport.snapshot_json` contains `document_ids`, `analysis_ids`, `detailed_findings`, and `evidence_register`. `AssessmentReport.document_ids_json` and `analysis_ids_json` duplicate scope identifiers.
- Existing service: `AssessmentReportService.get_report_sources` returns report analysis, document, finding, and evidence IDs from the stored snapshot.
- Project ownership: `AssessmentReport.project_id`; service requires project access.
- Permission: `VIEW_PROJECT`.
- Directness: resolved through the immutable snapshot.
- Legacy: older snapshots may have empty scope arrays. A report must not be shown unless the snapshot contains the document ID or a finding/evidence ID associated with the document.
- Immutability: opening the workspace must not regenerate or mutate reports.

## Gaps and Constraints

1. No existing `DocumentWorkspaceService`; a new read-model service is required.
2. No repository method lists analyses by document; add one to the existing `SemanticAnalysisRepository` rather than creating a parallel repository.
3. No direct `WorkflowRun.document_id`; the workspace must resolve workflow details through `SemanticAnalysisRun.workflow_run_id`.
4. Risk and report relationships are JSON/snapshot based, not foreign keys; the workspace must treat missing links as unavailable.
5. Legacy records may have nullable document, workflow, evidence, risk, and report links.
6. All UI navigation must use existing session-state handoff patterns and existing detail views; no duplicate detail pages.

## Stage 2 Read-Model Requirements

`DocumentWorkspaceService` should:

- validate trusted context, `VIEW_PROJECT`, and project access;
- load the document through `DocumentService`;
- list analyses through a new `SemanticAnalysisRepository.list_by_document`;
- resolve workflow details through `WorkflowHistoryService`;
- list current findings through `FindingsService.list_findings(document_id=...)`;
- list evidence and source locations through existing findings service methods;
- list related risks through `RiskAssessmentService.list_risks` plus `get_risk` source finding IDs;
- list related reports through `AssessmentReportService.list_reports` plus `get_report_sources`;
- return frozen DTOs only, with no raw ORM objects, paths, credentials, or storage locations.

## Stage 3 UI Requirements

The UI should use the existing Evidence details page as the entry point and navigate to a document workspace. Existing detail views should be reused for findings, evidence, risks, reports, and workflow runs. Missing relationships must render as unavailable, not as fabricated data.