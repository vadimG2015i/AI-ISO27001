"""Tests for regression classification and reconciliation (TASK 7.8.4)."""

from __future__ import annotations

from iso_assistant.verification.regression import (
    ErrorCategory,
    RegressionSummary,
    SkipKind,
    classify_error,
    parse_summary_line,
    reconcile,
)
from iso_assistant.verification.result import TestCounts


def test_collection_error_vs_setup_error() -> None:
    collection = classify_error(
        "tests/unit/test_config.py", "No module named 'httpx'", category=ErrorCategory.COLLECTION_ERROR
    )
    setup = classify_error(
        "tests/integration/browser/test_x.py::test_y",
        "Streamlit exited early",
        category=ErrorCategory.SETUP_ERROR,
    )
    summary = RegressionSummary(
        counts=TestCounts(passed=1, failed=0, skipped=0, errors=2, collected=1),
        errors=(collection, setup),
    )
    assert len(summary.collection_errors) == 1
    assert len(summary.setup_errors) == 1
    assert summary.collection_errors[0].category is ErrorCategory.COLLECTION_ERROR


def test_module_level_skip_vs_in_test_skip() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=0, failed=0, skipped=2, errors=0, collected=0),
        module_level_skips=("tests/integration/ui/test_navigation_ui.py",),
        in_test_skips=("tests/unit/test_x.py::test_y",),
    )
    assert summary.module_level_skips == ("tests/integration/ui/test_navigation_ui.py",)
    assert summary.in_test_skips == ("tests/unit/test_x.py::test_y",)
    assert SkipKind.MODULE_LEVEL.value == "MODULE_LEVEL"


def test_missing_dependency_vs_missing_artifact_cause() -> None:
    dependency = classify_error(
        "tests/unit/test_config.py", "No module named 'httpx'", category=ErrorCategory.COLLECTION_ERROR
    )
    artifact = classify_error(
        "tests/unit/test_e2e08_smoke.py",
        "No module named 'docs.reports.evidence_05_6b_e2e_stabilization'",
        category=ErrorCategory.COLLECTION_ERROR,
    )
    assert "httpx" in dependency.cause
    assert "docs.reports" in artifact.cause
    assert dependency.cause != artifact.cause


def test_counts_reconcile_for_task_7_8_3_numbers() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=1996, failed=8, skipped=22, errors=27, collected=2030),
        module_level_skips=tuple(f"module-{index}" for index in range(4)),
        in_test_skips=tuple(f"test-{index}" for index in range(18)),
        errors=tuple(
            classify_error(f"error-{index}", "cause", category=ErrorCategory.SETUP_ERROR)
            for index in range(8)
        ),
    )
    result = reconcile(summary, collected=2030)
    assert result.outcomes == 2026
    assert result.difference == 4
    assert result.expected_difference == 4
    assert result.accounted == 2030
    assert result.balanced


def test_reconciliation_detects_imbalance() -> None:
    summary = RegressionSummary(counts=TestCounts(passed=10, collected=10))
    result = reconcile(summary, collected=11)
    assert not result.balanced


def test_parse_summary_line() -> None:
    counts = parse_summary_line("8 failed, 1996 passed, 22 skipped, 1 warning, 27 errors in 582.79s")
    assert counts is not None
    assert counts.failed == 8
    assert counts.passed == 1996
    assert counts.skipped == 22
    assert counts.errors == 27


def test_parse_summary_line_returns_none_without_counts() -> None:
    assert parse_summary_line("no tests ran in 0.01s") is None