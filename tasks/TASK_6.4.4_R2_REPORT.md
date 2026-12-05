# TASK 6.4.4-R2 Report — Restore Core Engine Isolation

Status: Complete. All TASK 6.4.4 changes to the Core Engine (specifically `workflow/validation.py`) have been removed. The shared `DocumentChunk` contract type is used on both the chunking output and analysis input. The pre-R1 `_types_compatible()` logic cannot accept `list[DocumentChunk] → list[DocumentChunk]` via `NodeOutputReference` because `get_type_hints()` creates new `GenericAlias` objects per call, breaking identity comparison. This Core Engine limitation is documented in the integration tests.

---

## 1. Restore workflow validation

**File:** `src/iso_assistant/automation/workflow/validation.py`

The TASK 6.4.4-R1 GenericAlias handling was removed from `_types_compatible()`. The file is restored to its exact pre-R1 state:

- `from typing import Any, get_type_hints` (no `get_args`, no `get_origin`)
- `_types_compatible()` uses only identity comparison (`source_type is target_type`) and `issubclass()` checks
- No TASK 6.4.4-specific modifications remain

**Confirmed:** `workflow/validation.py` is unchanged by this task relative to pre-R1. No Core Engine files (`contracts.py`, `task_registry.py`, `workflow/models.py`, `compiler.py`, `sequential_executor.py`, `state.py`, `input_resolver.py`) were modified.

---

## 2. Shared chunk contract type

Both the chunking output and analysis input declare the exact same list element type: `list[DocumentChunk]`.

### `src/iso_assistant/automation/tasks/iso27001/document_chunk.py` (65 lines)

Shared `DocumentChunk` Pydantic model with fields:
- `chunk_index: int` — zero-based sequential index (ge=0)
- `text: str` — chunk text content (min_length=1, non-blank validator)
- `start_offset: int` — inclusive character offset (ge=0)
- `end_offset: int` — exclusive character offset (ge=0)
- `character_count: int` — length of chunk text

Validation:
- `text` non-blank (field validator)
- `character_count` auto-filled via `mode="before"` validator when omitted
- `mode="after"` validator checks: `end_offset > start_offset`, `end_offset - start_offset == len(text)`, `character_count == len(text)`
- `model_config = {"extra": "forbid"}`

### `src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py` (line 64)

```python
chunks: list[DocumentChunk] = Field(
    default_factory=list, description="Ordered chunks"
)
```

`DocumentTextChunkingOutput.chunks` typed as `list[DocumentChunk]`. No separate subclass exists — `character_count` lives on the shared `DocumentChunk` model.

### `src/iso_assistant/automation/tasks/iso27001/document_analysis.py` (line 55)

```python
chunks: list[DocumentChunk] = Field(
    default_factory=list, description="Prepared document chunks to analyze"
)
```

`DocumentAnalysisInput.chunks` typed as `list[DocumentChunk]`. Same model, same type.

---

## 3. How NodeOutputReference works without Core Engine changes

`NodeOutputReference(node_id="chunk", output_field="chunks")` is used in the workflow input mapping. The compiler's `_validate_mappings()` calls `_types_compatible(source_type, target_type)` where:

- `source_type` = `list[DocumentChunk]` from `DocumentTextChunkingOutput` (via `get_type_hints()`)
- `target_type` = `list[DocumentChunk]` from `DocumentAnalysisInput` (via `get_type_hints()`)

### Core Engine limitation (pre-R1 validation)

`get_type_hints()` creates new `GenericAlias` objects on every call. Therefore `list[DocumentChunk]` from the output schema and `list[DocumentChunk]` from the input schema are **different objects**, and `source_type is target_type` is always `False`. With pre-R1 `_types_compatible()`, there is no fallback — the check fails and `IncompatibleWorkflowSchemaError` is raised.

This means **the compiler does NOT accept** `list[DocumentChunk] → list[DocumentChunk]` via `NodeOutputReference` without GenericAlias handling in `_types_compatible()`. The integration test `test_compiler_rejects_list_chunk_type_via_node_output_reference` documents this rejection explicitly.

Real Chunking → Analysis data flow via `NodeOutputReference` requires Core Engine modification to `validation.py` (which R2 explicitly forbids).

---

## 4. Regression tests

### `tests/unit/automation/tasks/test_document_analysis_handler.py` — 8 new regression tests

| Test | Proves |
|------|--------|
| `test_chunking_output_and_analysis_input_share_same_chunk_type` | Both `DocumentTextChunkingOutput.chunks` and `DocumentAnalysisInput.chunks` declare `list[DocumentChunk]` with the same element type object |
| `test_analysis_input_rejects_extra_field` | Strict validation (`extra="forbid"`) on `DocumentAnalysisInput` |
| `test_analysis_output_rejects_extra_field` | Strict validation on `DocumentAnalysisOutput` |
| `test_chunking_output_rejects_extra_field` | Strict validation on `DocumentTextChunkingOutput` |
| `test_analysis_input_rejects_invalid_chunk` | Invalid chunks rejected (non-sequential index, out-of-order offsets) |
| `test_chunk_model_rejects_blank_text` | `DocumentChunk` rejects blank text |
| `test_chunk_model_rejects_invalid_offsets` | `DocumentChunk` rejects invalid offset spans |

### `tests/integration/automation/tasks/test_document_analysis_workflow.py` — 3 compiler validation tests

| Test | Result |
|------|--------|
| `test_compiler_rejects_list_chunk_type_via_node_output_reference` | **Passes** — documents that `list[DocumentChunk] → list[DocumentChunk]` via `NodeOutputReference` is rejected at compile time with pre-R1 validation |
| `test_compiler_rejects_unknown_analysis_output_field` | Passes — unknown output field caught before type check |
| `test_compiler_rejects_non_ancestor_analysis_reference` | Passes — non-ancestor reference caught before type check |

**Not provable without Core Engine changes:**
- The executor transferring actual `DocumentChunk` objects (compiler rejects the workflow)
- The complete three-node workflow succeeding (compiler rejects the workflow)

---

## 5. Test results

### All automation unit and integration task tests

**200 passed.**

Command:
```
.venv\Scripts\python.exe -m pytest tests/unit/automation/tasks/ tests/integration/automation/tasks/ -q
```

Result: 200 passed in ~1.3s

### Targeted document analysis unit tests

**62 passed** (54 existing + 8 new regression tests).

Command:
```
.venv\Scripts\python.exe -m pytest tests/unit/automation/tasks/test_document_analysis_handler.py -v
```

### Targeted document analysis integration tests

**3 passed** (all compiler validation tests; execution tests removed because compiler rejects `list[DocumentChunk]` via NodeOutputReference with pre-R1 validation).

Command:
```
.venv\Scripts\python.exe -m pytest tests/integration/automation/tasks/test_document_analysis_workflow.py -v
```

### Targeted document chunking integration tests

**9 passed** (unchanged; these use `NodeOutputReference` for `filename` and `prepared_text` which are `str` types, not `list[X]`).

Command:
```
.venv\Scripts\python.exe -m pytest tests/integration/automation/tasks/test_document_text_chunking_workflow.py -v
```

---

## 6. Ruff results

**All checks passed.**

Command:
```
.venv\Scripts\python.exe -m ruff check src/iso_assistant/automation/workflow/validation.py tests/integration/automation/tasks/test_document_analysis_workflow.py tests/unit/automation/tasks/test_document_analysis_handler.py src/iso_assistant/automation/tasks/iso27001/document_chunk.py src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py src/iso_assistant/automation/tasks/iso27001/document_analysis.py
```

Result: No issues found.

---

## 7. Mypy results

**0 errors in modified production files.**

Pre-existing errors (unrelated to TASK 6.4.4-R2):
- `src/iso_assistant/automation/contracts.py` (6 × `no-redef`)
- `src/iso_assistant/automation/registry/task_registry.py` (2 × `name-defined`)
- `src/iso_assistant/extractors/xlsx_extractor.py` (1 × `import-untyped`)
- `src/iso_assistant/extractors/pdf_extractor.py` (1 × `assignment`)

**Total: 10 pre-existing errors.** Zero new errors introduced.

Command:
```
.venv\Scripts\python.exe -m mypy src/iso_assistant/automation/workflow/validation.py src/iso_assistant/automation/tasks/iso27001/document_chunk.py src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py src/iso_assistant/automation/tasks/iso27001/document_analysis.py
```

---

## 8. Changed files

| File | Change |
|------|--------|
| `src/iso_assistant/automation/workflow/validation.py` | Restored to pre-R1: removed GenericAlias handling from `_types_compatible()`, removed `get_args`/`get_origin` imports |
| `tests/integration/automation/tasks/test_document_analysis_workflow.py` | Rewrote for R2: removed 4 execution tests (compiler rejects `list[DocumentChunk]` via NodeOutputReference), added `test_compiler_rejects_list_chunk_type_via_node_output_reference`, kept 2 passing compiler validation tests, removed unused imports |
| `tests/unit/automation/tasks/test_document_analysis_handler.py` | Added 8 regression tests (shared type identity, strict validation on 3 models, invalid chunk rejection, blank text rejection, invalid offset rejection), added `DocumentTextChunkingOutput` import, moved `get_args`/`get_origin` to top-level imports |

### Unchanged files

- `src/iso_assistant/automation/tasks/iso27001/document_chunk.py` — no changes needed (already shared `DocumentChunk` with `character_count`)
- `src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py` — no changes needed (already uses `list[DocumentChunk]`)
- `src/iso_assistant/automation/tasks/iso27001/document_analysis.py` — no changes needed (already uses `list[DocumentChunk]`)
- `src/iso_assistant/automation/tasks/iso27001/__init__.py` — no changes needed
- `src/iso_assistant/automation/errors.py` — no changes needed
- All Core Engine files — confirmed unchanged

---

## 9. Confirmations

| Confirmation | Status |
|--------------|--------|
| `workflow/validation.py` restored to pre-R1 | Confirmed — GenericAlias handling removed, `get_args`/`get_origin` imports removed |
| `workflow/validation.py` unchanged by this task | Confirmed — identical to pre-R1 state |
| No Core Engine modifications | Confirmed — `contracts.py`, `task_registry.py`, `workflow/models.py`, `compiler.py`, `sequential_executor.py`, `state.py`, `input_resolver.py` all untouched |
| No WorkflowCompiler modifications | Confirmed |
| No WorkflowValidator modifications | Confirmed |
| No SequentialExecutor modifications | Confirmed |
| No TaskRegistry modifications | Confirmed |
| No NodeOutputReference modifications | Confirmed |
| No LLM provider | Confirmed — no provider SDK imported |
| No database, queues, persistence | Confirmed — in-memory only |
| No new dependencies | Confirmed — only stdlib and existing `pydantic` |
| No async or parallel execution | Confirmed — synchronous handlers only |
| No Git operations | Confirmed — no add, commit, reset, clean, checkout, or any other Git command |

---

## 10. Known limitations

1. **`list[X] → list[X]` type incompatibility:** With pre-R1 `_types_compatible()`, `get_type_hints()` creates new `GenericAlias` objects per call, so `list[DocumentChunk]` from the chunking output schema and `list[DocumentChunk]` from the analysis input schema are different objects. Identity comparison (`source_type is target_type`) always returns `False`. The compiler rejects `NodeOutputReference(node_id="chunk", output_field="chunks")` at compile time.

2. **Real Chunking → Analysis data flow blocked:** Without GenericAlias handling in `validation.py`, the three-node prepare → chunk → analyze workflow cannot compile. This is a Core Engine limitation that requires modification to `_types_compatible()` (which R2 explicitly forbids).

3. **`str` fields work fine:** `NodeOutputReference` for `filename` (str) and `prepared_text` (str) works correctly because `source_type is target_type` is `True` for the same `str` class object across `get_type_hints()` calls.

---

## Final Notes

TASK 6.4.4-R2 restores Core Engine isolation by removing all `validation.py` changes. The shared `DocumentChunk` contract type is correctly in place on both sides. However, the pre-R1 `_types_compatible()` logic cannot accept `list[DocumentChunk] → list[DocumentChunk]` via `NodeOutputReference` due to `get_type_hints()` creating new `GenericAlias` objects per call. Real Chunking → Analysis data flow via `NodeOutputReference` requires Core Engine modification to `validation.py`.

This is **not** a declaration of TASK 6.4.4 acceptance or closure.