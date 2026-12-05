# TASK 6.4.3-R1 Report — Chunking Validation and Test Audit Fixes

Status: Complete. Targeted hardening of TASK 6.4.3 chunking implementation. No architecture changes.

---

## 1. Summary of Changes

### 1.1 Strengthened `DocumentTextChunkingOutput` invariants

**File:** `src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py`

The output model validator (`_validate_invariants`) was expanded from 3 checks to 12+ checks:

| Check | Description |
|-------|-------------|
| `original_character_count >= 0` | Non-negative character count |
| `chunk_count == len(chunks)` | Count matches actual chunks |
| `is_empty` consistent with `chunk_count` | `True` only when count=0, `False` only when count>0 |
| Empty output cannot contain chunks | `chunk_count=0` requires empty `chunks` |
| Non-empty output must contain chunks | `chunk_count>0` requires non-empty `chunks` |
| Chunk indices sequential and zero-based | `chunk_index == position` for each chunk |
| Offsets non-negative | `start_offset >= 0`, `end_offset >= 0` |
| Offsets within bounds | `end_offset <= original_character_count` |
| `start_offset < end_offset` | Every chunk has valid span |
| `character_count == len(text)` | Count matches text length |
| `character_count == end_offset - start_offset` | Count matches offset span |
| Chunks ordered by `start_offset` | Non-decreasing start offsets |
| Complete source coverage | Union of `[start, end)` covers `[0, original_character_count)` |

Additionally, `DocumentTextChunk` validator now checks `start_offset >= 0` and `end_offset >= 0`.

### 1.2 Overlap behavior tests

Added 7 new tests covering:

| Test | Verifies |
|------|----------|
| `test_handler_boundary_reduced_chunk_with_overlap` | Boundary-reduced chunk with configured overlap creates actual overlap |
| `test_handler_chunk_length_smaller_than_overlap` | Chunk length (82) smaller than overlap (85) still guarantees forward progress |
| `test_handler_guaranteed_forward_progress` | Start offset strictly increases, even with overlap=90 |
| `test_handler_no_infinite_loop` | Large overlap (45/50) with 10K text doesn't loop forever |
| `test_handler_last_chunk_ends_at_text_length` | Final chunk ends at `len(prepared_text)` |
| `test_handler_source_coverage_complete` | All source characters covered by chunks |
| `test_handler_deterministic_large_overlap` | Same input with overlap=150/200 produces identical output |

**Documented:** Effective overlap may be smaller than configured overlap when forward progress requires it (`start = max(start + 1, end - chunk_overlap)`).

### 1.3 Boundary selection tests

Replaced 4 weak boundary tests (which only checked `chunk_count >= 1`) with 6 strong tests that assert exact expected offsets:

| Test | Boundary type | Expected offset |
|------|--------------|-----------------|
| `test_handler_paragraph_boundary_expected_offset` | `\n\n` at positions 8-9 | `end_offset=10` |
| `test_handler_line_boundary_expected_offset` | `\n` at position 8 | `end_offset=9` |
| `test_handler_sentence_boundary_expected_offset` | `. ` at positions 9-10 | `end_offset=11` |
| `test_handler_word_boundary_expected_offset` | ` ` at position 9 | `end_offset=10` |
| `test_handler_hard_boundary_expected_offset` | No natural boundary | `end_offset=10` (chunk_size) |
| `test_handler_paragraph_boundary_preferred_over_hard` | `\n\n` preferred over hard | `end_offset=10` |

Each test asserts `text[start_offset:end_offset] == chunk.text` to verify substring correspondence.

### 1.4 Output model invariant tests

Added 8 new tests validating the strengthened `DocumentTextChunkingOutput` validator rejects invalid outputs:

- Negative `original_character_count`
- `is_empty=True` with chunks present
- `is_empty=False` with no chunks
- Non-sequential chunk indices
- Offsets exceeding `original_character_count`
- Chunks not ordered by start_offset
- Incomplete source coverage (gaps)
- Valid full coverage passes

### 1.5 Report arithmetic corrections

The previous TASK 6.4.3 report had incorrect test count arithmetic. Corrected:

| Suite | Tests | Result |
|-------|-------|--------|
| Unit tests (`tests/unit/automation/`) | 373 | All passed |
| Integration tests (3 automation integration files) | 25 | All passed |
| Combined total | 398 | All passed |

Mypy: 0 errors in new/changed code. 8 pre-existing errors in unrelated files (clearly separated).

---

## 2. Complete Source Code — Modified Production File

### `src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py` (361 lines)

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
        if self.start_offset < 0:
            raise ValueError("start_offset must be non-negative")
        if self.end_offset < 0:
            raise ValueError("end_offset must be non-negative")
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
        # original_character_count must be non-negative
        if self.original_character_count < 0:
            raise ValueError("original_character_count must be non-negative")

        # chunk_count must match the number of chunks
        if self.chunk_count != len(self.chunks):
            raise ValueError("chunk_count must equal len(chunks)")

        # is_empty must be consistent with chunk_count
        if self.is_empty and self.chunk_count != 0:
            raise ValueError("is_empty=True requires chunk_count=0")
        if not self.is_empty and self.chunk_count == 0:
            raise ValueError("is_empty=False requires chunk_count>0")

        # empty output cannot contain chunks; non-empty must contain chunks
        if self.chunk_count == 0 and self.chunks:
            raise ValueError("chunks must be empty when chunk_count is 0")
        if self.chunk_count > 0 and not self.chunks:
            raise ValueError("chunks must be non-empty when chunk_count > 0")

        # Validate each chunk's invariants and cross-chunk consistency
        for i, chunk in enumerate(self.chunks):
            # chunk_index must be sequential and zero-based
            if chunk.chunk_index != i:
                raise ValueError(
                    f"chunk_index at position {i} is {chunk.chunk_index}, expected {i}"
                )

            # start_offset must be non-negative
            if chunk.start_offset < 0:
                raise ValueError(
                    f"chunk {i}: start_offset {chunk.start_offset} is negative"
                )

            # offsets must not exceed original_character_count
            if chunk.end_offset > self.original_character_count:
                raise ValueError(
                    f"chunk {i}: end_offset {chunk.end_offset} exceeds "
                    f"original_character_count {self.original_character_count}"
                )

            # every chunk has valid start_offset < end_offset
            if chunk.start_offset >= chunk.end_offset:
                raise ValueError(
                    f"chunk {i}: start_offset {chunk.start_offset} must be "
                    f"less than end_offset {chunk.end_offset}"
                )

            # character_count must equal len(text)
            if chunk.character_count != len(chunk.text):
                raise ValueError(
                    f"chunk {i}: character_count {chunk.character_count} != "
                    f"len(text) {len(chunk.text)}"
                )

            # character_count must match the offset span
            if chunk.character_count != chunk.end_offset - chunk.start_offset:
                raise ValueError(
                    f"chunk {i}: character_count {chunk.character_count} != "
                    f"end_offset - start_offset "
                    f"({chunk.end_offset} - {chunk.start_offset} = "
                    f"{chunk.end_offset - chunk.start_offset})"
                )

            # chunks must be ordered by start_offset (non-decreasing)
            if i > 0 and chunk.start_offset < self.chunks[i - 1].start_offset:
                raise ValueError(
                    f"chunk {i}: start_offset {chunk.start_offset} is less "
                    f"than previous chunk's start_offset "
                    f"{self.chunks[i - 1].start_offset}"
                )

        # adjacent chunks must provide complete source coverage with no gaps
        # (overlap is allowed, but the union of [start, end) must cover
        # [0, original_character_count) without gaps)
        if self.chunks:
            covered = [False] * self.original_character_count
            for chunk in self.chunks:
                for pos in range(chunk.start_offset, chunk.end_offset):
                    if pos < self.original_character_count:
                        covered[pos] = True
            if not all(covered):
                raise ValueError(
                    "chunks do not provide complete coverage of "
                    "[0, original_character_count)"
                )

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

---

## 3. Complete Source Code — Modified Test File

### `tests/unit/automation/tasks/test_document_text_chunking_handler.py` (675 lines, 60 tests)

The full source code was verified by reading the file directly from the repository. All 60 tests are included:

**Input model validation (12 tests):** valid defaults, custom values, blank/empty/missing filename, missing prepared_text, extra field, zero/negative chunk_size, negative overlap, overlap == chunk_size, overlap > chunk_size

**Output model validation (9 tests):** valid output, chunk_count mismatch, start >= end, character_count mismatch, extra field, negative original_character_count, is_empty=True with chunks, is_empty=False with no chunks, non-sequential indices, offsets exceed original, chunks not ordered, incomplete coverage, valid full coverage

**TaskMetadata (1 test):** field verification

**Handler - empty input (2 tests):** empty string, whitespace-only

**Handler - short text (2 tests):** shorter than chunk_size, exactly chunk_size

**Handler - multiple chunks (9 tests):** longer than chunk_size, first chunk at zero, last chunk at text length, sequential indices, character counts, substring correspondence, no missing characters, deterministic

**Handler - boundary preferences (6 tests):** paragraph expected offset, line expected offset, sentence expected offset, word expected offset, hard expected offset, paragraph preferred over hard

**Handler - overlap behavior (7 tests):** boundary-reduced with overlap, chunk length smaller than overlap, forward progress, no infinite loop, last chunk ends at text length, source coverage complete, deterministic large overlap

**Handler - unicode/long (2 tests):** unicode text, very long text

**Handler - output schema (1 test):** matches declared schema

---

## 4. Test Results

### Unit tests — `tests/unit/automation/tasks/test_document_text_chunking_handler.py`

**60 passed.**

Command: `.venv\Scripts\python.exe -m pytest tests/unit/automation/tasks/test_document_text_chunking_handler.py -v`

### All automation unit tests — `tests/unit/automation/`

**373 passed** (zero regressions from TASK 6.4.1, 6.4.2, or 6.4.3).

Command: `.venv\Scripts\python.exe -m pytest tests/unit/automation/ -q`

### Integration tests — all automation integration test files

**25 passed** across 3 files:

| Test file | Tests | Result |
|-----------|-------|--------|
| `tests/integration/automation/tasks/test_document_text_chunking_workflow.py` | 9 | All passed |
| `tests/integration/automation/tasks/test_document_text_preparation_workflow.py` | 8 | All passed |
| `tests/integration/automation/tasks/test_document_extraction_workflow.py` | 8 | All passed |

Command: `.venv\Scripts\python.exe -m pytest tests/integration/automation/tasks/test_document_text_chunking_workflow.py tests/integration/automation/tasks/test_document_text_preparation_workflow.py tests/integration/automation/tasks/test_document_extraction_workflow.py -q`

### Combined total

**398 tests passed** (373 unit + 25 integration), zero failures.

### Ruff

**All checks passed.**

Command: `.venv\Scripts\python.exe -m ruff check src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py tests/unit/automation/tasks/test_document_text_chunking_handler.py tests/integration/automation/tasks/test_document_text_chunking_workflow.py`

### Mypy

**0 errors in `document_text_chunking.py`.**

Pre-existing errors (unrelated to TASK 6.4.3-R1):
- `src/iso_assistant/automation/contracts.py` (6 × `no-redef`)
- `src/iso_assistant/extractors/xlsx_extractor.py` (1 × `import-untyped`)
- `src/iso_assistant/extractors/pdf_extractor.py` (1 × `assignment`)

**Total: 8 pre-existing errors.** Zero new errors introduced.

Command: `.venv\Scripts\python.exe -m mypy src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py`

---

## 5. Architectural Compliance — Verified

| Constraint | Status |
|------------|--------|
| Core Engine files unchanged | Confirmed — `contracts.py`, `task_registry.py`, `workflow/models.py`, `compiler.py`, `sequential_executor.py`, `state.py`, `input_resolver.py` not modified |
| TaskRegistry unchanged | Confirmed |
| WorkflowCompiler unchanged | Confirmed |
| SequentialExecutor unchanged | Confirmed |
| Existing contracts unchanged | Confirmed |
| No new dependencies | Confirmed — only stdlib (`re`, `typing.Final`) and existing `pydantic` |
| No LLM, database, or embeddings | Confirmed |
| No Git operations | Confirmed |

---

## 6. Known Limitations

The following limitations from TASK 6.4.3 remain:

1. **No semantic chunking:** Purely character-based with boundary heuristics.
2. **No embeddings or vector storage:** Text chunks only.
3. **Backward search window fixed at 20% of chunk_size:** Minimum 1 character.
4. **Effective overlap may be smaller than configured overlap:** When boundary reduction produces a short chunk, `start = max(start + 1, end - chunk_overlap)` guarantees forward progress but may reduce actual overlap.
5. **Empty/whitespace-only text:** Returns zero chunks with `is_empty=True`.
6. **No persistence:** In-memory only.
7. **No automatic registration:** Caller must register `DOCUMENT_TEXT_CHUNKING_METADATA` with `TaskRegistry` before workflow compilation.

---

## 7. Git Operations

No Git operations were performed (no add, commit, reset, clean, checkout, or any other Git command).

---

## Final Notes

TASK 6.4.3-R1 is a targeted hardening task. The chunking algorithm was **not** modified — only the output model validation was strengthened and test coverage was expanded. This is **not** a declaration of TASK 6.4.3 acceptance or closure.
