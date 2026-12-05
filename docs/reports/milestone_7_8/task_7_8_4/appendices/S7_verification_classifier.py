"""Central, deterministic status-classification policy.

The classifier is the only place that maps technical facts to the approved
evidence vocabulary. It can never turn a missing dependency, a skipped
execution, a collection error or missing evidence into VERIFIED.
"""

from __future__ import annotations

from iso_assistant.verification.capabilities import CapabilityReport
from iso_assistant.verification.status import EvidenceStatus, RootCause


def classify(
    *,
    executed: bool,
    exit_code: int | None,
    acceptance_met: bool,
    has_evidence: bool,
    capability_blocked: bool = False,
    partial: bool = False,
    out_of_scope: bool = False,
    evidence_available: bool = True,
    limitations: bool = False,
) -> EvidenceStatus:
    """Return the approved status for a gate.

    ``executed`` means a real execution procedure ran. ``acceptance_met`` means
    the gate's acceptance criteria were satisfied. ``has_evidence`` means
    recorded output supports the claim.
    """

    if out_of_scope:
        return EvidenceStatus.NOT_APPLICABLE

    if not executed:
        if capability_blocked:
            return EvidenceStatus.BLOCKED_BY_ENVIRONMENT
        if not evidence_available:
            return EvidenceStatus.NOT_AVAILABLE
        return EvidenceStatus.NOT_VERIFIED

    if not acceptance_met:
        if partial:
            return EvidenceStatus.PARTIAL
        return EvidenceStatus.NOT_VERIFIED

    if not has_evidence:
        return EvidenceStatus.IMPLEMENTED_NOT_FULLY_VERIFIED

    if exit_code != 0:
        return EvidenceStatus.NOT_VERIFIED

    if limitations or partial:
        return EvidenceStatus.VERIFIED_WITH_LIMITATIONS

    return EvidenceStatus.VERIFIED


def classify_capability_only(report: CapabilityReport) -> EvidenceStatus:
    """Classify a capability assessment without any execution evidence."""

    if report.is_blocked:
        return EvidenceStatus.BLOCKED_BY_ENVIRONMENT
    return EvidenceStatus.IMPLEMENTED_NOT_FULLY_VERIFIED


def infer_root_cause(
    *,
    status: EvidenceStatus,
    capability_blocked: bool = False,
    missing_artifact: bool = False,
    missing_executable: bool = False,
    executed: bool = False,
    acceptance_met: bool = True,
    has_evidence: bool = True,
) -> RootCause:
    """Infer a descriptive root cause consistent with the status."""

    if status is EvidenceStatus.NOT_APPLICABLE:
        return RootCause.OUT_OF_SCOPE
    if status is EvidenceStatus.BLOCKED_BY_ENVIRONMENT:
        if missing_artifact:
            return RootCause.MISSING_REPOSITORY_ARTIFACT
        if missing_executable:
            return RootCause.MISSING_EXECUTABLE
        return RootCause.MISSING_REQUIRED_DEPENDENCY
    if status is EvidenceStatus.NOT_AVAILABLE:
        return RootCause.NO_EXECUTION_EVIDENCE
    if status is EvidenceStatus.NOT_VERIFIED:
        if not executed:
            return RootCause.NO_EXECUTION_EVIDENCE
        return RootCause.TEST_FAILURE
    if status is EvidenceStatus.PARTIAL:
        return RootCause.PARTIAL_GATE_COVERAGE
    if status is EvidenceStatus.IMPLEMENTED_NOT_FULLY_VERIFIED:
        return RootCause.NO_EXECUTION_EVIDENCE
    if status is EvidenceStatus.VERIFIED_WITH_LIMITATIONS:
        return RootCause.ACCEPTED_LIMITATION
    if capability_blocked:
        return RootCause.MISSING_REQUIRED_DEPENDENCY
    if not acceptance_met or not has_evidence:
        return RootCause.UNKNOWN
    return RootCause.NONE