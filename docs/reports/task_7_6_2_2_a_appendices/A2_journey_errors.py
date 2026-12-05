"""Journey Orchestration error hierarchy (TASK 7.6.2.2).

Errors are typed so the service boundary can distinguish authorization failures,
transition conflicts, missing journeys, domain-stage failures and recovery-required
states. Messages are safe to surface to the UI: they never contain SQL, tracebacks,
secrets or provider internals.
"""

from __future__ import annotations


class JourneyError(RuntimeError):
    """Base error for journey orchestration operations."""


class JourneyNotFoundError(LookupError):
    """Raised when a journey does not exist within the caller's project.

    Used for both "missing" and "belongs to another project" so the existence of
    another project's journey is never disclosed.
    """


class JourneyTransitionError(ValueError):
    """Raised when a requested lifecycle/stage transition is not allowed."""


class JourneyStageError(RuntimeError):
    """Raised when a stage cannot be completed because domain state is insufficient."""

    def __init__(self, message: str, *, error_code: str = "STAGE_INVALID") -> None:
        super().__init__(message)
        self.error_code = error_code


class JourneyConflictError(RuntimeError):
    """Raised on optimistic-lock revision conflict or duplicate concurrent claim."""


class JourneyRecoveryRequiredError(RuntimeError):
    """Raised when an operation cannot be safely retried and needs intervention."""


__all__ = [
    "JourneyConflictError",
    "JourneyError",
    "JourneyNotFoundError",
    "JourneyRecoveryRequiredError",
    "JourneyStageError",
    "JourneyTransitionError",
]