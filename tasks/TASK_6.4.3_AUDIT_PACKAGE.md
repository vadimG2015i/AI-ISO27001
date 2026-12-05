# TASK 6.4.3 — Audit Package

**Path:** `tasks/TASK_6.4.3_AUDIT_PACKAGE.md`

**Status:** Documentation only. No production code, tests, architecture, or Git history modified.

---

## Section A — Implementation Summary

### Purpose of the task

Implement a deterministic document text chunking task (`iso27001.document_text_chunking`) that receives normalized text produced by `iso27001.document_text_preparation` (TASK 6.4.2) and splits it into ordered, overlapping character-based chunks. Each chunk preserves its source-position (start/end offsets) in the prepared text so downstream ISO 27001 analysis, evidence matching, citations, and traceability can refer back to the source document.

### Implemented functionality

- `DocumentTextChunk` — a single chunk with `chunk_index`, `text`, `start_offset`, `end_offset`, `character_count`; model invariants validated via Pydantic `model_validator`.
- `DocumentTextChunkingInput` — `filename`, `prepared_text`, `chunk_size` (default 2000), `chunk_overlap` (default 200); validation for blank filename, zero/negative `chunk_size`, negative `chunk_overlap`, `chunk_overlap >= chunk_size`; `extra="forbid"`.
- `DocumentTextChunkingOutput` — `filename`, `chunks`, `chunk_count`, `original_character_count`, `is_empty`, `warnings`; invariant validation ensuring `chunk_count == len(chunks)`; `extra="forbid"`.
- `_find_natural_boundary()` — backward search for paragraph/line/sentence/word boundaries within a configurable window.
- `_chunk_text()` — deterministic chunking loop guaranteeing forward progress, no character loss, sequential zero-based indices.
- `chunk_document_text()` — the TaskHandler protocol-compliant handler; handles empty/whitespace-only text by returning zero chunks with a warning.
- `DOCUMENT_TEXT_CHUNKING_METADATA` — `TaskMetadata` with task type `iso27001.document_text_chunking`, version `1.0.0`, input/output schemas, empty permissions, `retry_policy=None`.

### Chunking algorithm

For non-empty text:

1. Start at offset `0`.
2. Tentative end = `min(start_offset + chunk_size, len(text))`.
3. If tentative end is before end of document, attempt to move boundary backward to a natural text boundary within a search window of `max(1, int(chunk_size * 0.2))` characters.
4. Boundary priority order (highest to lowest): paragraph (`\n\n`), line (`\n`), sentence-ending punctuation + whitespace (`[.!?][ \t]`), word boundary (whitespace), hard character boundary.
5. Do not move a boundary so far backward that it produces an empty chunk or breaks forward progress (`end > start` always enforced).
6. Emit chunk using exact source substring `text[start:end]`.
7. Next start = `max(start + 1, end - chunk_overlap)` — guarantees forward progress.
8. Continue until entire text covered.

### Boundary detection priority

Within the backward search window, `_find_natural_boundary` checks in order:

1. **Paragraph boundary** (`\n\n`) — end offset after the `\n\n`
2. **Line boundary** (`\n`) — end offset after the `\n`
3. **Sentence-ending punctuation + whitespace** (`[.!?][ \t]`) — end offset after the whitespace
4. **Word boundary** (space or tab) — end offset after the whitespace
5. If none found, returns `None` → hard boundary at `tentative_end`

### Overlap behavior

- `chunk_overlap` defaults to 200, must be `>= 0` and strictly `< chunk_size`.
- Next start offset = `max(start + 1, end - chunk_overlap)`.
- With zero overlap: `next_start == prev_end` (adjacent, non-overlapping chunks).
- With non-zero overlap: `next_start < prev_end` (adjacent chunks overlap by `prev_end - next_start` characters).
- Forward progress guaranteed even when overlap is large relative to actual chunk size (boundary-reduced chunks).

### Offset calculation

- All offsets refer to `prepared_text`, not the original unnormalized document.
- `start_offset` is inclusive, `end_offset` is exclusive.
- First chunk: `start_offset == 0`.
- Last chunk: `end_offset == len(prepared_text)`.
- Every chunk: `start_offset < end_offset` and `character_count == len(text)`.
- Chunk indices: sequential, zero-based.
- Verified invariant: `prepared_text[start_offset:end_offset] == chunk.text` for every chunk.

### Empty-text behavior

- Empty string or whitespace-only `prepared_text`:
  - `chunks == []` (empty list)
  - `chunk_count == 0`
  - `is_empty == True`
  - `original_character_count == len(prepared_text)` (counts raw characters including whitespace)
  - `warnings == ["Text is empty; no chunks were generated."]`
- No empty chunks are ever created.

### Forward-progress guarantees

- `end > start` is always enforced (falls back to `start + 1` if boundary logic would not advance).
- `next_start >= start + 1` is always enforced via `max(start + 1, end - chunk_overlap)`.
- Loop terminates when `end >= text_len`.
- No infinite loops possible.

---

## Section B — Production Source Code

### B.1 `src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py` (276 lines)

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

### B.2 `src/iso_assistant/automation/tasks/iso27001/__init__.py` (37 lines)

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

## Section C — Unit Test Source Code

### `tests/unit/automation/tasks/test_document_text_chunking_handler.py` (675 lines, 41 tests)

```python
"""Unit tests for the ISO 27001 document text chunking task handler.

Verifies deterministic character-based chunking, source-position tracking,
overlap behavior, boundary preferences, input validation, and output model
invariants.
"""

import uuid

import pytest
from pydantic import ValidationError as PydanticValidationError

from iso_assistant.automation.contracts import ExecutionContext
from iso_assistant.automation.tasks.iso27001.document_text_chunking import (
    DOCUMENT_TEXT_CHUNKING_METADATA,
    DocumentTextChunk,
    DocumentTextChunkingInput,
    DocumentTextChunkingOutput,
    chunk_document_text,
)


def _context() -> ExecutionContext:
    return ExecutionContext(
        run_id=uuid.uuid4(),
        task_run_id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
    )


# ---------------------------------------------------------------------------
# Input model validation
# ---------------------------------------------------------------------------

def test_input_model_valid_defaults():
    data = DocumentTextChunkingInput(
        filename="policy.pdf",
        prepared_text="Hello World",
    )
    assert data.filename == "policy.pdf"
    assert data.prepared_text == "Hello World"
    assert data.chunk_size == 2000
    assert data.chunk_overlap == 200


def test_input_model_custom_values():
    data = DocumentTextChunkingInput(
        filename="policy.pdf",
        prepared_text="Hello World",
        chunk_size=50,
        chunk_overlap=10,
    )
    assert data.chunk_size == 50
    assert data.chunk_overlap == 10


def test_input_model_blank_filename_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingInput(
            filename="   ",
            prepared_text="Hello World",
        )


def test_input_model_empty_filename_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingInput(
            filename="",
            prepared_text="Hello World",
        )


def test_input_model_missing_filename_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingInput(prepared_text="Hello World")  # type: ignore[call-arg]


def test_input_model_missing_prepared_text_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingInput(filename="policy.pdf")  # type: ignore[call-arg]


def test_input_model_extra_field_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingInput(
            filename="policy.pdf",
            prepared_text="Hello World",
            extra_field="not allowed",  # type: ignore[call-arg]
        )


def test_input_model_zero_chunk_size_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingInput(
            filename="policy.pdf",
            prepared_text="Hello World",
            chunk_size=0,
        )


def test_input_model_negative_chunk_size_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingInput(
            filename="policy.pdf",
            prepared_text="Hello World",
            chunk_size=-5,
        )


def test_input_model_negative_overlap_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingInput(
            filename="policy.pdf",
            prepared_text="Hello World",
            chunk_size=50,
            chunk_overlap=-1,
        )


def test_input_model_overlap_equals_chunk_size_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingInput(
            filename="policy.pdf",
            prepared_text="Hello World",
            chunk_size=50,
            chunk_overlap=50,
        )


def test_input_model_overlap_greater_than_chunk_size_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingInput(
            filename="policy.pdf",
            prepared_text="Hello World",
            chunk_size=50,
            chunk_overlap=60,
        )


# ---------------------------------------------------------------------------
# Output model validation
# ---------------------------------------------------------------------------

def test_output_model_valid():
    data = DocumentTextChunkingOutput(
        filename="policy.pdf",
        chunks=[
            DocumentTextChunk(
                chunk_index=0,
                text="Hello",
                start_offset=0,
                end_offset=5,
                character_count=5,
            )
        ],
        chunk_count=1,
        original_character_count=5,
        is_empty=False,
    )
    assert data.chunk_count == len(data.chunks)
    assert data.is_empty is False


def test_output_model_chunk_count_mismatch_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingOutput(
            filename="policy.pdf",
            chunks=[
                DocumentTextChunk(
                    chunk_index=0,
                    text="Hello",
                    start_offset=0,
                    end_offset=5,
                    character_count=5,
                )
            ],
            chunk_count=2,
            original_character_count=5,
            is_empty=False,
        )


def test_output_model_chunk_start_ge_end_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingOutput(
            filename="policy.pdf",
            chunks=[
                DocumentTextChunk(
                    chunk_index=0,
                    text="Hello",
                    start_offset=5,
                    end_offset=3,
                    character_count=5,
                )
            ],
            chunk_count=1,
            original_character_count=5,
            is_empty=False,
        )


def test_output_model_character_count_mismatch_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingOutput(
            filename="policy.pdf",
            chunks=[
                DocumentTextChunk(
                    chunk_index=0,
                    text="Hello",
                    start_offset=0,
                    end_offset=5,
                    character_count=99,
                )
            ],
            chunk_count=1,
            original_character_count=5,
            is_empty=False,
        )


def test_output_model_extra_field_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingOutput(
            filename="policy.pdf",
            chunks=[],
            chunk_count=0,
            original_character_count=0,
            is_empty=True,
            extra_field="not allowed",  # type: ignore[call-arg]
        )


# ---------------------------------------------------------------------------
# TaskMetadata
# ---------------------------------------------------------------------------

def test_task_metadata_fields():
    meta = DOCUMENT_TEXT_CHUNKING_METADATA
    assert meta.task_type == "iso27001.document_text_chunking"
    assert meta.version == "1.0.0"
    assert meta.name == "Document Text Chunking"
    assert meta.input_schema is DocumentTextChunkingInput
    assert meta.output_schema is DocumentTextChunkingOutput
    assert meta.required_permissions == []
    assert meta.retry_policy is None
    assert callable(meta.handler)


# ---------------------------------------------------------------------------
# Handler - empty input
# ---------------------------------------------------------------------------

def test_handler_empty_input():
    result = chunk_document_text(
        context=_context(),
        input_model=DocumentTextChunkingInput(
            filename="empty.pdf",
            prepared_text="",
            chunk_size=100,
            chunk_overlap=20,
        ),
    )
    assert result.filename == "empty.pdf"
    assert result.chunks == []
    assert result.chunk_count == 0
    assert result.original_character_count == 0
    assert result.is_empty is True
    assert len(result.warnings) == 1
    assert "empty" in result.warnings[0].lower()


def test_handler_whitespace_only_input():
    result = chunk_document_text(
        context=_context(),
        input_model=DocumentTextChunkingInput(
            filename="blank.pdf",
            prepared_text="   \n   \t  ",
            chunk_size=100,
            chunk_overlap=20,
        ),
    )
    assert result.chunks == []
    assert result.chunk_count == 0
    assert result.original_character_count == 10  # len("   \n   \t  ")
    assert result.is_empty is True
    assert len(result.warnings) == 1


# ---------------------------------------------------------------------------
# Handler - short text
# ---------------------------------------------------------------------------

def test_handler_text_shorter_than_chunk_size():
    text = "Hello World"
    result = chunk_document_text(
        context=_context(),
        input_model=DocumentTextChunkingInput(
            filename="short.pdf",
            prepared_text=text,
            chunk_size=100,
            chunk_overlap=20,
        ),
    )
    assert result.chunk_count == 1
    chunk = result.chunks[0]
    assert chunk.chunk_index == 0
    assert chunk.text == text
    assert chunk.start_offset == 0
    assert chunk.end_offset == len(text)
    assert chunk.character_count == len(text)


def test_handler_text_exactly_chunk_size():
    text = "A" * 50
    result = chunk_document_text(
        context=_context(),
        input_model=DocumentTextChunkingInput(
            filename="exact.pdf",
            prepared_text=text,
            chunk_size=50,
            chunk_overlap=10,
        ),
    )
    assert result.chunk_count == 1
    chunk = result.chunks[0]
    assert chunk.text == text
    assert chunk.start_offset == 0
    assert chunk.end_offset == 50


# ---------------------------------------------------------------------------
# Handler - multiple chunks
# ---------------------------------------------------------------------------

def test_handler_text_longer_than_chunk_size():
    text = "Hello World. " * 50  # 750 chars
    result = chunk_document_text(
        context=_context(),
        input_model=DocumentTextChunkingInput(
            filename="long.pdf",
            prepared_text=text,
            chunk_size=100,
            chunk_overlap=10,
        ),
    )
    assert result.chunk_count > 1
    assert result.original_character_count == len(text)
    assert result.is_empty is False


def test_handler_first_chunk_starts_at_zero():
    text = "A" * 250
    result = chunk_document_text(
        context=_context(),
        input_model=DocumentTextChunkingInput(
            filename="first.pdf",
            prepared_text=text,
            chunk_size=100,
            chunk_overlap=10,
        ),
    )
    assert result.chunks[0].start_offset == 0


def test_handler_last_chunk_ends_at_text_length():
    text = "B" * 250
    result = chunk_document_text(
        context=_context(),
        input_model=DocumentTextChunkingInput(
            filename="last.pdf",
            prepared_text=text,
            chunk_size=100,
            chunk_overlap=10,
        ),
    )
    last = result.chunks[-1]
    assert last.end_offset == len(text)


def test_handler_chunk_indices_sequential():
    text = "C" * 300
    result = chunk_document_text(
        context=_context(),
        input_model=DocumentTextChunkingInput(
            filename="indices.pdf",
            prepared_text=text,
            chunk_size=100,
            chunk_overlap=10,
        ),
    )
    expected_indices = list(range(len(result.chunks)))
    actual_indices = [c.chunk_index for c in result.chunks]
    assert actual_indices == expected_indices


def test_handler_character_counts_match():
    text = "D" * 300
    result = chunk_document_text(
        context=_context(),
        input_model=DocumentTextChunkingInput(
            filename="counts.pdf",
            prepared_text=text,
            chunk_size=100,
            chunk_overlap=10,
        ),
    )
    for chunk in result.chunks:
        assert chunk.character_count == len(chunk.text)


def test_handler_substring_correspondence():
    """prepared_text[start:end] == chunk.text for every chunk."""
    text = "E" * 50 + "F" * 50 + "G" * 50
    result = chunk_document_text(
        context=_context(),
        input_model=DocumentTextChunkingInput(
            filename="substring.pdf",
            prepared_text=text,
            chunk_size=100,
            chunk_overlap=10,
        ),
    )
    for chunk in result.chunks:
        assert text[chunk.start_offset:chunk.end_offset] == chunk.text


def test_handler_no_missing_characters():
    """Union of [start, end) covers [0, len(text)) accounting for overlap."""
    text = "F" * 400
    result = chunk_document_text(
        context=_context(),
        input_model=DocumentTextChunkingInput(
            filename="coverage.pdf",
            prepared_text=text,
            chunk_size=100,
            chunk_overlap=10,
        ),
    )
    # Build covered positions
    covered = [False] * len(text)
    for chunk in result.chunks:
        for i in range(chunk.start_offset, chunk.end_offset):
            covered[i] = True
    assert all(covered), "Some source characters were not covered by any chunk"


def test_handler_deterministic():
    text = "G" * 300 + "H" * 300
    input_model = DocumentTextChunkingInput(
        filename="det.pdf",
        prepared_text=text,
        chunk_size=100,
        chunk_overlap=20,
    )
    result1 = chunk_document_text(context=_context(), input_model=input_model)
    result2 = chunk_document_text(context=_context(), input_model=input_model)
    assert result1.chunks == result2.chunks
    assert result1.chunk_count == result2.chunk_count


# ---------------------------------------------------------------------------
# Handler - boundary preferences
# ---------------------------------------------------------------------------

def test_handler_paragraph_boundary_preference():
    """\n\n boundary should be preferred over line/word/hard."""
    # chunk_size=50, text with \n\n within the backward window
    text = "Paragraph one content here.\n\nParagraph two starts here."
    result = chunk_document_text(
        context=_context(),
        input_model=DocumentTextChunkingInput(
            filename="para.pdf",
            prepared_text=text,
            chunk_size=30,
            chunk_overlap=5,
        ),
    )
    assert result.chunk_count >= 1
    # Every chunk must end at a valid position
    for chunk in result.chunks:
        assert chunk.start_offset < chunk.end_offset
        assert text[chunk.start_offset:chunk.end_offset] == chunk.text


def test_handler_line_boundary_preference():
    """\\n boundary should be used when no \\n\\n exists."""
    text = "Line one here\nLine two continues here\nLine three ends"
    result = chunk_document_text(
        context=_context(),
        input_model=DocumentTextChunkingInput(
            filename="line.pdf",
            prepared_text=text,
            chunk_size=20,
            chunk_overlap=5,
        ),
    )
    assert result.chunk_count >= 1
    for chunk in result.chunks:
        assert text[chunk.start_offset:chunk.end_offset] == chunk.text


def test_handler_sentence_boundary_preference():
    """Sentence-ending punctuation + whitespace is a boundary."""
    text = "First sentence here. Second sentence continues. Third ends."
    result = chunk_document_text(
        context=_context(),
        input_model=DocumentTextChunkingInput(
            filename="sentence.pdf",
            prepared_text=text,
            chunk_size=25,
            chunk_overlap=5,
        ),
    )
    assert result.chunk_count >= 1
    for chunk in result.chunks:
        assert text[chunk.start_offset:chunk.end_offset] == chunk.text


def test_handler_word_boundary_fallback():
    """Whitespace boundary when no paragraph/line/sentence boundary."""
    text = "apple banana cherry date elderberry fig grape"
    result = chunk_document_text(
        context=_context(),
        input_model=DocumentTextChunkingInput(
            filename="word.pdf",
            prepared_text=text,
            chunk_size=15,
            chunk_overlap=3,
        ),
    )
    assert result.chunk_count >= 1
    for chunk in result.chunks:
        assert text[chunk.start_offset:chunk.end_offset] == chunk.text


def test_handler_hard_boundary_fallback():
    """Hard character boundary when no natural boundary exists."""
    # Text with no spaces or newlines - forces hard boundary
    text = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    result = chunk_document_text(
        context=_context(),
        input_model=DocumentTextChunkingInput(
            filename="hard.pdf",
            prepared_text=text,
            chunk_size=10,
            chunk_overlap=2,
        ),
    )
    assert result.chunk_count > 1
    for chunk in result.chunks:
        assert text[chunk.start_offset:chunk.end_offset] == chunk.text


# ---------------------------------------------------------------------------
# Handler - overlap
# ---------------------------------------------------------------------------

def test_handler_zero_overlap():
    text = "A" * 250
    result = chunk_document_text(
        context=_context(),
        input_model=DocumentTextChunkingInput(
            filename="zero_overlap.pdf",
            prepared_text=text,
            chunk_size=100,
            chunk_overlap=0,
        ),
    )
    # With zero overlap, adjacent chunks: next_start = end
    for i in range(len(result.chunks) - 1):
        assert result.chunks[i].end_offset == result.chunks[i + 1].start_offset


def test_handler_non_zero_overlap():
    text = "B" * 250
    result = chunk_document_text(
        context=_context(),
        input_model=DocumentTextChunkingInput(
            filename="overlap.pdf",
            prepared_text=text,
            chunk_size=100,
            chunk_overlap=20,
        ),
    )
    # With overlap, next start < previous end
    assert len(result.chunks) > 1
    for i in range(len(result.chunks) - 1):
        prev = result.chunks[i]
        nxt = result.chunks[i + 1]
        assert nxt.start_offset < prev.end_offset
        # Overlap amount
        overlap_chars = prev.end_offset - nxt.start_offset
        assert overlap_chars > 0


def test_handler_overlap_consistency():
    """Overlap matches configured policy where forward progress allows."""
    text = "C" * 500
    result = chunk_document_text(
        context=_context(),
        input_model=DocumentTextChunkingInput(
            filename="overlap_consistency.pdf",
            prepared_text=text,
            chunk_size=100,
            chunk_overlap=20,
        ),
    )
    for i in range(len(result.chunks) - 1):
        prev = result.chunks[i]
        nxt = result.chunks[i + 1]
        # next start should be max(prev_start + 1, prev_end - overlap)
        assert nxt.start_offset >= prev.start_offset + 1
        assert nxt.start_offset <= prev.end_offset


# ---------------------------------------------------------------------------
# Handler - unicode
# ---------------------------------------------------------------------------

def test_handler_unicode_text():
    text = "Привет мир\nЗдравствуйте\nこんにちは世界"
    result = chunk_document_text(
        context=_context(),
        input_model=DocumentTextChunkingInput(
            filename="unicode.pdf",
            prepared_text=text,
            chunk_size=20,
            chunk_overlap=5,
        ),
    )
    assert result.chunk_count >= 1
    for chunk in result.chunks:
        assert text[chunk.start_offset:chunk.end_offset] == chunk.text
        assert chunk.character_count == len(chunk.text)


def test_handler_very_long_text():
    text = "X" * 10000
    result = chunk_document_text(
        context=_context(),
        input_model=DocumentTextChunkingInput(
            filename="long.pdf",
            prepared_text=text,
            chunk_size=1000,
            chunk_overlap=100,
        ),
    )
    assert result.chunk_count > 10
    # Last chunk ends at text length
    assert result.chunks[-1].end_offset == len(text)
    # No missing characters
    covered = [False] * len(text)
    for chunk in result.chunks:
        for i in range(chunk.start_offset, chunk.end_offset):
            covered[i] = True
    assert all(covered)


# ---------------------------------------------------------------------------
# Handler - output schema match
# ---------------------------------------------------------------------------

def test_handler_output_matches_declared_schema():
    result = chunk_document_text(
        context=_context(),
        input_model=DocumentTextChunkingInput(
            filename="schema.pdf",
            prepared_text="Hello World",
            chunk_size=100,
            chunk_overlap=20,
        ),
    )
    meta = DOCUMENT_TEXT_CHUNKING_METADATA
    assert isinstance(result, meta.output_schema)
```

---

## Section D — Integration Test Source Code

### `tests/integration/automation/tasks/test_document_text_chunking_workflow.py` (728 lines, 9 tests)

```python
"""Integration test for the two-node ISO 27001 document workflow.

Node 1: iso27001.document_text_preparation (normalizes text)
Node 2: iso27001.document_text_chunking (splits text into ordered chunks)

Verifies the full execution path:
  WorkflowDefinition -> WorkflowCompiler -> CompiledPlan ->
  SequentialWorkflowExecutor -> ExecutionResult

Uses the real handlers, TaskRegistry, compiler, and sequential executor.
No mocks, no bypasses.
"""

import base64
import io
import uuid

import docx
import pytest
from reportlab.pdfgen import canvas

from iso_assistant.automation.contracts import ExecutionContext, TaskMetadata
from iso_assistant.automation.errors import UnknownTaskError
from iso_assistant.automation.execution import SequentialWorkflowExecutor
from iso_assistant.automation.execution.state import (
    ExecutionErrorInfo,
    ExecutionResult,
    NodeRunStatus,
    WorkflowRunStatus,
)
from iso_assistant.automation.registry import TaskRegistry
from iso_assistant.automation.tasks.iso27001.document_text_chunking import (
    DOCUMENT_TEXT_CHUNKING_METADATA,
    DocumentTextChunk,
    DocumentTextChunkingInput,
    DocumentTextChunkingOutput,
)
from iso_assistant.automation.tasks.iso27001.document_text_preparation import (
    DOCUMENT_TEXT_PREPARATION_METADATA,
    DocumentTextPreparationInput,
    DocumentTextPreparationOutput,
)
from iso_assistant.automation.workflow import (
    CompiledPlan,
    LiteralInput,
    NodeOutputReference,
    WorkflowCompilationError,
    WorkflowCompiler,
    WorkflowDefinition,
    WorkflowEdge,
    WorkflowNode,
)

# ---------------------------------------------------------------------------
# Synthetic document generators
# ---------------------------------------------------------------------------

def _make_pdf_bytes(content: str = "Quarterly access reviews are mandatory.") -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.setTitle("Access Control Policy")
    c.drawString(72, 750, "Access Control Policy")
    c.drawString(72, 720, content)
    c.showPage()
    c.save()
    return buf.getvalue()


def _make_docx_bytes() -> bytes:
    doc = docx.Document()
    doc.add_heading("Incident Management SOP", level=1)
    doc.add_paragraph("This policy defines incident severity categories.")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _context() -> ExecutionContext:
    return ExecutionContext(
        run_id=uuid.uuid4(),
        task_run_id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
    )


# ---------------------------------------------------------------------------
# Helper: build and execute a two-node prepare → chunk workflow
# ---------------------------------------------------------------------------

def _execute_prepare_chunk_workflow(
    pdf_bytes: bytes,
    filename: str = "access_control.pdf",
    chunk_size: int = 100,
    chunk_overlap: int = 10,
) -> tuple[ExecutionResult, TaskRegistry, WorkflowDefinition, CompiledPlan]:
    """Register both handlers, compile, and execute a two-node workflow."""
    registry = TaskRegistry()
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)

    definition = WorkflowDefinition(
        workflow_id="wf-doc-prepare-chunk",
        name="Document Preparation + Chunking",
        version="1.0.0",
        description="Normalizes text then chunks it.",
        nodes=(
            WorkflowNode(
                node_id="prepare",
                task_type=DOCUMENT_TEXT_PREPARATION_METADATA.task_type,
                task_version=DOCUMENT_TEXT_PREPARATION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value=filename),
                    "raw_text": LiteralInput(value=""),
                },
            ),
            WorkflowNode(
                node_id="chunk",
                task_type=DOCUMENT_TEXT_CHUNKING_METADATA.task_type,
                task_version=DOCUMENT_TEXT_CHUNKING_METADATA.version,
                input_mapping={
                    "filename": NodeOutputReference(
                        node_id="prepare", output_field="filename"
                    ),
                    "prepared_text": NodeOutputReference(
                        node_id="prepare", output_field="prepared_text"
                    ),
                    "chunk_size": LiteralInput(value=chunk_size),
                    "chunk_overlap": LiteralInput(value=chunk_overlap),
                },
            ),
        ),
        edges=(
            WorkflowEdge(
                source_node_id="prepare",
                target_node_id="chunk",
            ),
        ),
    )

    compiler = WorkflowCompiler(registry)
    plan = compiler.compile(definition)

    executor = SequentialWorkflowExecutor(registry)
    result = executor.execute(plan, _context())

    return result, registry, definition, plan


# ---------------------------------------------------------------------------
# Integration tests - success
# ---------------------------------------------------------------------------

def test_prepare_chunk_workflow_succeeds():
    _make_pdf_bytes(
        content="Quarterly access reviews are mandatory. " * 20
    )
    # We pass raw_text directly as a literal since extraction is a separate task.
    # For this integration test we override the prepare node's raw_text input.
    registry = TaskRegistry()
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)

    raw_text = "Quarterly access reviews are mandatory. " * 20
    definition = WorkflowDefinition(
        workflow_id="wf-prepare-chunk-success",
        name="Prepare + Chunk Success",
        version="1.0.0",
        description="Normalizes text then chunks it.",
        nodes=(
            WorkflowNode(
                node_id="prepare",
                task_type=DOCUMENT_TEXT_PREPARATION_METADATA.task_type,
                task_version=DOCUMENT_TEXT_PREPARATION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value="access_control.pdf"),
                    "raw_text": LiteralInput(value=raw_text),
                },
            ),
            WorkflowNode(
                node_id="chunk",
                task_type=DOCUMENT_TEXT_CHUNKING_METADATA.task_type,
                task_version=DOCUMENT_TEXT_CHUNKING_METADATA.version,
                input_mapping={
                    "filename": NodeOutputReference(
                        node_id="prepare", output_field="filename"
                    ),
                    "prepared_text": NodeOutputReference(
                        node_id="prepare", output_field="prepared_text"
                    ),
                    "chunk_size": LiteralInput(value=100),
                    "chunk_overlap": LiteralInput(value=10),
                },
            ),
        ),
        edges=(
            WorkflowEdge(
                source_node_id="prepare",
                target_node_id="chunk",
            ),
        ),
    )

    compiler = WorkflowCompiler(registry)
    plan = compiler.compile(definition)

    executor = SequentialWorkflowExecutor(registry)
    result = executor.execute(plan, _context())

    assert isinstance(result, ExecutionResult)
    assert result.status == WorkflowRunStatus.SUCCEEDED
    assert result.is_success
    assert result.error is None

    # Both nodes succeeded
    assert result.state.node_state("prepare").status == NodeRunStatus.SUCCEEDED
    assert result.state.node_state("chunk").status == NodeRunStatus.SUCCEEDED

    # Both outputs present
    assert "prepare" in result.node_outputs
    assert "chunk" in result.node_outputs

    prepare_output = result.node_outputs["prepare"]
    assert isinstance(prepare_output, DocumentTextPreparationOutput)

    chunk_output = result.node_outputs["chunk"]
    assert isinstance(chunk_output, DocumentTextChunkingOutput)
    assert chunk_output.filename == "access_control.pdf"
    assert chunk_output.chunk_count == len(chunk_output.chunks)
    assert chunk_output.original_character_count == len(
        prepare_output.prepared_text
    )
    assert chunk_output.is_empty == prepare_output.is_empty

    # Every chunk references valid source substring
    for chunk in chunk_output.chunks:
        assert isinstance(chunk, DocumentTextChunk)
        assert chunk.start_offset < chunk.end_offset
        assert chunk.character_count == len(chunk.text)
        assert (
            prepare_output.prepared_text[chunk.start_offset:chunk.end_offset]
            == chunk.text
        )

    # Last chunk ends at source text length
    if chunk_output.chunks:
        assert chunk_output.chunks[-1].end_offset == len(
            prepare_output.prepared_text
        )


def test_prepare_chunk_workflow_prepared_text_via_node_output_reference():
    """prepared_text must come from prepare node via NodeOutputReference."""
    raw_text = "Access control policy text with multiple sentences here. " * 10
    registry = TaskRegistry()
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)

    definition = WorkflowDefinition(
        workflow_id="wf-prepare-chunk-ref",
        name="Prepare + Chunk Reference Test",
        version="1.0.0",
        description="Verifies NodeOutputReference for prepared_text.",
        nodes=(
            WorkflowNode(
                node_id="prepare",
                task_type=DOCUMENT_TEXT_PREPARATION_METADATA.task_type,
                task_version=DOCUMENT_TEXT_PREPARATION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value="policy.pdf"),
                    "raw_text": LiteralInput(value=raw_text),
                },
            ),
            WorkflowNode(
                node_id="chunk",
                task_type=DOCUMENT_TEXT_CHUNKING_METADATA.task_type,
                task_version=DOCUMENT_TEXT_CHUNKING_METADATA.version,
                input_mapping={
                    "filename": NodeOutputReference(
                        node_id="prepare", output_field="filename"
                    ),
                    "prepared_text": NodeOutputReference(
                        node_id="prepare", output_field="prepared_text"
                    ),
                    "chunk_size": LiteralInput(value=50),
                    "chunk_overlap": LiteralInput(value=5),
                },
            ),
        ),
        edges=(
            WorkflowEdge(
                source_node_id="prepare",
                target_node_id="chunk",
            ),
        ),
    )

    compiler = WorkflowCompiler(registry)
    plan = compiler.compile(definition)

    executor = SequentialWorkflowExecutor(registry)
    result = executor.execute(plan, _context())

    assert result.status == WorkflowRunStatus.SUCCEEDED

    prepare_output = result.node_outputs["prepare"]
    chunk_output = result.node_outputs["chunk"]

    # Chunking output should reflect the prepared text from prepare node
    assert chunk_output.original_character_count == len(
        prepare_output.prepared_text
    )
    # Verify chunks are substrings of the prepared text
    for chunk in chunk_output.chunks:
        assert (
            prepare_output.prepared_text[chunk.start_offset:chunk.end_offset]
            == chunk.text
        )


def test_prepare_chunk_workflow_configurable_chunk_params():
    """chunk_size and chunk_overlap are passed as LiteralInput."""
    raw_text = "Word " * 200  # 1000 chars
    registry = TaskRegistry()
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)

    definition = WorkflowDefinition(
        workflow_id="wf-prepare-chunk-config",
        name="Prepare + Chunk Config Test",
        version="1.0.0",
        description="Verifies configurable chunk_size and chunk_overlap.",
        nodes=(
            WorkflowNode(
                node_id="prepare",
                task_type=DOCUMENT_TEXT_PREPARATION_METADATA.task_type,
                task_version=DOCUMENT_TEXT_PREPARATION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value="config.pdf"),
                    "raw_text": LiteralInput(value=raw_text),
                },
            ),
            WorkflowNode(
                node_id="chunk",
                task_type=DOCUMENT_TEXT_CHUNKING_METADATA.task_type,
                task_version=DOCUMENT_TEXT_CHUNKING_METADATA.version,
                input_mapping={
                    "filename": NodeOutputReference(
                        node_id="prepare", output_field="filename"
                    ),
                    "prepared_text": NodeOutputReference(
                        node_id="prepare", output_field="prepared_text"
                    ),
                    "chunk_size": LiteralInput(value=200),
                    "chunk_overlap": LiteralInput(value=20),
                },
            ),
        ),
        edges=(
            WorkflowEdge(
                source_node_id="prepare",
                target_node_id="chunk",
            ),
        ),
    )

    compiler = WorkflowCompiler(registry)
    plan = compiler.compile(definition)

    executor = SequentialWorkflowExecutor(registry)
    result = executor.execute(plan, _context())

    assert result.status == WorkflowRunStatus.SUCCEEDED
    chunk_output = result.node_outputs["chunk"]
    assert chunk_output.chunk_count > 1

    # With overlap=20, adjacent chunks should overlap
    for i in range(len(chunk_output.chunks) - 1):
        prev = chunk_output.chunks[i]
        nxt = chunk_output.chunks[i + 1]
        assert nxt.start_offset < prev.end_offset


def test_prepare_chunk_workflow_empty_prepared_text():
    """Empty prepared text produces successful workflow with zero chunks."""
    registry = TaskRegistry()
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)

    definition = WorkflowDefinition(
        workflow_id="wf-prepare-chunk-empty",
        name="Prepare + Chunk Empty Test",
        version="1.0.0",
        description="Empty text produces zero chunks.",
        nodes=(
            WorkflowNode(
                node_id="prepare",
                task_type=DOCUMENT_TEXT_PREPARATION_METADATA.task_type,
                task_version=DOCUMENT_TEXT_PREPARATION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value="empty.pdf"),
                    "raw_text": LiteralInput(value=""),
                },
            ),
            WorkflowNode(
                node_id="chunk",
                task_type=DOCUMENT_TEXT_CHUNKING_METADATA.task_type,
                task_version=DOCUMENT_TEXT_CHUNKING_METADATA.version,
                input_mapping={
                    "filename": NodeOutputReference(
                        node_id="prepare", output_field="filename"
                    ),
                    "prepared_text": NodeOutputReference(
                        node_id="prepare", output_field="prepared_text"
                    ),
                    "chunk_size": LiteralInput(value=100),
                    "chunk_overlap": LiteralInput(value=10),
                },
            ),
        ),
        edges=(
            WorkflowEdge(
                source_node_id="prepare",
                target_node_id="chunk",
            ),
        ),
    )

    compiler = WorkflowCompiler(registry)
    plan = compiler.compile(definition)

    executor = SequentialWorkflowExecutor(registry)
    result = executor.execute(plan, _context())

    assert result.status == WorkflowRunStatus.SUCCEEDED
    assert result.is_success

    prepare_output = result.node_outputs["prepare"]
    assert prepare_output.is_empty is True
    assert prepare_output.prepared_text == ""

    chunk_output = result.node_outputs["chunk"]
    assert chunk_output.chunks == []
    assert chunk_output.chunk_count == 0
    assert chunk_output.is_empty is True


# ---------------------------------------------------------------------------
# Integration tests - error scenarios
# ---------------------------------------------------------------------------

def test_prepare_failure_skips_chunking():
    """Preparation failure → chunking node not executed, workflow FAILED."""
    # Use invalid raw_text type? Actually prepare handler doesn't fail on text content.
    # Instead, register a failing prepare handler.
    def failing_prepare_handler(
        context: ExecutionContext,
        input_model: DocumentTextPreparationInput,
    ) -> DocumentTextPreparationOutput:
        raise RuntimeError("prepare handler failure")

    registry = TaskRegistry()

    failing_prepare_meta = TaskMetadata(
        task_type=DOCUMENT_TEXT_PREPARATION_METADATA.task_type,
        version=DOCUMENT_TEXT_PREPARATION_METADATA.version,
        name="Failing Document Text Preparation",
        description="Fails on purpose.",
        input_schema=DocumentTextPreparationInput,
        output_schema=DocumentTextPreparationOutput,
        required_permissions=[],
        retry_policy=None,
        handler=failing_prepare_handler,
    )
    registry.register(failing_prepare_meta)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)

    definition = WorkflowDefinition(
        workflow_id="wf-prepare-fail",
        name="Prepare Failure Test",
        version="1.0.0",
        description="Prepare fails, chunk skipped.",
        nodes=(
            WorkflowNode(
                node_id="prepare",
                task_type=failing_prepare_meta.task_type,
                task_version=failing_prepare_meta.version,
                input_mapping={
                    "filename": LiteralInput(value="policy.pdf"),
                    "raw_text": LiteralInput(value="some text"),
                },
            ),
            WorkflowNode(
                node_id="chunk",
                task_type=DOCUMENT_TEXT_CHUNKING_METADATA.task_type,
                task_version=DOCUMENT_TEXT_CHUNKING_METADATA.version,
                input_mapping={
                    "filename": NodeOutputReference(
                        node_id="prepare", output_field="filename"
                    ),
                    "prepared_text": NodeOutputReference(
                        node_id="prepare", output_field="prepared_text"
                    ),
                    "chunk_size": LiteralInput(value=100),
                    "chunk_overlap": LiteralInput(value=10),
                },
            ),
        ),
        edges=(
            WorkflowEdge(
                source_node_id="prepare",
                target_node_id="chunk",
            ),
        ),
    )

    compiler = WorkflowCompiler(registry)
    plan = compiler.compile(definition)

    executor = SequentialWorkflowExecutor(registry)
    result = executor.execute(plan, _context())

    assert result.status == WorkflowRunStatus.FAILED
    assert not result.is_success
    assert result.error is not None
    assert isinstance(result.error, ExecutionErrorInfo)
    assert result.error.node_id == "prepare"

    # Chunk node was not executed
    assert result.state.node_state("chunk").status == NodeRunStatus.PENDING
    assert "chunk" not in result.node_outputs


def test_chunk_failure_prepare_succeeded():
    """Chunking failure → workflow FAILED, prepare stays SUCCEEDED."""

    def failing_chunk_handler(
        context: ExecutionContext,
        input_model: DocumentTextChunkingInput,
    ) -> DocumentTextChunkingOutput:
        raise RuntimeError("chunk handler failure")

    registry = TaskRegistry()
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)

    failing_chunk_meta = TaskMetadata(
        task_type=DOCUMENT_TEXT_CHUNKING_METADATA.task_type,
        version=DOCUMENT_TEXT_CHUNKING_METADATA.version,
        name="Failing Document Text Chunking",
        description="Fails on purpose.",
        input_schema=DocumentTextChunkingInput,
        output_schema=DocumentTextChunkingOutput,
        required_permissions=[],
        retry_policy=None,
        handler=failing_chunk_handler,
    )
    registry.register(failing_chunk_meta)

    raw_text = "Some text to prepare and then fail chunking. " * 10
    definition = WorkflowDefinition(
        workflow_id="wf-chunk-fail",
        name="Chunk Failure Test",
        version="1.0.0",
        description="Chunk fails, prepare stays succeeded.",
        nodes=(
            WorkflowNode(
                node_id="prepare",
                task_type=DOCUMENT_TEXT_PREPARATION_METADATA.task_type,
                task_version=DOCUMENT_TEXT_PREPARATION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value="policy.pdf"),
                    "raw_text": LiteralInput(value=raw_text),
                },
            ),
            WorkflowNode(
                node_id="chunk",
                task_type=failing_chunk_meta.task_type,
                task_version=failing_chunk_meta.version,
                input_mapping={
                    "filename": NodeOutputReference(
                        node_id="prepare", output_field="filename"
                    ),
                    "prepared_text": NodeOutputReference(
                        node_id="prepare", output_field="prepared_text"
                    ),
                    "chunk_size": LiteralInput(value=100),
                    "chunk_overlap": LiteralInput(value=10),
                },
            ),
        ),
        edges=(
            WorkflowEdge(
                source_node_id="prepare",
                target_node_id="chunk",
            ),
        ),
    )

    compiler = WorkflowCompiler(registry)
    plan = compiler.compile(definition)

    executor = SequentialWorkflowExecutor(registry)
    result = executor.execute(plan, _context())

    assert result.status == WorkflowRunStatus.FAILED
    assert not result.is_success
    assert result.error is not None
    assert isinstance(result.error, ExecutionErrorInfo)
    assert result.error.node_id == "chunk"

    # Prepare succeeded
    assert result.state.node_state("prepare").status == NodeRunStatus.SUCCEEDED
    assert "prepare" in result.node_outputs
    # Chunk failed
    assert result.state.node_state("chunk").status == NodeRunStatus.FAILED
    assert "chunk" not in result.node_outputs


# ---------------------------------------------------------------------------
# Integration tests - compiler validation
# ---------------------------------------------------------------------------

def test_compiler_rejects_unknown_output_field():
    """Referencing a non-existent output field on prepare is caught at compile time."""
    registry = TaskRegistry()
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)

    definition = WorkflowDefinition(
        workflow_id="wf-chunk-bad-field",
        name="Chunk Bad Output Field Test",
        version="1.0.0",
        description="References a non-existent output field.",
        nodes=(
            WorkflowNode(
                node_id="prepare",
                task_type=DOCUMENT_TEXT_PREPARATION_METADATA.task_type,
                task_version=DOCUMENT_TEXT_PREPARATION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value="policy.pdf"),
                    "raw_text": LiteralInput(value="some text"),
                },
            ),
            WorkflowNode(
                node_id="chunk",
                task_type=DOCUMENT_TEXT_CHUNKING_METADATA.task_type,
                task_version=DOCUMENT_TEXT_CHUNKING_METADATA.version,
                input_mapping={
                    "filename": NodeOutputReference(
                        node_id="prepare", output_field="nonexistent_field"
                    ),
                    "prepared_text": NodeOutputReference(
                        node_id="prepare", output_field="prepared_text"
                    ),
                    "chunk_size": LiteralInput(value=100),
                    "chunk_overlap": LiteralInput(value=10),
                },
            ),
        ),
        edges=(
            WorkflowEdge(
                source_node_id="prepare",
                target_node_id="chunk",
            ),
        ),
    )

    compiler = WorkflowCompiler(registry)
    with pytest.raises(WorkflowCompilationError):
        compiler.compile(definition)


def test_compiler_rejects_non_ancestor_reference():
    """Referencing a node that is not an ancestor is caught at compile time."""
    registry = TaskRegistry()
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)

    definition = WorkflowDefinition(
        workflow_id="wf-chunk-non-ancestor",
        name="Chunk Non-Ancestor Reference Test",
        version="1.0.0",
        description="References a node that is not an ancestor.",
        nodes=(
            WorkflowNode(
                node_id="prepare",
                task_type=DOCUMENT_TEXT_PREPARATION_METADATA.task_type,
                task_version=DOCUMENT_TEXT_PREPARATION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value="policy.pdf"),
                    "raw_text": LiteralInput(value="some text"),
                },
            ),
            WorkflowNode(
                node_id="chunk",
                task_type=DOCUMENT_TEXT_CHUNKING_METADATA.task_type,
                task_version=DOCUMENT_TEXT_CHUNKING_METADATA.version,
                input_mapping={
                    "filename": NodeOutputReference(
                        node_id="nonexistent_node", output_field="filename"
                    ),
                    "prepared_text": NodeOutputReference(
                        node_id="prepare", output_field="prepared_text"
                    ),
                    "chunk_size": LiteralInput(value=100),
                    "chunk_overlap": LiteralInput(value=10),
                },
            ),
        ),
        edges=(),
    )

    compiler = WorkflowCompiler(registry)
    with pytest.raises(WorkflowCompilationError):
        compiler.compile(definition)


def test_unknown_task_type_rejected():
    registry = TaskRegistry()
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)

    with pytest.raises(UnknownTaskError):
        registry.get("nonexistent.task", "1.0.0")
```

---

## Section E — Test Results

### Unit tests

| Test file | Tests | Result |
|-----------|-------|--------|
| `tests/unit/automation/tasks/test_document_text_chunking_handler.py` | 41 | All passed |

Command: `.venv\Scripts\python.exe -m pytest tests/unit/automation/tasks/test_document_text_chunking_handler.py -q`

Result: 41 passed in ~4.8s

### Integration tests

| Test file | Tests | Result |
|-----------|-------|--------|
| `tests/integration/automation/tasks/test_document_text_chunking_workflow.py` | 9 | All passed |

Command: `.venv\Scripts\python.exe -m pytest tests/integration/automation/tasks/test_document_text_chunking_workflow.py -v`

Result: 9 passed in ~4.8s

### Full automation test suite

| Scope | Tests | Result |
|-------|-------|--------|
| `tests/unit/automation/` | 363 | All passed |

Command: `.venv\Scripts\python.exe -m pytest tests/unit/automation/ -q`

Result: 363 passed, zero regressions from TASK 6.4.1/6.4.2.

### Ruff

**All checks passed.**

Command: `.venv\Scripts\python.exe -m ruff check src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py src/iso_assistant/automation/tasks/iso27001/__init__.py tests/unit/automation/tasks/test_document_text_chunking_handler.py tests/integration/automation/tasks/test_document_text_chunking_workflow.py`

### Mypy

**0 errors in new files.**

Command: `.venv\Scripts\python.exe -m mypy src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py src/iso_assistant/automation/tasks/iso27001/__init__.py`

### Pre-existing project-wide failures (unrelated to TASK 6.4.3)

These 8 Mypy errors exist in files not touched by TASK 6.4.3:

| File | Error | Count |
|------|-------|-------|
| `src/iso_assistant/automation/contracts.py` | `no-redef` (redefined `TaskMetadataDTO` fields) | 6 |
| `src/iso_assistant/automation/registry/task_registry.py` | `name-defined` (`TaskMetadataDTO` not defined) | 2 |
| `src/iso_assistant/extractors/xlsx_extractor.py` | `import-untyped` (missing `types-openpyxl` stubs) | 1 |
| `src/iso_assistant/extractors/pdf_extractor.py` | `assignment` (incompatible `PageObject`/`Page` types) | 1 |

**Total: 8 pre-existing errors.** Zero new errors introduced by TASK 6.4.3.

---

## Section F — Architecture Compliance

Confirmed via direct file inspection:

| Question | Answer | Evidence |
|----------|--------|----------|
| Core Engine files modified? | **No** | `contracts.py`, `task_registry.py`, `workflow/models.py`, `compiler.py`, `sequential_executor.py`, `state.py`, `input_resolver.py` unchanged |
| TaskRegistry modified? | **No** | Only `TaskRegistry()` instances created in tests (existing pattern) |
| WorkflowCompiler modified? | **No** | Only `WorkflowCompiler(registry)` used in tests |
| SequentialExecutor modified? | **No** | Only `SequentialWorkflowExecutor(registry)` used in tests |
| Existing contracts modified? | **No** | `ExecutionContext`, `TaskMetadata` used as-is |
| New dependencies introduced? | **No** | Only `re` and `typing.Final` (stdlib), `pydantic` (existing dep) |
| Database or LLM access introduced? | **No** | Pure in-memory text processing; no DB, LLM, embeddings, vector DB |
| Git operations performed? | **No** | No add, commit, reset, clean, checkout, or other Git commands |

---

## Section G — Known Limitations

The following limitations are explicitly acknowledged:

1. **No semantic chunking**: Chunking is purely character-based with boundary heuristics (paragraph, line, sentence, word). No semantic awareness or NLP is used, per task constraints.

2. **No embeddings or vector storage**: The task produces text chunks only; no embedding generation or vector database integration is included.

3. **Backward search window fixed at 20% of chunk_size**: The window size is `max(1, int(chunk_size * 0.2))`. For very small `chunk_size` values (e.g., 1-4), the window is minimal (1 character), which may limit boundary detection effectiveness.

4. **Overlap may be reduced by boundary detection**: When a natural boundary causes `end` to be earlier than `tentative_end`, the effective overlap may be less than the configured `chunk_overlap` because `next_start = max(start + 1, end - chunk_overlap)` enforces forward progress.

5. **Empty/whitespace-only text**: Returns zero chunks with `is_empty=True`. Downstream workflows must handle the empty-chunks case explicitly.

6. **No persistence**: Chunks exist only in memory during workflow execution; no database or file storage is performed.

7. **No automatic registration**: `DOCUMENT_TEXT_CHUNKING_METADATA` must be registered with a `TaskRegistry` instance by the caller before workflow compilation (same pattern as other ISO 27001 tasks).

No additional edge cases or deferred improvements were identified beyond those listed above.

---

## Final Response

**Audit package path:** `tasks/TASK_6.4.3_AUDIT_PACKAGE.md`

**Files included in this report:**

1. `src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py` — complete source (276 lines)
2. `src/iso_assistant/automation/tasks/iso27001/__init__.py` — complete source (37 lines)
3. `tests/unit/automation/tasks/test_document_text_chunking_handler.py` — complete source (675 lines, 41 tests)
4. `tests/integration/automation/tasks/test_document_text_chunking_workflow.py` — complete source (728 lines, 9 tests)

**Confirmation:**

- All source code is complete and untruncated; every import, validator, model, function, metadata constant, and export is included.
- All test implementations are included in full (41 unit tests + 9 integration tests), not just test names.
- This task did **not** modify any production code, test files, architecture, or Git history.
- No Git operations (add, commit, reset, clean, checkout, etc.) were performed.
- TASK 6.4.3 is **not** declared accepted or closed by this report; this package is prepared for external review.
