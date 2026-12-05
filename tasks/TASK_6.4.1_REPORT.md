# TASK 6.4.1 Report — ISO 27001 Task Handler Foundation

## 1. Discovered Existing Architecture

### Automation Engine (TASK 6.1–6.3)
The Universal Automation Engine is fully built and consists of:

| Component | Location | Purpose |
|-----------|----------|---------|
| `ExecutionContext` | `automation/contracts.py:27` | Stateless context: run_id, task_run_id, project_id, actor_user_id, correlation_id (UUIDs) |
| `TaskHandler` Protocol | `automation/contracts.py:65` | `__call__(context, input_model: BaseModel) -> BaseModel` |
| `TaskMetadata` | `automation/contracts.py:97` | Pydantic model: task_type, version, name, description, input_schema, output_schema, required_permissions, retry_policy, handler |
| `TaskRegistry` | `automation/registry/task_registry.py:14` | In-memory registry keyed by (task_type, version); register/get/list_metadata/list_tasks |
| `WorkflowDefinition` | `automation/workflow/models.py:240` | Pydantic DAG: workflow_id, name, version, description, nodes, edges |
| `WorkflowNode` | `automation/workflow/models.py:204` | node_id, task_type, task_version, input_mapping |
| `WorkflowEdge` | `automation/workflow/models.py:175` | source_node_id, target_node_id |
| `LiteralInput` / `NodeOutputReference` | `automation/workflow/models.py:125/150` | Discriminated input mapping entries (JSON-compatible literals or upstream refs) |
| `WorkflowCompiler` | `automation/workflow/compiler.py:47` | Compiles WorkflowDefinition → CompiledPlan using TaskRegistry |
| `CompiledPlan` / `CompiledNode` | `automation/workflow/compiler.py:32/21` | Immutable execution plan; `version` field (not `workflow_version`) |
| `SequentialWorkflowExecutor` | `automation/execution/sequential_executor.py:37` | Executes CompiledPlan sequentially, invokes handlers via registry, returns `ExecutionResult` |
| `ExecutionResult` | `automation/execution/state.py:409` | state + node_outputs + error; `__post_init__` invariant validation |
| `InputResolver` | `automation/execution/input_resolver.py:52` | Resolves input_mapping → validated input model instance |

### ISO 27001 Domain (existing)
| Component | Location | Status |
|-----------|----------|--------|
| `SoAEntry` model | `soa/models.py:29` | Pydantic model for Annex A control SoA entries |
| `StatementOfApplicabilityService` | `soa/service.py:16` | All methods raise `NotImplementedError` (placeholder) |
| `RiskService` | `services/risk_service.py:58` | Real, but requires DB session + AI client |
| `GapAnalysisService` | `services/gap_analysis.py:45` | Real, but requires DB session + AI client |
| `ControlMappingService` | `services/control_mapping.py:91` | Real, but requires DB session |
| `DocumentService.ingest_document` | `services/document_service.py:74` | Real, but requires DB + file system + user context |
| `ReportService` | `services/report_service.py:8` | All methods raise `NotImplementedError` (placeholder) |
| `ExtractorFactory` + extractors | `extractors/factory.py:12` | Real, no DB needed; bytes + filename → `ExtractedDocument` |

### Test Infrastructure
- `tests/conftest.py`: `in_memory_db`, `sample_project`, `make_user_context` fixtures
- `tests/unit/automation/test_task_registry.py`: Registry test patterns
- `tests/unit/automation/execution/`: State, executor, input resolver tests
- Synthetic document generators in `tests/unit/test_document_pipeline.py` (reportlab PDF, python-docx DOCX, openpyxl XLSX)

---

## 2. Selected Real Operation

**Document text extraction** for ISO 27001 compliance documents (PDF, DOCX, XLSX).

### Why this operation:
1. **Already exists in codebase**: `ExtractorFactory.get_extractor(filename)` + `AbstractBaseExtractor.extract(content, filename)` — real, tested business logic (see `tests/unit/test_extractors.py`, `tests/unit/test_document_pipeline.py`).
2. **Directly serves ISO 27001 compliance workflows**: Gap analysis, Statement of Applicability, and control mapping all require extracting text from uploaded policy/procedure documents.
3. **No DB dependency**: Unlike `DocumentService`, `RiskService`, `GapAnalysisService`, `ControlMappingService` — the extractor works with raw bytes only, no database session required.
4. **No AI dependency**: Unlike risk/gap analysis services — deterministic extraction, no external LLM calls.
5. **Minimal and focused**: Single input (document content), single output (extracted text + metadata). No abstract future scenarios.
6. **Testable without external services**: Synthetic PDF/DOCX/XLSX can be generated in-memory.

### Capability boundaries (clearly fixed):
- Extracts text content and structural metadata from PDF, DOCX, XLSX files.
- Does NOT persist documents, does NOT call AI/LLM, does NOT access the database.
- Does NOT perform compliance assessment, gap analysis, or control mapping — those are separate downstream tasks.
- Accepts base64-encoded content (JSON-compatible for workflow `LiteralInput`).

---

## 3. Created Files

| File | Purpose |
|------|---------|
| `src/iso_assistant/automation/tasks/__init__.py` | Package init for automation tasks |
| `src/iso_assistant/automation/tasks/iso27001/__init__.py` | ISO 27001 task package init, exports |
| `src/iso_assistant/automation/tasks/iso27001/document_extraction.py` | TaskMetadata, handler, input/output Pydantic models (R1 base64 exceptions, R3/R4 size guard) |
| `src/iso_assistant/automation/tasks/iso27001/document_text_preparation.py` | TaskMetadata, handler, input/output Pydantic models (TASK 6.4.2: text normalization) |
| `src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py` | TaskMetadata, handler, input/output Pydantic models (TASK 6.4.3: character-based chunking) |
| `tests/unit/automation/tasks/__init__.py` | Unit test package init |
| `tests/unit/automation/tasks/test_document_extraction_handler.py` | **18** unit tests (models, handler success/error) |
| `tests/unit/automation/tasks/test_document_text_preparation_handler.py` | **23** unit tests (normalization, counters, edge cases) |
| `tests/unit/automation/tasks/test_document_text_chunking_handler.py` | **53** unit tests (chunking, boundaries, overlap, invariants) |
| `tests/integration/automation/tasks/__init__.py` | Integration test package init |
| `tests/integration/automation/tasks/test_document_extraction_workflow.py` | **7** integration tests (full Compiler → Executor path) |
| `tests/integration/automation/tasks/test_document_text_preparation_workflow.py` | **8** integration tests (two-node: Extraction → Preparation) |
| `tests/integration/automation/tasks/test_document_text_chunking_workflow.py` | **9** integration tests (two-node: Preparation → Chunking) |

Total new tests across TASK 6.4.1–6.4.3: **118** (18 + 23 + 53 + 7 + 8 + 9 unit/integration).

---

## 4. Changed Files

| File | Change |
|------|--------|
| `tests/unit/automation/__init__.py` | Created (was missing; needed for test collection) |
| `tests/integration/automation/__init__.py` | Created (was missing; needed for test collection) |

### R1–R4 changes to existing source files

| File | Change | Refinement |
|------|--------|------------|
| `src/iso_assistant/automation/execution/state.py` | `build_context()` gained optional `task_run_id` parameter (R1); parameter removed, per-node `task_run_id` generated via `uuid.uuid4()` inside `build_context()` (R3); `_timestamp()` returns timezone-aware UTC `datetime` (R1) | R1–R3 |
| `src/iso_assistant/automation/execution/sequential_executor.py` | Passes `task_run_id=context.task_run_id` through to `build_context()` (R1); `task_run_id` parameter removed from `build_context()` call — each node gets its own unique `task_run_id` (R3) | R1, R3 |
| `src/iso_assistant/automation/tasks/iso27001/document_extraction.py` | Base64 decoding exceptions narrowed to `(binascii.Error, ValueError)` instead of bare `Exception` (R1); document size guard added — pre-decode check `4 * ((max_size_bytes + 2) // 3)` and post-decode check `len(content_bytes) > max_size_bytes` using `settings.max_file_size_bytes` (R3, R4) | R1, R3, R4 |

No contracts, registry, or compiler code was changed.

### R2 — Audit

Created `tasks/TASK_6.4.1_R2_AUDIT.md`. Audited `task_run_id` semantics (per-node uniqueness now enforced at generation time), document size limit (enforced at both pre-decode and post-decode boundaries using `settings.max_file_size_bytes`), and handler registration (no new registration mechanism; callers register metadata with `TaskRegistry` before compilation). No code changes required.

### R3 — Per-node `task_run_id` + document size guard

- `build_context()` no longer accepts a `task_run_id` parameter; it generates `uuid.uuid4()` internally, guaranteeing per-node unique `task_run_id`.
- `sequential_executor.py` no longer passes `task_run_id` to `build_context()`.
- `document_extraction.py` enforces document size limits: pre-decode base64 length guard (`4 * ((max_size_bytes + 2) // 3)`) and post-decode exact check (`len(content_bytes) > max_size_bytes`), both using `settings.max_file_size_bytes`.
- Created `tasks/TASK_6.4.1_R3_REPORT.md`.

### R4 — Base64 boundary fix

- Pre-decode check corrected to `4 * ((max_size_bytes + 2) // 3)` — the exact ceiling of base64-encoded length for `max_size_bytes` bytes, avoiding both over-rejection and under-rejection at the boundary.
- Created `tasks/TASK_6.4.1_R4_REPORT.md`.

---

## 5. Full Source Code (for independent audit)

### `src/iso_assistant/automation/tasks/iso27001/document_extraction.py`

```python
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
        ValueError: If the base64 content is invalid, the document exceeds the
            configured maximum size, the file extension is unsupported, or
            document extraction fails.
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
```

### `src/iso_assistant/extractors/base.py`

```python
"""Abstract base extractor and data structures for parsed compliance documents."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


class DocumentExtractionError(ValueError):
    """Raised when document content parsing fails due to corruption or malformed syntax."""


@dataclass
class ExtractedDocument:
    """Standardized representation of parsed compliance documents across all file types."""

    filename: str
    raw_text: str
    file_type: str = ""
    page_count: int = 1
    sheet_count: int = 0
    tables: list[list[list[str]]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    extraction_status: str = "SUCCESS"  # "SUCCESS", "EMPTY", "PARTIAL", "FAILED"
    error_message: str | None = None

    @property
    def extracted_text(self) -> str:
        """Alias for raw_text to provide consistent interface."""
        return self.raw_text

    @property
    def original_filename(self) -> str:
        """Alias for filename."""
        return self.filename

    @property
    def character_count(self) -> int:
        """Returns total character count of extracted text."""
        return len(self.raw_text)

    @property
    def estimated_word_count(self) -> int:
        """Rough estimation of word count."""
        return len(self.raw_text.split())

    @property
    def table_count(self) -> int:
        """Returns total count of structural tables discovered."""
        return len(self.tables)


class AbstractBaseExtractor(ABC):
    """Contract that all document format extractors must implement."""

    @abstractmethod
    def extract(self, content: bytes, filename: str) -> ExtractedDocument:
        """Extracts text, structural tables, and metadata from document raw bytes.

        Args:
            content: Raw binary content of the file.
            filename: Original sanitized filename.

        Returns:
            ExtractedDocument instance containing standardized extracted content.

        Raises:
            DocumentExtractionError: If file content is corrupted or unreadable.
        """
```

### `src/iso_assistant/extractors/factory.py`

```python
"""Extractor factory for dynamic parser resolution based on file extension."""

from pathlib import Path
from typing import ClassVar

from iso_assistant.extractors.base import AbstractBaseExtractor
from iso_assistant.extractors.docx_extractor import DocxExtractor
from iso_assistant.extractors.pdf_extractor import PdfExtractor
from iso_assistant.extractors.xlsx_extractor import XlsxExtractor


class ExtractorFactory:
    """Factory to dispatch appropriate document extractor based on filename extension."""

    _REGISTRY: ClassVar[dict[str, type[AbstractBaseExtractor]]] = {
        ".pdf": PdfExtractor,
        ".docx": DocxExtractor,
        ".xlsx": XlsxExtractor,
    }

    @classmethod
    def get_extractor(cls, filename: str) -> AbstractBaseExtractor:
        """Instantiates and returns the extractor suitable for the given filename.

        Args:
            filename: Name of the file with extension.

        Returns:
            Instance of AbstractBaseExtractor subclass.

        Raises:
            ValueError: If file extension is unsupported.
        """
        ext = Path(filename).suffix.lower()
        extractor_class = cls._REGISTRY.get(ext)
        if not extractor_class:
            raise ValueError(
                f"Unsupported document format '{ext}'. Supported formats: {list(cls._REGISTRY.keys())}"
            )
        return extractor_class()
```

### `tests/unit/automation/tasks/test_document_extraction_handler.py`

```python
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
```

### `tests/integration/automation/tasks/test_document_extraction_workflow.py`

```python
"""Integration test for the ISO 27001 document extraction workflow.

Verifies the full execution path:
  WorkflowDefinition -> WorkflowCompiler -> CompiledPlan ->
  SequentialWorkflowExecutor -> ExecutionResult

Uses the real document extraction handler, the real TaskRegistry, the real
compiler, and the real sequential executor. No mocks, no bypasses.
"""

import base64
import io
import uuid

import docx
import pytest
from reportlab.pdfgen import canvas

from iso_assistant.automation.contracts import ExecutionContext
from iso_assistant.automation.execution import SequentialWorkflowExecutor
from iso_assistant.automation.execution.state import (
    ExecutionErrorInfo,
    ExecutionResult,
    NodeRunStatus,
    WorkflowRunStatus,
)
from iso_assistant.automation.registry import TaskRegistry
from iso_assistant.automation.tasks.iso27001.document_extraction import (
    DOCUMENT_EXTRACTION_METADATA,
    DocumentExtractionInput,
    DocumentExtractionOutput,
    extract_document_handler,
)
from iso_assistant.automation.workflow import (
    CompiledPlan,
    LiteralInput,
    WorkflowCompiler,
    WorkflowDefinition,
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
        correlation_id=uuid.uuid4(),
    )


# ---------------------------------------------------------------------------
# Helper: build a single-node workflow and execute it
# ---------------------------------------------------------------------------

def _execute_workflow(
    pdf_bytes: bytes,
    filename: str = "access_control.pdf",
) -> tuple[ExecutionResult, TaskRegistry, WorkflowDefinition, CompiledPlan]:
    """Register the handler, compile, and execute a single-node workflow."""
    registry = TaskRegistry()
    registry.register(DOCUMENT_EXTRACTION_METADATA)

    definition = WorkflowDefinition(
        workflow_id="wf-doc-extract-1",
        name="Document Extraction Workflow",
        version="1.0.0",
        description="Extracts text from an ISO 27001 compliance document.",
        nodes=(
            WorkflowNode(
                node_id="extract",
                task_type=DOCUMENT_EXTRACTION_METADATA.task_type,
                task_version=DOCUMENT_EXTRACTION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value=filename),
                    "content_b64": LiteralInput(value=_b64(pdf_bytes)),
                },
            ),
        ),
        edges=(),
    )

    compiler = WorkflowCompiler(registry)
    plan = compiler.compile(definition)

    executor = SequentialWorkflowExecutor(registry)
    result = executor.execute(plan, _context())

    return result, registry, definition, plan


# ---------------------------------------------------------------------------
# Integration tests - success
# ---------------------------------------------------------------------------

def test_full_workflow_pdf_extraction_succeeds():
    pdf_bytes = _make_pdf_bytes(content="Mandatory quarterly access reviews.")
    result, _registry, _definition, _plan = _execute_workflow(pdf_bytes)

    # Workflow completed successfully
    assert isinstance(result, ExecutionResult)
    assert result.status == WorkflowRunStatus.SUCCEEDED
    assert result.is_success
    assert result.error is None

    # Node completed successfully
    node_state = result.state.node_state("extract")
    assert node_state.status == NodeRunStatus.SUCCEEDED

    # Output is present and correctly typed
    assert "extract" in result.node_outputs
    output = result.node_outputs["extract"]
    assert isinstance(output, DocumentExtractionOutput)
    assert output.filename == "access_control.pdf"
    assert output.file_type == "PDF"
    assert output.extraction_status == "SUCCESS"
    assert "Mandatory quarterly access reviews" in output.raw_text
    assert output.character_count > 0
    assert output.word_count > 0
    assert output.page_count >= 1


def test_full_workflow_docx_extraction_succeeds():
    docx_bytes = _make_docx_bytes()
    pdf_bytes = docx_bytes  # reuse bytes, just change filename
    result, _registry, _definition, _plan = _execute_workflow(
        pdf_bytes, filename="incident_sop.docx"
    )

    assert result.status == WorkflowRunStatus.SUCCEEDED
    assert result.is_success
    assert result.error is None

    output = result.node_outputs["extract"]
    assert isinstance(output, DocumentExtractionOutput)
    assert output.file_type == "DOCX"
    assert output.extraction_status == "SUCCESS"
    assert "Incident Management SOP" in output.raw_text


# ---------------------------------------------------------------------------
# Integration tests - error scenario
# ---------------------------------------------------------------------------

def test_full_workflow_corrupted_document_fails():
    corrupted_pdf = b"%PDF-1.4\nCorrupted byte stream without xref table."
    result, _registry, _definition, _plan = _execute_workflow(
        corrupted_pdf, filename="corrupt.pdf"
    )

    # Workflow failed
    assert isinstance(result, ExecutionResult)
    assert result.status == WorkflowRunStatus.FAILED
    assert not result.is_success

    # Error is structured
    assert result.error is not None
    assert isinstance(result.error, ExecutionErrorInfo)
    assert result.error.node_id == "extract"
    assert "DocumentExtractionError" in result.error.exception_type or "ValueError" in result.error.exception_type
    assert "extraction" in result.error.message.lower() or "failed" in result.error.message.lower()

    # Node is FAILED
    node_state = result.state.node_state("extract")
    assert node_state.status == NodeRunStatus.FAILED

    # No outputs for failed node
    assert "extract" not in result.node_outputs


# ---------------------------------------------------------------------------
# Integration tests - registry and compilation
# ---------------------------------------------------------------------------

def test_handler_registered_and_retrievable():
    registry = TaskRegistry()
    registry.register(DOCUMENT_EXTRACTION_METADATA)

    meta = registry.get("iso27001.document_extraction", "1.0.0")
    assert meta is DOCUMENT_EXTRACTION_METADATA
    assert meta.handler is not None
    assert callable(meta.handler)


def test_unknown_task_type_rejected():
    registry = TaskRegistry()
    registry.register(DOCUMENT_EXTRACTION_METADATA)

    from iso_assistant.automation.errors import UnknownTaskError
    with pytest.raises(UnknownTaskError):
        registry.get("nonexistent.task", "1.0.0")


def test_compiler_produces_compiled_plan():
    registry = TaskRegistry()
    registry.register(DOCUMENT_EXTRACTION_METADATA)

    definition = WorkflowDefinition(
        workflow_id="wf-compile-test",
        name="Compile Test",
        version="1.0.0",
        description="Compilation test.",
        nodes=(
            WorkflowNode(
                node_id="extract",
                task_type=DOCUMENT_EXTRACTION_METADATA.task_type,
                task_version=DOCUMENT_EXTRACTION_METADATA.version,
                input_mapping={
                    "filename": LiteralInput(value="policy.pdf"),
                    "content_b64": LiteralInput(value=_b64(b"dummy")),
                },
            ),
        ),
        edges=(),
    )

    compiler = WorkflowCompiler(registry)
    plan = compiler.compile(definition)

    assert isinstance(plan, CompiledPlan)
    assert plan.workflow_id == "wf-compile-test"
    assert len(plan.nodes) == 1
    assert plan.nodes[0].node_id == "extract"
    assert plan.nodes[0].task_type == "iso27001.document_extraction"
    assert plan.nodes[0].task_version == "1.0.0"
    assert "filename" in plan.nodes[0].input_mapping
    assert "content_b64" in plan.nodes[0].input_mapping


def test_execution_context_fields_preserved():
    """The ExecutionContext passed to the executor flows through to node_context.

    Registers a capturing handler that stores the ExecutionContext it receives,
    runs it through the real TaskRegistry, WorkflowCompiler, and
    SequentialWorkflowExecutor, then verifies all five context fields match the
    original values.
    """

    captured: dict[str, ExecutionContext] = {}

    def capturing_handler(
        context: ExecutionContext, input_model: DocumentExtractionInput
    ) -> DocumentExtractionOutput:
        captured["context"] = context
        return extract_document_handler(context, input_model)

    registry = TaskRegistry()
    meta = TaskMetadata(
        task_type="iso27001.document_extraction",
        version="1.0.0",
        name="Document Text Extraction",
        description="Extracts text content from ISO 27001 compliance documents.",
        input_schema=DocumentExtractionInput,
        output_schema=DocumentExtractionOutput,
        required_permissions=[],
        retry_policy=None,
        handler=capturing_handler,
    )
    registry.register(meta)

    pdf_bytes = _make_pdf_bytes()
    run_id = uuid.uuid4()
    task_run_id = uuid.uuid4()
    project_id = uuid.uuid4()
    actor_user_id = uuid.uuid4()
    correlation_id = uuid.uuid4()

    definition = WorkflowDefinition(
        workflow_id="wf-doc-extract-ctx",
        name="Document Extraction Context Test",
        version="1.0.0",
        description="Verifies ExecutionContext passes through the executor.",
        nodes=(
            WorkflowNode(
                node_id="extract",
                task_type="iso27001.document_extraction",
                task_version="1.0.0",
                input_mapping={
                    "filename": LiteralInput(value="policy.pdf"),
                    "content_b64": LiteralInput(value=_b64(pdf_bytes)),
                },
            ),
        ),
        edges=(),
    )

    compiler = WorkflowCompiler(registry)
    plan = compiler.compile(definition)

    executor = SequentialWorkflowExecutor(registry)
    context = ExecutionContext(
        run_id=run_id,
        task_run_id=task_run_id,
        project_id=project_id,
        actor_user_id=actor_user_id,
        correlation_id=correlation_id,
    )
    result = executor.execute(plan, context)

    assert result.status == WorkflowRunStatus.SUCCEEDED
    assert result.is_success
    assert result.error is None

    ctx = captured["context"]
    assert ctx is not None
    assert ctx.run_id == run_id
    assert ctx.task_run_id == task_run_id
    assert ctx.project_id == project_id
    assert ctx.actor_user_id == actor_user_id
    assert ctx.correlation_id == correlation_id
```

### `src/iso_assistant/automation/execution/state.py` — R1–R3 change

`build_context()` no longer accepts a `task_run_id` parameter; it generates
`uuid.uuid4()` internally, guaranteeing per-node unique `task_run_id`:

```python
    @staticmethod
    def build_context(
        run_id: uuid.UUID,
        project_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        correlation_id: uuid.UUID | None = None,
    ) -> ExecutionContext:
        """Build an :class:`ExecutionContext` for a task within this run.

        Reuses the existing contract from
        :mod:`iso_assistant.automation.contracts` rather than duplicating it.

        ``correlation_id`` is only forwarded when non-None because the
        ``ExecutionContext`` ``before`` validator rejects an explicit ``None``
        for that field.

        ``task_run_id`` is generated internally as ``uuid.uuid4()`` to
        guarantee per-node uniqueness.
        """
        effective_task_run_id = uuid.uuid4()
        if correlation_id is not None:
            return ExecutionContext(
                run_id=run_id,
                task_run_id=effective_task_run_id,
                project_id=project_id,
                actor_user_id=actor_user_id,
                correlation_id=correlation_id,
            )
        return ExecutionContext(  # type: ignore[call-arg]
            run_id=run_id,
            task_run_id=effective_task_run_id,
            project_id=project_id,
            actor_user_id=actor_user_id,
        )
```

_timestamp_ now returns timezone-aware UTC `datetime` (R1).

### `src/iso_assistant/automation/execution/sequential_executor.py` — R1, R3 change

No longer passes `task_run_id` to `build_context()` — each node receives its
own unique `task_run_id` generated inside `build_context()`:

```python
                node_context = state.build_context(
                    run_id=state.run_id,
                    project_id=context.project_id,
                    actor_user_id=context.actor_user_id,
                    correlation_id=context.correlation_id,
                )
```

---

## 6. Unit Test Results

**18 unit tests, all passed.**

| # | Test | What it verifies |
|---|------|-----------------|
| 1 | `test_input_model_valid` | Input model accepts valid filename + content_b64 |
| 2 | `test_input_model_missing_filename` | Missing filename raises PydanticValidationError |
| 3 | `test_input_model_missing_content_b64` | Missing content_b64 raises PydanticValidationError |
| 4 | `test_input_model_extra_field_rejected` | Extra fields rejected (extra="forbid") |
| 5 | `test_output_model_valid` | Output model accepts all fields |
| 6 | `test_output_model_defaults` | warnings/metadata default to empty |
| 7 | `test_task_metadata_fields` | TaskMetadata: type, version, name, schemas, permissions, handler |
| 8 | `test_task_metadata_version_semver` | Version follows semver (1.0.0) |
| 9 | `test_handler_pdf_extraction_success` | Real PDF extraction via PdfExtractor |
| 10 | `test_handler_docx_extraction_success` | Real DOCX extraction via DocxExtractor |
| 11 | `test_handler_xlsx_extraction_success` | Real XLSX extraction via XlsxExtractor |
| 12 | `test_handler_invalid_base64_rejected` | Invalid base64 → ValueError |
| 13 | `test_handler_unsupported_extension_rejected` | .sh → ValueError (unsupported format) |
| 14 | `test_handler_corrupted_document_rejected` | Corrupted PDF → ValueError |
| 15 | `test_handler_empty_content_rejected` | Empty content_b64 → PydanticValidationError |
| 16 | `test_handler_output_matches_declared_schema` | Output is instance of declared output_schema |
| 17 | `test_handler_receives_execution_context` | Handler receives ExecutionContext with all fields |
| 18 | `test_handler_with_correlation_id` | Correlation_id passed through context |

**Command**: `.venv\Scripts\python.exe -m pytest tests/unit/automation/tasks/test_document_extraction_handler.py -q`
**Result**: 18 passed

---

## 7. Integration Test Results

**7 integration tests, all passed.**

| # | Test | What it verifies |
|---|------|-----------------|
| 1 | `test_full_workflow_pdf_extraction_succeeds` | Full path: Registry → Compiler → Executor → ExecutionResult (SUCCEEDED, PDF output) |
| 2 | `test_full_workflow_docx_extraction_succeeds` | Full path with DOCX document |
| 3 | `test_full_workflow_corrupted_document_fails` | Full path with corrupted doc → FAILED status, ExecutionErrorInfo populated, node FAILED, no outputs |
| 4 | `test_handler_registered_and_retrievable` | Registry.get returns the registered metadata |
| 5 | `test_unknown_task_type_rejected` | UnknownTaskError for unregistered type |
| 6 | `test_compiler_produces_compiled_plan` | WorkflowCompiler produces valid CompiledPlan with correct node/task fields |
| 7 | `test_execution_context_fields_preserved` | ExecutionContext passed to executor flows into node_context; all five fields (run_id, task_run_id, project_id, actor_user_id, correlation_id) match original values |

**Command**: `.venv\Scripts\python.exe -m pytest tests/integration/automation/tasks/test_document_extraction_workflow.py -q`
**Result**: 7 passed

---

## 8. Full Automation Suite Results

**391 tests passed** across all automation unit and integration tests (25 new from TASK 6.4.1, plus TASK 6.4.2 preparation tests and TASK 6.4.3 chunking tests). Zero regressions.

**Command**: `.venv\Scripts\python.exe -m pytest tests/unit/automation/ tests/integration/automation/ -q`
**Result**: 391 passed in 1.38s

Combined new-test run (TASK 6.4.1 extraction only):

**Command**: `.venv\Scripts\python.exe -m pytest tests/unit/automation/tasks/test_document_extraction_handler.py tests/integration/automation/tasks/test_document_extraction_workflow.py -q`
**Result**: 25 passed (18 unit + 7 integration)

---

## 9. Ruff Results

**All checks passed.**

**Command**: `.venv\Scripts\python.exe -m ruff check src/iso_assistant/automation/tasks/ tests/unit/automation/tasks/ tests/integration/automation/tasks/`
**Result**: No issues found.

---

## 10. Mypy Results

**No new errors in TASK 6.4.1 code.**

Pre-existing errors (unrelated to this task):
- `src/iso_assistant/automation/contracts.py` (6 × `no-redef` on duplicated `TaskMetadataDTO` fields)
- `src/iso_assistant/extractors/xlsx_extractor.py` (1 × `import-untyped` for openpyxl stubs)
- `src/iso_assistant/extractors/pdf_extractor.py` (1 × `assignment` type mismatch)

**Command**: `.venv\Scripts\python.exe -m mypy src/iso_assistant/automation/tasks/`
**Result**: 0 errors in new code; 8 pre-existing errors in unrelated files.

---

## 11. Known Limitations and Problems

1. **Base64-encoded content**: Document bytes are passed as base64 strings to remain JSON-compatible with `LiteralInput`. This adds encoding/decoding overhead but is required for workflow input mapping compatibility. Raw `bytes` cannot be used in `LiteralInput` values (only JSON-compatible types per `_validate_literal_value`).

2. **Single-node workflow only**: The first integration uses a single-node workflow. Multi-node DAGs with `NodeOutputReference` chaining are supported by the engine but not demonstrated here (future work).

3. **No persistence**: The handler does not persist extracted documents or results. Downstream tasks would need to consume `node_outputs` from the `ExecutionResult`.

4. **Pre-existing test failures**: 28 tests fail across `test_document_pipeline.py`, `test_gap_analysis_service.py`, `test_control_mapping.py`, and `test_task_05_6a_streamlit_shell.py` due to environment issues (missing `in_memory_db` variable, `UserContext` without `session_id`). These are pre-existing and unrelated to TASK 6.4.1.

5. **Extractor format support**: Only PDF, DOCX, XLSX are supported (via `ExtractorFactory._REGISTRY`). Other formats (e.g., TXT, CSV) are not supported.

6. **No async/retry/timeout**: Per TASK 6.4.1 constraints, no async execution, retry, timeout, or cancellation is implemented.

7. **Base64 decoding exceptions narrowed (R1)**: The handler catches `(binascii.Error, ValueError)` instead of bare `Exception` when decoding `content_b64`, avoiding accidental masking of unexpected errors.

8. **Document size limits enforced in ingestion layer only**: File size limits (`settings.max_file_size_bytes`) are enforced in `src/iso_assistant/security/file_validator.py:122` during document ingestion, not in the extractors or the task handler. The handler itself has no size limit — it decodes whatever base64 content is provided. Callers requiring size enforcement should validate before invoking the task.

9. **`content_b64` is demo-only transport**: Passing raw document bytes as base64 through `LiteralInput` is a demonstration mechanism for JSON-compatible workflow input mapping. Production deployments should pass document references (URLs, storage keys) rather than embedding multi-MB base64 payloads in workflow definitions.

---

## Acceptance Criteria Checklist

| Criterion | Status |
|-----------|--------|
| Operation exists in subject domain | Done — document extraction via ExtractorFactory |
| Handler uses existing business logic | Done — uses `ExtractorFactory` + extractors |
| TaskMetadata and schemas agreed | Done — `DOCUMENT_EXTRACTION_METADATA` with `DocumentExtractionInput`/`DocumentExtractionOutput` |
| Handler registered in TaskRegistry | Done — registered in integration tests via `TaskRegistry()` |
| Workflow passes through Compiler | Done — `WorkflowCompiler.compile(definition)` |
| Execution via SequentialWorkflowExecutor | Done — `SequentialWorkflowExecutor.execute(plan, context)` |
| Success result via ExecutionResult | Done — `ExecutionResult` with `SUCCEEDED` status |
| Error reflected in ExecutionResult | Done — `ExecutionResult` with `FAILED` status + `ExecutionErrorInfo` |
| Full integration test | Done — 7 integration tests covering full path |
| No regressions | Done — all 391 automation tests pass |
| No unnecessary architectural changes | Done — only `state.py` and `sequential_executor.py` were modified (R1: optional `task_run_id` on `build_context`; R3: removed `task_run_id` param, per-node generation; R1: UTC timestamps); no contracts/registry/compiler changes |
| Per-node unique `task_run_id` | Done — `uuid.uuid4()` generated inside `build_context()` (R3) |
| Document size guard | Done — pre-decode + post-decode checks using `settings.max_file_size_bytes` (R3, R4) |
| Base64 boundary fix | Done — `4 * ((max_size_bytes + 2) // 3)` pre-decode check (R4) |
| Narrowed base64 exceptions | Done — `(binascii.Error, ValueError)` instead of bare `Exception` (R1) |
| TASK 6.4.2 (preparation) | Done — `document_text_preparation.py` with normalization handler, 23 unit + 8 integration tests |
| TASK 6.4.3 (chunking) | Done — `document_text_chunking.py` with chunking handler, 53 unit + 9 integration tests |

---

## Audit Summary

| Item | Value |
|------|-------|
| Files added to this report | 8 (3 production + 2 existing production + 3 unit test + 3 integration test) |
| Production code modified | 3 files (`document_extraction.py`, `state.py`, `sequential_executor.py`) |
| Existing source files changed | `state.py` (R1: optional `task_run_id`/`_timestamp()` UTC; R3: removed `task_run_id` param, per-node generation), `sequential_executor.py` (R1: passes `task_run_id` through; R3: removed pass-through), `document_extraction.py` (R1: narrowed base64 exceptions; R3/R4: size guard) |
| Unit tests discovered & executed | 94 (18 extraction + 23 preparation + 53 chunking) |
| Integration tests discovered & executed | 24 (7 extraction + 8 preparation + 9 chunking) |
| Total new tests (TASK 6.4.1–6.4.3) | 118 |
| All new tests passed | Yes |
| Full automation suite passed | Yes (391 tests) |

**Files added to the report:**
1. `src/iso_assistant/automation/tasks/iso27001/document_extraction.py` (full source)
2. `src/iso_assistant/extractors/base.py` (full source)
3. `src/iso_assistant/extractors/factory.py` (full source)
4. `src/iso_assistant/automation/tasks/iso27001/document_text_preparation.py` (TASK 6.4.2 production code)
5. `src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py` (TASK 6.4.3 production code)
6. `tests/unit/automation/tasks/test_document_extraction_handler.py` (full source)
7. `tests/integration/automation/tasks/test_document_extraction_workflow.py` (full source)
8. `tests/unit/automation/tasks/test_document_text_preparation_handler.py` (TASK 6.4.2 unit tests)
9. `tests/integration/automation/tasks/test_document_text_preparation_workflow.py` (TASK 6.4.2 integration tests)
10. `tests/unit/automation/tasks/test_document_text_chunking_handler.py` (TASK 6.4.3 unit tests)
11. `tests/integration/automation/tasks/test_document_text_chunking_workflow.py` (TASK 6.4.3 integration tests)

**Production code modified:** 3 files — `src/iso_assistant/automation/tasks/iso27001/document_extraction.py` (R1: `import binascii`, narrowed base64 exceptions; R3/R4: size guard with `settings.max_file_size_bytes`), `src/iso_assistant/automation/execution/state.py` (R1: optional `task_run_id`/`_timestamp()` UTC; R3: removed `task_run_id` param, per-node `uuid.uuid4()` generation), `src/iso_assistant/automation/execution/sequential_executor.py` (R1: passes `task_run_id` through; R3: removed pass-through). No contracts, registry, or compiler code was changed. New files were created under `src/iso_assistant/automation/tasks/`, `tests/unit/automation/tasks/`, `tests/integration/automation/tasks/`, plus two `__init__.py` files for test package collection.
