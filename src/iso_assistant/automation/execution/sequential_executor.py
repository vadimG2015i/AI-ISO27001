"""Sequential workflow execution engine.

Executes a compiled workflow plan node by node in the topological order
produced by the compiler. Uses :class:`InputResolver` to resolve declarative
input mappings and invokes registered task handlers. Contains no persistence,
no async execution, and no parallel scheduling.

On failure, the executor captures the exception structurally in an
:class:`ExecutionResult` rather than propagating it to the caller.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import replace
from types import MappingProxyType
from typing import Any

from pydantic import BaseModel

from iso_assistant.automation.contracts import (
    ExecutionContext,
    TaskHandler,
    TaskMetadata,
)
from iso_assistant.automation.execution import InputResolver
from iso_assistant.automation.execution.observer import (
    ObserverError,
    PersistenceObserver,
)
from iso_assistant.automation.execution.state import (
    ExecutionErrorInfo,
    ExecutionResult,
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
        observer: PersistenceObserver | None = None,
    ) -> None:
        self._registry = registry
        self._input_resolver = input_resolver or InputResolver()
        self._observer = observer

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def execute(
        self,
        plan: CompiledPlan,
        context: ExecutionContext,
        external_inputs: Mapping[str, Any] | None = None,
    ) -> ExecutionResult:
        """Execute ``plan`` sequentially and return an :class:`ExecutionResult`.

        The result always contains the final workflow state. On success,
        ``error`` is ``None`` and ``node_outputs`` holds every completed
        node's output. On failure, ``error`` is populated with structured
        failure information and ``node_outputs`` holds only outputs from
        nodes that reached :data:`NodeRunStatus.SUCCEEDED` before the
        failure.

        Runtime exceptions are captured and represented in the returned
        result; they are not re-raised to the caller.

        Args:
            plan: The compiled workflow plan to execute.
            context: The execution context providing run and actor identifiers.
            external_inputs: Optional mapping of external input keys to their
                supplied runtime values, used to resolve
                ``ExternalInputReference`` entries in node input mappings.
                External data is passed separately from the compiled plan and
                is never copied into compiled structures.

        Returns:
            An :class:`ExecutionResult` wrapping the final workflow state,
            completed node outputs, and optional failure information.
        """
        state = WorkflowExecutionState.from_plan(plan, context.run_id)
        state = state.start()

        node_outputs: dict[str, BaseModel] = {}
        error_info: ExecutionErrorInfo | None = None
        observer_errors: list[ObserverError] = []

        self._notify(
            observer_errors,
            "on_workflow_start",
            None,
            lambda o: o.on_workflow_start(state),
        )

        for node_id in state.execution_order:
            if error_info is not None:
                break

            # ---- Resolution stage ----------------------------------------
            # Node lookup, handler resolution and input resolution all happen
            # before the node transitions to RUNNING. A failure here leaves
            # the node PENDING and is reported with stage="resolution".
            try:
                compiled_node = self._node_by_id(plan, node_id)
                metadata = self._registry.get(
                    compiled_node.task_type, compiled_node.task_version
                )
                handler: TaskHandler = metadata.handler

                resolved_input = self._input_resolver.resolve(
                    compiled_node,
                    metadata,
                    MappingProxyType(node_outputs),
                    external_inputs,
                )
            except Exception as exc:  # noqa: BLE001 - spec requires catching Exception
                error_info = self._build_error_info(exc, node_id)
                pending_node_state = state.node_state(node_id)
                self._notify(
                    observer_errors,
                    "on_node_failure",
                    node_id,
                    lambda o, ns=pending_node_state, ei=error_info: o.on_node_failure(
                        ns, ei, None, stage="resolution"
                    ),
                )
                state = self._fail_node_and_workflow(state, node_id, exc)
                break

            # ---- Execution stage -----------------------------------------
            # The node is RUNNING from here on. Handler invocation and output
            # validation failures are reported with stage="execution".
            node_context: ExecutionContext | None = None
            try:
                state = state.start_node(node_id)

                node_context = state.build_context(
                    run_id=state.run_id,
                    project_id=context.project_id,
                    actor_user_id=context.actor_user_id,
                    correlation_id=context.correlation_id,
                )
                running_node_state = state.node_state(node_id)

                self._notify(
                    observer_errors,
                    "on_node_start",
                    node_id,
                    lambda o, ns=running_node_state, ctx=node_context: o.on_node_start(
                        ns, ctx
                    ),
                )

                output = handler(node_context, resolved_input)

                self._validate_output(node_id, metadata, output)

                # Store output only after the node successfully reaches
                # SUCCEEDED, so a failed node's output is never reported.
                state = state.complete_node(node_id)
                node_outputs[node_id] = output

                succeeded_node_state = state.node_state(node_id)
                self._notify(
                    observer_errors,
                    "on_node_success",
                    node_id,
                    lambda o, ns=succeeded_node_state, out=output, ctx=node_context: (
                        o.on_node_success(ns, out, ctx)
                    ),
                )
            except Exception as exc:  # noqa: BLE001 - spec requires catching Exception
                error_info = self._build_error_info(exc, node_id)
                failed_node_state = state.node_state(node_id)
                self._notify(
                    observer_errors,
                    "on_node_failure",
                    node_id,
                    lambda o, ns=failed_node_state, ei=error_info, ctx=node_context: (
                        o.on_node_failure(ns, ei, ctx, stage="execution")
                    ),
                )
                state = self._fail_node_and_workflow(state, node_id, exc)
                break

        if error_info is None:
            state = state.complete()
            result = ExecutionResult(
                state=state,
                node_outputs=node_outputs,
                error=None,
                observer_errors=tuple(observer_errors),
            )
        else:
            result = ExecutionResult(
                state=state,
                node_outputs=node_outputs,
                error=error_info,
                observer_errors=tuple(observer_errors),
            )

        # ``on_workflow_finish`` runs after the result has been determined.
        # Any observer error it raises must still be surfaced in the returned
        # result without altering the workflow status.
        errors_before_finish = len(observer_errors)
        self._notify(
            observer_errors,
            "on_workflow_finish",
            None,
            lambda observer: observer.on_workflow_finish(result),
        )
        if len(observer_errors) != errors_before_finish:
            result = replace(result, observer_errors=tuple(observer_errors))

        return result

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _notify(
        self,
        observer_errors: list[ObserverError],
        event_name: str,
        node_id: str | None,
        call: Callable[[PersistenceObserver], None],
    ) -> None:
        """Invoke a single observer callback in isolation.

        If no observer is configured this is a no-op. Any exception raised by
        the observer is captured as an :class:`ObserverError` and appended to
        ``observer_errors``; it never propagates to the caller and never
        replaces the original workflow error.
        """
        observer = self._observer
        if observer is None:
            return
        try:
            call(observer)
        except Exception as exc:  # noqa: BLE001 - observer failures are isolated
            observer_errors.append(
                ObserverError(
                    event_name=event_name,
                    node_id=node_id,
                    exception_type=type(exc).__name__,
                    message=str(exc),
                )
            )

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

    @staticmethod
    def _build_error_info(exc: Exception, node_id: str) -> ExecutionErrorInfo:
        """Build structured failure information from a caught exception.

        Does not store the raw exception object.
        """
        return ExecutionErrorInfo(
            exception_type=type(exc).__name__,
            message=str(exc),
            node_id=node_id,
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
