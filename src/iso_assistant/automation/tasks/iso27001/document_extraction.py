"""ISO 27001 document text extraction task handler.

Extracts text content from compliance documents (PDF, DOCX, XLSX) using the
existing ExtractorFactory. This is the first real ISO 27001 task integrated
with the Workflow Execution Engine.

The handler is a pure function: it takes an ExecutionContext and an input
Pydantic model, calls the existing ExtractorFactory business service, and
returns an output Pydantic model. It does not start workflows, invoke the
executor, perform DAG scheduling, access the database, or call external AI.
"""

from __future__ import annotations

import base64
import binascii

from pydantic import BaseModel, Field

from iso_assistant.automation.contracts import ExecutionContext, TaskMetadata
from iso_assistant.automation.tasks.iso27001.document_chunk import (
    TextSegmentBatch,
    TextSegmentModel,
)
from iso_assistant.config import settings
from iso_assistant.extractors.base import DocumentExtractionError, ExtractedDocument
from iso_assistant.extractors.factory import ExtractorFactory


class DocumentExtractionInput(BaseModel):
    """Input for document text extraction.

    ``content_b64`` carries the document bytes as base64 so the value is
    JSON-compatible and can be supplied through :class:`LiteralInput` in a
    workflow input mapping.
    """

    filename: str = Field(
        ..., min_length=1, description="Original document filename"
    )
    content_b64: str = Field(
        ..., min_length=1, description="Base64-encoded document content"
    )

    model_config = {"extra": "forbid"}


class DocumentExtractionOutput(BaseModel):
    """Output from document text extraction.

    Mirrors the fields of :class:`ExtractedDocument` as a Pydantic model so
    the result can be validated and serialized by the execution engine.
    """

    filename: str = Field(description="Original document filename")
    file_type: str = Field(description="Detected file type (PDF, DOCX, XLSX)")
    extraction_status: str = Field(
        description="Extraction status: SUCCESS, EMPTY, PARTIAL, FAILED"
    )
    raw_text: str = Field(description="Extracted text content")
    character_count: int = Field(description="Total character count")
    word_count: int = Field(description="Estimated word count")
    page_count: int = Field(
        description="Page count (PDF) or 1 for non-PDF formats"
    )
    sheet_count: int = Field(
        description="Sheet count (XLSX) or 0 for non-XLSX formats"
    )
    table_count: int = Field(description="Structural table count")
    warnings: list[str] = Field(
        default_factory=list, description="Extraction warnings"
    )
    metadata: dict[str, str] = Field(
        default_factory=dict, description="Extraction metadata"
    )
    segments: TextSegmentBatch = Field(
        default_factory=TextSegmentBatch,
        description="Source provenance segments for the extracted text",
    )

    model_config = {"extra": "forbid"}


def extract_document_handler(
    context: ExecutionContext, input_model: DocumentExtractionInput
) -> DocumentExtractionOutput:
    """Extract text content from an ISO 27001 compliance document.

    Uses the existing :class:`ExtractorFactory` to resolve the appropriate
    extractor based on file extension, then extracts text and metadata.

    The handler is stateless and side-effect free: no database access, no
    file persistence, no AI calls, no workflow orchestration.

    Args:
        context: Execution context with run, project, and actor identifiers.
        input_model: Validated input containing filename and base64 content.

    Returns:
        DocumentExtractionOutput with extracted text and metadata.

    Raises:
        ValueError: If the base64 content is invalid, the file extension is
            unsupported, or document extraction fails.
    """
    max_size_bytes = settings.max_file_size_bytes

    # Pre-decode guard: Base64 encodes 3 bytes into 4 characters, so a
    # document of max_size_bytes bytes needs at most
    # 4 * ceil(max_size_bytes / 3) encoded characters. Reject strings longer
    # than this bound before allocating decoded memory.
    max_encoded_len = 4 * ((max_size_bytes + 2) // 3)
    if len(input_model.content_b64) > max_encoded_len:
        max_mb = max_size_bytes / (1024 * 1024)
        raise ValueError(
            f"Document exceeds maximum allowed size ({max_mb:.1f} MB)."
        )

    try:
        content_bytes = base64.b64decode(input_model.content_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError(f"Invalid base64 content: {exc}") from exc

    # Exact post-decode check against the configured limit.
    if len(content_bytes) > max_size_bytes:
        max_mb = max_size_bytes / (1024 * 1024)
        raise ValueError(
            f"Document exceeds maximum allowed size ({max_mb:.1f} MB)."
        )

    try:
        extractor = ExtractorFactory.get_extractor(input_model.filename)
        extracted: ExtractedDocument = extractor.extract(
            content_bytes, input_model.filename
        )
    except DocumentExtractionError as exc:
        raise ValueError(f"Document extraction failed: {exc}") from exc

    return DocumentExtractionOutput(
        filename=extracted.filename,
        file_type=extracted.file_type,
        extraction_status=extracted.extraction_status,
        raw_text=extracted.raw_text,
        character_count=extracted.character_count,
        word_count=extracted.estimated_word_count,
        page_count=extracted.page_count,
        sheet_count=extracted.sheet_count,
        table_count=extracted.table_count,
        warnings=list(extracted.warnings),
        metadata={str(k): str(v) for k, v in extracted.metadata.items()},
        segments=TextSegmentBatch(
            segments=[
                TextSegmentModel.model_validate(s.__dict__) for s in extracted.segments
            ]
        ),
    )


DOCUMENT_EXTRACTION_METADATA = TaskMetadata(
    task_type="iso27001.document_extraction",
    version="1.0.0",
    name="Document Text Extraction",
    description=(
        "Extracts text content from ISO 27001 compliance documents "
        "(PDF, DOCX, XLSX) for use in gap analysis, Statement of "
        "Applicability, and control mapping workflows."
    ),
    input_schema=DocumentExtractionInput,
    output_schema=DocumentExtractionOutput,
    required_permissions=[],
    retry_policy=None,
    handler=extract_document_handler,
)
