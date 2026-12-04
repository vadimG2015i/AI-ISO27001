"""ISO 27001 document text preparation task handler.

Normalizes raw extracted text for downstream chunking and ISO 27001 analysis.

Normalization rules:
* CRLF (\r\n) and standalone CR (\r) are converted to LF (\n).
* Trailing spaces and tabs on each line are removed.
* Runs of 3 or more consecutive empty lines are collapsed to 2 empty lines.
* Leading and trailing whitespace of the whole document is stripped.

The handler is a pure function: it takes an ExecutionContext and an input
Pydantic model, performs deterministic text normalization, and returns an
output Pydantic model. It does not start workflows, invoke the executor,
perform DAG scheduling, access the database, or call external AI.
"""

from __future__ import annotations

import re
from bisect import bisect_left

from pydantic import BaseModel, Field, field_validator, model_validator

from iso_assistant.automation.contracts import ExecutionContext, TaskMetadata
from iso_assistant.automation.tasks.iso27001.document_chunk import (
    TextSegmentBatch,
    TextSegmentModel,
)


class DocumentTextPreparationInput(BaseModel):
    """Input for document text preparation.

    ``raw_text`` is the raw extracted text (e.g. from document text
    extraction). ``filename`` identifies the source document.
    """

    filename: str = Field(..., min_length=1, description="Source document filename")
    raw_text: str = Field(..., description="Raw extracted text to normalize")
    segments: TextSegmentBatch = Field(
        default_factory=TextSegmentBatch,
        description="Source provenance segments (raw offsets) to remap",
    )

    model_config = {"extra": "forbid"}

    @field_validator("filename")
    @classmethod
    def _filename_not_blank(cls, v: str) -> str:
        if v.strip() == "":
            raise ValueError("filename must not be empty or whitespace-only")
        return v


class DocumentTextPreparationOutput(BaseModel):
    """Output from document text preparation."""

    filename: str = Field(..., description="Original filename")
    prepared_text: str = Field(..., description="Normalized text")
    original_character_count: int = Field(
        ..., description="Length of raw_text before normalization"
    )
    prepared_character_count: int = Field(
        ..., description="Length of prepared_text after normalization"
    )
    word_count: int = Field(..., description="Estimated word count of prepared_text")
    is_empty: bool = Field(
        ..., description="Whether prepared_text is empty or whitespace-only"
    )
    warnings: list[str] = Field(
        default_factory=list, description="Processing warnings"
    )
    segments: TextSegmentBatch = Field(
        default_factory=TextSegmentBatch,
        description="Provenance segments remapped to prepared-text offsets",
    )

    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def _validate_invariants(self) -> DocumentTextPreparationOutput:
        if self.original_character_count < 0:
            raise ValueError("original_character_count must be non-negative")
        if self.prepared_character_count < 0:
            raise ValueError("prepared_character_count must be non-negative")
        if self.prepared_character_count != len(self.prepared_text):
            raise ValueError(
                "prepared_character_count must equal len(prepared_text)"
            )
        if self.word_count < 0:
            raise ValueError("word_count must be non-negative")
        if self.is_empty and self.prepared_character_count != 0:
            raise ValueError("is_empty=True requires prepared_character_count=0")
        if not self.is_empty and self.prepared_character_count == 0:
            raise ValueError("is_empty=False requires prepared_character_count>0")
        if self.is_empty and self.prepared_text.strip() != "":
            raise ValueError("is_empty=True requires prepared_text to be empty or whitespace-only")
        return self


def _normalize_text(raw_text: str) -> tuple[str, list[str]]:
    """Normalize raw extracted text.

    Returns ``(prepared_text, warnings)``.

    Normalization:
    1. CRLF -> LF, then standalone CR -> LF.
    2. Trim trailing spaces/tabs on each line.
    3. Collapse 3+ consecutive empty lines to 2 empty lines.
    4. Strip leading/trailing whitespace of the whole document.

    Warnings are informational only and do not indicate failure.
    """
    warnings: list[str] = []

    # Empty or whitespace-only source: nothing to normalize.
    if raw_text.strip() == "":
        warnings.append("Source text is empty; no content to normalize.")
        return "", warnings

    # 1. CRLF -> LF, then standalone CR -> LF.
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")

    # 2. Trim trailing spaces/tabs on each line.
    lines = text.split("\n")
    trimmed_lines = [line.rstrip(" \t") for line in lines]
    text = "\n".join(trimmed_lines)

    # 3. Collapse 3+ consecutive empty lines to 2 empty lines.
    # 3 empty lines = 4 newlines between content; 2 empty lines = 3 newlines.
    # So runs of 4+ newlines become 3 newlines; runs of 2-3 are preserved.
    collapsed = re.sub(r"\n{4,}", "\n\n\n", text)
    if collapsed != text:
        warnings.append("Consecutive empty lines collapsed to at most two.")
    text = collapsed

    # 4. Strip leading/trailing whitespace of the whole document.
    text = text.strip()

    return text, warnings


def _normalize_with_anchors(raw_text: str) -> tuple[str, list[int], list[str]]:
    """Normalize text while tracking a raw-offset anchor per output character.

    Returns ``(prepared_text, anchors, warnings)`` where ``anchors[i]`` is the
    raw offset that produced prepared character ``i``. ``anchors`` is
    non-decreasing, enabling raw->prepared offset mapping via binary search.
    """

    warnings: list[str] = []
    if raw_text.strip() == "":
        warnings.append("Source text is empty; no content to normalize.")
        return "", [], warnings

    # 1. CRLF / CR -> LF, recording anchors.
    chars: list[str] = []
    anchors: list[int] = []
    r, n = 0, len(raw_text)
    while r < n:
        c = raw_text[r]
        if c == "\r":
            chars.append("\n")
            anchors.append(r)
            r += 2 if (r + 1 < n and raw_text[r + 1] == "\n") else 1
        else:
            chars.append(c)
            anchors.append(r)
            r += 1

    # 2. Trim trailing spaces/tabs per line.
    trimmed_chars: list[str] = []
    trimmed_anchors: list[int] = []
    i = 0
    while i < len(chars):
        j = i
        while j < len(chars) and chars[j] != "\n":
            j += 1
        k = j
        while k > i and chars[k - 1] in (" ", "\t"):
            k -= 1
        trimmed_chars.extend(chars[i:k])
        trimmed_anchors.extend(anchors[i:k])
        if j < len(chars):
            trimmed_chars.append("\n")
            trimmed_anchors.append(anchors[j])
        i = j + 1

    # 3. Collapse runs of 4+ newlines to 3.
    collapsed_chars: list[str] = []
    collapsed_anchors: list[int] = []
    r = 0
    while r < len(trimmed_chars):
        if trimmed_chars[r] == "\n":
            s = r
            while r < len(trimmed_chars) and trimmed_chars[r] == "\n":
                r += 1
            for t in range(min(r - s, 3)):
                collapsed_chars.append("\n")
                collapsed_anchors.append(trimmed_anchors[s + t])
        else:
            collapsed_chars.append(trimmed_chars[r])
            collapsed_anchors.append(trimmed_anchors[r])
            r += 1

    # 4. Strip leading/trailing whitespace of the whole document.
    start = 0
    while start < len(collapsed_chars) and collapsed_chars[start] in " \t\n":
        start += 1
    end = len(collapsed_chars)
    while end > start and collapsed_chars[end - 1] in " \t\n":
        end -= 1

    prepared = "".join(collapsed_chars[start:end])
    final_anchors = collapsed_anchors[start:end]
    return prepared, final_anchors, warnings


def _remap_segments(
    segments: list[TextSegmentModel], anchors: list[int]
) -> list[TextSegmentModel]:
    """Map raw-offset segments to prepared-text offsets; drop empty ones."""

    if not segments or not anchors:
        return []
    remapped: list[TextSegmentModel] = []
    for seg in segments:
        ps = bisect_left(anchors, seg.raw_start)
        pe = bisect_left(anchors, seg.raw_end)
        if pe <= ps:
            continue
        data = seg.model_dump()
        data["prepared_start"] = ps
        data["prepared_end"] = pe
        remapped.append(TextSegmentModel.model_validate(data))
    return remapped


def prepare_document_text(
    context: ExecutionContext, input_model: DocumentTextPreparationInput
) -> DocumentTextPreparationOutput:
    """Normalize raw extracted document text.

    Args:
        context: Execution context with run, project, and actor identifiers.
        input_model: Validated input containing filename and raw_text.

    Returns:
        DocumentTextPreparationOutput with normalized text and metadata.

    Raises:
        ValueError: If input validation fails (blank filename).
    """
    original_text = input_model.raw_text
    original_character_count = len(original_text)

    prepared_text, anchors, warnings = _normalize_with_anchors(original_text)
    prepared_character_count = len(prepared_text)
    is_empty = prepared_text.strip() == ""
    word_count = len(prepared_text.split())
    remapped = _remap_segments(input_model.segments.segments, anchors)

    return DocumentTextPreparationOutput(
        filename=input_model.filename,
        prepared_text=prepared_text,
        original_character_count=original_character_count,
        prepared_character_count=prepared_character_count,
        word_count=word_count,
        is_empty=is_empty,
        warnings=warnings,
        segments=TextSegmentBatch(segments=remapped),
    )


DOCUMENT_TEXT_PREPARATION_METADATA = TaskMetadata(
    task_type="iso27001.document_text_preparation",
    version="1.0.0",
    name="Document Text Preparation",
    description=(
        "Normalizes raw extracted document text: CRLF/CR to LF, trailing "
        "whitespace trimmed per line, 3+ consecutive empty lines collapsed "
        "to two, and leading/trailing document whitespace stripped. "
        "Deterministic text-only normalization with no AI processing."
    ),
    input_schema=DocumentTextPreparationInput,
    output_schema=DocumentTextPreparationOutput,
    required_permissions=[],
    retry_policy=None,
    handler=prepare_document_text,
)
