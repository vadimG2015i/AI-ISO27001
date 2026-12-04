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
