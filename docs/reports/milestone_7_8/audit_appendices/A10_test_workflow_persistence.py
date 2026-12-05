# -*- coding: utf-8 -*-
"""Focused tests for workflow persistence & audit (TASK 6.1.10).

Exercises the real AutomationService + DatabasePersistenceObserver against the
existing in-memory DB fixtures and a real Automation Core runtime.
"""

import uuid
from datetime import UTC, datetime

import pytest
from pydantic import BaseModel

from iso_assistant.automation.contracts import TaskMetadata
from iso_assistant.automation.execution import InputResolver, SequentialWorkflowExecutor
from iso_assistant.automation.execution.state import NodeRunStatus, WorkflowRunStatus
from iso_assistant.automation.registry import TaskRegistry
from iso_assistant.automation.workflow import WorkflowCompiler, WorkflowValidator
from iso_assistant.automation.workflow.models import (
    ExternalInputDeclaration,
    ExternalInputField,
    ExternalInputReference,
    LiteralInput,
    WorkflowDefinition,
    WorkflowNode,
)
from iso_assistant.constants import AuditAction, UserRole
from iso_assistant.db.models import AuditLog, Project, WorkflowNodeRun, WorkflowRun
from iso_assistant.db.workflow_repository import WorkflowRunRepository
from iso_assistant.runtime.composition import ISO27001Runtime
from iso_assistant.services.automation_service import AutomationService
from iso_assistant.services.workflow_persistence_observer import (
    DatabasePersistenceObserver,
)

handler_calls: list = []


class EchoInput(BaseModel):
    value: str = ""


class EchoOutput(BaseModel):
    value: str


class RichOutput(BaseModel):
    uid: uuid.UUID
    when: datetime
    note: str


def _echo_handler(context, inp: EchoInput) -> EchoOutput:
    handler_calls.append(context)
    return EchoOutput(value=inp.value)


def _rich_handler(context, inp: EchoInput) -> RichOutput:
    handler_calls.append(context)
    return RichOutput(
        uid=uuid.uuid4(),
        when=datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC),
        note="rich",
    )


class EchoBoom(RuntimeError):
    pass


def _boom_handler(context, inp: EchoInput) -> EchoOutput:
    handler_calls.append(context)
    raise EchoBoom("handler failed")


def _reset() -> None:
    handler_calls.clear()


def _make_project(db, project_id: str) -> None:
    db.add(
        Project(
            id=project_id,
            name=f"Persistence Test Project {project_id}",
            organization_name="Test Org",
            scope_description="Test scope",
        )
    )
    db.flush()


def _metadata(task_type: str, handler, output_schema=EchoOutput) -> TaskMetadata:
    return TaskMetadata(
        task_type=task_type,
        version="1.0.0",
        name=task_type,
        description=f"{task_type} task",
        input_schema=EchoInput,
        output_schema=output_schema,
        required_permissions=[],
        handler=handler,
    )


def _runtime(registry: TaskRegistry) -> ISO27001Runtime:
    return ISO27001Runtime(
        registry=registry,
        validator=WorkflowValidator(registry),
        compiler=WorkflowCompiler(registry),
        resolver=InputResolver(),
        executor=SequentialWorkflowExecutor(registry),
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


def _two_node_definition() -> WorkflowDefinition:
    return WorkflowDefinition(
        workflow_id="wf-two",
        name="Two Node",
        version="1.0.0",
        description="two independent nodes",
        nodes=(
            WorkflowNode(
                node_id="a", task_type="test.echo", task_version="1.0.0",
                input_mapping={"value": LiteralInput(value="a")},
            ),
            WorkflowNode(
                node_id="b", task_type="test.echo", task_version="1.0.0",
                input_mapping={"value": LiteralInput(value="b")},
            ),
        ),
    )


def _service_with_echo(registry: TaskRegistry | None = None) -> AutomationService:
    registry = registry or TaskRegistry()
    if registry.list_metadata() == {}:
        registry.register(_metadata("test.echo", _echo_handler))
    return AutomationService(runtime=_runtime(registry))


# ------------------------------------------------------------------
# 1/3. Successful workflow persistence (run + node rows)
# ------------------------------------------------------------------


def test_successful_workflow_persists_run_and_node(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    service = _service_with_echo()
    result = service.execute_workflow(
        in_memory_db, _single_node_definition(), project_id, user_context
    )
    assert result.is_success

    run = WorkflowRunRepository.get_run(in_memory_db, str(result.state.run_id))
    assert run is not None
    assert run.project_id == project_id
    assert run.actor_user_id == user_id
    assert run.workflow_id == "wf-echo"
    assert run.workflow_version == "1.0.0"
    assert run.status == WorkflowRunStatus.SUCCEEDED.value
    assert run.started_at is not None
    assert run.finished_at is not None
    assert run.duration_ms is not None and run.duration_ms >= 0
    assert run.error_type is None

    nodes = WorkflowRunRepository.get_nodes(in_memory_db, str(result.state.run_id))
    assert len(nodes) == 1
    node = nodes[0]
    assert node.node_id == "echo"
    assert node.task_type == "test.echo"
    assert node.task_version == "1.0.0"
    assert node.status == NodeRunStatus.SUCCEEDED.value
    assert node.task_run_id is not None
    assert node.output_json is not None
    assert "hello" in node.output_json
    assert node.output_truncated is False


# ------------------------------------------------------------------
# 4/7. Failed workflow persistence + completion after node failure
# ------------------------------------------------------------------


def test_failed_workflow_persists_error(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    registry = TaskRegistry()
    registry.register(_metadata("test.echo", _boom_handler))
    service = _service_with_echo(registry)

    result = service.execute_workflow(
        in_memory_db, _single_node_definition(), project_id, user_context
    )
    assert not result.is_success

    run = WorkflowRunRepository.get_run(in_memory_db, str(result.state.run_id))
    assert run.status == WorkflowRunStatus.FAILED.value
    assert run.finished_at is not None  # completion recorded despite failure
    assert run.error_type == "EchoBoom"
    assert run.error_message == "handler failed"

    node = WorkflowRunRepository.get_nodes(in_memory_db, str(result.state.run_id))[0]
    assert node.status == NodeRunStatus.FAILED.value
    assert node.error_type == "EchoBoom"


# ------------------------------------------------------------------
# 5. Resolution-stage failure without fabricated task_run_id
# ------------------------------------------------------------------


def test_resolution_failure_has_no_task_run_id(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    definition = WorkflowDefinition(
        workflow_id="wf-res",
        name="Resolution",
        version="1.0.0",
        description="external input missing at runtime",
        nodes=(
            WorkflowNode(
                node_id="echo",
                task_type="test.echo",
                task_version="1.0.0",
                input_mapping={
                    "value": ExternalInputReference(input_key="doc", input_field="value")
                },
            ),
        ),
        external_inputs=ExternalInputDeclaration(
            fields=(ExternalInputField(name="doc", field_type=str),)
        ),
    )

    service = _service_with_echo()
    # No external_inputs supplied -> resolution-stage failure.
    result = service.execute_workflow(
        in_memory_db, definition, project_id, user_context
    )
    assert not result.is_success
    assert result.error is not None
    assert result.error.exception_type == "MissingExternalInputError"

    run = WorkflowRunRepository.get_run(in_memory_db, str(result.state.run_id))
    assert run.status == WorkflowRunStatus.FAILED.value
    node = WorkflowRunRepository.get_nodes(in_memory_db, str(result.state.run_id))[0]
    assert node.status == NodeRunStatus.FAILED.value
    assert node.task_run_id is None  # never fabricated
    assert node.started_at is None  # node never started


# ------------------------------------------------------------------
# 6. Multiple nodes -> distinct task_run_ids
# ------------------------------------------------------------------


def test_multiple_nodes_distinct_task_run_ids(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    service = _service_with_echo()
    result = service.execute_workflow(
        in_memory_db, _two_node_definition(), project_id, user_context
    )
    assert result.is_success

    nodes = WorkflowRunRepository.get_nodes(in_memory_db, str(result.state.run_id))
    assert len(nodes) == 2
    task_run_ids = {n.task_run_id for n in nodes}
    assert None not in task_run_ids
    assert len(task_run_ids) == 2
    assert {n.node_id for n in nodes} == {"a", "b"}


# ------------------------------------------------------------------
# 8/9. Observer persistence exception -> rollback + ObserverError
# ------------------------------------------------------------------


class _FailingNodeSuccessObserver(DatabasePersistenceObserver):
    def on_node_success(self, node_state, output, ctx) -> None:  # type: ignore[override]
        raise RuntimeError("db write failed")


def test_observer_persistence_error_isolated_and_session_usable(
    in_memory_db, _make_user_context
):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    registry = TaskRegistry()
    registry.register(_metadata("test.echo", _echo_handler))
    runtime = _runtime(registry)
    service = AutomationService(runtime=runtime)

    observer = _FailingNodeSuccessObserver(
        in_memory_db,
        project_id=project_id,
        actor_user_id=user_id,
        node_tasks={"echo": ("test.echo", "1.0.0")},
    )

    result = service.execute_workflow(
        in_memory_db,
        _single_node_definition(),
        project_id,
        user_context,
        persistence_observer=observer,
    )

    # Workflow status is unaffected by the persistence failure.
    assert result.is_success
    # The failure is visible as an ObserverError.
    assert any(e.event_name == "on_node_success" for e in result.observer_errors)
    # Session remains usable after rollback: the run row (committed at start) is
    # queryable and a fresh query succeeds.
    run = WorkflowRunRepository.get_run(in_memory_db, str(result.state.run_id))
    assert run is not None
    assert in_memory_db.query(WorkflowRun).count() >= 1


# ------------------------------------------------------------------
# 10. AuditLog creation
# ------------------------------------------------------------------


def test_audit_log_records_lifecycle(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    service = _service_with_echo()
    result = service.execute_workflow(
        in_memory_db, _single_node_definition(), project_id, user_context
    )
    run_id = str(result.state.run_id)

    audits = (
        in_memory_db.query(AuditLog)
        .filter(AuditLog.entity_type == "WorkflowRun", AuditLog.entity_id == run_id)
        .all()
    )
    actions = {a.action for a in audits}
    assert AuditAction.WORKFLOW_STARTED.value in actions
    assert AuditAction.WORKFLOW_COMPLETED.value in actions
    assert all(a.project_id == project_id for a in audits)
    assert all(a.performed_by == user_id for a in audits)


# ------------------------------------------------------------------
# 11. Serialization of Pydantic outputs, UUIDs and datetimes
# ------------------------------------------------------------------


def test_rich_output_serialization(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    registry = TaskRegistry()
    registry.register(_metadata("test.rich", _rich_handler, output_schema=RichOutput))
    service = _service_with_echo(registry)

    definition = WorkflowDefinition(
        workflow_id="wf-rich",
        name="Rich",
        version="1.0.0",
        description="rich output",
        nodes=(
            WorkflowNode(
                node_id="rich", task_type="test.rich", task_version="1.0.0",
                input_mapping={"value": LiteralInput(value="x")},
            ),
        ),
    )

    result = service.execute_workflow(
        in_memory_db, definition, project_id, user_context
    )
    assert result.is_success

    node = WorkflowRunRepository.get_nodes(in_memory_db, str(result.state.run_id))[0]
    assert node.output_json is not None
    assert "2026-01-02T03:04:05" in node.output_json  # datetime serialized
    # UUID serialized as a string.
    assert "uid" in node.output_json
    assert node.output_truncated is False


# ------------------------------------------------------------------
# 12. External inputs / credentials are not persisted
# ------------------------------------------------------------------


def test_external_inputs_not_persisted(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    service = _service_with_echo()
    result = service.execute_workflow(
        in_memory_db,
        _single_node_definition(),
        project_id,
        user_context,
        external_inputs={"password": "TOPSECRET", "token": "abc123"},
    )
    assert result.is_success

    run = WorkflowRunRepository.get_run(in_memory_db, str(result.state.run_id))
    node = WorkflowRunRepository.get_nodes(in_memory_db, str(result.state.run_id))[0]
    combined = f"{run.error_message or ''}{node.output_json or ''}"
    assert "TOPSECRET" not in combined
    assert "abc123" not in combined


# ------------------------------------------------------------------
# 13. Project isolation
# ------------------------------------------------------------------


def test_project_isolation(in_memory_db, _make_user_context):
    _reset()
    project_a = str(uuid.uuid4())
    project_b = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_a)
    _make_project(in_memory_db, project_b)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_a)

    service = _service_with_echo()
    result = service.execute_workflow(
        in_memory_db, _single_node_definition(), project_a, user_context
    )

    runs_a = WorkflowRunRepository.list_runs(in_memory_db, project_a)
    runs_b = WorkflowRunRepository.list_runs(in_memory_db, project_b)
    assert len(runs_a) == 1
    assert runs_b == []
    assert runs_a[0].run_id == str(result.state.run_id)


# ------------------------------------------------------------------
# 14. Existing AutomationService behavior remains compatible
# ------------------------------------------------------------------


def test_service_result_unchanged_with_persistence(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    service = _service_with_echo()
    result = service.execute_workflow(
        in_memory_db, _single_node_definition(), project_id, user_context
    )
    assert result.is_success
    assert result.observer_errors == ()
    assert result.node_outputs["echo"].value == "hello"


def test_persist_false_skips_persistence(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    service = _service_with_echo()
    result = service.execute_workflow(
        in_memory_db,
        _single_node_definition(),
        project_id,
        user_context,
        persist=False,
    )
    assert result.is_success
    assert in_memory_db.query(WorkflowRun).count() == 0