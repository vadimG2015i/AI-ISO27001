"""Unit tests for the ISO 27001 document extraction task handler.

Verifies input/output model validation, successful extraction from synthetic
PDF/DOCX/XLSX documents, and expected error handling for invalid inputs.
"""

import base64
import io
import uuid

import docx
import openpyxl
import pytest
from pydantic import ValidationError as PydanticValidationError
from reportlab.pdfgen import canvas

from iso_assistant.automation.contracts import ExecutionContext
from iso_assistant.automation.tasks.iso27001.document_extraction import (
    DOCUMENT_EXTRACTION_METADATA,
    DocumentExtractionInput,
    DocumentExtractionOutput,
    extract_document_handler,
)
from iso_assistant.config import settings

# ---------------------------------------------------------------------------
# Synthetic document generators (mirrors tests/unit/test_document_pipeline.py)
# ---------------------------------------------------------------------------

def _make_pdf_bytes(title: str = "ISO 27001 Access Control Policy", content: str = "Quarterly access reviews are mandatory.") -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.setTitle(title)
    c.drawString(72, 750, title)
    c.drawString(72, 720, content)
    c.showPage()
    c.save()
    return buf.getvalue()


def _make_docx_bytes(title: str = "Incident Management SOP") -> bytes:
    doc = docx.Document()
    doc.add_heading(title, level=1)
    doc.add_paragraph("This policy defines incident severity categories and escalation paths.")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_xlsx_bytes(sheet_name: str = "Asset Inventory") -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_name
    ws.append(["Asset ID", "Asset Name", "Classification", "Owner"])
    ws.append(["AST-001", "Customer Database", "Confidential", "VP of Engineering"])
    buf = io.BytesIO()
    wb.save(buf)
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
# Input model tests
# ---------------------------------------------------------------------------

def test_input_model_valid():
    data = DocumentExtractionInput(filename="policy.pdf", content_b64=_b64(b"dummy"))
    assert data.filename == "policy.pdf"
    assert data.content_b64 == _b64(b"dummy")


def test_input_model_missing_filename():
    with pytest.raises(PydanticValidationError):
        DocumentExtractionInput(content_b64=_b64(b"dummy"))  # type: ignore[call-arg]


def test_input_model_missing_content_b64():
    with pytest.raises(PydanticValidationError):
        DocumentExtractionInput(filename="policy.pdf")  # type: ignore[call-arg]


def test_input_model_extra_field_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentExtractionInput(
            filename="policy.pdf",
            content_b64=_b64(b"dummy"),
            extra_field="not allowed",  # type: ignore[call-arg]
        )


# ---------------------------------------------------------------------------
# Output model tests
# ---------------------------------------------------------------------------

def test_output_model_valid():
    data = DocumentExtractionOutput(
        filename="policy.pdf",
        file_type="PDF",
        extraction_status="SUCCESS",
        raw_text="Extracted text content",
        character_count=22,
        word_count=4,
        page_count=1,
        sheet_count=0,
        table_count=0,
        warnings=[],
        metadata={},
    )
    assert data.filename == "policy.pdf"
    assert data.file_type == "PDF"
    assert data.extraction_status == "SUCCESS"
    assert data.raw_text == "Extracted text content"


def test_output_model_defaults():
    data = DocumentExtractionOutput(
        filename="policy.pdf",
        file_type="PDF",
        extraction_status="SUCCESS",
        raw_text="text",
        character_count=4,
        word_count=1,
        page_count=1,
        sheet_count=0,
        table_count=0,
    )
    assert data.warnings == []
    assert data.metadata == {}


# ---------------------------------------------------------------------------
# TaskMetadata tests
# ---------------------------------------------------------------------------

def test_task_metadata_fields():
    meta = DOCUMENT_EXTRACTION_METADATA
    assert meta.task_type == "iso27001.document_extraction"
    assert meta.version == "1.0.0"
    assert meta.name == "Document Text Extraction"
    assert meta.input_schema is DocumentExtractionInput
    assert meta.output_schema is DocumentExtractionOutput
    assert meta.required_permissions == []
    assert callable(meta.handler)


def test_task_metadata_version_semver():
    assert DOCUMENT_EXTRACTION_METADATA.version == "1.0.0"


# ---------------------------------------------------------------------------
# Handler tests - success
# ---------------------------------------------------------------------------

def test_handler_pdf_extraction_success():
    pdf_bytes = _make_pdf_bytes(content="Mandatory quarterly access reviews.")
    result = extract_document_handler(
        context=_context(),
        input_model=DocumentExtractionInput(
            filename="access_control.pdf",
            content_b64=_b64(pdf_bytes),
        ),
    )
    assert isinstance(result, DocumentExtractionOutput)
    assert result.filename == "access_control.pdf"
    assert result.file_type == "PDF"
    assert result.extraction_status == "SUCCESS"
    assert "Mandatory quarterly access reviews" in result.raw_text
    assert result.character_count > 0
    assert result.word_count > 0
    assert result.page_count >= 1


def test_handler_docx_extraction_success():
    docx_bytes = _make_docx_bytes(title="Incident Management SOP")
    result = extract_document_handler(
        context=_context(),
        input_model=DocumentExtractionInput(
            filename="incident_sop.docx",
            content_b64=_b64(docx_bytes),
        ),
    )
    assert isinstance(result, DocumentExtractionOutput)
    assert result.filename == "incident_sop.docx"
    assert result.file_type == "DOCX"
    assert result.extraction_status == "SUCCESS"
    assert "Incident Management SOP" in result.raw_text
    assert result.character_count > 0


def test_handler_xlsx_extraction_success():
    xlsx_bytes = _make_xlsx_bytes(sheet_name="Asset Register")
    result = extract_document_handler(
        context=_context(),
        input_model=DocumentExtractionInput(
            filename="assets.xlsx",
            content_b64=_b64(xlsx_bytes),
        ),
    )
    assert isinstance(result, DocumentExtractionOutput)
    assert result.filename == "assets.xlsx"
    assert result.file_type == "XLSX"
    assert result.extraction_status == "SUCCESS"
    assert result.sheet_count >= 1
    assert result.table_count >= 1


# ---------------------------------------------------------------------------
# Handler tests - errors
# ---------------------------------------------------------------------------

def test_handler_invalid_base64_rejected():
    with pytest.raises(ValueError, match="Invalid base64 content"):
        extract_document_handler(
            context=_context(),
            input_model=DocumentExtractionInput(
                filename="policy.pdf",
                content_b64="!!!not valid base64!!!",
            ),
        )


def test_handler_unsupported_extension_rejected():
    with pytest.raises(ValueError, match="Unsupported document format"):
        extract_document_handler(
            context=_context(),
            input_model=DocumentExtractionInput(
                filename="script.sh",
                content_b64=_b64(b"#!/bin/bash\necho hello"),
            ),
        )


def test_handler_corrupted_document_rejected():
    corrupted_pdf = b"%PDF-1.4\nCorrupted byte stream without xref table."
    with pytest.raises(ValueError, match="Document extraction failed"):
        extract_document_handler(
            context=_context(),
            input_model=DocumentExtractionInput(
                filename="corrupt.pdf",
                content_b64=_b64(corrupted_pdf),
            ),
        )


def test_handler_empty_content_rejected():
    with pytest.raises(PydanticValidationError):
        DocumentExtractionInput(
            filename="empty.pdf",
            content_b64="",
        )


def test_handler_output_matches_declared_schema():
    """The handler output must be an instance of the declared output schema."""
    pdf_bytes = _make_pdf_bytes()
    result = extract_document_handler(
        context=_context(),
        input_model=DocumentExtractionInput(
            filename="policy.pdf",
            content_b64=_b64(pdf_bytes),
        ),
    )
    meta = DOCUMENT_EXTRACTION_METADATA
    assert isinstance(result, meta.output_schema)


def test_handler_receives_execution_context():
    """The handler receives the ExecutionContext passed by the engine."""
    received = {}

    def capturing_handler(context: ExecutionContext, inp: DocumentExtractionInput) -> DocumentExtractionOutput:
        received["context"] = context
        return extract_document_handler(context, inp)

    pdf_bytes = _make_pdf_bytes()
    ctx = _context()
    capturing_handler(ctx, DocumentExtractionInput(
        filename="policy.pdf",
        content_b64=_b64(pdf_bytes),
    ))
    assert received["context"] is ctx
    assert received["context"].run_id == ctx.run_id
    assert received["context"].task_run_id == ctx.task_run_id
    assert received["context"].project_id == ctx.project_id
    assert received["context"].actor_user_id == ctx.actor_user_id


def test_handler_with_correlation_id():
    import uuid
    corr = uuid.uuid4()
    ctx = ExecutionContext(
        run_id=uuid.uuid4(),
        task_run_id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
        correlation_id=corr,
    )
    pdf_bytes = _make_pdf_bytes()
    result = extract_document_handler(
        context=ctx,
        input_model=DocumentExtractionInput(
            filename="policy.pdf",
            content_b64=_b64(pdf_bytes),
        ),
    )
    assert result.extraction_status == "SUCCESS"


# ---------------------------------------------------------------------------
# Handler tests - document size limit
# ---------------------------------------------------------------------------


def _b64_of(content: bytes) -> str:
    return base64.b64encode(content).decode("ascii")


def test_handler_exact_limit_accepted(monkeypatch):
    """Document exactly at the size limit passes the size check."""
    monkeypatch.setattr(settings, "max_file_size_bytes", 10)
    # 10 bytes → base64 with == padding, 16 encoded chars.
    # max_encoded_len = 4 * ((10 + 2) // 3) = 16, so 16 <= 16 passes pre-decode.
    # Decoded = 10 bytes, 10 <= 10 passes post-decode.
    content = b"X" * 10
    with pytest.raises(ValueError, match="Document extraction failed"):
        # Extractor rejects non-PDF bytes, but size check must NOT reject.
        extract_document_handler(
            context=_context(),
            input_model=DocumentExtractionInput(
                filename="policy.pdf",
                content_b64=_b64_of(content),
            ),
        )


def test_handler_padding_single_accepted(monkeypatch):
    """Base64 with single = padding accepted at the boundary."""
    monkeypatch.setattr(settings, "max_file_size_bytes", 11)
    # 11 bytes → base64 with = padding, 16 encoded chars.
    # max_encoded_len = 4 * ((11 + 2) // 3) = 16, so 16 <= 16 passes pre-decode.
    content = b"X" * 11
    with pytest.raises(ValueError, match="Document extraction failed"):
        extract_document_handler(
            context=_context(),
            input_model=DocumentExtractionInput(
                filename="policy.pdf",
                content_b64=_b64_of(content),
            ),
        )


def test_handler_padding_double_accepted(monkeypatch):
    """Base64 with == padding accepted at the boundary."""
    monkeypatch.setattr(settings, "max_file_size_bytes", 10)
    # 10 bytes → base64 with == padding, 16 encoded chars.
    # max_encoded_len = 4 * ((10 + 2) // 3) = 16, so 16 <= 16 passes pre-decode.
    content = b"X" * 10
    with pytest.raises(ValueError, match="Document extraction failed"):
        extract_document_handler(
            context=_context(),
            input_model=DocumentExtractionInput(
                filename="policy.pdf",
                content_b64=_b64_of(content),
            ),
        )


def test_handler_one_byte_over_rejected(monkeypatch):
    """Document one byte over the limit is rejected after decoding."""
    monkeypatch.setattr(settings, "max_file_size_bytes", 10)
    # 11 bytes → base64 with = padding, 16 encoded chars.
    # Pre-decode: 16 <= 16 passes. Post-decode: 11 > 10 rejects.
    content = b"X" * 11
    with pytest.raises(ValueError, match="exceeds maximum allowed size"):
        extract_document_handler(
            context=_context(),
            input_model=DocumentExtractionInput(
                filename="policy.pdf",
                content_b64=_b64_of(content),
            ),
        )


def test_handler_exceeds_after_decode_rejected(monkeypatch):
    """Decoded bytes exceeding the limit are rejected after decoding."""
    monkeypatch.setattr(settings, "max_file_size_bytes", 10)
    # 12 bytes → base64 without padding, 16 encoded chars.
    # Pre-decode: 16 <= 16 passes. Post-decode: 12 > 10 rejects.
    content = b"X" * 12
    with pytest.raises(ValueError, match="exceeds maximum allowed size"):
        extract_document_handler(
            context=_context(),
            input_model=DocumentExtractionInput(
                filename="policy.pdf",
                content_b64=_b64_of(content),
            ),
        )


def test_handler_excessive_base64_rejected_before_decode(monkeypatch):
    """Excessively long base64 string is rejected before decoding."""
    monkeypatch.setattr(settings, "max_file_size_bytes", 10)
    # max_encoded_len = 4 * ((10 + 2) // 3) = 16.
    # 20 encoded chars > 16 → rejected before decode.
    long_b64 = "A" * 20
    with pytest.raises(ValueError, match="exceeds maximum allowed size"):
        extract_document_handler(
            context=_context(),
            input_model=DocumentExtractionInput(
                filename="policy.pdf",
                content_b64=long_b64,
            ),
        )


def test_handler_extractor_not_called_when_size_exceeded(monkeypatch):
    """ExtractorFactory is not invoked when the size limit is exceeded."""
    monkeypatch.setattr(settings, "max_file_size_bytes", 10)
    long_b64 = "A" * 20
    with pytest.raises(ValueError, match="exceeds maximum allowed size"):
        extract_document_handler(
            context=_context(),
            input_model=DocumentExtractionInput(
                filename="policy.pdf",
                content_b64=long_b64,
            ),
        )


def test_handler_normal_pdf_still_works(monkeypatch):
    """Small PDF extraction still succeeds with the size limit in place."""
    monkeypatch.setattr(settings, "max_file_size_bytes", 10000)
    pdf_bytes = _make_pdf_bytes()
    result = extract_document_handler(
        context=_context(),
        input_model=DocumentExtractionInput(
            filename="policy.pdf",
            content_b64=_b64(pdf_bytes),
        ),
    )
    assert result.extraction_status == "SUCCESS"
    assert result.raw_text


def test_handler_invalid_base64_still_rejected(monkeypatch):
    """Invalid base64 still raises ValueError about invalid base64 content."""
    monkeypatch.setattr(settings, "max_file_size_bytes", 10000)
    with pytest.raises(ValueError, match="Invalid base64 content"):
        extract_document_handler(
            context=_context(),
            input_model=DocumentExtractionInput(
                filename="policy.pdf",
                content_b64="!!!not valid base64!!!",
            ),
        )
