"""Execution state layer for the Universal Automation Engine."""

from .errors import (
    ExecutionError,
    InputModelValidationError,
    InputResolutionError,
    InvalidExecutionStateTransitionError,
    InvalidNodeOutputError,
    MissingExternalInputError,
    MissingExternalInputFieldError,
    MissingNodeOutputError,
    MissingOutputFieldError,
)
from .input_resolver import InputResolver
from .observer import ObserverError, PersistenceObserver
from .sequential_executor import SequentialWorkflowExecutor
from .state import (
    ExecutionErrorInfo,
    ExecutionResult,
    NodeExecutionState,
    NodeRunStatus,
    WorkflowExecutionState,
    WorkflowRunStatus,
)

__all__ = [
    "ExecutionError",
    "ExecutionErrorInfo",
    "ExecutionResult",
    "InputModelValidationError",
    "InputResolutionError",
    "InputResolver",
    "InvalidExecutionStateTransitionError",
    "InvalidNodeOutputError",
    "MissingExternalInputError",
    "MissingExternalInputFieldError",
    "MissingNodeOutputError",
    "MissingOutputFieldError",
    "NodeExecutionState",
    "NodeRunStatus",
    "ObserverError",
    "PersistenceObserver",
    "SequentialWorkflowExecutor",
    "WorkflowExecutionState",
    "WorkflowRunStatus",
]
