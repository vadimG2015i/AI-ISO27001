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

from iso_assistant.analysis.context import (
    get_current_document_id,
    use_document_filename,
    use_document_id,
)
from iso_assistant.automation.contracts import ExecutionContext, TaskMetadata
from iso_assistant.automation.errors import (
    DocumentAnalyzerError,
    InvalidDocumentFindingError,
)
from iso_assistant.automation.tasks.iso27001.document_chunk import (
    DocumentChunk,
    DocumentChunkBatch,
    TextSegmentBatch,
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
    document_id: str | None = Field(
        default=None,
        description="Persisted document identifier for finding traceability",
    )
    chunk_batch: DocumentChunkBatch = Field(
        default_factory=DocumentChunkBatch,
        description="Batch of prepared document chunks to analyze",
    )
    segments: TextSegmentBatch = Field(
        default_factory=TextSegmentBatch,
        description="Prepared-text provenance segments for source resolution",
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
        ..., ge=0, description="Absolute inclusive start offset within the original source document (not local to the chunk)"
    )
    source_end_offset: int = Field(
        ..., ge=0, description="Absolute exclusive end offset within the original source document (not local to the chunk)"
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

    from iso_assistant.analysis.collector import use_segments

    try:
        # Publish the filename for filename-agnostic analyzers (e.g. the
        # semantic analysis adapter) via the per-execution context.
        with use_document_filename(input_model.filename), use_document_id(
            input_model.document_id or get_current_document_id()
        ), use_segments(input_model.segments.segments):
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
