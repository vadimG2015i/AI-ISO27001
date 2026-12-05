# TASK 6.5.6-R1-SOURCE-AUDIT — Test Sources

Full source code of both test files, unmodified, line-for-line as they exist in the repository.

## File 1: `tests/unit/llm/test_evaluation_dataset.py`

Line count: 1210 lines

```python
"""Unit tests for the LLM evaluation dataset and deterministic regression tests.

Uses ``FakeLLMClient`` to simulate LLM responses and ``LLMDocumentAnalyzer`` to
produce findings, then compares them against the golden dataset using precision,
recall, and F1 metrics. All tests run offline with no network or API calls.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from iso_assistant.automation.tasks.iso27001.document_analysis import (
    DocumentFinding,
    FindingType,
)
from iso_assistant.automation.tasks.iso27001.document_chunk import (
    DocumentChunk,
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

FINDING_TYPE_MARKERS = {
    "POLICY_STATEMENT:",
    "PROCESS_DESCRIPTION:",
    "CONTROL_DESCRIPTION:",
    "RESPONSIBILITY:",
    "EVIDENCE_REFERENCE:",
    "RISK_STATEMENT:",
    "OTHER:",
}


def _load_dataset(filename: str) -> dict:
    """Load a dataset JSON file from the fixtures directory."""

    path = FIXTURES_DIR / filename
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _make_single_chunk(source_text: str) -> DocumentChunk:
    """Create a single ``DocumentChunk`` covering the entire source text."""

    return DocumentChunk(
        chunk_index=0,
        text=source_text,
        start_offset=0,
        end_offset=len(source_text),
        character_count=len(source_text),
    )


def _build_fake_response(
    expected_findings: list[dict],
) -> str:
    """Build a FakeLLMClient response JSON from expected findings.

    Since the chunk covers the whole document (start_offset=0), local offsets
    equal document-level offsets.
    """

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


class _EmptyResponseClient:
    """Test-only LLMClient that returns an LLMResponse with whitespace-only text.

    ``LLMResponse.text`` requires min_length=1, so an empty string cannot be
    constructed. A whitespace-only string passes construction but is rejected
    by ``LLMDocumentAnalyzer._parse_response`` which checks ``strip()``.
    """

    def complete(self, request: LLMRequest) -> LLMResponse:
        return LLMResponse(
            text=" ",
            model="fake-model",
            finish_reason="stop",
            request_id=None,
            provider="fake",
            usage=None,
        )


# ---------------------------------------------------------------------------
# Dataset integrity tests
# ---------------------------------------------------------------------------


def test_dataset_files_exist():
    """All dataset files exist and are readable."""

    for filename in DATASET_FILES:
        path = FIXTURES_DIR / filename
        assert path.exists(), f"Dataset file missing: {filename}"
        assert path.is_file()


def test_dataset_ids_unique():
    """dataset_id values are unique across all dataset files."""

    ids = [_load_dataset(f)["dataset_id"] for f in DATASET_FILES]
    assert len(ids) == len(set(ids)), f"Duplicate dataset_id values: {ids}"


def test_dataset_version_non_empty():
    """dataset_version is a non-empty string in every dataset file."""

    for filename in DATASET_FILES:
        data = _load_dataset(filename)
        assert isinstance(data["dataset_version"], str), (
            f"{filename}: dataset_version must be a string"
        )
        assert data["dataset_version"].strip() != "", (
            f"{filename}: dataset_version must not be empty"
        )


def test_filename_non_empty():
    """filename is a non-empty string in every dataset file."""

    for filename in DATASET_FILES:
        data = _load_dataset(filename)
        assert isinstance(data["filename"], str), (
            f"{filename}: filename must be a string"
        )
        assert data["filename"].strip() != "", (
            f"{filename}: filename must not be empty"
        )


def test_source_text_non_empty():
    """source_text is a non-empty string in every dataset file."""

    for filename in DATASET_FILES:
        data = _load_dataset(filename)
        assert isinstance(data["source_text"], str), (
            f"{filename}: source_text must be a string"
        )
        assert data["source_text"].strip() != "", (
            f"{filename}: source_text must not be empty"
        )


def test_expected_findings_non_empty_list():
    """expected_findings is a non-empty list in every dataset file."""

    for filename in DATASET_FILES:
        data = _load_dataset(filename)
        assert isinstance(data["expected_findings"], list), (
            f"{filename}: expected_findings must be a list"
        )
        assert len(data["expected_findings"]) > 0, (
            f"{filename}: expected_findings must not be empty"
        )


def test_dataset_minimum_findings():
    """Dataset contains at least 12 expected findings in total."""

    total = 0
    for filename in DATASET_FILES:
        data = _load_dataset(filename)
        total += len(data["expected_findings"])
    assert total >= 12, f"Expected at least 12 findings, got {total}"


def test_dataset_covers_all_finding_types():
    """All 7 FindingType values are represented in the dataset."""

    seen_types: set[str] = set()
    for filename in DATASET_FILES:
        data = _load_dataset(filename)
        for finding in data["expected_findings"]:
            seen_types.add(finding["finding_type"])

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


def test_finding_required_fields():
    """Each expected finding has all required fields."""

    required_fields = {
        "finding_type",
        "statement",
        "source_quote",
        "start_offset",
        "end_offset",
    }

    for filename in DATASET_FILES:
        data = _load_dataset(filename)
        for finding in data["expected_findings"]:
            missing = required_fields - set(finding.keys())
            assert not missing, f"{filename}: finding missing fields: {missing}"
            assert finding["statement"].strip() != ""
            assert finding["source_quote"].strip() != ""


def test_finding_type_valid():
    """finding_type in expected findings is a valid FindingType value."""

    for filename in DATASET_FILES:
        data = _load_dataset(filename)
        for finding in data["expected_findings"]:
            assert finding["finding_type"] in FindingType.__members__, (
                f"{filename}: invalid finding_type {finding['finding_type']}"
            )


def test_offsets_are_integers_not_bool():
    """start_offset and end_offset are integers, not booleans."""

    for filename in DATASET_FILES:
        data = _load_dataset(filename)

        for finding in data["expected_findings"]:
            start = finding["start_offset"]
            end = finding["end_offset"]

            assert type(start) is int, (
                f"{filename}: start_offset must be strict int, got {type(start).__name__}"
            )
            assert type(end) is int, (
                f"{filename}: end_offset must be strict int, got {type(end).__name__}"
            )


def test_start_offset_non_negative():
    """start_offset >= 0 for every expected finding."""

    for filename in DATASET_FILES:
        data = _load_dataset(filename)
        for finding in data["expected_findings"]:
            assert finding["start_offset"] >= 0, (
                f"{filename}: negative start_offset {finding['start_offset']}"
            )


def test_end_offset_gt_start_offset():
    """end_offset > start_offset for every expected finding."""

    for filename in DATASET_FILES:
        data = _load_dataset(filename)
        for finding in data["expected_findings"]:
            assert finding["end_offset"] > finding["start_offset"], (
                f"{filename}: end_offset <= start_offset"
            )


def test_end_offset_within_text_length():
    """end_offset <= len(source_text) for every expected finding."""

    for filename in DATASET_FILES:
        data = _load_dataset(filename)
        source_text = data["source_text"]

        for finding in data["expected_findings"]:
            assert finding["end_offset"] <= len(source_text), (
                f"{filename}: end_offset {finding['end_offset']} "
                f"exceeds text length {len(source_text)}"
            )


def test_source_quote_exact_match():
    """source_quote exactly matches source_text[start_offset:end_offset]."""

    for filename in DATASET_FILES:
        data = _load_dataset(filename)
        source_text = data["source_text"]

        for finding in data["expected_findings"]:
            start = finding["start_offset"]
            end = finding["end_offset"]
            quote = finding["source_quote"]

            assert source_text[start:end] == quote, (
                f"{filename}: quote mismatch at [{start}:{end}]"
            )


def test_no_category_markers_in_source_text():
    """source_text does not contain FindingType classification markers."""

    for filename in DATASET_FILES:
        data = _load_dataset(filename)
        source_text = data["source_text"]

        for marker in FINDING_TYPE_MARKERS:
            assert marker not in source_text, (
                f"{filename}: source_text contains category marker '{marker}'"
            )


# ---------------------------------------------------------------------------
# Deterministic regression tests with FakeLLMClient
# ---------------------------------------------------------------------------


def test_analyzer_matches_golden_dataset_perfectly():
    """LLMDocumentAnalyzer with FakeLLMClient achieves precision=recall=F1=1.0."""

    for filename in DATASET_FILES:
        data = _load_dataset(filename)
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

        findings = analyzer.analyze_chunks([chunk])

        metrics = compute_metrics(findings, expected_findings)

        assert metrics["precision"] == 1.0, (
            f"{filename}: precision={metrics['precision']}, fp={metrics['fp']}"
        )
        assert metrics["recall"] == 1.0, (
            f"{filename}: recall={metrics['recall']}, fn={metrics['fn']}"
        )
        assert metrics["f1"] == 1.0, f"{filename}: f1={metrics['f1']}"
        assert metrics["tp"] == len(expected_findings)
        assert metrics["fp"] == 0
        assert metrics["fn"] == 0


def test_analyzer_preserves_finding_types():
    """Analyzer output findings use valid FindingType values."""

    data = _load_dataset("iso_policy_sample.json")
    chunk = _make_single_chunk(data["source_text"])
    fake_response = _build_fake_response(data["expected_findings"])
    fake_client = FakeLLMClient(fake_response)

    analyzer = LLMDocumentAnalyzer(
        llm_client=fake_client,
        model="fake-model",
        filename=data["filename"],
    )

    findings = analyzer.analyze_chunks([chunk])

    for finding in findings:
        assert isinstance(finding, DocumentFinding)
        assert finding.finding_type in FindingType


def test_analyzer_preserves_source_filename():
    """Analyzer sets source_filename from constructor, not from LLM response."""

    data = _load_dataset("iso_policy_sample.json")
    chunk = _make_single_chunk(data["source_text"])
    fake_response = _build_fake_response(data["expected_findings"])
    fake_client = FakeLLMClient(fake_response)

    analyzer = LLMDocumentAnalyzer(
        llm_client=fake_client,
        model="fake-model",
        filename="custom-filename.txt",
    )

    findings = analyzer.analyze_chunks([chunk])

    for finding in findings:
        assert finding.source_filename == "custom-filename.txt"


def test_analyzer_computes_absolute_offsets():
    """Analyzer converts local offsets to absolute document offsets correctly."""

    data = _load_dataset("iso_policy_sample.json")
    source_text = data["source_text"]
    chunk = _make_single_chunk(source_text)
    fake_response = _build_fake_response(data["expected_findings"])
    fake_client = FakeLLMClient(fake_response)

    analyzer = LLMDocumentAnalyzer(
        llm_client=fake_client,
        model="fake-model",
        filename=data["filename"],
    )

    findings = analyzer.analyze_chunks([chunk])

    for finding in findings:
        assert finding.source_start_offset >= 0
        assert finding.source_end_offset <= len(source_text)
        assert finding.source_start_offset < finding.source_end_offset
        assert (
            source_text[finding.source_start_offset : finding.source_end_offset]
            == finding.source_quote
        )


# ---------------------------------------------------------------------------
# Regression: empty LLM response handling
# ---------------------------------------------------------------------------


def test_analyzer_rejects_empty_llm_response_text():
    """Analyzer raises InvalidDocumentFindingError when LLM returns empty text."""

    from iso_assistant.automation.errors import InvalidDocumentFindingError

    chunk = _make_single_chunk("Some document text.")
    empty_client = _EmptyResponseClient()

    analyzer = LLMDocumentAnalyzer(
        llm_client=empty_client,
        model="fake-model",
        filename="test.txt",
    )

    with pytest.raises(InvalidDocumentFindingError):
        analyzer.analyze_chunks([chunk])


# ---------------------------------------------------------------------------
# Regression: error and edge-case handling
# ---------------------------------------------------------------------------


def test_analyzer_rejects_invalid_json():
    """Analyzer raises InvalidDocumentFindingError on invalid JSON response."""

    from iso_assistant.automation.errors import InvalidDocumentFindingError

    chunk = _make_single_chunk("Some document text.")
    fake_client = FakeLLMClient("not valid json {{{")

    analyzer = LLMDocumentAnalyzer(
        llm_client=fake_client,
        model="fake-model",
        filename="test.txt",
    )

    with pytest.raises(InvalidDocumentFindingError):
        analyzer.analyze_chunks([chunk])


def test_analyzer_rejects_missing_quote_match():
    """Analyzer raises when source_quote does not match chunk text."""

    from iso_assistant.automation.errors import InvalidDocumentFindingError

    chunk = _make_single_chunk("The quick brown fox jumps.")
    response = json.dumps(
        {
            "findings": [
                {
                    "finding_type": "POLICY_STATEMENT",
                    "statement": "Some statement.",
                    "local_start_offset": 0,
                    "local_end_offset": 3,
                    "source_quote": "nonexistent quote",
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

    with pytest.raises(InvalidDocumentFindingError):
        analyzer.analyze_chunks([chunk])


def test_analyzer_handles_empty_findings():
    """Analyzer handles LLM returning an empty findings array."""

    chunk = _make_single_chunk("Some document text with no findings.")
    response = json.dumps({"findings": []})
    fake_client = FakeLLMClient(response)

    analyzer = LLMDocumentAnalyzer(
        llm_client=fake_client,
        model="fake-model",
        filename="test.txt",
    )

    findings = analyzer.analyze_chunks([chunk])
    assert findings == []


# ---------------------------------------------------------------------------
# FakeLLMClient behavior tests
# ---------------------------------------------------------------------------


def test_fake_client_call_count():
    """FakeLLMClient counts complete() calls correctly."""

    fake_client = FakeLLMClient("ok")
    assert fake_client.call_count == 0

    fake_client.complete(LLMRequest(prompt="a", model="m"))
    assert fake_client.call_count == 1

    fake_client.complete(LLMRequest(prompt="b", model="m"))
    assert fake_client.call_count == 2


def test_fake_client_request_history():
    """FakeLLMClient preserves request history."""

    fake_client = FakeLLMClient("ok")
    r1 = LLMRequest(prompt="first", model="m1")
    r2 = LLMRequest(prompt="second", model="m2")
    fake_client.complete(r1)
    fake_client.complete(r2)

    requests = fake_client.requests
    assert len(requests) == 2
    assert requests[0].prompt == "first"
    assert requests[1].prompt == "second"


def test_fake_client_is_deterministic():
    """FakeLLMClient returns the same response for every call."""

    fake_client = FakeLLMClient("deterministic response")
    resp1 = fake_client.complete(LLMRequest(prompt="a", model="m"))
    resp2 = fake_client.complete(LLMRequest(prompt="b", model="m"))

    assert resp1.text == resp2.text == "deterministic response"
    assert resp1.provider == "fake"


# ---------------------------------------------------------------------------
# Multi-chunk regression test
# ---------------------------------------------------------------------------


def test_multi_chunk_analyzer_regression():
    """Analyzer handles multiple chunks sequentially with correct absolute offsets."""

    data = _load_dataset("iso_access_control_sample.json")
    source_text = data["source_text"]
    expected_findings = data["expected_findings"]

    # Split into 2 chunks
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

    # Build per-chunk response JSONs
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

    analyzer = LLMDocumentAnalyzer(
        llm_client=_SequentialClient(),
        model="fake-model",
        filename=data["filename"],
    )

    findings = analyzer.analyze_chunks([chunk1, chunk2])

    # All findings should have correct absolute offsets
    for finding in findings:
        assert finding.source_start_offset >= 0
        assert finding.source_end_offset <= len(source_text)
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
    metrics = compute_metrics(findings, matchable_expected)
    assert metrics["precision"] == 1.0
    assert metrics["recall"] == 1.0


# ---------------------------------------------------------------------------
# Evaluator tests (metrics matching policy)
# ---------------------------------------------------------------------------


def _make_document_finding(
    finding_id: str,
    finding_type: FindingType,
    statement: str,
    source_filename: str,
    source_chunk_index: int,
    source_start_offset: int,
    source_end_offset: int,
    source_quote: str,
) -> DocumentFinding:
    """Create a DocumentFinding with valid offsets for the given quote."""

    return DocumentFinding(
        finding_id=finding_id,
        finding_type=finding_type,
        statement=statement,
        source_filename=source_filename,
        source_chunk_index=source_chunk_index,
        source_start_offset=source_start_offset,
        source_end_offset=source_end_offset,
        source_quote=source_quote,
    )


def test_metrics_full_match():
    """Full match: TP=1, FP=0, FN=0, all metrics 1.0."""

    expected = [
        {
            "finding_type": "POLICY_STATEMENT",
            "source_quote": "Access control is enforced.",
            "start_offset": 0,
            "end_offset": 23,
        }
    ]

    actual = [
        _make_document_finding(
            finding_id="f1",
            finding_type=FindingType.POLICY_STATEMENT,
            statement="Access control is enforced.",
            source_filename="test.txt",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=23,
            source_quote="Access control is enforced.",
        )
    ]

    metrics = compute_metrics(actual, expected)

    assert metrics["tp"] == 1
    assert metrics["fp"] == 0
    assert metrics["fn"] == 0
    assert metrics["precision"] == 1.0
    assert metrics["recall"] == 1.0
    assert metrics["f1"] == 1.0


def test_metrics_one_missed():
    """One of two expected findings not found: TP=1, FP=0, FN=1."""

    expected = [
        {
            "finding_type": "POLICY_STATEMENT",
            "source_quote": "Access control is enforced.",
            "start_offset": 0,
            "end_offset": 23,
        },
        {
            "finding_type": "RISK_STATEMENT",
            "source_quote": "Data may be lost.",
            "start_offset": 24,
            "end_offset": 37,
        },
    ]

    actual = [
        _make_document_finding(
            finding_id="f1",
            finding_type=FindingType.POLICY_STATEMENT,
            statement="Access control is enforced.",
            source_filename="test.txt",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=23,
            source_quote="Access control is enforced.",
        )
    ]

    metrics = compute_metrics(actual, expected)

    assert metrics["tp"] == 1
    assert metrics["fp"] == 0
    assert metrics["fn"] == 1
    assert metrics["precision"] == 1.0
    assert metrics["recall"] == 0.5
    assert metrics["f1"] == 2 / 3


def test_metrics_one_extra():
    """One extra actual finding: TP=0, FP=1, FN=0."""

    expected = [
        {
            "finding_type": "POLICY_STATEMENT",
            "source_quote": "Access control is enforced.",
            "start_offset": 0,
            "end_offset": 23,
        }
    ]

    actual = [
        _make_document_finding(
            finding_id="f1",
            finding_type=FindingType.POLICY_STATEMENT,
            statement="Access control is enforced.",
            source_filename="test.txt",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=23,
            source_quote="Access control is enforced.",
        ),
        _make_document_finding(
            finding_id="f2",
            finding_type=FindingType.OTHER,
            statement="Extra finding.",
            source_filename="test.txt",
            source_chunk_index=0,
            source_start_offset=24,
            source_end_offset=34,
            source_quote="Extra finding.",
        ),
    ]

    metrics = compute_metrics(actual, expected)

    assert metrics["tp"] == 1
    assert metrics["fp"] == 1
    assert metrics["fn"] == 0
    assert metrics["precision"] == 0.5
    assert metrics["recall"] == 1.0


def test_metrics_wrong_category():
    """Wrong category at correct offsets and quote: TP=0, FP=1, FN=1."""

    expected = [
        {
            "finding_type": "POLICY_STATEMENT",
            "source_quote": "Access control is enforced.",
            "start_offset": 0,
            "end_offset": 23,
        }
    ]

    actual = [
        _make_document_finding(
            finding_id="f1",
            finding_type=FindingType.RISK_STATEMENT,
            statement="Access control is enforced.",
            source_filename="test.txt",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=23,
            source_quote="Access control is enforced.",
        )
    ]

    metrics = compute_metrics(actual, expected)

    assert metrics["tp"] == 0
    assert metrics["fp"] == 1
    assert metrics["fn"] == 1
    assert metrics["precision"] == 0.0
    assert metrics["recall"] == 0.0


def test_metrics_wrong_start_offset():
    """Correct category and quote, wrong start_offset: TP=0, FP=1, FN=1."""

    expected = [
        {
            "finding_type": "POLICY_STATEMENT",
            "source_quote": "Access control is enforced.",
            "start_offset": 0,
            "end_offset": 23,
        }
    ]

    actual = [
        _make_document_finding(
            finding_id="f1",
            finding_type=FindingType.POLICY_STATEMENT,
            statement="Access control is enforced.",
            source_filename="test.txt",
            source_chunk_index=0,
            source_start_offset=1,
            source_end_offset=23,
            source_quote="Access control is enforced.",
        )
    ]

    metrics = compute_metrics(actual, expected)

    assert metrics["tp"] == 0
    assert metrics["fp"] == 1
    assert metrics["fn"] == 1


def test_metrics_wrong_end_offset():
    """Correct category and quote, wrong end_offset: TP=0, FP=1, FN=1."""

    expected = [
        {
            "finding_type": "POLICY_STATEMENT",
            "source_quote": "Access control is enforced.",
            "start_offset": 0,
            "end_offset": 23,
        }
    ]

    actual = [
        _make_document_finding(
            finding_id="f1",
            finding_type=FindingType.POLICY_STATEMENT,
            statement="Access control is enforced.",
            source_filename="test.txt",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=22,
            source_quote="Access control is enforced.",
        )
    ]

    metrics = compute_metrics(actual, expected)

    assert metrics["tp"] == 0
    assert metrics["fp"] == 1
    assert metrics["fn"] == 1


def test_metrics_wrong_source_quote():
    """Wrong source_quote at correct category and offsets: TP=0, FP=1, FN=1."""

    expected = [
        {
            "finding_type": "POLICY_STATEMENT",
            "source_quote": "Access control is enforced.",
            "start_offset": 0,
            "end_offset": 23,
        }
    ]

    actual = [
        _make_document_finding(
            finding_id="f1",
            finding_type=FindingType.POLICY_STATEMENT,
            statement="Access control is enforced.",
            source_filename="test.txt",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=23,
            source_quote="Wrong quote.",
        )
    ]

    metrics = compute_metrics(actual, expected)

    assert metrics["tp"] == 0
    assert metrics["fp"] == 1
    assert metrics["fn"] == 1


def test_metrics_one_expected_three_actual_same():
    """One expected, three identical actual: TP=1, FP=2, FN=0."""

    expected = [
        {
            "finding_type": "POLICY_STATEMENT",
            "source_quote": "Access control is enforced.",
            "start_offset": 0,
            "end_offset": 23,
        }
    ]

    actual = [
        _make_document_finding(
            finding_id="f1",
            finding_type=FindingType.POLICY_STATEMENT,
            statement="Access control is enforced.",
            source_filename="test.txt",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=23,
            source_quote="Access control is enforced.",
        ),
        _make_document_finding(
            finding_id="f2",
            finding_type=FindingType.POLICY_STATEMENT,
            statement="Access control is enforced.",
            source_filename="test.txt",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=23,
            source_quote="Access control is enforced.",
        ),
        _make_document_finding(
            finding_id="f3",
            finding_type=FindingType.POLICY_STATEMENT,
            statement="Access control is enforced.",
            source_filename="test.txt",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=23,
            source_quote="Access control is enforced.",
        ),
    ]

    metrics = compute_metrics(actual, expected)

    assert metrics["tp"] == 1
    assert metrics["fp"] == 2
    assert metrics["fn"] == 0
    assert metrics["precision"] == 1.0 / 3.0
    assert metrics["recall"] == 1.0


def test_metrics_two_expected_one_actual():
    """Two identical expected, one actual: TP=1, FP=0, FN=1."""

    expected = [
        {
            "finding_type": "POLICY_STATEMENT",
            "source_quote": "Access control is enforced.",
            "start_offset": 0,
            "end_offset": 23,
        },
        {
            "finding_type": "POLICY_STATEMENT",
            "source_quote": "Access control is enforced.",
            "start_offset": 0,
            "end_offset": 23,
        },
    ]

    actual = [
        _make_document_finding(
            finding_id="f1",
            finding_type=FindingType.POLICY_STATEMENT,
            statement="Access control is enforced.",
            source_filename="test.txt",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=23,
            source_quote="Access control is enforced.",
        )
    ]

    metrics = compute_metrics(actual, expected)

    assert metrics["tp"] == 1
    assert metrics["fp"] == 0
    assert metrics["fn"] == 1
    assert metrics["precision"] == 1.0
    assert metrics["recall"] == 0.5


def test_metrics_both_empty():
    """Empty expected and actual: all metrics 0.0."""

    metrics = compute_metrics([], [])

    assert metrics["tp"] == 0
    assert metrics["fp"] == 0
    assert metrics["fn"] == 0
    assert metrics["precision"] == 0.0
    assert metrics["recall"] == 0.0
    assert metrics["f1"] == 0.0


def test_metrics_empty_expected_nonempty_actual():
    """Empty expected, non-empty actual: TP=0, FP=N, FN=0, precision 0.0."""

    actual = [
        _make_document_finding(
            finding_id="f1",
            finding_type=FindingType.POLICY_STATEMENT,
            statement="Access control is enforced.",
            source_filename="test.txt",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=23,
            source_quote="Access control is enforced.",
        )
    ]

    metrics = compute_metrics(actual, [])

    assert metrics["tp"] == 0
    assert metrics["fp"] == 1
    assert metrics["fn"] == 0
    assert metrics["precision"] == 0.0
    assert metrics["recall"] == 0.0
    assert metrics["f1"] == 0.0


def test_metrics_nonempty_expected_empty_actual():
    """Non-empty expected, empty actual: TP=0, FP=0, FN=N, recall 0.0."""

    expected = [
        {
            "finding_type": "POLICY_STATEMENT",
            "source_quote": "Access control is enforced.",
            "start_offset": 0,
            "end_offset": 23,
        }
    ]

    metrics = compute_metrics([], expected)

    assert metrics["tp"] == 0
    assert metrics["fp"] == 0
    assert metrics["fn"] == 1
    assert metrics["precision"] == 0.0
    assert metrics["recall"] == 0.0
    assert metrics["f1"] == 0.0


def test_metrics_actual_order_independence():
    """Reordering actual findings does not change metrics."""

    expected = [
        {
            "finding_type": "POLICY_STATEMENT",
            "source_quote": "First finding.",
            "start_offset": 0,
            "end_offset": 13,
        },
        {
            "finding_type": "RISK_STATEMENT",
            "source_quote": "Second finding.",
            "start_offset": 14,
            "end_offset": 29,
        },
    ]

    actual_a = [
        _make_document_finding(
            finding_id="f1",
            finding_type=FindingType.POLICY_STATEMENT,
            statement="First finding.",
            source_filename="test.txt",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=13,
            source_quote="First finding.",
        ),
        _make_document_finding(
            finding_id="f2",
            finding_type=FindingType.RISK_STATEMENT,
            statement="Second finding.",
            source_filename="test.txt",
            source_chunk_index=0,
            source_start_offset=14,
            source_end_offset=29,
            source_quote="Second finding.",
        ),
    ]

    actual_b = list(reversed(actual_a))

    metrics_a = compute_metrics(actual_a, expected)
    metrics_b = compute_metrics(actual_b, expected)

    assert metrics_a == metrics_b


def test_metrics_expected_order_independence():
    """Reordering expected findings does not change metrics."""

    expected_a = [
        {
            "finding_type": "POLICY_STATEMENT",
            "source_quote": "First finding.",
            "start_offset": 0,
            "end_offset": 13,
        },
        {
            "finding_type": "RISK_STATEMENT",
            "source_quote": "Second finding.",
            "start_offset": 14,
            "end_offset": 29,
        },
    ]

    expected_b = list(reversed(expected_a))

    actual = [
        _make_document_finding(
            finding_id="f1",
            finding_type=FindingType.POLICY_STATEMENT,
            statement="First finding.",
            source_filename="test.txt",
            source_chunk_index=0,
            source_start_offset=0,
            source_end_offset=13,
            source_quote="First finding.",
        ),
        _make_document_finding(
            finding_id="f2",
            finding_type=FindingType.RISK_STATEMENT,
            statement="Second finding.",
            source_filename="test.txt",
            source_chunk_index=0,
            source_start_offset=14,
            source_end_offset=29,
            source_quote="Second finding.",
        ),
    ]

    metrics_a = compute_metrics(actual, expected_a)
    metrics_b = compute_metrics(actual, expected_b)

    assert metrics_a == metrics_b


__all__ = []
```

## File 2: `tests/integration/llm/test_llm_evaluation_regression.py`

Line count: 436 lines

```python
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
```
