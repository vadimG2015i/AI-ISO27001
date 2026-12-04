"""Exceptions used by the automation core.
"""

class AutomationError(Exception):
    """Base class for automation‑related errors."""

class ContractError(AutomationError):
    """Raised when a contract definition is invalid."""

class ValidationError(AutomationError):
    """Raised when input or output validation fails during execution."""

class RegistryError(AutomationError):
    """Base class for registry‑related problems."""

class DuplicateTaskError(RegistryError):
    """Raised when attempting to register a task that already exists."""

class UnknownTaskError(RegistryError):
    """Raised when a task type is not found in the registry."""

class UnknownVersionError(RegistryError):
    """Raised when a task type exists but the requested version does not."""


# ---------------------------------------------------------------------------
# Document analysis errors
# ---------------------------------------------------------------------------

class DocumentAnalysisError(AutomationError):
    """Base class for document analysis task errors."""


class DocumentAnalyzerError(DocumentAnalysisError):
    """Raised when the document analyzer raises an unexpected error.

    Wraps the original exception to preserve the root cause.
    """


class InvalidDocumentFindingError(DocumentAnalysisError):
    """Raised when an analyzer-produced finding fails validation."""
