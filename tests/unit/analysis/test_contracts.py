"""Unit tests for semantic analysis Pydantic contracts (TASK 6.2.1)."""

import pytest
from pydantic import ValidationError as PydanticValidationError

from iso_assistant.analysis.contracts import (
    AnalysisStatus,
    FindingCategory,
    SemanticAnalysisInput,
    SemanticAnalysisResult,
    SemanticFinding,
    SourceChunkReference,
)
from iso_assistant.automation.tasks.iso27001.document_chunk import (
    DocumentChunk,
    DocumentChunkBatch,
)


def _chunk(index: int, text: str, start_offset: int) -> DocumentChunk:
    return DocumentChunk(
        chunk_index=index,
        text=text,
        start_offset=start_offset,
        end_offset=start_offset + len(text),
    )


def _ref(**overrides) -> SourceChunkReference:
    data = {
        "chunk_index": 0,
        "chunk_id": "chunk-0",
        "page_number": None,
        "section": None,
        "start_offset": 0,
        "end_offset": 6,
        "quote": "Access",
    }
    data.update(overrides)
    return SourceChunkReference(**data)


def _finding(**overrides) -> SemanticFinding:
    data = {
        "finding_id": "f0",
        "category": FindingCategory.POTENTIAL_CONFORMITY,
        "statement": "Access control is described.",
        "source_refs": [_ref()],
        "justification": "The quote names access control.",
        "requirement_refs": ["A.5.15"],
        "confidence": 0.9,
    }
    data.update(overrides)
    return SemanticFinding(**data)


def _result(**overrides) -> SemanticAnalysisResult:
    data = {
        "analysis_id": "a0",
        "document_id": None,
        "filename": "policy.pdf",
        "provider": "ollama",
        "model": "llama3",
        "profile_id": "iso27001.semantic_analysis",
        "profile_version": "1.0.0",
        "standard_edition": "ISO/IEC 27001:2022",
        "status": AnalysisStatus.COMPLETED,
        "summary": "summary",
        "themes": ["access"],
        "findings": [_finding()],
        "warnings": [],
        "limitations": [],
        "analyzed_chunk_count": 1,
    }
    data.update(overrides)
    return SemanticAnalysisResult(**data)


# ---------------------------------------------------------------------------
# SourceChunkReference
# ---------------------------------------------------------------------------

def test_ref_rejects_end_not_greater_than_start():
    with pytest.raises(PydanticValidationError):
        _ref(start_offset=5, end_offset=5)


def test_ref_rejects_blank_quote():
    with pytest.raises(PydanticValidationError):
        _ref(quote="   ")


def test_ref_forbids_extra_fields():
    with pytest.raises(PydanticValidationError):
        _ref(unexpected="x")


# ---------------------------------------------------------------------------
# SemanticFinding
# ---------------------------------------------------------------------------

def test_finding_requires_at_least_one_source_ref():
    with pytest.raises(PydanticValidationError):
        _finding(source_refs=[])


def test_finding_rejects_blank_statement():
    with pytest.raises(PydanticValidationError):
        _finding(statement="  ")


def test_finding_rejects_unknown_category():
    with pytest.raises(PydanticValidationError):
        _finding(category="NOT_A_CATEGORY")


# ---------------------------------------------------------------------------
# SemanticAnalysisResult
# ---------------------------------------------------------------------------

def test_result_rejects_duplicate_finding_ids():
    with pytest.raises(PydanticValidationError, match="unique"):
        _result(findings=[_finding(finding_id="dup"), _finding(finding_id="dup")])


def test_insufficient_context_must_not_have_findings():
    with pytest.raises(PydanticValidationError, match="INSUFFICIENT_CONTEXT"):
        _result(status=AnalysisStatus.INSUFFICIENT_CONTEXT, findings=[_finding()])


def test_result_forbids_extra_fields():
    with pytest.raises(PydanticValidationError):
        _result(raw_llm_response="secret")


def test_result_is_json_serializable():
    payload = _result().model_dump_json()
    assert "A.5.15" in payload


# ---------------------------------------------------------------------------
# SemanticAnalysisInput
# ---------------------------------------------------------------------------

def test_input_builds_from_chunk_batch():
    model = SemanticAnalysisInput(
        filename="policy.pdf",
        chunk_batch=DocumentChunkBatch(chunks=[_chunk(0, "Access", 0)]),
        profile_id="p",
        profile_version="1.0.0",
    )
    assert model.chunk_batch.chunks[0].text == "Access"
    assert model.document_id is None


def test_input_rejects_blank_filename():
    with pytest.raises(PydanticValidationError):
        SemanticAnalysisInput(
            filename="  ", profile_id="p", profile_version="1.0.0"
        )