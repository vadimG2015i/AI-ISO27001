"""Observer contracts for the Automation Core.

This module defines:
- ``ObserverError`` – immutable Pydantic model describing a persistence-observer failure.
- ``PersistenceObserver`` – ``Protocol`` with the five lifecycle callbacks used by
  ``SequentialWorkflowExecutor`` (once it is extended).

The definitions are deliberately lightweight and have no external dependencies
other than the existing project imports.
"""

from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from iso_assistant.automation.contracts import ExecutionContext
from iso_assistant.automation.execution.state import (
    ExecutionErrorInfo,
    ExecutionResult,
    NodeExecutionState,
    WorkflowExecutionState,
)


class ObserverError(BaseModel):
    """Immutable, typed description of a persistence‑observer failure.

    Attributes
    ----------
    event_name: str
        Name of the observer callback where the exception occurred.
    node_id: Optional[str]
        Identifier of the node, if the failure is node‑specific. ``None`` for
        workflow‑level events.
    exception_type: str
        Fully‑qualified exception class name (e.g. ``"IntegrityError"``).
    message: str
        Human‑readable error message.
    """

    event_name: str = Field(..., description="Observer callback name where the error occurred")
    node_id: str | None = Field(default=None, description="Node identifier if applicable")
    exception_type: str = Field(..., description="Exception class name")
    message: str = Field(..., description="Exception message")

    model_config = ConfigDict(frozen=True, extra="forbid")


class PersistenceObserver(Protocol):
    """Protocol describing the observer callbacks.

    Implementations receive immutable snapshots of the execution lifecycle.
    All methods are expected to be *synchronous*; the executor will wrap calls
    in ``try/except`` to prevent propagation of observer errors.
    """

    def on_workflow_start(self, state: WorkflowExecutionState) -> None: ...

    def on_node_start(self, node_state: NodeExecutionState, ctx: ExecutionContext) -> None: ...

    def on_node_success(
        self,
        node_state: NodeExecutionState,
        output: BaseModel,
        ctx: ExecutionContext,
    ) -> None: ...

    def on_node_failure(
        self,
        node_state: NodeExecutionState,
        error: ExecutionErrorInfo,
        ctx: ExecutionContext,
        stage: str = "execution",  # "resolution" or "execution"
    ) -> None: ...

    def on_workflow_finish(self, result: ExecutionResult) -> None: ...
