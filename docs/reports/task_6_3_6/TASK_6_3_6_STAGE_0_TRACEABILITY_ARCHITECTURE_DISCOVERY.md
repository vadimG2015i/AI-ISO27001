# TASK 6.3.6 — Stage 0 End-to-End Traceability Architecture Discovery

Date: 2026-11-26  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Base HEAD: `6616788 chore: exclude task reports from project checkpoint`  
Stage: 0 discovery only. No production code was changed.

## Scope

Stage 0 maps the current end-to-end document traceability chain:

`Evidence upload -> Document -> Workflow Run -> Semantic Analysis -> Findings -> Evidence -> source document location`

The goal is to identify what already exists, where identifiers are persisted, and where the chain is only partial before any Stage 1 design or implementation.

## Stage 0 Data-Flow Table

| Stage | Actual model / DTO | Identifiers and links | Service / UI path | Traceability status |
|---|---|---|---|---|
| Evidence upload | `Document` (`src/iso_assistant/db/models.py:72`) | `Document.id`, `project_id`, `file_hash` | `ui/evidence.py:107` calls `DocumentService.ingest_document`; returned document ID is stored in `st.session_state["evidence_selected_id"]` at `ui/evidence.py:431-437` | PARTIAL: document ID exists and is selected in Evidence UI, but it is not passed to Automation Center. |
| Document Processing | `Document` plus `ExtractedDocument` / `TextSegment` | `Document.id`; extraction metadata; segments exist only in the extractor result | Ingestion persists `raw_text` and metadata at `src/iso_assistant/services/document_service.py:230-246`; workflow extraction returns `raw_text` and `segments` at `src/iso_assistant/automation/tasks/iso27001/document_extraction.py:139-156` | PARTIAL: ingestion creates a persisted Document; workflow extraction does not create or reference a Document row and does not persist segments. |
| Workflow execution | `WorkflowDefinition`, `ExecutionContext`, `ExecutionResult` | `run_id`, `project_id`, `actor_user_id`, `correlation_id` | `ui/automation_center.py:207-214` calls `center.execute_workflow` without `document_id`; `AutomationCenterService.execute_workflow` accepts optional `document_id` at `src/iso_assistant/services/automation_center_service.py:239-271` | PARTIAL: service-level optional document hint exists, but UI and workflow external contract do not supply it. |
| Workflow external inputs | `ExternalInputDeclaration` | `filename`, `content_b64` only | `src/iso_assistant/automation/workflows/iso27001.py:117-122` | MISSING: no `document_id` external input. |
| Workflow node mapping | `WorkflowNode.input_mapping` | `analyze` receives `filename`, `chunk_batch`, `segments` | `src/iso_assistant/automation/workflows/iso27001.py:95-110` | MISSING: `analyze` does not map a document ID. |
| WorkflowRun persistence | `WorkflowRun`, `WorkflowNodeRun` (`src/iso_assistant/db/models.py:1168`, `:1230`) | `run_id`, `project_id`, `actor_user_id`, `workflow_id`, `workflow_version`, `correlation_id` | `DatabasePersistenceObserver` creates/updates runs at `src/iso_assistant/services/workflow_persistence_observer.py:151-186`; external inputs are never stored (`:20`) | PARTIAL: run is durable and project-scoped, but has no `document_id`; document linkage exists only indirectly through analysis/finding rows. |
| Semantic Analysis | `SemanticAnalysisInput`, `SemanticAnalysisResult` | optional `document_id`, `analysis_id`, `filename` | `src/iso_assistant/analysis/contracts.py:129-165`; adapter reads context at `src/iso_assistant/analysis/analyzer_adapter.py:66-83` | PRESENT: document ID is optional and propagated through the per-execution context when supplied. |
| SemanticAnalysisRun | `SemanticAnalysisRun` (`src/iso_assistant/db/models.py:359`) | `analysis_id`, `project_id`, nullable `document_id`, nullable `workflow_run_id` | `SemanticAnalysisRepository.save` at `src/iso_assistant/analysis/persistence.py:24-56`; called from `FindingsService.persist_from_analysis` at `src/iso_assistant/services/findings_service.py:104-110` | PRESENT: analysis row can link to both source document and workflow run. |
| Findings persistence | `Finding` (`src/iso_assistant/db/models.py:422`) | `id`, `project_id`, nullable `document_id`, `analysis_id`, nullable `workflow_run_id`, `finding_key` | `FindingsService.persist_from_analysis` at `src/iso_assistant/services/findings_service.py:113-135` | PRESENT: finding is linked to document, analysis, and workflow run when those values are available. |
| Evidence persistence | `Evidence` (`src/iso_assistant/db/models.py:486`) | `id`, `finding_id`, `project_id`, nullable `document_id`, `chunk_index`, `chunk_id`, absolute offsets | `FindingsService._build_evidence` at `src/iso_assistant/services/findings_service.py:233-269` | PRESENT: evidence is tied to finding and source document, with quote and offsets. |
| Document Provenance | `EvidenceSourceLocation` (`src/iso_assistant/db/models.py:529`) | `evidence_id`, nullable `document_id`, `segment_index`, element/page/paragraph/sheet/cell/table/row/column, raw and prepared offsets | `FindingsService._build_source_locations` at `src/iso_assistant/services/findings_service.py:271-309`; read via `list_source_locations` at `:439-460` | PRESENT: source coordinates are persisted and resolved from prepared-text segments. |
| Read DTOs / UI | `FindingView`, `EvidenceView`, `EvidenceSourceLocationView`, `WorkflowRunSummary` | `FindingView.document_id` / `analysis_id`; `EvidenceView.document_id`; source location `document_id`; workflow DTO has no document ID | `src/iso_assistant/analysis/findings.py:64-101`, `:129-145`; `src/iso_assistant/services/workflow_history_service.py:67-115`; UI at `ui/findings_review.py:299-324` | PARTIAL: document ID is visible on findings, but analysis/workflow IDs are not shown; evidence rows show coordinates but not document ID/name; workflow DTO has no document link. |

## Current End-to-End Chain

1. `ui/evidence.py` uploads bytes through `DocumentService.ingest_document`.
2. `DocumentService` validates, stores the file, extracts text, and persists a `Document` row with `id`, `raw_text`, and metadata.
3. Automation Center separately accepts `filename` and base64 `content_b64`; it does not consume the selected Evidence document ID.
4. The workflow extracts text again, prepares it, chunks it, and sends chunks plus segments to the analyzer.
5. `SemanticDocumentAnalyzer` reads the optional document ID from the per-execution context and records the full `SemanticAnalysisResult` in the collector.
6. `AutomationService` persists collected records through `FindingsService.persist_records`, passing the workflow `run_id`.
7. `FindingsService` writes `SemanticAnalysisRun`, `Finding`, `Evidence`, and `EvidenceSourceLocation` rows.
8. Findings Review reads findings, evidence, source locations, and review history through services and DTOs.

## Confirmed Architecture Constraints

- Automation Core remains independent of ISO-specific traceability. The ISO workflow definition imports only Automation Core workflow models (`src/iso_assistant/automation/workflows/iso27001.py:20-29`).
- ISO-specific document/analysis linkage belongs in the ISO Assistant service layer and adapters, not in the generic Automation Core.
- Existing persistence is additive and compatible: document, analysis, finding, evidence, and workflow-run links are nullable where the current chain can legitimately lack a document.
- External workflow inputs contain only `filename` and `content_b64`; no credentials or session secrets are accepted.
- `external_inputs` are never persisted by the workflow persistence observer (`src/iso_assistant/services/workflow_persistence_observer.py:20`).
- The UI does not access the database directly for these flows; it uses services and repositories.
- Human review remains a separate authorized action; analysis persistence does not auto-confirm findings.
- No second Document Repository, parallel Findings/Evidence system, or duplicate RBAC/Audit layer exists in the current chain.

## Traceability Gaps Found

1. **Upload-to-workflow handoff is missing.** Evidence upload stores `evidence_selected_id`, but Automation Center does not read or pass it.
2. **Workflow contract has no document identifier.** `external_inputs` and the `analyze` node mapping omit `document_id`.
3. **WorkflowRun has no document identifier.** A run can be linked to a document only indirectly through `SemanticAnalysisRun` or `Finding`.
4. **Two extraction paths are not unified.** Ingestion persists a `Document`; workflow extraction returns text/segments without persisting or referencing a Document.
5. **Read models expose only part of the chain.** `FindingView` omits `workflow_run_id`; evidence UI rows omit document ID/name; workflow DTOs omit document linkage.
6. **Source locations are strong but under-surfaced.** `EvidenceSourceLocation` stores document ID and coordinates, while the findings evidence table shows coordinates without the document name or ID.

## Stage 1 Decision Points

These are discovery outputs, not implementation decisions:

- Whether to add an optional `document_id` external input and map it to the `analyze` node.
- Whether `WorkflowRun` should carry an optional `document_id`, or whether the analysis/finding link is sufficient.
- Whether the Automation Center UI should pass the selected Evidence document ID when executing the ISO document workflow.
- How to expose analysis/workflow/document identifiers in read DTOs without leaking internal or sensitive data.
- Whether document ingestion should persist provenance segments, or whether workflow extraction remains the sole segment producer.

## Validation

No test or lint command was run for this stage because the only change is this discovery report. No production files, migrations, dependencies, or workflow definitions were modified.