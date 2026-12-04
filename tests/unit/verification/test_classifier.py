"""Tests for the central status classifier (TASK 7.8.4)."""

from __future__ import annotations

from iso_assistant.verification.capabilities import (
    CapabilityCheck,
    CapabilityReport,
    CapabilityState,
)
from iso_assistant.verification.catalog import CapabilityKind, CapabilityRequirement
from iso_assistant.verification.classifier import classify, classify_capability_only
from iso_assistant.verification.status import EvidenceStatus


def _classify(**overrides: object) -> EvidenceStatus:
    base = {
        "executed": True,
        "exit_code": 0,
        "acceptance_met": True,
        "has_evidence": True,
    }
    base.update(overrides)
    return classify(**base)  # type: ignore[arg-type]


def test_verified_path() -> None:
    assert _classify() is EvidenceStatus.VERIFIED


def test_verified_with_limitations_path() -> None:
    assert _classify(limitations=True) is EvidenceStatus.VERIFIED_WITH_LIMITATIONS


def test_implemented_not_fully_verified_path() -> None:
    assert _classify(has_evidence=False) is EvidenceStatus.IMPLEMENTED_NOT_FULLY_VERIFIED


def test_partial_path() -> None:
    assert _classify(acceptance_met=False, partial=True) is EvidenceStatus.PARTIAL


def test_blocked_by_environment_path() -> None:
    assert (
        _classify(executed=False, capability_blocked=True)
        is EvidenceStatus.BLOCKED_BY_ENVIRONMENT
    )


def test_not_verified_path_without_execution() -> None:
    assert _classify(executed=False) is EvidenceStatus.NOT_VERIFIED


def test_not_available_path() -> None:
    assert (
        _classify(executed=False, evidence_available=False) is EvidenceStatus.NOT_AVAILABLE
    )


def test_not_applicable_path() -> None:
    assert _classify(out_of_scope=True) is EvidenceStatus.NOT_APPLICABLE


def test_missing_dependency_cannot_become_verified() -> None:
    status = _classify(executed=False, capability_blocked=True, has_evidence=False)
    assert status is not EvidenceStatus.VERIFIED
    assert status is EvidenceStatus.BLOCKED_BY_ENVIRONMENT


def test_skipped_gate_cannot_become_verified() -> None:
    status = _classify(executed=False, exit_code=None)
    assert status is not EvidenceStatus.VERIFIED


def test_zero_exit_without_acceptance_evidence_cannot_be_verified() -> None:
    status = _classify(exit_code=0, acceptance_met=False, has_evidence=False)
    assert status is not EvidenceStatus.VERIFIED
    assert status is EvidenceStatus.NOT_VERIFIED


def test_partial_execution_represented() -> None:
    assert _classify(acceptance_met=False, partial=True) is EvidenceStatus.PARTIAL


def test_capability_only_is_never_verified() -> None:
    requirement = CapabilityRequirement(CapabilityKind.EXECUTABLE, "git")
    blocked = CapabilityReport(
        gate_id="G6",
        checks=(CapabilityCheck(requirement, CapabilityState.EXECUTABLE_MISSING),),
    )
    satisfied = CapabilityReport(
        gate_id="G6",
        checks=(CapabilityCheck(requirement, CapabilityState.EXECUTABLE_PRESENT),),
    )
    assert classify_capability_only(blocked) is EvidenceStatus.BLOCKED_BY_ENVIRONMENT
    assert classify_capability_only(satisfied) is EvidenceStatus.IMPLEMENTED_NOT_FULLY_VERIFIED