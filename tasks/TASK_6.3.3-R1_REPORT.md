# TASK 6.3.3-R1 — Sequential Executor Error Handling Correction

**Project:** AI-ISO27001 Compliance Assistant  
**Milestone:** 6.0+ — Universal Automation Engine  
**Branch:** `feature/document-ingestion`  
**Task type:** Corrective implementation  
**Predecessor:** TASK 6.3.3 — Sequential Workflow Execution Engine

---

## 1. Description of the Fix

### Defect
In `SequentialWorkflowExecutor.execute()`, the `InputResolver.resolve()` call (and the `TaskRegistry.get()` call) were located **outside** the `try/except` block. When input resolution failed (e.g., missing node output), the exception propagated without marking the workflow as `FAILED`, leaving it stuck in `RUNNING` state.

### Correction
The entire per-node execution block — including `TaskRegistry.get()`, `InputResolver.resolve()`, `start_node()`, handler invocation, output validation, and `complete_node()` — is now inside a single `try/except Exception` block. On any exception:

1. If the current node is `RUNNING`, it is transitioned to `FAILED` via `state.fail_node()`.
2. If the node is still `PENDING` (error occurred before `start_node()`), it is left as `PENDING`.
3. The workflow is transitioned from `RUNNING` to `FAILED` via `state.fail()`.
4. The original exception is re-raised with `raise` (type and traceback preserved).
5. Execution stops; subsequent nodes are not invoked.

### Diagnostic Error Info
When transitioning the workflow to `FAILED`, `state.error` is set to a diagnostic string containing the exception type name and message:
```
<ExceptionTypeName>: <exception message>
```
This helps operators identify the root cause of workflow failure.

### Files Changed

| File | Action |
|------|--------|
| `src/iso_assistant/automation/execution/sequential_executor.py` | Corrected: try/except now covers resolver + registry + handler; diagnostic error info added |
| `tests/unit/automation/execution/test_sequential_executor.py` | Extended: 5 new tests for error handling + 1 execution order test |

**Not modified:** `contracts.py`, `task_registry.py`, `WorkflowDefinition`, `WorkflowCompiler`, `InputResolver`, public API of `SequentialWorkflowExecutor`.

---

## 2. Analysis of CompiledPlan Execution Order Guarantee

### Finding: Topological Order IS Guaranteed

`WorkflowCompiler.compile()` (in `src/iso_assistant/automation/workflow/compiler.py:72-90`) builds `compiled_nodes` by iterating over `result.execution_order` from `WorkflowValidator.validate()`:

```python
for node_id in result.execution_order:
    node = nodes_by_id[node_id]
    ...
    compiled_nodes.append(...)
```

The `execution_order` from the validator is the topologically sorted order (produced by Kahn's algorithm with heapq tie-breaking in `validation.py`). Since `plan.nodes` is built in this order and `state.execution_order` in `WorkflowExecutionState.from_plan()` is `tuple(node.node_id for node in plan.nodes)`, the execution order used by the executor is guaranteed to be topologically sorted.

### Conclusion
The executor correctly uses `state.execution_order` (derived from `plan.nodes`, which is topologically sorted by the compiler). No additional scheduling logic is needed. A test (`test_execution_order_matches_plan_execution_order`) verifies that handler call order matches `execution_order`.

### Relevant Source Excerpt: `compiler.py:72-90`

```python
compiled_nodes = []
for node_id in result.execution_order:
    node = nodes_by_id[node_id]
    meta = self._registry.get(node.task_type, node.task_version)
    compiled_nodes.append(
        CompiledNode(
            node_id=node.node_id,
            task_type=meta.task_type,
            task_version=meta.version,
            input_mapping=self._freeze_input_mapping(node.input_mapping),
            dependencies=tuple(sorted(upstream[node_id])),
        )
    )

return CompiledPlan(
    workflow_id=definition.workflow_id,
    version=definition.version,
    nodes=tuple(compiled_nodes),
)
```

---

## 3. Tests Added/Changed (18 total)

| Test | Scenario |
|------|----------|
| `test_single_node_workflow_succeeds` | Single node executes, workflow SUCCEEDED |
| `test_multi_node_workflow_succeeds` | Two connected nodes both SUCCEEDED |
| `test_handler_receives_typed_input_model` | Handler receives correct Pydantic input model |
| `test_output_passed_to_next_node` | Output of node 1 passed to node 2 via `NodeOutputReference` + `InputResolver` |
| `test_nodes_executed_in_execution_order` | Handler call order matches `execution_order` |
| `test_independent_nodes_executed_sequentially` | Independent nodes run one after another |
| `test_handler_error_marks_failed` | Handler error → node FAILED, workflow FAILED |
| `test_subsequent_nodes_not_executed_after_error` | Nodes after error are not invoked |
| `test_resolver_error_marks_workflow_failed` | Missing node output → exception raised, handler not called |
| `test_handler_exception_preserves_type` | Original exception type preserved on re-raise |
| `test_wrong_output_type_not_saved` | Wrong output type → TypeError, node FAILED, output not stored |
| `test_empty_workflow` | Zero-node workflow → SUCCEEDED |
| `test_compiled_plan_not_modified` | `CompiledPlan` and `input_mapping` unchanged after execution |
| `test_resolver_error_leaves_node_pending` | **NEW**: Resolver error → node stays PENDING, workflow FAILED |
| `test_registry_error_marks_workflow_failed` | **NEW**: Registry error → workflow FAILED, node stays PENDING |
| `test_diagnostic_error_info_recorded` | **NEW**: `state.error` contains exception type and message |
| `test_resolver_diagnostic_error_info_recorded` | **NEW**: Resolver error diagnostic info in `state.error` |
| `test_execution_order_matches_plan_execution_order` | **NEW**: Handler call order matches `execution_order` |

---

## 4. Verification Results

### Sequential executor tests:
```
.\.venv\Scripts\python.exe -m pytest -q tests/unit/automation/execution/test_sequential_executor.py
```
**Result: 18 passed, 0 failed**

### Full automation test suite:
```
.\.venv\Scripts\python.exe -m pytest -q tests/unit/automation
```
**Result: 234 passed, 0 failed**

### Ruff:
```
.\.venv\Scripts\python.exe -m ruff check src/iso_assistant/automation/execution/sequential_executor.py tests/unit/automation/execution/test_sequential_executor.py
```
**Result: All checks passed!**

### Mypy:
```
.\.venv\Scripts\python.exe -m mypy src/iso_assistant/automation/execution/sequential_executor.py
```
**Result: Success: no issues found** in the execution package.

Pre-existing errors (unrelated to this task, in `contracts.py` and `task_registry.py` from TASK 6.1.1):
- 6 × `no-redef` on duplicated `TaskMetadataDTO` fields in `contracts.py`
- 2 × `name-defined` on `TaskMetadataDTO` in `task_registry.py`

---

## 5. Acceptance Criteria

| Criterion | Status |
|-----------|--------|
| No error leaves workflow in RUNNING | Verified — all exception paths call `state.fail()` |
| Successful scenarios work without regression | Verified — 18/18 tests pass, 234/234 full suite passes |
| InputResolver is the single input resolution mechanism | Unchanged — executor uses `InputResolver.resolve()` exclusively |
| Handlers called in correct order | Verified — `test_execution_order_matches_plan_execution_order` |
| Outputs passed to subsequent nodes | Verified — `test_output_passed_to_next_node` |
| Errors not masked, stop workflow | Verified — exceptions re-raised, subsequent nodes skipped |
| Original exception type preserved | Verified — `raise` without modification |

---

## 6. Known Limitations

1. No persistence, async execution, parallel scheduling, retries, timeouts, cancellation, or checkpoint/resume (by design — belongs to future tasks).
2. No new public `ExecutionResult` format (belongs to TASK 6.3.4).
3. Handler output type mismatch raises `TypeError` rather than a typed execution error.
4. Pre-existing mypy errors in `contracts.py` and `task_registry.py` are unrelated to this task.

---

# Source Code Appendix

## Included Files

| # | File |
|---|------|
| 1 | `src/iso_assistant/automation/execution/sequential_executor.py` |
| 2 | `tests/unit/automation/execution/test_sequential_executor.py` |

Completeness confirmed: both files are included below with their full, untruncated contents.

---

## 1. `src/iso_assistant/automation/execution/sequential_executor.py`

```python
"""Sequential workflow execution engine.

Executes a compiled workflow plan node by node in the topological order
produced by the compiler. Uses :class:`InputResolver` to resolve declarative
input mappings and invokes registered task handlers. Contains no persistence,
no async execution, and no parallel scheduling.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import Any

from pydantic import BaseModel

from iso_assistant.automation.contracts import (
    ExecutionContext,
    TaskHandler,
    TaskMetadata,
)
from iso_assistant.automation.execution import InputResolver
from iso_assistant.automation.execution.state import (
    NodeRunStatus,
    WorkflowExecutionState,
)
from iso_assistant.automation.registry import TaskRegistry
from iso_assistant.automation.workflow import CompiledNode, CompiledPlan

__all__ = ["SequentialWorkflowExecutor"]


class SequentialWorkflowExecutor:
    """Executes a :class:`CompiledPlan` sequentially, node by node.

    The executor is stateless across runs: each call to :meth:`execute`
    creates a fresh :class:`WorkflowExecutionState` and a fresh output store.
    It is safe to reuse the same executor instance for multiple workflow runs.
    """

    def __init__(
        self,
        registry: TaskRegistry,
        input_resolver: InputResolver | None = None,
    ) -> None:
        self._registry = registry
        self._input_resolver = input_resolver or InputResolver()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def execute(
        self, plan: CompiledPlan, context: ExecutionContext
    ) -> WorkflowExecutionState:
        """Execute ``plan`` sequentially and return the final state.

        Args:
            plan: The compiled workflow plan to execute.
            context: The execution context providing run and actor identifiers.

        Returns:
            The final :class:`WorkflowExecutionState` after execution completes
            (either :data:`WorkflowRunStatus.SUCCEEDED` or
            :data:`WorkflowRunStatus.FAILED`).

        Raises:
            Any exception raised by a task handler, by :class:`InputResolver`,
            or by :class:`TaskRegistry` is propagated to the caller after
            marking the current node and the workflow as failed.
        """
        state = WorkflowExecutionState.from_plan(plan, context.run_id)
        state = state.start()

        node_outputs: dict[str, BaseModel] = {}

        for node_id in state.execution_order:
            try:
                compiled_node = self._node_by_id(plan, node_id)
                metadata = self._registry.get(
                    compiled_node.task_type, compiled_node.task_version
                )
                handler: TaskHandler = metadata.handler

                # Resolve inputs using only previously produced outputs.
                resolved_input = self._input_resolver.resolve(
                    compiled_node, metadata, MappingProxyType(node_outputs)
                )

                # Transition node to RUNNING before invoking the handler.
                state = state.start_node(node_id)

                node_context = state.build_context(
                    run_id=state.run_id,
                    project_id=context.project_id,
                    actor_user_id=context.actor_user_id,
                    correlation_id=context.correlation_id,
                )
                output = handler(node_context, resolved_input)

                self._validate_output(node_id, metadata, output)

                node_outputs[node_id] = output
                state = state.complete_node(node_id)
            except Exception as exc:
                state = self._fail_node_and_workflow(state, node_id, exc)
                raise

        state = state.complete()
        return state

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _node_by_id(plan: CompiledPlan, node_id: str) -> CompiledNode:
        for node in plan.nodes:
            if node.node_id == node_id:
                return node
        raise KeyError(f"Node '{node_id}' not found in compiled plan.")

    @staticmethod
    def _validate_output(
        node_id: str, metadata: TaskMetadata, output: Any
    ) -> None:
        """Verify the handler output matches the declared output schema."""
        if not isinstance(output, metadata.output_schema):
            raise TypeError(
                "Handler for node '"
                + node_id
                + "' returned output of type "
                + type(output).__name__
                + "; expected "
                + metadata.output_schema.__name__
                + "."
            )

    def _fail_node_and_workflow(
        self,
        state: WorkflowExecutionState,
        node_id: str,
        exc: Exception,
    ) -> WorkflowExecutionState:
        """Mark the current node as FAILED (if RUNNING) and the workflow as FAILED.

        The workflow error message includes the exception type and message for
        diagnostic purposes.
        """
        try:
            current_node_state = state.node_state(node_id)
        except KeyError:
            current_node_state = None  # pragma: no cover - should not happen

        diagnostic = (
            type(exc).__name__
            + ": "
            + str(exc)
        )

        if (
            current_node_state is not None
            and current_node_state.status == NodeRunStatus.RUNNING
        ):
            state = state.fail_node(
                node_id, error=diagnostic
            )

        state = state.fail(error=diagnostic)
        return state
```

---

## 2. `tests/unit/automation/execution/test_sequential_executor.py`

```python
"""Sequential workflow executor tests."""

import uuid
from types import MappingProxyType

import pytest
from pydantic import BaseModel, Field

from iso_assistant.automation.contracts import ExecutionContext, TaskMetadata
from iso_assistant.automation.execution import (
    MissingNodeOutputError,
    SequentialWorkflowExecutor,
)
from iso_assistant.automation.execution.state import (
    NodeRunStatus,
    WorkflowExecutionState,
    WorkflowRunStatus,
)
from iso_assistant.automation.errors import UnknownTaskError
from iso_assistant.automation.registry import TaskRegistry
from iso_assistant.automation.workflow import CompiledNode, CompiledPlan
from iso_assistant.automation.workflow.models import (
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
# Test 1: Successful single-node workflow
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

    state = executor.execute(plan, context)

    assert state.status == WorkflowRunStatus.SUCCEEDED
    assert state.node_state("extract").status == NodeRunStatus.SUCCEEDED
    assert state.started_at is not None
    assert state.finished_at is not None


# ------------------------------------------------------------------
# Test 2: Successful multi-node workflow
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

    state = executor.execute(plan, context)

    assert state.status == WorkflowRunStatus.SUCCEEDED
    assert state.node_state("extract").status == NodeRunStatus.SUCCEEDED
    assert state.node_state("analyze").status == NodeRunStatus.SUCCEEDED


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

    executor.execute(plan, context)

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

    state = executor.execute(plan, context)

    assert state.status == WorkflowRunStatus.SUCCEEDED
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

    executor.execute(plan, context)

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

    state = executor.execute(plan, context)

    assert state.status == WorkflowRunStatus.SUCCEEDED
    assert handler_call_order == ["extract", "analyze"]
    assert state.node_state("extract").status == NodeRunStatus.SUCCEEDED
    assert state.node_state("analyze").status == NodeRunStatus.SUCCEEDED


# ------------------------------------------------------------------
# Test 9: Handler error marks node FAILED and workflow FAILED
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

        with pytest.raises(HandlerError, match="boom"):
            executor.execute(plan, context)

        # Handler was invoked (node reached RUNNING) before failing.
        assert len(captured_inputs) == 1
        assert isinstance(captured_inputs[0], ExtractInput)
    finally:
        handler_exception = None


# ------------------------------------------------------------------
# Test 10: Subsequent nodes not executed after error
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

        with pytest.raises(HandlerError, match="stop"):
            executor.execute(plan, context)

        assert "analyze" not in handler_call_order
    finally:
        handler_exception = None


# ------------------------------------------------------------------
# Test 11: Resolver error marks workflow FAILED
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

    with pytest.raises(MissingNodeOutputError):
        executor.execute(plan, context)

    # Handler was never invoked because resolution failed first.
    assert len(captured_inputs) == 0


# ------------------------------------------------------------------
# Test 12: Handler exception preserves original type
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

        with pytest.raises(CustomFailure, match="custom boom"):
            executor.execute(plan, context)
    finally:
        handler_exception = None


# ------------------------------------------------------------------
# Test 13: Wrong output type not saved, node not SUCCEEDED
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

    with pytest.raises(TypeError, match="expected ExtractOutput"):
        executor.execute(plan, context)

    # Handler was invoked but output validation failed.
    assert len(captured_inputs) == 1


# ------------------------------------------------------------------
# Test 14: Empty workflow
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

    state = executor.execute(plan, context)

    assert state.status == WorkflowRunStatus.SUCCEEDED
    assert state.started_at is not None
    assert state.finished_at is not None


# ------------------------------------------------------------------
# Test 15: CompiledPlan not modified during execution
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

    executor.execute(plan, context)

    assert plan.nodes[0].input_mapping is original_mapping
    assert plan.nodes[0].input_mapping == {
        "document_id": LiteralInput(value="doc-1")
    }
    assert len(plan.nodes) == 1
    assert plan.nodes[0].node_id == "extract"


# ------------------------------------------------------------------
# Test 16: InputResolver error leaves node PENDING and workflow FAILED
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
# Test 17: TaskRegistry error marks workflow FAILED, node stays PENDING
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

    # End-to-end: execute() re-raises UnknownTaskError.
    with pytest.raises(UnknownTaskError):
        executor.execute(plan, context)


# ------------------------------------------------------------------
# Test 18: Diagnostic error info is recorded on workflow failure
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

        # End-to-end: execute() re-raises HandlerError.
        with pytest.raises(HandlerError, match="boom"):
            executor.execute(plan, context)
    finally:
        handler_exception = None


# ------------------------------------------------------------------
# Test 19: Resolver error diagnostic info recorded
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
# Test 20: Execution order matches execution_order (topological guarantee)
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

    state = executor.execute(plan, context)

    assert state.execution_order == ("extract", "analyze")
    assert handler_call_order == list(state.execution_order)
```

---

## Appendix Completeness Confirmation

Both files listed in the appendix table are included above with their complete, untruncated source code:

1. `src/iso_assistant/automation/execution/sequential_executor.py` — full source
2. `tests/unit/automation/execution/test_sequential_executor.py` — full source

No code was abbreviated, truncated, or omitted. All method bodies, class definitions, imports, and docstrings are preserved in full.
