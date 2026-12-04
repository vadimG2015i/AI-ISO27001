"""Runtime state model tests for workflow execution."""

import dataclasses
import uuid
from datetime import UTC, datetime, timedelta, timezone

import pytest

from iso_assistant.automation.contracts import ExecutionContext
from iso_assistant.automation.execution import (
    ExecutionErrorInfo,
    ExecutionResult,
    InvalidExecutionStateTransitionError,
    NodeExecutionState,
    NodeRunStatus,
    WorkflowExecutionState,
    WorkflowRunStatus,
)
from iso_assistant.automation.workflow import CompiledNode, CompiledPlan


def _plan() -> CompiledPlan:
    return CompiledPlan(
        workflow_id="wf-42",
        version="2.1.0",
        nodes=(
            CompiledNode(
                node_id="extract",
                task_type="extract",
                task_version="1.0.0",
                input_mapping={},
                dependencies=(),
            ),
            CompiledNode(
                node_id="analyze",
                task_type="analyze",
                task_version="1.0.0",
                input_mapping={},
                dependencies=("extract",),
            ),
        ),
    )


def _run_id() -> uuid.UUID:
    return uuid.uuid4()


# ------------------------------------------------------------------
# Enums
# ------------------------------------------------------------------

def test_workflow_run_status_values():
    assert WorkflowRunStatus.PENDING == "pending"
    assert WorkflowRunStatus.RUNNING == "running"
    assert WorkflowRunStatus.SUCCEEDED == "succeeded"
    assert WorkflowRunStatus.FAILED == "failed"


def test_node_run_status_values():
    assert NodeRunStatus.PENDING == "pending"
    assert NodeRunStatus.RUNNING == "running"
    assert NodeRunStatus.SUCCEEDED == "succeeded"
    assert NodeRunStatus.FAILED == "failed"
    assert NodeRunStatus.SKIPPED == "skipped"


# ------------------------------------------------------------------
# NodeExecutionState
# ------------------------------------------------------------------

def test_node_execution_state_defaults():
    state = NodeExecutionState(node_id="extract")
    assert state.node_id == "extract"
    assert state.status == NodeRunStatus.PENDING
    assert state.started_at is None
    assert state.finished_at is None
    assert state.error is None


def test_node_execution_state_is_frozen():
    state = NodeExecutionState(node_id="extract")
    with pytest.raises(dataclasses.FrozenInstanceError):
        state.status = NodeRunStatus.RUNNING  # type: ignore[misc]


def test_node_execution_state_equality():
    a = NodeExecutionState(node_id="extract", status=NodeRunStatus.SUCCEEDED)
    b = NodeExecutionState(node_id="extract", status=NodeRunStatus.SUCCEEDED)
    assert a == b


def test_node_execution_state_naive_started_at_rejected():
    with pytest.raises(ValueError, match="timezone-aware"):
        NodeExecutionState(
            node_id="extract",
            started_at=datetime(2026, 1, 1, 12, 0, 0),
        )


def test_node_execution_state_naive_finished_at_rejected():
    with pytest.raises(ValueError, match="timezone-aware"):
        NodeExecutionState(
            node_id="extract",
            finished_at=datetime(2026, 1, 1, 12, 0, 0),
        )


def test_node_execution_state_aware_started_at_normalized_to_utc():
    offset_tz = timezone(timedelta(hours=5))
    aware = datetime(2026, 1, 1, 12, 0, 0, tzinfo=offset_tz)
    state = NodeExecutionState(node_id="extract", started_at=aware)
    assert state.started_at == datetime(2026, 1, 1, 7, 0, 0, tzinfo=UTC)


def test_node_execution_state_aware_finished_at_normalized_to_utc():
    offset_tz = timezone(timedelta(hours=-3))
    aware = datetime(2026, 1, 1, 15, 0, 0, tzinfo=offset_tz)
    state = NodeExecutionState(node_id="extract", finished_at=aware)
    assert state.finished_at == datetime(2026, 1, 1, 18, 0, 0, tzinfo=UTC)


def test_node_execution_state_none_timestamps_stay_none():
    state = NodeExecutionState(
        node_id="extract", started_at=None, finished_at=None
    )
    assert state.started_at is None
    assert state.finished_at is None


# ------------------------------------------------------------------
# WorkflowExecutionState.from_plan
# ------------------------------------------------------------------

def test_from_plan_creates_all_nodes_pending():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id())
    assert state.workflow_id == "wf-42"
    assert state.workflow_version == "2.1.0"
    assert state.status == WorkflowRunStatus.PENDING
    assert state.execution_order == ("extract", "analyze")
    assert set(state.nodes.keys()) == {"extract", "analyze"}
    assert state.created_at is not None
    assert state.created_at.tzinfo is not None
    for node_state in state.nodes.values():
        assert node_state.status == NodeRunStatus.PENDING


def test_from_plan_accepts_string_run_id():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, "00000000-0000-0000-0000-000000000001")
    assert state.run_id == uuid.UUID("00000000-0000-0000-0000-000000000001")


def test_from_plan_is_independent_of_plan():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id())
    assert state.nodes is not plan.nodes


def test_node_state_returns_tracked_state():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id())
    assert state.node_state("extract").status == NodeRunStatus.PENDING


def test_node_state_unknown_node_raises_key_error():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id())
    with pytest.raises(KeyError):
        state.node_state("missing")


# ------------------------------------------------------------------
# Immutability
# ------------------------------------------------------------------

def test_workflow_execution_state_is_frozen():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id())
    with pytest.raises(dataclasses.FrozenInstanceError):
        state.status = WorkflowRunStatus.RUNNING  # type: ignore[misc]


def test_direct_construction_copies_nodes_mapping():
    node_state = NodeExecutionState(node_id="n1")
    original: dict[str, NodeExecutionState] = {"n1": node_state}
    state = WorkflowExecutionState(
        run_id=_run_id(),
        workflow_id="wf",
        workflow_version="1.0.0",
        nodes=original,
    )
    # Mutating the original dict must not affect the state.
    original["n2"] = NodeExecutionState(node_id="n2")
    assert "n2" not in state.nodes
    assert len(state.nodes) == 1


def test_direct_construction_validates_key_matches_node_id():
    with pytest.raises(ValueError, match="does not match node_id"):
        WorkflowExecutionState(
            run_id=_run_id(),
            workflow_id="wf",
            workflow_version="1.0.0",
            nodes={"wrong_key": NodeExecutionState(node_id="n1")},
        )


def test_direct_creation_sets_created_at():
    state = WorkflowExecutionState(
        run_id=_run_id(),
        workflow_id="wf",
        workflow_version="1.0.0",
    )
    assert state.created_at is not None
    assert state.created_at.tzinfo is not None


def test_direct_construction_copies_execution_order():
    original: list[str] = ["extract", "analyze"]
    state = WorkflowExecutionState(
        run_id=_run_id(),
        workflow_id="wf",
        workflow_version="1.0.0",
        execution_order=original,
    )
    assert isinstance(state.execution_order, tuple)
    assert state.execution_order == ("extract", "analyze")
    # Mutating the original list must not affect the state.
    original.append("report")
    assert state.execution_order == ("extract", "analyze")
    assert len(state.execution_order) == 2


def test_original_state_unchanged_after_transition():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id())
    updated = state.start()
    assert updated is not state
    assert state.status == WorkflowRunStatus.PENDING
    assert state.started_at is None


# ------------------------------------------------------------------
# Workflow-level transitions
# ------------------------------------------------------------------

def test_start_workflow_transitions_pending_to_running():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id())
    started = datetime.now(UTC)
    updated = state.start(at=started)
    assert updated.status == WorkflowRunStatus.RUNNING
    assert updated.started_at == started
    assert state.status == WorkflowRunStatus.PENDING


def test_start_workflow_twice_raises():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id()).start()
    with pytest.raises(InvalidExecutionStateTransitionError) as exc:
        state.start()
    assert exc.value.operation == "start"
    assert exc.value.current_state == WorkflowRunStatus.RUNNING.value


def test_start_workflow_from_terminal_raises():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id()).start()
    state = state.start_node("extract")
    state = state.complete_node("extract")
    state = state.start_node("analyze")
    state = state.complete_node("analyze")
    state = state.complete()
    with pytest.raises(InvalidExecutionStateTransitionError):
        state.start()


def test_complete_workflow_transitions_running_to_succeeded():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id())
    state = state.start()
    state = state.start_node("extract")
    state = state.complete_node("extract")
    state = state.start_node("analyze")
    state = state.complete_node("analyze")
    finished = datetime.now(UTC)
    updated = state.complete(at=finished)
    assert updated.status == WorkflowRunStatus.SUCCEEDED
    assert updated.finished_at == finished


def test_complete_workflow_not_running_raises():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id())
    with pytest.raises(InvalidExecutionStateTransitionError) as exc:
        state.complete()
    assert exc.value.operation == "complete"
    assert exc.value.current_state == WorkflowRunStatus.PENDING.value


def test_complete_workflow_with_pending_nodes_raises():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id()).start()
    # extract is still PENDING
    with pytest.raises(InvalidExecutionStateTransitionError) as exc:
        state.complete()
    assert exc.value.operation == "complete"


def test_complete_workflow_with_running_nodes_raises():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id()).start()
    state = state.start_node("extract")
    # extract is RUNNING, analyze is PENDING
    with pytest.raises(InvalidExecutionStateTransitionError) as exc:
        state.complete()
    assert exc.value.operation == "complete"


def test_complete_workflow_with_failed_nodes_raises():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id()).start()
    state = state.start_node("extract")
    state = state.fail_node("extract", error="crashed")
    # extract is FAILED
    with pytest.raises(InvalidExecutionStateTransitionError) as exc:
        state.complete()
    assert exc.value.operation == "complete"


def test_complete_workflow_with_skipped_nodes_raises():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id()).start()
    state = state.skip_node("analyze")
    # analyze is SKIPPED
    with pytest.raises(InvalidExecutionStateTransitionError) as exc:
        state.complete()
    assert exc.value.operation == "complete"


def test_complete_workflow_all_nodes_succeeded():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id())
    state = state.start()
    state = state.start_node("extract")
    state = state.complete_node("extract")
    state = state.start_node("analyze")
    state = state.complete_node("analyze")
    updated = state.complete()
    assert updated.status == WorkflowRunStatus.SUCCEEDED
    assert updated.finished_at is not None


def test_complete_workflow_from_terminal_raises():
    plan = _plan()
    state = (
        WorkflowExecutionState.from_plan(plan, _run_id())
        .start()
        .start_node("extract")
        .complete_node("extract")
        .start_node("analyze")
        .complete_node("analyze")
        .complete()
    )
    with pytest.raises(InvalidExecutionStateTransitionError):
        state.complete()


def test_fail_workflow_transitions_running_to_failed():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id()).start()
    updated = state.fail(error="boom")
    assert updated.status == WorkflowRunStatus.FAILED
    assert updated.error == "boom"
    assert updated.finished_at is not None


def test_fail_workflow_from_pending_raises():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id())
    with pytest.raises(InvalidExecutionStateTransitionError) as exc:
        state.fail(error="aborted")
    assert exc.value.operation == "fail"
    assert exc.value.current_state == WorkflowRunStatus.PENDING.value


def test_fail_workflow_from_terminal_raises():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id()).start()
    state = state.fail(error="boom")
    with pytest.raises(InvalidExecutionStateTransitionError) as exc:
        state.fail(error="again")
    assert exc.value.operation == "fail"
    assert exc.value.current_state == WorkflowRunStatus.FAILED.value


# ------------------------------------------------------------------
# Node-level transitions
# ------------------------------------------------------------------

def test_start_node_while_workflow_pending_raises():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id())
    with pytest.raises(InvalidExecutionStateTransitionError) as exc:
        state.start_node("extract")
    assert exc.value.operation == "start_node"
    assert exc.value.current_state == WorkflowRunStatus.PENDING.value


def test_start_node_after_workflow_succeeded_raises():
    plan = _plan()
    state = (
        WorkflowExecutionState.from_plan(plan, _run_id())
        .start()
        .start_node("extract")
        .complete_node("extract")
        .start_node("analyze")
        .complete_node("analyze")
        .complete()
    )
    with pytest.raises(InvalidExecutionStateTransitionError):
        state.start_node("extract")


def test_start_node_after_workflow_failed_raises():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id()).start()
    state = state.fail(error="boom")
    with pytest.raises(InvalidExecutionStateTransitionError):
        state.start_node("extract")


def test_start_node_transitions_pending_to_running():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id()).start()
    started = datetime.now(UTC)
    updated = state.start_node("extract", at=started)
    node = updated.node_state("extract")
    assert node.status == NodeRunStatus.RUNNING
    assert node.started_at == started
    assert updated.node_state("analyze").status == NodeRunStatus.PENDING
    assert state.node_state("extract").status == NodeRunStatus.PENDING


def test_start_node_not_pending_raises():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id()).start()
    state = state.start_node("extract")
    with pytest.raises(InvalidExecutionStateTransitionError) as exc:
        state.start_node("extract")
    assert exc.value.operation == "start_node"
    assert exc.value.current_state == NodeRunStatus.RUNNING.value


def test_complete_node_transitions_running_to_succeeded():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id()).start()
    state = state.start_node("extract")
    finished = datetime.now(UTC)
    updated = state.complete_node("extract", at=finished)
    node = updated.node_state("extract")
    assert node.status == NodeRunStatus.SUCCEEDED
    assert node.finished_at == finished


def test_complete_node_not_running_raises():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id()).start()
    with pytest.raises(InvalidExecutionStateTransitionError) as exc:
        state.complete_node("extract")
    assert exc.value.operation == "complete_node"
    assert exc.value.current_state == NodeRunStatus.PENDING.value


def test_complete_node_after_workflow_complete_raises():
    plan = _plan()
    state = (
        WorkflowExecutionState.from_plan(plan, _run_id())
        .start()
        .start_node("extract")
        .complete_node("extract")
        .start_node("analyze")
        .complete_node("analyze")
        .complete()
    )
    with pytest.raises(InvalidExecutionStateTransitionError):
        state.complete_node("extract")


def test_fail_node_transitions_running_to_failed():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id()).start()
    state = state.start_node("extract")
    updated = state.fail_node("extract", error="task crashed")
    node = updated.node_state("extract")
    assert node.status == NodeRunStatus.FAILED
    assert node.error == "task crashed"
    assert node.finished_at is not None


def test_fail_node_from_pending_raises():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id()).start()
    with pytest.raises(InvalidExecutionStateTransitionError) as exc:
        state.fail_node("extract", error="never started")
    assert exc.value.operation == "fail_node"
    assert exc.value.current_state == NodeRunStatus.PENDING.value


def test_fail_node_after_workflow_failed_raises():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id()).start()
    state = state.fail(error="boom")
    with pytest.raises(InvalidExecutionStateTransitionError):
        state.fail_node("extract", error="too late")


def test_skip_node_transitions_pending_to_skipped():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id()).start()
    finished = datetime.now(UTC)
    updated = state.skip_node("analyze", at=finished)
    assert updated.node_state("analyze").status == NodeRunStatus.SKIPPED
    assert updated.node_state("analyze").finished_at == finished


def test_skip_node_not_pending_raises():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id()).start()
    state = state.skip_node("analyze")
    with pytest.raises(InvalidExecutionStateTransitionError) as exc:
        state.skip_node("analyze")
    assert exc.value.operation == "skip_node"
    assert exc.value.current_state == NodeRunStatus.SKIPPED.value


# ------------------------------------------------------------------
# Timestamps
# ------------------------------------------------------------------

def test_start_without_timestamp_uses_utc_now():
    plan = _plan()
    before = datetime.now(UTC)
    updated = WorkflowExecutionState.from_plan(plan, _run_id()).start()
    after = datetime.now(UTC)
    assert updated.started_at is not None
    assert updated.started_at.tzinfo is not None
    assert before <= updated.started_at <= after


def test_timestamp_must_be_timezone_aware():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id())
    naive = datetime(2026, 1, 1, 12, 0, 0)
    with pytest.raises(ValueError, match="timezone-aware"):
        state.start(at=naive)


def test_aware_timestamp_normalized_to_utc():
    plan = _plan()
    # UTC+5 offset
    offset_tz = timezone(timedelta(hours=5))
    aware = datetime(2026, 1, 1, 12, 0, 0, tzinfo=offset_tz)
    # 12:00 UTC+5 = 07:00 UTC
    state = WorkflowExecutionState.from_plan(plan, _run_id()).start(at=aware)
    expected = datetime(2026, 1, 1, 7, 0, 0, tzinfo=UTC)
    assert state.started_at == expected


def test_created_at_is_utc():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id())
    assert state.created_at is not None
    assert state.created_at.tzinfo is not None


def test_finished_at_set_on_complete():
    plan = _plan()
    state = (
        WorkflowExecutionState.from_plan(plan, _run_id())
        .start()
        .start_node("extract")
        .complete_node("extract")
        .start_node("analyze")
        .complete_node("analyze")
        .complete()
    )
    assert state.finished_at is not None
    assert state.finished_at.tzinfo is not None


def test_finished_at_set_on_fail():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id()).start()
    state = state.fail(error="boom")
    assert state.finished_at is not None
    assert state.finished_at.tzinfo is not None


def test_workflow_execution_state_naive_created_at_rejected():
    with pytest.raises(ValueError, match="timezone-aware"):
        WorkflowExecutionState(
            run_id=_run_id(),
            workflow_id="wf",
            workflow_version="1.0.0",
            created_at=datetime(2026, 1, 1, 12, 0, 0),
        )


def test_workflow_execution_state_naive_started_at_rejected():
    with pytest.raises(ValueError, match="timezone-aware"):
        WorkflowExecutionState(
            run_id=_run_id(),
            workflow_id="wf",
            workflow_version="1.0.0",
            started_at=datetime(2026, 1, 1, 12, 0, 0),
        )


def test_workflow_execution_state_naive_finished_at_rejected():
    with pytest.raises(ValueError, match="timezone-aware"):
        WorkflowExecutionState(
            run_id=_run_id(),
            workflow_id="wf",
            workflow_version="1.0.0",
            finished_at=datetime(2026, 1, 1, 12, 0, 0),
        )


def test_workflow_execution_state_aware_created_at_normalized_to_utc():
    offset_tz = timezone(timedelta(hours=5))
    aware = datetime(2026, 1, 1, 12, 0, 0, tzinfo=offset_tz)
    state = WorkflowExecutionState(
        run_id=_run_id(),
        workflow_id="wf",
        workflow_version="1.0.0",
        created_at=aware,
    )
    assert state.created_at == datetime(2026, 1, 1, 7, 0, 0, tzinfo=UTC)


def test_workflow_execution_state_aware_started_at_normalized_to_utc():
    offset_tz = timezone(timedelta(hours=-3))
    aware = datetime(2026, 1, 1, 15, 0, 0, tzinfo=offset_tz)
    state = WorkflowExecutionState(
        run_id=_run_id(),
        workflow_id="wf",
        workflow_version="1.0.0",
        started_at=aware,
    )
    assert state.started_at == datetime(2026, 1, 1, 18, 0, 0, tzinfo=UTC)


def test_workflow_execution_state_created_at_none_initialized_to_utc():
    state = WorkflowExecutionState(
        run_id=_run_id(),
        workflow_id="wf",
        workflow_version="1.0.0",
        created_at=None,
    )
    assert state.created_at is not None
    assert state.created_at.tzinfo is not None


# ------------------------------------------------------------------
# Error class
# ------------------------------------------------------------------

def test_invalid_execution_state_transition_error_inheritance():
    assert issubclass(InvalidExecutionStateTransitionError, Exception)
    from iso_assistant.automation.errors import AutomationError
    assert issubclass(InvalidExecutionStateTransitionError, AutomationError)


def test_invalid_execution_state_transition_error_attributes():
    exc = InvalidExecutionStateTransitionError(
        operation="start_node",
        current_state="running",
        reason="node already running",
    )
    assert exc.operation == "start_node"
    assert exc.current_state == "running"
    assert exc.reason == "node already running"
    assert "start_node" in str(exc)
    assert "running" in str(exc)


# ------------------------------------------------------------------
# build_context reuses ExecutionContext
# ------------------------------------------------------------------

def test_build_context_returns_execution_context():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id())
    project_id = uuid.uuid4()
    actor_user_id = uuid.uuid4()
    ctx = state.build_context(
        run_id=state.run_id,
        project_id=project_id,
        actor_user_id=actor_user_id,
    )
    assert isinstance(ctx, ExecutionContext)
    assert ctx.run_id == state.run_id
    assert ctx.project_id == project_id
    assert ctx.actor_user_id == actor_user_id
    assert ctx.task_run_id is not None
    assert ctx.correlation_id is None


def test_build_context_with_correlation_id():
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id())
    correlation_id = uuid.uuid4()
    ctx = state.build_context(
        run_id=state.run_id,
        project_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
        correlation_id=correlation_id,
    )
    assert ctx.correlation_id == correlation_id


# ------------------------------------------------------------------
# ExecutionResult contract invariants
# ------------------------------------------------------------------

def _succeeded_state() -> WorkflowExecutionState:
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id())
    state = state.start()
    state = state.start_node("extract")
    state = state.complete_node("extract")
    state = state.start_node("analyze")
    state = state.complete_node("analyze")
    return state.complete()


def _failed_state_with_pending_node() -> WorkflowExecutionState:
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id())
    state = state.start()
    return state.fail(error="aborted before node start")


def _partial_failed_state() -> WorkflowExecutionState:
    plan = _plan()
    state = WorkflowExecutionState.from_plan(plan, _run_id())
    state = state.start()
    state = state.start_node("extract")
    state = state.complete_node("extract")
    state = state.start_node("analyze")
    state = state.fail_node("analyze", error="handler crashed")
    return state.fail(error="handler crashed")


def _pending_state() -> WorkflowExecutionState:
    return WorkflowExecutionState.from_plan(_plan(), _run_id())


def _running_state() -> WorkflowExecutionState:
    return WorkflowExecutionState.from_plan(_plan(), _run_id()).start()


class DummyOutput:
    pass


# Invariant 1 & 2: accepted constructions

def test_execution_result_succeeded_no_error_accepted():
    result = ExecutionResult(
        state=_succeeded_state(),
        node_outputs={
            "extract": DummyOutput(),
            "analyze": DummyOutput(),
        },
        error=None,
    )
    assert result.is_success
    assert result.error is None


def test_execution_result_failed_with_error_accepted():
    result = ExecutionResult(
        state=_failed_state_with_pending_node(),
        node_outputs={},
        error=ExecutionErrorInfo(
            exception_type="RuntimeError", message="boom", node_id=None
        ),
    )
    assert not result.is_success
    assert result.error is not None


def test_execution_result_partial_failed_with_outputs_accepted():
    result = ExecutionResult(
        state=_partial_failed_state(),
        node_outputs={"extract": DummyOutput()},
        error=ExecutionErrorInfo(
            exception_type="HandlerError", message="handler crashed", node_id="analyze"
        ),
    )
    assert not result.is_success
    assert result.state.status == WorkflowRunStatus.FAILED
    assert result.error is not None
    assert "extract" in result.node_outputs
    assert "analyze" not in result.node_outputs


def test_execution_result_empty_successful_accepted():
    plan = CompiledPlan(
        workflow_id="wf-empty",
        version="1.0.0",
        nodes=(),
    )
    state = WorkflowExecutionState.from_plan(plan, _run_id()).start().complete()
    result = ExecutionResult(
        state=state,
        node_outputs={},
        error=None,
    )
    assert result.is_success
    assert result.error is None
    assert len(result.node_outputs) == 0


# Invariant 1 violation: SUCCEEDED state + error → rejected

def test_execution_result_succeeded_with_error_rejected():
    with pytest.raises(ValueError, match="error=None"):
        ExecutionResult(
            state=_succeeded_state(),
            node_outputs={
                "extract": DummyOutput(),
                "analyze": DummyOutput(),
            },
            error=ExecutionErrorInfo(
                exception_type="RuntimeError", message="boom", node_id=None
            ),
        )


# Invariant 2 violation: FAILED state + no error → rejected

def test_execution_result_failed_without_error_rejected():
    with pytest.raises(ValueError, match="non-None error"):
        ExecutionResult(
            state=_failed_state_with_pending_node(),
            node_outputs={},
            error=None,
        )


# Invariant 3 violation: output for PENDING node → rejected

def test_execution_result_output_for_pending_node_rejected():
    state = _failed_state_with_pending_node()
    # Both nodes are PENDING in this state
    with pytest.raises(ValueError, match="has not reached SUCCEEDED"):
        ExecutionResult(
            state=state,
            node_outputs={"extract": DummyOutput()},
            error=ExecutionErrorInfo(
                exception_type="RuntimeError", message="boom", node_id="extract"
            ),
        )


# Invariant 3 violation: output for FAILED node → rejected

def test_execution_result_output_for_failed_node_rejected():
    state = _partial_failed_state()
    # "analyze" is FAILED in this state
    with pytest.raises(ValueError, match="has not reached SUCCEEDED"):
        ExecutionResult(
            state=state,
            node_outputs={"analyze": DummyOutput()},
            error=ExecutionErrorInfo(
                exception_type="HandlerError",
                message="handler crashed",
                node_id="analyze",
            ),
        )


# Invariant 4 violation: SUCCEEDED state missing output for SUCCEEDED node

def test_execution_result_succeeded_missing_output_rejected():
    with pytest.raises(ValueError, match="all SUCCEEDED nodes"):
        ExecutionResult(
            state=_succeeded_state(),
            node_outputs={"extract": DummyOutput()},  # missing "analyze"
            error=None,
        )


# Reject non-terminal workflow states

def test_execution_result_pending_rejected():
    with pytest.raises(ValueError, match="PENDING"):
        ExecutionResult(
            state=_pending_state(),
            node_outputs={},
            error=None,
        )


def test_execution_result_running_rejected():
    with pytest.raises(ValueError, match="RUNNING"):
        ExecutionResult(
            state=_running_state(),
            node_outputs={},
            error=None,
        )


# FAILED workflow: every SUCCEEDED node must have an output

def test_execution_result_failed_missing_succeeded_node_output_rejected():
    state = _partial_failed_state()  # "extract" SUCCEEDED, "analyze" FAILED
    with pytest.raises(ValueError, match="missing outputs for SUCCEEDED"):
        ExecutionResult(
            state=state,
            node_outputs={},  # missing output for SUCCEEDED "extract"
            error=ExecutionErrorInfo(
                exception_type="HandlerError",
                message="handler crashed",
                node_id="analyze",
            ),
        )


def test_execution_result_failed_all_outputs_accepted():
    state = _partial_failed_state()  # "extract" SUCCEEDED
    result = ExecutionResult(
        state=state,
        node_outputs={"extract": DummyOutput()},
        error=ExecutionErrorInfo(
            exception_type="HandlerError",
            message="handler crashed",
            node_id="analyze",
        ),
    )
    assert not result.is_success
    assert result.state.status == WorkflowRunStatus.FAILED
    assert result.error is not None
    assert "extract" in result.node_outputs


def test_execution_result_failed_partial_outputs_missing_success_node_rejected():
    plan = CompiledPlan(
        workflow_id="wf-partial",
        version="1.0.0",
        nodes=(
            CompiledNode(
                node_id="n1",
                task_type="t",
                task_version="1.0.0",
                input_mapping={},
                dependencies=(),
            ),
            CompiledNode(
                node_id="n2",
                task_type="t",
                task_version="1.0.0",
                input_mapping={},
                dependencies=("n1",),
            ),
        ),
    )
    state = WorkflowExecutionState.from_plan(plan, _run_id()).start()
    state = state.start_node("n1")
    state = state.complete_node("n1")
    state = state.start_node("n2")
    state = state.fail_node("n2", error="boom")
    state = state.fail(error="boom")
    # "n1" is SUCCEEDED but has no output
    with pytest.raises(ValueError, match="missing outputs for SUCCEEDED"):
        ExecutionResult(
            state=state,
            node_outputs={},
            error=ExecutionErrorInfo(
                exception_type="HandlerError", message="boom", node_id="n2"
            ),
        )


# Unknown output node ID rejected

def test_execution_result_output_for_unknown_node_rejected():
    state = _partial_failed_state()
    with pytest.raises(ValueError, match="has not reached SUCCEEDED"):
        ExecutionResult(
            state=state,
            node_outputs={"unknown-node": DummyOutput()},
            error=ExecutionErrorInfo(
                exception_type="HandlerError",
                message="handler crashed",
                node_id="analyze",
            ),
        )
