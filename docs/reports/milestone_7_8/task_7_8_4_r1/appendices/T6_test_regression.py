"""Tests for regression classification and reconciliation (TASK 7.8.4-R1)."""

from __future__ import annotations

import pytest

from iso_assistant.verification.regression import (
    ErrorCategory,
    RegressionSummary,
    SkipKind,
    classify_error,
    parse_summary_line,
    reconcile,
)
from iso_assistant.verification.result import TestCounts

COLLECTION_FILES = [
    "tests/unit/llm/test_ollama_adapter.py",
    "tests/unit/test_ai_provider_selection.py",
    "tests/unit/test_config.py",
    "tests/unit/test_e2e08_cleanup_helpers.py",
    "tests/unit/test_e2e08_runtime_context.py",
    "tests/unit/test_e2e08_smoke.py",
    "tests/unit/test_e2e_harness_integrity.py",
    "tests/unit/test_ollama_provider.py",
    "tests/unit/test_task_05_4_ai_integrity.py",
    "tests/unit/test_workflow_correlation.py",
    "tests/integration/test_assessment_reports_ui.py",
    "tests/integration/test_backup_restore_ui.py",
    "tests/integration/test_data_integrity_ui.py",
    "tests/integration/test_findings_review_ui.py",
    "tests/integration/test_risk_register_ui.py",
    "tests/integration/test_task_05_6a_streamlit_shell.py",
    "tests/integration/test_task_05_6b_e2e_08c2_valid_pdf.py",
    "tests/integration/test_task_05_6b_evidence_ui.py",
    "tests/integration/test_ui_rbac.py",
]

SETUP_NODES = [
    "tests/integration/browser/test_backup_restore_browser_journeys.py::test_admin_backup_restore_journey",
    "tests/integration/browser/test_backup_restore_browser_journeys.py::test_auditor_cannot_access_admin_controls",
    "tests/integration/browser/test_streamlit_browser_smoke.py::test_browser_smoke_all_modules",
    "tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_admin_full_browser_journey",
    "tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_persisted_document_browser_journey",
    "tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_document_workspace_browser_journey",
    "tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_document_workspace_read_only_browser_scenario",
    "tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_rbac_and_negative_browser_scenarios",
]

MODULE_SKIPS = [
    "tests/integration/ui/test_compliance_workspace.py",
    "tests/integration/ui/test_create_project_ui.py",
    "tests/integration/ui/test_navigation_ui.py",
    "tests/integration/ui/test_project_switch_isolation_apptest.py",
]

IN_TEST_SKIPS = [f"tests/unit/test_skip_{index}.py::test_case" for index in range(18)]


def _historical_summary() -> RegressionSummary:
    errors = tuple(
        classify_error(node, "cause", category=ErrorCategory.COLLECTION_ERROR)
        for node in COLLECTION_FILES
    ) + tuple(
        classify_error(node, "cause", category=ErrorCategory.SETUP_ERROR)
        for node in SETUP_NODES
    )
    return RegressionSummary(
        counts=TestCounts(
            passed=1996, failed=8, skipped=22, errors=27, collected=2030
        ),
        errors=errors,
        module_level_skips=tuple(MODULE_SKIPS),
        in_test_skips=tuple(IN_TEST_SKIPS),
    )


def test_historical_fixture_reconciles() -> None:
    summary = _historical_summary()
    assert len(summary.errors) == 27
    assert len(summary.collection_errors) == 19
    assert len(summary.setup_errors) == 8
    assert len(summary.module_level_skips) == 4
    assert len(summary.in_test_skips) == 18

    result = reconcile(summary, collected=2030)
    assert result.ok
    assert result.diagnostics == ()
    assert result.collection_errors == 19
    assert result.setup_errors == 8
    assert result.module_level_skips == 4
    assert result.accounted == 2030
    assert result.difference == 4
    assert result.expected_difference == 4


def test_declared_errors_without_records_are_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=1996, failed=8, skipped=22, errors=27, collected=2030),
        errors=tuple(
            classify_error(node, "cause", category=ErrorCategory.SETUP_ERROR)
            for node in SETUP_NODES
        ),
        module_level_skips=tuple(MODULE_SKIPS),
        in_test_skips=tuple(IN_TEST_SKIPS),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any(
        "error_count_mismatch" in item and "declared=27" in item and "records=8" in item
        for item in result.diagnostics
    )


def test_declared_skips_without_records_are_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=1996, failed=8, skipped=22, errors=27, collected=2030),
        errors=tuple(
            classify_error(node, "cause", category=ErrorCategory.COLLECTION_ERROR)
            for node in COLLECTION_FILES
        )
        + tuple(
            classify_error(node, "cause", category=ErrorCategory.SETUP_ERROR)
            for node in SETUP_NODES
        ),
        module_level_skips=tuple(MODULE_SKIPS),
        in_test_skips=tuple(IN_TEST_SKIPS[:14]),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any(
        "skip_count_mismatch" in item
        and "declared=22" in item
        and "module=4" in item
        and "in_test=14" in item
        for item in result.diagnostics
    )


def test_collection_errors_represented_as_setup_errors_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=1996, failed=8, skipped=22, errors=27, collected=2030),
        errors=tuple(
            classify_error(node, "cause", category=ErrorCategory.SETUP_ERROR)
            for node in COLLECTION_FILES + SETUP_NODES
        ),
        module_level_skips=tuple(MODULE_SKIPS),
        in_test_skips=tuple(IN_TEST_SKIPS),
    )
    result = reconcile(summary)
    assert not result.ok
    assert result.collection_errors == 0
    assert result.setup_errors == 27
    assert any("collected_count_mismatch" in item for item in result.diagnostics)


def test_setup_errors_represented_as_collection_errors_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=1996, failed=8, skipped=22, errors=27, collected=2030),
        errors=tuple(
            classify_error(node, "cause", category=ErrorCategory.COLLECTION_ERROR)
            for node in COLLECTION_FILES + SETUP_NODES
        ),
        module_level_skips=tuple(MODULE_SKIPS),
        in_test_skips=tuple(IN_TEST_SKIPS),
    )
    result = reconcile(summary)
    assert not result.ok
    assert result.collection_errors == 27
    assert result.setup_errors == 0
    assert any("collected_count_mismatch" in item for item in result.diagnostics)


def test_incorrect_collected_argument_rejected() -> None:
    result = reconcile(_historical_summary(), collected=2031)
    assert not result.ok
    assert any(
        "collected_argument_mismatch" in item and "argument=2031" in item
        for item in result.diagnostics
    )


def test_duplicate_error_ids_rejected() -> None:
    summary = _historical_summary()
    duplicate = summary.errors[0]
    summary = RegressionSummary(
        counts=summary.counts,
        errors=summary.errors + (duplicate,),
        module_level_skips=summary.module_level_skips,
        in_test_skips=summary.in_test_skips,
    )
    result = reconcile(summary)
    assert not result.ok
    assert any("duplicate_error_id" in item for item in result.diagnostics)


def test_duplicate_skip_ids_rejected() -> None:
    summary = _historical_summary()
    summary = RegressionSummary(
        counts=summary.counts,
        errors=summary.errors,
        module_level_skips=summary.module_level_skips,
        in_test_skips=summary.in_test_skips + (summary.in_test_skips[0],),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any("duplicate_skip_id" in item for item in result.diagnostics)


def test_missing_category_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=0, failed=0, skipped=0, errors=1, collected=0),
        errors=(classify_error("tests/unit/test_x.py", "cause", category=None),),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any("invalid_category" in item for item in result.diagnostics)


def test_contradictory_category_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=0, failed=0, skipped=0, errors=1, collected=0),
        errors=(classify_error("tests/unit/test_x.py", "cause", category="BOGUS"),),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any("invalid_category" in item for item in result.diagnostics)


def test_negative_counts_rejected() -> None:
    with pytest.raises(ValueError):
        TestCounts(passed=-1)


def test_zero_error_and_zero_skip_scenario() -> None:
    summary = RegressionSummary(counts=TestCounts(collected=0))
    result = reconcile(summary)
    assert result.ok
    assert result.diagnostics == ()


def test_zero_declared_errors_with_records_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(collected=0),
        errors=(classify_error("tests/unit/test_x.py", "cause"),),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any("unexpected_error_records" in item for item in result.diagnostics)


def test_skip_kind_values_are_distinct() -> None:
    assert SkipKind.MODULE_LEVEL.value == "MODULE_LEVEL"
    assert SkipKind.IN_TEST.value == "IN_TEST"


def test_parse_summary_line() -> None:
    counts = parse_summary_line(
        "8 failed, 1996 passed, 22 skipped, 1 warning, 27 errors in 582.79s"
    )
    assert counts is not None
    assert counts.failed == 8
    assert counts.passed == 1996
    assert counts.skipped == 22
    assert counts.errors == 27


def test_parse_summary_line_returns_none_without_counts() -> None:
    assert parse_summary_line("no tests ran in 0.01s") is None