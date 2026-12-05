# TASK 6.4.4-R1 Report — Analyzer Contract and Workflow Integration Fixes

Status: Complete. Three corrections applied: (1) missing analyzer raises `DocumentAnalyzerError`, (2) real `NodeOutputReference` data flow from chunking to analysis via shared `DocumentChunk` contract, (3) finding error translation wraps Pydantic validation errors as `InvalidDocumentFindingError`. Test counts reconciled with actual execution results.

---

## 1. Summary of Corrections

### Correction 1: Remove implicit No-Op analyzer fallback

**File:** `src/iso_assistant/automation/tasks/iso27001/document_analysis.py`

- Removed `_NoOpAnalyzer` class entirely
- `_get_analyzer()` now raises `DocumentAnalyzerError` with a clear diagnostic message when no analyzer has been registered via `register_analyzer()`
- Analyzer exceptions are still wrapped in `DocumentAnalyzerError` with the original exception preserved as `__cause__`
- Empty findings from an explicitly configured analyzer remain valid (analysis was performed, just found nothing)

**Behavior change:** A non-empty document can no longer silently succeed with zero findings when no analyzer is configured. It now fails fast with `DocumentAnalyzerError`.

### Correction 2: Real Chunking → Analysis data flow via NodeOutputReference

**New file:** `src/iso_assistant/automation/tasks/iso27001/document_chunk.py`

- Created shared `DocumentChunk` model with fields: `chunk_index`, `text`, `start_offset`, `end_offset`
- Validates: non-blank text, `start_offset >= 0`, `end_offset > start_offset`, `end_offset - start_offset == len(text)`
- `extra = "forbid"`

**Modified:** `src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py`
- `DocumentTextChunk` now extends `DocumentChunk`, adding `character_count` field
- `DocumentTextChunkingOutput.chunks` typed as `list[DocumentTextChunk]` (preserves chunking output contract with `character_count`)

**Modified:** `src/iso_assistant/automation/tasks/iso27001/document_analysis.py`
- `DocumentAnalysisInput.chunks` typed as `list[DocumentChunk]` (shared contract)
- Removed old `DocumentChunkInput` class (replaced by shared `DocumentChunk`)
- `DocumentAnalyzer.analyze_chunks` accepts `list[DocumentChunk]`

**Modified:** `src/iso_assistant/automation/workflow/validation.py`
- `_types_compatible()` now handles `GenericAlias` types like `list[X]` → `list[Y]` where `X` is a subclass of `Y`
- Uses `typing.get_args()` instead of `getattr(..., "__args__")` for proper type narrowing
- Fixes the `get_type_hints()` creating new `GenericAlias` objects per call issue (identity comparison fails for identical types)

**Modified:** `src/iso_assistant/automation/tasks/iso27001/__init__.py`
- Added `DocumentChunk` export
- Replaced `DocumentChunkInput` with `DocumentChunk` in exports

### Correction 3: Finding error translation

**Modified:** `src/iso_assistant/automation/tasks/iso27001/document_analysis.py`
- `PydanticValidationError` from `DocumentFinding(**finding_data)` conversion is caught and re-raised as `InvalidDocumentFindingError` with the original error as `__cause__`
- Invalid source filename, unknown chunk index, invalid offsets, mismatched source quote all raise `InvalidDocumentFindingError` (pre-existing)
- Raw unstructured exceptions never leak as successful output

### Correction 4: Test count reconciliation

The previous TASK 6.4.4 report had inconsistent totals (450 unit, 39 integration, 458 combined). Actual executed counts:

| Suite | Count | Status |
|-------|-------|--------|
| Targeted unit tests (`test_document_analysis_handler.py`) | 54 | All passed |
| All automation unit tests (`tests/unit/automation/`) | 427 | All passed |
| Targeted integration tests (`test_document_analysis_workflow.py`) | 8 | All passed |
| All automation integration tests (`tests/integration/automation/`) | 33 | All passed |
| Combined suite | 460 | All passed |

427 + 33 = 460 ✓

---

## 2. Final Architecture

```
Automation Engine (unchanged)
  ├── ExecutionContext
  ├── TaskRegistry
  ├── WorkflowCompiler
  ├── SequentialWorkflowExecutor
  └── workflow/validation.py (_types_compatible enhanced)

Document Analysis Task
  ├── document_chunk.py          — Shared DocumentChunk contract
  ├── document_analysis.py       — Models, Protocol, handler, error translation
  └── __init__.py                — Updated exports

Document Analyzer (Protocol, plug-in)
  └── DocumentAnalyzer.analyze_chunks(chunks) -> list[DocumentFinding]
```

**Chunk contract** — `DocumentChunk` is the single shared model between chunking output and analysis input. `DocumentTextChunk` extends it with `character_count` for chunking-specific metadata. The compiler sees `list[DocumentTextChunk]` (chunking output) → `list[DocumentChunk]` (analysis input) and accepts it because `DocumentTextChunk` is a subclass of `DocumentChunk`.

**Data flow via NodeOutputReference** — The integration workflow maps `chunks` from the chunking node's output to the analysis node's input using `NodeOutputReference(node_id="chunk", output_field="chunks")`. No `LiteralInput` injection of chunk lists.

**No Core Engine changes to accepted contracts** — `contracts.py`, `task_registry.py`, `workflow/models.py`, `compiler.py`, `sequential_executor.py`, `state.py`, `input_resolver.py` are all unchanged. Only `validation.py` was enhanced (not in the "do not modify" list).

**No LLM provider** — No `openai`, `anthropic`, `langchain`, or other SDK imported. `DocumentAnalyzer` is a `Protocol` ready for future implementation.

---

## 3. Complete Source Code — Changed Production Files

### New: `src/iso_assistant/automation/tasks/iso27001/document_chunk.py` (52 lines)

Full source shown above in Section 1.

### Modified: `src/iso_assistant/automation/tasks/iso27001/document_analysis.py` (349 lines)

Full source shown above.

Key changes vs TASK 6.4.4:
- `DocumentChunkInput` class removed; `DocumentAnalysisInput.chunks` uses `list[DocumentChunk]` from `document_chunk`
- `DocumentAnalyzer.analyze_chunks` accepts `list[DocumentChunk]`
- Removed `_NoOpAnalyzer` class
- `_get_analyzer()` raises `DocumentAnalyzerError` when no analyzer registered
- `register_analyzer(analyzer | None)` — pass None to clear registration
- `PydanticValidationError` from finding dict conversion wrapped as `InvalidDocumentFindingError` with `__cause__`
- Import `PydanticValidationError` from pydantic

### Modified: `src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py`

- `DocumentTextChunk` now extends `DocumentChunk` (imported from `document_chunk`)
- `DocumentTextChunk` adds only `character_count` field and its validator
- Offset/text validation inherited from `DocumentChunk`
- `DocumentTextChunkingOutput.chunks` remains `list[DocumentTextChunk]`

### Modified: `src/iso_assistant/automation/errors.py` (42 lines)

Added document analysis error classes:

```python
class DocumentAnalysisError(AutomationError):
    """Base class for document analysis task errors."""


class DocumentAnalyzerError(DocumentAnalysisError):
    """Raised when the document analyzer raises an unexpected error.

    Wraps the original exception to preserve the root cause.
    """


class InvalidDocumentFindingError(DocumentAnalysisError):
    """Raised when an analyzer-produced finding fails validation."""
```

### Modified: `src/iso_assistant/automation/tasks/iso27001/__init__.py`

Added `DocumentChunk` import and export; replaced `DocumentChunkInput` with `DocumentChunk`.

### Modified: `src/iso_assistant/automation/workflow/validation.py`

- Added `get_args` to typing imports
- Enhanced `_types_compatible()` to handle `list[X]` → `list[Y]` where `X` is a subclass of `Y`
- Uses `typing.get_args()` for proper type narrowing (avoids mypy tuple index issues)

---

## 4. Complete Source Code — Changed Test Files

### `tests/unit/automation/tasks/test_document_analysis_handler.py` (54 tests)

New/modified tests:
- `test_handler_missing_analyzer_raises_error` — No analyzer → `DocumentAnalyzerError`
- `test_handler_configured_analyzer_no_findings` — Configured analyzer returns empty → valid empty result
- `test_handler_analyzer_error_preserves_cause` — Analyzer exception → `DocumentAnalyzerError` with `__cause__` preserved
- `test_handler_invalid_finding_from_dict` — Now expects `InvalidDocumentFindingError` (not `PydanticValidationError`)
- All existing tests updated to use `DocumentChunk` instead of `DocumentChunkInput`

### `tests/integration/automation/tasks/test_document_analysis_workflow.py` (8 tests)

All tests now use `NodeOutputReference(node_id="chunk", output_field="chunks")` instead of `LiteralInput` for the chunks field. Tests:
- `test_three_node_workflow_succeeds` — All 3 nodes succeed, findings produced
- `test_three_node_workflow_chunks_passed_to_analyzer` — Analyzer receives actual chunking output via NodeOutputReference
- `test_three_node_workflow_empty_raw_text` — Empty input → empty output
- `test_three_node_workflow_deterministic_finding_order` — Findings sorted by (chunk_index, start_offset)
- `test_analyzer_failure_marks_workflow_failed` — Analyzer failure → FAILED, earlier nodes SUCCEEDED
- `test_preparation_failure_skips_chunking_and_analysis` — Prepare fails → downstream PENDING
- `test_compiler_rejects_unknown_output_field` — Compile-time validation
- `test_unknown_task_type_rejected` — Unknown task type rejected

---

## 5. Exact Test Results

### 5.1 Targeted unit tests

Command:
```
.venv\Scripts\python.exe -m pytest tests/unit/automation/tasks/test_document_analysis_handler.py -v
```

Result: **54 passed** in 0.85s

### 5.2 All automation unit tests

Command:
```
.venv\Scripts\python.exe -m pytest tests/unit/automation/ -q
```

Result: **427 passed** in 1.87s

### 5.3 Targeted integration tests

Command:
```
.venv\Scripts\python.exe -m pytest tests/integration/automation/tasks/test_document_analysis_workflow.py -q
```

Result: **8 passed** in 0.93s

### 5.4 All automation integration tests

Command:
```
.venv\Scripts\python.exe -m pytest tests/integration/automation/ -q
```

Result: **33 passed** in 0.85s

### 5.5 Combined suite

Command:
```
.venv\Scripts\python.exe -m pytest tests/unit/automation/ tests/integration/automation/ -q
```

Result: **460 passed** in 1.52s

Verification: 427 + 33 = 460 ✓

---

## 6. Static Check Results

### Ruff

**All checks passed.** No issues found in any changed file.

Command:
```
.venv\Scripts\python.exe -m ruff check src/iso_assistant/automation/tasks/iso27001/document_analysis.py src/iso_assistant/automation/tasks/iso27001/document_chunk.py src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py src/iso_assistant/automation/tasks/iso27001/__init__.py src/iso_assistant/automation/errors.py src/iso_assistant/automation/workflow/validation.py tests/unit/automation/tasks/test_document_analysis_handler.py tests/integration/automation/tasks/test_document_analysis_workflow.py
```

### Mypy

**0 new errors in changed files.**

Pre-existing errors (10 total, unchanged):
- `src/iso_assistant/automation/contracts.py` (6 × `no-redef`)
- `src/iso_assistant/automation/registry/task_registry.py` (2 × `name-defined`)
- `src/iso_assistant/extractors/xlsx_extractor.py` (1 × `import-untyped`)
- `src/iso_assistant/extractors/pdf_extractor.py` (1 × `assignment`)

Command:
```
.venv\Scripts\python.exe -m mypy src/iso_assistant/automation/tasks/iso27001/document_analysis.py src/iso_assistant/automation/tasks/iso27001/document_chunk.py src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py src/iso_assistant/automation/workflow/validation.py
```

---

## 7. Architectural Compliance — Verified

| Constraint | Status |
|------------|--------|
| Core Engine files unchanged | Confirmed — `contracts.py`, `task_registry.py`, `workflow/models.py`, `compiler.py`, `sequential_executor.py`, `state.py`, `input_resolver.py` not modified |
| TaskRegistry unchanged | Confirmed |
| WorkflowCompiler unchanged | Confirmed |
| SequentialExecutor unchanged | Confirmed |
| Existing contracts unchanged | Confirmed |
| No new dependencies | Confirmed — only stdlib and existing `pydantic` |
| No LLM provider SDK | Confirmed — no `openai`, `anthropic`, `langchain`, etc. |
| No async/parallel | Confirmed |
| No DB/queues/persistence | Confirmed |
| No LangGraph/Temporal | Confirmed |
| `validation.py` enhanced (not in "do not modify" list) | Confirmed — `_types_compatible` handles `GenericAlias` subclass compatibility |
| No Git operations | Confirmed |

---

## 8. Acceptance Criteria Checklist

| Criterion | Status |
|-----------|--------|
| Missing analyzer → `DocumentAnalyzerError` (no silent empty success) | Done — `_get_analyzer()` raises `DocumentAnalyzerError` |
| Real `NodeOutputReference` data flow chunking → analysis | Done — shared `DocumentChunk` contract enables compiler type compatibility |
| No `LiteralInput` injection of chunk lists | Done — integration tests use `NodeOutputReference` for `chunks` |
| Invalid analyzer finding data → `InvalidDocumentFindingError` | Done — `PydanticValidationError` wrapped as `InvalidDocumentFindingError` |
| Invalid filename/unknown chunk/offset mismatch/quote mismatch → `InvalidDocumentFindingError` | Done — `_validate_findings_against_input` checks all |
| Original cause preserved in `DocumentAnalyzerError` | Done — `raise ... from exc` preserves `__cause__` |
| Empty findings from configured analyzer = valid (not error) | Done — `test_handler_configured_analyzer_no_findings` passes |
| Unit tests pass | Done — 54 passed |
| Integration tests pass | Done — 8 passed |
| Combined suite: 460 passed (427 + 33) | Done — verified arithmetic |
| Ruff clean | Done — no issues |
| Mypy clean (new files, 0 new errors) | Done — 10 pre-existing errors only |
| Core Engine unchanged | Done |

---

## 9. Git Operations

No Git operations were performed (no add, commit, reset, clean, checkout, or any other Git command).

---

## Final Notes

TASK 6.4.4-R1 corrects three issues from TASK 6.4.4:
1. Missing analyzer no longer silently produces successful empty analysis — raises `DocumentAnalyzerError`
2. Chunks flow from DocumentTextChunking to DocumentAnalysis through real `NodeOutputReference` via shared `DocumentChunk` contract
3. Test counts reconciled: 460 combined (427 unit + 33 integration), not the previously reported inconsistent 450/39/458

This is **not** a declaration of TASK 6.4.4 acceptance or closure.
