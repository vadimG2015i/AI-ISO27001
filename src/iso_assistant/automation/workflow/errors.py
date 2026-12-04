"""Typed errors for the workflow definition layer.

All workflow errors derive from :class:`WorkflowError`, which itself derives
from the automation core :class:`~iso_assistant.automation.errors.AutomationError`,
so every expected workflow failure is catchable through a common base class and
never through a generic :class:`Exception`.
"""

from iso_assistant.automation.errors import AutomationError


class WorkflowError(AutomationError):
    """Base class for all workflow-related errors."""


class InvalidWorkflowDefinitionError(WorkflowError):
    """Raised when a workflow definition is invalid."""


class DuplicateWorkflowNodeError(WorkflowError):
    """Raised when a workflow contains duplicate node identifiers."""


class InvalidWorkflowEdgeError(WorkflowError):
    """Raised when a workflow edge is invalid."""


class UnknownWorkflowNodeError(WorkflowError):
    """Raised when an edge or mapping references a node that does not exist."""


class UnknownTaskTypeError(WorkflowError):
    """Raised when a node references an unregistered task type."""


class UnknownTaskVersionError(WorkflowError):
    """Raised when a node references an unregistered task version."""


class WorkflowCycleError(WorkflowError):
    """Raised when a workflow graph contains a directed cycle."""


class InvalidInputMappingError(WorkflowError):
    """Raised when a node input mapping is invalid."""


class InvalidOutputReferenceError(WorkflowError):
    """Raised when an input mapping references a missing or inaccessible output."""


class IncompatibleWorkflowSchemaError(WorkflowError):
    """Raised when a source output type is incompatible with a target input type."""


class WorkflowCompilationError(WorkflowError):
    """Raised when workflow compilation fails."""
