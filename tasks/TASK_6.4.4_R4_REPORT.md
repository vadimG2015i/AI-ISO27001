# TASK 6.4.4-R4 Report — Finding Offset Contract Clarification

Status: Complete. Two small corrections to clarify the finding offset contract and strengthen the NodeOutputReference data-flow test. No architecture changes.

---

## 1. Summary of Changes

### 1.1 `src/iso_assistant/automation/tasks/iso27001/document_analysis.py`

**File:** `src/iso_assistant/automation/tasks/iso27001/document_analysis.py`

Changed the field descriptions of `source_start_offset` and `source_end_offset` on `DocumentFinding` to explicitly state they are **absolute offsets relative to the original source document**, not local offsets within the chunk.

**Before:**
```python
    source_start_offset: int = Field(
        ..., ge=0, description="Inclusive start offset within source chunk"
    )
    source_end_offset: int = Field(
        ..., ge=0, description="Exclusive end offset within source chunk"
    )
```

**After:**
```python
    source_start_offset: int = Field(
        ..., ge=0, description="Absolute inclusive start offset within the original source document (not local to the chunk)"
    )
    source_end_offset: int = Field(
        ..., ge=0, description="Absolute exclusive end offset within the original source document (not local to the chunk)"
    )
```

Logic of `_validate_findings_against_input()` was **not changed** — it already treats these as absolute offsets and maps them to local chunk coordinates via `local_start = finding.source_start_offset - chunk.start_offset`.

### 1.2 `tests/integration/automation/tasks/test_document_analysis_workflow.py`

**File:** `tests/integration/automation/tasks/test_document_analysis_workflow.py`

Strengthened `test_prepare_chunk_analyze_workflow_chunk_batch_via_node_output_reference`:

- `_StubAnalyzer` now stores every chunk list it receives in a `ClassVar[list[list[DocumentChunk]]] received_chunks` attribute.
- The test clears the store before running, then after workflow execution retrieves the chunks the analyzer received.
- Verifies the analyzer received the **same `DocumentChunk` objects** (identity `received is expected`), not just equivalent values — proving real `NodeOutputReference` data flow without copying or `LiteralInput`.
- Verifies count, order, `chunk_index`, `text`, `start_offset`, `end_offset` match `chunk_output.chunk_batch.chunks`.
- `NodeOutputReference` was **not** replaced with `LiteralInput`.

---

## 2. What Was NOT Changed (Constraints Honored)

| Constraint | Status |
|------------|--------|
| Core Engine files unchanged | Confirmed — `contracts.py`, `task_registry.py`, `workflow/models.py`, `compiler.py`, `sequential_executor.py`, `state.py`, `input_resolver.py` untouched |
| `validation.py` unchanged | Confirmed — pre-R1 state, no modifications |
| Chunking algorithm unchanged | Confirmed — `_chunk_text` and boundary logic untouched |
| No new dependencies | Confirmed — only `typing.ClassVar` added to test imports (stdlib) |
| No LLM, database, persistence | Confirmed |
| No Git operations | Confirmed |
| `_validate_findings_against_input()` logic unchanged | Confirmed |

---

## 3. Verification Results

### Tests

| Suite | Tests | Result |
|-------|-------|--------|
| Unit — `test_document_analysis_handler.py` | 68 | All passed |
| Integration — `test_document_analysis_workflow.py` | 7 | All passed |
| Combined (both changed files) | 75 | All passed |

Command:
```
.venv\Scripts\python.exe -m pytest tests/unit/automation/tasks/test_document_analysis_handler.py tests/integration/automation/tasks/test_document_analysis_workflow.py -q
```
Result: 75 passed in 0.70s.

Per-file breakdown:
```
.venv\Scripts\python.exe -m pytest tests/unit/automation/tasks/test_document_analysis_handler.py -q
Result: 68 passed in 0.68s

.venv\Scripts\python.exe -m pytest tests/integration/automation/tasks/test_document_analysis_workflow.py -q
Result: 7 passed in 0.80s
```

68 + 7 = 75. The earlier report erroneously listed "62" for unit tests; the actual unit test count is 68.

Key assertion verified: `assert received is expected` inside a `zip(received_chunks, chunk_output.chunk_batch.chunks)` loop. This checks **per-object identity** (`is`) for each individual `DocumentChunk`, not just list equality. Every `DocumentChunk` object received by the analyzer is the **same object instance** as the corresponding object in `chunk_output.chunk_batch.chunks`, proving zero-copy real data flow through `NodeOutputReference` — no serialization, no copying, no `LiteralInput` substitution.

### Ruff

**All checks passed.**

Command:
```
.venv\Scripts\python.exe -m ruff check src/iso_assistant/automation/tasks/iso27001/document_analysis.py tests/integration/automation/tasks/test_document_analysis_workflow.py
```
Result: No issues found.

Fix applied: `received_chunks` class attribute annotated with `ClassVar` to resolve `RUF012` (mutable default value for class attribute).

### Mypy

**0 errors in `document_analysis.py`.**

Pre-existing errors (unrelated to TASK 6.4.4-R4):
- `src/iso_assistant/automation/contracts.py` (6 × `no-redef`)
- `src/iso_assistant/extractors/xlsx_extractor.py` (1 × `import-untyped`)
- `src/iso_assistant/extractors/pdf_extractor.py` (1 × `assignment`)

Total: 8 pre-existing errors. Zero new errors introduced.

Command:
```
.venv\Scripts\python.exe -m mypy src/iso_assistant/automation/tasks/iso27001/document_analysis.py
```

---

## 4. Changed Files — Summary

| File | Change |
|------|--------|
| `src/iso_assistant/automation/tasks/iso27001/document_analysis.py` | Clarified `source_start_offset` / `source_end_offset` descriptions as absolute document offsets |
| `tests/integration/automation/tasks/test_document_analysis_workflow.py` | `_StubAnalyzer` stores received chunks; strengthened test verifies object identity + field equality via `NodeOutputReference` |

---

## 5. Key Finding Verified

The `assert received is expected` assertion passed, confirming that `DocumentChunk` objects flow by reference from the chunking node's `DocumentChunkBatch` through `NodeOutputReference` to the analysis node's `chunk_batch` field — no serialization, no copying, no `LiteralInput` substitution. This validates the TASK 6.4.4-R3 design decision to use a shared `DocumentChunkBatch` Pydantic class for type-identity compatibility with the Core Engine's `_types_compatible()` check.

---

*End of report.*
