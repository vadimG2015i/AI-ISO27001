"""Integration regression tests for LLM document analysis evaluation.

Tests the full pipeline:

    FakeLLMClient → LLMDocumentAnalyzer → DocumentAnalysisHandler

using the golden evaluation dataset. All tests run offline with no network or
API calls.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest

from iso_assistant.automation.contracts import ExecutionContext
from iso_assistant.automation.tasks.iso27001.document_analysis import (
    DocumentAnalysisInput,
    DocumentAnalysisOutput,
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
from iso_assistant.llm.fake import FakeLLMClient
from tests.fixtures.llm_evaluation.metrics import compute_metrics

FIXTURES_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "llm_evaluation"

DATASET_FILES = [
    "iso_policy_sample.json",
    "iso_access_control_sample.json",
    "iso_incident_management_sample.json",
]


def _load_dataset(filename: str) -> dict:
    path = FIXTURES_DIR / filename
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _make_single_chunk(source_text: str) -> DocumentChunk:
    return DocumentChunk(
        chunk_index=0,
        text=source_text,
        start_offset=0,
        end_offset=len(source_text),
        character_count=len(source_text),
    )


def _build_fake_response(expected_findings: list[dict]) -> str:
    findings = []
    for finding in expected_findings:
        findings.append(
            {
                "finding_type": finding["finding_type"],
                "statement": finding["statement"],
                "local_start_offset": finding["start_offset"],
                "local_end_offset": finding["end_offset"],
                "source_quote": finding["source_quote"],
                "confidence": 0.95,
            }
        )
    return json.dumps({"findings": findings}, ensure_ascii=False)


def _context() -> ExecutionContext:
    return ExecutionContext(
        run_id=uuid.uuid4(),
        task_run_id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
    )


# ---------------------------------------------------------------------------
# Full pipeline regression tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("dataset_file", DATASET_FILES)
def test_full_pipeline_matches_golden_dataset(dataset_file):
    """Full pipeline: FakeLLMClient → Analyzer → Handler matches golden dataset."""

    data = _load_dataset(dataset_file)
    source_text = data["source_text"]
    expected_findings = data["expected_findings"]

    chunk = _make_single_chunk(source_text)
    fake_response = _build_fake_response(expected_findings)
    fake_client = FakeLLMClient(fake_response)

    analyzer = LLMDocumentAnalyzer(
        llm_client=fake_client,
        model="fake-model",
        filename=data["filename"],
    )
    register_analyzer(analyzer)

    try:
        input_model = DocumentAnalysisInput(
            filename=data["filename"],
            chunk_batch=DocumentChunkBatch(chunks=[chunk]),
        )

        output = analyze_document_handler(_context(), input_model)

        assert isinstance(output, DocumentAnalysisOutput)
        assert output.filename == data["filename"]
        assert output.analyzed_chunk_count == 1

        metrics = compute_metrics(output.findings, expected_findings)

        assert metrics["precision"] == 1.0, (
            f"{dataset_file}: precision={metrics['precision']}, fp={metrics['fp']}"
        )
        assert metrics["recall"] == 1.0, (
            f"{dataset_file}: recall={metrics['recall']}, fn={metrics['fn']}"
        )
        assert metrics["f1"] == 1.0, f"{dataset_file}: f1={metrics['f1']}"
        assert metrics["tp"] == len(expected_findings)
        assert metrics["fp"] == 0
        assert metrics["fn"] == 0
    finally:
        register_analyzer(None)


@pytest.mark.parametrize("dataset_file", DATASET_FILES)
def test_pipeline_is_deterministic(dataset_file):
    """Same input produces same output across repeated handler calls."""

    data = _load_dataset(dataset_file)
    source_text = data["source_text"]
    expected_findings = data["expected_findings"]

    chunk = _make_single_chunk(source_text)
    fake_response = _build_fake_response(expected_findings)

    outputs = []
    for _ in range(3):
        fake_client = FakeLLMClient(fake_response)
        analyzer = LLMDocumentAnalyzer(
            llm_client=fake_client,
            model="fake-model",
            filename=data["filename"],
        )
        register_analyzer(analyzer)

        try:
            input_model = DocumentAnalysisInput(
                filename=data["filename"],
                chunk_batch=DocumentChunkBatch(chunks=[chunk]),
            )
            output = analyze_document_handler(_context(), input_model)
            outputs.append(output)
        finally:
            register_analyzer(None)

    # All three runs should produce identical findings
    first_findings = [
        (f.finding_type, f.source_quote, f.source_start_offset, f.source_end_offset)
        for f in outputs[0].findings
    ]
    for output in outputs[1:]:
        subsequent_findings = [
            (f.finding_type, f.source_quote, f.source_start_offset, f.source_end_offset)
            for f in output.findings
        ]
        assert subsequent_findings == first_findings


def test_pipeline_all_finding_types():
    """Pipeline output covers all FindingType values across the dataset."""

    seen_types: set[str] = set()

    for dataset_file in DATASET_FILES:
        data = _load_dataset(dataset_file)
        source_text = data["source_text"]
        expected_findings = data["expected_findings"]

        chunk = _make_single_chunk(source_text)
        fake_response = _build_fake_response(expected_findings)
        fake_client = FakeLLMClient(fake_response)

        analyzer = LLMDocumentAnalyzer(
            llm_client=fake_client,
            model="fake-model",
            filename=data["filename"],
        )
        register_analyzer(analyzer)

        try:
            input_model = DocumentAnalysisInput(
                filename=data["filename"],
                chunk_batch=DocumentChunkBatch(chunks=[chunk]),
            )
            output = analyze_document_handler(_context(), input_model)

            for finding in output.findings:
                seen_types.add(finding.finding_type.value)
        finally:
            register_analyzer(None)

    expected_types = {
        "POLICY_STATEMENT",
        "PROCESS_DESCRIPTION",
        "CONTROL_DESCRIPTION",
        "RESPONSIBILITY",
        "EVIDENCE_REFERENCE",
        "RISK_STATEMENT",
        "OTHER",
    }
    assert seen_types == expected_types, f"Missing types: {expected_types - seen_types}"


# ---------------------------------------------------------------------------
# Multi-chunk regression through handler
# ---------------------------------------------------------------------------


def test_pipeline_multi_chunk_absolute_offsets():
    """Multi-chunk analysis through handler produces correct absolute offsets."""

    data = _load_dataset("iso_access_control_sample.json")
    source_text = data["source_text"]
    expected_findings = data["expected_findings"]

    mid = len(source_text) // 2
    chunk1 = DocumentChunk(
        chunk_index=0,
        text=source_text[:mid],
        start_offset=0,
        end_offset=mid,
        character_count=mid,
    )
    chunk2 = DocumentChunk(
        chunk_index=1,
        text=source_text[mid:],
        start_offset=mid,
        end_offset=len(source_text),
        character_count=len(source_text) - mid,
    )

    # Build per-chunk responses
    findings_chunk1 = []
    findings_chunk2 = []
    for finding in expected_findings:
        start = finding["start_offset"]
        end = finding["end_offset"]
        if end <= mid:
            findings_chunk1.append(
                {
                    "finding_type": finding["finding_type"],
                    "statement": finding["statement"],
                    "local_start_offset": start,
                    "local_end_offset": end,
                    "source_quote": finding["source_quote"],
                    "confidence": 0.95,
                }
            )
        elif start >= mid:
            findings_chunk2.append(
                {
                    "finding_type": finding["finding_type"],
                    "statement": finding["statement"],
                    "local_start_offset": start - mid,
                    "local_end_offset": end - mid,
                    "source_quote": finding["source_quote"],
                    "confidence": 0.95,
                }
            )
        else:
            # Finding spans the chunk boundary - skip for this deterministic test
            pass

    response1 = json.dumps({"findings": findings_chunk1}, ensure_ascii=False)
    response2 = json.dumps({"findings": findings_chunk2}, ensure_ascii=False)

    # Sequential client returns response1 for first call, response2 for second
    call_index = [0]

    class _SequentialClient:
        def complete(self, request: LLMRequest) -> LLMResponse:
            idx = call_index[0]
            call_index[0] += 1
            response = response1 if idx == 0 else response2
            return FakeLLMClient(response).complete(request)

    fake_client = _SequentialClient()
    analyzer = LLMDocumentAnalyzer(
        llm_client=fake_client,
        model="fake-model",
        filename=data["filename"],
    )
    register_analyzer(analyzer)

    try:
        input_model = DocumentAnalysisInput(
            filename=data["filename"],
            chunk_batch=DocumentChunkBatch(chunks=[chunk1, chunk2]),
        )
        output = analyze_document_handler(_context(), input_model)

        assert isinstance(output, DocumentAnalysisOutput)
        assert output.analyzed_chunk_count == 2

        # All findings must have valid absolute offsets and matching quotes
        for finding in output.findings:
            assert finding.source_start_offset >= 0
            assert finding.source_end_offset <= len(source_text)
            assert finding.source_start_offset < finding.source_end_offset
            assert (
                source_text[finding.source_start_offset : finding.source_end_offset]
                == finding.source_quote
            )
            assert 0 <= finding.source_chunk_index < 2

        # Metrics should be perfect for findings that don't span chunk boundary
        matchable_expected = [
            f
            for f in expected_findings
            if f["end_offset"] <= mid or f["start_offset"] >= mid
        ]
        metrics = compute_metrics(output.findings, matchable_expected)
        assert metrics["precision"] == 1.0
        assert metrics["recall"] == 1.0
    finally:
        register_analyzer(None)


# ---------------------------------------------------------------------------
# Error handling regression through handler
# ---------------------------------------------------------------------------


def test_handler_raises_when_no_analyzer_registered():
    """Handler raises DocumentAnalyzerError when no analyzer is registered."""

    from iso_assistant.automation.errors import DocumentAnalyzerError

    register_analyzer(None)
    try:
        chunk = _make_single_chunk("Some document text.")
        input_model = DocumentAnalysisInput(
            filename="test.txt",
            chunk_batch=DocumentChunkBatch(chunks=[chunk]),
        )
        with pytest.raises(DocumentAnalyzerError):
            analyze_document_handler(_context(), input_model)
    finally:
        register_analyzer(None)


def test_handler_returns_empty_output_for_empty_findings():
    """Handler returns valid output when analyzer returns no findings."""

    chunk = _make_single_chunk("Some document text with no findings.")
    response = json.dumps({"findings": []})
    fake_client = FakeLLMClient(response)

    analyzer = LLMDocumentAnalyzer(
        llm_client=fake_client,
        model="fake-model",
        filename="test.txt",
    )
    register_analyzer(analyzer)

    try:
        input_model = DocumentAnalysisInput(
            filename="test.txt",
            chunk_batch=DocumentChunkBatch(chunks=[chunk]),
        )
        output = analyze_document_handler(_context(), input_model)

        assert isinstance(output, DocumentAnalysisOutput)
        assert output.findings == []
        assert output.finding_count == 0
        assert output.analyzed_chunk_count == 1
    finally:
        register_analyzer(None)


def test_handler_validates_traceability():
    """Handler validates that findings match source text (traceability)."""

    from iso_assistant.automation.errors import DocumentAnalyzerError

    chunk = _make_single_chunk("The quick brown fox jumps.")
    # Response with a quote that doesn't match chunk text
    response = json.dumps(
        {
            "findings": [
                {
                    "finding_type": "POLICY_STATEMENT",
                    "statement": "Some statement.",
                    "local_start_offset": 0,
                    "local_end_offset": 3,
                    "source_quote": "nonexistent",
                    "confidence": 0.9,
                }
            ]
        }
    )
    fake_client = FakeLLMClient(response)

    analyzer = LLMDocumentAnalyzer(
        llm_client=fake_client,
        model="fake-model",
        filename="test.txt",
    )
    register_analyzer(analyzer)

    try:
        input_model = DocumentAnalysisInput(
            filename="test.txt",
            chunk_batch=DocumentChunkBatch(chunks=[chunk]),
        )
        with pytest.raises(DocumentAnalyzerError):
            analyze_document_handler(_context(), input_model)
    finally:
        register_analyzer(None)


__all__ = []
