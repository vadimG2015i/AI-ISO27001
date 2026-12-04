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


class TextSegmentModel(BaseModel):
    """Provenance of one extracted text segment (TASK 6.2.4).

    Carries source coordinates from extraction through preparation. ``raw_*``
    are offsets into the extractor's raw text; ``prepared_*`` are offsets into
    the normalized prepared text (filled by the preparation task). Fields the
    extractor cannot determine stay ``None`` and are never fabricated.
    """

    segment_index: int = Field(..., ge=0)
    element_type: str = Field(..., min_length=1)
    raw_start: int = Field(..., ge=0)
    raw_end: int = Field(..., ge=0)
    text: str = ""
    page_number: int | None = None
    paragraph_index: int | None = None
    sheet_name: str | None = None
    cell_address: str | None = None
    table_index: int | None = None
    row_index: int | None = None
    column_index: int | None = None
    prepared_start: int | None = Field(default=None, ge=0)
    prepared_end: int | None = Field(default=None, ge=0)

    model_config = {"extra": "forbid"}


class TextSegmentBatch(BaseModel):
    """A batch of provenance segments shared across workflow nodes.

    A dedicated BaseModel (rather than a bare ``list``) keeps the Automation
    Core's conservative type-compatibility check satisfied for
    ``NodeOutputReference`` data flow, exactly like ``DocumentChunkBatch``.
    """

    segments: list[TextSegmentModel] = Field(
        default_factory=list, description="Ordered provenance segments"
    )

    model_config = {"extra": "forbid"}
