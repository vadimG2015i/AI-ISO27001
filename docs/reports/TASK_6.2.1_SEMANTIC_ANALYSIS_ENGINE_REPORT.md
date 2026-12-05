# TASK 6.2.1 — Semantic Analysis Engine — Implementation Report

Status: **IMPLEMENTED (static + offline tests green; no live LLM run performed)**
Date: 2026-11-26
Scope: script/source implementation and tests only. No live Ollama/OpenAI calls were made.

## 1. Architecture

The task introduces an ISO-specific semantic analysis layer that sits between the
generic Automation Core and the LLM provider abstraction:

```
DocumentProcessing (extract -> prepare -> chunk)
    -> Prepared DocumentChunkBatch
    -> SemanticAnalysisEngine            (src/iso_assistant/analysis/engine.py)
        -> AnalysisProfile               (versioned instructions + catalog)
        -> LLMClient (provider-independent)
            -> OllamaAdapter / OpenAIAdapter / FakeLLMClient
        -> Structured, validated SemanticAnalysisResult
    -> SemanticDocumentAnalyzer          (bridges engine to DocumentAnalyzer protocol)
    -> analyze_document_handler          (existing workflow task, unchanged contract)
    -> DocumentAnalysisOutput (findings, fully traceable)
```

Design boundaries respected:

* No second LLM provider registry: the engine consumes the existing
  `iso_assistant.llm.contracts.LLMClient` protocol. The new `OllamaAdapter`
  *implements* that protocol; it does not add a registry.
* No second RBAC / user system.
* No ISO business logic in the generic Automation Core. All ISO logic lives in
  `iso_assistant.analysis` and `iso_assistant.automation.tasks.iso27001`.
* No arbitrary Python/shell execution.
* No new dependencies.

## 2. Files created

| File | Purpose |
|---|---|
| `src/iso_assistant/analysis/__init__.py` | Package exports |
| `src/iso_assistant/analysis/errors.py` | Error hierarchy (safe messages) |
| `src/iso_assistant/analysis/contracts.py` | Pydantic v2 contracts (input/result/findings/source refs) |
| `src/iso_assistant/analysis/context.py` | Per-execution filename `ContextVar` |
| `src/iso_assistant/analysis/profile.py` | Versionable `AnalysisProfile` + ISO 27001:2022 profile |
| `src/iso_assistant/analysis/engine.py` | `SemanticAnalysisEngine` |
| `src/iso_assistant/analysis/analyzer_adapter.py` | `SemanticDocumentAnalyzer` (DocumentAnalyzer bridge) |
| `src/iso_assistant/analysis/persistence.py` | `SemanticAnalysisRepository` |
| `src/iso_assistant/llm/ollama_adapter.py` | Ollama `LLMClient` implementation |
| `tests/unit/analysis/test_contracts.py` | Contract tests |
| `tests/unit/analysis/test_profile.py` | Profile tests |
| `tests/unit/analysis/test_engine.py` | Engine tests |
| `tests/unit/analysis/test_analyzer_adapter.py` | Adapter tests |
| `tests/unit/analysis/test_persistence.py` | Persistence tests |
| `tests/unit/llm/test_ollama_adapter.py` | Ollama adapter tests |
| `tests/unit/runtime/test_default_analyzer.py` | Composition-root factory tests |
| `tests/integration/analysis/test_semantic_workflow.py` | Full 4-node workflow integration |

## 3. Files modified

| File | Change |
|---|---|
| `src/iso_assistant/automation/tasks/iso27001/document_analysis.py` | Publish filename via `use_document_filename` before invoking the analyzer (backward compatible; stub analyzers unaffected) |
| `src/iso_assistant/automation/workflows/iso27001.py` | Added `analyze` node; version 1.0.0 -> 2.0.0; description updated |
| `src/iso_assistant/runtime/composition.py` | Added `create_default_analyzer()` (real LLM-backed analyzer, fail-closed) |
| `src/iso_assistant/runtime/__init__.py` | Export `create_default_analyzer` |
| `src/iso_assistant/db/models.py` | Added `SemanticAnalysisRun` model |
| `src/iso_assistant/db/connection.py` | Additive `semantic_analysis_runs` table creation (checkfirst) |
| `ui/automation_center.py` | Build service with real analyzer-backed runtime when configured; fall back otherwise |
| `tests/integration/automation/test_iso_document_processing_workflow.py` | Updated for 4-node workflow (deterministic analyzer injected; node sets include `analyze`; version 2.0.0) |

No business logic, existing tests weakened, or destructive git operations were used.

## 4. Pydantic contracts (strict, `extra="forbid"`)

* `SourceChunkReference`: `chunk_index`, `chunk_id`, `page_number?`, `section?`,
  `start_offset`, `end_offset`, `quote`; validates `end > start`.
* `SemanticFinding`: `finding_id`, `category` (closed enum), `statement`,
  `source_refs` (>=1), `justification`, `requirement_refs`, `confidence?`.
* `SemanticAnalysisInput`: `document_id?`, `filename`, `chunk_batch`,
  `document_context?`, `profile_id`, `profile_version`.
* `SemanticAnalysisResult`: `analysis_id`, document reference, `provider`,
  `model`, profile id/version, `standard_edition`, `status`, `summary`, `themes`,
  `findings`, `warnings`, `limitations`, `analyzed_chunk_count`. Validates unique
  finding ids and that `INSUFFICIENT_CONTEXT` has no findings.
* `AnalysisStatus`: `COMPLETED`, `COMPLETED_WITH_WARNINGS`, `INSUFFICIENT_CONTEXT`.
* `FindingCategory`: `CONFIRMED_INFORMATION`, `POTENTIAL_CONFORMITY`,
  `POTENTIAL_GAP`, `INSUFFICIENT_INFORMATION`, `CONTRADICTION`.

The raw LLM response is never stored as the sole result; only the validated
structured result is persisted.

## 5. Analysis profile

`AnalysisProfile` is immutable and versioned (`iso27001.semantic_analysis` v1.0.0,
`ISO/IEC 27001:2022`). It defines purpose, scope, model instructions, expected
result structure, compliance rules, insufficient-evidence rules, and source
reference rules. The control catalog is loaded from the existing
`standards_loader.ISO_27001_2022_DATA` (118 structural entries); the profile does
not fabricate controls. If the catalog is empty, requirement referencing is
disabled and the limitation is recorded.

## 6. Engine behaviour and quality rules

* Frames document text as untrusted data (prompt-injection defence) and keeps it
  out of the system prompt.
* Verifies every finding's `source_quote` against the chunk text and converts
  local offsets to absolute document offsets.
* Rejects (as warnings, never silent) findings with bad offsets/quotes.
* Filters `requirement_refs` against the structural catalog; unknown refs are
  dropped with a warning (no invented controls).
* Distinguishes confirmed info / potential conformity / potential gap /
  insufficient info / contradiction; absence is never a proven non-conformity.
* Returns `INSUFFICIENT_CONTEXT` (not an error) when there is no analyzable
  content; enforces a request-size limit and skips oversized chunks with a warning.
* Fails closed on provider errors (`SemanticAnalysisProviderError`) and malformed
  responses (`SemanticAnalysisResponseError`).

## 7. Provider integration

* Existing `LLMClient` protocol reused (`iso_assistant.llm.contracts`).
* New `OllamaAdapter` implements `LLMClient` via Ollama `/api/chat` with
  connect/read timeouts, model-not-found handling, and safe error messages.
* `OpenAIAdapter` already existed and satisfies the same protocol; it can be
  injected into the engine without changes.
* `FakeLLMClient` is used only for deterministic tests and is never presented as
  real analysis. `create_default_analyzer()` fails closed for `mock`/unsupported
  providers.
* No API keys or full document text are logged.

## 8. Workflow integration

`iso27001.document_processing` is now version 2.0.0 with nodes
`extract -> prepare -> chunk -> analyze`. The `analyze` node uses the existing
`iso27001.document_analysis` task and `DocumentChunkBatch` data flow. The
composition root registers a real analyzer via `create_default_analyzer()`; when
no analyzer is registered the node fails closed (no fabricated success).

Backward compatibility: the `DocumentAnalyzer` protocol and
`DocumentAnalysisOutput` contract are unchanged. The only handler change is
publishing the filename through a `ContextVar`, which existing analyzers ignore.

## 9. Persistence

Added `SemanticAnalysisRun` (project-scoped, FK to `projects`/`documents`/
`workflow_runs`, provider/model/profile/status + `result_json`). It does not
duplicate Document/Project/User/AuditLog/WorkflowRun. `SemanticAnalysisRepository`
saves/loads results. The table is created additively (`checkfirst`) for existing
databases.

Remaining integration (documented, not silently omitted): the generic
`analyze_document_handler` has no DB session, so automatic persistence of the
full result from inside the workflow node is not wired. The repository is the
integration surface; a follow-up should persist the result at the service layer
where a `Session` is available.

## 10. Testing

New tests: 68+ (contracts, profile, engine, adapter, persistence, Ollama adapter,
composition factory, full workflow integration). All pass offline. The TASK 6.2.4
provenance work adds source-segment coverage on top of this engine.

Command:
`pytest tests/unit/analysis tests/unit/llm/test_ollama_adapter.py tests/unit/runtime/test_default_analyzer.py tests/integration/analysis tests/integration/automation/test_iso_document_processing_workflow.py tests/unit/runtime/test_composition.py`
-> 88 passed.

Static checks: `ruff check` clean on all new/changed files; `py_compile` OK.

Full-suite note: the repository working tree already contains unrelated failing
tests (strict session revalidation in `test_security*`, invalid PDF fixtures in
`test_bootstrap`/`test_iso_workflow`, and helper bugs in
`test_migration_and_safety`/`test_document_pipeline`). These failures are
pre-existing and unrelated to this task; no new failures were introduced.

## 11. Live provider verification

Not performed. No Ollama/OpenAI server was contacted and no credentials were
used. FakeLLM/scripted clients are used only for deterministic wiring tests and
are not evidence of real model quality.

## 12. Limitations

* Single-document analysis only; no organisation-level compliance verdict.
* `DocumentChunk` has no page/section fields, so `page_number`/`section` on the
  chunk reference are `None`. Original source coordinates are instead resolved by
  TASK 6.2.4 (`TextSegment` provenance + `EvidenceSourceLocation`), which the
  Findings Review UI uses for evidence navigation.
* Automatic persistence from the workflow node is not wired (see §9).
* Live provider quality/robustness is unverified.

## 13. Next tasks (TASK 6.2.2–6.2.5)

* Persist the full `SemanticAnalysisResult` at the service layer and expose it in
  Automation Center history.
* Findings/evidence review UI (6.2.2–6.2.5).
* Add page/section coordinates to chunks (Phase 2 schema) and populate source refs.
* Live Ollama/OpenAI verification with configured environment.
* Map `SemanticFinding` categories to `ContentFinding`/evidence taxonomy.