# TASK 7.8.4-R2 - Test Appendix 01

Full text of every created or modified test file.

## T1 - `tests/unit/verification/test_regression.py`

- Repository-relative path: `tests/unit/verification/test_regression.py`
- Status: modified
- Git state: untracked
- Size: 14732 bytes
- SHA-256: `8B088F4440D4B0A3983EAFA76B056582B674E1E8146688FA186C170DA3694213`
- Purpose: Normalization, duplicate and invalid-category tests

```python
"""Tests for regression classification and reconciliation (TASK 7.8.4-R1)."""

from __future__ import annotations

import pytest

from iso_assistant.verification.regression import (
    ErrorCategory,
    RegressionSummary,
    SkipKind,
    classify_error,
    normalize_error_category,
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


def test_string_collection_category_classifies_like_enum() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=0, failed=0, skipped=0, errors=1, collected=0),
        errors=(classify_error("tests/unit/test_x.py", "cause", category="COLLECTION_ERROR"),),
    )
    assert len(summary.collection_errors) == 1
    assert len(summary.setup_errors) == 0
    assert summary.uncategorized_errors == ()
    result = reconcile(summary)
    assert result.ok
    assert result.collection_errors == 1


def test_string_setup_category_classifies_like_enum() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=1, failed=0, skipped=0, errors=1, collected=2),
        errors=(classify_error("tests/unit/test_x.py::test_a", "cause", category="SETUP_ERROR"),),
    )
    assert len(summary.setup_errors) == 1
    assert len(summary.collection_errors) == 0
    result = reconcile(summary)
    assert result.ok
    assert result.setup_errors == 1


def test_normalize_error_category_accepts_enum_and_exact_strings() -> None:
    assert normalize_error_category(ErrorCategory.COLLECTION_ERROR) is ErrorCategory.COLLECTION_ERROR
    assert normalize_error_category("COLLECTION_ERROR") is ErrorCategory.COLLECTION_ERROR
    assert normalize_error_category("SETUP_ERROR") is ErrorCategory.SETUP_ERROR


def test_normalize_error_category_rejects_unknown_and_unsupported() -> None:
    assert normalize_error_category(None) is None
    assert normalize_error_category("BOGUS") is None
    assert normalize_error_category(123) is None
    assert normalize_error_category(["COLLECTION_ERROR"]) is None


def test_two_distinct_records_with_same_node_id_are_duplicates() -> None:
    first = classify_error("tests/unit/test_x.py", "first", category=ErrorCategory.COLLECTION_ERROR)
    second = classify_error("tests/unit/test_x.py", "second", category=ErrorCategory.SETUP_ERROR)
    summary = RegressionSummary(
        counts=TestCounts(passed=0, failed=0, skipped=0, errors=2, collected=1),
        errors=(first, second),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any("duplicate_error_id" in item for item in result.diagnostics)


def test_same_skip_id_across_module_and_in_test_is_duplicate() -> None:
    shared = "tests/integration/ui/test_shared.py"
    summary = RegressionSummary(
        counts=TestCounts(passed=0, failed=0, skipped=2, errors=0, collected=0),
        module_level_skips=(shared,),
        in_test_skips=(shared,),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any("duplicate_skip_id" in item for item in result.diagnostics)


def test_unknown_category_is_reported_and_not_reclassified() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=0, failed=0, skipped=0, errors=1, collected=0),
        errors=(classify_error("tests/unit/test_x.py", "cause", category="BOGUS"),),
    )
    assert summary.collection_errors == ()
    assert summary.setup_errors == ()
    assert len(summary.uncategorized_errors) == 1
    result = reconcile(summary)
    assert not result.ok
    assert any("invalid_category" in item for item in result.diagnostics)
    assert any("category_count_mismatch" in item for item in result.diagnostics)


def test_missing_category_is_reported_and_not_reclassified() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=0, failed=0, skipped=0, errors=1, collected=0),
        errors=(classify_error("tests/unit/test_x.py", "cause", category=None),),
    )
    assert summary.uncategorized_errors != ()
    result = reconcile(summary)
    assert not result.ok
    assert any("invalid_category" in item for item in result.diagnostics)


def test_unsupported_category_type_is_reported() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=0, failed=0, skipped=0, errors=1, collected=0),
        errors=(classify_error("tests/unit/test_x.py", "cause", category=123),),  # type: ignore[arg-type]
    )
    result = reconcile(summary)
    assert not result.ok
    assert any("invalid_category" in item for item in result.diagnostics)


def test_historical_fixture_still_reconciles_with_string_categories() -> None:
    errors = tuple(
        classify_error(node, "cause", category="COLLECTION_ERROR") for node in COLLECTION_FILES
    ) + tuple(
        classify_error(node, "cause", category="SETUP_ERROR") for node in SETUP_NODES
    )
    summary = RegressionSummary(
        counts=TestCounts(passed=1996, failed=8, skipped=22, errors=27, collected=2030),
        errors=errors,
        module_level_skips=tuple(MODULE_SKIPS),
        in_test_skips=tuple(IN_TEST_SKIPS),
    )
    result = reconcile(summary, collected=2030)
    assert result.ok
    assert result.collection_errors == 19
    assert result.setup_errors == 8
    assert result.accounted == 2030
```python

## T2 - `tests/unit/verification/test_result.py`

- Repository-relative path: `tests/unit/verification/test_result.py`
- Status: modified
- Git state: untracked
- Size: 8076 bytes
- SHA-256: `AF8A6031E30EB8B361C8510D77EECF31B1472EF542886DACF7DAF555C628F29E`
- Purpose: Whole-payload and workdir redaction tests

```python
"""Tests for the gate result contract (TASK 7.8.4)."""

from __future__ import annotations

import json

import pytest

from iso_assistant.verification.capabilities import CapabilityCheck, CapabilityReport, CapabilityState
from iso_assistant.verification.catalog import CapabilityKind, CapabilityRequirement
from iso_assistant.verification.commands import CommandSpec
from iso_assistant.verification.result import (
    OUTCOME_EXECUTED,
    OUTCOME_NOT_EXECUTED,
    GateResult,
    TestCounts,
)
from iso_assistant.verification.status import EvidenceStatus, RootCause


def _result(**overrides: object) -> GateResult:
    base = dict(
        gate_id="G1",
        status=EvidenceStatus.VERIFIED,
        technical_outcome=OUTCOME_EXECUTED,
        root_cause=RootCause.NONE,
        explanation="all unit tests passed",
        exit_code=0,
        evidence_refs=("appendices/C1.txt",),
    )
    base.update(overrides)
    return GateResult(**base)  # type: ignore[arg-type]


def test_valid_result_construction() -> None:
    result = _result()
    assert result.status is EvidenceStatus.VERIFIED
    assert result.executed


def test_invalid_status_rejected() -> None:
    with pytest.raises(ValueError):
        _result(status="PASS")


def test_missing_evidence_does_not_become_verified() -> None:
    with pytest.raises(ValueError):
        _result(evidence_refs=())


def test_zero_exit_without_evidence_does_not_become_verified() -> None:
    with pytest.raises(ValueError):
        _result(evidence_refs=(), technical_outcome=OUTCOME_NOT_EXECUTED)


def test_nonzero_exit_cannot_be_verified() -> None:
    with pytest.raises(ValueError):
        _result(exit_code=1)


def test_blocked_requires_root_cause() -> None:
    with pytest.raises(ValueError):
        _result(
            status=EvidenceStatus.BLOCKED_BY_ENVIRONMENT,
            technical_outcome=OUTCOME_NOT_EXECUTED,
            root_cause=RootCause.NONE,
            exit_code=None,
            evidence_refs=(),
        )


def test_serialization_is_deterministic() -> None:
    first = _result(counts=TestCounts(passed=3, collected=3)).to_dict()
    second = _result(counts=TestCounts(passed=3, collected=3)).to_dict()
    assert first == second
    assert list(first) == list(second)


def test_sensitive_values_are_redacted() -> None:
    result = _result(
        command=CommandSpec(("python", "-m", "pytest", "--token", "sk-secret")),
        explanation="failed with sk-secret",
        secrets=("sk-secret",),
    )
    payload = result.to_dict()
    assert "sk-secret" not in payload["command"]
    assert "sk-secret" not in payload["explanation"]
    assert "***REDACTED***" in payload["command"]


def test_verified_with_limitations_requires_execution() -> None:
    with pytest.raises(ValueError):
        _result(
            status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
            technical_outcome=OUTCOME_NOT_EXECUTED,
            exit_code=None,
            limitations=("partial coverage",),
        )


def test_verified_with_limitations_requires_zero_exit() -> None:
    with pytest.raises(ValueError):
        _result(
            status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
            exit_code=1,
            limitations=("partial coverage",),
        )


def test_verified_with_limitations_requires_concrete_limitation() -> None:
    with pytest.raises(ValueError):
        _result(status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS, limitations=())


def test_verified_with_limitations_valid() -> None:
    result = _result(
        status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
        limitations=("browser E2E not executed",),
    )
    assert result.status is EvidenceStatus.VERIFIED_WITH_LIMITATIONS


def test_not_applicable_cannot_be_executed() -> None:
    with pytest.raises(ValueError):
        _result(
            status=EvidenceStatus.NOT_APPLICABLE,
            root_cause=RootCause.OUT_OF_SCOPE,
            evidence_refs=(),
        )


def test_not_applicable_requires_out_of_scope_root_cause() -> None:
    with pytest.raises(ValueError):
        _result(
            status=EvidenceStatus.NOT_APPLICABLE,
            technical_outcome=OUTCOME_NOT_EXECUTED,
            root_cause=RootCause.NONE,
            exit_code=None,
            evidence_refs=(),
        )


def test_serialized_sensitive_fields_are_redacted() -> None:
    result = _result(
        status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
        limitations=("token sk-secret leaked",),
        evidence_refs=("appendices/sk-secret.txt",),
        workdir="C:\\users\\sk-secret",
        secrets=("sk-secret",),
    )
    payload = result.to_dict()
    assert "sk-secret" not in payload["workdir"]
    assert all("sk-secret" not in ref for ref in payload["evidence_refs"])
    assert all("sk-secret" not in item for item in payload["limitations"])

def test_counts_reject_negative_values() -> None:
    with pytest.raises(ValueError):
        TestCounts(passed=-1)


def _capability(detail: str) -> CapabilityReport:
    requirement = CapabilityRequirement(CapabilityKind.EXECUTABLE, "synthetic-tool")
    return CapabilityReport(
        gate_id="G1",
        checks=(CapabilityCheck(requirement, CapabilityState.EXECUTABLE_MISSING, detail),),
    )


def test_secret_in_every_field_is_absent_from_whole_payload() -> None:
    secret = "sk-synthetic-0001"
    result = _result(
        status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
        command=CommandSpec(("python", "-m", "pytest", secret), workdir=f"C:\\tmp\\{secret}"),
        workdir=f"C:\\tmp\\{secret}",
        explanation=f"failed with {secret}",
        evidence_refs=(f"appendices/{secret}.txt",),
        limitations=(f"token {secret} leaked",),
        capability=_capability(f"missing {secret}"),
        secrets=(secret,),
    )
    payload = result.to_dict()
    serialized = json.dumps(payload, sort_keys=True)
    assert secret not in serialized
    assert "***REDACTED***" in serialized


def test_secret_only_in_workdir_is_redacted_in_command_and_workdir() -> None:
    secret = "sk-synthetic-0002"
    result = _result(
        command=CommandSpec(("python", "-m", "pytest"), workdir=f"C:\\tmp\\{secret}"),
        workdir=f"C:\\tmp\\{secret}",
        secrets=(secret,),
    )
    payload = result.to_dict()
    assert secret not in payload["command"]
    assert secret not in payload["workdir"]
    assert "***REDACTED***" in payload["command"]
    assert "***REDACTED***" in payload["workdir"]


def test_command_spec_redact_covers_workdir_without_mutating_original() -> None:
    secret = "sk-synthetic-0003"
    original = CommandSpec(("python", secret), workdir=f"C:\\tmp\\{secret}")
    redacted = original.redact((secret,))
    assert original.argv == ("python", secret)
    assert original.workdir == f"C:\\tmp\\{secret}"
    assert secret not in redacted.render()
    assert "***REDACTED***" in redacted.render()


def test_multiple_secrets_are_all_redacted() -> None:
    first = "sk-synthetic-0004"
    second = "sk-synthetic-0005"
    result = _result(
        command=CommandSpec(("python", first, second), workdir=f"C:\\{first}\\{second}"),
        explanation=f"{first} and {second}",
        secrets=(first, second),
    )
    serialized = json.dumps(result.to_dict(), sort_keys=True)
    assert first not in serialized
    assert second not in serialized


def test_empty_secret_list_leaves_payload_unchanged() -> None:
    result = _result(
        command=CommandSpec(("python", "-m", "pytest"), workdir="C:\\tmp"),
        explanation="plain text",
        secrets=(),
    )
    payload = result.to_dict()
    assert payload["command"] == "python -m pytest (workdir=C:\\tmp)"
    assert payload["explanation"] == "plain text"


def test_strings_without_secrets_are_not_redacted() -> None:
    result = _result(
        command=CommandSpec(("python", "-m", "pytest")),
        explanation="all good",
        secrets=("sk-synthetic-0006",),
    )
    payload = result.to_dict()
    assert payload["command"] == "python -m pytest"
    assert payload["explanation"] == "all good"
```python

## T3 - `tests/unit/verification/test_capabilities.py`

- Repository-relative path: `tests/unit/verification/test_capabilities.py`
- Status: modified
- Git state: untracked
- Size: 8610 bytes
- SHA-256: `3CB08F789B3BFD207B119A5FC4005B1011758A9F819DED801EE793BFE87D2D2C`
- Purpose: Declaration states, path containment, symlink and access-error tests

```python
"""Tests for read-only capability detection (TASK 7.8.4-R2)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from iso_assistant.verification.capabilities import (
    CapabilityState,
    check_capability,
    detect_all,
)
from iso_assistant.verification.catalog import (
    CapabilityKind,
    CapabilityRequirement,
    DEFAULT_CATALOG,
)

ROOT = Path(__file__).resolve().parents[3]


def _package(name: str, declared_in: str | None = None) -> CapabilityRequirement:
    return CapabilityRequirement(CapabilityKind.PYTHON_PACKAGE, name, declared_in=declared_in)


def _artifact(name: str) -> CapabilityRequirement:
    return CapabilityRequirement(CapabilityKind.REPOSITORY_ARTIFACT, name)


def test_installed_dependency() -> None:
    check = check_capability(_package("pytest"))
    assert check.state is CapabilityState.INSTALLED
    assert check.satisfied


def test_missing_declared_dependency_is_verified_against_declaration_source() -> None:
    check = check_capability(
        _package("httpx", declared_in="pyproject.toml"), project_root=ROOT
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED
    assert check.declaration_verified is True
    assert check.blocking


def test_declaration_is_not_proof_without_project_root() -> None:
    check = check_capability(_package("httpx", declared_in="pyproject.toml"))
    assert check.state is CapabilityState.UNKNOWN
    assert check.declaration_verified is None


def test_declaration_source_without_mention_is_package_not_declared() -> None:
    check = check_capability(
        _package("definitely-not-declared", declared_in="pyproject.toml"),
        project_root=ROOT,
    )
    assert check.state is CapabilityState.PACKAGE_NOT_DECLARED
    assert check.declaration_verified is False


def test_declared_package_absent_from_environment(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        "[project]\nname = 'demo'\ndependencies = ['synthetic-declared-only']\n",
        encoding="utf-8",
    )
    check = check_capability(
        _package("synthetic-declared-only", declared_in="pyproject.toml"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED
    assert check.declaration_verified is True


def test_package_absent_from_checked_declaration(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        "[project]\nname = 'demo'\ndependencies = ['other-package']\n",
        encoding="utf-8",
    )
    check = check_capability(
        _package("synthetic-absent", declared_in="pyproject.toml"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.PACKAGE_NOT_DECLARED
    assert check.declaration_verified is False


def test_declaration_file_missing_is_unknown(tmp_path: Path) -> None:
    check = check_capability(
        _package("synthetic", declared_in="pyproject.toml"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.UNKNOWN
    assert check.declaration_verified is None
    assert "missing" in check.detail


def test_declaration_file_unreadable_is_unknown(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "pyproject.toml").write_text("[project]\ndependencies = []\n", encoding="utf-8")

    def _raise(*args: object, **kwargs: object) -> str:
        raise OSError("denied")

    monkeypatch.setattr(Path, "read_text", _raise)
    check = check_capability(
        _package("synthetic", declared_in="pyproject.toml"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.UNKNOWN
    assert check.declaration_verified is None
    assert "unreadable" in check.detail


def test_declaration_substring_fallback_is_not_exact(tmp_path: Path) -> None:
    (tmp_path / "requirements-dev.txt").write_text(
        "synthetic-package-extra==1.0\n", encoding="utf-8"
    )
    check = check_capability(
        _package("synthetic-package", declared_in="requirements-dev.txt"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.PACKAGE_NOT_DECLARED
    assert check.declaration_verified is False


def test_missing_executable() -> None:
    requirement = CapabilityRequirement(CapabilityKind.EXECUTABLE, "definitely-not-real-exe")
    check = check_capability(requirement)
    assert check.state is CapabilityState.EXECUTABLE_MISSING


def test_missing_repository_artifact_with_root() -> None:
    check = check_capability(
        _artifact("docs/reports/does-not-exist-7-8-4-r2"), project_root=ROOT
    )
    assert check.state is CapabilityState.ARTIFACT_ABSENT


def test_repository_artifact_without_root_is_unknown() -> None:
    check = check_capability(_artifact("docs/reports/anything"))
    assert check.state is CapabilityState.UNKNOWN
    assert "project root" in check.detail


def test_absolute_path_inside_root(tmp_path: Path) -> None:
    (tmp_path / "inside.txt").write_text("x", encoding="utf-8")
    check = check_capability(_artifact(str(tmp_path / "inside.txt")), project_root=tmp_path)
    assert check.state is CapabilityState.ARTIFACT_PRESENT


def test_absolute_path_outside_root_is_rejected(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside-7-8-4-r2.txt"
    check = check_capability(_artifact(str(outside)), project_root=tmp_path)
    assert check.state is CapabilityState.UNKNOWN
    assert "escapes project root" in check.detail


def test_relative_path_inside_root(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "file.txt").write_text("x", encoding="utf-8")
    check = check_capability(_artifact("docs/file.txt"), project_root=tmp_path)
    assert check.state is CapabilityState.ARTIFACT_PRESENT


def test_parent_traversal_outside_root_is_rejected(tmp_path: Path) -> None:
    check = check_capability(_artifact("../outside.txt"), project_root=tmp_path)
    assert check.state is CapabilityState.UNKNOWN
    assert "escapes project root" in check.detail


def test_multi_level_parent_traversal_is_rejected(tmp_path: Path) -> None:
    check = check_capability(_artifact("../../outside.txt"), project_root=tmp_path)
    assert check.state is CapabilityState.UNKNOWN
    assert "escapes project root" in check.detail


def test_symlink_escape_is_rejected_when_supported(tmp_path: Path) -> None:
    outside_dir = tmp_path.parent / "outside-dir-7-8-4-r2"
    outside_dir.mkdir(exist_ok=True)
    (outside_dir / "secret.txt").write_text("x", encoding="utf-8")
    root = tmp_path / "root"
    root.mkdir()
    link = root / "link"
    try:
        link.symlink_to(outside_dir, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are not supported on this platform")
    check = check_capability(_artifact("link/secret.txt"), project_root=root)
    assert check.state is CapabilityState.UNKNOWN
    assert "escapes project root" in check.detail


def test_filesystem_access_error_is_unknown(tmp_path: Path) -> None:
    def _denied(value: str) -> bool:
        raise OSError("denied")

    check = check_capability(_artifact("anything.txt"), project_root=tmp_path, exists=_denied)
    assert check.state is CapabilityState.UNKNOWN
    assert "could not be inspected" in check.detail


def test_unknown_capability_kind() -> None:
    requirement = CapabilityRequirement("UNKNOWN_KIND", "mystery")  # type: ignore[arg-type]
    check = check_capability(requirement)
    assert check.state is CapabilityState.UNKNOWN


def test_detection_does_not_modify_environment() -> None:
    env_before = dict(os.environ)
    path_before = list(sys.path)
    detect_all(DEFAULT_CATALOG, project_root=ROOT)
    assert dict(os.environ) == env_before
    assert list(sys.path) == path_before


def test_same_root_is_stable_across_working_directories(tmp_path, monkeypatch) -> None:
    first = check_capability(_artifact("docs/reports/anything"), project_root=ROOT)
    monkeypatch.chdir(tmp_path)
    second = check_capability(_artifact("docs/reports/anything"), project_root=ROOT)
    assert first.state is second.state is CapabilityState.ARTIFACT_ABSENT


def test_declaration_is_not_installation() -> None:
    declared = check_capability(_package("httpx", declared_in="pyproject.toml"))
    installed = check_capability(_package("httpx"))
    assert declared.state is not CapabilityState.INSTALLED
    assert installed.state is CapabilityState.PACKAGE_NOT_DECLARED
```python

## T4 - `tests/unit/verification/test_evaluator.py`

- Repository-relative path: `tests/unit/verification/test_evaluator.py`
- Status: modified
- Git state: untracked
- Size: 9108 bytes
- SHA-256: `EBC0B95C50C850B55FFCC67766B25D6D5DF4F47E61C179B523A2C93B63244520`
- Purpose: Optional status matrix, missing optional, negative input, deterministic order

```python
"""Tests for milestone acceptance evaluation (TASK 7.8.4-R2)."""

from __future__ import annotations

import dataclasses

import pytest

from iso_assistant.verification.catalog import DEFAULT_CATALOG, GateCatalog
from iso_assistant.verification.evaluator import evaluate
from iso_assistant.verification.result import (
    OUTCOME_EXECUTED,
    OUTCOME_NOT_EXECUTED,
    GateResult,
)
from iso_assistant.verification.status import EvidenceStatus, RootCause

VERIFIED = dict(
    technical_outcome=OUTCOME_EXECUTED,
    root_cause=RootCause.NONE,
    explanation="ok",
    exit_code=0,
    evidence_refs=("appendices/C1.txt",),
)


def _result(gate_id: str, status: EvidenceStatus) -> GateResult:
    if status is EvidenceStatus.VERIFIED:
        return GateResult(gate_id=gate_id, status=status, **VERIFIED)  # type: ignore[arg-type]
    if status is EvidenceStatus.VERIFIED_WITH_LIMITATIONS:
        return GateResult(
            gate_id=gate_id,
            status=status,
            technical_outcome=OUTCOME_EXECUTED,
            root_cause=RootCause.ACCEPTED_LIMITATION,
            explanation="ok with limitations",
            exit_code=0,
            evidence_refs=("appendices/C1.txt",),
            limitations=("browser E2E not executed",),
        )
    if status is EvidenceStatus.BLOCKED_BY_ENVIRONMENT:
        return GateResult(
            gate_id=gate_id,
            status=status,
            technical_outcome=OUTCOME_NOT_EXECUTED,
            root_cause=RootCause.MISSING_EXECUTABLE,
            explanation="tool missing",
            exit_code=None,
            evidence_refs=(),
        )
    if status is EvidenceStatus.NOT_VERIFIED:
        return GateResult(
            gate_id=gate_id,
            status=status,
            technical_outcome=OUTCOME_EXECUTED,
            root_cause=RootCause.TEST_FAILURE,
            explanation="assertion failed",
            exit_code=1,
            evidence_refs=("appendices/C1.txt",),
        )
    if status is EvidenceStatus.PARTIAL:
        return GateResult(
            gate_id=gate_id,
            status=status,
            technical_outcome=OUTCOME_EXECUTED,
            root_cause=RootCause.PARTIAL_GATE_COVERAGE,
            explanation="partial coverage",
            exit_code=1,
            evidence_refs=("appendices/C1.txt",),
        )
    if status is EvidenceStatus.NOT_AVAILABLE:
        return GateResult(
            gate_id=gate_id,
            status=status,
            technical_outcome=OUTCOME_NOT_EXECUTED,
            root_cause=RootCause.NO_EXECUTION_EVIDENCE,
            explanation="no evidence available",
            exit_code=None,
            evidence_refs=(),
        )
    if status is EvidenceStatus.IMPLEMENTED_NOT_FULLY_VERIFIED:
        return GateResult(
            gate_id=gate_id,
            status=status,
            technical_outcome=OUTCOME_EXECUTED,
            root_cause=RootCause.NO_EXECUTION_EVIDENCE,
            explanation="executed without recorded evidence",
            exit_code=0,
            evidence_refs=(),
        )
    if status is EvidenceStatus.NOT_APPLICABLE:
        return GateResult(
            gate_id=gate_id,
            status=status,
            technical_outcome=OUTCOME_NOT_EXECUTED,
            root_cause=RootCause.OUT_OF_SCOPE,
            explanation="out of scope",
            exit_code=None,
            evidence_refs=(),
        )
    raise AssertionError(f"unhandled status {status}")


def _all_verified() -> list[GateResult]:
    return [_result(gate.gate_id, EvidenceStatus.VERIFIED) for gate in DEFAULT_CATALOG]


def _replace(results: list[GateResult], gate_id: str, status: EvidenceStatus) -> list[GateResult]:
    return [
        _result(gate_id, status) if result.gate_id == gate_id else result for result in results
    ]


def _optional_catalog(gate_id: str = "G9") -> GateCatalog:
    return dataclasses.replace(
        DEFAULT_CATALOG,
        gates=tuple(
            dataclasses.replace(gate, mandatory=False) if gate.gate_id == gate_id else gate
            for gate in DEFAULT_CATALOG
        ),
    )


def test_all_mandatory_verified() -> None:
    decision = evaluate(_all_verified())
    assert decision.overall is EvidenceStatus.VERIFIED
    assert decision.verified == DEFAULT_CATALOG.ids()


def test_mandatory_gate_blocked() -> None:
    decision = evaluate(_replace(_all_verified(), "G6", EvidenceStatus.BLOCKED_BY_ENVIRONMENT))
    assert decision.overall is EvidenceStatus.BLOCKED_BY_ENVIRONMENT
    assert "G6" in decision.blocked


def test_mandatory_gate_not_verified() -> None:
    decision = evaluate(_replace(_all_verified(), "G1", EvidenceStatus.NOT_VERIFIED))
    assert decision.overall is EvidenceStatus.NOT_VERIFIED
    assert "G1" in decision.unverified


def test_mandatory_not_applicable_is_not_verified() -> None:
    decision = evaluate(_replace(_all_verified(), "G1", EvidenceStatus.NOT_APPLICABLE))
    assert decision.overall is EvidenceStatus.NOT_VERIFIED
    assert "G1" in decision.not_applicable


def test_optional_gate_explicit_not_applicable() -> None:
    catalog = _optional_catalog()
    results = [
        _result(gate.gate_id, EvidenceStatus.VERIFIED)
        for gate in catalog
        if gate.gate_id != "G9"
    ]
    results.append(_result("G9", EvidenceStatus.NOT_APPLICABLE))
    decision = evaluate(results, catalog)
    assert decision.overall is EvidenceStatus.VERIFIED
    assert "G9" in decision.not_applicable
    assert decision.missing_optional == ()


def test_optional_gate_missing_is_not_not_applicable() -> None:
    catalog = _optional_catalog()
    results = [
        _result(gate.gate_id, EvidenceStatus.VERIFIED)
        for gate in catalog
        if gate.gate_id != "G9"
    ]
    decision = evaluate(results, catalog)
    assert decision.overall is EvidenceStatus.VERIFIED_WITH_LIMITATIONS
    assert decision.missing_optional == ("G9",)
    assert decision.not_applicable == ()
    assert any("G9" in reason and "no result" in reason for reason in decision.reasons)


def test_mandatory_missing_result_is_not_verified() -> None:
    decision = evaluate(_all_verified()[:-1])
    assert decision.overall is EvidenceStatus.NOT_VERIFIED
    assert "G9" in decision.unverified


def test_optional_gate_blocked_is_limitations() -> None:
    catalog = _optional_catalog()
    results = [
        _result(gate.gate_id, EvidenceStatus.VERIFIED)
        for gate in catalog
        if gate.gate_id != "G9"
    ]
    results.append(_result("G9", EvidenceStatus.BLOCKED_BY_ENVIRONMENT))
    decision = evaluate(results, catalog)
    assert decision.overall is EvidenceStatus.VERIFIED_WITH_LIMITATIONS
    assert "G9" in decision.blocked


@pytest.mark.parametrize(
    "status",
    [
        EvidenceStatus.VERIFIED,
        EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
        EvidenceStatus.BLOCKED_BY_ENVIRONMENT,
        EvidenceStatus.NOT_VERIFIED,
        EvidenceStatus.PARTIAL,
        EvidenceStatus.NOT_AVAILABLE,
        EvidenceStatus.IMPLEMENTED_NOT_FULLY_VERIFIED,
        EvidenceStatus.NOT_APPLICABLE,
    ],
)
def test_optional_gate_status_policy(status: EvidenceStatus) -> None:
    catalog = _optional_catalog()
    results = [
        _result(gate.gate_id, EvidenceStatus.VERIFIED)
        for gate in catalog
        if gate.gate_id != "G9"
    ]
    results.append(_result("G9", status))
    decision = evaluate(results, catalog)
    payload = decision.to_dict()
    assert "G9" in payload["verified"] + payload["verified_with_limitations"] + payload[
        "blocked"
    ] + payload["unverified"] + payload["partial"] + payload["not_applicable"]
    assert any("G9" in reason for reason in decision.reasons)
    if status is EvidenceStatus.VERIFIED:
        assert decision.overall is EvidenceStatus.VERIFIED
    elif status is EvidenceStatus.NOT_APPLICABLE:
        assert decision.overall is EvidenceStatus.VERIFIED
        assert "G9" in decision.not_applicable
    else:
        assert decision.overall is EvidenceStatus.VERIFIED_WITH_LIMITATIONS


def test_unknown_gate_id_rejected() -> None:
    results = _all_verified()
    results.append(_result("G10", EvidenceStatus.VERIFIED))
    with pytest.raises(ValueError, match="Unknown gate id"):
        evaluate(results)


def test_duplicate_gate_id_rejected() -> None:
    results = _all_verified()
    results.append(_result("G1", EvidenceStatus.VERIFIED))
    with pytest.raises(ValueError, match="Duplicate gate result"):
        evaluate(results)


def test_critical_failure_cannot_be_hidden() -> None:
    decision = evaluate(_replace(_all_verified(), "G1", EvidenceStatus.NOT_VERIFIED))
    assert decision.overall is EvidenceStatus.NOT_VERIFIED
    assert decision.verified == tuple(f"G{index}" for index in range(2, 10))


def test_decision_is_deterministic() -> None:
    first = evaluate(_all_verified()).to_dict()
    second = evaluate(_all_verified()).to_dict()
    assert first == second
    assert list(first) == list(second)


def test_gate_order_is_catalog_order() -> None:
    decision = evaluate(_all_verified())
    assert decision.verified == DEFAULT_CATALOG.ids()
```python
