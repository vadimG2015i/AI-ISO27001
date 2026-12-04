"""Tests for the gate result contract (TASK 7.8.4)."""

from __future__ import annotations

import json

import pytest

from iso_assistant.verification.capabilities import (
    CapabilityCheck,
    CapabilityReport,
    CapabilityState,
)
from iso_assistant.verification.catalog import CapabilityKind, CapabilityRequirement
from iso_assistant.verification.commands import CommandSpec
from iso_assistant.verification.regression import RegressionSummary, classify_error
from iso_assistant.verification.result import (
    OUTCOME_EXECUTED,
    OUTCOME_NOT_EXECUTED,
    GateResult,
    TestCounts,
)
from iso_assistant.verification.status import EvidenceStatus, RootCause


def _result(**overrides: object) -> GateResult:
    base = {
        "gate_id": "G1",
        "status": EvidenceStatus.VERIFIED,
        "technical_outcome": OUTCOME_EXECUTED,
        "root_cause": RootCause.NONE,
        "explanation": "all unit tests passed",
        "exit_code": 0,
        "evidence_refs": ("appendices/C1.txt",),
        "counts": TestCounts(passed=3, collected=3),
    }
    base.update(overrides)
    return GateResult(**base)  # type: ignore[arg-type]


def test_valid_result_construction() -> None:
    result = _result()
    assert result.status is EvidenceStatus.VERIFIED
    assert result.executed


def test_invalid_status_rejected() -> None:
    with pytest.raises(TypeError):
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


def test_counts_reject_bool_and_float() -> None:
    with pytest.raises(TypeError):
        TestCounts(passed=True)
    with pytest.raises(TypeError):
        TestCounts(passed=1.5)


@pytest.mark.parametrize(
    "counts",
    [
        TestCounts(passed=3, failed=1, collected=4),
        TestCounts(passed=3, errors=1, collected=4),
        TestCounts(passed=3, skipped=1, collected=4),
        TestCounts(passed=3, deselected=1, collected=4),
    ],
)
def test_verified_rejects_non_clean_counts(counts: TestCounts) -> None:
    with pytest.raises(ValueError):
        _result(counts=counts)


@pytest.mark.parametrize(
    "counts",
    [
        TestCounts(passed=3, failed=1, collected=4),
        TestCounts(passed=3, errors=1, collected=4),
    ],
)
def test_verified_with_limitations_rejects_failed_or_errors(counts: TestCounts) -> None:
    with pytest.raises(ValueError):
        _result(
            status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
            limitations=("accepted limitation",),
            counts=counts,
        )


def test_verified_with_limitations_allows_skip_with_limitation() -> None:
    result = _result(
        status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
        limitations=("skipped browser test accepted",),
        counts=TestCounts(passed=3, skipped=1, collected=4),
    )
    assert result.status is EvidenceStatus.VERIFIED_WITH_LIMITATIONS


def test_verified_test_gate_requires_counts() -> None:
    with pytest.raises(ValueError):
        _result(counts=None)


def test_counts_must_match_regression_summary() -> None:
    counts = TestCounts(passed=3, collected=3)
    summary = RegressionSummary(counts=TestCounts(passed=4, collected=4))
    with pytest.raises(ValueError):
        _result(counts=counts, regression=summary)


def _invalid_summary_with_same_counts(counts: TestCounts) -> RegressionSummary:
    return RegressionSummary(
        counts=counts,
        errors=(classify_error("tests/unit/test_x.py::test_a", "setup failed"),),
    )


def test_verified_rejects_invalid_regression_summary_with_same_counts() -> None:
    counts = TestCounts(passed=3, collected=3)
    summary = _invalid_summary_with_same_counts(counts)
    assert summary.validate()
    with pytest.raises(ValueError, match="regression summary is invalid"):
        _result(counts=counts, regression=summary)


def test_verified_with_limitations_rejects_invalid_regression_summary() -> None:
    counts = TestCounts(passed=3, collected=3)
    summary = _invalid_summary_with_same_counts(counts)
    with pytest.raises(ValueError, match="regression summary is invalid"):
        _result(
            status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
            limitations=("accepted limitation",),
            counts=counts,
            regression=summary,
        )


def test_verified_accepts_valid_regression_summary_with_same_counts() -> None:
    counts = TestCounts(passed=3, collected=3)
    summary = RegressionSummary(counts=counts)
    result = _result(counts=counts, regression=summary)
    assert result.regression is summary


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
def test_secret_in_capability_requirement_name_is_redacted() -> None:
    secret = "sk-synthetic-0101"
    requirement = CapabilityRequirement(CapabilityKind.REPOSITORY_ARTIFACT, f"docs/{secret}/file.toml")
    capability = CapabilityReport(
        gate_id="G1",
        checks=(CapabilityCheck(requirement, CapabilityState.ARTIFACT_ABSENT, "missing"),),
    )
    result = _result(capability=capability, secrets=(secret,))
    payload = result.to_dict()
    serialized = json.dumps(payload, sort_keys=True)
    assert secret not in serialized
    assert "***REDACTED***" in serialized
    assert requirement.name == f"docs/{secret}/file.toml"


def test_secret_in_capability_name_and_other_fields_is_redacted() -> None:
    secret = "sk-synthetic-0102"
    requirement = CapabilityRequirement(CapabilityKind.EXECUTABLE, secret)
    capability = CapabilityReport(
        gate_id="G1",
        checks=(CapabilityCheck(requirement, CapabilityState.EXECUTABLE_MISSING, secret),),
    )
    result = _result(
        status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
        command=CommandSpec(("python", secret), workdir=f"C:\\{secret}"),
        workdir=f"C:\\{secret}",
        explanation=secret,
        evidence_refs=(f"appendices/{secret}.txt",),
        limitations=(secret,),
        capability=capability,
        secrets=(secret,),
    )
    serialized = json.dumps(result.to_dict(), sort_keys=True)
    assert secret not in serialized


def test_multiple_secrets_including_capability_name_are_redacted() -> None:
    first = "sk-synthetic-0103"
    second = "sk-synthetic-0104"
    requirement = CapabilityRequirement(CapabilityKind.REPOSITORY_ARTIFACT, f"{first}/{second}")
    capability = CapabilityReport(
        gate_id="G1",
        checks=(CapabilityCheck(requirement, CapabilityState.ARTIFACT_ABSENT, ""),),
    )
    result = _result(capability=capability, secrets=(first, second))
    serialized = json.dumps(result.to_dict(), sort_keys=True)
    assert first not in serialized
    assert second not in serialized


def test_no_secrets_leaves_capability_name_unchanged() -> None:
    requirement = CapabilityRequirement(CapabilityKind.REPOSITORY_ARTIFACT, "docs/file.toml")
    capability = CapabilityReport(
        gate_id="G1",
        checks=(CapabilityCheck(requirement, CapabilityState.ARTIFACT_ABSENT, ""),),
    )
    result = _result(capability=capability, secrets=())
    payload = result.to_dict()
    assert payload["capability"]["checks"][0]["name"] == "docs/file.toml"


def test_empty_secret_list_with_capability_name() -> None:
    requirement = CapabilityRequirement(CapabilityKind.REPOSITORY_ARTIFACT, "docs/file.toml")
    capability = CapabilityReport(
        gate_id="G1",
        checks=(CapabilityCheck(requirement, CapabilityState.ARTIFACT_ABSENT, ""),),
    )
    result = _result(capability=capability)
    first = result.to_dict()
    second = result.to_dict()
    assert first == second
    assert first["capability"]["checks"][0]["name"] == "docs/file.toml"


def test_repeated_serialization_does_not_mutate_capability() -> None:
    secret = "sk-synthetic-0105"
    requirement = CapabilityRequirement(CapabilityKind.REPOSITORY_ARTIFACT, f"docs/{secret}")
    capability = CapabilityReport(
        gate_id="G1",
        checks=(CapabilityCheck(requirement, CapabilityState.ARTIFACT_ABSENT, secret),),
    )
    result = _result(capability=capability, secrets=(secret,))
    first = result.to_dict()
    second = result.to_dict()
    assert first == second
    assert capability.checks[0].requirement.name == f"docs/{secret}"
    assert capability.checks[0].detail == secret
