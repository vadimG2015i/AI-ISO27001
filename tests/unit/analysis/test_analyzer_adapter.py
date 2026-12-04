"""Unit tests for SemanticDocumentAnalyzer adapter (TASK 6.2.1)."""

import json

import pytest

from iso_assistant.analysis.analyzer_adapter import SemanticDocumentAnalyzer
from iso_assistant.analysis.context import use_document_filename
from iso_assistant.analysis.engine import SemanticAnalysisEngine
from iso_assistant.analysis.profile import DEFAULT_ISO27001_PROFILE
from iso_assistant.automation.tasks.iso27001.document_analysis import (
    DocumentAnalysisInput,
    DocumentAnalyzer,
    _validate_findings_against_input,
)
from iso_assistant.automation.tasks.iso27001.document_chunk import (
    DocumentChunk,
    DocumentChunkBatch,
)
from iso_assistant.llm.fake import FakeLLMClient


def _chunk(index: int, text: str, start_offset: int) -> DocumentChunk:
    return DocumentChunk(
        chunk_index=index,
        text=text,
        start_offset=start_offset,
        end_offset=start_offset + len(text),
    )


def _response() -> str:
    return json.dumps(
        {
            "summary": "s",
            "themes": ["t"],
            "findings": [
                {
                    "category": "POTENTIAL_CONFORMITY",
                    "statement": "Access control described.",
                    "local_start_offset": 0,
                    "local_end_offset": 6,
                    "source_quote": "Access",
                    "justification": "quote names access control",
                    "requirement_refs": ["A.5.15"],
                    "confidence": 0.8,
                }
            ],
            "warnings": [],
        }
    )


def _analyzer(client=None) -> SemanticDocumentAnalyzer:
    client = client or FakeLLMClient(_response())
    engine = SemanticAnalysisEngine(client, DEFAULT_ISO27001_PROFILE, model="m")
    return SemanticDocumentAnalyzer(engine)


def test_satisfies_document_analyzer_protocol():
    assert isinstance(_analyzer(), DocumentAnalyzer)


def test_uses_filename_from_context():
    analyzer = _analyzer()
    chunks = [_chunk(0, "Access Control", 0)]
    with use_document_filename("policy.pdf"):
        findings = analyzer.analyze_chunks(chunks)
    assert len(findings) == 1
    assert findings[0].source_filename == "policy.pdf"
    assert findings[0].source_start_offset == 0
    assert findings[0].source_end_offset == 6
    assert findings[0].source_quote == "Access"


def test_falls_back_to_configured_filename():
    analyzer = SemanticDocumentAnalyzer(
        SemanticAnalysisEngine(FakeLLMClient(_response()), DEFAULT_ISO27001_PROFILE, model="m"),
        filename="fallback.pdf",
    )
    findings = analyzer.analyze_chunks([_chunk(0, "Access Control", 0)])
    assert findings[0].source_filename == "fallback.pdf"


def test_findings_pass_handler_traceability_validation():
    analyzer = _analyzer()
    chunks = [_chunk(0, "Access Control", 0), _chunk(1, "More text", 14)]
    with use_document_filename("policy.pdf"):
        findings = analyzer.analyze_chunks(chunks)

    input_model = DocumentAnalysisInput(
        filename="policy.pdf", chunk_batch=DocumentChunkBatch(chunks=chunks)
    )
    # Must not raise.
    _validate_findings_against_input(findings, input_model)


def test_empty_chunks_no_llm_call():
    client = FakeLLMClient(_response())
    analyzer = _analyzer(client)
    with use_document_filename("policy.pdf"):
        findings = analyzer.analyze_chunks([])
    assert findings == []
    assert client.call_count == 0


def test_absolute_offsets_preserved():
    analyzer = _analyzer()
    with use_document_filename("policy.pdf"):
        findings = analyzer.analyze_chunks([_chunk(0, "Access Control", 100)])
    assert findings[0].source_start_offset == 100
    assert findings[0].source_end_offset == 106


def test_context_filename_rejects_blank():
    with pytest.raises(ValueError), use_document_filename("  "):
        pass