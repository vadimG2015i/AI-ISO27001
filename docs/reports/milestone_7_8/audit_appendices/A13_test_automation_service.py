# -*- coding: utf-8 -*-
"""Focused tests for the Automation Service Layer (TASK 6.1.9).

These tests exercise the real service against the existing authentication /
RBAC fixtures (``in_memory_db`` + ``make_user_context``) and a real Automation
Core runtime built from a custom registry. Authorization is verified to happen
before any task handler runs.
"""

import uuid

import pytest
from pydantic import BaseModel

from iso_assistant.automation.contracts import TaskMetadata
from iso_assistant.automation.execution import InputResolver, SequentialWorkflowExecutor
from iso_assistant.automation.execution.observer import ObserverError
from iso_assistant.automation.registry import TaskRegistry
from iso_assistant.automation.workflow import (
    WorkflowCompiler,
    WorkflowValidator,
)
from iso_assistant.automation.workflow.errors import (
    InvalidWorkflowDefinitionError,
    UnknownTaskTypeError,
    WorkflowCycleError,
)
from iso_assistant.automation.workflow.models import (
    LiteralInput,
    WorkflowDefinition,
    WorkflowEdge,
    WorkflowNode,
)
from iso_assistant.constants import Permission, UserRole
from iso_assistant.db.models import Project
from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.runtime.composition import ISO27001Runtime
from iso_assistant.services.automation_service import (
    AutomationService,
    InvalidExecutionContextError,
)

# ------------------------------------------------------------------
# Test task: a simple echo handler that records invocations
# ------------------------------------------------------------------

handler_calls: list = []


class EchoInput(BaseModel):
    value: str = ""


class EchoOutput(BaseModel):
    value: str


def _echo_handler(context, inp: EchoInput) -> EchoOutput:
    handler_calls.append(context)
    return EchoOutput(value=inp.value)


class EchoBoom(RuntimeError):
    pass


def _boom_handler(context, inp: EchoInput) -> EchoOutput:
    handler_calls.append(context)
    raise EchoBoom("handler failed")


def _reset() -> None:
    handler_calls.clear()


def _make_project(db, project_id: str) -> None:
    """Persist the Project row so membership foreign keys are satisfied."""
    db.add(
        Project(
            id=project_id,
            name=f"Automation Test Project {project_id}",
            organization_name="Test Org",
            scope_description="Test scope",
        )
    )
    db.flush()


def _metadata(
    task_type: str,
    handler,
    required_permissions: list[str] | None = None,
) -> TaskMetadata:
    return TaskMetadata(
        task_type=task_type,
        version="1.0.0",
        name=task_type,
        description=f"{task_type} task",
        input_schema=EchoInput,
        output_schema=EchoOutput,
        required_permissions=required_permissions or [],
        handler=handler,
    )


def _runtime(registry: TaskRegistry, observer=None) -> ISO27001Runtime:
    return ISO27001Runtime(
        registry=registry,
        validator=WorkflowValidator(registry),
        compiler=WorkflowCompiler(registry),
        resolver=InputResolver(),
        executor=SequentialWorkflowExecutor(registry, observer=observer),
    )


def _single_node_definition(task_type: str = "test.echo") -> WorkflowDefinition:
    return WorkflowDefinition(
        workflow_id="wf-echo",
        name="Echo Workflow",
        version="1.0.0",
        description="Echo a value",
        nodes=(
            WorkflowNode(
                node_id="echo",
                task_type=task_type,
                task_version="1.0.0",
                input_mapping={"value": LiteralInput(value="hello")},
            ),
        ),
    )


class _FailingObserver:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def _maybe_fail(self, name: str) -> None:
        self.calls.append(name)
        if name == "on_workflow_finish":
            raise RuntimeError("observer finish boom")

    def on_workflow_start(self, state) -> None:
        self._maybe_fail("on_workflow_start")

    def on_node_start(self, node_state, ctx) -> None:
        self._maybe_fail("on_node_start")

    def on_node_success(self, node_state, output, ctx) -> None:
        self._maybe_fail("on_node_success")

    def on_node_failure(self, node_state, error, ctx, stage: str = "execution") -> None:
        self._maybe_fail("on_node_failure")

    def on_workflow_finish(self, result) -> None:
        self._maybe_fail("on_workflow_finish")


# ------------------------------------------------------------------
# 1. Authorized user executes a valid workflow
# ------------------------------------------------------------------


def test_authorized_user_executes_valid_workflow(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    registry = TaskRegistry()
    registry.register(_metadata("test.echo", _echo_handler))
    service = AutomationService(runtime=_runtime(registry))

    result = service.execute_workflow(
        in_memory_db, _single_node_definition(), project_id, user_context
    )

    assert result.is_success
    assert result.error is None
    assert result.node_outputs["echo"].value == "hello"
    assert len(handler_calls) == 1


# ------------------------------------------------------------------
# 2. Unauthorized user (no project access) cannot execute
# ------------------------------------------------------------------


def test_user_without_project_access_is_rejected(in_memory_db, _make_user_context):
    _reset()
    member_project = str(uuid.uuid4())
    other_project = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, member_project)
    _make_project(in_memory_db, other_project)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, member_project)

    registry = TaskRegistry()
    registry.register(_metadata("test.echo", _echo_handler))
    service = AutomationService(runtime=_runtime(registry))

    with pytest.raises(UnauthorizedActionError):
        service.execute_workflow(
            in_memory_db,
            _single_node_definition(),
            other_project,
            user_context,
        )

    # Authorization failure must never invoke a handler.
    assert handler_calls == []


# ------------------------------------------------------------------
# 3. User without required task permission is rejected
# ------------------------------------------------------------------


def test_user_without_required_permission_is_rejected(
    in_memory_db, _make_user_context
):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    # RISK_OWNER does not have RUN_ANALYSIS.
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.RISK_OWNER, project_id)

    registry = TaskRegistry()
    registry.register(
        _metadata(
            "test.secure",
            _echo_handler,
            required_permissions=[Permission.RUN_ANALYSIS.value],
        )
    )
    service = AutomationService(runtime=_runtime(registry))

    with pytest.raises(UnauthorizedActionError):
        service.execute_workflow(
            in_memory_db,
            _single_node_definition(task_type="test.secure"),
            project_id,
            user_context,
        )

    assert handler_calls == []


def test_user_with_required_permission_is_allowed(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    # ANALYST has RUN_ANALYSIS.
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ANALYST, project_id)

    registry = TaskRegistry()
    registry.register(
        _metadata(
            "test.secure",
            _echo_handler,
            required_permissions=[Permission.RUN_ANALYSIS.value],
        )
    )
    service = AutomationService(runtime=_runtime(registry))

    result = service.execute_workflow(
        in_memory_db,
        _single_node_definition(task_type="test.secure"),
        project_id,
        user_context,
    )

    assert result.is_success
    assert len(handler_calls) == 1


# ------------------------------------------------------------------
# 4. Execution context carries the correct actor and project IDs
# ------------------------------------------------------------------


def test_execution_context_contains_correct_identifiers(
    in_memory_db, _make_user_context
):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    registry = TaskRegistry()
    registry.register(_metadata("test.echo", _echo_handler))
    service = AutomationService(runtime=_runtime(registry))

    correlation_id = uuid.uuid4()
    service.execute_workflow(
        in_memory_db,
        _single_node_definition(),
        project_id,
        user_context,
        correlation_id=correlation_id,
    )

    assert len(handler_calls) == 1
    ctx = handler_calls[0]
    assert ctx.actor_user_id == uuid.UUID(user_id)
    assert ctx.project_id == uuid.UUID(project_id)
    assert ctx.run_id is not None
    assert ctx.correlation_id == correlation_id


# ------------------------------------------------------------------
# 5. Workflow compilation / validation failures
# ------------------------------------------------------------------


def test_unknown_task_registration_is_rejected(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    registry = TaskRegistry()  # empty registry
    service = AutomationService(runtime=_runtime(registry))

    with pytest.raises(UnknownTaskTypeError):
        service.execute_workflow(
            in_memory_db,
            _single_node_definition(task_type="test.missing"),
            project_id,
            user_context,
        )

    assert handler_calls == []


def test_workflow_cycle_is_rejected(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    registry = TaskRegistry()
    registry.register(_metadata("test.echo", _echo_handler))
    service = AutomationService(runtime=_runtime(registry))

    cyclic = WorkflowDefinition(
        workflow_id="wf-cycle",
        name="Cyclic",
        version="1.0.0",
        description="cycle",
        nodes=(
            WorkflowNode(
                node_id="a", task_type="test.echo", task_version="1.0.0"
            ),
            WorkflowNode(
                node_id="b", task_type="test.echo", task_version="1.0.0"
            ),
        ),
        edges=(
            WorkflowEdge(source_node_id="a", target_node_id="b"),
            WorkflowEdge(source_node_id="b", target_node_id="a"),
        ),
    )

    with pytest.raises(WorkflowCycleError):
        service.execute_workflow(
            in_memory_db, cyclic, project_id, user_context
        )

    assert handler_calls == []


def test_invalid_workflow_definition_type_is_rejected(
    in_memory_db, _make_user_context
):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    service = AutomationService(runtime=_runtime(TaskRegistry()))

    with pytest.raises(InvalidWorkflowDefinitionError):
        service.execute_workflow(
            in_memory_db, {"not": "a definition"}, project_id, user_context
        )


# ------------------------------------------------------------------
# 6. Handler execution failure -> FAILED ExecutionResult (not raised)
# ------------------------------------------------------------------


def test_handler_failure_returns_failed_result(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    registry = TaskRegistry()
    registry.register(_metadata("test.echo", _boom_handler))
    service = AutomationService(runtime=_runtime(registry))

    result = service.execute_workflow(
        in_memory_db, _single_node_definition(), project_id, user_context
    )

    assert not result.is_success
    assert result.error is not None
    assert result.error.exception_type == "EchoBoom"
    assert result.error.node_id == "echo"
    assert len(handler_calls) == 1


# ------------------------------------------------------------------
# 7. Observer errors are preserved through the service
# ------------------------------------------------------------------


def test_observer_errors_are_preserved(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    registry = TaskRegistry()
    registry.register(_metadata("test.echo", _echo_handler))
    observer = _FailingObserver()
    service = AutomationService(runtime=_runtime(registry, observer=observer))

    result = service.execute_workflow(
        in_memory_db, _single_node_definition(), project_id, user_context
    )

    # Workflow still succeeds; observer error is surfaced separately.
    assert result.is_success
    assert isinstance(result.observer_errors, tuple)
    finish_errors = [
        e for e in result.observer_errors if e.event_name == "on_workflow_finish"
    ]
    assert finish_errors
    assert isinstance(finish_errors[0], ObserverError)
    assert finish_errors[0].exception_type == "RuntimeError"


def test_successful_run_has_empty_observer_errors(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    registry = TaskRegistry()
    registry.register(_metadata("test.echo", _echo_handler))
    service = AutomationService(runtime=_runtime(registry))

    result = service.execute_workflow(
        in_memory_db, _single_node_definition(), project_id, user_context
    )

    assert result.observer_errors == ()


# ------------------------------------------------------------------
# 8. Invalid execution context (non-UUID identifiers) is reported
# ------------------------------------------------------------------


def test_invalid_execution_context_is_reported(in_memory_db, _make_user_context):
    _reset()
    # A membership project id that is not a valid UUID cannot be mapped onto
    # the generic ExecutionContext contract.
    project_id = "not-a-uuid-project"
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    registry = TaskRegistry()
    registry.register(_metadata("test.echo", _echo_handler))
    service = AutomationService(runtime=_runtime(registry))

    with pytest.raises(InvalidExecutionContextError):
        service.execute_workflow(
            in_memory_db, _single_node_definition(), project_id, user_context
        )

    assert handler_calls == []


# ------------------------------------------------------------------
# 9. Untrusted / missing user context fails closed
# ------------------------------------------------------------------


def test_missing_user_context_fails_closed(in_memory_db):
    _reset()
    project_id = str(uuid.uuid4())
    registry = TaskRegistry()
    registry.register(_metadata("test.echo", _echo_handler))
    service = AutomationService(runtime=_runtime(registry))

    with pytest.raises(UnauthorizedActionError):
        service.execute_workflow(
            in_memory_db, _single_node_definition(), project_id, None
        )

    assert handler_calls == []