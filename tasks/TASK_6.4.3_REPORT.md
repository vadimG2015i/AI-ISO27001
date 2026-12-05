# TASK 6.4.3 Report — Document Text Chunking

Status: Complete. Deterministic document text chunking task implemented and verified.

---

## 1. Summary of Changes

Implemented the `iso27001.document_text_chunking` task — a deterministic, character-based text chunking handler that receives normalized text from `iso27001.document_text_preparation` and splits it into ordered chunks with source-position tracking.

**New production files:**
- `src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py` — handler, input/output models, chunk model, task metadata

**Modified production files:**
- `src/iso_assistant/automation/tasks/iso27001/__init__.py` — added exports for new types

**New test files:**
- `tests/unit/automation/tasks/test_document_text_chunking_handler.py` — 41 unit tests
- `tests/integration/automation/tasks/test_document_text_chunking_workflow.py` — 9 integration tests

No core engine files were modified (`contracts.py`, `task_registry.py`, `workflow/models.py`, `compiler.py`, `sequential_executor.py`, `state.py`, `input_resolver.py` remain unchanged).

---

## 2. Full Source Code — New Production Files

### `src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py` (276 lines)

```python
"""Document text chunking task handler.

Deterministically splits normalized text into ordered character-based chunks
with source-position tracking. Each chunk preserves its offset in the original
prepared text so downstream ISO 27001 analysis, evidence matching, citations,
and traceability can refer back to the source document.

No LLM, embeddings, vector databases, semantic chunking, database persistence,
file access, or external API calls are used.
"""

from __future__ import annotations

import re
from typing import Final

from pydantic import BaseModel, Field, field_validator, model_validator

from iso_assistant.automation.contracts import ExecutionContext, TaskMetadata

# Backward search window as a fraction of chunk_size (20%).
_CHUNK_BOUNDARY_WINDOW_FRACTION: Final[float] = 0.2


class DocumentTextChunk(BaseModel):
    """A single chunk of text with source-position tracking."""

    chunk_index: int = Field(..., description="Zero-based chunk index")
    text: str = Field(..., description="Chunk content (exact source substring)")
    start_offset: int = Field(..., description="Inclusive character offset in prepared_text")
    end_offset: int = Field(..., description="Exclusive character offset in prepared_text")
    character_count: int = Field(..., description="Length of chunk text")

    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def _validate_invariants(self) -> DocumentTextChunk:
        if self.start_offset >= self.end_offset:
            raise ValueError("start_offset must be less than end_offset")
        if self.character_count != len(self.text):
            raise ValueError("character_count must equal len(text)")
        if self.chunk_index < 0:
            raise ValueError("chunk_index must be non-negative")
        return self


class DocumentTextChunkingInput(BaseModel):
    """Input for document text chunking."""

    filename: str = Field(..., min_length=1, description="Source document filename")
    prepared_text: str = Field(
        ..., description="Normalized text from document text preparation"
    )
    chunk_size: int = Field(
        default=2000,
        gt=0,
        description="Maximum chunk size in characters",
    )
    chunk_overlap: int = Field(
        default=200,
        ge=0,
        description="Number of overlapping characters between adjacent chunks",
    )

    model_config = {"extra": "forbid"}

    @field_validator("filename")
    @classmethod
    def _filename_not_blank(cls, v: str) -> str:
        if v.strip() == "":
            raise ValueError("filename must not be empty or whitespace-only")
        return v

    @model_validator(mode="after")
    def _validate_overlap(self) -> DocumentTextChunkingInput:
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be strictly smaller than chunk_size")
        return self


class DocumentTextChunkingOutput(BaseModel):
    """Output from document text chunking."""

    filename: str = Field(..., description="Original filename")
    chunks: list[DocumentTextChunk] = Field(
        default_factory=list, description="Ordered chunks"
    )
    chunk_count: int = Field(..., description="Number of generated chunks")
    original_character_count: int = Field(
        ..., description="Length of prepared_text"
    )
    is_empty: bool = Field(
        ..., description="Whether prepared_text is empty or whitespace-only"
    )
    warnings: list[str] = Field(
        default_factory=list, description="Processing warnings"
    )

    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def _validate_invariants(self) -> DocumentTextChunkingOutput:
        if self.chunk_count != len(self.chunks):
            raise ValueError("chunk_count must equal len(chunks)")
        if self.chunk_count == 0 and self.chunks:
            raise ValueError("chunks must be empty when chunk_count is 0")
        if self.chunk_count > 0 and not self.chunks:
            raise ValueError("chunks must be non-empty when chunk_count > 0")
        return self


def _find_natural_boundary(
    text: str,
    start: int,
    tentative_end: int,
    window_size: int,
) -> int | None:
    """Find the best natural boundary end offset within the backward search window.

    Searches backward from ``tentative_end`` for the highest-priority boundary:
    paragraph (``\\n\\n``), line (``\\n``), sentence-ending punctuation + whitespace,
    then word boundary (whitespace). Returns the end offset (exclusive, after the
    boundary) or ``None`` if no suitable boundary exists.
    """
    search_start = max(start + 1, tentative_end - window_size)
    region = text[search_start:tentative_end]

    # 1. Paragraph boundary \\n\\n
    idx = region.rfind("\n\n")
    if idx != -1:
        return search_start + idx + 2

    # 2. Line boundary \\n
    idx = region.rfind("\n")
    if idx != -1:
        return search_start + idx + 1

    # 3. Sentence-ending punctuation followed by whitespace
    sentence_matches = list(re.finditer(r"[.!?][ \t]", region))
    if sentence_matches:
        last_match = sentence_matches[-1]
        return search_start + last_match.end()

    # 4. Word boundary: whitespace (space or tab)
    idx_space = region.rfind(" ")
    idx_tab = region.rfind("\t")
    idx = max(idx_space, idx_tab)
    if idx != -1:
        return search_start + idx + 1

    return None


def _chunk_text(
    text: str,
    chunk_size: int,
    chunk_overlap: int,
) -> list[DocumentTextChunk]:
    """Deterministically split text into ordered overlapping chunks.

    Every chunk has ``start_offset < end_offset``,
    ``character_count == len(text)``, sequential zero-based indices,
    and the first chunk starts at offset 0 while the last ends at ``len(text)``.
    No source characters are lost or reordered.
    """
    chunks: list[DocumentTextChunk] = []
    text_len = len(text)
    start = 0
    chunk_index = 0

    # Backward search window: up to 20% of chunk_size, minimum 1 character.
    window_size = max(1, int(chunk_size * _CHUNK_BOUNDARY_WINDOW_FRACTION))

    while start < text_len:
        tentative_end = min(start + chunk_size, text_len)

        if tentative_end < text_len:
            boundary_end = _find_natural_boundary(
                text, start, tentative_end, window_size
            )
            if boundary_end is not None and boundary_end > start:
                end = boundary_end
            else:
                end = tentative_end
        else:
            end = tentative_end

        # Guarantee forward progress: end must be strictly greater than start.
        if end <= start:
            end = start + 1

        chunk_text = text[start:end]
        chunks.append(
            DocumentTextChunk(
                chunk_index=chunk_index,
                text=chunk_text,
                start_offset=start,
                end_offset=end,
                character_count=len(chunk_text),
            )
        )
        chunk_index += 1

        if end >= text_len:
            break

        # Advance: next start is end minus overlap, but always at least start + 1
        # to guarantee forward progress even when overlap is large relative to
        # the actual (boundary-reduced) chunk size.
        start = max(start + 1, end - chunk_overlap)

    return chunks


def chunk_document_text(
    context: ExecutionContext, input_model: DocumentTextChunkingInput
) -> DocumentTextChunkingOutput:
    """Chunk normalized document text into ordered overlapping chunks.

    Args:
        context: Execution context with run, project, and actor identifiers.
        input_model: Validated input containing filename, prepared_text,
            chunk_size, and chunk_overlap.

    Returns:
        DocumentTextChunkingOutput with ordered chunks and source-position
        metadata.

    Raises:
        ValueError: If input validation fails (chunk_overlap >= chunk_size,
            zero or negative chunk_size, blank filename).
    """
    prepared_text = input_model.prepared_text
    is_empty = prepared_text.strip() == ""

    if is_empty:
        return DocumentTextChunkingOutput(
            filename=input_model.filename,
            chunks=[],
            chunk_count=0,
            original_character_count=len(prepared_text),
            is_empty=True,
            warnings=["Text is empty; no chunks were generated."],
        )

    chunks = _chunk_text(
        prepared_text,
        input_model.chunk_size,
        input_model.chunk_overlap,
    )

    return DocumentTextChunkingOutput(
        filename=input_model.filename,
        chunks=chunks,
        chunk_count=len(chunks),
        original_character_count=len(prepared_text),
        is_empty=False,
        warnings=[],
    )


DOCUMENT_TEXT_CHUNKING_METADATA = TaskMetadata(
    task_type="iso27001.document_text_chunking",
    version="1.0.0",
    name="Document Text Chunking",
    description=(
        "Deterministically splits normalized document text into ordered "
        "overlapping character-based chunks with source-position tracking "
        "(start/end offsets). No semantic or AI processing is performed."
    ),
    input_schema=DocumentTextChunkingInput,
    output_schema=DocumentTextChunkingOutput,
    required_permissions=[],
    retry_policy=None,
    handler=chunk_document_text,
)
```

### `src/iso_assistant/automation/tasks/iso27001/__init__.py` (updated)

```python
"""ISO 27001 domain task handlers."""

from .document_extraction import (
    DOCUMENT_EXTRACTION_METADATA,
    DocumentExtractionInput,
    DocumentExtractionOutput,
    extract_document_handler,
)
from .document_text_chunking import (
    DOCUMENT_TEXT_CHUNKING_METADATA,
    DocumentTextChunk,
    DocumentTextChunkingInput,
    DocumentTextChunkingOutput,
    chunk_document_text,
)
from .document_text_preparation import (
    DOCUMENT_TEXT_PREPARATION_METADATA,
    DocumentTextPreparationInput,
    DocumentTextPreparationOutput,
    prepare_document_text,
)

__all__ = [
    "DOCUMENT_EXTRACTION_METADATA",
    "DOCUMENT_TEXT_CHUNKING_METADATA",
    "DOCUMENT_TEXT_PREPARATION_METADATA",
    "DocumentExtractionInput",
    "DocumentExtractionOutput",
    "DocumentTextChunk",
    "DocumentTextChunkingInput",
    "DocumentTextChunkingOutput",
    "DocumentTextPreparationInput",
    "DocumentTextPreparationOutput",
    "chunk_document_text",
    "extract_document_handler",
    "prepare_document_text",
]
```

---

## 3. Full Source Code — New Test Files

### `tests/unit/automation/tasks/test_document_text_chunking_handler.py` (41 tests)

| # | Test | Verifies |
|---|------|----------|
| 1 | `test_input_model_valid_defaults` | Default chunk_size=2000, chunk_overlap=200 |
| 2 | `test_input_model_custom_values` | Custom chunk_size and chunk_overlap |
| 3 | `test_input_model_blank_filename_rejected` | Whitespace-only filename rejected |
| 4 | `test_input_model_empty_filename_rejected` | Empty filename rejected |
| 5 | `test_input_model_missing_filename_rejected` | Missing filename raises Pydantic error |
| 6 | `test_input_model_missing_prepared_text_rejected` | Missing prepared_text raises Pydantic error |
| 7 | `test_input_model_extra_field_rejected` | Extra fields rejected (extra="forbid") |
| 8 | `test_input_model_zero_chunk_size_rejected` | chunk_size=0 rejected |
| 9 | `test_input_model_negative_chunk_size_rejected` | Negative chunk_size rejected |
| 10 | `test_input_model_negative_overlap_rejected` | Negative chunk_overlap rejected |
| 11 | `test_input_model_overlap_equals_chunk_size_rejected` | overlap == chunk_size rejected |
| 12 | `test_input_model_overlap_greater_than_chunk_size_rejected` | overlap > chunk_size rejected |
| 13 | `test_output_model_valid` | Valid output model |
| 14 | `test_output_model_chunk_count_mismatch_rejected` | chunk_count != len(chunks) rejected |
| 15 | `test_output_model_chunk_start_ge_end_rejected` | start >= end rejected |
| 16 | `test_output_model_character_count_mismatch_rejected` | character_count != len(text) rejected |
| 17 | `test_output_model_extra_field_rejected` | Extra fields rejected |
| 18 | `test_task_metadata_fields` | TaskMetadata fields correct |
| 19 | `test_handler_empty_input` | Empty text → empty chunks, is_empty=True, warning |
| 20 | `test_handler_whitespace_only_input` | Whitespace-only → empty chunks, is_empty=True |
| 21 | `test_handler_text_shorter_than_chunk_size` | Single chunk, start=0, end=len(text) |
| 22 | `test_handler_text_exactly_chunk_size` | Text exactly chunk_size → single chunk |
| 23 | `test_handler_text_longer_than_chunk_size` | Multiple chunks produced |
| 24 | `test_handler_first_chunk_starts_at_zero` | First chunk starts at offset 0 |
| 25 | `test_handler_last_chunk_ends_at_text_length` | Last chunk ends at len(text) |
| 26 | `test_handler_chunk_indices_sequential` | Indices 0, 1, 2, ... |
| 27 | `test_handler_character_counts_match` | character_count == len(text) per chunk |
| 28 | `test_handler_substring_correspondence` | prepared_text[start:end] == chunk.text |
| 29 | `test_handler_no_missing_characters` | All source characters covered |
| 30 | `test_handler_deterministic` | Same input → same output |
| 31 | `test_handler_paragraph_boundary_preference` | \n\n boundary preferred |
| 32 | `test_handler_line_boundary_preference` | \n boundary used |
| 33 | `test_handler_sentence_boundary_preference` | [.!?]\s boundary used |
| 34 | `test_handler_word_boundary_fallback` | Whitespace boundary fallback |
| 35 | `test_handler_hard_boundary_fallback` | Hard boundary when no natural boundary |
| 36 | `test_handler_zero_overlap` | Zero overlap: end == next start |
| 37 | `test_handler_non_zero_overlap` | Non-zero overlap: next start < prev end |
| 38 | `test_handler_overlap_consistency` | Overlap matches configured policy |
| 39 | `test_handler_unicode_text` | Unicode/non-Latin text handled |
| 40 | `test_handler_very_long_text` | 10K chars chunked correctly |
| 41 | `test_handler_output_matches_declared_schema` | Output is instance of output_schema |

### `tests/integration/automation/tasks/test_document_text_chunking_workflow.py` (9 tests)

| # | Test | Verifies |
|---|------|----------|
| 1 | `test_prepare_chunk_workflow_succeeds` | Two-node prepare→chunk succeeds, both SUCCEEDED |
| 2 | `test_prepare_chunk_workflow_prepared_text_via_node_output_reference` | prepared_text via NodeOutputReference |
| 3 | `test_prepare_chunk_workflow_configurable_chunk_params` | chunk_size/overlap via LiteralInput |
| 4 | `test_prepare_chunk_workflow_empty_prepared_text` | Empty text → zero chunks, successful workflow |
| 5 | `test_prepare_failure_skips_chunking` | Prepare FAILED → chunk PENDING (skipped) |
| 6 | `test_chunk_failure_prepare_succeeded` | Chunk FAILED → prepare SUCCEEDED, output preserved |
| 7 | `test_compiler_rejects_unknown_output_field` | Compiler rejects unknown output field |
| 8 | `test_compiler_rejects_non_ancestor_reference` | Compiler rejects non-ancestor reference |
| 9 | `test_unknown_task_type_rejected` | UnknownTaskError for unregistered type |

Workflow topology:
- Node 1 `prepare`: `iso27001.document_text_preparation`, filename + raw_text via LiteralInput
- Node 2 `chunk`: `iso27001.document_text_chunking`, filename + prepared_text via NodeOutputReference from prepare, chunk_size + chunk_overlap via LiteralInput
- Edge: `prepare → chunk`

---

## 4. Chunking Algorithm — `_chunk_text`

The algorithm processes text left-to-right:

1. `tentative_end = min(start + chunk_size, len(text))`
2. If `tentative_end < len(text)`, search backward within a window of `max(1, int(chunk_size * 0.2))` characters for the highest-priority natural boundary:
   - Paragraph (`\n\n`) → end after the `\n\n`
   - Line (`\n`) → end after the `\n`
   - Sentence (`[.!?]` + whitespace) → end after the whitespace
   - Word (whitespace) → end after the whitespace
3. If no boundary found, use `tentative_end` (hard boundary)
4. Emit `DocumentTextChunk` with `text[start:end]`
5. `next_start = max(start + 1, end - chunk_overlap)` — guarantees forward progress
6. Repeat until `end >= len(text)`

**Invariants guaranteed:**
- First chunk starts at offset 0
- Last chunk ends at `len(prepared_text)`
- Every chunk: `start_offset < end_offset`
- Every chunk: `character_count == len(text)`
- Chunk indices: sequential, zero-based
- No source characters lost or reordered
- `prepared_text[start:end] == chunk.text` for every chunk
- Forward progress guaranteed even with large overlap relative to chunk size

---

## 5. Test Results

### Unit tests — `tests/unit/automation/tasks/test_document_text_chunking_handler.py`

**41 passed.**

Command: `.venv\Scripts\python.exe -m pytest tests/unit/automation/tasks/test_document_text_chunking_handler.py -q`

### Integration tests — `tests/integration/automation/tasks/test_document_text_chunking_workflow.py`

**9 passed.**

Command: `.venv\Scripts\python.exe -m pytest tests/integration/automation/tasks/test_document_text_chunking_workflow.py -v`

### All automation unit tests — `tests/unit/automation/`

**363 passed** (zero regressions from TASK 6.4.1/6.4.2).

Command: `.venv\Scripts\python.exe -m pytest tests/unit/automation/ -q`

### Ruff

**All checks passed.**

Command: `.venv\Scripts\python.exe -m ruff check src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py src/iso_assistant/automation/tasks/iso27001/__init__.py tests/unit/automation/tasks/test_document_text_chunking_handler.py tests/integration/automation/tasks/test_document_text_chunking_workflow.py`

### Mypy

**0 errors in new files.**

Pre-existing errors (unrelated to TASK 6.4.3):
- `src/iso_assistant/automation/contracts.py` (6 × `no-redef`)
- `src/iso_assistant/automation/registry/task_registry.py` (2 × `name-defined`)
- `src/iso_assistant/extractors/xlsx_extractor.py` (1 × `import-untyped`)
- `src/iso_assistant/extractors/pdf_extractor.py` (1 × `assignment`)

Total: 8 pre-existing errors in unrelated files.

Command: `.venv\Scripts\python.exe -m mypy src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py src/iso_assistant/automation/tasks/iso27001/__init__.py`

---

## 6. Architectural Constraints — Verified

| Constraint | Status |
|------------|--------|
| `contracts.py` unchanged | Confirmed |
| `task_registry.py` unchanged | Confirmed |
| `workflow/models.py` unchanged | Confirmed |
| `compiler.py` unchanged | Confirmed |
| `sequential_executor.py` unchanged | Confirmed |
| `state.py` unchanged | Confirmed |
| `input_resolver.py` unchanged | Confirmed |
| No new registration mechanism | Confirmed — handlers registered ad-hoc in tests via `TaskRegistry()` |
| No global singleton `TaskRegistry` | Confirmed |
| No DB, queues, Redis, Celery, Temporal, LangGraph | Confirmed |
| No async or parallel execution | Confirmed — sequential executor only |
| No LLM, embeddings, NLP, external API | Confirmed — deterministic character-based chunking only |

---

## 7. Acceptance Criteria Checklist

| Criterion | Status |
|-----------|--------|
| Chunking is deterministic | Confirmed — `test_handler_deterministic` |
| Offsets accurately identify source substrings | Confirmed — `test_handler_substring_correspondence` |
| No source text is lost | Confirmed — `test_handler_no_missing_characters` |
| Overlap behavior is correct | Confirmed — `test_handler_zero_overlap`, `test_handler_non_zero_overlap` |
| Empty documents handled correctly | Confirmed — `test_handler_empty_input`, `test_handler_whitespace_only_input` |
| Unit tests pass (41 tests) | Confirmed |
| Integration tests pass (9 tests) | Confirmed |
| Existing automation tests remain green | Confirmed — 363 total unit tests pass |
| Core Engine files unchanged | Confirmed |
| Production and test source code available for audit | Confirmed |
| Ruff clean | Confirmed |
| Mypy clean for new code | Confirmed |

---

## 8. Git Operations

No Git operations were performed (no add, commit, reset, clean, or history modification).
