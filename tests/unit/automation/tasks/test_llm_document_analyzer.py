"""Unit tests for iso_assistant.automation.tasks.iso27001.llm_document_analyzer.LLMDocumentAnalyzer.

Verifies deterministic findings, offset conversion, JSON validation, error
handling, and FakeLLMClient integration without network access.
"""

import json
from unittest.mock import patch

import pytest
from pydantic import ValidationError as PydanticValidationError

from iso_assistant.automation.errors import (
    DocumentAnalyzerError,
    InvalidDocumentFindingError,
)
from iso_assistant.automation.tasks.iso27001.document_analysis import (
    DocumentFinding,
    FindingType,
)
from iso_assistant.automation.tasks.iso27001.document_chunk import DocumentChunk
from iso_assistant.automation.tasks.iso27001.llm_document_analyzer import (
    LLMDocumentAnalyzer,
)
from iso_assistant.llm.contracts import LLMRequest, LLMResponse
from iso_assistant.llm.exceptions import LLMTimeoutError
from iso_assistant.llm.fake import FakeLLMClient


def _chunk(index: int, text: str, start_offset: int) -> DocumentChunk:
    return DocumentChunk(
        chunk_index=index,
        text=text,
        start_offset=start_offset,
        end_offset=start_offset + len(text),
    )


def _finding_json(
    findings: list[dict] | None = None,
) -> str:
    if findings is None:
        findings = [
            {
                "finding_type": "POLICY_STATEMENT",
                "statement": "The organization maintains a policy.",
                "local_start_offset": 0,
                "local_end_offset": 6,
                "source_quote": "Access",
                "confidence": 0.95,
            }
        ]
    return json.dumps({"findings": findings})


def _empty_findings_json() -> str:
    return json.dumps({"findings": []})


# ---------------------------------------------------------------------------
# Successful scenarios
# ---------------------------------------------------------------------------

def test_one_chunk_one_finding():
    """Single chunk produces a single finding with correct absolute offsets."""

    fake = FakeLLMClient(_finding_json())
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")

    chunk = _chunk(0, "Access Control Policy", 0)
    findings = analyzer.analyze_chunks([chunk])

    assert len(findings) == 1
    f = findings[0]
    assert f.finding_id == "chunk0-f0"
    assert f.finding_type == FindingType.POLICY_STATEMENT
    assert f.statement == "The organization maintains a policy."
    assert f.source_filename == "policy.pdf"
    assert f.source_chunk_index == 0
    assert f.source_start_offset == 0
    assert f.source_end_offset == 6
    assert f.source_quote == "Access"
    assert f.confidence == 0.95


def test_one_chunk_multiple_findings():
    """Single chunk produces multiple findings in order."""

    findings_json = _finding_json(
        findings=[
            {
                "finding_type": "POLICY_STATEMENT",
                "statement": "Access control policy exists.",
                "local_start_offset": 0,
                "local_end_offset": 6,
                "source_quote": "Access",
                "confidence": 0.9,
            },
            {
                "finding_type": "CONTROL_DESCRIPTION",
                "statement": "Control A.9.1 is described.",
                "local_start_offset": 7,
                "local_end_offset": 14,
                "source_quote": "Control",
                "confidence": 0.85,
            },
        ]
    )
    fake = FakeLLMClient(findings_json)
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")

    chunk = _chunk(0, "Access Control Policy", 0)
    findings = analyzer.analyze_chunks([chunk])

    assert len(findings) == 2
    assert findings[0].finding_id == "chunk0-f0"
    assert findings[0].source_start_offset == 0
    assert findings[0].source_end_offset == 6
    assert findings[1].finding_id == "chunk0-f1"
    assert findings[1].source_start_offset == 7
    assert findings[1].source_end_offset == 14


def test_multiple_chunks_findings_from_each():
    """Multiple chunks produce findings from each chunk with correct offsets."""

    chunk0_json = _finding_json(
        findings=[
            {
                "finding_type": "POLICY_STATEMENT",
                "statement": "Access control exists.",
                "local_start_offset": 0,
                "local_end_offset": 6,
                "source_quote": "Access",
                "confidence": 0.9,
            }
        ]
    )
    chunk1_json = _finding_json(
        findings=[
            {
                "finding_type": "PROCESS_DESCRIPTION",
                "statement": "Review process defined.",
                "local_start_offset": 0,
                "local_end_offset": 6,
                "source_quote": "Review",
                "confidence": 0.8,
            }
        ]
    )

    responses = [chunk0_json, chunk1_json]
    call_index = 0

    class _MultiResponseClient:
        def complete(self, request: LLMRequest) -> LLMResponse:
            nonlocal call_index
            response = responses[call_index]
            call_index += 1
            return LLMResponse(text=response, model="fake-model")

    client = _MultiResponseClient()
    analyzer = LLMDocumentAnalyzer(client, model="fake-model", filename="policy.pdf")

    chunk0 = _chunk(0, "Access Control", 0)
    chunk1 = _chunk(1, "Review Process", 14)
    findings = analyzer.analyze_chunks([chunk0, chunk1])

    assert len(findings) == 2
    assert findings[0].source_chunk_index == 0
    assert findings[0].source_start_offset == 0
    assert findings[0].source_end_offset == 6
    assert findings[1].source_chunk_index == 1
    assert findings[1].source_start_offset == 14
    assert findings[1].source_end_offset == 20
    assert call_index == 2


def test_local_to_absolute_offset_conversion():
    """Local offsets are converted to absolute document offsets."""

    fake = FakeLLMClient(_finding_json())
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")

    # Chunk starts at offset 100 in the source document
    chunk = _chunk(0, "Access Control Policy", 100)
    findings = analyzer.analyze_chunks([chunk])

    assert len(findings) == 1
    f = findings[0]
    # local 0-6 + start_offset 100 = absolute 100-106
    assert f.source_start_offset == 100
    assert f.source_end_offset == 106
    assert f.source_quote == "Access"
    assert chunk.text[0:6] == "Access"


def test_source_filename_and_chunk_index_preserved():
    """source_filename and source_chunk_index come from analyzer config and chunk."""

    fake = FakeLLMClient(_finding_json())
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="my_policy.pdf")

    chunk = _chunk(2, "Access Control Policy", 50)
    findings = analyzer.analyze_chunks([chunk])

    assert len(findings) == 1
    assert findings[0].source_filename == "my_policy.pdf"
    assert findings[0].source_chunk_index == 2


def test_source_quote_matches_chunk_text():
    """source_quote exactly matches the chunk text at local offsets."""

    fake = FakeLLMClient(
        _finding_json(
            findings=[
                {
                    "finding_type": "POLICY_STATEMENT",
                    "statement": "Control A.9.1.",
                    "local_start_offset": 7,
                    "local_end_offset": 14,
                    "source_quote": "Control",
                    "confidence": 0.9,
                }
            ]
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")

    chunk = _chunk(0, "Access Control Policy", 0)
    findings = analyzer.analyze_chunks([chunk])

    assert len(findings) == 1
    assert findings[0].source_quote == "Control"
    assert chunk.text[7:14] == "Control"


def test_confidence_handling():
    """Confidence is preserved when present and None when absent."""

    fake = FakeLLMClient(
        _finding_json(
            findings=[
                {
                    "finding_type": "OTHER",
                    "statement": "A statement.",
                    "local_start_offset": 0,
                    "local_end_offset": 6,
                    "source_quote": "Access",
                    "confidence": None,
                }
            ]
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")

    chunk = _chunk(0, "Access Control Policy", 0)
    findings = analyzer.analyze_chunks([chunk])

    assert len(findings) == 1
    assert findings[0].confidence is None


def test_empty_findings_array():
    """LLM returns empty findings array → no findings, no error."""

    fake = FakeLLMClient(_empty_findings_json())
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")

    chunk = _chunk(0, "Access Control Policy", 0)
    findings = analyzer.analyze_chunks([chunk])

    assert findings == []
    assert fake.call_count == 1


def test_empty_input_chunks_zero_llm_calls():
    """Empty chunk list returns empty findings without calling LLM."""

    fake = FakeLLMClient(_finding_json())
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")

    findings = analyzer.analyze_chunks([])

    assert findings == []
    assert fake.call_count == 0


def test_deterministic_finding_ids_and_order():
    """finding_id is deterministic and results are ordered by chunk."""

    chunk0_json = _finding_json(
        findings=[
            {
                "finding_type": "OTHER",
                "statement": "First chunk finding.",
                "local_start_offset": 0,
                "local_end_offset": 6,
                "source_quote": "Access",
                "confidence": 0.7,
            }
        ]
    )
    chunk1_json = _finding_json(
        findings=[
            {
                "finding_type": "OTHER",
                "statement": "Second chunk finding.",
                "local_start_offset": 0,
                "local_end_offset": 6,
                "source_quote": "Review",
                "confidence": 0.7,
            }
        ]
    )

    responses = [chunk0_json, chunk1_json]
    call_index = 0

    class _MultiResponseClient:
        def complete(self, request: LLMRequest) -> LLMResponse:
            nonlocal call_index
            response = responses[call_index]
            call_index += 1
            return LLMResponse(text=response, model="fake-model")

    client = _MultiResponseClient()
    analyzer = LLMDocumentAnalyzer(client, model="fake-model", filename="policy.pdf")

    chunk0 = _chunk(0, "Access Control", 0)
    chunk1 = _chunk(1, "Review Process", 14)
    findings = analyzer.analyze_chunks([chunk0, chunk1])

    assert len(findings) == 2
    assert findings[0].finding_id == "chunk0-f0"
    assert findings[1].finding_id == "chunk1-f0"


# ---------------------------------------------------------------------------
# LLMRequest verification
# ---------------------------------------------------------------------------

def test_llm_request_has_model_and_temperature():
    """LLMRequest passes model, temperature=0.0, split system/user prompts."""

    captured_requests = []

    class _CapturingClient:
        def complete(self, request: LLMRequest) -> LLMResponse:
            captured_requests.append(request)
            return LLMResponse(text=_finding_json(), model="fake-model")

    client = _CapturingClient()
    analyzer = LLMDocumentAnalyzer(client, model="my-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)
    analyzer.analyze_chunks([chunk])

    assert len(captured_requests) == 1
    req = captured_requests[0]
    assert req.model == "my-model"
    assert req.temperature == 0.0
    assert req.system is not None
    assert "ISO 27001 document analyzer" in req.system
    assert "Access Control Policy" in req.prompt
    assert "policy.pdf" in req.prompt
    assert "Chunk index: 0" in req.prompt


# ---------------------------------------------------------------------------
# Error scenarios
# ---------------------------------------------------------------------------

def test_invalid_json_raises():
    """Non-JSON response raises InvalidDocumentFindingError."""

    fake = FakeLLMClient("not json at all")
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="not valid JSON"):
        analyzer.analyze_chunks([chunk])


def test_response_without_findings_field_raises():
    """JSON without findings key raises InvalidDocumentFindingError."""

    fake = FakeLLMClient(json.dumps({"result": []}))
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="validation"):
        analyzer.analyze_chunks([chunk])


def test_findings_not_a_list_raises():
    """findings not being a list raises InvalidDocumentFindingError."""

    fake = FakeLLMClient(json.dumps({"findings": "not a list"}))
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="validation"):
        analyzer.analyze_chunks([chunk])


def test_unknown_finding_type_raises():
    """Unknown finding_type raises InvalidDocumentFindingError."""

    fake = FakeLLMClient(
        _finding_json(
            findings=[
                {
                    "finding_type": "NOT_A_REAL_TYPE",
                    "statement": "A statement.",
                    "local_start_offset": 0,
                    "local_end_offset": 6,
                    "source_quote": "Access",
                }
            ]
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="validation"):
        analyzer.analyze_chunks([chunk])


def test_missing_required_field_raises():
    """Missing required field raises InvalidDocumentFindingError."""

    fake = FakeLLMClient(
        json.dumps(
            {
                "findings": [
                    {
                        "finding_type": "OTHER",
                        # missing statement
                        "local_start_offset": 0,
                        "local_end_offset": 6,
                        "source_quote": "Access",
                    }
                ]
            }
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="validation"):
        analyzer.analyze_chunks([chunk])


def test_empty_statement_raises():
    """Empty statement raises InvalidDocumentFindingError."""

    fake = FakeLLMClient(
        _finding_json(
            findings=[
                {
                    "finding_type": "OTHER",
                    "statement": "",
                    "local_start_offset": 0,
                    "local_end_offset": 6,
                    "source_quote": "Access",
                }
            ]
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="validation"):
        analyzer.analyze_chunks([chunk])


def test_negative_local_start_offset_raises():
    """Negative local_start_offset raises InvalidDocumentFindingError."""

    fake = FakeLLMClient(
        _finding_json(
            findings=[
                {
                    "finding_type": "OTHER",
                    "statement": "A statement.",
                    "local_start_offset": -1,
                    "local_end_offset": 5,
                    "source_quote": "Access",
                }
            ]
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="validation"):
        analyzer.analyze_chunks([chunk])


def test_local_end_not_greater_than_start_raises():
    """local_end_offset <= local_start_offset raises InvalidDocumentFindingError."""

    fake = FakeLLMClient(
        _finding_json(
            findings=[
                {
                    "finding_type": "OTHER",
                    "statement": "A statement.",
                    "local_start_offset": 5,
                    "local_end_offset": 5,
                    "source_quote": "Access",
                }
            ]
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="greater"):
        analyzer.analyze_chunks([chunk])


def test_local_end_beyond_chunk_bounds_raises():
    """local_end_offset beyond chunk text length raises InvalidDocumentFindingError."""

    fake = FakeLLMClient(
        _finding_json(
            findings=[
                {
                    "finding_type": "OTHER",
                    "statement": "A statement.",
                    "local_start_offset": 0,
                    "local_end_offset": 999,
                    "source_quote": "Access",
                }
            ]
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="exceeds"):
        analyzer.analyze_chunks([chunk])


def test_source_quote_mismatch_raises():
    """source_quote not matching chunk text raises InvalidDocumentFindingError."""

    fake = FakeLLMClient(
        _finding_json(
            findings=[
                {
                    "finding_type": "OTHER",
                    "statement": "A statement.",
                    "local_start_offset": 0,
                    "local_end_offset": 6,
                    "source_quote": "WrongQuote",
                }
            ]
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="does not match"):
        analyzer.analyze_chunks([chunk])


def test_confidence_below_zero_raises():
    """Confidence below 0 raises InvalidDocumentFindingError."""

    fake = FakeLLMClient(
        json.dumps(
            {
                "findings": [
                    {
                        "finding_type": "OTHER",
                        "statement": "A statement.",
                        "local_start_offset": 0,
                        "local_end_offset": 6,
                        "source_quote": "Access",
                        "confidence": -0.1,
                    }
                ]
            }
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="validation"):
        analyzer.analyze_chunks([chunk])


def test_confidence_above_one_raises():
    """Confidence above 1 raises InvalidDocumentFindingError."""

    fake = FakeLLMClient(
        json.dumps(
            {
                "findings": [
                    {
                        "finding_type": "OTHER",
                        "statement": "A statement.",
                        "local_start_offset": 0,
                        "local_end_offset": 6,
                        "source_quote": "Access",
                        "confidence": 1.5,
                    }
                ]
            }
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="validation"):
        analyzer.analyze_chunks([chunk])


def test_empty_llm_response_raises():
    """Empty LLM response raises InvalidDocumentFindingError."""

    class _EmptyClient:
        def complete(self, request: LLMRequest) -> LLMResponse:
            return LLMResponse(text="   ", model="fake-model")

    client = _EmptyClient()
    analyzer = LLMDocumentAnalyzer(client, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control", 0)

    with pytest.raises(InvalidDocumentFindingError, match="empty response"):
        analyzer.analyze_chunks([chunk])


def test_llm_client_error_wrapped():
    """LLMClient error is wrapped in DocumentAnalyzerError."""

    fake = FakeLLMClient("ok", error=LLMTimeoutError("timeout"))
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(DocumentAnalyzerError, match="LLM client failed"):
        analyzer.analyze_chunks([chunk])


def test_llm_client_error_preserves_cause():
    """LLMClient error is preserved as __cause__ in DocumentAnalyzerError."""

    original = LLMTimeoutError("timeout")
    fake = FakeLLMClient("ok", error=original)
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(DocumentAnalyzerError) as exc_info:
        analyzer.analyze_chunks([chunk])
    assert exc_info.value.__cause__ is original


def test_no_network_access(monkeypatch):
    """Analyzer performs no socket operations."""

    import iso_assistant.automation.tasks.iso27001.llm_document_analyzer as analyzer_module

    assert not hasattr(analyzer_module, "socket")

    fake = FakeLLMClient(_finding_json())
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with patch("socket.socket", side_effect=AssertionError("socket must not be used")):
        findings = analyzer.analyze_chunks([chunk])

    assert len(findings) == 1


# ---------------------------------------------------------------------------
# Protocol conformance
# ---------------------------------------------------------------------------

def test_implements_document_analyzer_protocol():
    """LLMDocumentAnalyzer satisfies isinstance(..., DocumentAnalyzer)."""

    from iso_assistant.automation.tasks.iso27001.document_analysis import (
        DocumentAnalyzer,
    )

    fake = FakeLLMClient(_finding_json())
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    assert isinstance(analyzer, DocumentAnalyzer)


def test_constructor_rejects_empty_model():
    """Empty model is rejected by constructor."""

    fake = FakeLLMClient(_finding_json())
    with pytest.raises(ValueError, match="model"):
        LLMDocumentAnalyzer(fake, model="", filename="policy.pdf")


def test_constructor_rejects_empty_filename():
    """Empty filename is rejected by constructor."""

    fake = FakeLLMClient(_finding_json())
    with pytest.raises(ValueError, match="filename"):
        LLMDocumentAnalyzer(fake, model="fake-model", filename="")


def test_instances_are_independent():
    """Different analyzer instances do not share state."""

    fake_a = FakeLLMClient(_finding_json())
    fake_b = FakeLLMClient(_empty_findings_json())
    analyzer_a = LLMDocumentAnalyzer(fake_a, model="model-a", filename="a.pdf")
    analyzer_b = LLMDocumentAnalyzer(fake_b, model="model-b", filename="b.pdf")

    chunk = _chunk(0, "Access Control Policy", 0)
    findings_a = analyzer_a.analyze_chunks([chunk])
    findings_b = analyzer_b.analyze_chunks([chunk])

    assert len(findings_a) == 1
    assert len(findings_b) == 0


# ---------------------------------------------------------------------------
# System/User prompt separation tests
# ---------------------------------------------------------------------------

def test_request_system_contains_system_instructions():
    """request.system contains the system prompt, not the user prompt."""

    captured = []

    class _CapturingClient:
        def complete(self, request: LLMRequest) -> LLMResponse:
            captured.append(request)
            return LLMResponse(text=_finding_json(), model="fake-model")

    client = _CapturingClient()
    analyzer = LLMDocumentAnalyzer(client, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)
    analyzer.analyze_chunks([chunk])

    assert len(captured) == 1
    assert captured[0].system is not None
    assert "ISO 27001 document analyzer" in captured[0].system
    assert "POLICY_STATEMENT" in captured[0].system


def test_request_prompt_contains_document_and_chunk_info():
    """request.prompt contains document name, chunk index, and chunk text."""

    captured = []

    class _CapturingClient:
        def complete(self, request: LLMRequest) -> LLMResponse:
            captured.append(request)
            return LLMResponse(text=_finding_json(), model="fake-model")

    client = _CapturingClient()
    analyzer = LLMDocumentAnalyzer(client, model="fake-model", filename="my_doc.pdf")
    chunk = _chunk(3, "Access Control Policy", 42)
    analyzer.analyze_chunks([chunk])

    assert len(captured) == 1
    assert captured[0].prompt is not None
    assert "my_doc.pdf" in captured[0].prompt
    assert "Chunk index: 3" in captured[0].prompt
    assert "Access Control Policy" in captured[0].prompt


def test_chunk_text_not_in_system_prompt():
    """Chunk text must not leak into request.system."""

    fake_response = json.dumps(
        {
            "findings": [
                {
                    "finding_type": "POLICY_STATEMENT",
                    "statement": "Secret text exists.",
                    "local_start_offset": 0,
                    "local_end_offset": 6,
                    "source_quote": "Secret",
                    "confidence": 0.9,
                }
            ]
        }
    )

    captured = []

    class _MatchingClient:
        def complete(self, request: LLMRequest) -> LLMResponse:
            captured.append(request)
            return LLMResponse(text=fake_response, model="fake-model")

    client = _MatchingClient()
    analyzer = LLMDocumentAnalyzer(client, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Secret Chunk Text Here", 0)
    analyzer.analyze_chunks([chunk])

    assert len(captured) == 1
    assert "Secret Chunk Text Here" not in captured[0].system


# ---------------------------------------------------------------------------
# Required findings field tests
# ---------------------------------------------------------------------------

def test_response_with_empty_findings_array_passes():
    """JSON object with empty findings array is valid (findings is required but empty list OK)."""

    fake = FakeLLMClient(_empty_findings_json())
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)
    findings = analyzer.analyze_chunks([chunk])
    assert findings == []


# ---------------------------------------------------------------------------
# Strict offset type tests
# ---------------------------------------------------------------------------

def test_bool_offset_rejected():
    """Boolean offset values are rejected (not accepted as int)."""

    fake = FakeLLMClient(
        json.dumps(
            {
                "findings": [
                    {
                        "finding_type": "OTHER",
                        "statement": "A statement.",
                        "local_start_offset": True,
                        "local_end_offset": 5,
                        "source_quote": "Access",
                    }
                ]
            }
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="validation"):
        analyzer.analyze_chunks([chunk])


def test_float_offset_rejected():
    """Float offset values are rejected (no auto-coercion to int)."""

    fake = FakeLLMClient(
        json.dumps(
            {
                "findings": [
                    {
                        "finding_type": "OTHER",
                        "statement": "A statement.",
                        "local_start_offset": 0.0,
                        "local_end_offset": 5.0,
                        "source_quote": "Access",
                    }
                ]
            }
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="validation"):
        analyzer.analyze_chunks([chunk])


# ---------------------------------------------------------------------------
# Statement whitespace validation tests
# ---------------------------------------------------------------------------

def test_whitespace_only_statement_raises():
    """Statement consisting only of whitespace raises InvalidDocumentFindingError."""

    fake = FakeLLMClient(
        _finding_json(
            findings=[
                {
                    "finding_type": "OTHER",
                    "statement": "   \t  ",
                    "local_start_offset": 0,
                    "local_end_offset": 6,
                    "source_quote": "Access",
                }
            ]
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    with pytest.raises(InvalidDocumentFindingError, match="validation"):
        analyzer.analyze_chunks([chunk])


# ---------------------------------------------------------------------------
# DocumentChunk contract tests (empty chunks)
# ---------------------------------------------------------------------------

def test_document_chunk_rejects_empty_text():
    """DocumentChunk rejects empty text at the contract level."""

    with pytest.raises(PydanticValidationError):
        DocumentChunk(
            chunk_index=0,
            text="",
            start_offset=0,
            end_offset=0,
        )


def test_document_chunk_rejects_whitespace_text():
    """DocumentChunk rejects whitespace-only text at the contract level."""

    with pytest.raises(PydanticValidationError):
        DocumentChunk(
            chunk_index=0,
            text="   \t  ",
            start_offset=0,
            end_offset=3,
        )


# ---------------------------------------------------------------------------
# DocumentFinding validation error wrapping tests
# ---------------------------------------------------------------------------

def test_document_finding_validation_error_wrapped():
    """DocumentFinding PydanticValidationError is wrapped in InvalidDocumentFindingError."""

    # Create a real PydanticValidationError from DocumentFinding construction
    try:
        DocumentFinding(
            finding_id="bad",
            finding_type="NOT_A_REAL_TYPE",
            statement="test",
            source_filename="x.pdf",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=1,
            source_quote="t",
        )
    except PydanticValidationError as real_error:
        cause_error = real_error
    else:
        raise AssertionError("Expected DocumentFinding to raise ValidationError")

    fake = FakeLLMClient(
        json.dumps(
            {
                "findings": [
                    {
                        "finding_type": "OTHER",
                        "statement": "A statement.",
                        "local_start_offset": 0,
                        "local_end_offset": 6,
                        "source_quote": "Access",
                    }
                ]
            }
        )
    )
    analyzer = LLMDocumentAnalyzer(fake, model="fake-model", filename="policy.pdf")
    chunk = _chunk(0, "Access Control Policy", 0)

    # Patch DocumentFinding in the analyzer module to raise the real error
    with patch(
        "iso_assistant.automation.tasks.iso27001.llm_document_analyzer.DocumentFinding",
        side_effect=cause_error,
    ):
        with pytest.raises(InvalidDocumentFindingError) as exc_info:
            analyzer.analyze_chunks([chunk])
        assert exc_info.value.__cause__ is cause_error
