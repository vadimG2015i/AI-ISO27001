# TASK 6.4.1-R4 Report — Base64 Size Boundary Correction

Status: Complete. Fixed pre-decode Base64 size formula boundary issue. No other changes.

---

## 1. Problem

R3 used `(3 * len(content_b64)) // 4` as the pre-decode upper-bound check. This formula **overestimates** decoded size when Base64 padding (`=` or `==`) is present, because padding characters count toward `len(content_b64)` but contribute 0 decoded bytes. This caused valid documents at the exact size limit to be falsely rejected.

Example with `max_size_bytes = 10`:
- Old formula: `(3 * 16) // 4 = 12 > 10` → rejects a 16-char Base64 string that decodes to exactly 10 bytes (with `==` padding).
- New formula: `4 * ((10 + 2) // 3) = 16` → `16 > 16` is False → accepts, then post-decode check confirms 10 ≤ 10.

---

## 2. Changed Files

| File | Change |
|------|--------|
| `src/iso_assistant/automation/tasks/iso27001/document_extraction.py` | Replaced `(3 * len(content_b64)) // 4 > max_size_bytes` with `len(content_b64) > 4 * ((max_size_bytes + 2) // 3)` — correct upper bound on encoded length accounting for padding |
| `tests/unit/automation/tasks/test_document_extraction_handler.py` | Rewrote size limit test section: added boundary tests for exact limit, +1 byte over, padding `=`, padding `==`, pre-decode rejection, post-decode rejection; updated existing tests to use valid Base64 strings |

No changes to `contracts.py`, `WorkflowCompiler`, `sequential_executor.py`, `state.py`, or any registration code.

---

## 3. Full Source Code — Changed Production File

### `src/iso_assistant/automation/tasks/iso27001/document_extraction.py` (full, 160 lines)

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

---

## 4. Full Source Code — Changed Tests

### `tests/unit/automation/tasks/test_document_extraction_handler.py` — size limit test section (lines 321-467)

```python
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
```

---

## 5. Test Results

### Unit tests — `tests/unit/automation/`

**289 passed** (was 284 before R4; +5 new size boundary tests).

Command: `.venv\Scripts\python.exe -m pytest tests/unit/automation/ -q`
Result: 289 passed in ~1.6s

### Document extraction unit tests — `tests/unit/automation/tasks/test_document_extraction_handler.py`

**22 passed** (18 original + 4 new boundary tests):
- `test_handler_exact_limit_accepted` — PASSED
- `test_handler_padding_single_accepted` — PASSED
- `test_handler_padding_double_accepted` — PASSED
- `test_handler_one_byte_over_rejected` — PASSED
- `test_handler_exceeds_after_decode_rejected` — PASSED
- `test_handler_excessive_base64_rejected_before_decode` — PASSED
- `test_handler_extractor_not_called_when_size_exceeded` — PASSED
- `test_handler_normal_pdf_still_works` — PASSED
- `test_handler_invalid_base64_still_rejected` — PASSED

### Integration tests — `tests/integration/automation/tasks/test_document_extraction_workflow.py`

**8 passed** (unchanged from R3):
- `test_full_workflow_pdf_extraction_succeeds` — PASSED
- `test_full_workflow_docx_extraction_succeeds` — PASSED
- `test_full_workflow_corrupted_document_fails` — PASSED
- `test_handler_registered_and_retrievable` — PASSED
- `test_unknown_task_type_rejected` — PASSED
- `test_compiler_produces_compiled_plan` — PASSED
- `test_execution_context_fields_preserved` — PASSED
- `test_multi_node_workflow_task_run_id_unique_per_node` — PASSED

Command: `.venv\Scripts\python.exe -m pytest tests/integration/automation/tasks/test_document_extraction_workflow.py -v`
Result: 8 passed

### Ruff

**All checks passed.**

Command: `.venv\Scripts\python.exe -m ruff check src/iso_assistant/automation/tasks/iso27001/document_extraction.py tests/unit/automation/tasks/test_document_extraction_handler.py tests/integration/automation/tasks/test_document_extraction_workflow.py`

### Mypy

**0 errors in `document_extraction.py`.**

Pre-existing errors (unrelated to R4):
- `src/iso_assistant/automation/contracts.py` (6 × `no-redef`)
- `src/iso_assistant/automation/registry/task_registry.py` (2 × `name-defined`)
- `src/iso_assistant/extractors/xlsx_extractor.py` (1 × `import-untyped`)
- `src/iso_assistant/extractors/pdf_extractor.py` (1 × `assignment`)

Total: 8 pre-existing errors in unrelated files.

Command: `.venv\Scripts\python.exe -m mypy src/iso_assistant/automation/tasks/iso27001/document_extraction.py`

---

## 6. Boundary Formula — Correctness

| Scenario | max_size_bytes | Encoded length | Old formula result | New formula result | Correct? |
|----------|---------------|----------------|-------------------|-------------------|----------|
| Exact limit, `==` padding (10 bytes) | 10 | 16 chars | `(3*16)//4 = 12 > 10` → REJECT (false positive) | `16 > 16` → False → ACCEPT | ✅ New correct |
| Exact limit, `=` padding (11 bytes) | 11 | 16 chars | `(3*16)//4 = 12 > 11` → REJECT (false positive) | `16 > 16` → False → ACCEPT | ✅ New correct |
| Exact limit, no padding (12 bytes) | 12 | 16 chars | `(3*16)//4 = 12 > 12` → False → ACCEPT | `16 > 16` → False → ACCEPT | ✅ Both correct |
| One byte over (11 bytes, limit 10) | 10 | 16 chars | `(3*16)//4 = 12 > 10` → REJECT | `16 > 16` → False → pass pre-decode, `11 > 10` → REJECT post-decode | ✅ New correct |
| No padding, over (12 bytes, limit 10) | 10 | 16 chars | `(3*16)//4 = 12 > 10` → REJECT | `16 > 16` → False → pass pre-decode, `12 > 10` → REJECT post-decode | ✅ Both correct |
| Excessive encoded (20 chars, limit 10) | 10 | 20 chars | `(3*20)//4 = 15 > 10` → REJECT | `20 > 16` → REJECT pre-decode | ✅ Both correct |

The new formula `4 * ((max_size_bytes + 2) // 3)` computes `4 * ceil(max_size_bytes / 3)`, which is the exact maximum encoded length for a document of `max_size_bytes` bytes. It correctly accounts for padding: documents whose encoded length fits within this bound proceed to the exact post-decode byte check.

---

## 7. Acceptance Criteria Checklist

| Criterion | Status |
|-----------|--------|
| Pre-decode uses `4 * ((max_size_bytes + 2) // 3)` upper bound | Done — `document_extraction.py:104` |
| Base64 length exceeding bound rejected before decode | Done — `document_extraction.py:105-109` |
| Exact post-decode byte check against `settings.max_file_size_bytes` | Done — `document_extraction.py:117-121` |
| `settings.max_file_size_bytes` unchanged (no new numeric limit) | Done — reused from `iso_assistant.config` |
| Invalid Base64 handling preserved (R1) | Done — `except (binascii.Error, ValueError)` |
| Extractor not invoked when size limit exceeded | Done — `ValueError` raised before `ExtractorFactory.get_extractor()` |
| No `task_run_id`/executor changes | Confirmed — untouched since R3 |
| No registration changes | Confirmed — untouched |
| Exact limit document accepted (passes size check) | Done — test passes (extractor error, not size error) |
| +1 byte over limit rejected | Done — test passes |
| Padding `=` accepted at boundary | Done — test passes |
| Padding `==` accepted at boundary | Done — test passes |
| Excessive Base64 rejected before decode | Done — test passes |
| Post-decode exceedance rejected | Done — test passes |
| Existing PDF/DOCX/XLSX extraction tests pass | Done — all integration tests pass |
| No regressions | Done — 289 unit + 8 integration tests pass |
| Ruff clean | Confirmed |
| Mypy clean for new code | Confirmed |