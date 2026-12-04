"""Typed errors for the execution state layer.

All execution errors derive from :class:`ExecutionError`, which itself derives
from the automation core :class:`~iso_assistant.automation.errors.AutomationError`,
so every expected execution failure is catchable through a common base class and
never through a generic :class:`Exception`.
"""

from iso_assistant.automation.errors import AutomationError


class ExecutionError(AutomationError):
    """Base class for all execution-related errors."""


class InvalidExecutionStateTransitionError(ExecutionError):
    """Raised when an execution state transition is invalid.

    Identifies the attempted operation, the current state, and the reason the
    transition is not permitted.
    """

    def __init__(self, operation: str, current_state: str, reason: str) -> None:
        self.operation = operation
        self.current_state = current_state
        self.reason = reason
        super().__init__(
            "Invalid state transition for '"
            + operation
            + "': current state is "
            + repr(current_state)
            + "; "
            + reason
        )


class InputResolutionError(ExecutionError):
    """Base class for all input resolution failures.

    Identifies the node for which input resolution failed.
    """

    def __init__(self, node_id: str, message: str) -> None:
        self.node_id = node_id
        super().__init__(
            "Input resolution failed for node "
            + repr(node_id)
            + ": "
            + message
        )


class MissingNodeOutputError(InputResolutionError):
    """Raised when a referenced node output is not available in node_outputs."""

    def __init__(self, node_id: str, source_node_id: str) -> None:
        self.source_node_id = source_node_id
        super().__init__(
            node_id,
            "node output from source node "
            + repr(source_node_id)
            + " is not available",
        )


class MissingOutputFieldError(InputResolutionError):
    """Raised when a requested output field is absent from the source output."""

    def __init__(self, node_id: str, source_node_id: str, output_field: str) -> None:
        self.source_node_id = source_node_id
        self.output_field = output_field
        super().__init__(
            node_id,
            "output field "
            + repr(output_field)
            + " is absent on source node "
            + repr(source_node_id)
            + " output",
        )


class InvalidNodeOutputError(InputResolutionError):
    """Raised when a runtime output is not a Pydantic BaseModel instance."""

    def __init__(
        self, node_id: str, source_node_id: str, output_type: str
    ) -> None:
        self.source_node_id = source_node_id
        self.output_type = output_type
        super().__init__(
            node_id,
            "runtime output from source node "
            + repr(source_node_id)
            + " is not a Pydantic BaseModel instance (got "
            + output_type
            + ")",
        )


class InputModelValidationError(InputResolutionError):
    """Raised when resolved values cannot produce the required input model."""

    def __init__(self, node_id: str, message: str, cause: Exception) -> None:
        self.cause = cause
        super().__init__(node_id, message + " (caused by: " + str(cause) + ")")


class MissingExternalInputError(InputResolutionError):
    """Raised when an external input key is not supplied at execution time."""

    def __init__(self, node_id: str, input_key: str) -> None:
        self.input_key = input_key
        super().__init__(
            node_id,
            "external input key "
            + repr(input_key)
            + " was not supplied at execution time",
        )


class MissingExternalInputFieldError(InputResolutionError):
    """Raised when a requested field is absent from the supplied external input."""

    def __init__(
        self, node_id: str, input_key: str, input_field: str
    ) -> None:
        self.input_key = input_key
        self.input_field = input_field
        super().__init__(
            node_id,
            "external input field "
            + repr(input_field)
            + " is absent on supplied input for key "
            + repr(input_key),
        )
