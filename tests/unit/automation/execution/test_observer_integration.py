"""Integration tests for the lifecycle observer wired into the executor.

These tests exercise the *actual* executor behaviour (callback order,
identifiers, failure isolation and ``ExecutionResult.observer_errors``)
rather than merely checking that an observer object can call its own
methods.
"""

import uuid
from types import MappingProxyType

import pytest
from pydantic import BaseModel, Field

from iso_assistant.automation.contracts import ExecutionContext, TaskMetadata
from iso_assistant.automation.execution import (
    ExecutionResult,
    ObserverError,
    SequentialWorkflowExecutor,
)
from iso_assistant.automation.execution.state import (
    NodeRunStatus,
    WorkflowRunStatus,
)
from iso_assistant.automation.registry import TaskRegistry
from iso_assistant.automation.workflow import CompiledNode, CompiledPlan
from iso_assistant.automation.workflow.models import (
    LiteralInput,
    NodeOutputReference,
)

# ------------------------------------------------------------------
# Models / handlers / registry helpers
# ------------------------------------------------------------------


class ExtractInput(BaseModel):
    document_id: str = Field(...)


class ExtractOutput(BaseModel):
    document_id: str
    text: str


class AnalyzeInput(BaseModel):
    document_id: str
    text: str


class AnalyzeOutput(BaseModel):
    findings: list[str]
    risk_score: int


class HandlerBoom(RuntimeError):
    pass


handler_contexts: list[ExecutionContext] = []


def _reset() -> None:
    handler_contexts.clear()


def _extract_handler(context: ExecutionContext, inp: ExtractInput) -> ExtractOutput:
    handler_contexts.append(context)
    return ExtractOutput(document_id=inp.document_id, text="hello world")


def _analyze_handler(context: ExecutionContext, inp: AnalyzeInput) -> AnalyzeOutput:
    handler_contexts.append(context)
    return AnalyzeOutput(findings=["f"], risk_score=1)


def _boom_handler(context: ExecutionContext, inp: ExtractInput) -> ExtractOutput:
    handler_contexts.append(context)
    raise HandlerBoom("handler exploded")


def _wrong_type_handler(context: ExecutionContext, inp: ExtractInput) -> object:
    handler_contexts.append(context)
    return "not a model"


def _metadata(
    task_type: str,
    input_schema: type[BaseModel],
    output_schema: type[BaseModel],
    handler: object,
) -> TaskMetadata:
    return TaskMetadata(
        task_type=task_type,
        version="1.0.0",
        name=task_type,
        description=f"{task_type} task",
        input_schema=input_schema,
        output_schema=output_schema,
        required_permissions=[],
        handler=handler,  # type: ignore[arg-type]
    )


def _context() -> ExecutionContext:
    return ExecutionContext(
        run_id=uuid.uuid4(),
        task_run_id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
    )


def _single_node_plan(node_id: str = "extract", task_type: str = "extract") -> CompiledPlan:
    return CompiledPlan(
        workflow_id="wf-obs",
        version="1.0.0",
        nodes=(
            CompiledNode(
                node_id=node_id,
                task_type=task_type,
                task_version="1.0.0",
                input_mapping=MappingProxyType(
                    {"document_id": LiteralInput(value="doc-1")}
                ),
                dependencies=(),
            ),
        ),
    )


def _two_node_plan() -> CompiledPlan:
    return CompiledPlan(
        workflow_id="wf-obs-2",
        version="1.0.0",
        nodes=(
            CompiledNode(
                node_id="extract",
                task_type="extract",
                task_version="1.0.0",
                input_mapping=MappingProxyType(
                    {"document_id": LiteralInput(value="doc-1")}
                ),
                dependencies=(),
            ),
            CompiledNode(
                node_id="analyze",
                task_type="analyze",
                task_version="1.0.0",
                input_mapping=MappingProxyType(
                    {
                        "document_id": LiteralInput(value="doc-1"),
                        "text": LiteralInput(value="hello"),
                    }
                ),
                dependencies=("extract",),
            ),
        ),
    )


def _registry_with_extract(handler) -> TaskRegistry:
    registry = TaskRegistry()
    registry.register(_metadata("extract", ExtractInput, ExtractOutput, handler))
    return registry


def _registry_with_two_nodes(extract_handler, analyze_handler) -> TaskRegistry:
    registry = TaskRegistry()
    registry.register(_metadata("extract", ExtractInput, ExtractOutput, extract_handler))
    registry.register(_metadata("analyze", AnalyzeInput, AnalyzeOutput, analyze_handler))
    return registry


# ------------------------------------------------------------------
# Observers
# ------------------------------------------------------------------


class RecordingObserver:
    """Records the ordered lifecycle events and the identifiers observed."""

    def __init__(self) -> None:
        self.events: list[tuple] = []
        self.node_contexts: list[ExecutionContext] = []

    def on_workflow_start(self, state) -> None:
        self.events.append(("on_workflow_start", state.run_id, state.workflow_id))

    def on_node_start(self, node_state, ctx: ExecutionContext) -> None:
        self.events.append(("on_node_start", node_state.node_id, ctx.run_id, ctx.task_run_id))
        self.node_contexts.append(ctx)

    def on_node_success(self, node_state, output, ctx: ExecutionContext) -> None:
        self.events.append(
            ("on_node_success", node_state.node_id, ctx.run_id, ctx.task_run_id, output)
        )
        self.node_contexts.append(ctx)

    def on_node_failure(self, node_state, error, ctx, stage: str = "execution") -> None:
        self.events.append(
            (
                "on_node_failure",
                node_state.node_id,
                stage,
                ctx.task_run_id if ctx is not None else None,
                error.exception_type,
            )
        )

    def on_workflow_finish(self, result: ExecutionResult) -> None:
        self.events.append(("on_workflow_finish", result.state.run_id, result.state.status))


class FailingObserver:
    """Raises a distinct error for each configured event name."""

    def __init__(self, fail_events: set[str]) -> None:
        self.fail_events = fail_events
        self.calls: list[str] = []

    def _maybe_fail(self, name: str) -> None:
        self.calls.append(name)
        if name in self.fail_events:
            raise RuntimeError(f"observer boom in {name}")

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


def _observer_error_by_event(result: ExecutionResult, event_name: str) -> ObserverError:
    matches = [e for e in result.observer_errors if e.event_name == event_name]
    assert matches, f"no ObserverError for {event_name!r} in {result.observer_errors}"
    return matches[0]


# ------------------------------------------------------------------
# 1. Executor without an observer behaves exactly as before
# ------------------------------------------------------------------


def test_executor_without_observer_has_no_observer_errors():
    _reset()
    executor = SequentialWorkflowExecutor(_registry_with_extract(_extract_handler))
    result = executor.execute(_single_node_plan(), _context())

    assert result.is_success
    assert result.observer_errors == ()
    assert result.error is None


# ------------------------------------------------------------------
# 2. Correct callback order on success
# ------------------------------------------------------------------


def test_callback_order_on_success():
    _reset()
    observer = RecordingObserver()
    executor = SequentialWorkflowExecutor(
        _registry_with_two_nodes(_extract_handler, _analyze_handler),
        observer=observer,
    )

    result = executor.execute(_two_node_plan(), _context())

    assert result.is_success
    names = [e[0] for e in observer.events]
    assert names == [
        "on_workflow_start",
        "on_node_start",
        "on_node_success",
        "on_node_start",
        "on_node_success",
        "on_workflow_finish",
    ]
    # Node order matches execution order.
    node_starts = [e[1] for e in observer.events if e[0] == "on_node_start"]
    assert node_starts == ["extract", "analyze"]


# ------------------------------------------------------------------
# 3. Correct workflow and node identifiers
# ------------------------------------------------------------------


def test_workflow_and_node_identifiers():
    _reset()
    observer = RecordingObserver()
    executor = SequentialWorkflowExecutor(
        _registry_with_extract(_extract_handler), observer=observer
    )
    context = _context()

    executor.execute(_single_node_plan(), context)

    start = observer.events[0]
    assert start[0] == "on_workflow_start"
    assert start[1] == context.run_id
    assert start[2] == "wf-obs"

    node_start = next(e for e in observer.events if e[0] == "on_node_start")
    assert node_start[1] == "extract"
    assert node_start[2] == context.run_id

    finish = observer.events[-1]
    assert finish[0] == "on_workflow_finish"
    assert finish[1] == context.run_id
    assert finish[2] == WorkflowRunStatus.SUCCEEDED


# ------------------------------------------------------------------
# 4. task_run_id availability and uniqueness per node
# ------------------------------------------------------------------


def test_task_run_id_available_and_distinct_per_node():
    _reset()
    observer = RecordingObserver()
    executor = SequentialWorkflowExecutor(
        _registry_with_two_nodes(_extract_handler, _analyze_handler),
        observer=observer,
    )
    context = _context()

    executor.execute(_two_node_plan(), context)

    node_start_ids = [
        e[3] for e in observer.events if e[0] == "on_node_start"
    ]
    assert len(node_start_ids) == 2
    assert all(isinstance(i, uuid.UUID) for i in node_start_ids)
    assert node_start_ids[0] != node_start_ids[1]

    # The task_run_id observed by the observer matches the one the handler got.
    handler_task_ids = [ctx.task_run_id for ctx in handler_contexts]
    assert node_start_ids == handler_task_ids

    # Workflow-level start carries no task_run_id (only run_id is recorded).
    assert observer.events[0][0] == "on_workflow_start"
    assert len(observer.events[0]) == 3


# ------------------------------------------------------------------
# 5-9. Observer failures are isolated and reported
# ------------------------------------------------------------------


def test_observer_failure_on_workflow_start_isolated():
    _reset()
    observer = FailingObserver({"on_workflow_start"})
    executor = SequentialWorkflowExecutor(
        _registry_with_extract(_extract_handler), observer=observer
    )

    result = executor.execute(_single_node_plan(), _context())

    # Workflow still succeeds.
    assert result.is_success
    assert result.error is None
    err = _observer_error_by_event(result, "on_workflow_start")
    assert err.node_id is None
    assert err.exception_type == "RuntimeError"
    # Subsequent callbacks still ran.
    assert "on_workflow_finish" in observer.calls


def test_observer_failure_on_node_start_isolated():
    _reset()
    observer = FailingObserver({"on_node_start"})
    executor = SequentialWorkflowExecutor(
        _registry_with_extract(_extract_handler), observer=observer
    )

    result = executor.execute(_single_node_plan(), _context())

    assert result.is_success
    err = _observer_error_by_event(result, "on_node_start")
    assert err.node_id == "extract"
    # Handler still executed and succeeded.
    assert "extract" in result.node_outputs


def test_observer_failure_on_node_success_isolated():
    _reset()
    observer = FailingObserver({"on_node_success"})
    executor = SequentialWorkflowExecutor(
        _registry_with_extract(_extract_handler), observer=observer
    )

    result = executor.execute(_single_node_plan(), _context())

    assert result.is_success
    err = _observer_error_by_event(result, "on_node_success")
    assert err.node_id == "extract"


def test_observer_failure_on_node_failure_preserves_original_error():
    _reset()
    observer = FailingObserver({"on_node_failure"})
    executor = SequentialWorkflowExecutor(
        _registry_with_extract(_boom_handler), observer=observer
    )

    result = executor.execute(_single_node_plan(), _context())

    # Original workflow error is preserved and not replaced.
    assert not result.is_success
    assert result.status == WorkflowRunStatus.FAILED
    assert result.error is not None
    assert result.error.exception_type == "HandlerBoom"
    assert result.error.message == "handler exploded"
    assert result.error.node_id == "extract"
    # Observer error is reported separately.
    err = _observer_error_by_event(result, "on_node_failure")
    assert err.node_id == "extract"


def test_observer_failure_on_workflow_finish_still_reported():
    _reset()
    observer = FailingObserver({"on_workflow_finish"})
    executor = SequentialWorkflowExecutor(
        _registry_with_extract(_extract_handler), observer=observer
    )

    result = executor.execute(_single_node_plan(), _context())

    # Successful workflow stays successful even though finish failed.
    assert result.is_success
    assert result.status == WorkflowRunStatus.SUCCEEDED
    err = _observer_error_by_event(result, "on_workflow_finish")
    assert err.node_id is None
    assert err.exception_type == "RuntimeError"


def test_multiple_observer_failures_accumulate_including_finish():
    _reset()
    observer = FailingObserver({"on_workflow_start", "on_workflow_finish"})
    executor = SequentialWorkflowExecutor(
        _registry_with_extract(_extract_handler), observer=observer
    )

    result = executor.execute(_single_node_plan(), _context())

    events = {e.event_name for e in result.observer_errors}
    assert events == {"on_workflow_start", "on_workflow_finish"}
    # The finish error (raised last) is not lost.
    assert _observer_error_by_event(result, "on_workflow_finish") is not None


# ------------------------------------------------------------------
# 10. InputResolver failure -> stage="resolution", no fabricated context
# ------------------------------------------------------------------


def test_resolution_failure_reports_resolution_stage_without_context():
    _reset()
    observer = RecordingObserver()
    registry = TaskRegistry()
    registry.register(_metadata("analyze", AnalyzeInput, AnalyzeOutput, _analyze_handler))
    executor = SequentialWorkflowExecutor(registry, observer=observer)

    plan = CompiledPlan(
        workflow_id="wf-res",
        version="1.0.0",
        nodes=(
            CompiledNode(
                node_id="analyze",
                task_type="analyze",
                task_version="1.0.0",
                input_mapping=MappingProxyType(
                    {
                        "document_id": NodeOutputReference(
                            node_id="nonexistent", output_field="document_id"
                        ),
                        "text": LiteralInput(value="hello"),
                    }
                ),
                dependencies=(),
            ),
        ),
    )

    result = executor.execute(plan, _context())

    assert not result.is_success
    assert result.error is not None
    assert result.error.exception_type == "MissingNodeOutputError"
    # Node never started -> stays PENDING.
    assert result.state.node_state("analyze").status == NodeRunStatus.PENDING

    failure = next(e for e in observer.events if e[0] == "on_node_failure")
    assert failure[1] == "analyze"
    assert failure[2] == "resolution"
    # No fabricated task_run_id for resolution failures.
    assert failure[3] is None

    # on_node_start was never called for the failed node.
    assert all(e[0] != "on_node_start" for e in observer.events)


# ------------------------------------------------------------------
# 11. Handler / output validation failure -> stage="execution"
# ------------------------------------------------------------------


def test_handler_failure_reports_execution_stage():
    _reset()
    observer = RecordingObserver()
    executor = SequentialWorkflowExecutor(
        _registry_with_extract(_boom_handler), observer=observer
    )

    result = executor.execute(_single_node_plan(), _context())

    assert not result.is_success
    failure = next(e for e in observer.events if e[0] == "on_node_failure")
    assert failure[1] == "extract"
    assert failure[2] == "execution"
    assert failure[3] is not None  # task_run_id present (node was RUNNING)
    assert failure[4] == "HandlerBoom"
    assert result.state.node_state("extract").status == NodeRunStatus.FAILED


def test_output_validation_failure_reports_execution_stage():
    _reset()
    observer = RecordingObserver()
    executor = SequentialWorkflowExecutor(
        _registry_with_extract(_wrong_type_handler), observer=observer
    )

    result = executor.execute(_single_node_plan(), _context())

    assert not result.is_success
    assert result.error is not None
    assert result.error.exception_type == "TypeError"
    failure = next(e for e in observer.events if e[0] == "on_node_failure")
    assert failure[2] == "execution"
    assert failure[4] == "TypeError"
    # Failed node output is not stored.
    assert "extract" not in result.node_outputs


# ------------------------------------------------------------------
# 12/13. Original errors preserved + observer errors returned together
# ------------------------------------------------------------------


def test_original_error_and_observer_errors_coexist():
    _reset()
    observer = FailingObserver({"on_node_failure", "on_workflow_finish"})
    executor = SequentialWorkflowExecutor(
        _registry_with_extract(_boom_handler), observer=observer
    )

    result = executor.execute(_single_node_plan(), _context())

    # Workflow error preserved.
    assert result.error is not None
    assert result.error.exception_type == "HandlerBoom"
    # Observer errors returned alongside.
    events = {e.event_name for e in result.observer_errors}
    assert events == {"on_node_failure", "on_workflow_finish"}


# ------------------------------------------------------------------
# 14. ExecutionResult backward compatibility
# ------------------------------------------------------------------


def test_execution_result_observer_errors_default_empty():
    _reset()
    executor = SequentialWorkflowExecutor(_registry_with_extract(_extract_handler))
    result = executor.execute(_single_node_plan(), _context())

    # Field exists and defaults to an immutable empty tuple.
    assert result.observer_errors == ()
    assert isinstance(result.observer_errors, tuple)


def test_execution_result_observer_errors_is_immutable_tuple():
    _reset()
    observer = FailingObserver({"on_workflow_start"})
    executor = SequentialWorkflowExecutor(
        _registry_with_extract(_extract_handler), observer=observer
    )
    result = executor.execute(_single_node_plan(), _context())

    assert isinstance(result.observer_errors, tuple)
    with pytest.raises(TypeError):
        result.observer_errors[0] = None  # type: ignore[index]