"""Evaluation metrics for LLM document analysis regression tests.

Computes precision, recall, and F1 by comparing actual findings produced by
``LLMDocumentAnalyzer`` against expected (golden) findings from the evaluation
dataset. Matching is done on a strict four-field key:

    (finding_type, start_offset, end_offset, source_quote)

One-to-one matching is enforced using ``collections.Counter`` so duplicate
findings are counted correctly: if one expected finding matches three
identical actual findings, the result is TP=1, FP=2, FN=0.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

from iso_assistant.automation.tasks.iso27001.document_analysis import DocumentFinding


def _finding_key(actual: DocumentFinding | dict[str, object]) -> tuple[str, int, int, str]:
    """Return the strict four-field matching key for a finding.

    For ``DocumentFinding`` objects uses:
        finding_type.value, source_start_offset, source_end_offset, source_quote

    For expected-finding dicts uses:
        finding_type, start_offset, end_offset, source_quote
    """

    if isinstance(actual, DocumentFinding):
        return (
            actual.finding_type.value,
            actual.source_start_offset,
            actual.source_end_offset,
            actual.source_quote,
        )
    start = actual["start_offset"]
    end = actual["end_offset"]
    assert isinstance(start, int), "start_offset must be an integer"
    assert isinstance(end, int), "end_offset must be an integer"
    return (
        str(actual["finding_type"]),
        start,
        end,
        str(actual["source_quote"]),
    )


def compute_metrics(
    actual_findings: Iterable[DocumentFinding],
    expected_findings: Iterable[dict[str, object]],
) -> dict[str, float | int]:
    """Compute precision, recall, and F1 for actual vs expected findings.

    Args:
        actual_findings: Findings produced by ``LLMDocumentAnalyzer``.
        expected_findings: Golden findings from the evaluation dataset.

    Returns:
        Dictionary with ``precision``, ``recall``, ``f1``, ``tp``, ``fp``,
        ``fn``, ``actual_count``, ``expected_count``.
    """

    actual_keys = Counter(_finding_key(f) for f in actual_findings)
    expected_keys = Counter(_finding_key(f) for f in expected_findings)

    intersection = actual_keys & expected_keys
    true_positives = sum(intersection.values())

    actual_total = sum(actual_keys.values())
    expected_total = sum(expected_keys.values())

    false_positives = actual_total - true_positives
    false_negatives = expected_total - true_positives

    precision = (
        true_positives / actual_total if actual_total > 0 else 0.0
    )
    recall = (
        true_positives / expected_total if expected_total > 0 else 0.0
    )
    f1 = (
        2 * precision * recall / (precision + recall)
        if (precision + recall) > 0
        else 0.0
    )

    return {
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "tp": true_positives,
        "fp": false_positives,
        "fn": false_negatives,
        "actual_count": actual_total,
        "expected_count": expected_total,
    }


__all__ = ["compute_metrics"]
