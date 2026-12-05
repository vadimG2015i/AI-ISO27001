"""Deterministic milestone acceptance evaluation.

The evaluator reports an overall status without hiding individual gate
statuses. It never invents a numeric score and never treats an unexecuted
mandatory gate as passed.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from iso_assistant.verification.catalog import DEFAULT_CATALOG, GateCatalog
from iso_assistant.verification.result import GateResult
from iso_assistant.verification.status import (
    EvidenceStatus,
    NON_SATISFYING_STATUSES,
    SATISFYING_STATUSES,
)


@dataclass(frozen=True)
class AcceptanceDecision:
    """Overall decision plus the per-status gate breakdown."""

    overall: EvidenceStatus
    verified: tuple[str, ...]
    verified_with_limitations: tuple[str, ...]
    blocked: tuple[str, ...]
    unverified: tuple[str, ...]
    partial: tuple[str, ...]
    not_applicable: tuple[str, ...]
    reasons: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "overall": self.overall.value,
            "verified": list(self.verified),
            "verified_with_limitations": list(self.verified_with_limitations),
            "blocked": list(self.blocked),
            "unverified": list(self.unverified),
            "partial": list(self.partial),
            "not_applicable": list(self.not_applicable),
            "reasons": list(self.reasons),
        }


def evaluate(
    results: Iterable[GateResult],
    catalog: GateCatalog = DEFAULT_CATALOG,
) -> AcceptanceDecision:
    """Evaluate a set of gate results against the catalog."""

    by_id: dict[str, GateResult] = {}
    for result in results:
        if result.gate_id in by_id:
            raise ValueError(f"Duplicate gate result: {result.gate_id}")
        if result.gate_id not in set(catalog.ids()):
            raise ValueError(f"Unknown gate id: {result.gate_id}")
        by_id[result.gate_id] = result

    verified: list[str] = []
    verified_with_limitations: list[str] = []
    blocked: list[str] = []
    unverified: list[str] = []
    partial: list[str] = []
    not_applicable: list[str] = []
    reasons: list[str] = []

    for gate in catalog:
        result = by_id.get(gate.gate_id)
        if result is None:
            if gate.mandatory:
                unverified.append(gate.gate_id)
                reasons.append(f"{gate.gate_id}: no execution evidence (mandatory)")
            else:
                not_applicable.append(gate.gate_id)
                reasons.append(f"{gate.gate_id}: no result (optional)")
            continue

        status = result.status
        if status is EvidenceStatus.VERIFIED:
            verified.append(gate.gate_id)
        elif status is EvidenceStatus.VERIFIED_WITH_LIMITATIONS:
            verified_with_limitations.append(gate.gate_id)
            reasons.append(f"{gate.gate_id}: verified with limitations")
        elif status is EvidenceStatus.BLOCKED_BY_ENVIRONMENT:
            blocked.append(gate.gate_id)
            reasons.append(
                f"{gate.gate_id}: blocked by environment ({result.root_cause.value})"
            )
        elif status is EvidenceStatus.PARTIAL:
            partial.append(gate.gate_id)
            reasons.append(f"{gate.gate_id}: partial coverage")
        elif status is EvidenceStatus.NOT_APPLICABLE:
            not_applicable.append(gate.gate_id)
        else:
            unverified.append(gate.gate_id)
            reasons.append(f"{gate.gate_id}: {status.value}")

    mandatory_ids = [gate.gate_id for gate in catalog if gate.mandatory]
    mandatory_unverified = [gid for gid in unverified if gid in mandatory_ids]
    mandatory_partial = [gid for gid in partial if gid in mandatory_ids]
    mandatory_blocked = [gid for gid in blocked if gid in mandatory_ids]
    mandatory_not_applicable = [gid for gid in not_applicable if gid in mandatory_ids]

    if mandatory_unverified or mandatory_partial or mandatory_not_applicable:
        overall = EvidenceStatus.NOT_VERIFIED
        reasons.append("overall: mandatory gate(s) not verified")
    elif mandatory_blocked:
        overall = EvidenceStatus.BLOCKED_BY_ENVIRONMENT
        reasons.append("overall: mandatory gate(s) blocked by environment")
    elif verified_with_limitations or blocked:
        overall = EvidenceStatus.VERIFIED_WITH_LIMITATIONS
        reasons.append("overall: all mandatory gates satisfied with limitations")
    else:
        overall = EvidenceStatus.VERIFIED
        reasons.append("overall: all mandatory gates verified")

    # Defensive invariant: a satisfying status is never produced while a
    # mandatory gate is in a non-satisfying state.
    if overall in SATISFYING_STATUSES and overall is not EvidenceStatus.NOT_APPLICABLE:
        if mandatory_unverified or mandatory_partial:
            raise AssertionError("evaluator produced a satisfying status incorrectly")
    if overall is EvidenceStatus.VERIFIED and mandatory_blocked:
        raise AssertionError("evaluator hid a blocked mandatory gate")
    if mandatory_unverified and overall is EvidenceStatus.VERIFIED:
        raise AssertionError("evaluator hid an unverified mandatory gate")

    return AcceptanceDecision(
        overall=overall,
        verified=tuple(verified),
        verified_with_limitations=tuple(verified_with_limitations),
        blocked=tuple(blocked),
        unverified=tuple(unverified),
        partial=tuple(partial),
        not_applicable=tuple(not_applicable),
        reasons=tuple(reasons),
    )