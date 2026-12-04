"""Live OpenAI integration tests for the full LLM document analysis chain.

Chain under test:

    OpenAI API → OpenAIAdapter → LLMClient → LLMDocumentAnalyzer → DocumentAnalysisHandler

These tests make REAL network calls to the OpenAI API. They are gated behind the
ISO_ASSISTANT_RUN_LLM_INTEGRATION=1 environment variable and require OPENAI_API_KEY
and ISO_ASSISTANT_OPENAI_MODEL. Without the opt-in, all tests are skipped.

No mocks, no monkeypatch, no fake transport and no substitution of
client.responses.create are used in live scenarios.
"""

from __future__ import annotations

import uuid

import pytest

from iso_assistant.automation.contracts import ExecutionContext
from iso_assistant.automation.tasks.iso27001.document_analysis import (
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
from iso_assistant.automation.tasks.iso27001.llm_document_analyzer import (
    LLMDocumentAnalyzer,
)
from iso_assistant.llm.contracts import LLMRequest, LLMResponse
from iso_assistant.llm.openai_adapter import OpenAIAdapter

SOURCE_TEXT = (
    "Access Control Policy\n"
    "\n"
    "1. POLICY_STATEMENT: The organization maintains an access control policy.\n"
    "2. PROCESS_DESCRIPTION: User access is granted based on business need.\n"
    "3. CONTROL_DESCRIPTION: Access rights are reviewed on a quarterly basis.\n"
    "4. RESPONSIBILITY: The information security officer manages access reviews.\n"
)

FILENAME = "live-access-control-policy.txt"


def _context() -> ExecutionContext:
    return ExecutionContext(
        run_id=uuid.uuid4(),
        task_run_id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
    )


def _make_chunks(source_text: str, num_chunks: int) -> list[DocumentChunk]:
    """Split source_text into ``num_chunks`` consecutive equal chunks."""

    total = len(source_text)
    chunk_size = total // num_chunks
    chunks: list[DocumentChunk] = []
    offset = 0
    for i in range(num_chunks):
        end = total if i == num_chunks - 1 else offset + chunk_size
        text = source_text[offset:end]
        chunks.append(
            DocumentChunk(
                chunk_index=i,
                text=text,
                start_offset=offset,
                end_offset=end,
                character_count=len(text),
            )
        )
        offset = end
    return chunks


def _assert_finding_traceable(finding: DocumentFinding, source_text: str) -> None:
    """Independent traceability checks for a single finding."""

    assert finding.source_start_offset >= 0
    assert finding.source_end_offset <= len(source_text)
    assert finding.source_start_offset < finding.source_end_offset
    assert (
        source_text[finding.source_start_offset : finding.source_end_offset]
        == finding.source_quote
    )
    assert finding.source_quote.strip() != ""
    assert finding.statement.strip() != ""
    assert finding.finding_id.strip() != ""


@pytest.fixture
def registered_llm_analyzer(
    live_adapter: OpenAIAdapter, live_model: str
) -> LLMDocumentAnalyzer:
    """Register a real LLMDocumentAnalyzer backed by the live OpenAI adapter.

    Clears the registration after the test to avoid leaking global state.
    """

    analyzer = LLMDocumentAnalyzer(
        llm_client=live_adapter,
        model=live_model,
        filename=FILENAME,
    )
    register_analyzer(analyzer)
    yield analyzer
    register_analyzer(None)


# ---------------------------------------------------------------------------
# 6.1 Real API smoke test
# ---------------------------------------------------------------------------


@pytest.mark.llm_live
def test_openai_adapter_complete_live(live_adapter: OpenAIAdapter, live_model: str):
    """Real OpenAI API call via OpenAIAdapter.complete()."""

    request = LLMRequest(
        prompt="Reply with exactly this sentence: ISO 27001 access control policy.",
        model=live_model,
        temperature=0.0,
    )

    response = live_adapter.complete(request)

    assert isinstance(response, LLMResponse)
    assert response.text is not None and response.text.strip() != ""
    assert response.model is not None and response.model.strip() != ""
    assert response.provider == "openai"

    if response.usage is not None:
        assert isinstance(response.usage, dict)
        for key, value in response.usage.items():
            assert isinstance(key, str)
            assert isinstance(value, int)


# ---------------------------------------------------------------------------
# 6.2 Real LLMDocumentAnalyzer test
# ---------------------------------------------------------------------------


@pytest.mark.llm_live
def test_llm_document_analyzer_live(
    live_adapter: OpenAIAdapter,
    live_model: str,
    registered_llm_analyzer: LLMDocumentAnalyzer,
):
    """Real LLMDocumentAnalyzer against OpenAI API with a single chunk."""

    chunks = _make_chunks(SOURCE_TEXT, num_chunks=1)
    analyzer = registered_llm_analyzer

    findings = analyzer.analyze_chunks(chunks)

    assert isinstance(findings, list)
    assert len(findings) >= 1, "Analyzer must return at least one finding"
    for finding in findings:
        assert isinstance(finding, DocumentFinding)
        assert finding.finding_type in FindingType
        assert finding.source_filename == FILENAME
        assert 0 <= finding.source_chunk_index < len(chunks)
        _assert_finding_traceable(finding, SOURCE_TEXT)


# ---------------------------------------------------------------------------
# 6.3 Real DocumentAnalysisHandler test
# ---------------------------------------------------------------------------


@pytest.mark.llm_live
def test_document_analysis_handler_live(
    live_adapter: OpenAIAdapter,
    live_model: str,
    registered_llm_analyzer: LLMDocumentAnalyzer,
):
    """Real DocumentAnalysisHandler through the full chain."""

    chunks = _make_chunks(SOURCE_TEXT, num_chunks=1)
    input_model = DocumentAnalysisInput(
        filename=FILENAME,
        chunk_batch=DocumentChunkBatch(chunks=chunks),
    )

    output = analyze_document_handler(_context(), input_model)

    assert isinstance(output, DocumentAnalysisOutput)
    assert output.finding_count >= 1, "Handler must return at least one finding"
    assert len(output.findings) >= 1, "Handler findings list must not be empty"
    assert output.filename == FILENAME
    assert output.analyzed_chunk_count == len(chunks)
    assert output.finding_count == len(output.findings)

    for finding in output.findings:
        assert isinstance(finding, DocumentFinding)
        assert finding.finding_type in FindingType
        assert finding.source_filename == FILENAME
        _assert_finding_traceable(finding, SOURCE_TEXT)


# ---------------------------------------------------------------------------
# 6.4 Multi-chunk live test
# ---------------------------------------------------------------------------


@pytest.mark.llm_live
def test_llm_document_analyzer_multi_chunk_live(
    live_adapter: OpenAIAdapter,
    live_model: str,
    registered_llm_analyzer: LLMDocumentAnalyzer,
):
    """Real LLMDocumentAnalyzer across multiple chunks of one document."""

    num_chunks = 2
    chunks = _make_chunks(SOURCE_TEXT, num_chunks=num_chunks)
    analyzer = registered_llm_analyzer

    findings = analyzer.analyze_chunks(chunks)

    assert isinstance(findings, list)

    for finding in findings:
        assert isinstance(finding, DocumentFinding)
        assert finding.finding_type in FindingType
        assert finding.source_filename == FILENAME
        assert 0 <= finding.source_chunk_index < num_chunks
        _assert_finding_traceable(finding, SOURCE_TEXT)

    chunk_indices_seen = {finding.source_chunk_index for finding in findings}
    assert chunk_indices_seen.issubset({i for i in range(num_chunks)})


__all__ = []
