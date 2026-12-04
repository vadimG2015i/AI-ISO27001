"""Immutable runtime state model for workflow execution.

Defines status enums, per-node execution state, and an aggregate workflow
execution state built from a compiled plan. Contains no task execution logic.
All models are immutable so that a workflow run's state can be safely passed
between components without risk of accidental mutation.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from enum import Enum
from types import MappingProxyType
from typing import TYPE_CHECKING

from pydantic import BaseModel

from iso_assistant.automation.contracts import ExecutionContext
from iso_assistant.automation.workflow import CompiledPlan

from .errors import InvalidExecutionStateTransitionError

if TYPE_CHECKING:
    # ``ObserverError`` is defined in ``observer.py`` which itself imports from
    # this module. Importing it only under ``TYPE_CHECKING`` (combined with
    # ``from __future__ import annotations``) keeps the annotation available to
    # type checkers without creating a runtime circular import.
    from iso_assistant.automation.execution.observer import ObserverError


class WorkflowRunStatus(str, Enum):
    """Lifecycle status of a workflow run."""

    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class NodeRunStatus(str, Enum):
    """Lifecycle status of a single node execution within a workflow run."""

    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"


def _now() -> datetime:
    """Return the current time as a timezone-aware UTC datetime."""
    return datetime.now(UTC)


def _validate_timestamp(value: datetime | None) -> datetime | None:
    """Validate and normalize a timestamp, keeping ``None`` as ``None``.

    Naive datetimes raise :class:`ValueError`.  Aware datetimes are normalized
    to UTC via :meth:`datetime.astimezone`.
    """
    if value is None:
        return None
    if value.tzinfo is None:
        raise ValueError("timestamp must be timezone-aware")
    return value.astimezone(UTC)


def _timestamp(value: datetime | None) -> datetime:
    """Validate and normalize a timestamp, defaulting to now when ``None``.

    A provided timestamp must be timezone-aware. If it carries a non-UTC
    offset, it is normalized to UTC. Returns the current UTC time when no
    value is supplied, which keeps timestamps deterministic in tests.
    """
    result = _validate_timestamp(value)
    return result if result is not None else _now()


@dataclass(frozen=True)
class NodeExecutionState:
    """Immutable runtime state of a single node execution."""

    node_id: str
    status: NodeRunStatus = NodeRunStatus.PENDING
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error: str | None = None

    def __post_init__(self) -> None:
        """Validate and normalize explicitly supplied timestamps.

        Naive datetimes raise :class:`ValueError`; aware datetimes are
        normalized to UTC.  ``None`` remains ``None``.
        """
        if self.started_at is not None:
            object.__setattr__(
                self, "started_at", _validate_timestamp(self.started_at)
            )
        if self.finished_at is not None:
            object.__setattr__(
                self, "finished_at", _validate_timestamp(self.finished_at)
            )


@dataclass(frozen=True)
class WorkflowExecutionState:
    """Immutable aggregate runtime state for a workflow run.

    Built from a :class:`CompiledPlan` via :meth:`from_plan`. Every transition
    returns a new instance rather than mutating this one.
    """

    run_id: uuid.UUID
    workflow_id: str
    workflow_version: str
    status: WorkflowRunStatus = WorkflowRunStatus.PENDING
    nodes: Mapping[str, NodeExecutionState] = field(
        default_factory=lambda: MappingProxyType({})
    )
    execution_order: tuple[str, ...] = ()
    created_at: datetime | None = field(default_factory=lambda: _now())
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error: str | None = None

    def __post_init__(self) -> None:
        """Defensive copy and validation of constructor arguments.

        Converts ``execution_order`` to an immutable tuple so a mutable list
        passed by a caller cannot affect the stored state.  Copies the nodes
        mapping into an independent :class:`MappingProxyType` and validates
        that every mapping key matches the corresponding
        :class:`NodeExecutionState.node_id`.  Initializes ``created_at`` to the
        current UTC time when omitted or ``None``.  Validates and normalizes
        all explicitly supplied timestamps to UTC.
        """
        object.__setattr__(self, "execution_order", tuple(self.execution_order))

        nodes_dict = dict(self.nodes)
        for key, node_state in nodes_dict.items():
            if key != node_state.node_id:
                raise ValueError(
                    "node mapping key "
                    + repr(key)
                    + " does not match node_id "
                    + repr(node_state.node_id)
                )
        object.__setattr__(self, "nodes", MappingProxyType(nodes_dict))

        if self.created_at is None:
            object.__setattr__(self, "created_at", _now())
        else:
            object.__setattr__(
                self, "created_at", _validate_timestamp(self.created_at)
            )

        if self.started_at is not None:
            object.__setattr__(
                self, "started_at", _validate_timestamp(self.started_at)
            )
        if self.finished_at is not None:
            object.__setattr__(
                self, "finished_at", _validate_timestamp(self.finished_at)
            )

    @classmethod
    def from_plan(
        cls, plan: CompiledPlan, run_id: uuid.UUID | str
    ) -> WorkflowExecutionState:
        """Create initial state from a compiled plan: all nodes PENDING."""
        run_id_uuid = uuid.UUID(run_id) if isinstance(run_id, str) else run_id
        nodes: dict[str, NodeExecutionState] = {}
        for node in plan.nodes:
            nodes[node.node_id] = NodeExecutionState(node_id=node.node_id)
        return cls(
            run_id=run_id_uuid,
            workflow_id=plan.workflow_id,
            workflow_version=plan.version,
            nodes=MappingProxyType(nodes),
            execution_order=tuple(node.node_id for node in plan.nodes),
        )

    def node_state(self, node_id: str) -> NodeExecutionState:
        """Return the execution state for ``node_id``.

        Raises :class:`KeyError` when no state is tracked for the node.
        """
        return self.nodes[node_id]

    @staticmethod
    def build_context(
        run_id: uuid.UUID,
        project_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        correlation_id: uuid.UUID | None = None,
    ) -> ExecutionContext:
        """Build an :class:`ExecutionContext` for a task within this run.

        Reuses the existing contract from
        :mod:`iso_assistant.automation.contracts` rather than duplicating it.

        ``correlation_id`` is only forwarded when non-None because the
        ``ExecutionContext`` ``before`` validator rejects an explicit ``None``
        for that field.

        A fresh :data:`uuid.uuid4` is generated for ``task_run_id`` so every
        node execution within a workflow run receives a distinct task
        identifier. :data:`run_id` stays shared across all nodes of the same
        workflow.
        """
        if correlation_id is not None:
            return ExecutionContext(
                run_id=run_id,
                task_run_id=uuid.uuid4(),
                project_id=project_id,
                actor_user_id=actor_user_id,
                correlation_id=correlation_id,
            )
        return ExecutionContext(  # type: ignore[call-arg]
            run_id=run_id,
            task_run_id=uuid.uuid4(),
            project_id=project_id,
            actor_user_id=actor_user_id,
        )

    # ------------------------------------------------------------------
    # Workflow-level transitions
    # ------------------------------------------------------------------

    def _require_not_terminal(self, operation: str) -> None:
        if self.status in (
            WorkflowRunStatus.SUCCEEDED,
            WorkflowRunStatus.FAILED,
        ):
            raise InvalidExecutionStateTransitionError(
                operation=operation,
                current_state=self.status.value,
                reason="workflow is already " + self.status.value,
            )

    def start(self, at: datetime | None = None) -> WorkflowExecutionState:
        """Transition the workflow from PENDING to RUNNING."""
        if self.status != WorkflowRunStatus.PENDING:
            raise InvalidExecutionStateTransitionError(
                operation="start",
                current_state=self.status.value,
                reason="workflow is not pending",
            )
        return replace(
            self,
            status=WorkflowRunStatus.RUNNING,
            started_at=_timestamp(at),
        )

    def complete(self, at: datetime | None = None) -> WorkflowExecutionState:
        """Transition the workflow from RUNNING to SUCCEEDED.

        Requires every tracked node to have status SUCCEEDED.
        """
        self._require_not_terminal("complete")
        if self.status != WorkflowRunStatus.RUNNING:
            raise InvalidExecutionStateTransitionError(
                operation="complete",
                current_state=self.status.value,
                reason="workflow is not running",
            )
        for node_state in self.nodes.values():
            if node_state.status != NodeRunStatus.SUCCEEDED:
                raise InvalidExecutionStateTransitionError(
                    operation="complete",
                    current_state=self.status.value,
                    reason="not all nodes have succeeded",
                )
        return replace(
            self,
            status=WorkflowRunStatus.SUCCEEDED,
            finished_at=_timestamp(at),
        )

    def fail(
        self, error: str, at: datetime | None = None
    ) -> WorkflowExecutionState:
        """Transition the workflow from RUNNING to FAILED.

        Does not permit fail from PENDING or terminal states.
        """
        self._require_not_terminal("fail")
        if self.status != WorkflowRunStatus.RUNNING:
            raise InvalidExecutionStateTransitionError(
                operation="fail",
                current_state=self.status.value,
                reason="workflow is not running",
            )
        return replace(
            self,
            status=WorkflowRunStatus.FAILED,
            finished_at=_timestamp(at),
            error=error,
        )

    # ------------------------------------------------------------------
    # Node-level transitions
    # ------------------------------------------------------------------

    def _require_workflow_running(self, operation: str) -> None:
        if self.status != WorkflowRunStatus.RUNNING:
            raise InvalidExecutionStateTransitionError(
                operation=operation,
                current_state=self.status.value,
                reason="workflow is not running",
            )

    def start_node(
        self, node_id: str, at: datetime | None = None
    ) -> WorkflowExecutionState:
        """Transition a node from PENDING to RUNNING."""
        self._require_workflow_running("start_node")
        current = self.node_state(node_id)
        if current.status != NodeRunStatus.PENDING:
            raise InvalidExecutionStateTransitionError(
                operation="start_node",
                current_state=current.status.value,
                reason="node " + node_id + " is not pending",
            )
        return self._replace_node(
            node_id,
            status=NodeRunStatus.RUNNING,
            started_at=_timestamp(at),
        )

    def complete_node(
        self, node_id: str, at: datetime | None = None
    ) -> WorkflowExecutionState:
        """Transition a node from RUNNING to SUCCEEDED."""
        self._require_workflow_running("complete_node")
        current = self.node_state(node_id)
        if current.status != NodeRunStatus.RUNNING:
            raise InvalidExecutionStateTransitionError(
                operation="complete_node",
                current_state=current.status.value,
                reason="node " + node_id + " is not running",
            )
        return self._replace_node(
            node_id,
            status=NodeRunStatus.SUCCEEDED,
            finished_at=_timestamp(at),
        )

    def fail_node(
        self, node_id: str, error: str, at: datetime | None = None
    ) -> WorkflowExecutionState:
        """Transition a node from RUNNING to FAILED.

        Does not permit fail_node from PENDING.
        """
        self._require_workflow_running("fail_node")
        current = self.node_state(node_id)
        if current.status != NodeRunStatus.RUNNING:
            raise InvalidExecutionStateTransitionError(
                operation="fail_node",
                current_state=current.status.value,
                reason="node " + node_id + " is not running",
            )
        return self._replace_node(
            node_id,
            status=NodeRunStatus.FAILED,
            finished_at=_timestamp(at),
            error=error,
        )

    def skip_node(
        self, node_id: str, at: datetime | None = None
    ) -> WorkflowExecutionState:
        """Transition a node from PENDING to SKIPPED."""
        self._require_workflow_running("skip_node")
        current = self.node_state(node_id)
        if current.status != NodeRunStatus.PENDING:
            raise InvalidExecutionStateTransitionError(
                operation="skip_node",
                current_state=current.status.value,
                reason="node " + node_id + " is not pending",
            )
        return self._replace_node(
            node_id,
            status=NodeRunStatus.SKIPPED,
            finished_at=_timestamp(at),
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _replace_node(
        self,
        node_id: str,
        **changes: object,
    ) -> WorkflowExecutionState:
        """Return a new state with the given node's fields replaced."""
        current = self.node_state(node_id)
        updated = replace(current, **changes)  # type: ignore[arg-type]
        nodes = dict(self.nodes)
        nodes[node_id] = updated
        return replace(self, nodes=MappingProxyType(nodes))


@dataclass(frozen=True)
class ExecutionErrorInfo:
    """Immutable, structured representation of an execution failure.

    Suitable for serialization and API responses. Does not store the raw
    Python exception object.
    """

    exception_type: str
    message: str
    node_id: str | None = None


@dataclass(frozen=True)
class ExecutionResult:
    """Immutable execution result returned by :meth:`SequentialWorkflowExecutor.execute`.

    Wraps the final workflow state, the outputs of successfully completed
    nodes, and optional structured failure information.
    """

    state: WorkflowExecutionState
    node_outputs: Mapping[str, BaseModel]
    error: ExecutionErrorInfo | None = None
    observer_errors: tuple[ObserverError, ...] = ()

    def __post_init__(self) -> None:
        """Defensively copy and freeze the output mapping.

        Ensures callers cannot mutate the result's outputs through the
        original mapping they passed in, and that the mapping itself is
        read-only.  Also enforces the ExecutionResult consistency invariants:

        - state.status must be SUCCEEDED or FAILED (PENDING/RUNNING rejected).
        - If state.status is SUCCEEDED, error must be None.
        - If state.status is FAILED, error must not be None.
        - node_outputs must not contain outputs for nodes that have not
          reached SUCCEEDED.
        - Every SUCCEEDED node must have a corresponding entry in
          node_outputs, regardless of workflow status.
        - When state.status is SUCCEEDED, the set of output keys must
          exactly equal the set of SUCCEEDED node IDs.

        ``observer_errors`` is normalized to an immutable tuple so a mutable
        list supplied by a caller cannot be mutated afterwards. Observer
        errors are kept strictly separate from the workflow ``error`` and
        never influence the workflow status invariants above.
        """
        object.__setattr__(
            self, "node_outputs", MappingProxyType(dict(self.node_outputs))
        )
        object.__setattr__(self, "observer_errors", tuple(self.observer_errors))

        if self.state.status == WorkflowRunStatus.PENDING:
            raise ValueError(
                "ExecutionResult with PENDING state is not allowed: "
                "results represent completed executions only"
            )
        if self.state.status == WorkflowRunStatus.RUNNING:
            raise ValueError(
                "ExecutionResult with RUNNING state is not allowed: "
                "results represent completed executions only"
            )

        if self.state.status == WorkflowRunStatus.SUCCEEDED and self.error is not None:
            raise ValueError(
                "ExecutionResult with SUCCEEDED state must have error=None"
            )
        if self.state.status == WorkflowRunStatus.FAILED and self.error is None:
            raise ValueError(
                "ExecutionResult with FAILED state must have a non-None error"
            )

        succeeded_node_ids = {
            node_id
            for node_id, node_state in self.state.nodes.items()
            if node_state.status == NodeRunStatus.SUCCEEDED
        }

        # Invariant: no output for nodes that are not SUCCEEDED.
        for node_id in self.node_outputs:
            if node_id not in succeeded_node_ids:
                raise ValueError(
                    f"node_outputs contains output for node '{node_id}' "
                    "that has not reached SUCCEEDED"
                )

        # For a SUCCEEDED workflow, exact-set equality between successful
        # node IDs and output keys.
        if (
            self.state.status == WorkflowRunStatus.SUCCEEDED
            and succeeded_node_ids != set(self.node_outputs.keys())
        ):
            raise ValueError(
                "ExecutionResult with SUCCEEDED state must contain outputs "
                "for all SUCCEEDED nodes"
            )

        # Every SUCCEEDED node must have a corresponding output entry,
        # regardless of whether the workflow status is SUCCEEDED or FAILED.
        missing_outputs = succeeded_node_ids - set(self.node_outputs.keys())
        if missing_outputs:
            missing = sorted(missing_outputs)
            raise ValueError(
                "ExecutionResult is missing outputs for SUCCEEDED node(s): "
                + ", ".join(repr(mid) for mid in missing)
            )

    @property
    def status(self) -> WorkflowRunStatus:
        """Workflow status derived from the final state (no independent copy)."""
        return self.state.status

    @property
    def is_success(self) -> bool:
        """Convenient success indicator consistent with ``status``."""
        return self.state.status == WorkflowRunStatus.SUCCEEDED
