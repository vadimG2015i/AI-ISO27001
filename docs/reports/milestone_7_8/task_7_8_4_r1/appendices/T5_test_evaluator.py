"""Tests for milestone acceptance evaluation (TASK 7.8.4)."""

from __future__ import annotations

import dataclasses

from iso_assistant.verification.catalog import DEFAULT_CATALOG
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


def _verified(gate_id: str) -> GateResult:
    return GateResult(gate_id=gate_id, status=EvidenceStatus.VERIFIED, **VERIFIED)  # type: ignore[arg-type]


def _blocked(gate_id: str) -> GateResult:
    return GateResult(
        gate_id=gate_id,
        status=EvidenceStatus.BLOCKED_BY_ENVIRONMENT,
        technical_outcome=OUTCOME_NOT_EXECUTED,
        root_cause=RootCause.MISSING_EXECUTABLE,
        explanation="ruff not installed",
        exit_code=None,
        evidence_refs=(),
    )


def _unverified(gate_id: str) -> GateResult:
    return GateResult(
        gate_id=gate_id,
        status=EvidenceStatus.NOT_VERIFIED,
        technical_outcome=OUTCOME_EXECUTED,
        root_cause=RootCause.TEST_FAILURE,
        explanation="assertion failed",
        exit_code=1,
        evidence_refs=("appendices/C1.txt",),
    )


def _all_verified() -> list[GateResult]:
    return [_verified(gate.gate_id) for gate in DEFAULT_CATALOG]


def test_all_mandatory_verified() -> None:
    decision = evaluate(_all_verified())
    assert decision.overall is EvidenceStatus.VERIFIED
    assert decision.verified == DEFAULT_CATALOG.ids()


def test_mandatory_gate_blocked() -> None:
    results = _all_verified()
    results[5] = _blocked("G6")
    decision = evaluate(results)
    assert decision.overall is EvidenceStatus.BLOCKED_BY_ENVIRONMENT
    assert "G6" in decision.blocked


def test_mandatory_gate_not_verified() -> None:
    results = _all_verified()
    results[0] = _unverified("G1")
    decision = evaluate(results)
    assert decision.overall is EvidenceStatus.NOT_VERIFIED
    assert "G1" in decision.unverified


def test_optional_gate_not_applicable() -> None:
    catalog = DEFAULT_CATALOG
    optional = dataclasses.replace(catalog.get("G9"), mandatory=False)
    catalog = dataclasses.replace(catalog, gates=tuple(optional if g.gate_id == "G9" else g for g in catalog))
    results = [_verified(gate.gate_id) for gate in catalog if gate.gate_id != "G9"]
    results.append(
        GateResult(
            gate_id="G9",
            status=EvidenceStatus.NOT_APPLICABLE,
            technical_outcome=OUTCOME_NOT_EXECUTED,
            root_cause=RootCause.OUT_OF_SCOPE,
            explanation="out of scope",
            exit_code=None,
            evidence_refs=(),
        )
    )
    decision = evaluate(results, catalog)
    assert decision.overall is EvidenceStatus.VERIFIED
    assert "G9" in decision.not_applicable


def test_mixed_verified_and_optional_blocked() -> None:
    catalog = dataclasses.replace(
        DEFAULT_CATALOG,
        gates=tuple(
            dataclasses.replace(g, mandatory=False) if g.gate_id == "G9" else g
            for g in DEFAULT_CATALOG
        ),
    )
    results = [_verified(gate.gate_id) for gate in catalog if gate.gate_id != "G9"]
    results.append(_blocked("G9"))
    decision = evaluate(results, catalog)
    assert decision.overall is EvidenceStatus.VERIFIED_WITH_LIMITATIONS
    assert "G9" in decision.blocked


def test_critical_failure_cannot_be_hidden() -> None:
    results = _all_verified()
    results[0] = _unverified("G1")
    for index in range(1, len(results)):
        results[index] = _verified(results[index].gate_id)
    decision = evaluate(results)
    assert decision.overall is EvidenceStatus.NOT_VERIFIED
    assert decision.verified == tuple(f"G{index}" for index in range(2, 10))


def test_missing_mandatory_result_is_not_verified() -> None:
    results = _all_verified()[:-1]
    decision = evaluate(results)
    assert decision.overall is EvidenceStatus.NOT_VERIFIED
    assert "G9" in decision.unverified


def test_decision_is_deterministic() -> None:
    first = evaluate(_all_verified()).to_dict()
    second = evaluate(_all_verified()).to_dict()
    assert first == second


def test_mandatory_not_applicable_is_not_verified() -> None:
    results = _all_verified()
    results[0] = GateResult(
        gate_id="G1",
        status=EvidenceStatus.NOT_APPLICABLE,
        technical_outcome=OUTCOME_NOT_EXECUTED,
        root_cause=RootCause.OUT_OF_SCOPE,
        explanation="out of scope",
        exit_code=None,
        evidence_refs=(),
    )
    decision = evaluate(results)
    assert decision.overall is EvidenceStatus.NOT_VERIFIED
    assert "G1" in decision.not_applicable