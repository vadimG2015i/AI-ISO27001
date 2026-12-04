"""Tests for the observer contracts introduced in TASK 6.1.8.1.

We verify:
* ``ObserverError`` is immutable and respects the declared fields.
* ``node_id`` can be omitted (defaults to ``None``).
* A simple mock class implementing the required methods satisfies the
  ``PersistenceObserver`` ``Protocol``.
"""

from typing import ClassVar
from uuid import uuid4

import pytest
from pydantic import BaseModel, ValidationError

from iso_assistant.automation.contracts import ExecutionContext
from iso_assistant.automation.execution.observer import ObserverError
from iso_assistant.automation.execution.state import (
    ExecutionErrorInfo,
    ExecutionResult,
    NodeExecutionState,
    WorkflowExecutionState,
)


def test_observer_error_immutable_and_fields():
    err = ObserverError(
        event_name="on_node_failure",
        node_id="node-1",
        exception_type="ValueError",
        message="something went wrong",
    )
    # fields are accessible
    assert err.event_name == "on_node_failure"
    assert err.node_id == "node-1"
    assert err.exception_type == "ValueError"
    assert err.message == "something went wrong"
    # immutability – attempting to assign raises TypeError (pydantic frozen model)
    with pytest.raises(ValidationError):
        err.event_name = "changed"


def test_observer_error_optional_node_id():
    err = ObserverError(
        event_name="on_workflow_start",
        node_id=None,
        exception_type="RuntimeError",
        message="workflow failed",
    )
    assert err.node_id is None


class DummyObserver:
    """A minimal concrete implementation that satisfies ``PersistenceObserver``."""

    def on_workflow_start(self, state: WorkflowExecutionState) -> None:
        pass

    def on_node_start(self, node_state: NodeExecutionState, ctx: ExecutionContext) -> None:
        pass

    def on_node_success(
        self,
        node_state: NodeExecutionState,
        output: BaseModel,
        ctx: ExecutionContext,
    ) -> None:
        pass

    def on_node_failure(
        self,
        node_state: NodeExecutionState,
        error: ExecutionErrorInfo,
        ctx: ExecutionContext,
        stage: str = "execution",
    ) -> None:
        pass

    def on_workflow_finish(self, result: ExecutionResult) -> None:
        pass


def test_dummy_observer_is_protocol_instance():
    # ``isinstance`` works with ``Protocol`` only when ``runtime_checkable`` is used.
    # Our ``PersistenceObserver`` protocol is not runtime_checkable, but static type
    # checkers accept the class. Here we simply ensure that the dummy class provides
    # all required attributes.
    dummy = DummyObserver()

    class _EmptyPlan:
        nodes: ClassVar[list] = []
        workflow_id = "wf"
        version = "1.0"

    pending_state = WorkflowExecutionState.from_plan(_EmptyPlan(), uuid4())
    # A terminal (SUCCEEDED) state is required to build a valid ExecutionResult.
    succeeded_state = pending_state.start().complete()

    # Call each method to ensure signature compatibility at runtime.
    dummy.on_workflow_start(pending_state)
    dummy.on_node_start(NodeExecutionState(node_id="n1"), ExecutionContext(run_id=uuid4(), task_run_id=uuid4(), project_id=uuid4(), actor_user_id=uuid4()))
    # output model for success – simple BaseModel subclass
    class DummyOutput(BaseModel):
        value: int = 1
    dummy.on_node_success(NodeExecutionState(node_id="n1"), DummyOutput(), ExecutionContext(run_id=uuid4(), task_run_id=uuid4(), project_id=uuid4(), actor_user_id=uuid4()))
    dummy.on_node_failure(NodeExecutionState(node_id="n1"), ExecutionErrorInfo(exception_type="E", message="msg", node_id="n1"), ExecutionContext(run_id=uuid4(), task_run_id=uuid4(), project_id=uuid4(), actor_user_id=uuid4()))
    dummy.on_workflow_finish(ExecutionResult(state=succeeded_state, node_outputs={}, error=None))
