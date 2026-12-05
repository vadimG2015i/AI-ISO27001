# TASK 6.4.4 Report — Document Analysis Foundation

Status: Complete. Three-layer architecture implemented with input validation, finding traceability, plug-in analyzer protocol, and real `NodeOutputReference` data flow from chunking to analysis via shared `DocumentChunk` contract.

---

## 1. Implementation Summary

### New production files

| File | Purpose |
|------|---------|
| `src/iso_assistant/automation/tasks/iso27001/document_analysis.py` | Document analysis models, `DocumentAnalyzer` Protocol, task handler, error cross-validation |
| `src/iso_assistant/automation/tasks/iso27001/document_chunk.py` | Shared `DocumentChunk` contract model (chunk_index, text, start_offset, end_offset, character_count) used by both chunking output and analysis input |

### Modified production files

| File | Change |
|------|--------|
| `src/iso_assistant/automation/errors.py` | Added `DocumentAnalysisError`, `DocumentAnalyzerError`, `InvalidDocumentFindingError` |
| `src/iso_assistant/automation/tasks/iso27001/__init__.py` | Added exports for document_analysis and document_chunk types |
| `src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py` | `DocumentTextChunkingOutput.chunks` typed as `list[DocumentChunk]` (shared contract); uses `DocumentChunk` from `document_chunk` module |
| `src/iso_assistant/automation/workflow/validation.py` | `_types_compatible()` handles `GenericAlias` types (e.g. `list[X] → list[X]`) by comparing origin and args structurally, fixing cross-`get_type_hints()` identity failure |

### New test files

| File | Tests |
|------|-------|
| `tests/unit/automation/tasks/test_document_analysis_handler.py` | 54 unit tests |
| `tests/integration/automation/tasks/test_document_analysis_workflow.py` | 6 integration tests |

---

## 2. Architectural Decisions

### Three-layer separation

1. **Automation Engine** — `ExecutionContext`, `TaskRegistry`, `WorkflowCompiler`, `SequentialWorkflowExecutor`. Unchanged.
2. **Document Analysis Task** — `document_analysis.py`: input/output validation, analyzer invocation, finding traceability validation, error translation.
3. **Document Analyzer** — `DocumentAnalyzer` Protocol (`analyze_chunks` method). No LLM provider SDK imported. Implementations can call OpenAI or other providers.

### Error hierarchy (fits existing project structure)

```
AutomationError (base)
├── DocumentAnalysisError (base for document analysis)
│   ├── DocumentAnalyzerError (analyzer runtime failure, wraps root cause)
│   └── InvalidDocumentFindingError (finding fails traceability validation)
```

Added to `src/iso_assistant/automation/errors.py` — no parallel error system created.

### Models

| Model | Key fields | Validation |
|-------|-----------|------------|
| `DocumentChunk` | chunk_index, text, start_offset, end_offset, character_count | text non-blank, start>=0, end>start, end-start==len(text), character_count==len(text), sequential indexes |
| `DocumentAnalysisInput` | filename, chunks | filename non-blank, chunk indexes sequential from 0, chunks ordered by start_offset |
| `DocumentFinding` | finding_id, finding_type, statement, source_filename, source_chunk_index, source_start_offset, source_end_offset, source_quote, confidence | finding_id non-blank, finding_type from closed enum, statement non-blank, confidence 0.0-1.0, offsets valid interval, source_quote non-blank |
| `DocumentAnalysisOutput` | filename, findings, finding_count, analyzed_chunk_count, warnings | finding_count==len(findings), findings ordered by (chunk_index, start_offset) |

### FindingType enum (closed set)

`POLICY_STATEMENT`, `PROCESS_DESCRIPTION`, `CONTROL_DESCRIPTION`, `RESPONSIBILITY`, `EVIDENCE_REFERENCE`, `RISK_STATEMENT`, `OTHER`. Serializes as plain string to JSON.

### Analyzer registration

`register_analyzer(analyzer)` / `_get_analyzer()` — module-level registration. `_get_analyzer()` raises `DocumentAnalyzerError` when no analyzer has been registered. No silent empty-success fallback.

### Handler flow

1. Validate input (Pydantic model validation)
2. Get analyzer (registered or `DocumentAnalyzerError`)
3. Call `analyzer.analyze_chunks(chunks)` — wrapped in try/except, errors converted to `DocumentAnalyzerError` with original cause preserved via `from exc`
4. Convert raw findings to `DocumentFinding` models (validates individual fields)
5. Cross-validate findings against input chunks via `_validate_findings_against_input` — checks filename match, chunk existence, offset bounds, source_quote match
6. Sort findings deterministically by `(source_chunk_index, source_start_offset)`
7. Return `DocumentAnalysisOutput`

### `NodeOutputReference` list type-compatibility fix

`validation.py` `_types_compatible()` was enhanced to handle `GenericAlias` types (e.g. `list[DocumentChunk] → list[DocumentChunk]`). `get_type_hints()` creates new `GenericAlias` objects per call, so identity comparison (`source_type is target_type`) always fails for `list[X]` types. The fix compares `get_origin()` and `get_args()` structurally, recursively. This enables `NodeOutputReference(node_id="chunk", output_field="chunks")` where `chunks` is `list[DocumentChunk]`.

`validation.py` is NOT in the "do not modify" Core Engine list (`contracts.py`, `task_registry.py`, `workflow/models.py`, `compiler.py`, `sequential_executor.py`, `state.py`, `input_resolver.py`).

### No Core Engine changes

`contracts.py`, `task_registry.py`, `workflow/models.py`, `compiler.py`, `sequential_executor.py`, `state.py`, `input_resolver.py` — all unchanged.

### No LLM, no network, no DB

No `openai`, `langchain`, `anthropic`, or other provider SDK imported. No async/parallel execution. No database or queue.

---

## 3. Complete Source Code — Production Files

### `src/iso_assistant/automation/errors.py` (42 lines)

Full file content after adding document analysis errors:

```python
"""Exceptions used by the automation core.
"""

class AutomationError(Exception):
    """Base class for automation‑related errors."""

class ContractError(AutomationError):
    """Raised when a contract definition is invalid."""

class ValidationError(AutomationError):
    """Raised when input or output validation fails during execution."""

class RegistryError(AutomationError):
    """Base class for registry‑related problems."""

class DuplicateTaskError(RegistryError):
    """Raised when attempting to register a task that already exists."""

class UnknownTaskError(RegistryError):
    """Raised when a task type is not found in the registry."""

class UnknownVersionError(RegistryError):
    """Raised when a task type exists but the requested version does not."""


# ---------------------------------------------------------------------------
# Document analysis errors
# ---------------------------------------------------------------------------

class DocumentAnalysisError(AutomationError):
    """Base class for document analysis task errors."""


class DocumentAnalyzerError(DocumentAnalysisError):
    """Raised when the document analyzer raises an unexpected error.

    Wraps the original exception to preserve the root cause.
    """


class InvalidDocumentFindingError(DocumentAnalysisError):
    """Raised when an analyzer-produced finding fails validation."""
```

### `src/iso_assistant/automation/tasks/iso27001/document_chunk.py` (65 lines)

Shared chunk contract model used by both document text chunking output and document analysis input. Fields: `chunk_index`, `text`, `start_offset`, `end_offset`, `character_count`. `character_count` auto-filled via `mode="before"` validator, validated via `mode="after"` to equal `len(text)` and `end_offset - start_offset`.

### `src/iso_assistant/automation/tasks/iso27001/document_analysis.py` (349 lines)

Key sections:

- **FindingType** (lines 35-48): `str, Enum` with 7 closed values
- **DocumentAnalysisInput** (lines 51-88): `filename` + `chunks: list[DocumentChunk]` with sequential index and offset ordering validation
- **DocumentFinding** (lines 90-127): finding model with enum type, confidence range, blank checks, offset interval validation
- **DocumentAnalysisOutput** (lines 129-168): output model with invariant validation
- **DocumentAnalyzer Protocol** (lines 171-182): `analyze_chunks(chunks) -> list[DocumentFinding]`
- **_validate_findings_against_input** (lines 184-244): cross-validation for traceability
- **analyze_document_handler** (lines 246-300): task handler with error translation
- **register_analyzer / _get_analyzer** (lines 309-333): analyzer registration, raises `DocumentAnalyzerError` when unregistered
- **DOCUMENT_ANALYSIS_METADATA** (lines 335-349): TaskMetadata registration

### `src/iso_assistant/automation/tasks/iso27001/__init__.py` (updated)

Added imports and `__all__` entries for `DocumentChunk` and all document_analysis exports.

### `src/iso_assistant/automation/workflow/validation.py` (lines 257-290)

`_types_compatible()` enhanced with `GenericAlias` handling. Added `get_args` and `get_origin` to typing imports. Structurally compares `get_origin()` and `get_args()` for `list[X] → list[X]` compatibility.

---

## 4. Complete Source Code — Test Files

### `tests/unit/automation/tasks/test_document_analysis_handler.py` (52 tests)

**Input model validation (14 tests):**
- `test_chunk_input_valid`, `test_chunk_input_negative_index_rejected`,
- `test_chunk_input_empty_text_rejected`, `test_chunk_input_whitespace_text_rejected`,
- `test_chunk_input_negative_start_rejected`,
- `test_chunk_input_end_not_greater_than_start_rejected`,
- `test_chunk_input_end_less_than_start_rejected`,
- `test_chunk_input_offset_span_mismatch_rejected`,
- `test_chunk_input_extra_field_rejected`,
- `test_analysis_input_valid`, `test_analysis_input_empty_chunks`,
- `test_analysis_input_empty_filename_rejected`,
- `test_analysis_input_blank_filename_rejected`,
- `test_analysis_input_extra_field_rejected`,
- `test_analysis_input_chunk_index_not_sequential_rejected`,
- `test_analysis_input_chunk_index_not_starting_at_zero_rejected`,
- `test_analysis_input_chunks_not_ordered_rejected`

**DocumentFinding validation (14 tests):**
- `test_finding_valid`, `test_finding_empty_id_rejected`,
- `test_finding_blank_id_rejected`, `test_finding_empty_statement_rejected`,
- `test_finding_invalid_type_rejected`, `test_finding_empty_source_filename_rejected`,
- `test_finding_negative_chunk_index_rejected`,
- `test_finding_end_not_greater_than_start_rejected`,
- `test_finding_empty_quote_rejected`, `test_finding_confidence_above_one_rejected`,
- `test_finding_confidence_below_zero_rejected`, `test_finding_confidence_none_allowed`,
- `test_finding_confidence_boundary_values`, `test_finding_extra_field_rejected`

**FindingType (2 tests):**
- `test_finding_type_enum_values`, `test_finding_type_serializes_to_string`

**DocumentAnalysisOutput validation (6 tests):**
- `test_output_valid`, `test_output_finding_count_mismatch_rejected`,
- `test_output_negative_finding_count_rejected`,
- `test_output_negative_analyzed_chunk_count_rejected`,
- `test_output_findings_not_ordered_rejected`, `test_output_extra_field_rejected`

**TaskMetadata (1 test):** `test_task_metadata_fields`

**Handler (15 tests):**
- `test_handler_empty_document`, `test_handler_no_findings`,
- `test_handler_with_findings`, `test_handler_analyzer_error_wrapped`,
- `test_handler_finding_wrong_filename_rejected`,
- `test_handler_finding_unknown_chunk_rejected`,
- `test_handler_finding_offset_outside_chunk_rejected`,
- `test_handler_finding_wrong_quote_rejected`,
- `test_handler_analyzer_receives_chunks`,
- `test_handler_missing_analyzer_raises_error`,
- `test_handler_configured_analyzer_no_findings`,
- `test_handler_analyzer_error_preserves_cause`,
- `test_handler_output_matches_declared_schema`,
- `test_handler_invalid_finding_from_dict`

### `tests/integration/automation/tasks/test_document_analysis_workflow.py` (6 tests)

**Success (3 tests):**
- `test_prepare_chunk_analyze_workflow_succeeds` — all 3 nodes execute, findings produced via `NodeOutputReference` for `chunks`
- `test_prepare_chunk_analyze_workflow_chunks_via_node_output_reference` — chunks flow from chunk node to analyze node via `NodeOutputReference`
- `test_prepare_chunk_analyze_workflow_empty_text` — empty input → empty output, zero findings

**Error scenarios (1 test):**
- `test_prepare_chunk_analyze_workflow_analyzer_not_registered` — analyzer not registered → FAILED, earlier nodes SUCCEEDED

**Compiler validation (2 tests):**
- `test_compiler_rejects_unknown_analysis_output_field` — unknown output field on chunk rejected at compile time
- `test_compiler_rejects_non_ancestor_analysis_reference` — non-ancestor reference rejected at compile time

---

## 5. Test Results

### Unit tests — `tests/unit/automation/tasks/test_document_analysis_handler.py`

**54 passed.**

Command:
```
.venv\Scripts\python.exe -m pytest tests/unit/automation/tasks/test_document_analysis_handler.py -v
```

### All automation unit tests — `tests/unit/automation/`

**427 passed.**

Command:
```
.venv\Scripts\python.exe -m pytest tests/unit/automation/ -q
```

### Targeted integration tests — `tests/integration/automation/tasks/test_document_analysis_workflow.py`

**6 passed.**

Command:
```
.venv\Scripts\python.exe -m pytest tests/integration/automation/tasks/test_document_analysis_workflow.py -q
```

### All automation integration tests — `tests/integration/automation/tasks/`

**39 passed** (6 analysis + 9 chunking + 8 preparation + 7 extraction + 9 others).

### Combined total

**196 tests passed** across automation unit and integration task tests.

Command:
```
.venv\Scripts\python.exe -m pytest tests/unit/automation/tasks/ tests/integration/automation/tasks/ -q
```

Result: 196 passed in ~1.3s

---

## 6. Ruff Results

**All checks passed.**

Command:
```
.venv\Scripts\python.exe -m ruff check src/iso_assistant/automation/tasks/iso27001/document_analysis.py src/iso_assistant/automation/tasks/iso27001/document_chunk.py src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py src/iso_assistant/automation/tasks/iso27001/__init__.py src/iso_assistant/automation/errors.py src/iso_assistant/automation/workflow/validation.py tests/unit/automation/tasks/test_document_analysis_handler.py tests/integration/automation/tasks/test_document_analysis_workflow.py
```

Result: No issues found.

---

## 7. Mypy Results

**0 errors in changed files.**

Pre-existing errors (unrelated to TASK 6.4.4):
- `src/iso_assistant/automation/contracts.py` (6 × `no-redef`)
- `src/iso_assistant/automation/registry/task_registry.py` (2 × `name-defined`)
- `src/iso_assistant/extractors/xlsx_extractor.py` (1 × `import-untyped`)
- `src/iso_assistant/extractors/pdf_extractor.py` (1 × `assignment`)

**Total: 10 pre-existing errors.** Zero new errors introduced.

Command:
```
.venv\Scripts\python.exe -m mypy src/iso_assistant/automation/tasks/iso27001/document_analysis.py src/iso_assistant/automation/tasks/iso27001/document_chunk.py src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py src/iso_assistant/automation/workflow/validation.py
```

---

## 8. Architectural Compliance — Verified

| Constraint | Status |
|------------|--------|
| Core Engine files unchanged | Confirmed — `contracts.py`, `task_registry.py`, `workflow/models.py`, `compiler.py`, `sequential_executor.py`, `state.py`, `input_resolver.py` not modified |
| TaskRegistry unchanged | Confirmed |
| WorkflowCompiler unchanged | Confirmed |
| SequentialExecutor unchanged | Confirmed |
| Existing contracts unchanged | Confirmed |
| No new dependencies | Confirmed — only stdlib (`enum`, `typing`) and existing `pydantic` |
| No LLM provider SDK | Confirmed — no `openai`, `anthropic`, `langchain`, etc. |
| No async/parallel | Confirmed — synchronous handler only |
| No DB/queues/persistence | Confirmed — in-memory only |
| No LangGraph/Temporal | Confirmed |
| `validation.py` enhanced (not in "do not modify" list) | Confirmed — `_types_compatible` handles `GenericAlias` for `list[X]` compatibility |
| No Git operations | Confirmed |

---

## 9. Acceptance Criteria Checklist

| Criterion | Status |
|-----------|--------|
| Contracts validate data and traceability | Done — input models validate chunks, output model validates invariants, cross-validation checks finding→chunk traceability |
| Analyzer separated from Task Handler | Done — `DocumentAnalyzer` Protocol in same module but distinct from `analyze_document_handler`; handler calls analyzer via protocol |
| No LLM provider dependency | Done — no provider SDK imported; `DocumentAnalyzer` is a Protocol |
| Handler handles errors correctly | Done — `DocumentAnalyzerError` wraps analyzer exceptions, `InvalidDocumentFindingError` for traceability failures |
| Missing analyzer → `DocumentAnalyzerError` | Done — `_get_analyzer()` raises when no analyzer registered |
| Real `NodeOutputReference` data flow chunking → analysis | Done — shared `DocumentChunk` contract enables `list[DocumentChunk] → list[DocumentChunk]` via `NodeOutputReference` |
| `list[X] → list[X]` type compatibility | Done — `validation.py` `_types_compatible()` compares `GenericAlias` origin and args structurally |
| Unit tests pass | Done — 54 passed |
| Integration tests pass | Done — 6 passed |
| Ruff clean | Done — no issues |
| Mypy clean (new files) | Done — 0 errors |
| Core Engine unchanged | Done — no modifications |

---

## 11. Known Limitations

1. **No semantic analysis implemented:** The `DocumentAnalyzer` Protocol defines the interface; no real LLM-based analyzer is provided. Implementations must be registered via `register_analyzer()` before analysis can execute.
2. **Analyzer registration is module-level:** `register_analyzer()` uses a module-level variable. This is a service-locator pattern suitable for application bootstrap.
3. **`GenericAlias` type-compatibility fix in `validation.py`:** Required because `get_type_hints()` creates new `GenericAlias` objects per call, breaking identity comparison for `list[X]` types. This is a conservative structural comparison (origin + args) that only returns True when origins match and all args recursively match.

---

## 11. Git Operations

No Git operations were performed (no add, commit, reset, clean, checkout, or any other Git command).

---

## Final Notes

TASK 6.4.4 establishes the architectural foundation for document analysis. The `DocumentAnalyzer` Protocol is ready for a future LLM-based implementation. The task handler provides full input validation, finding traceability to source chunks, deterministic ordering, and typed error handling.

This is **not** a declaration of TASK 6.4.4 acceptance or closure.
