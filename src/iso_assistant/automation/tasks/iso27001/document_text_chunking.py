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
    TextSegmentBatch,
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
    segments: TextSegmentBatch = Field(
        default_factory=TextSegmentBatch,
        description="Prepared-text provenance segments to carry through",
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
    segments: TextSegmentBatch = Field(
        default_factory=TextSegmentBatch,
        description="Provenance segments carried through unchanged",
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
        # O(1) memory, O(n) chunks via interval merging:
        #   1. first chunk must start at offset 0
        #   2. each subsequent chunk must start <= previous chunk's end (no gap)
        #   3. last chunk must end at original_character_count
        if self.chunks:
            if self.chunks[0].start_offset != 0:
                raise ValueError(
                    "chunks do not provide complete coverage of "
                    "[0, original_character_count): first chunk "
                    f"start_offset {self.chunks[0].start_offset} != 0"
                )
            for i in range(1, len(self.chunks)):
                prev = self.chunks[i - 1]
                curr = self.chunk_batch.chunks[i]
                if curr.start_offset > prev.end_offset:
                    raise ValueError(
                        "chunks do not provide complete coverage of "
                        f"[0, original_character_count): gap between "
                        f"chunk {i - 1} end_offset {prev.end_offset} and "
                        f"chunk {i} start_offset {curr.start_offset}"
                    )
            if self.chunk_batch.chunks[-1].end_offset != self.original_character_count:
                raise ValueError(
                    "chunks do not provide complete coverage of "
                    f"[0, original_character_count): last chunk "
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
            segments=TextSegmentBatch(),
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
        segments=input_model.segments,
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
