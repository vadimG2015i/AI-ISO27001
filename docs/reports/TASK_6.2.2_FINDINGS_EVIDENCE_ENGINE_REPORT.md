# TASK 6.2.2 — Findings & Evidence Engine — Implementation Report

Status: **IMPLEMENTED (offline tests green; no live LLM run)**
Date: 2026-11-26
Scope: script/source implementation and tests only.

## 1. Architecture

TASK 6.2.1 produced a validated `SemanticAnalysisResult` inside the workflow, but
the generic `DocumentAnalyzer` protocol returns only findings, so the full result
was discarded before the Service Layer could persist it. TASK 6.2.2 closes that
gap:

```
Workflow Execution (AutomationService)
  -> SemanticAnalysisEngine -> SemanticAnalysisResult
  -> SemanticAnalysisCollector (per-execution ContextVar)
  -> FindingsService (Service Layer, has DB Session)
       -> SemanticAnalysisRun   (idempotency key: project_id + analysis_id)
       -> Finding rows          (one per SemanticFinding)
       -> Evidence rows         (one per SourceChunkReference, quote-verified)
  -> AuditLog (ASSESSMENT_AI_GENERATED)
```

Boundaries respected:

* No DB session inside the generic Automation Core or LLM engine.
* No second repository abstraction, no second RBAC, no duplicate
  ContentFinding/EvidenceReference (they did not exist in code; new `Finding`/
  `Evidence` models were added).
* Persistence is isolated from observer errors: a findings-persistence failure
  never changes workflow status and never discards the successful result.

## 2. Files created

| File | Purpose |
|---|---|
| `src/iso_assistant/analysis/collector.py` | Per-execution `SemanticAnalysisCollector` + `AnalysisRecord` (ContextVar) |
| `src/iso_assistant/analysis/findings.py` | `FindingStatus`, `STATUS_TRANSITIONS`, `FindingView`, `EvidenceView`, `FindingsPersistenceResult` |
| `src/iso_assistant/services/findings_service.py` | `FindingsService` (persist/read/lifecycle, RBAC, audit) |
| `tests/unit/services/test_findings_service.py` | Unit tests |
| `tests/integration/services/test_findings_persistence.py` | End-to-end persistence tests |

## 3. Files modified

| File | Change |
|---|---|
| `src/iso_assistant/db/models.py` | Added `Finding`, `Evidence`; added `analysis_id` + unique `(project_id, analysis_id)` to `SemanticAnalysisRun` |
| `src/iso_assistant/db/connection.py` | Additive `findings`/`evidence` table creation (checkfirst) |
| `src/iso_assistant/analysis/persistence.py` | `save` sets `analysis_id`; added `find_by_analysis` |
| `src/iso_assistant/analysis/analyzer_adapter.py` | Records result + chunks into the active collector |
| `src/iso_assistant/services/automation_service.py` | Wraps execution in `use_collector()`; persists findings after execution; surfaces persistence failures as `ObserverError` |

## 4. Findings model

`Finding` columns: `id`, `project_id`, `document_id`, `analysis_id`,
`workflow_run_id`, `finding_key` (stable per-analysis SemanticFinding id),
`category`, `title`, `description`, `justification`, `severity` (nullable),
`confidence`, `status`, `requirement_refs` (JSON), `standard_edition`,
`created_at`, `updated_at`. Unique `(analysis_id, finding_key)`.

Categories mirror `FindingCategory` exactly. `POTENTIAL_GAP` is stored as-is and
never auto-promoted to a confirmed non-conformity. `severity` stays NULL because
no justified severity rules exist yet.

## 5. Evidence model

`Evidence` columns: `id`, `finding_id`, `project_id`, `document_id`,
`chunk_index`, `chunk_id`, `source_quote`, `start_offset`, `end_offset`,
`page_number` (nullable), `section` (nullable), `reference_metadata`, `created_at`.

Mandatory rules enforced at persistence:

1. Evidence is tied to a concrete `document_id` (SET NULL only on doc deletion).
2. Quote is re-verified against the source chunk text (from the captured chunk
   batch) before insert.
3. Offsets are stored as absolute document offsets, not chunk-local.
4. A reference to a non-existent chunk raises `EvidenceValidationError`.
5. Evidence is only created from engine-validated `SemanticFinding` source refs.
6. Multiple evidence rows per finding are supported.
7. Re-processing the same `analysis_id` is a no-op (idempotent).

## 6. Persistence integration, transactions, idempotency

`FindingsService.persist_from_analysis`:

* revalidates trusted context, requires `RUN_ANALYSIS`, enforces project access;
* checks `SemanticAnalysisRepository.find_by_analysis(project_id, analysis_id)` and
  returns `created=False` if already present (idempotent);
* inserts the `SemanticAnalysisRun`, all `Finding` rows and all `Evidence` rows,
  then an `ASSESSMENT_AI_GENERATED` audit row, in one transaction (`flush`);
* on any error performs `db.rollback()` and re-raises, so a partial result is
  never committed.

`AutomationService.execute_workflow` calls this after execution using the same
`db` session and `workflow_run_id = context.run_id`. Persistence errors are
caught, rolled back, logged, and attached to `ExecutionResult.observer_errors`
via `dataclasses.replace` — the workflow status is unchanged and the result is
not lost. Because findings persistence is independent of the persistence
observer, an observer error (e.g. `on_workflow_finish`) does not prevent findings
from being saved (covered by a test).

## 7. Source coordinates (page/section)

`DocumentChunk` currently has no page/section fields, and `Document` stores only
`raw_text` (no page map). The pipeline therefore persists `page_number = NULL`
and `section = NULL` rather than fabricating coordinates. Absolute `start_offset`/
`end_offset` and `chunk_id` are always stored. Adding real page/section
coordinates requires extending the extraction/chunking pipeline (Phase 2 schema)
and is left as a documented follow-up.

## 8. ISO requirements mapping

Requirement refs are validated against the existing structural catalog
(`DEFAULT_ISO27001_PROFILE.control_catalog`, loaded from
`standards_loader.ISO_27001_2022_DATA`). Unknown identifiers are dropped (never
invented). `standard_edition` is stored on every finding. Findings are never
auto-marked compliant/non-compliant; they remain `POTENTIAL_*` categories.

## 9. RBAC and audit

* Reads (`list_findings`, `get_finding`, `list_evidence`): `VIEW_PROJECT` +
  project access.
* Persist: `RUN_ANALYSIS` + project access.
* Lifecycle: `REVIEW_GAP_ASSESSMENT` for review transitions; `APPROVE_GAP_ASSESSMENT`
  for `ACCEPTED`.
* Every status change writes an `AuditLog` (`ASSESSMENT_HUMAN_APPROVED`,
  `ASSESSMENT_HUMAN_REJECTED`, or `ASSESSMENT_HUMAN_REVISED`) with previous/new
  state. The LLM can never set `ACCEPTED`/`REJECTED`.
* All queries are project-scoped; cross-project access raises
  `UnauthorizedActionError`.

## 10. Finding lifecycle

Statuses: `NEW`, `UNDER_REVIEW`, `ACCEPTED`, `REJECTED`, `NEEDS_MORE_EVIDENCE`.
Allowed transitions are declared in `STATUS_TRANSITIONS`; invalid or no-op
transitions raise `FindingStatusChangeError`. No review UI is implemented (out of
scope).

## 11. Testing

New tests: 14 (unit + integration), all passing offline. Coverage includes
contracts, quote/offset validation, requirement filtering, idempotency, multiple
evidence per finding, RBAC/project isolation, lifecycle transitions + audit, and
end-to-end persistence through `AutomationService` (including observer-error
isolation).

Command:
`pytest tests/unit/analysis tests/unit/services/test_findings_service.py tests/integration/analysis tests/integration/services tests/integration/automation/test_iso_document_processing_workflow.py`
-> 75 passed.

Static checks: `ruff check` clean on new/changed files; `py_compile` OK.

Regression: the broader affected set (analysis, services, runtime, automation,
E2E workflow) passes except the pre-existing invalid-PDF fixture failure in
`test_bootstrap` (unrelated to this task).

## 12. Remaining limitations

* Page/section coordinates are NULL until the extraction/chunking pipeline
  provides them.
* No Human Review UI (TASK 6.2.3+).
* `severity` is not auto-derived (no justified rules yet).
* Live LLM quality is unverified (no live run).

## 13. Readiness for TASK 6.2.3

The domain model, persistence, idempotency, RBAC, audit and lifecycle transitions
are in place. TASK 6.2.3 (Human Review) can build on `FindingsService`
(`list_findings`, `get_finding`, `list_evidence`, `transition_status`) and the
`Finding`/`Evidence` rows without schema changes.