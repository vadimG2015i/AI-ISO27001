"""Typed errors for ISMS objectives and performance governance."""


class ISMSGovernanceError(Exception):
    """Base exception for the ISMS governance domain."""


class ISMSObjectiveNotFoundError(ISMSGovernanceError):
    """Raised when an objective is absent from the requested project."""


class ISMSMetricNotFoundError(ISMSGovernanceError):
    """Raised when a metric is absent from the requested project/objective."""


class ISMSMeasurementNotFoundError(ISMSGovernanceError):
    """Raised when a measurement is absent from the requested project."""


class ISMSGovernanceConflictError(ISMSGovernanceError):
    """Raised when a validly scoped operation conflicts with the lifecycle."""
