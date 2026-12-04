"""Sequential workflow executor tests."""

import uuid
from types import MappingProxyType

import pytest
from pydantic import BaseModel, Field

from iso_assistant.automation.contracts import ExecutionContext, TaskMetadata
from iso_assistant.automation.errors import UnknownTaskError
from iso_assistant.automation.execution import (
    ExecutionResult,
    MissingNodeOutputError,
    SequentialWorkflowExecutor,
)
from iso_assistant.automation.execution.state import (
    NodeRunStatus,
    WorkflowExecutionState,
    WorkflowRunStatus,
)
from iso_assistant.automation.registry import TaskRegistry
from iso_assistant.automation.workflow import CompiledNode, CompiledPlan
from iso_assistant.automation.workflow.models import (
    ExternalInputReference,
    LiteralInput,
    NodeOutputReference,
)

# ------------------------------------------------------------------
# Fixtures: models, handlers, registry, plan
# ------------------------------------------------------------------

class ExtractInput(BaseModel):
    document_id: str = Field(...)


class ExtractOutput(BaseModel):
    document_id: str
    text: str


class AnalyzeInput(BaseModel):
    document_id: str
    text: str
    threshold: int = Field(10)


class AnalyzeOutput(BaseModel):
    findings: list[str]
    risk_score: int


captured_inputs: list[BaseModel] = []
handler_call_order: list[str] = []
handler_exception: Exception | None = None


def _reset_capture() -> None:
    captured_inputs.clear()
    handler_call_order.clear()
    captured_external_inputs.clear()


def _extract_handler(context: ExecutionContext, inp: ExtractInput) -> ExtractOutput:
    captured_inputs.append(inp)
    handler_call_order.append("extract")
    if handler_exception is not None:
        raise handler_exception
    return ExtractOutput(document_id=inp.document_id, text="hello world")


def _analyze_handler(context: ExecutionContext, inp: AnalyzeInput) -> AnalyzeOutput:
    captured_inputs.append(inp)
    handler_call_order.append("analyze")
    if handler_exception is not None:
        raise handler_exception
    return AnalyzeOutput(
        findings=[f"finding for {inp.document_id}"], risk_score=inp.threshold
    )


def _wrong_type_handler(
    context: ExecutionContext, inp: ExtractInput
) -> object:
    captured_inputs.append(inp)
    handler_call_order.append("wrong_type")
    return "not a model"


def _analyze_handler_that_fails(
    context: ExecutionContext, inp: AnalyzeInput
) -> AnalyzeOutput:
    handler_call_order.append("analyze")
    raise HandlerError("boom")


class HandlerError(RuntimeError):
    pass


class CustomFailure(ValueError):
    pass


def _make_metadata(
    task_type: str,
    version: str,
    input_schema: type[BaseModel],
    output_schema: type[BaseModel],
    handler: object,
) -> TaskMetadata:
    return TaskMetadata(
        task_type=task_type,
        version=version,
        name=task_type,
        description=f"{task_type} {version}",
        input_schema=input_schema,
        output_schema=output_schema,
        required_permissions=[],
        handler=handler,  # type: ignore[arg-type]
    )


def _make_context() -> ExecutionContext:
    return ExecutionContext(
        run_id=uuid.uuid4(),
        task_run_id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
    )


def _make_executor() -> tuple[SequentialWorkflowExecutor, TaskRegistry]:
    registry = TaskRegistry()
    executor = SequentialWorkflowExecutor(registry)
    return executor, registry


# ------------------------------------------------------------------
# Test 1: Successful single-node workflow returns ExecutionResult
# ------------------------------------------------------------------

def test_single_node_workflow_succeeds():
    _reset_capture()
    executor, registry = _make_executor()
    registry.register(
        _make_metadata(
            "extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler
        )
    )
    plan = CompiledPlan(
        workflow_id="wf-1",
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
        ),
    )
    context = _make_context()

    result = executor.execute(plan, context)

    assert isinstance(result, ExecutionResult)
    assert result.status == WorkflowRunStatus.SUCCEEDED
    assert result.is_success
    assert result.error is None
    assert result.state.status == WorkflowRunStatus.SUCCEEDED
    assert result.state.node_state("extract").status == NodeRunStatus.SUCCEEDED
    assert result.state.started_at is not None
    assert result.state.finished_at is not None


# ------------------------------------------------------------------
# Test 2: Successful multi-node workflow returns all outputs
# ------------------------------------------------------------------

def test_multi_node_workflow_succeeds():
    _reset_capture()
    executor, registry = _make_executor()
    registry.register(
        _make_metadata(
            "extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler
        )
    )
    registry.register(
        _make_metadata(
            "analyze", "1.0.0", AnalyzeInput, AnalyzeOutput, _analyze_handler
        )
    )
    plan = CompiledPlan(
        workflow_id="wf-2",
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
    context = _make_context()

    result = executor.execute(plan, context)

    assert isinstance(result, ExecutionResult)
    assert result.status == WorkflowRunStatus.SUCCEEDED
    assert result.error is None
    assert result.state.node_state("extract").status == NodeRunStatus.SUCCEEDED
    assert result.state.node_state("analyze").status == NodeRunStatus.SUCCEEDED
    assert "extract" in result.node_outputs
    assert "analyze" in result.node_outputs
    assert isinstance(result.node_outputs["extract"], ExtractOutput)
    assert isinstance(result.node_outputs["analyze"], AnalyzeOutput)


# ------------------------------------------------------------------
# Test 3: Handler receives correct typed input model
# ------------------------------------------------------------------

def test_handler_receives_typed_input_model():
    _reset_capture()
    executor, registry = _make_executor()
    registry.register(
        _make_metadata(
            "extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler
        )
    )
    plan = CompiledPlan(
        workflow_id="wf-3",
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
        ),
    )
    context = _make_context()

    result = executor.execute(plan, context)

    assert result.is_success
    assert len(captured_inputs) == 1
    assert isinstance(captured_inputs[0], ExtractInput)
    assert captured_inputs[0].document_id == "doc-1"


# ------------------------------------------------------------------
# Test 4: Output of first node passed to next via InputResolver
# ------------------------------------------------------------------

def test_output_passed_to_next_node():
    _reset_capture()
    executor, registry = _make_executor()
    registry.register(
        _make_metadata(
            "extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler
        )
    )
    registry.register(
        _make_metadata(
            "analyze", "1.0.0", AnalyzeInput, AnalyzeOutput, _analyze_handler
        )
    )

    plan = CompiledPlan(
        workflow_id="wf-4",
        version="1.0.0",
        nodes=(
            CompiledNode(
                node_id="extract",
                task_type="extract",
                task_version="1.0.0",
                input_mapping=MappingProxyType(
                    {"document_id": LiteralInput(value="doc-42")}
                ),
                dependencies=(),
            ),
            CompiledNode(
                node_id="analyze",
                task_type="analyze",
                task_version="1.0.0",
                input_mapping=MappingProxyType(
                    {
                        "document_id": NodeOutputReference(
                            node_id="extract", output_field="document_id"
                        ),
                        "text": LiteralInput(value="ignored"),
                    }
                ),
                dependencies=("extract",),
            ),
        ),
    )
    context = _make_context()

    result = executor.execute(plan, context)

    assert result.is_success
    assert len(captured_inputs) == 2
    assert isinstance(captured_inputs[1], AnalyzeInput)
    assert captured_inputs[1].document_id == "doc-42"


# ------------------------------------------------------------------
# Test 5: Nodes executed in execution_order
# ------------------------------------------------------------------

def test_nodes_executed_in_execution_order():
    _reset_capture()
    executor, registry = _make_executor()
    registry.register(
        _make_metadata(
            "extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler
        )
    )
    registry.register(
        _make_metadata(
            "analyze", "1.0.0", AnalyzeInput, AnalyzeOutput, _analyze_handler
        )
    )
    plan = CompiledPlan(
        workflow_id="wf-5",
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
    context = _make_context()

    result = executor.execute(plan, context)

    assert result.is_success
    assert handler_call_order == ["extract", "analyze"]


# ------------------------------------------------------------------
# Test 6: Independent nodes executed sequentially
# ------------------------------------------------------------------

def test_independent_nodes_executed_sequentially():
    _reset_capture()
    executor, registry = _make_executor()
    registry.register(
        _make_metadata(
            "extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler
        )
    )
    registry.register(
        _make_metadata(
            "analyze", "1.0.0", AnalyzeInput, AnalyzeOutput, _analyze_handler
        )
    )
    plan = CompiledPlan(
        workflow_id="wf-6",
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
                        "document_id": LiteralInput(value="doc-2"),
                        "text": LiteralInput(value="hello"),
                    }
                ),
                dependencies=(),
            ),
        ),
    )
    context = _make_context()

    result = executor.execute(plan, context)

    assert result.is_success
    assert handler_call_order == ["extract", "analyze"]
    assert result.state.node_state("extract").status == NodeRunStatus.SUCCEEDED
    assert result.state.node_state("analyze").status == NodeRunStatus.SUCCEEDED


# ------------------------------------------------------------------
# Test 7: Handler failure returns FAILED ExecutionResult, node FAILED
# ------------------------------------------------------------------

def test_handler_error_marks_failed():
    _reset_capture()
    global handler_exception
    handler_exception = HandlerError("boom")
    try:
        executor, registry = _make_executor()
        registry.register(
            _make_metadata(
                "extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler
            )
        )
        plan = CompiledPlan(
            workflow_id="wf-7",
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
            ),
        )
        context = _make_context()

        result = executor.execute(plan, context)

        assert isinstance(result, ExecutionResult)
        assert not result.is_success
        assert result.status == WorkflowRunStatus.FAILED
        assert result.state.status == WorkflowRunStatus.FAILED
        assert result.error is not None
        assert result.error.exception_type == "HandlerError"
        assert result.error.message == "boom"
        assert result.error.node_id == "extract"
        assert result.state.node_state("extract").status == NodeRunStatus.FAILED

        # Handler was invoked (node reached RUNNING) before failing.
        assert len(captured_inputs) == 1
        assert isinstance(captured_inputs[0], ExtractInput)
    finally:
        handler_exception = None


# ------------------------------------------------------------------
# Test 8: Subsequent nodes not executed after error
# ------------------------------------------------------------------

def test_subsequent_nodes_not_executed_after_error():
    _reset_capture()
    global handler_exception
    handler_exception = HandlerError("stop")
    try:
        executor, registry = _make_executor()
        registry.register(
            _make_metadata(
                "extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler
            )
        )
        registry.register(
            _make_metadata(
                "analyze", "1.0.0", AnalyzeInput, AnalyzeOutput, _analyze_handler
            )
        )
        plan = CompiledPlan(
            workflow_id="wf-8",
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
                            "document_id": LiteralInput(value="doc-2"),
                            "text": LiteralInput(value="hello"),
                        }
                    ),
                    dependencies=("extract",),
                ),
            ),
        )
        context = _make_context()

        result = executor.execute(plan, context)

        assert not result.is_success
        assert result.status == WorkflowRunStatus.FAILED
        assert result.error is not None
        assert result.error.exception_type == "HandlerError"
        assert result.error.node_id == "extract"

        assert "analyze" not in handler_call_order
    finally:
        handler_exception = None


# ------------------------------------------------------------------
# Test 9: Resolver failure returns FAILED ExecutionResult, node PENDING
# ------------------------------------------------------------------

def test_resolver_error_marks_workflow_failed():
    _reset_capture()
    executor, registry = _make_executor()
    registry.register(
        _make_metadata(
            "analyze", "1.0.0", AnalyzeInput, AnalyzeOutput, _analyze_handler
        )
    )
    plan = CompiledPlan(
        workflow_id="wf-9",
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
    context = _make_context()

    result = executor.execute(plan, context)

    assert isinstance(result, ExecutionResult)
    assert not result.is_success
    assert result.status == WorkflowRunStatus.FAILED
    assert result.state.status == WorkflowRunStatus.FAILED
    assert result.error is not None
    assert result.error.exception_type == "MissingNodeOutputError"
    assert result.error.node_id == "analyze"
    assert result.state.node_state("analyze").status == NodeRunStatus.PENDING

    # Handler was never invoked because resolution failed first.
    assert len(captured_inputs) == 0


# ------------------------------------------------------------------
# Test 10: Handler exception type and message preserved in error info
# ------------------------------------------------------------------

def test_handler_exception_preserves_type():
    _reset_capture()
    global handler_exception
    handler_exception = CustomFailure("custom boom")
    try:
        executor, registry = _make_executor()
        registry.register(
            _make_metadata(
                "extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler
            )
        )
        plan = CompiledPlan(
            workflow_id="wf-10",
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
            ),
        )
        context = _make_context()

        result = executor.execute(plan, context)

        assert not result.is_success
        assert result.status == WorkflowRunStatus.FAILED
        assert result.error is not None
        assert result.error.exception_type == "CustomFailure"
        assert result.error.message == "custom boom"
        assert result.error.node_id == "extract"
    finally:
        handler_exception = None


# ------------------------------------------------------------------
# Test 11: Wrong output type returns FAILED ExecutionResult
# ------------------------------------------------------------------

def test_wrong_output_type_not_saved():
    _reset_capture()
    executor, registry = _make_executor()
    registry.register(
        _make_metadata(
            "extract", "1.0.0", ExtractInput, ExtractOutput, _wrong_type_handler
        )
    )
    plan = CompiledPlan(
        workflow_id="wf-11",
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
        ),
    )
    context = _make_context()

    result = executor.execute(plan, context)

    assert not result.is_success
    assert result.status == WorkflowRunStatus.FAILED
    assert result.error is not None
    assert result.error.exception_type == "TypeError"
    assert "expected ExtractOutput" in result.error.message
    assert result.error.node_id == "extract"

    # Handler was invoked but output validation failed.
    assert len(captured_inputs) == 1
    assert "extract" not in result.node_outputs


# ------------------------------------------------------------------
# Test 12: Empty workflow returns successful ExecutionResult
# ------------------------------------------------------------------

def test_empty_workflow():
    _reset_capture()
    executor, _registry = _make_executor()
    plan = CompiledPlan(
        workflow_id="wf-empty",
        version="1.0.0",
        nodes=(),
    )
    context = _make_context()

    result = executor.execute(plan, context)

    assert isinstance(result, ExecutionResult)
    assert result.is_success
    assert result.status == WorkflowRunStatus.SUCCEEDED
    assert result.error is None
    assert result.state.status == WorkflowRunStatus.SUCCEEDED
    assert result.state.started_at is not None
    assert result.state.finished_at is not None


# ------------------------------------------------------------------
# Test 13: CompiledPlan not modified during execution
# ------------------------------------------------------------------

def test_compiled_plan_not_modified():
    _reset_capture()
    executor, registry = _make_executor()
    registry.register(
        _make_metadata(
            "extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler
        )
    )
    original_mapping = MappingProxyType(
        {"document_id": LiteralInput(value="doc-1")}
    )
    plan = CompiledPlan(
        workflow_id="wf-12",
        version="1.0.0",
        nodes=(
            CompiledNode(
                node_id="extract",
                task_type="extract",
                task_version="1.0.0",
                input_mapping=original_mapping,
                dependencies=(),
            ),
        ),
    )
    context = _make_context()

    result = executor.execute(plan, context)

    assert result.is_success
    assert plan.nodes[0].input_mapping is original_mapping
    assert plan.nodes[0].input_mapping == {
        "document_id": LiteralInput(value="doc-1")
    }
    assert len(plan.nodes) == 1
    assert plan.nodes[0].node_id == "extract"


# ------------------------------------------------------------------
# Test 14: InputResolver error leaves node PENDING and workflow FAILED
# ------------------------------------------------------------------

def test_resolver_error_leaves_node_pending():
    _reset_capture()
    executor, _registry = _make_executor()
    plan = CompiledPlan(
        workflow_id="wf-13",
        version="1.0.0",
        nodes=(
            CompiledNode(
                node_id="analyze",
                task_type="analyze",
                task_version="1.0.0",
                input_mapping=MappingProxyType({}),
                dependencies=(),
            ),
        ),
    )
    context = _make_context()

    state = WorkflowExecutionState.from_plan(plan, context.run_id)
    state = state.start()

    new_state = executor._fail_node_and_workflow(
        state, "analyze", MissingNodeOutputError("analyze", "nonexistent")
    )

    assert new_state.status == WorkflowRunStatus.FAILED
    assert new_state.node_state("analyze").status == NodeRunStatus.PENDING


# ------------------------------------------------------------------
# Test 15: TaskRegistry error marks workflow FAILED, node stays PENDING
# ------------------------------------------------------------------

def test_registry_error_marks_workflow_failed():
    _reset_capture()
    executor, _registry = _make_executor()
    plan = CompiledPlan(
        workflow_id="wf-14",
        version="1.0.0",
        nodes=(
            CompiledNode(
                node_id="unknown_task",
                task_type="nonexistent_type",
                task_version="1.0.0",
                input_mapping=MappingProxyType({}),
                dependencies=(),
            ),
        ),
    )
    context = _make_context()

    state = WorkflowExecutionState.from_plan(plan, context.run_id)
    state = state.start()

    new_state = executor._fail_node_and_workflow(
        state, "unknown_task", UnknownTaskError("type 'nonexistent_type' is not registered.")
    )

    assert new_state.status == WorkflowRunStatus.FAILED
    assert new_state.node_state("unknown_task").status == NodeRunStatus.PENDING

    # End-to-end: execute() no longer raises; it returns a FAILED result.
    result = executor.execute(plan, context)
    assert not result.is_success
    assert result.status == WorkflowRunStatus.FAILED
    assert result.error is not None
    assert result.error.exception_type == "UnknownTaskError"
    assert result.state.node_state("unknown_task").status == NodeRunStatus.PENDING


# ------------------------------------------------------------------
# Test 16: Diagnostic error info is recorded on workflow failure
# ------------------------------------------------------------------

def test_diagnostic_error_info_recorded():
    _reset_capture()
    global handler_exception
    handler_exception = HandlerError("boom")
    try:
        executor, registry = _make_executor()
        registry.register(
            _make_metadata(
                "extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler
            )
        )
        plan = CompiledPlan(
            workflow_id="wf-15",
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
            ),
        )
        context = _make_context()

        state = WorkflowExecutionState.from_plan(plan, context.run_id)
        state = state.start()

        new_state = executor._fail_node_and_workflow(state, "extract", handler_exception)

        assert new_state.status == WorkflowRunStatus.FAILED
        assert new_state.error is not None
        assert "HandlerError" in new_state.error
        assert "boom" in new_state.error

        # End-to-end: execute() returns a FAILED result instead of raising.
        result = executor.execute(plan, context)
        assert not result.is_success
        assert result.error is not None
        assert result.error.exception_type == "HandlerError"
        assert result.error.message == "boom"
    finally:
        handler_exception = None


# ------------------------------------------------------------------
# Test 17: Resolver error diagnostic info recorded
# ------------------------------------------------------------------

def test_resolver_diagnostic_error_info_recorded():
    _reset_capture()
    executor, _registry = _make_executor()
    plan = CompiledPlan(
        workflow_id="wf-16",
        version="1.0.0",
        nodes=(
            CompiledNode(
                node_id="analyze",
                task_type="analyze",
                task_version="1.0.0",
                input_mapping=MappingProxyType({}),
                dependencies=(),
            ),
        ),
    )
    context = _make_context()

    state = WorkflowExecutionState.from_plan(plan, context.run_id)
    state = state.start()

    new_state = executor._fail_node_and_workflow(
        state, "analyze", MissingNodeOutputError("analyze", "nonexistent")
    )

    assert new_state.status == WorkflowRunStatus.FAILED
    assert new_state.error is not None
    assert "MissingNodeOutputError" in new_state.error


# ------------------------------------------------------------------
# Test 18: Execution order matches execution_order (topological guarantee)
# ------------------------------------------------------------------

def test_execution_order_matches_plan_execution_order():
    _reset_capture()
    executor, registry = _make_executor()
    registry.register(
        _make_metadata(
            "extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler
        )
    )
    registry.register(
        _make_metadata(
            "analyze", "1.0.0", AnalyzeInput, AnalyzeOutput, _analyze_handler
        )
    )
    plan = CompiledPlan(
        workflow_id="wf-17",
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
    context = _make_context()

    result = executor.execute(plan, context)

    assert result.is_success
    assert result.state.execution_order == ("extract", "analyze")
    assert handler_call_order == list(result.state.execution_order)


# ------------------------------------------------------------------
# Test 19: Resolver failure - failing node_id populated correctly
# ------------------------------------------------------------------

def test_resolver_failure_node_id_populated():
    _reset_capture()
    executor, registry = _make_executor()
    registry.register(
        _make_metadata(
            "analyze", "1.0.0", AnalyzeInput, AnalyzeOutput, _analyze_handler
        )
    )
    plan = CompiledPlan(
        workflow_id="wf-18",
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
    context = _make_context()

    result = executor.execute(plan, context)

    assert not result.is_success
    assert result.error is not None
    assert result.error.node_id == "analyze"
    assert result.error.exception_type == "MissingNodeOutputError"
    assert "nonexistent" in result.error.message


# ------------------------------------------------------------------
# Test 20: Registry failure - failing node_id populated correctly
# ------------------------------------------------------------------

def test_registry_failure_node_id_populated():
    _reset_capture()
    executor, _registry = _make_executor()
    plan = CompiledPlan(
        workflow_id="wf-19",
        version="1.0.0",
        nodes=(
            CompiledNode(
                node_id="unknown_task",
                task_type="nonexistent_type",
                task_version="1.0.0",
                input_mapping=MappingProxyType({}),
                dependencies=(),
            ),
        ),
    )
    context = _make_context()

    result = executor.execute(plan, context)

    assert not result.is_success
    assert result.error is not None
    assert result.error.node_id == "unknown_task"
    assert result.error.exception_type == "UnknownTaskError"


# ------------------------------------------------------------------
# Test 21: Handler failure - failing node_id populated correctly
# ------------------------------------------------------------------

def test_handler_failure_node_id_populated():
    _reset_capture()
    global handler_exception
    handler_exception = HandlerError("boom")
    try:
        executor, registry = _make_executor()
        registry.register(
            _make_metadata(
                "extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler
            )
        )
        plan = CompiledPlan(
            workflow_id="wf-20",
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
            ),
        )
        context = _make_context()

        result = executor.execute(plan, context)

        assert not result.is_success
        assert result.error is not None
        assert result.error.node_id == "extract"
        assert result.error.exception_type == "HandlerError"
        assert result.error.message == "boom"
    finally:
        handler_exception = None


# ------------------------------------------------------------------
# Test 22: Partial outputs - node 1 output survives node 2 failure
# ------------------------------------------------------------------

def test_partial_outputs_survive_later_failure():
    _reset_capture()
    executor, registry = _make_executor()
    registry.register(
        _make_metadata(
            "extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler
        )
    )
    registry.register(
        _make_metadata(
            "analyze",
            "1.0.0",
            AnalyzeInput,
            AnalyzeOutput,
            _analyze_handler_that_fails,
        )
    )
    plan = CompiledPlan(
        workflow_id="wf-21",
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
                        "document_id": LiteralInput(value="doc-2"),
                        "text": LiteralInput(value="hello"),
                    }
                ),
                dependencies=("extract",),
            ),
        ),
    )
    context = _make_context()

    result = executor.execute(plan, context)

    assert not result.is_success
    assert result.status == WorkflowRunStatus.FAILED
    assert result.error is not None
    assert result.error.node_id == "analyze"
    assert result.error.exception_type == "HandlerError"

    # Node 1 output remains available.
    assert "extract" in result.node_outputs
    assert isinstance(result.node_outputs["extract"], ExtractOutput)
    assert result.node_outputs["extract"].document_id == "doc-1"

    # Failed node output is not present.
    assert "analyze" not in result.node_outputs


# ------------------------------------------------------------------
# Test 23: Failed node output never included
# ------------------------------------------------------------------

def test_failed_node_output_excluded():
    _reset_capture()
    global handler_exception
    handler_exception = HandlerError("boom")
    try:
        executor, registry = _make_executor()
        registry.register(
            _make_metadata(
                "extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler
            )
        )
        plan = CompiledPlan(
            workflow_id="wf-22",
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
            ),
        )
        context = _make_context()

        result = executor.execute(plan, context)

        assert not result.is_success
        assert "extract" not in result.node_outputs
        assert len(result.node_outputs) == 0
    finally:
        handler_exception = None


# ------------------------------------------------------------------
# Test 24: node_outputs mapping is immutable
# ------------------------------------------------------------------

def test_node_outputs_immutable():
    _reset_capture()
    executor, registry = _make_executor()
    registry.register(
        _make_metadata(
            "extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler
        )
    )
    plan = CompiledPlan(
        workflow_id="wf-23",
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
        ),
    )
    context = _make_context()

    result = executor.execute(plan, context)

    assert result.is_success
    assert isinstance(result.node_outputs, MappingProxyType)
    with pytest.raises(TypeError):
        result.node_outputs["extract"] = ExtractOutput(document_id="x", text="y")


# ------------------------------------------------------------------
# Test 25: Defensive copy - modifying original mapping does not affect result
# ------------------------------------------------------------------

def test_node_outputs_defensive_copy():
    _reset_capture()
    executor, registry = _make_executor()
    registry.register(
        _make_metadata(
            "extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler
        )
    )
    plan = CompiledPlan(
        workflow_id="wf-24",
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
        ),
    )
    context = _make_context()

    result = executor.execute(plan, context)

    assert result.is_success
    original = dict(result.node_outputs)
    # Mutate the copy we obtained - this should not affect the result.
    mutated = dict(result.node_outputs)
    mutated["extract"] = ExtractOutput(document_id="mutated", text="nope")
    assert result.node_outputs["extract"].document_id == "doc-1"
    assert dict(result.node_outputs) == original


# ------------------------------------------------------------------
# Test 26: Repeated execution - same plan, same executor, independent runs
# ------------------------------------------------------------------

def test_repeated_execution_independent_runs():
    _reset_capture()
    executor, registry = _make_executor()
    registry.register(
        _make_metadata(
            "extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler
        )
    )
    plan = CompiledPlan(
        workflow_id="wf-repeat",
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
        ),
    )
    context_a = _make_context()
    context_b = _make_context()

    result_a = executor.execute(plan, context_a)
    result_b = executor.execute(plan, context_b)

    # Each call creates an independent WorkflowExecutionState.
    assert result_a.state is not result_b.state
    assert result_a.state.run_id != result_b.state.run_id

    # node_outputs from the first run do not leak into the second.
    assert result_a.node_outputs["extract"].document_id == "doc-1"
    assert result_b.node_outputs["extract"].document_id == "doc-1"
    assert result_a.node_outputs is not result_b.node_outputs

    # The second run invokes handlers independently.
    assert len(captured_inputs) == 2

    # The first ExecutionResult remains unchanged after the second run.
    assert result_a.is_success
    assert result_a.state.status == WorkflowRunStatus.SUCCEEDED
    assert result_a.state.run_id != result_b.state.run_id


# ------------------------------------------------------------------
# Test 27: Different workflow runs - no cross-run state contamination
# ------------------------------------------------------------------

def test_different_workflow_runs_no_cross_contamination():
    _reset_capture()
    executor, registry = _make_executor()
    registry.register(
        _make_metadata(
            "extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler
        )
    )
    registry.register(
        _make_metadata(
            "analyze", "1.0.0", AnalyzeInput, AnalyzeOutput, _analyze_handler
        )
    )

    plan_a = CompiledPlan(
        workflow_id="wf-a",
        version="1.0.0",
        nodes=(
            CompiledNode(
                node_id="extract",
                task_type="extract",
                task_version="1.0.0",
                input_mapping=MappingProxyType(
                    {"document_id": LiteralInput(value="doc-a")}
                ),
                dependencies=(),
            ),
        ),
    )
    plan_b = CompiledPlan(
        workflow_id="wf-b",
        version="1.0.0",
        nodes=(
            CompiledNode(
                node_id="analyze",
                task_type="analyze",
                task_version="1.0.0",
                input_mapping=MappingProxyType(
                    {
                        "document_id": LiteralInput(value="doc-b"),
                        "text": LiteralInput(value="text-b"),
                    }
                ),
                dependencies=(),
            ),
        ),
    )
    context = _make_context()

    result_a = executor.execute(plan_a, context)
    result_b = executor.execute(plan_b, context)

    assert result_a.is_success
    assert result_b.is_success
    assert result_a.state.workflow_id == "wf-a"
    assert result_b.state.workflow_id == "wf-b"

    # Each result contains only outputs belonging to its own run.
    assert "extract" in result_a.node_outputs
    assert "analyze" not in result_a.node_outputs
    assert "analyze" in result_b.node_outputs
    assert "extract" not in result_b.node_outputs


# ------------------------------------------------------------------
# Test 28: Failure isolation - failure does not affect subsequent execution
# ------------------------------------------------------------------

def test_failure_isolation_subsequent_run_unaffected():
    _reset_capture()
    executor, registry = _make_executor()
    registry.register(
        _make_metadata(
            "extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler
        )
    )
    registry.register(
        _make_metadata(
            "analyze", "1.0.0", AnalyzeInput, AnalyzeOutput, _analyze_handler
        )
    )

    failing_plan = CompiledPlan(
        workflow_id="wf-fail",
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
                        "document_id": LiteralInput(value="doc-2"),
                        "text": LiteralInput(value="hello"),
                    }
                ),
                dependencies=("extract",),
            ),
        ),
    )
    succeeding_plan = CompiledPlan(
        workflow_id="wf-ok",
        version="1.0.0",
        nodes=(
            CompiledNode(
                node_id="extract",
                task_type="extract",
                task_version="1.0.0",
                input_mapping=MappingProxyType(
                    {"document_id": LiteralInput(value="doc-3")}
                ),
                dependencies=(),
            ),
        ),
    )
    context = _make_context()

    global handler_exception
    handler_exception = HandlerError("boom")
    try:
        result_fail = executor.execute(failing_plan, context)
    finally:
        handler_exception = None

    assert not result_fail.is_success
    assert result_fail.status == WorkflowRunStatus.FAILED

    # Subsequent successful workflow is unaffected.
    result_ok = executor.execute(succeeding_plan, context)
    assert result_ok.is_success
    assert result_ok.status == WorkflowRunStatus.SUCCEEDED
    assert result_ok.error is None
    assert result_ok.node_outputs["extract"].document_id == "doc-3"


# ------------------------------------------------------------------
# Test 29: KeyboardInterrupt is not swallowed
# ------------------------------------------------------------------

def test_keyboard_interrupt_not_swallowed():
    _reset_capture()
    executor, registry = _make_executor()
    registry.register(
        _make_metadata(
            "extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler
        )
    )
    plan = CompiledPlan(
        workflow_id="wf-ki",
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
        ),
    )
    context = _make_context()

    global handler_exception
    handler_exception = KeyboardInterrupt()
    try:
        with pytest.raises(KeyboardInterrupt):
            executor.execute(plan, context)
    finally:
        handler_exception = None


# ------------------------------------------------------------------
# Test 30: SystemExit is not swallowed
# ------------------------------------------------------------------

def test_system_exit_not_swallowed():
    _reset_capture()
    executor, registry = _make_executor()
    registry.register(
        _make_metadata(
            "extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler
        )
    )
    plan = CompiledPlan(
        workflow_id="wf-sysexit",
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
        ),
    )
    context = _make_context()

    global handler_exception
    handler_exception = SystemExit(1)
    try:
        with pytest.raises(SystemExit):
            executor.execute(plan, context)
    finally:
        handler_exception = None


# ------------------------------------------------------------------
# Test 31: Failure before workflow initialization propagates
# ------------------------------------------------------------------

def test_failure_before_workflow_initialization_propagates():
    """Exceptions from from_plan()/start() are not caught by execute().

    The try/except in execute() wraps only the node loop, not workflow
    initialization. Any exception from from_plan() or start() propagates
    to the caller.
    """
    _reset_capture()
    executor, registry = _make_executor()
    registry.register(
        _make_metadata(
            "extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler
        )
    )
    plan = CompiledPlan(
        workflow_id="wf-preinit",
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
        ),
    )
    context = _make_context()

    # Monkeypatch from_plan to raise a ValueError before initialization.
    original_from_plan = WorkflowExecutionState.from_plan

    def raising_from_plan(plan_arg, run_id_arg):
        raise ValueError("pre-initialization failure")

    WorkflowExecutionState.from_plan = staticmethod(raising_from_plan)  # type: ignore[method-assign]
    try:
        with pytest.raises(ValueError, match="pre-initialization failure"):
            executor.execute(plan, context)
    finally:
        WorkflowExecutionState.from_plan = original_from_plan  # type: ignore[method-assign]


# ------------------------------------------------------------------
# External input injection tests
# ------------------------------------------------------------------

class DocumentMetadataInput(BaseModel):
    filename: str = Field(...)
    content_length: int = Field(...)


class DocumentMetadataOutput(BaseModel):
    filename: str
    content_length: int


class ChunkInput(BaseModel):
    filename: str = Field(...)
    text: str = Field(default="")


class ChunkOutput(BaseModel):
    chunk_id: str
    filename: str


captured_external_inputs: list[dict[str, object]] = []


def _document_metadata_handler(
    context: ExecutionContext, inp: DocumentMetadataInput
) -> DocumentMetadataOutput:
    captured_external_inputs.append(
        {"filename": inp.filename, "content_length": inp.content_length}
    )
    return DocumentMetadataOutput(
        filename=inp.filename, content_length=inp.content_length
    )


def _chunk_handler(context: ExecutionContext, inp: ChunkInput) -> ChunkOutput:
    captured_external_inputs.append(
        {"filename": inp.filename, "text": inp.text}
    )
    return ChunkOutput(chunk_id="c-1", filename=inp.filename)


def _make_external_registry() -> TaskRegistry:
    registry = TaskRegistry()
    registry.register(
        _make_metadata(
            "extract_meta",
            "1.0.0",
            DocumentMetadataInput,
            DocumentMetadataOutput,
            _document_metadata_handler,
        )
    )
    registry.register(
        _make_metadata(
            "chunk",
            "1.0.0",
            ChunkInput,
            ChunkOutput,
            _chunk_handler,
        )
    )
    return registry


def test_external_input_injected_into_handler():
    _reset_capture()
    executor, registry = _make_executor()
    registry.register(
        _make_metadata(
            "extract_meta",
            "1.0.0",
            DocumentMetadataInput,
            DocumentMetadataOutput,
            _document_metadata_handler,
        )
    )
    external = DocumentMetadataInput(filename="report.pdf", content_length=42)
    plan = CompiledPlan(
        workflow_id="wf-ext-1",
        version="1.0.0",
        external_inputs=None,
        nodes=(
            CompiledNode(
                node_id="extract_meta",
                task_type="extract_meta",
                task_version="1.0.0",
                input_mapping=MappingProxyType(
                    {
                        "filename": ExternalInputReference(
                            input_key="document_metadata", input_field="filename"
                        ),
                        "content_length": ExternalInputReference(
                            input_key="document_metadata",
                            input_field="content_length",
                        ),
                    }
                ),
                dependencies=(),
            ),
        ),
    )
    context = _make_context()

    result = executor.execute(
        plan, context, external_inputs={"document_metadata": external}
    )

    assert result.is_success
    assert len(captured_external_inputs) == 1
    assert captured_external_inputs[0]["filename"] == "report.pdf"
    assert captured_external_inputs[0]["content_length"] == 42


def test_external_input_missing_key_marks_failed():
    _reset_capture()
    executor, registry = _make_executor()
    registry.register(
        _make_metadata(
            "extract_meta",
            "1.0.0",
            DocumentMetadataInput,
            DocumentMetadataOutput,
            _document_metadata_handler,
        )
    )
    plan = CompiledPlan(
        workflow_id="wf-ext-2",
        version="1.0.0",
        external_inputs=None,
        nodes=(
            CompiledNode(
                node_id="extract_meta",
                task_type="extract_meta",
                task_version="1.0.0",
                input_mapping=MappingProxyType(
                    {
                        "filename": ExternalInputReference(
                            input_key="document_metadata", input_field="filename"
                        ),
                        "content_length": LiteralInput(value=0),
                    }
                ),
                dependencies=(),
            ),
        ),
    )
    context = _make_context()

    result = executor.execute(plan, context)

    assert not result.is_success
    assert result.error is not None
    assert result.error.exception_type == "MissingExternalInputError"
    assert result.error.node_id == "extract_meta"


def test_external_inputs_not_in_compiled_plan_nodes():
    """External inputs are passed at execution time, not stored in compiled nodes."""
    _reset_capture()
    executor, registry = _make_executor()
    registry.register(
        _make_metadata(
            "extract_meta",
            "1.0.0",
            DocumentMetadataInput,
            DocumentMetadataOutput,
            _document_metadata_handler,
        )
    )
    external = DocumentMetadataInput(filename="report.pdf", content_length=42)
    plan = CompiledPlan(
        workflow_id="wf-ext-3",
        version="1.0.0",
        nodes=(
            CompiledNode(
                node_id="extract_meta",
                task_type="extract_meta",
                task_version="1.0.0",
                input_mapping=MappingProxyType(
                    {
                        "filename": ExternalInputReference(
                            input_key="document_metadata", input_field="filename"
                        ),
                        "content_length": LiteralInput(value=0),
                    }
                ),
                dependencies=(),
            ),
        ),
    )
    context = _make_context()

    # Execute with external inputs
    result_a = executor.execute(
        plan, context, external_inputs={"document_metadata": external}
    )
    assert result_a.is_success

    # Execute again with different external inputs - same plan reused
    external_b = DocumentMetadataInput(filename="other.pdf", content_length=99)
    result_b = executor.execute(
        plan, context, external_inputs={"document_metadata": external_b}
    )
    assert result_b.is_success

    # Each execution used different external data
    assert len(captured_external_inputs) == 2
    assert captured_external_inputs[0]["filename"] == "report.pdf"
    assert captured_external_inputs[1]["filename"] == "other.pdf"

    # Compiled plan unchanged - no external data stored in nodes
    assert plan.nodes[0].input_mapping["filename"].input_key == "document_metadata"
    assert plan.nodes[0].input_mapping["filename"].input_field == "filename"


def test_execute_without_external_inputs_still_works():
    """Backward compatibility: execute() without external_inputs works for literal-only workflows."""
    _reset_capture()
    executor, registry = _make_executor()
    registry.register(
        _make_metadata(
            "extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler
        )
    )
    plan = CompiledPlan(
        workflow_id="wf-back-compat",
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
        ),
    )
    context = _make_context()

    result = executor.execute(plan, context)

    assert result.is_success
    assert result.node_outputs["extract"].document_id == "doc-1"


def test_compiled_plan_reusable_across_executions_with_different_external_inputs():
    """Same CompiledPlan can be executed multiple times with different external data."""
    _reset_capture()
    executor, registry = _make_executor()
    registry.register(
        _make_metadata(
            "extract_meta",
            "1.0.0",
            DocumentMetadataInput,
            DocumentMetadataOutput,
            _document_metadata_handler,
        )
    )
    plan = CompiledPlan(
        workflow_id="wf-reuse",
        version="1.0.0",
        nodes=(
            CompiledNode(
                node_id="extract_meta",
                task_type="extract_meta",
                task_version="1.0.0",
                input_mapping=MappingProxyType(
                    {
                        "filename": ExternalInputReference(
                            input_key="document_metadata", input_field="filename"
                        ),
                        "content_length": ExternalInputReference(
                            input_key="document_metadata",
                            input_field="content_length",
                        ),
                    }
                ),
                dependencies=(),
            ),
        ),
    )
    context = _make_context()

    external_a = DocumentMetadataInput(filename="a.pdf", content_length=10)
    external_b = DocumentMetadataInput(filename="b.pdf", content_length=20)

    result_a = executor.execute(
        plan, context, external_inputs={"document_metadata": external_a}
    )
    result_b = executor.execute(
        plan, context, external_inputs={"document_metadata": external_b}
    )

    assert result_a.is_success
    assert result_b.is_success
    assert captured_external_inputs[0]["filename"] == "a.pdf"
    assert captured_external_inputs[1]["filename"] == "b.pdf"


def test_error_message_does_not_contain_raw_external_input_values():
    """Error messages reference keys/field names, not raw external input values."""
    _reset_capture()
    executor, registry = _make_executor()
    registry.register(
        _make_metadata(
            "extract_meta",
            "1.0.0",
            DocumentMetadataInput,
            DocumentMetadataOutput,
            _document_metadata_handler,
        )
    )
    # External input contains sensitive data that must not appear in errors
    external = DocumentMetadataInput(filename="SECRET-DOC.pdf", content_length=999)
    plan = CompiledPlan(
        workflow_id="wf-secret",
        version="1.0.0",
        nodes=(
            CompiledNode(
                node_id="extract_meta",
                task_type="extract_meta",
                task_version="1.0.0",
                input_mapping=MappingProxyType(
                    {
                        "filename": ExternalInputReference(
                            input_key="missing_key", input_field="filename"
                        ),
                        "content_length": LiteralInput(value=0),
                    }
                ),
                dependencies=(),
            ),
        ),
    )
    context = _make_context()

    result = executor.execute(
        plan, context, external_inputs={"document_metadata": external}
    )

    assert not result.is_success
    assert result.error is not None
    # Error references the missing key, not the secret filename
    assert "missing_key" in result.error.message
    assert "SECRET-DOC.pdf" not in result.error.message
    assert "999" not in result.error.message
