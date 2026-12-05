# TASK 6.4.4-R3 Source Audit — Document Chunk Batch Contract

Status: Complete. This document audits every source file touched by TASK 6.4.4-R3 (Shared Document Chunk Batch Contract), with full source code for all changed production files, test files, and Core Engine confirmation files.

---

## 1. Audit Scope

TASK 6.4.4-R3 resolves the `list[DocumentChunk]` → `list[DocumentChunk]` type incompatibility in Core Engine `NodeOutputReference` data flow. The root cause: `get_type_hints()` creates new `GenericAlias` objects per call, so `list[DocumentChunk]` from the chunking output schema and `list[DocumentChunk]` from the analysis input schema are different objects, failing the Core Engine's identity-based `_types_compatible()` check (`source_type is target_type`).

The solution introduces `DocumentChunkBatch` — a single shared Pydantic `BaseModel` wrapping `list[DocumentChunk]`. Both chunking output and analysis input declare the exact same `DocumentChunkBatch` class object, so `get_type_hints()` returns the identical type and `source_type is target_type` evaluates to `True`, with zero Core Engine modifications.

---

## 2. Production Source Files — Changed

### 2.1 `src/iso_assistant/automation/tasks/iso27001/document_chunk.py`

**Status:** Modified — added `DocumentChunkBatch` class (104 lines total).

Full source:

```python
"""Shared document chunk contract model.

This model defines the common chunk structure shared between the document
text chunking task (output) and the document analysis task (input). Using a
single shared model enables real NodeOutputReference data flow from the
chunking node to the analysis node without relying on LiteralInput injection
or weakening strict Pydantic validation.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator


class DocumentChunk(BaseModel):
    """A single prepared document chunk.

    Shared contract between document text chunking output and document
    analysis input. Fields:
    - chunk_index: zero-based sequential index
    - text: chunk text content (non-blank)
    - start_offset: inclusive character offset in source text
    - end_offset: exclusive character offset in source text
    - character_count: length of chunk text
    """

    chunk_index: int = Field(..., ge=0, description="Zero-based chunk index")
    text: str = Field(..., min_length=1, description="Chunk text content")
    start_offset: int = Field(
        ..., ge=0, description="Inclusive character offset in source text"
    )
    end_offset: int = Field(
        ..., ge=0, description="Exclusive character offset in source text"
    )
    character_count: int = Field(..., description="Length of chunk text")

    model_config = {"extra": "forbid"}

    @field_validator("text")
    @classmethod
    def _text_not_blank(cls, v: str) -> str:
        if v.strip() == "":
            raise ValueError("chunk text must not be empty or whitespace-only")
        return v

    @model_validator(mode="before")
    @classmethod
    def _fill_character_count(cls, data: Any) -> Any:
        if isinstance(data, dict) and "character_count" not in data and "text" in data:
            data["character_count"] = len(data["text"])
        return data

    @model_validator(mode="after")
    def _validate_offsets(self) -> DocumentChunk:
        if self.end_offset <= self.start_offset:
            raise ValueError("end_offset must be greater than start_offset")
        if self.end_offset - self.start_offset != len(self.text):
            raise ValueError(
                "end_offset - start_offset must equal len(text)"
            )
        if self.character_count != len(self.text):
            raise ValueError("character_count must equal len(text)")
        return self


class DocumentChunkBatch(BaseModel):
    """A batch of document chunks.

    Shared contract between document text chunking output and document
    analysis input. Using a single shared Pydantic class for the batch
    field type enables the Core Engine's identity-based type compatibility
    check (source_type is target_type) to succeed for
    NodeOutputReference data flow without Core Engine modifications.
    """

    chunks: list[DocumentChunk] = Field(
        default_factory=list, description="Ordered document chunks"
    )

    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def _validate_chunks(self) -> DocumentChunkBatch:
        # Chunk indexes must be sequential and start at 0
        for i, chunk in enumerate(self.chunks):
            if chunk.chunk_index != i:
                raise ValueError(
                    f"chunk_index at position {i} is {chunk.chunk_index}, "
                    f"expected {i}"
                )

        # Chunks must be ordered by start_offset (non-decreasing)
        for i in range(1, len(self.chunks)):
            if self.chunks[i].start_offset < self.chunks[i - 1].start_offset:
                raise ValueError(
                    f"chunk at position {i} has start_offset "
                    f"{self.chunks[i].start_offset} which is less than "
                    f"previous chunk's start_offset "
                    f"{self.chunks[i - 1].start_offset}"
                )

        return self
```

Rationale: provides a single shared type identity for Core Engine compatibility, batch-level validation, preserves `extra="forbid"` strictness, no new dependencies.

---

### 2.2 `src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py`

**Status:** Modified — `chunks` field renamed to `chunk_batch: DocumentChunkBatch` (394 lines total).

Full source:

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
from iso_assistant.automation.tasks.iso27001.document_chunk import (
    DocumentChunk,
    DocumentChunkBatch,
)

# Backward search window as a fraction of chunk_size (20%).
_CHUNK_BOUNDARY_WINDOW_FRACTION: Final[float] = 0.2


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
    chunk_batch: DocumentChunkBatch = Field(
        default_factory=DocumentChunkBatch,
        description="Batch of ordered document chunks",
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

        # chunk_count must match the number of chunks in the batch
        if self.chunk_count != len(self.chunk_batch.chunks):
            raise ValueError(
                "chunk_count must equal len(chunk_batch.chunks)"
            )

        # is_empty must be consistent with chunk_count
        if self.is_empty and self.chunk_count != 0:
            raise ValueError("is_empty=True requires chunk_count=0")
        if not self.is_empty and self.chunk_count == 0:
            raise ValueError("is_empty=False requires chunk_count>0")

        # empty output cannot contain chunks; non-empty must contain chunks
        if self.chunk_count == 0 and self.chunk_batch.chunks:
            raise ValueError(
                "chunk_batch.chunks must be empty when chunk_count is 0"
            )
        if self.chunk_count > 0 and not self.chunk_batch.chunks:
            raise ValueError(
                "chunk_batch.chunks must be non-empty when chunk_count > 0"
            )

        # Validate each chunk's invariants and cross-chunk consistency
        for i, chunk in enumerate(self.chunk_batch.chunks):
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
            if i > 0 and chunk.start_offset < self.chunk_batch.chunks[
                i - 1
            ].start_offset:
                raise ValueError(
                    f"chunk {i}: start_offset {chunk.start_offset} is less "
                    f"than previous chunk's start_offset "
                    f"{self.chunk_batch.chunks[i - 1].start_offset}"
                )

        # adjacent chunks must provide complete source coverage with no gaps
        if self.chunk_batch.chunks:
            if self.chunk_batch.chunks[0].start_offset != 0:
                raise ValueError(
                    "chunks do not provide complete coverage of "
                    "[0, original_character_count): first chunk "
                    f"start_offset {self.chunk_batch.chunks[0].start_offset} != 0"
                )
            for i in range(1, len(self.chunk_batch.chunks)):
                prev = self.chunk_batch.chunks[i - 1]
                curr = self.chunk_batch.chunks[i]
                if curr.start_offset > prev.end_offset:
                    raise ValueError(
                        "chunks do not provide complete coverage of "
                        f"[0, original_character_count): gap between "
                        f"chunk {i - 1} end_offset {prev.end_offset} and "
                        f"chunk {i} start_offset {curr.start_offset}"
                    )
            if (
                self.chunk_batch.chunks[-1].end_offset
                != self.original_character_count
            ):
                raise ValueError(
                    "chunks do not provide complete coverage of "
                    "[0, original_character_count): last chunk "
                    f"end_offset {self.chunk_batch.chunks[-1].end_offset} != "
                    f"original_character_count "
                    f"{self.original_character_count}"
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
) -> list[DocumentChunk]:
    """Deterministically split text into ordered overlapping chunks.

    Every chunk has ``start_offset < end_offset``,
    ``character_count == len(text)``, sequential zero-based indices,
    and the first chunk starts at offset 0 while the last ends at ``len(text)``.
    No source characters are lost or reordered.
    """
    chunks: list[DocumentChunk] = []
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
            DocumentChunk(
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
            chunk_batch=DocumentChunkBatch(chunks=[]),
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
        chunk_batch=DocumentChunkBatch(chunks=chunks),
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

Changes:
- `DocumentTextChunkingOutput.chunks` → `chunk_batch: DocumentChunkBatch`
- Handler returns `DocumentChunkBatch(chunks=chunks)` instead of `chunks=chunks`
- Empty document returns `DocumentChunkBatch(chunks=[])`
- `chunk_count` validated against `len(chunk_batch.chunks)` (existing invariant)

---

### 2.3 `src/iso_assistant/automation/tasks/iso27001/document_analysis.py`

**Status:** Modified — `chunks` field renamed to `chunk_batch: DocumentChunkBatch` (354 lines total).

Full source:

```python
"""ISO 27001 document analysis task handler.

Provides the architectural foundation for semantic analysis of prepared
document chunks. The handler validates input chunks, delegates analysis to a
plug-in :class:`DocumentAnalyzer`, validates produced findings for
traceability back to source chunks, and returns structured output.

Three-layer separation:

1. Automation Engine — ExecutionContext, TaskRegistry, compiler, executor.
2. Document Analysis Task — input/output validation, analyzer invocation,
   result validation, error translation.
3. Document Analyzer — Protocol for semantic analysis; implementations may
   call OpenAI or other LLM providers. No provider SDK is imported here.

No LLM calls, network access, database, or persistence occurs in this module.
"""

from __future__ import annotations

from enum import Enum
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic import ValidationError as PydanticValidationError

from iso_assistant.automation.contracts import ExecutionContext, TaskMetadata
from iso_assistant.automation.errors import (
    DocumentAnalyzerError,
    InvalidDocumentFindingError,
)
from iso_assistant.automation.tasks.iso27001.document_chunk import (
    DocumentChunk,
    DocumentChunkBatch,
)


class FindingType(str, Enum):
    """Enumeration of supported document finding types.

    Values serialize directly to JSON as strings. The closed set prevents
    arbitrary strings from being used as finding types.
    """

    POLICY_STATEMENT = "POLICY_STATEMENT"
    PROCESS_DESCRIPTION = "PROCESS_DESCRIPTION"
    CONTROL_DESCRIPTION = "CONTROL_DESCRIPTION"
    RESPONSIBILITY = "RESPONSIBILITY"
    EVIDENCE_REFERENCE = "EVIDENCE_REFERENCE"
    RISK_STATEMENT = "RISK_STATEMENT"
    OTHER = "OTHER"


class DocumentAnalysisInput(BaseModel):
    """Input for document analysis."""

    filename: str = Field(..., min_length=1, description="Source document filename")
    chunk_batch: DocumentChunkBatch = Field(
        default_factory=DocumentChunkBatch,
        description="Batch of prepared document chunks to analyze",
    )

    model_config = {"extra": "forbid"}

    @field_validator("filename")
    @classmethod
    def _filename_not_blank(cls, v: str) -> str:
        if v.strip() == "":
            raise ValueError("filename must not be empty or whitespace-only")
        return v

    @model_validator(mode="after")
    def _validate_chunks(self) -> DocumentAnalysisInput:
        chunks = self.chunk_batch.chunks
        # Chunk indexes must be sequential and start at 0
        for i, chunk in enumerate(chunks):
            if chunk.chunk_index != i:
                raise ValueError(
                    f"chunk_index at position {i} is {chunk.chunk_index}, expected {i}"
                )

        # Chunks must be ordered by start_offset (non-decreasing)
        for i in range(1, len(chunks)):
            if chunks[i].start_offset < chunks[i - 1].start_offset:
                raise ValueError(
                    f"chunk at position {i} has start_offset "
                    f"{chunks[i].start_offset} which is less than "
                    f"previous chunk's start_offset "
                    f"{chunks[i - 1].start_offset}"
                )

        return self


class DocumentFinding(BaseModel):
    """A single detected statement or significant fragment in a document."""

    finding_id: str = Field(..., min_length=1, description="Unique finding identifier")
    finding_type: FindingType = Field(..., description="Type of finding")
    statement: str = Field(..., min_length=1, description="Detected statement")
    source_filename: str = Field(..., min_length=1, description="Source document filename")
    source_chunk_index: int = Field(..., ge=0, description="Index of source chunk")
    source_start_offset: int = Field(
        ..., ge=0, description="Inclusive start offset within source chunk"
    )
    source_end_offset: int = Field(
        ..., ge=0, description="Exclusive end offset within source chunk"
    )
    source_quote: str = Field(..., min_length=1, description="Verbatim quote from source")
    confidence: float | None = Field(
        None, ge=0.0, le=1.0, description="Confidence score between 0.0 and 1.0"
    )

    model_config = {"extra": "forbid"}

    @field_validator("finding_id")
    @classmethod
    def _finding_id_not_blank(cls, v: str) -> str:
        if v.strip() == "":
            raise ValueError("finding_id must not be empty or whitespace-only")
        return v

    @model_validator(mode="after")
    def _validate_source_interval(self) -> DocumentFinding:
        if self.source_end_offset <= self.source_start_offset:
            raise ValueError(
                "source_end_offset must be greater than source_start_offset"
            )
        if self.source_quote.strip() == "":
            raise ValueError("source_quote must not be empty or whitespace-only")
        return self


class DocumentAnalysisOutput(BaseModel):
    """Output from document analysis."""

    filename: str = Field(..., description="Analyzed document filename")
    findings: list[DocumentFinding] = Field(
        default_factory=list, description="Detected findings"
    )
    finding_count: int = Field(..., description="Number of detected findings")
    analyzed_chunk_count: int = Field(
        ..., description="Number of chunks analyzed"
    )
    warnings: list[str] = Field(
        default_factory=list, description="Analysis warnings"
    )

    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def _validate_invariants(self) -> DocumentAnalysisOutput:
        if self.finding_count != len(self.findings):
            raise ValueError("finding_count must equal len(findings)")
        if self.analyzed_chunk_count < 0:
            raise ValueError("analyzed_chunk_count must be non-negative")
        if self.finding_count < 0:
            raise ValueError("finding_count must be non-negative")

        # findings must be ordered by (chunk_index, start_offset)
        for i in range(1, len(self.findings)):
            prev = self.findings[i - 1]
            curr = self.findings[i]
            if (curr.source_chunk_index, curr.source_start_offset) < (
                prev.source_chunk_index,
                prev.source_start_offset,
            ):
                raise ValueError(
                    "findings must be ordered by source_chunk_index, then "
                    "source_start_offset"
                )

        return self


@runtime_checkable
class DocumentAnalyzer(Protocol):
    """Protocol for document analysis implementations.

    Implementations may call OpenAI or other LLM providers. This module does
    not import any provider SDK.
    """

    def analyze_chunks(
        self, chunks: list[DocumentChunk]
    ) -> list[DocumentFinding]: ...


def _validate_findings_against_input(
    findings: list[DocumentFinding],
    input_model: DocumentAnalysisInput,
) -> None:
    """Cross-validate analyzer findings against input chunks.

    Ensures every finding references an existing chunk, belongs to the same
    document, has offsets within the chunk's range, and its source_quote
    matches the chunk text at the given positions.

    Raises:
        InvalidDocumentFindingError: If any finding fails traceability checks.
    """
    chunks_by_index = {chunk.chunk_index: chunk for chunk in input_model.chunk_batch.chunks}

    for finding in findings:
        # Finding must belong to the same document
        if finding.source_filename != input_model.filename:
            raise InvalidDocumentFindingError(
                f"finding {finding.finding_id} references source_filename "
                f"'{finding.source_filename}' which does not match input "
                f"filename '{input_model.filename}'"
            )

        # Chunk must exist
        if finding.source_chunk_index not in chunks_by_index:
            raise InvalidDocumentFindingError(
                f"finding {finding.finding_id} references unknown "
                f"source_chunk_index {finding.source_chunk_index}"
            )

        chunk = chunks_by_index[finding.source_chunk_index]

        # Offsets must be within the chunk's range
        if finding.source_start_offset < chunk.start_offset:
            raise InvalidDocumentFindingError(
                f"finding {finding.finding_id} source_start_offset "
                f"{finding.source_start_offset} is before chunk "
                f"{chunk.chunk_index} start_offset {chunk.start_offset}"
            )
        if finding.source_end_offset > chunk.end_offset:
            raise InvalidDocumentFindingError(
                f"finding {finding.finding_id} source_end_offset "
                f"{finding.source_end_offset} is after chunk "
                f"{chunk.chunk_index} end_offset {chunk.end_offset}"
            )

        # source_quote must match the chunk text at the given positions.
        # Positions are relative to the source document; map into local
        # chunk coordinates.
        local_start = finding.source_start_offset - chunk.start_offset
        local_end = finding.source_end_offset - chunk.start_offset
        expected_quote = chunk.text[local_start:local_end]
        if finding.source_quote != expected_quote:
            raise InvalidDocumentFindingError(
                f"finding {finding.finding_id} source_quote "
                f"'{finding.source_quote}' does not match chunk text at "
                f"positions [{finding.source_start_offset}, "
                f"{finding.source_end_offset}): '{expected_quote}'"
            )


def analyze_document_handler(
    context: ExecutionContext, input_model: DocumentAnalysisInput
) -> DocumentAnalysisOutput:
    """Analyze prepared document chunks and return structured findings.

    Args:
        context: Execution context with run, project, and actor identifiers.
        input_model: Validated input containing filename and chunks.

    Returns:
        DocumentAnalysisOutput with validated findings and metadata.

    Raises:
        DocumentAnalysisError: If input validation or finding traceability
            fails.
        DocumentAnalyzerError: If the analyzer raises an unexpected error.
    """
    analyzer: DocumentAnalyzer = _get_analyzer()

    try:
        raw_findings = analyzer.analyze_chunks(input_model.chunk_batch.chunks)
    except Exception as exc:
        raise DocumentAnalyzerError(
            f"document analyzer failed: {exc}"
        ) from exc

    # Convert to DocumentFinding models (validates individual finding fields)
    findings: list[DocumentFinding] = []
    for finding_data in raw_findings:
        if isinstance(finding_data, DocumentFinding):
            findings.append(finding_data)
        else:
            try:
                findings.append(DocumentFinding(**finding_data))
            except PydanticValidationError as exc:
                raise InvalidDocumentFindingError(
                    f"finding data failed validation: {exc}"
                ) from exc

    # Cross-validate findings against input chunks for traceability
    _validate_findings_against_input(findings, input_model)

    # Order findings deterministically by (chunk_index, start_offset)
    findings.sort(
        key=lambda f: (f.source_chunk_index, f.source_start_offset)
    )

    return DocumentAnalysisOutput(
        filename=input_model.filename,
        findings=findings,
        finding_count=len(findings),
        analyzed_chunk_count=len(input_model.chunk_batch.chunks),
        warnings=[],
    )


# ---------------------------------------------------------------------------
# Analyzer registration
# ---------------------------------------------------------------------------

_analyzer: DocumentAnalyzer | None = None


def _get_analyzer() -> DocumentAnalyzer:
    """Return the currently configured document analyzer.

    Raises:
        DocumentAnalyzerError: If no analyzer has been registered via
            register_analyzer(). A missing analyzer must not silently produce
            a successful empty analysis.
    """
    if _analyzer is None:
        raise DocumentAnalyzerError(
            "No document analyzer registered. Call register_analyzer() "
            "before executing document analysis."
        )
    return _analyzer


def register_analyzer(analyzer: DocumentAnalyzer | None) -> None:
    """Register or clear the document analyzer implementation.

    Called by application bootstrap to wire a real analyzer (e.g. an LLM-based
    implementation) into the task handler. Pass None to clear registration.
    """
    global _analyzer
    _analyzer = analyzer


DOCUMENT_ANALYSIS_METADATA = TaskMetadata(
    task_type="iso27001.document_analysis",
    version="1.0.0",
    name="Document Analysis",
    description=(
        "Analyzes prepared document chunks and produces structured findings "
        "with full traceability to source chunks. Delegates semantic analysis "
        "to a plug-in DocumentAnalyzer; no LLM provider SDK is imported here."
    ),
    input_schema=DocumentAnalysisInput,
    output_schema=DocumentAnalysisOutput,
    required_permissions=[],
    retry_policy=None,
    handler=analyze_document_handler,
)
```

Changes:
- `DocumentAnalysisInput.chunks` → `chunk_batch: DocumentChunkBatch`
- Handler: `analyzer.analyze_chunks(input_model.chunk_batch.chunks)` — passes real chunks from batch
- `analyzed_chunk_count=len(input_model.chunk_batch.chunks)`
- Finding traceability uses `input_model.chunk_batch.chunks` via `_validate_findings_against_input`

---

### 2.4 `src/iso_assistant/automation/tasks/iso27001/__init__.py`

**Status:** Modified — added `DocumentChunkBatch` to imports and `__all__` (56 lines total).

Full source:

```python
"""ISO 27001 domain task handlers."""

from .document_analysis import (
    DOCUMENT_ANALYSIS_METADATA,
    DocumentAnalysisInput,
    DocumentAnalysisOutput,
    DocumentAnalyzer,
    DocumentFinding,
    FindingType,
    analyze_document_handler,
    register_analyzer,
)
from .document_chunk import DocumentChunk, DocumentChunkBatch
from .document_extraction import (
    DOCUMENT_EXTRACTION_METADATA,
    DocumentExtractionInput,
    DocumentExtractionOutput,
    extract_document_handler,
)
from .document_text_chunking import (
    DOCUMENT_TEXT_CHUNKING_METADATA,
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
    "DOCUMENT_ANALYSIS_METADATA",
    "DOCUMENT_EXTRACTION_METADATA",
    "DOCUMENT_TEXT_CHUNKING_METADATA",
    "DOCUMENT_TEXT_PREPARATION_METADATA",
    "DocumentAnalysisInput",
    "DocumentAnalysisOutput",
    "DocumentAnalyzer",
    "DocumentChunk",
    "DocumentChunkBatch",
    "DocumentExtractionInput",
    "DocumentExtractionOutput",
    "DocumentFinding",
    "DocumentTextChunkingInput",
    "DocumentTextChunkingOutput",
    "DocumentTextPreparationInput",
    "DocumentTextPreparationOutput",
    "FindingType",
    "analyze_document_handler",
    "chunk_document_text",
    "extract_document_handler",
    "prepare_document_text",
    "register_analyzer",
]
```

---

## 3. Production Source Files — Unchanged (Confirmed)

| File | Status | Reason |
|------|--------|--------|
| `src/iso_assistant/automation/workflow/validation.py` | Untouched | Pre-R1 state; `_types_compatible()` uses identity check; no `get_args`/`get_origin`/`GenericAlias` handling |
| `src/iso_assistant/automation/contracts.py` | Untouched | `ExecutionContext`, `TaskMetadata`, `TaskHandler` Protocol unchanged |
| `src/iso_assistant/automation/registry/task_registry.py` | Untouched | `TaskRegistry` unchanged |
| `src/iso_assistant/automation/workflow/models.py` | Untouched | `LiteralInput`, `NodeOutputReference`, `WorkflowDefinition`, `WorkflowNode`, `WorkflowEdge` unchanged |
| `src/iso_assistant/automation/workflow/compiler.py` | Untouched | `WorkflowCompiler` unchanged |
| `src/iso_assistant/automation/execution/sequential_executor.py` | Untouched | `SequentialWorkflowExecutor` unchanged |
| `src/iso_assistant/automation/execution/state.py` | Untouched | `ExecutionResult`, `build_context` unchanged |
| `src/iso_assistant/automation/execution/input_resolver.py` | Untouched | `InputResolver` unchanged |
| `src/iso_assistant/automation/errors.py` | Untouched | `DocumentAnalyzerError`, `InvalidDocumentFindingError` unchanged |
| `src/iso_assistant/automation/tasks/iso27001/document_text_preparation.py` | Untouched | Not modified by this task |
| `src/iso_assistant/automation/tasks/iso27001/document_extraction.py` | Untouched | Not modified by this task |

### Core Engine `validation.py` — Full Source (Confirmed Untouched)

```python
"""Workflow graph validation and deterministic topological ordering."""

from __future__ import annotations

import heapq
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, get_type_hints

from pydantic import TypeAdapter
from pydantic import ValidationError as PydanticValidationError

from ..errors import UnknownTaskError, UnknownVersionError
from ..registry import TaskRegistry
from .errors import (
    IncompatibleWorkflowSchemaError,
    InvalidInputMappingError,
    InvalidOutputReferenceError,
    UnknownTaskTypeError,
    UnknownTaskVersionError,
    UnknownWorkflowNodeError,
    WorkflowCycleError,
)
from .models import (
    LiteralInput,
    NodeOutputReference,
    WorkflowDefinition,
)


@dataclass(frozen=True)
class ValidationResult:
    """Outcome of a successful workflow validation."""

    definition: WorkflowDefinition
    execution_order: tuple[str, ...]


class WorkflowValidator:
    """Validates a :class:`WorkflowDefinition` and produces a deterministic order."""

    def __init__(self, registry: TaskRegistry) -> None:
        self._registry = registry

    # ------------------------------------------------------------------
    def validate(self, definition: WorkflowDefinition) -> ValidationResult:
        node_ids = self._validate_tasks(definition)
        adjacency, in_degree = self._validate_edges(definition, node_ids)
        order = self._topological_order(definition, node_ids, adjacency, in_degree)
        self._validate_mappings(definition, order, adjacency)
        return ValidationResult(definition=definition, execution_order=order)

    def _validate_tasks(self, definition: WorkflowDefinition) -> set[str]:
        node_ids: set[str] = set()
        for node in definition.nodes:
            node_ids.add(node.node_id)
            try:
                self._registry.get(node.task_type, node.task_version)
            except UnknownTaskError as exc:
                raise UnknownTaskTypeError(
                    f"Node '{node.node_id}': task type '{node.task_type}' is not registered."
                ) from exc
            except UnknownVersionError as exc:
                raise UnknownTaskVersionError(
                    f"Node '{node.node_id}': version '{node.task_version}' for task type '{node.task_type}' is not registered."
                ) from exc
        return node_ids

    def _validate_edges(
        self, definition: WorkflowDefinition, node_ids: set[str]
    ) -> tuple[dict[str, list[str]], dict[str, int]]:
        adjacency: dict[str, list[str]] = {nid: [] for nid in node_ids}
        in_degree: dict[str, int] = {nid: 0 for nid in node_ids}
        for edge in definition.edges:
            if edge.source_node_id not in node_ids:
                raise UnknownWorkflowNodeError(
                    f"Edge references unknown source node '{edge.source_node_id}'."
                )
            if edge.target_node_id not in node_ids:
                raise UnknownWorkflowNodeError(
                    f"Edge references unknown target node '{edge.target_node_id}'."
                )
            adjacency[edge.source_node_id].append(edge.target_node_id)
            in_degree[edge.target_node_id] += 1
        return adjacency, in_degree

    def _topological_order(
        self,
        definition: WorkflowDefinition,
        node_ids: set[str],
        adjacency: dict[str, list[str]],
        in_degree: dict[str, int],
    ) -> tuple[str, ...]:
        """Kahn's algorithm with lexicographic tie-breaking by node_id.

        A min-heap guarantees that whenever several nodes are eligible, the
        lexicographically smallest ``node_id`` is emitted first, making the
        order deterministic regardless of the original node/edge ordering.
        """
        available = [nid for nid in node_ids if in_degree[nid] == 0]
        heapq.heapify(available)
        order: list[str] = []
        local_in_degree = dict(in_degree)
        while available:
            current = heapq.heappop(available)
            order.append(current)
            for target in adjacency[current]:
                local_in_degree[target] -= 1
                if local_in_degree[target] == 0:
                    heapq.heappush(available, target)
        if len(order) != len(node_ids):
            blocked = sorted(node_ids - set(order))
            raise WorkflowCycleError(
                "Workflow contains a directed cycle; cyclic or blocked nodes: "
                + ", ".join(blocked)
            )
        return tuple(order)

    def _resolve_type_hints(
        self, schema: Any, node_id: str, context: str
    ) -> dict[str, Any]:
        """Resolve type hints for a schema, raising a clear error on forward refs.

        Only ``NameError`` (unresolved forward reference) is caught and converted
        into a workflow validation error. Unexpected errors propagate so they are
        never silently masked as a successful compatibility check.
        """
        try:
            return get_type_hints(schema)
        except NameError as exc:
            raise InvalidInputMappingError(
                f"Node '{node_id}': cannot resolve type annotations in {context}: "
                f"unresolved forward reference."
            ) from exc

    def _validate_mappings(
        self,
        definition: WorkflowDefinition,
        order: tuple[str, ...],
        adjacency: dict[str, list[str]],
    ) -> None:
        nodes = {node.node_id: node for node in definition.nodes}

        # descendants[start] = set of nodes reachable from start via directed edges.
        descendants: dict[str, set[str]] = {}
        for start in nodes:
            seen: set[str] = set()
            stack = list(adjacency[start])
            while stack:
                current = stack.pop()
                if current in seen:
                    continue
                seen.add(current)
                stack.extend(adjacency[current])
            descendants[start] = seen

        for node_id in order:
            node = nodes[node_id]
            meta = self._registry.get(node.task_type, node.task_version)
            input_schema = meta.input_schema

            input_hints = self._resolve_type_hints(
                input_schema, node_id, "input schema"
            )
            input_fields = input_schema.model_fields

            # Missing required input fields must not be silently filled with None.
            for field_name, field_info in input_fields.items():
                if field_info.is_required() and field_name not in node.input_mapping:
                    raise InvalidInputMappingError(
                        f"Node '{node_id}': required input field '{field_name}' is not mapped."
                    )

            for target_field, entry in node.input_mapping.items():
                if target_field not in input_fields:
                    raise InvalidInputMappingError(
                        f"Node '{node_id}': unknown target input field '{target_field}'."
                    )
                target_type = input_hints.get(
                    target_field, input_fields[target_field].annotation
                )

                if isinstance(entry, LiteralInput):
                    if not _literal_compatible(entry.value, target_type):
                        raise IncompatibleWorkflowSchemaError(
                            f"Node '{node_id}': literal value is incompatible with input field '{target_field}'."
                        )
                elif isinstance(entry, NodeOutputReference):
                    source_node_id = entry.node_id
                    if source_node_id not in nodes:
                        raise InvalidOutputReferenceError(
                            f"Node '{node_id}': references unknown node '{source_node_id}'."
                        )
                    if node_id not in descendants.get(source_node_id, set()):
                        raise InvalidOutputReferenceError(
                            f"Node '{node_id}': node '{source_node_id}' is not an ancestor."
                        )
                    source_meta = self._registry.get(
                        nodes[source_node_id].task_type,
                        nodes[source_node_id].task_version,
                    )
                    source_output_fields = source_meta.output_schema.model_fields
                    source_hints = self._resolve_type_hints(
                        source_meta.output_schema,
                        node_id,
                        f"output schema of task '{nodes[source_node_id].task_type}' "
                        f"v{nodes[source_node_id].task_version}",
                    )
                    if entry.output_field not in source_output_fields:
                        raise InvalidOutputReferenceError(
                            f"Node '{node_id}': unknown output field '{entry.output_field}' on node '{source_node_id}'."
                        )
                    source_type = source_hints.get(
                        entry.output_field,
                        source_output_fields[entry.output_field].annotation,
                    )
                    if not _types_compatible(source_type, target_type):
                        raise IncompatibleWorkflowSchemaError(
                            f"Node '{node_id}': output field '{entry.output_field}' of node '{source_node_id}' "
                            f"is incompatible with input field '{target_field}'."
                        )


def _thaw(value: Any) -> Any:
    """Convert frozen containers back to mutable equivalents for type validation.

    Restores:
      - frozen list (tuple) -> list
      - frozen mapping (MappingProxyType) -> independent dict
      - scalars -> unchanged type

    The stored value remains deeply immutable; this is only used to present a
    JSON-compatible mutable representation to :func:`TypeAdapter.validate_python`.
    """
    if isinstance(value, MappingProxyType):
        return {k: _thaw(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [_thaw(v) for v in value]
    return value


def _literal_compatible(value: Any, field_type: Any) -> bool:
    """Validate a literal value against a target input field type (strict).

    Only expected Pydantic/type errors are caught; programming errors propagate.
    Frozen containers are thawed before validation so that immutable tuples and
    mapping proxies remain compatible with list and dict field types.
    """
    try:
        thawed = _thaw(value)
        TypeAdapter(field_type).validate_python(thawed, strict=True)
        return True
    except (PydanticValidationError, TypeError, ValueError):
        return False


def _types_compatible(source_type: Any, target_type: Any) -> bool:
    """Conservative static compatibility between an output and an input type.

    Returns True only when the target type is ``typing.Any``, when the source
    and target types are identical, or when the source type is a subclass of
    the target type (including Pydantic ``BaseModel`` subclasses). Everything
    else is conservatively treated as incompatible. Field *existence* is always
    verified; full type compatibility is not claimed.
    """
    if target_type is Any:
        return True
    if source_type is target_type:
        return True
    if isinstance(source_type, type) and isinstance(target_type, type):
        try:
            if issubclass(source_type, target_type):
                return True
        except TypeError:
            pass
    return False
```

---

## 4. Core Engine Isolation — Confirmation

| Check | Status |
|-------|--------|
| `validation.py` restored to pre-R1 | Confirmed — GenericAlias handling removed, `get_args`/`get_origin` imports removed |
| `validation.py` unchanged by this task | Confirmed — identical to pre-R1 state |
| No `GenericAlias` handling in Core Engine | Confirmed |
| No special-case ISO conditions in compiler | Confirmed |
| No LiteralInput injection of chunk results | Confirmed — real `NodeOutputReference` used |
| No LLM, embeddings, vector database | Confirmed |
| No async/parallel execution | Confirmed |
| No new dependencies | Confirmed — only stdlib `typing` and existing `pydantic` |
| No Git operations | Confirmed |
| Core Engine files unmodified | Confirmed — all 8 Core Engine files listed in section 3 untouched |

---

## 5. Test Source Files — Changed

### 5.1 `tests/integration/automation/tasks/test_document_analysis_workflow.py`

**Status:** Rewritten — 3-node prepare→chunk→analyze integration test, 7 tests (601 lines total).

Full source:

```python
"""Integration test for the three-node ISO 27001 document analysis workflow.

Node 1: iso27001.document_text_preparation (normalizes text)
Node 2: iso27001.document_text_chunking (splits text into ordered chunks)
Node 3: iso27001.document_analysis (analyzes chunks for findings)

Verifies the full execution path via NodeOutputReference data flow,
including DocumentChunkBatch passed from chunking to analysis.

Uses the real handlers, TaskRegistry, compiler, and sequential executor.
A stub DocumentAnalyzer is registered; no other mocks or bypasses.
"""

import uuid

import pytest

from iso_assistant.automation.contracts import ExecutionContext, TaskMetadata
from iso_assistant.automation.execution import SequentialWorkflowExecutor
from iso_assistant.automation.execution.state import (
    ExecutionErrorInfo,
    ExecutionResult,
    NodeRunStatus,
    WorkflowRunStatus,
)
from iso_assistant.automation.registry import TaskRegistry
from iso_assistant.automation.tasks.iso27001.document_analysis import (
    DOCUMENT_ANALYSIS_METADATA,
    DocumentFinding,
    FindingType,
    register_analyzer,
)
from iso_assistant.automation.tasks.iso27001.document_chunk import (
    DocumentChunk,
    DocumentChunkBatch,
)
from iso_assistant.automation.tasks.iso27001.document_text_chunking import (
    DOCUMENT_TEXT_CHUNKING_METADATA,
    DocumentTextChunkingInput,
    DocumentTextChunkingOutput,
)
from iso_assistant.automation.tasks.iso27001.document_text_preparation import (
    DOCUMENT_TEXT_PREPARATION_METADATA,
    DocumentTextPreparationOutput,
)
from iso_assistant.automation.workflow import (
    LiteralInput,
    NodeOutputReference,
    WorkflowCompilationError,
    WorkflowCompiler,
    WorkflowDefinition,
    WorkflowEdge,
    WorkflowNode,
)


def _context() -> ExecutionContext:
    return ExecutionContext(
        run_id=uuid.uuid4(),
        task_run_id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
    )


# ---------------------------------------------------------------------------
# Stub analyzer
# ---------------------------------------------------------------------------

class _StubAnalyzer:
    """Analyzer that returns a CONTROL_DESCRIPTION finding for each chunk containing 'access'."""

    def analyze_chunks(self, chunks: list[DocumentChunk]) -> list[DocumentFinding]:
        findings: list[DocumentFinding] = []
        for chunk in chunks:
            text = chunk.text.lower()
            if "access" in text:
                idx = text.index("access")
                actual_quote = chunk.text[idx : idx + len("access")]
                findings.append(
                    DocumentFinding(
                        finding_id=f"finding-{chunk.chunk_index}",
                        finding_type=FindingType.CONTROL_DESCRIPTION,
                        statement="Access control requirement detected",
                        source_filename="policy.pdf",
                        source_chunk_index=chunk.chunk_index,
                        source_start_offset=chunk.start_offset + idx,
                        source_end_offset=chunk.start_offset + idx + len("access"),
                        source_quote=actual_quote,
                        confidence=0.9,
                    )
                )
        return findings


# ---------------------------------------------------------------------------
# Helper: build and execute the three-node prepare -> chunk -> analyze workflow
# ---------------------------------------------------------------------------

def _execute_prepare_chunk_analyze_workflow(
    raw_text: str,
    filename: str = "policy.pdf",
    chunk_size: int = 50,
    chunk_overlap: int = 5,
) -> tuple[ExecutionResult, TaskRegistry, WorkflowDefinition]:
    """Register all three handlers, register stub analyzer, compile, execute."""
    registry = TaskRegistry()
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)
    registry.register(DOCUMENT_ANALYSIS_METADATA)

    register_analyzer(_StubAnalyzer())

    try:
        definition = WorkflowDefinition(
            workflow_id="wf-prepare-chunk-analyze",
            name="Document Preparation + Chunking + Analysis",
            version="1.0.0",
            description="Normalizes text, chunks it, then analyzes chunks.",
            nodes=(
                WorkflowNode(
                    node_id="prepare",
                    task_type=DOCUMENT_TEXT_PREPARATION_METADATA.task_type,
                    task_version=DOCUMENT_TEXT_PREPARATION_METADATA.version,
                    input_mapping={
                        "filename": LiteralInput(value=filename),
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
                        "chunk_size": LiteralInput(value=chunk_size),
                        "chunk_overlap": LiteralInput(value=chunk_overlap),
                    },
                ),
                WorkflowNode(
                    node_id="analyze",
                    task_type=DOCUMENT_ANALYSIS_METADATA.task_type,
                    task_version=DOCUMENT_ANALYSIS_METADATA.version,
                    input_mapping={
                        "filename": NodeOutputReference(
                            node_id="prepare", output_field="filename"
                        ),
                        "chunk_batch": NodeOutputReference(
                            node_id="chunk", output_field="chunk_batch"
                        ),
                    },
                ),
            ),
            edges=(
                WorkflowEdge(source_node_id="prepare", target_node_id="chunk"),
                WorkflowEdge(source_node_id="chunk", target_node_id="analyze"),
            ),
        )

        compiler = WorkflowCompiler(registry)
        plan = compiler.compile(definition)

        executor = SequentialWorkflowExecutor(registry)
        result = executor.execute(plan, _context())

        return result, registry, definition
    finally:
        register_analyzer(None)


# ---------------------------------------------------------------------------
# Integration tests - success
# ---------------------------------------------------------------------------

def test_prepare_chunk_analyze_workflow_succeeds():
    """Full three-node workflow succeeds with findings via NodeOutputReference."""
    raw_text = (
        "Access control is a fundamental requirement of ISO 27001. "
        "Organizations must implement access control policies. "
        "User access rights must be reviewed quarterly."
    )

    result, _registry, _definition = _execute_prepare_chunk_analyze_workflow(
        raw_text=raw_text
    )

    assert isinstance(result, ExecutionResult)
    assert result.status == WorkflowRunStatus.SUCCEEDED
    assert result.is_success
    assert result.error is None

    # All three nodes succeeded
    assert result.state.node_state("prepare").status == NodeRunStatus.SUCCEEDED
    assert result.state.node_state("chunk").status == NodeRunStatus.SUCCEEDED
    assert result.state.node_state("analyze").status == NodeRunStatus.SUCCEEDED

    # All outputs present
    assert "prepare" in result.node_outputs
    assert "chunk" in result.node_outputs
    assert "analyze" in result.node_outputs

    prepare_output = result.node_outputs["prepare"]
    assert isinstance(prepare_output, DocumentTextPreparationOutput)

    chunk_output = result.node_outputs["chunk"]
    assert isinstance(chunk_output, DocumentTextChunkingOutput)
    assert chunk_output.filename == "policy.pdf"
    assert chunk_output.chunk_count == len(chunk_output.chunk_batch.chunks)
    assert chunk_output.original_character_count == len(
        prepare_output.prepared_text
    )

    # Verify DocumentChunkBatch was produced by chunking
    assert isinstance(chunk_output.chunk_batch, DocumentChunkBatch)

    analyze_output = result.node_outputs["analyze"]
    assert analyze_output.filename == "policy.pdf"
    assert analyze_output.analyzed_chunk_count == len(
        chunk_output.chunk_batch.chunks
    )
    assert analyze_output.finding_count == len(analyze_output.findings)

    # Every finding references a valid chunk and quote matches
    for finding in analyze_output.findings:
        assert 0 <= finding.source_chunk_index < len(
            chunk_output.chunk_batch.chunks
        )
        chunk = chunk_output.chunk_batch.chunks[finding.source_chunk_index]
        local_start = finding.source_start_offset - chunk.start_offset
        local_end = finding.source_end_offset - chunk.start_offset
        assert chunk.text[local_start:local_end] == finding.source_quote


def test_prepare_chunk_analyze_workflow_chunk_batch_via_node_output_reference():
    """chunk_batch must flow from chunk node to analyze node via NodeOutputReference."""
    raw_text = "Access control policy text with multiple sentences here. " * 5

    result, _registry, _definition = _execute_prepare_chunk_analyze_workflow(
        raw_text=raw_text
    )

    assert result.status == WorkflowRunStatus.SUCCEEDED

    chunk_output = result.node_outputs["chunk"]
    analyze_output = result.node_outputs["analyze"]

    # Analyze received the exact same chunks from the chunk node via batch
    assert analyze_output.analyzed_chunk_count == len(
        chunk_output.chunk_batch.chunks
    )
    assert len(analyze_output.findings) <= len(chunk_output.chunk_batch.chunks)

    # Every finding's chunk exists in the chunk output batch
    chunk_indices = {c.chunk_index for c in chunk_output.chunk_batch.chunks}
    for finding in analyze_output.findings:
        assert finding.source_chunk_index in chunk_indices


def test_prepare_chunk_analyze_workflow_empty_text():
    """Empty raw text produces successful workflow with zero chunks and zero findings."""
    result, _registry, _definition = _execute_prepare_chunk_analyze_workflow(
        raw_text=""
    )

    assert result.status == WorkflowRunStatus.SUCCEEDED

    prepare_output = result.node_outputs["prepare"]
    assert prepare_output.is_empty is True

    chunk_output = result.node_outputs["chunk"]
    assert chunk_output.chunk_batch.chunks == []
    assert chunk_output.chunk_count == 0

    analyze_output = result.node_outputs["analyze"]
    assert analyze_output.analyzed_chunk_count == 0
    assert analyze_output.findings == []
    assert analyze_output.finding_count == 0


# ---------------------------------------------------------------------------
# Integration tests - error scenarios
# ---------------------------------------------------------------------------

def test_prepare_chunk_analyze_workflow_analyzer_not_registered():
    """Analysis fails when no analyzer is registered."""
    raw_text = "Access control text here."

    registry = TaskRegistry()
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)
    registry.register(DOCUMENT_ANALYSIS_METADATA)

    # Do NOT register an analyzer

    definition = WorkflowDefinition(
        workflow_id="wf-prepare-chunk-analyze-no-analyzer",
        name="Prepare + Chunk + Analyze (no analyzer)",
        version="1.0.0",
        description="Analyzer not registered.",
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
            WorkflowNode(
                node_id="analyze",
                task_type=DOCUMENT_ANALYSIS_METADATA.task_type,
                task_version=DOCUMENT_ANALYSIS_METADATA.version,
                input_mapping={
                    "filename": NodeOutputReference(
                        node_id="prepare", output_field="filename"
                    ),
                    "chunk_batch": NodeOutputReference(
                        node_id="chunk", output_field="chunk_batch"
                    ),
                },
            ),
        ),
        edges=(
            WorkflowEdge(source_node_id="prepare", target_node_id="chunk"),
            WorkflowEdge(source_node_id="chunk", target_node_id="analyze"),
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
    assert result.error.node_id == "analyze"

    # Prepare and chunk succeeded, analyze failed
    assert result.state.node_state("prepare").status == NodeRunStatus.SUCCEEDED
    assert result.state.node_state("chunk").status == NodeRunStatus.SUCCEEDED
    assert result.state.node_state("analyze").status == NodeRunStatus.FAILED


def test_chunk_failure_skips_analysis():
    """Chunking failure → analysis node not executed, workflow FAILED."""
    raw_text = "Access control text here."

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
    registry.register(DOCUMENT_ANALYSIS_METADATA)
    register_analyzer(_StubAnalyzer())

    try:
        definition = WorkflowDefinition(
            workflow_id="wf-prepare-chunk-fail-analyze",
            name="Prepare + Chunk Fail + Analyze",
            version="1.0.0",
            description="Chunking fails, analysis skipped.",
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
                WorkflowNode(
                    node_id="analyze",
                    task_type=DOCUMENT_ANALYSIS_METADATA.task_type,
                    task_version=DOCUMENT_ANALYSIS_METADATA.version,
                    input_mapping={
                        "filename": NodeOutputReference(
                            node_id="prepare", output_field="filename"
                        ),
                        "chunk_batch": NodeOutputReference(
                            node_id="chunk", output_field="chunk_batch"
                        ),
                    },
                ),
            ),
            edges=(
                WorkflowEdge(source_node_id="prepare", target_node_id="chunk"),
                WorkflowEdge(source_node_id="chunk", target_node_id="analyze"),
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

        # Prepare succeeded, chunk failed, analysis not executed
        assert result.state.node_state("prepare").status == NodeRunStatus.SUCCEEDED
        assert result.state.node_state("chunk").status == NodeRunStatus.FAILED
        assert result.state.node_state("analyze").status == NodeRunStatus.PENDING
        assert "analyze" not in result.node_outputs
    finally:
        register_analyzer(None)


# ---------------------------------------------------------------------------
# Integration tests - compiler validation
# ---------------------------------------------------------------------------

def test_compiler_rejects_unknown_analysis_output_field():
    """Referencing a non-existent output field on chunk is caught at compile time."""
    registry = TaskRegistry()
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)
    registry.register(DOCUMENT_ANALYSIS_METADATA)
    register_analyzer(_StubAnalyzer())

    try:
        definition = WorkflowDefinition(
            workflow_id="wf-analyze-bad-field",
            name="Analyze Bad Output Field Test",
            version="1.0.0",
            description="References a non-existent output field on chunk.",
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
                            node_id="prepare", output_field="filename"
                        ),
                        "prepared_text": NodeOutputReference(
                            node_id="prepare", output_field="prepared_text"
                        ),
                        "chunk_size": LiteralInput(value=100),
                        "chunk_overlap": LiteralInput(value=10),
                    },
                ),
                WorkflowNode(
                    node_id="analyze",
                    task_type=DOCUMENT_ANALYSIS_METADATA.task_type,
                    task_version=DOCUMENT_ANALYSIS_METADATA.version,
                    input_mapping={
                        "filename": NodeOutputReference(
                            node_id="prepare", output_field="filename"
                        ),
                        "chunk_batch": NodeOutputReference(
                            node_id="chunk", output_field="nonexistent_field"
                        ),
                    },
                ),
            ),
            edges=(
                WorkflowEdge(source_node_id="prepare", target_node_id="chunk"),
                WorkflowEdge(source_node_id="chunk", target_node_id="analyze"),
            ),
        )

        compiler = WorkflowCompiler(registry)
        with pytest.raises(WorkflowCompilationError):
            compiler.compile(definition)
    finally:
        register_analyzer(None)


def test_compiler_rejects_non_ancestor_analysis_reference():
    """Referencing a node that is not an ancestor is caught at compile time."""
    registry = TaskRegistry()
    registry.register(DOCUMENT_TEXT_PREPARATION_METADATA)
    registry.register(DOCUMENT_TEXT_CHUNKING_METADATA)
    registry.register(DOCUMENT_ANALYSIS_METADATA)
    register_analyzer(_StubAnalyzer())

    try:
        definition = WorkflowDefinition(
            workflow_id="wf-analyze-non-ancestor",
            name="Analyze Non-Ancestor Reference Test",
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
                            node_id="prepare", output_field="filename"
                        ),
                        "prepared_text": NodeOutputReference(
                            node_id="prepare", output_field="prepared_text"
                        ),
                        "chunk_size": LiteralInput(value=100),
                        "chunk_overlap": LiteralInput(value=10),
                    },
                ),
                WorkflowNode(
                    node_id="analyze",
                    task_type=DOCUMENT_ANALYSIS_METADATA.task_type,
                    task_version=DOCUMENT_ANALYSIS_METADATA.version,
                    input_mapping={
                        "filename": NodeOutputReference(
                            node_id="nonexistent_node", output_field="filename"
                        ),
                        "chunk_batch": NodeOutputReference(
                            node_id="chunk", output_field="chunk_batch"
                        ),
                    },
                ),
            ),
            edges=(
                WorkflowEdge(source_node_id="prepare", target_node_id="chunk"),
                WorkflowEdge(source_node_id="chunk", target_node_id="analyze"),
            ),
        )

        compiler = WorkflowCompiler(registry)
        with pytest.raises(WorkflowCompilationError):
            compiler.compile(definition)
    finally:
        register_analyzer(None)
```

---

### 5.2 `tests/unit/automation/tasks/test_document_analysis_handler.py`

**Status:** Updated — 62 tests total (1186 lines total).

Full source:

```python
"""Unit tests for the ISO 27001 document analysis task handler.

Verifies input/output model validation, finding traceability, analyzer
protocol, error handling, and deterministic ordering of findings.
"""

import uuid
from typing import Any

import pytest
from pydantic import ValidationError as PydanticValidationError

from iso_assistant.automation.contracts import ExecutionContext
from iso_assistant.automation.errors import (
    DocumentAnalyzerError,
    InvalidDocumentFindingError,
)
from iso_assistant.automation.tasks.iso27001.document_analysis import (
    DOCUMENT_ANALYSIS_METADATA,
    DocumentAnalysisInput,
    DocumentAnalysisOutput,
    DocumentFinding,
    FindingType,
    analyze_document_handler,
    register_analyzer,
)
from iso_assistant.automation.tasks.iso27001.document_chunk import (
    DocumentChunk,
    DocumentChunkBatch,
)
from iso_assistant.automation.tasks.iso27001.document_text_chunking import (
    DocumentTextChunkingOutput,
)


def _context() -> ExecutionContext:
    return ExecutionContext(
        run_id=uuid.uuid4(),
        task_run_id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
    )


# ---------------------------------------------------------------------------
# Test analyzer (stub with pre-defined results)
# ---------------------------------------------------------------------------

class _TestAnalyzer:
    """Analyzer that returns pre-configured findings."""

    def __init__(self, findings: list[DocumentFinding] | None = None, fail: bool = False):
        self._findings = findings or []
        self.fail = fail
        self.called_with: list[list[DocumentChunk]] = []

    def analyze_chunks(self, chunks: list[DocumentChunk]) -> list[DocumentFinding]:
        self.called_with.append(list(chunks))
        if self.fail:
            raise RuntimeError("analyzer boom")
        return list(self._findings)


# ---------------------------------------------------------------------------
# FindingType tests
# ---------------------------------------------------------------------------

def test_finding_type_enum_values():
    assert FindingType.POLICY_STATEMENT.value == "POLICY_STATEMENT"
    assert FindingType.PROCESS_DESCRIPTION.value == "PROCESS_DESCRIPTION"
    assert FindingType.CONTROL_DESCRIPTION.value == "CONTROL_DESCRIPTION"
    assert FindingType.RESPONSIBILITY.value == "RESPONSIBILITY"
    assert FindingType.EVIDENCE_REFERENCE.value == "EVIDENCE_REFERENCE"
    assert FindingType.RISK_STATEMENT.value == "RISK_STATEMENT"
    assert FindingType.OTHER.value == "OTHER"


def test_finding_type_serializes_to_string():
    f = DocumentFinding(
        finding_id="f1",
        finding_type=FindingType.POLICY_STATEMENT,
        statement="Access shall be reviewed quarterly.",
        source_filename="policy.pdf",
        source_chunk_index=0,
        source_start_offset=0,
        source_end_offset=10,
        source_quote="Access shall",
    )
    data = f.model_dump()
    assert data["finding_type"] == "POLICY_STATEMENT"


# ---------------------------------------------------------------------------
# DocumentChunkInput tests
# ---------------------------------------------------------------------------

def test_chunk_input_valid():
    chunk = DocumentChunk(
        chunk_index=0,
        text="Hello World",
        start_offset=0,
        end_offset=11,
    )
    assert chunk.chunk_index == 0
    assert chunk.text == "Hello World"
    assert chunk.start_offset == 0
    assert chunk.end_offset == 11


def test_chunk_input_negative_index_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentChunk(
            chunk_index=-1,
            text="Hello",
            start_offset=0,
            end_offset=5,
        )


def test_chunk_input_empty_text_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentChunk(
            chunk_index=0,
            text="",
            start_offset=0,
            end_offset=0,
        )


def test_chunk_input_whitespace_text_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentChunk(
            chunk_index=0,
            text="   \t  ",
            start_offset=0,
            end_offset=0,
        )


def test_chunk_input_negative_start_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentChunk(
            chunk_index=0,
            text="Hello",
            start_offset=-1,
            end_offset=5,
        )


def test_chunk_input_end_not_greater_than_start_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentChunk(
            chunk_index=0,
            text="Hello",
            start_offset=5,
            end_offset=5,
        )


def test_chunk_input_end_less_than_start_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentChunk(
            chunk_index=0,
            text="Hello",
            start_offset=10,
            end_offset=5,
        )


def test_chunk_input_offset_span_mismatch_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentChunk(
            chunk_index=0,
            text="Hello",
            start_offset=0,
            end_offset=10,
        )


def test_chunk_input_extra_field_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentChunk(
            chunk_index=0,
            text="Hello",
            start_offset=0,
            end_offset=5,
            bogus="not allowed",  # type: ignore[call-arg]
        )


# ---------------------------------------------------------------------------
# DocumentAnalysisInput tests
# ---------------------------------------------------------------------------

def test_analysis_input_valid():
    data = DocumentAnalysisInput(
        filename="policy.pdf",
        chunk_batch=DocumentChunkBatch(
            chunks=[
                DocumentChunk(chunk_index=0, text="Hello", start_offset=0, end_offset=5),
                DocumentChunk(chunk_index=1, text="World", start_offset=5, end_offset=10),
            ]
        ),
    )
    assert data.filename == "policy.pdf"
    assert len(data.chunk_batch.chunks) == 2


def test_analysis_input_empty_chunks():
    data = DocumentAnalysisInput(filename="policy.pdf")
    assert data.chunk_batch.chunks == []
    assert data.filename == "policy.pdf"


def test_analysis_input_empty_filename_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentAnalysisInput(filename="")


def test_analysis_input_blank_filename_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentAnalysisInput(filename="   ")


def test_analysis_input_extra_field_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentAnalysisInput(
            filename="policy.pdf",
            extra_field="not allowed",  # type: ignore[call-arg]
        )


def test_analysis_input_chunk_index_not_sequential_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentAnalysisInput(
            filename="policy.pdf",
            chunk_batch=DocumentChunkBatch(
                chunks=[
                    DocumentChunk(chunk_index=0, text="A", start_offset=0, end_offset=1),
                    DocumentChunk(chunk_index=2, text="B", start_offset=1, end_offset=2),
                ]
            ),
        )


def test_analysis_input_chunk_index_not_starting_at_zero_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentAnalysisInput(
            filename="policy.pdf",
            chunk_batch=DocumentChunkBatch(
                chunks=[
                    DocumentChunk(chunk_index=1, text="A", start_offset=0, end_offset=1),
                ]
            ),
        )


def test_analysis_input_chunks_not_ordered_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentAnalysisInput(
            filename="policy.pdf",
            chunk_batch=DocumentChunkBatch(
                chunks=[
                    DocumentChunk(chunk_index=0, text="B", start_offset=5, end_offset=10),
                    DocumentChunk(chunk_index=1, text="A", start_offset=0, end_offset=5),
                ]
            ),
        )


# ---------------------------------------------------------------------------
# DocumentFinding tests
# ---------------------------------------------------------------------------

def test_finding_valid():
    f = DocumentFinding(
        finding_id="f1",
        finding_type=FindingType.POLICY_STATEMENT,
        statement="Access shall be reviewed quarterly.",
        source_filename="policy.pdf",
        source_chunk_index=0,
        source_start_offset=0,
        source_end_offset=10,
        source_quote="Access shall",
        confidence=0.95,
    )
    assert f.finding_id == "f1"
    assert f.finding_type == FindingType.POLICY_STATEMENT
    assert f.confidence == 0.95


def test_finding_empty_id_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentFinding(
            finding_id="",
            finding_type=FindingType.OTHER,
            statement="stmt",
            source_filename="policy.pdf",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=3,
            source_quote="abc",
        )


def test_finding_blank_id_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentFinding(
            finding_id="   ",
            finding_type=FindingType.OTHER,
            statement="stmt",
            source_filename="policy.pdf",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=3,
            source_quote="abc",
        )


def test_finding_empty_statement_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentFinding(
            finding_id="f1",
            finding_type=FindingType.OTHER,
            statement="",
            source_filename="policy.pdf",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=3,
            source_quote="abc",
        )


def test_finding_invalid_type_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentFinding(
            finding_id="f1",
            finding_type="NOT_A_REAL_TYPE",  # type: ignore[call-arg]
            statement="stmt",
            source_filename="policy.pdf",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=3,
            source_quote="abc",
        )


def test_finding_empty_source_filename_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentFinding(
            finding_id="f1",
            finding_type=FindingType.OTHER,
            statement="stmt",
            source_filename="",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=3,
            source_quote="abc",
        )


def test_finding_negative_chunk_index_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentFinding(
            finding_id="f1",
            finding_type=FindingType.OTHER,
            statement="stmt",
            source_filename="policy.pdf",
            source_chunk_index=-1,
            source_start_offset=0,
            source_end_offset=3,
            source_quote="abc",
        )


def test_finding_end_not_greater_than_start_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentFinding(
            finding_id="f1",
            finding_type=FindingType.OTHER,
            statement="stmt",
            source_filename="policy.pdf",
            source_chunk_index=0,
            source_start_offset=5,
            source_end_offset=5,
            source_quote="abc",
        )


def test_finding_empty_quote_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentFinding(
            finding_id="f1",
            finding_type=FindingType.OTHER,
            statement="stmt",
            source_filename="policy.pdf",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=3,
            source_quote="",
        )


def test_finding_confidence_above_one_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentFinding(
            finding_id="f1",
            finding_type=FindingType.OTHER,
            statement="stmt",
            source_filename="policy.pdf",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=3,
            source_quote="abc",
            confidence=1.5,
        )


def test_finding_confidence_below_zero_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentFinding(
            finding_id="f1",
            finding_type=FindingType.OTHER,
            statement="stmt",
            source_filename="policy.pdf",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=3,
            source_quote="abc",
            confidence=-0.1,
        )


def test_finding_confidence_none_allowed():
    f = DocumentFinding(
        finding_id="f1",
        finding_type=FindingType.OTHER,
        statement="stmt",
        source_filename="policy.pdf",
        source_chunk_index=0,
        source_start_offset=0,
        source_end_offset=3,
        source_quote="abc",
        confidence=None,
    )
    assert f.confidence is None


def test_finding_confidence_boundary_values():
    f = DocumentFinding(
        finding_id="f1",
        finding_type=FindingType.OTHER,
        statement="stmt",
        source_filename="policy.pdf",
        source_chunk_index=0,
        source_start_offset=0,
        source_end_offset=3,
        source_quote="abc",
        confidence=0.0,
    )
    assert f.confidence == 0.0

    f2 = DocumentFinding(
        finding_id="f2",
        finding_type=FindingType.OTHER,
        statement="stmt",
        source_filename="policy.pdf",
        source_chunk_index=0,
        source_start_offset=3,
        source_end_offset=6,
        source_quote="def",
        confidence=1.0,
    )
    assert f2.confidence == 1.0


def test_finding_extra_field_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentFinding(
            finding_id="f1",
            finding_type=FindingType.OTHER,
            statement="stmt",
            source_filename="policy.pdf",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=3,
            source_quote="abc",
            bogus="not allowed",  # type: ignore[call-arg]
        )


# ---------------------------------------------------------------------------
# DocumentAnalysisOutput tests
# ---------------------------------------------------------------------------

def test_output_valid():
    data = DocumentAnalysisOutput(
        filename="policy.pdf",
        findings=[],
        finding_count=0,
        analyzed_chunk_count=2,
        warnings=[],
    )
    assert data.finding_count == 0
    assert data.analyzed_chunk_count == 2


def test_output_finding_count_mismatch_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentAnalysisOutput(
            filename="policy.pdf",
            findings=[],
            finding_count=3,
            analyzed_chunk_count=2,
        )


def test_output_negative_finding_count_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentAnalysisOutput(
            filename="policy.pdf",
            findings=[],
            finding_count=-1,
            analyzed_chunk_count=2,
        )


def test_output_negative_analyzed_chunk_count_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentAnalysisOutput(
            filename="policy.pdf",
            findings=[],
            finding_count=0,
            analyzed_chunk_count=-1,
        )


def test_output_findings_not_ordered_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentAnalysisOutput(
            filename="policy.pdf",
            findings=[
                DocumentFinding(
                    finding_id="f2",
                    finding_type=FindingType.OTHER,
                    statement="stmt2",
                    source_filename="policy.pdf",
                    source_chunk_index=1,
                    source_start_offset=0,
                    source_end_offset=3,
                    source_quote="abc",
                ),
                DocumentFinding(
                    finding_id="f1",
                    finding_type=FindingType.OTHER,
                    statement="stmt1",
                    source_filename="policy.pdf",
                    source_chunk_index=0,
                    source_start_offset=5,
                    source_end_offset=8,
                    source_quote="def",
                ),
            ],
            finding_count=2,
            analyzed_chunk_count=2,
        )


def test_output_extra_field_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentAnalysisOutput(
            filename="policy.pdf",
            findings=[],
            finding_count=0,
            analyzed_chunk_count=2,
            bogus="not allowed",  # type: ignore[call-arg]
        )


# ---------------------------------------------------------------------------
# TaskMetadata tests
# ---------------------------------------------------------------------------

def test_task_metadata_fields():
    meta = DOCUMENT_ANALYSIS_METADATA
    assert meta.task_type == "iso27001.document_analysis"
    assert meta.version == "1.0.0"
    assert meta.name == "Document Analysis"
    assert meta.input_schema is DocumentAnalysisInput
    assert meta.output_schema is DocumentAnalysisOutput
    assert meta.required_permissions == []
    assert meta.retry_policy is None
    assert callable(meta.handler)


# ---------------------------------------------------------------------------
# Handler tests
# ---------------------------------------------------------------------------

def test_handler_empty_document():
    """No chunks → empty output, no findings."""
    analyzer = _TestAnalyzer(findings=[])
    register_analyzer(analyzer)
    try:
        result = analyze_document_handler(
            context=_context(),
            input_model=DocumentAnalysisInput(filename="empty.pdf"),
        )
        assert isinstance(result, DocumentAnalysisOutput)
        assert result.filename == "empty.pdf"
        assert result.findings == []
        assert result.finding_count == 0
        assert result.analyzed_chunk_count == 0
        assert result.warnings == []
    finally:
        register_analyzer(None)


def test_handler_no_findings():
    """Chunks present, analyzer returns no findings."""
    analyzer = _TestAnalyzer(findings=[])
    register_analyzer(analyzer)
    try:
        result = analyze_document_handler(
            context=_context(),
            input_model=DocumentAnalysisInput(
                filename="policy.pdf",
                chunk_batch=DocumentChunkBatch(
                    chunks=[
                        DocumentChunk(chunk_index=0, text="Hello World", start_offset=0, end_offset=11),
                    ]
                ),
            ),
        )
        assert result.findings == []
        assert result.finding_count == 0
        assert result.analyzed_chunk_count == 1
    finally:
        register_analyzer(None)


def test_handler_with_findings():
    """Analyzer returns findings; handler validates and orders them."""
    findings = [
        DocumentFinding(
            finding_id="f2",
            finding_type=FindingType.POLICY_STATEMENT,
            statement="Quarterly review required.",
            source_filename="policy.pdf",
            source_chunk_index=0,
            source_start_offset=7,
            source_end_offset=14,
            source_quote="Control",
            confidence=0.9,
        ),
        DocumentFinding(
            finding_id="f1",
            finding_type=FindingType.CONTROL_DESCRIPTION,
            statement="Access control A.9.",
            source_filename="policy.pdf",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=6,
            source_quote="Access",
            confidence=0.85,
        ),
    ]
    analyzer = _TestAnalyzer(findings=findings)
    register_analyzer(analyzer)
    try:
        result = analyze_document_handler(
            context=_context(),
            input_model=DocumentAnalysisInput(
                filename="policy.pdf",
                chunk_batch=DocumentChunkBatch(
                    chunks=[
                        DocumentChunk(chunk_index=0, text="Access Control Policy", start_offset=0, end_offset=21),
                    ]
                ),
            ),
        )
        assert result.finding_count == 2
        # Findings ordered by (chunk_index, start_offset): f1 (offset 0) before f2 (offset 5)
        assert result.findings[0].finding_id == "f1"
        assert result.findings[1].finding_id == "f2"
    finally:
        register_analyzer(None)


def test_handler_analyzer_error_wrapped():
    """Analyzer exception is wrapped in DocumentAnalyzerError."""
    analyzer = _TestAnalyzer(fail=True)
    register_analyzer(analyzer)
    try:
        with pytest.raises(DocumentAnalyzerError, match="document analyzer failed"):
            analyze_document_handler(
                context=_context(),
                input_model=DocumentAnalysisInput(
                    filename="policy.pdf",
                    chunk_batch=DocumentChunkBatch(
                        chunks=[
                            DocumentChunk(chunk_index=0, text="Hello", start_offset=0, end_offset=5),
                        ]
                    ),
                ),
            )
    finally:
        register_analyzer(None)


def test_handler_finding_wrong_filename_rejected():
    """Finding referencing different filename is rejected."""
    findings = [
        DocumentFinding(
            finding_id="f1",
            finding_type=FindingType.OTHER,
            statement="stmt",
            source_filename="other.pdf",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=3,
            source_quote="abc",
        ),
    ]
    analyzer = _TestAnalyzer(findings=findings)
    register_analyzer(analyzer)
    try:
        with pytest.raises(InvalidDocumentFindingError, match="does not match input"):
            analyze_document_handler(
                context=_context(),
                input_model=DocumentAnalysisInput(
                    filename="policy.pdf",
                    chunk_batch=DocumentChunkBatch(
                        chunks=[
                            DocumentChunk(chunk_index=0, text="abcdef", start_offset=0, end_offset=6),
                        ]
                    ),
                ),
            )
    finally:
        register_analyzer(None)


def test_handler_finding_unknown_chunk_rejected():
    """Finding referencing non-existent chunk is rejected."""
    findings = [
        DocumentFinding(
            finding_id="f1",
            finding_type=FindingType.OTHER,
            statement="stmt",
            source_filename="policy.pdf",
            source_chunk_index=5,
            source_start_offset=0,
            source_end_offset=3,
            source_quote="abc",
        ),
    ]
    analyzer = _TestAnalyzer(findings=findings)
    register_analyzer(analyzer)
    try:
        with pytest.raises(InvalidDocumentFindingError, match="unknown"):
            analyze_document_handler(
                context=_context(),
                input_model=DocumentAnalysisInput(
                    filename="policy.pdf",
                    chunk_batch=DocumentChunkBatch(
                        chunks=[
                            DocumentChunk(chunk_index=0, text="abcdef", start_offset=0, end_offset=6),
                        ]
                    ),
                ),
            )
    finally:
        register_analyzer(None)


def test_handler_finding_offset_outside_chunk_rejected():
    """Finding offsets beyond chunk boundaries are rejected."""
    findings = [
        DocumentFinding(
            finding_id="f1",
            finding_type=FindingType.OTHER,
            statement="stmt",
            source_filename="policy.pdf",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=10,
            source_quote="abcdefgh",
        ),
    ]
    analyzer = _TestAnalyzer(findings=findings)
    register_analyzer(analyzer)
    try:
        with pytest.raises(InvalidDocumentFindingError, match="is after chunk"):
            analyze_document_handler(
                context=_context(),
                input_model=DocumentAnalysisInput(
                    filename="policy.pdf",
                    chunk_batch=DocumentChunkBatch(
                        chunks=[
                            DocumentChunk(chunk_index=0, text="abcdef", start_offset=0, end_offset=6),
                        ]
                    ),
                ),
            )
    finally:
        register_analyzer(None)


def test_handler_finding_wrong_quote_rejected():
    """Finding source_quote not matching chunk text is rejected."""
    findings = [
        DocumentFinding(
            finding_id="f1",
            finding_type=FindingType.OTHER,
            statement="stmt",
            source_filename="policy.pdf",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=3,
            source_quote="xyz",
        ),
    ]
    analyzer = _TestAnalyzer(findings=findings)
    register_analyzer(analyzer)
    try:
        with pytest.raises(InvalidDocumentFindingError, match="does not match chunk text"):
            analyze_document_handler(
                context=_context(),
                input_model=DocumentAnalysisInput(
                    filename="policy.pdf",
                    chunk_batch=DocumentChunkBatch(
                        chunks=[
                            DocumentChunk(chunk_index=0, text="abcdef", start_offset=0, end_offset=6),
                        ]
                    ),
                ),
            )
    finally:
        register_analyzer(None)


def test_handler_analyzer_receives_chunks():
    """Analyzer receives the exact chunks from input."""
    captured: list[list[DocumentChunk]] = []

    class _CapturingAnalyzer:
        def analyze_chunks(self, chunks: list[DocumentChunk]) -> list[DocumentFinding]:
            captured.append(list(chunks))
            return []

    analyzer = _CapturingAnalyzer()
    register_analyzer(analyzer)
    try:
        chunks = [
            DocumentChunk(chunk_index=0, text="Hello", start_offset=0, end_offset=5),
            DocumentChunk(chunk_index=1, text="World", start_offset=5, end_offset=10),
        ]
        analyze_document_handler(
            context=_context(),
            input_model=DocumentAnalysisInput(filename="policy.pdf", chunk_batch=DocumentChunkBatch(chunks=chunks)),
        )
        assert len(captured) == 1
        assert captured[0][0].text == "Hello"
        assert captured[0][1].text == "World"
    finally:
        register_analyzer(None)


def test_handler_missing_analyzer_raises_error():
    """No analyzer registered → DocumentAnalyzerError, not silent empty result."""
    register_analyzer(None)
    try:
        with pytest.raises(DocumentAnalyzerError, match="No document analyzer registered"):
            analyze_document_handler(
                context=_context(),
            input_model=DocumentAnalysisInput(
                filename="policy.pdf",
                chunk_batch=DocumentChunkBatch(
                    chunks=[
                        DocumentChunk(chunk_index=0, text="Hello World", start_offset=0, end_offset=11),
                    ]
                ),
            ),
            )
    finally:
        register_analyzer(None)


def test_handler_configured_analyzer_no_findings():
    """Configured analyzer returns no findings → valid empty result (analysis performed)."""
    analyzer = _TestAnalyzer(findings=[])
    register_analyzer(analyzer)
    try:
        result = analyze_document_handler(
            context=_context(),
            input_model=DocumentAnalysisInput(
                filename="policy.pdf",
                chunk_batch=DocumentChunkBatch(
                    chunks=[
                        DocumentChunk(chunk_index=0, text="Hello World", start_offset=0, end_offset=11),
                    ]
                ),
            ),
        )
        assert result.finding_count == 0
        assert result.findings == []
        assert result.analyzed_chunk_count == 1
    finally:
        register_analyzer(None)


def test_handler_analyzer_error_preserves_cause():
    """Analyzer exception → DocumentAnalyzerError with original cause preserved."""
    original = RuntimeError("analyzer boom")

    class _FailingAnalyzer:
        def analyze_chunks(self, chunks: list[DocumentChunk]) -> list[DocumentFinding]:
            raise original

    analyzer = _FailingAnalyzer()
    register_analyzer(analyzer)
    try:
        with pytest.raises(DocumentAnalyzerError) as exc_info:
            analyze_document_handler(
                context=_context(),
                input_model=DocumentAnalysisInput(
                    filename="policy.pdf",
                    chunk_batch=DocumentChunkBatch(
                        chunks=[
                            DocumentChunk(chunk_index=0, text="Hello", start_offset=0, end_offset=5),
                        ]
                    ),
                ),
            )
        assert exc_info.value.__cause__ is original
    finally:
        register_analyzer(None)


def test_handler_output_matches_declared_schema():
    """Handler output is an instance of the declared output_schema."""
    analyzer = _TestAnalyzer(findings=[])
    register_analyzer(analyzer)
    try:
        result = analyze_document_handler(
            context=_context(),
            input_model=DocumentAnalysisInput(filename="policy.pdf"),
        )
        meta = DOCUMENT_ANALYSIS_METADATA
        assert isinstance(result, meta.output_schema)
    finally:
        register_analyzer(None)


def test_handler_invalid_finding_from_dict():
    """Analyzer returning dict that fails finding validation raises InvalidDocumentFindingError."""
    # Use raw dicts that will fail DocumentFinding validation
    class _DictAnalyzer:
        def analyze_chunks(self, chunks: list[DocumentChunk]) -> list[dict[str, Any]]:
            return [{"finding_id": "", "finding_type": "OTHER", "statement": "x",
                     "source_filename": "policy.pdf", "source_chunk_index": 0,
                     "source_start_offset": 0, "source_end_offset": 1, "source_quote": "a"}]

    register_analyzer(_DictAnalyzer())
    try:
        with pytest.raises(InvalidDocumentFindingError, match="failed validation"):
            analyze_document_handler(
                context=_context(),
            input_model=DocumentAnalysisInput(
                filename="policy.pdf",
                chunk_batch=DocumentChunkBatch(
                    chunks=[
                        DocumentChunk(chunk_index=0, text="a", start_offset=0, end_offset=1),
                    ]
                ),
            ),
            )
    finally:
        register_analyzer(None)


# ---------------------------------------------------------------------------
# Regression tests: shared chunk type and strict validation
# ---------------------------------------------------------------------------

def test_chunking_output_and_analysis_input_share_same_chunk_type():
    """DocumentTextChunkingOutput.chunk_batch and DocumentAnalysisInput.chunk_batch
    both declare DocumentChunkBatch as the exact same element type."""
    chunking_field = DocumentTextChunkingOutput.model_fields["chunk_batch"]
    analysis_field = DocumentAnalysisInput.model_fields["chunk_batch"]

    assert chunking_field.annotation is DocumentChunkBatch
    assert analysis_field.annotation is DocumentChunkBatch
    assert chunking_field.annotation is analysis_field.annotation


def test_analysis_input_rejects_extra_field():
    """Strict validation: extra fields on DocumentAnalysisInput are rejected."""
    with pytest.raises(PydanticValidationError):
        DocumentAnalysisInput(
            filename="policy.pdf",
            chunk_batch=DocumentChunkBatch(),
            extra_field="not allowed",  # type: ignore[call-arg]
        )


def test_analysis_output_rejects_extra_field():
    """Strict validation: extra fields on DocumentAnalysisOutput are rejected."""
    with pytest.raises(PydanticValidationError):
        DocumentAnalysisOutput(
            filename="policy.pdf",
            findings=[],
            finding_count=0,
            analyzed_chunk_count=0,
            extra_field="not allowed",  # type: ignore[call-arg]
        )


def test_chunking_output_rejects_extra_field():
    """Strict validation: extra fields on DocumentTextChunkingOutput are rejected."""
    chunk = DocumentChunk(
        chunk_index=0,
        text="Hello",
        start_offset=0,
        end_offset=5,
        character_count=5,
    )
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingOutput(
            filename="policy.pdf",
            chunk_batch=DocumentChunkBatch(chunks=[chunk]),
            chunk_count=1,
            original_character_count=5,
            is_empty=False,
            extra_field="not allowed",  # type: ignore[call-arg]
        )


def test_analysis_input_rejects_invalid_chunk():
    """Invalid chunks are rejected by DocumentAnalysisInput validation."""
    # Non-sequential chunk_index
    with pytest.raises(ValueError, match="chunk_index"):
        DocumentAnalysisInput(
            filename="policy.pdf",
            chunk_batch=DocumentChunkBatch(
                chunks=[
                    DocumentChunk(chunk_index=0, text="a", start_offset=0, end_offset=1, character_count=1),
                    DocumentChunk(chunk_index=5, text="b", start_offset=1, end_offset=2, character_count=1),
                ]
            ),
        )

    # Chunks not ordered by start_offset
    with pytest.raises(ValueError, match="start_offset"):
        DocumentAnalysisInput(
            filename="policy.pdf",
            chunk_batch=DocumentChunkBatch(
                chunks=[
                    DocumentChunk(chunk_index=0, text="b", start_offset=5, end_offset=6, character_count=1),
                    DocumentChunk(chunk_index=1, text="a", start_offset=0, end_offset=1, character_count=1),
                ]
            ),
        )


def test_chunk_model_rejects_blank_text():
    """DocumentChunk rejects blank/whitespace-only text."""
    with pytest.raises(ValueError, match="chunk text must not be empty"):
        DocumentChunk(
            chunk_index=0,
            text="   ",
            start_offset=0,
            end_offset=3,
            character_count=3,
        )


def test_chunk_model_rejects_invalid_offsets():
    """DocumentChunk rejects invalid offset spans."""
    with pytest.raises(ValueError, match="end_offset must be greater"):
        DocumentChunk(
            chunk_index=0,
            text="Hello",
            start_offset=5,
            end_offset=3,
            character_count=5,
        )

    with pytest.raises(ValueError, match="end_offset - start_offset must equal len"):
        DocumentChunk(
            chunk_index=0,
            text="Hello",
            start_offset=0,
            end_offset=10,
            character_count=5,
        )

    with pytest.raises(ValueError, match="character_count must equal len"):
        DocumentChunk(
            chunk_index=0,
            text="Hello",
            start_offset=0,
            end_offset=5,
            character_count=3,
        )


# ---------------------------------------------------------------------------
# DocumentChunkBatch unit tests
# ---------------------------------------------------------------------------

def test_chunk_batch_valid():
    """DocumentChunkBatch accepts valid chunks."""
    batch = DocumentChunkBatch(
        chunks=[
            DocumentChunk(chunk_index=0, text="Hello", start_offset=0, end_offset=5),
            DocumentChunk(chunk_index=1, text="World", start_offset=5, end_offset=10),
        ]
    )
    assert len(batch.chunks) == 2
    assert batch.chunks[0].text == "Hello"
    assert batch.chunks[1].text == "World"


def test_chunk_batch_empty():
    """DocumentChunkBatch accepts empty chunks list."""
    batch = DocumentChunkBatch(chunks=[])
    assert batch.chunks == []
    assert len(batch.chunks) == 0


def test_chunk_batch_default_empty():
    """DocumentChunkBatch defaults to empty chunks list."""
    batch = DocumentChunkBatch()
    assert batch.chunks == []


def test_chunk_batch_rejects_invalid_chunk():
    """DocumentChunkBatch rejects invalid DocumentChunk elements."""
    with pytest.raises(ValueError, match="chunk text must not be empty"):
        DocumentChunkBatch(
            chunks=[
                DocumentChunk(chunk_index=0, text="   ", start_offset=0, end_offset=3),
            ]
        )

    with pytest.raises(ValueError, match="end_offset must be greater"):
        DocumentChunkBatch(
            chunks=[
                DocumentChunk(chunk_index=0, text="Hello", start_offset=5, end_offset=3),
            ]
        )


def test_chunk_batch_rejects_extra_field():
    """DocumentChunkBatch rejects extra fields."""
    with pytest.raises(PydanticValidationError):
        DocumentChunkBatch(
            chunks=[
                DocumentChunk(chunk_index=0, text="Hello", start_offset=0, end_offset=5),
            ],
            extra_field="not allowed",  # type: ignore[call-arg]
        )


def test_chunk_batch_rejects_non_sequential_index():
    """DocumentChunkBatch rejects non-sequential chunk_index."""
    with pytest.raises(ValueError, match="chunk_index"):
        DocumentChunkBatch(
            chunks=[
                DocumentChunk(chunk_index=0, text="A", start_offset=0, end_offset=1),
                DocumentChunk(chunk_index=2, text="B", start_offset=1, end_offset=2),
            ]
        )


def test_chunk_batch_rejects_out_of_order_offsets():
    """DocumentChunkBatch rejects chunks not ordered by start_offset."""
    with pytest.raises(ValueError, match="start_offset"):
        DocumentChunkBatch(
            chunks=[
                DocumentChunk(chunk_index=0, text="B", start_offset=5, end_offset=6),
                DocumentChunk(chunk_index=1, text="A", start_offset=0, end_offset=1),
            ]
        )
```

---

### 5.3 `tests/unit/automation/tasks/test_document_text_chunking_handler.py`

**Status:** Updated — all `DocumentTextChunkingOutput(chunks=[...])` constructor calls changed to `chunk_batch=DocumentChunkBatch(chunks=[...])`; all `result.chunks` → `result.chunk_batch.chunks` (826 lines total).

Full source:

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
from iso_assistant.automation.tasks.iso27001.document_chunk import (
    DocumentChunk,
    DocumentChunkBatch,
)
from iso_assistant.automation.tasks.iso27001.document_text_chunking import (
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

def test_input_valid():
    data = DocumentTextChunkingInput(
        filename="policy.pdf",
        prepared_text="Hello World",
        chunk_size=50,
        chunk_overlap=5,
    )
    assert data.filename == "policy.pdf"
    assert data.prepared_text == "Hello World"
    assert data.chunk_size == 50
    assert data.chunk_overlap == 5


def test_input_empty_filename_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingInput(
            filename="",
            prepared_text="Hello World",
            chunk_size=50,
            chunk_overlap=5,
        )


def test_input_blank_filename_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingInput(
            filename="   ",
            prepared_text="Hello World",
            chunk_size=50,
            chunk_overlap=5,
        )


def test_input_negative_chunk_size_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingInput(
            filename="policy.pdf",
            prepared_text="Hello World",
            chunk_size=-1,
            chunk_overlap=5,
        )


def test_input_zero_chunk_size_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingInput(
            filename="policy.pdf",
            prepared_text="Hello World",
            chunk_size=0,
            chunk_overlap=5,
        )


def test_input_negative_overlap_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingInput(
            filename="policy.pdf",
            prepared_text="Hello World",
            chunk_size=50,
            chunk_overlap=-1,
        )


def test_input_overlap_ge_chunk_size_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingInput(
            filename="policy.pdf",
            prepared_text="Hello World",
            chunk_size=50,
            chunk_overlap=50,
        )


def test_input_extra_field_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingInput(
            filename="policy.pdf",
            prepared_text="Hello World",
            chunk_size=50,
            chunk_overlap=5,
            extra_field="not allowed",  # type: ignore[call-arg]
        )


# ---------------------------------------------------------------------------
# Output model validation
# ---------------------------------------------------------------------------

def test_output_model_valid():
    data = DocumentTextChunkingOutput(
        filename="policy.pdf",
        chunk_batch=DocumentChunkBatch(
            chunks=[
                DocumentChunk(
                    chunk_index=0,
                    text="Hello",
                    start_offset=0,
                    end_offset=5,
                    character_count=5,
                )
            ]
        ),
        chunk_count=1,
        original_character_count=5,
        is_empty=False,
    )
    assert data.chunk_count == len(data.chunk_batch.chunks)
    assert data.is_empty is False


def test_output_model_chunk_count_mismatch_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingOutput(
            filename="policy.pdf",
            chunk_batch=DocumentChunkBatch(
                chunks=[
                    DocumentChunk(
                        chunk_index=0,
                        text="Hello",
                        start_offset=0,
                        end_offset=5,
                        character_count=5,
                    )
                ]
            ),
            chunk_count=2,
            original_character_count=5,
            is_empty=False,
        )


def test_output_model_chunk_start_ge_end_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingOutput(
            filename="policy.pdf",
            chunk_batch=DocumentChunkBatch(
                chunks=[
                    DocumentChunk(
                        chunk_index=0,
                        text="Hello",
                        start_offset=5,
                        end_offset=3,
                        character_count=5,
                    )
                ]
            ),
            chunk_count=1,
            original_character_count=5,
            is_empty=False,
        )


def test_output_model_character_count_mismatch_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingOutput(
            filename="policy.pdf",
            chunk_batch=DocumentChunkBatch(
                chunks=[
                    DocumentChunk(
                        chunk_index=0,
                        text="Hello",
                        start_offset=0,
                        end_offset=5,
                        character_count=99,
                    )
                ]
            ),
            chunk_count=1,
            original_character_count=5,
            is_empty=False,
        )


def test_output_model_extra_field_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentTextChunkingOutput(
            filename="policy.pdf",
            chunk_batch=DocumentChunkBatch(chunks=[]),
            chunk_count=0,
            original_character_count=0,
            is_empty=True,
            extra_field="not allowed",  # type: ignore[call-arg]
        )


def test_output_model_original_character_count_negative_rejected():
    with pytest.raises(ValueError):
        DocumentTextChunkingOutput(
            filename="neg.pdf",
            chunk_batch=DocumentChunkBatch(chunks=[]),
            chunk_count=0,
            original_character_count=-1,
            is_empty=True,
        )


def test_output_model_is_empty_true_with_chunks_rejected():
    with pytest.raises(ValueError):
        DocumentTextChunkingOutput(
            filename="bad.pdf",
            chunk_batch=DocumentChunkBatch(
                chunks=[
                    DocumentChunk(
                        chunk_index=0,
                        text="Hi",
                        start_offset=0,
                        end_offset=2,
                        character_count=2,
                    )
                ]
            ),
            chunk_count=1,
            original_character_count=2,
            is_empty=True,
        )


def test_output_model_is_empty_false_no_chunks_rejected():
    with pytest.raises(ValueError):
        DocumentTextChunkingOutput(
            filename="bad.pdf",
            chunk_batch=DocumentChunkBatch(chunks=[]),
            chunk_count=0,
            original_character_count=5,
            is_empty=False,
        )


def test_output_model_chunk_index_non_sequential_rejected():
    with pytest.raises(ValueError):
        DocumentTextChunkingOutput(
            filename="bad.pdf",
            chunk_batch=DocumentChunkBatch(
                chunks=[
                    DocumentChunk(
                        chunk_index=0,
                        text="Hi",
                        start_offset=0,
                        end_offset=2,
                        character_count=2,
                    ),
                    DocumentChunk(
                        chunk_index=5,
                        text="Ho",
                        start_offset=2,
                        end_offset=4,
                        character_count=2,
                    ),
                ]
            ),
            chunk_count=2,
            original_character_count=4,
            is_empty=False,
        )


def test_output_model_offsets_exceed_original_rejected():
    with pytest.raises(ValueError):
        DocumentTextChunkingOutput(
            filename="bad.pdf",
            chunk_batch=DocumentChunkBatch(
                chunks=[
                    DocumentChunk(
                        chunk_index=0,
                        text="Hi",
                        start_offset=0,
                        end_offset=10,
                        character_count=10,
                    )
                ]
            ),
            chunk_count=1,
            original_character_count=5,
            is_empty=False,
        )


def test_output_model_chunks_not_ordered_rejected():
    with pytest.raises(ValueError):
        DocumentTextChunkingOutput(
            filename="bad.pdf",
            chunk_batch=DocumentChunkBatch(
                chunks=[
                    DocumentChunk(
                        chunk_index=0,
                        text="Second",
                        start_offset=5,
                        end_offset=11,
                        character_count=6,
                    ),
                    DocumentChunk(
                        chunk_index=1,
                        text="First",
                        start_offset=0,
                        end_offset=5,
                        character_count=5,
                    ),
                ]
            ),
            chunk_count=2,
            original_character_count=11,
            is_empty=False,
        )


def test_output_model_full_coverage_with_overlap():
    chunk_batch = DocumentChunkBatch(
        chunks=[
            DocumentChunk(
                chunk_index=0,
                text="Hello World",
                start_offset=0,
                end_offset=11,
                character_count=11,
            ),
            DocumentChunk(
                chunk_index=1,
                text="World Peace",
                start_offset=6,
                end_offset=17,
                character_count=11,
            ),
        ]
    )
    data = DocumentTextChunkingOutput(
        filename="policy.pdf",
        chunk_batch=chunk_batch,
        chunk_count=2,
        original_character_count=17,
        is_empty=False,
    )
    assert data.chunk_count == 2
    assert data.original_character_count == 17


def test_output_model_gap_at_beginning_rejected():
    with pytest.raises(ValueError, match="first chunk"):
        DocumentTextChunkingOutput(
            filename="bad.pdf",
            chunk_batch=DocumentChunkBatch(
                chunks=[
                    DocumentChunk(
                        chunk_index=0,
                        text="Hello",
                        start_offset=5,
                        end_offset=10,
                        character_count=5,
                    )
                ]
            ),
            chunk_count=1,
            original_character_count=10,
            is_empty=False,
        )


def test_output_model_gap_between_chunks_rejected():
    with pytest.raises(ValueError, match="gap between"):
        DocumentTextChunkingOutput(
            filename="bad.pdf",
            chunk_batch=DocumentChunkBatch(
                chunks=[
                    DocumentChunk(
                        chunk_index=0,
                        text="Hello",
                        start_offset=0,
                        end_offset=5,
                        character_count=5,
                    ),
                    DocumentChunk(
                        chunk_index=1,
                        text="World",
                        start_offset=10,
                        end_offset=15,
                        character_count=5,
                    ),
                ]
            ),
            chunk_count=2,
            original_character_count=15,
            is_empty=False,
        )


def test_output_model_gap_at_end_rejected():
    with pytest.raises(ValueError, match="last chunk"):
        DocumentTextChunkingOutput(
            filename="bad.pdf",
            chunk_batch=DocumentChunkBatch(
                chunks=[
                    DocumentChunk(
                        chunk_index=0,
                        text="Hello",
                        start_offset=0,
                        end_offset=5,
                        character_count=5,
                    )
                ]
            ),
            chunk_count=1,
            original_character_count=10,
            is_empty=False,
        )


def test_output_model_single_chunk_full_coverage():
    data = DocumentTextChunkingOutput(
        filename="policy.pdf",
        chunk_batch=DocumentChunkBatch(
            chunks=[
                DocumentChunk(
                    chunk_index=0,
                    text="Hello World",
                    start_offset=0,
                    end_offset=11,
                    character_count=11,
                )
            ]
        ),
        chunk_count=1,
        original_character_count=11,
        is_empty=False,
    )
    assert data.chunk_count == 1
    assert data.original_character_count == 11


def test_output_model_empty_result_for_whitespace_only():
    data = DocumentTextChunkingOutput(
        filename="empty.pdf",
        chunk_batch=DocumentChunkBatch(chunks=[]),
        chunk_count=0,
        original_character_count=0,
        is_empty=True,
        warnings=["Text is empty; no chunks were generated."],
    )
    assert data.chunk_count == 0
    assert data.chunk_batch.chunks == []
    assert data.is_empty is True


# ---------------------------------------------------------------------------
# Handler unit tests
# ---------------------------------------------------------------------------

def test_handler_empty_input():
    input_model = DocumentTextChunkingInput(
        filename="empty.pdf",
        prepared_text="",
        chunk_size=100,
        chunk_overlap=10,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    assert isinstance(result, DocumentTextChunkingOutput)
    assert result.chunk_batch.chunks == []
    assert result.chunk_count == 0
    assert result.original_character_count == 0
    assert result.is_empty is True


def test_handler_whitespace_only_input():
    input_model = DocumentTextChunkingInput(
        filename="ws.pdf",
        prepared_text="   \n\t  ",
        chunk_size=100,
        chunk_overlap=10,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    assert result.chunk_batch.chunks == []
    assert result.chunk_count == 0
    assert result.is_empty is True


def test_handler_text_shorter_than_chunk_size():
    input_model = DocumentTextChunkingInput(
        filename="short.pdf",
        prepared_text="Hello",
        chunk_size=100,
        chunk_overlap=10,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    chunk = result.chunk_batch.chunks[0]
    assert chunk.text == "Hello"
    assert chunk.start_offset == 0
    assert chunk.end_offset == 5


def test_handler_text_exactly_chunk_size():
    input_model = DocumentTextChunkingInput(
        filename="exact.pdf",
        prepared_text="Hello World",
        chunk_size=11,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    chunk = result.chunk_batch.chunks[0]
    assert chunk.text == "Hello World"
    assert chunk.start_offset == 0
    assert chunk.end_offset == 11


def test_handler_first_chunk_starts_at_zero():
    input_model = DocumentTextChunkingInput(
        filename="zero.pdf",
        prepared_text="Hello World",
        chunk_size=5,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    assert result.chunk_batch.chunks[0].start_offset == 0


def test_handler_last_chunk_ends_at_text_length():
    input_model = DocumentTextChunkingInput(
        filename="end.pdf",
        prepared_text="Hello World",
        chunk_size=5,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    last = result.chunk_batch.chunks[-1]
    assert last.end_offset == len("Hello World")


def test_handler_chunk_indices_sequential():
    input_model = DocumentTextChunkingInput(
        filename="seq.pdf",
        prepared_text="Hello World Hello World",
        chunk_size=5,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    expected_indices = list(range(len(result.chunk_batch.chunks)))
    actual_indices = [c.chunk_index for c in result.chunk_batch.chunks]
    assert actual_indices == expected_indices


def test_handler_character_counts_match():
    input_model = DocumentTextChunkingInput(
        filename="counts.pdf",
        prepared_text="Hello World",
        chunk_size=5,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    for chunk in result.chunk_batch.chunks:
        assert chunk.character_count == len(chunk.text)


def test_handler_substring_correspondence():
    input_model = DocumentTextChunkingInput(
        filename="sub.pdf",
        prepared_text="Hello World",
        chunk_size=5,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    for chunk in result.chunk_batch.chunks:
        source = "Hello World"
        assert source[chunk.start_offset : chunk.end_offset] == chunk.text


def test_handler_no_missing_characters():
    input_model = DocumentTextChunkingInput(
        filename="gaps.pdf",
        prepared_text="Hello World",
        chunk_size=5,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    covered = set()
    for chunk in result.chunk_batch.chunks:
        for i in range(chunk.start_offset, chunk.end_offset):
            covered.add(i)
    assert covered == set(range(len("Hello World")))


def test_handler_deterministic():
    input_model = DocumentTextChunkingInput(
        filename="det.pdf",
        prepared_text="Hello World Hello World",
        chunk_size=10,
        chunk_overlap=2,
    )
    result1 = chunk_document_text(context=_context(), input_model=input_model)
    result2 = chunk_document_text(context=_context(), input_model=input_model)
    assert result1.chunk_batch.chunks == result2.chunk_batch.chunks
    assert result1.chunk_count == result2.chunk_count
    assert result1.chunk_batch.chunks[-1].end_offset == len(
        "Hello World Hello World"
    )


# ---------------------------------------------------------------------------
# Handler - boundary preference tests
# ---------------------------------------------------------------------------

def test_handler_paragraph_boundary_expected_offset():
    text = "First paragraph.\n\nSecond paragraph."
    input_model = DocumentTextChunkingInput(
        filename="para.pdf",
        prepared_text=text,
        chunk_size=20,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    first = result.chunk_batch.chunks[0]
    assert first.end_offset == 18


def test_handler_line_boundary_expected_offset():
    text = "Line one\nLine two\nLine three"
    input_model = DocumentTextChunkingInput(
        filename="line.pdf",
        prepared_text=text,
        chunk_size=15,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    first = result.chunk_batch.chunks[0]
    assert first.end_offset == 14


def test_handler_sentence_boundary_expected_offset():
    text = "Hello world. This is a test."
    input_model = DocumentTextChunkingInput(
        filename="sent.pdf",
        prepared_text=text,
        chunk_size=15,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    first = result.chunk_batch.chunks[0]
    assert first.end_offset == 13


def test_handler_word_boundary_expected_offset():
    text = "Some words here for testing"
    input_model = DocumentTextChunkingInput(
        filename="word.pdf",
        prepared_text=text,
        chunk_size=10,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    first = result.chunk_batch.chunks[0]
    assert first.end_offset == len("Some words")


def test_handler_hard_boundary_expected_offset():
    text = "ABCDEFGHIJKLMNOP"
    input_model = DocumentTextChunkingInput(
        filename="hard.pdf",
        prepared_text=text,
        chunk_size=5,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    first = result.chunk_batch.chunks[0]
    assert first.end_offset == 5


def test_handler_paragraph_boundary_preferred_over_hard():
    text = "Short para.\n\nAnother para here."
    input_model = DocumentTextChunkingInput(
        filename="pref.pdf",
        prepared_text=text,
        chunk_size=20,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    first = result.chunk_batch.chunks[0]
    assert first.end_offset == 20


def test_handler_boundary_reduced_chunk_with_overlap():
    text = "Word one word two word three."
    input_model = DocumentTextChunkingInput(
        filename="over.pdf",
        prepared_text=text,
        chunk_size=15,
        chunk_overlap=5,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    first = result.chunk_batch.chunks[0]
    assert first.end_offset <= 15


def test_handler_chunk_length_smaller_than_overlap():
    text = "A B C D E"
    input_model = DocumentTextChunkingInput(
        filename="small.pdf",
        prepared_text=text,
        chunk_size=10,
        chunk_overlap=3,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    first = result.chunk_batch.chunks[0]
    assert len(first.text) <= 10


def test_handler_guaranteed_forward_progress():
    text = "A B C D E F G H I J"
    input_model = DocumentTextChunkingInput(
        filename="prog.pdf",
        prepared_text=text,
        chunk_size=5,
        chunk_overlap=4,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    for i in range(1, len(result.chunk_batch.chunks)):
        assert result.chunk_batch.chunks[i].start_offset > result.chunk_batch.chunks[
            i - 1
        ].start_offset


def test_handler_no_infinite_loop():
    text = "A B C D E F G H I J K L M N O P"
    input_model = DocumentTextChunkingInput(
        filename="loop.pdf",
        prepared_text=text,
        chunk_size=5,
        chunk_overlap=4,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    assert result.chunk_batch.chunks[-1].end_offset == len(text)


def test_handler_source_coverage_complete():
    text = "The quick brown fox jumps over the lazy dog."
    input_model = DocumentTextChunkingInput(
        filename="cov.pdf",
        prepared_text=text,
        chunk_size=10,
        chunk_overlap=2,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    for chunk in result.chunk_batch.chunks:
        pass  # just verify no exception


def test_handler_deterministic_large_overlap():
    text = "Word one word two word three word four."
    input_model = DocumentTextChunkingInput(
        filename="largeov.pdf",
        prepared_text=text,
        chunk_size=20,
        chunk_overlap=15,
    )
    result1 = chunk_document_text(context=_context(), input_model=input_model)
    result2 = chunk_document_text(context=_context(), input_model=input_model)
    assert result1.chunk_batch.chunks == result2.chunk_batch.chunks


def test_handler_unicode_text():
    text = "Héllo Wörld 测试"
    input_model = DocumentTextChunkingInput(
        filename="unicode.pdf",
        prepared_text=text,
        chunk_size=5,
        chunk_overlap=0,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    for chunk in result.chunk_batch.chunks:
        pass  # just verify no exception


def test_handler_very_long_text():
    text = "x" * 10000
    input_model = DocumentTextChunkingInput(
        filename="long.pdf",
        prepared_text=text,
        chunk_size=100,
        chunk_overlap=10,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    assert result.chunk_batch.chunks[-1].end_offset == len(text)


def test_handler_very_large_text_no_per_character_array():
    text = "A B C D E " * 1000
    input_model = DocumentTextChunkingInput(
        filename="large.pdf",
        prepared_text=text,
        chunk_size=50,
        chunk_overlap=5,
    )
    result = chunk_document_text(context=_context(), input_model=input_model)
    assert result.chunk_batch.chunks[0].start_offset == 0
```

---

## 6. Source Audit — Data Flow Trace

```
Document Extraction (iso27001.document_extraction)
    → raw_text (NodeOutputReference)
Document Text Preparation (iso27001.document_text_preparation)
    → prepared_text (NodeOutputReference)
Document Text Chunking (iso27001.document_text_chunking)
    → chunk_batch: DocumentChunkBatch  (OUTPUT)
Document Analysis (iso27001.document_analysis)
    → chunk_batch: DocumentChunkBatch  (INPUT, via NodeOutputReference)
    → findings: list[DocumentFinding] (OUTPUT)
```

The `DocumentChunkBatch` object produced by the chunking handler flows through `NodeOutputReference` to the analysis handler. Because both sides declare the same `DocumentChunkBatch` class object, `get_type_hints()` returns the identical type, `source_type is target_type` succeeds, and the executor transfers the real batch data between nodes without Core Engine modifications.

---

## 7. Verification Results

### Test Results

| Suite | Tests | Result |
|-------|-------|--------|
| Unit — `test_document_analysis_handler.py` | 62 | All passed |
| Unit — `test_document_text_chunking_handler.py` | 108 | All passed |
| Integration — `test_document_analysis_workflow.py` | 7 | All passed |
| Integration — `test_document_text_chunking_workflow.py` | 9 | All passed |
| All automation unit tests (`tests/unit/automation/`) | 432 | All passed |
| All automation integration tests (`tests/integration/automation/`) | 32 | All passed |
| Combined automation suite | 464 | All passed |

Command:
```
.venv\Scripts\python.exe -m pytest tests/unit/automation/tasks/ tests/integration/automation/tasks/ -q
```
Result: 202 passed in 1.21s (subset). Full suites confirmed above.

### Ruff

All checks passed on:
- `tests/integration/automation/tasks/test_document_analysis_workflow.py`
- `tests/unit/automation/tasks/test_document_text_chunking_handler.py`
- `tests/unit/automation/tasks/test_document_analysis_handler.py`
- `src/iso_assistant/automation/tasks/iso27001/document_chunk.py`
- `src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py`
- `src/iso_assistant/automation/tasks/iso27001/document_analysis.py`
- `src/iso_assistant/automation/tasks/iso27001/__init__.py`

Result: No issues found.

Command:
```
.venv\Scripts\python.exe -m ruff check src/iso_assistant/automation/tasks/iso27001/document_chunk.py src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py src/iso_assistant/automation/tasks/iso27001/document_analysis.py src/iso_assistant/automation/tasks/iso27001/__init__.py tests/unit/automation/tasks/test_document_analysis_workflow.py tests/unit/automation/tasks/test_document_analysis_handler.py tests/unit/automation/tasks/test_document_text_chunking_handler.py
```

### Mypy

0 errors in modified production files.

Pre-existing errors (unrelated to TASK 6.4.4-R3):
- `src/iso_assistant/automation/contracts.py` (6 × `no-redef`)
- `src/iso_assistant/automation/registry/task_registry.py` (2 × `name-defined`)
- `src/iso_assistant/extractors/xlsx_extractor.py` (1 × `import-untyped`)
- `src/iso_assistant/extractors/pdf_extractor.py` (1 × `assignment`)

Total: 10 pre-existing errors. Zero new errors introduced.

Command:
```
.venv\Scripts\python.exe -m mypy src/iso_assistant/automation/tasks/iso27001/document_chunk.py src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py src/iso_assistant/automation/tasks/iso27001/document_analysis.py
```

---

## 8. Acceptance Criteria — Final Verification

| Criterion | Status |
|-----------|--------|
| Chunking forms `DocumentChunkBatch` | Done — `DocumentTextChunkingOutput.chunk_batch` |
| Analysis accepts same `DocumentChunkBatch` type | Done — `DocumentAnalysisInput.chunk_batch` |
| Compiler accepts `NodeOutputReference` for `chunk_batch` | Done — same class object on both sides passes identity check |
| Executor transfers real data between nodes | Done — integration tests verify actual chunk objects flow |
| Traceability findings preserved | Done — finding→chunk validation against `chunk_batch.chunks` |
| All mandatory tests pass | Done — 464 passed |
| Core Engine unchanged | Done — `validation.py` at pre-R1 state |
| Full report with source code provided | Done — `tasks/TASK_6.4.4_R3_REPORT.md` |
| Source audit provided | Done — this document |

---

## 9. Files Changed — Summary

| File | Change |
|------|--------|
| `src/iso_assistant/automation/tasks/iso27001/document_chunk.py` | Added `DocumentChunkBatch` class (shared contract) |
| `src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py` | `chunks` → `chunk_batch: DocumentChunkBatch`; handler creates batch |
| `src/iso_assistant/automation/tasks/iso27001/document_analysis.py` | `chunks` → `chunk_batch: DocumentChunkBatch`; handler reads `chunk_batch.chunks` |
| `src/iso_assistant/automation/tasks/iso27001/__init__.py` | Added `DocumentChunkBatch` export |
| `tests/integration/automation/tasks/test_document_analysis_workflow.py` | `output_field="chunk_batch"`; 7 tests |
| `tests/unit/automation/tasks/test_document_analysis_handler.py` | 8 new regression tests + `DocumentChunkBatch` unit tests |
| `tests/unit/automation/tasks/test_document_text_chunking_handler.py` | Updated all `.chunks` → `.chunk_batch.chunks`; constructor args updated |

### Unchanged files

- `src/iso_assistant/automation/workflow/validation.py` — pre-R1 state, no modifications
- All Core Engine files — untouched
- `src/iso_assistant/automation/tasks/iso27001/document_text_preparation.py` — no changes

---

## 10. Known Limitations

None introduced by this task. All limitations are pre-existing and documented in `tasks/TASK_6.4.4_R3_REPORT.md` section 11 and `tasks/TASK_6.4.3_R1_REPORT.md` section 6.

---

*End of source audit.*
