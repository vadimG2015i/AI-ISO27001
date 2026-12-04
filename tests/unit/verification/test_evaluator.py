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
    TestCounts,
)
from iso_assistant.verification.status import EvidenceStatus, RootCause

VERIFIED = {
    "technical_outcome": OUTCOME_EXECUTED,
    "root_cause": RootCause.NONE,
    "explanation": "ok",
    "exit_code": 0,
    "evidence_refs": ("appendices/C1.txt",),
}
_TEST_GATES = frozenset({"G1", "G2", "G3", "G4", "G7", "G8", "G9"})


def _result(gate_id: str, status: EvidenceStatus) -> GateResult:
    if status is EvidenceStatus.VERIFIED:
        kwargs = dict(VERIFIED)
        if gate_id in _TEST_GATES:
            kwargs["counts"] = TestCounts(passed=1, collected=1)
        return GateResult(gate_id=gate_id, status=status, **kwargs)  # type: ignore[arg-type]
    if status is EvidenceStatus.VERIFIED_WITH_LIMITATIONS:
        kwargs = {
            "technical_outcome": OUTCOME_EXECUTED,
            "root_cause": RootCause.ACCEPTED_LIMITATION,
            "explanation": "ok with limitations",
            "exit_code": 0,
            "evidence_refs": ("appendices/C1.txt",),
            "limitations": ("browser E2E not executed",),
        }
        if gate_id in _TEST_GATES:
            kwargs["counts"] = TestCounts(passed=1, collected=1)
        return GateResult(gate_id=gate_id, status=status, **kwargs)  # type: ignore[arg-type]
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