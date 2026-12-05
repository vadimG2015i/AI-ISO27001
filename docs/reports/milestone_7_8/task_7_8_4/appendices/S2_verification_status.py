"""Approved evidence status vocabulary and root-cause categories.

The eight status tokens are the Milestone 7.7.6 / 7.8 vocabulary. They are the
only formal evidence statuses; technical execution results (exit codes, pytest
counts, exception classes) are represented separately and never replace them.

Root-cause categories are descriptive and deliberately separate from status.
"""

from __future__ import annotations

from enum import Enum


class EvidenceStatus(str, Enum):
    """The eight approved evidence statuses."""

    VERIFIED = "VERIFIED"
    VERIFIED_WITH_LIMITATIONS = "VERIFIED WITH LIMITATIONS"
    IMPLEMENTED_NOT_FULLY_VERIFIED = "IMPLEMENTED — NOT FULLY VERIFIED"
    PARTIAL = "PARTIAL"
    BLOCKED_BY_ENVIRONMENT = "BLOCKED BY ENVIRONMENT"
    NOT_VERIFIED = "NOT VERIFIED"
    NOT_AVAILABLE = "NOT AVAILABLE"
    NOT_APPLICABLE = "NOT APPLICABLE"

    @classmethod
    def values(cls) -> tuple[str, ...]:
        return tuple(member.value for member in cls)


class RootCause(str, Enum):
    """Descriptive root-cause categories, separate from evidence status."""

    NONE = "NONE"
    MISSING_REQUIRED_DEPENDENCY = "MISSING_REQUIRED_DEPENDENCY"
    MISSING_OPTIONAL_DEPENDENCY = "MISSING_OPTIONAL_DEPENDENCY"
    MISSING_EXECUTABLE = "MISSING_EXECUTABLE"
    MISSING_REPOSITORY_ARTIFACT = "MISSING_REPOSITORY_ARTIFACT"
    NO_EXECUTION_EVIDENCE = "NO_EXECUTION_EVIDENCE"
    PARTIAL_GATE_COVERAGE = "PARTIAL_GATE_COVERAGE"
    ACCEPTED_LIMITATION = "ACCEPTED_LIMITATION"
    OUT_OF_SCOPE = "OUT_OF_SCOPE"
    TEST_FAILURE = "TEST_FAILURE"
    UNKNOWN = "UNKNOWN"


APPROVED_STATUSES: frozenset[str] = frozenset(EvidenceStatus.values())

# Statuses that never satisfy a mandatory gate.
NON_SATISFYING_STATUSES: frozenset[EvidenceStatus] = frozenset(
    {
        EvidenceStatus.IMPLEMENTED_NOT_FULLY_VERIFIED,
        EvidenceStatus.PARTIAL,
        EvidenceStatus.BLOCKED_BY_ENVIRONMENT,
        EvidenceStatus.NOT_VERIFIED,
        EvidenceStatus.NOT_AVAILABLE,
    }
)

# Statuses that satisfy a mandatory gate.
SATISFYING_STATUSES: frozenset[EvidenceStatus] = frozenset(
    {
        EvidenceStatus.VERIFIED,
        EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
        EvidenceStatus.NOT_APPLICABLE,
    }
)