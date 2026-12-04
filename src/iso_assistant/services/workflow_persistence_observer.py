"""Database-backed :class:`PersistenceObserver` implementation.

Persists workflow lifecycle events into :class:`WorkflowRun` and
:class:`WorkflowNodeRun` records and emits :class:`AuditLog` entries for
workflow initiation and completion/failure.

Transaction strategy
--------------------
Each lifecycle callback runs in its own short transaction on the supplied
session and commits immediately. On any database error the transaction is rolled
back and the exception is re-raised, so the session is left usable for the next
callback. The Automation Core executor isolates these exceptions and records
them as ``ObserverError`` entries on ``ExecutionResult.observer_errors`` without
changing the workflow status. No single long-running transaction spans the whole
workflow execution.

Persistence policy
------------------
* ``external_inputs`` are never passed to the observer and never stored.
* Credentials, tokens and session secrets are never stored.
* Node outputs are stored only as size-bounded JSON via an explicit Pydantic
  serialization policy. When an output cannot be serialized or exceeds the size
  limit it is deliberately NOT stored and ``output_truncated`` is set True, so a
  stored result is never silently partial.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import BaseModel
from sqlalchemy.orm import Session

from iso_assistant.automation.contracts import ExecutionContext
from iso_assistant.automation.execution.observer import PersistenceObserver
from iso_assistant.automation.execution.state import (
    ExecutionErrorInfo,
    ExecutionResult,
    NodeExecutionState,
    NodeRunStatus,
    WorkflowExecutionState,
    WorkflowRunStatus,
)
from iso_assistant.constants import AuditAction
from iso_assistant.db.models import WorkflowNodeRun, WorkflowRun
from iso_assistant.db.workflow_repository import WorkflowRunRepository
from iso_assistant.security.audit_logger import AuditLogger
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

__all__ = ["DEFAULT_MAX_OUTPUT_CHARS", "DatabasePersistenceObserver"]

# 64 KiB upper bound for a single node's serialized output.
DEFAULT_MAX_OUTPUT_CHARS = 64_000


def _now() -> datetime:
    return datetime.now(UTC)


def _json_default(value: Any) -> Any:
    """Fallback serializer for values not handled by ``model_dump(mode='json')``."""
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat() if value.tzinfo else value.isoformat()
    if hasattr(value, "value"):  # Enum-like
        return value.value
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    return str(value)


class DatabasePersistenceObserver(PersistenceObserver):
    """Persists workflow execution lifecycle to durable storage.

    The observer writes through the caller-supplied ``db`` session and commits
    once per event. It never mutates generic Automation Core state.
    """

    def __init__(
        self,
        db: Session,
        *,
        project_id: str,
        actor_user_id: str,
        node_tasks: Mapping[str, tuple[str, str]],
        correlation_id: str | None = None,
        max_output_chars: int = DEFAULT_MAX_OUTPUT_CHARS,
        audit: bool = True,
        lease_timeout_seconds: int = 30,
    ) -> None:
        self.db = db
        self.project_id = project_id
        self.actor_user_id = actor_user_id
        self._node_tasks = dict(node_tasks)
        self.correlation_id = correlation_id
        self.max_output_chars = max_output_chars
        self.audit = audit
        self._repo = WorkflowRunRepository()
        self._run_id: str | None = None
        # Per-execution owner identity and lease/heartbeat tracking (TASK 6.1.14).
        self.owner_id = str(uuid.uuid4())
        self.lease_timeout = timedelta(seconds=lease_timeout_seconds)

    def _touch(self, run: WorkflowRun) -> None:
        """Record a heartbeat and extend the lease on the owning run."""
        now = _now()
        run.owner_id = self.owner_id
        run.heartbeat_at = now
        run.lease_expires_at = now + self.lease_timeout

    # ------------------------------------------------------------------
    # Transaction helper
    # ------------------------------------------------------------------

    def _transaction(self, work) -> None:
        """Run ``work`` in a short transaction; roll back and re-raise on error."""
        try:
            work()
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    def _task_for(self, node_id: str) -> tuple[str, str]:
        try:
            return self._node_tasks[node_id]
        except KeyError:
            # Unknown node (should not happen for compiled plans); record empty.
            return ("", "")

    def _serialize_output(self, output: BaseModel) -> tuple[str | None, bool]:
        """Return ``(json_text, truncated)`` under the explicit persistence policy."""
        try:
            dumped = output.model_dump(mode="json")
            text = json.dumps(dumped, default=_json_default)
        except Exception:  # noqa: BLE001 - unserializable output is not stored
            return None, True
        if len(text) > self.max_output_chars:
            return None, True
        return text, False

    # ------------------------------------------------------------------
    # PersistenceObserver callbacks
    # ------------------------------------------------------------------

    def on_workflow_start(self, state: WorkflowExecutionState) -> None:
        run_id = str(state.run_id)
        self._run_id = run_id

        def work() -> None:
            run = self.db.get(WorkflowRun, run_id)
            if run is None:
                run = WorkflowRun(
                    run_id=run_id,
                    project_id=self.project_id,
                    actor_user_id=self.actor_user_id,
                    workflow_id=state.workflow_id,
                    workflow_version=state.workflow_version,
                    status=state.status.value,
                    started_at=state.started_at or _now(),
                    correlation_id=self.correlation_id,
                )
                self.db.add(run)
            else:
                run.status = state.status.value
                if run.started_at is None:
                    run.started_at = state.started_at or _now()
            self._touch(run)

            if self.audit:
                AuditLogger.log_action(
                    self.db,
                    self.project_id,
                    AuditAction.WORKFLOW_STARTED,
                    "WorkflowRun",
                    run_id,
                    self.actor_user_id,
                    comment=f"workflow_id={state.workflow_id} v{state.workflow_version}",
                )

        self._transaction(work)
        logger.info(
            "Workflow run started run_id=%s workflow_id=%s",
            run_id,
            state.workflow_id,
        )

    def on_node_start(
        self, node_state: NodeExecutionState, ctx: ExecutionContext
    ) -> None:
        run_id = str(ctx.run_id)
        task_type, task_version = self._task_for(node_state.node_id)

        def work() -> None:
            row = self._repo.get_node(self.db, run_id, node_state.node_id)
            if row is None:
                row = WorkflowNodeRun(
                    workflow_run_id=run_id,
                    node_id=node_state.node_id,
                    task_type=task_type,
                    task_version=task_version,
                    task_run_id=str(ctx.task_run_id),
                    status=node_state.status.value,
                    started_at=node_state.started_at or _now(),
                )
                self.db.add(row)
            else:
                row.status = node_state.status.value
                row.task_run_id = str(ctx.task_run_id)
                if row.started_at is None:
                    row.started_at = node_state.started_at or _now()

            run = self.db.get(WorkflowRun, run_id)
            if run is not None:
                self._touch(run)

        self._transaction(work)
        logger.info(
            "Workflow node started run_id=%s node_id=%s",
            run_id,
            node_state.node_id,
        )

    def on_node_success(
        self,
        node_state: NodeExecutionState,
        output: BaseModel,
        ctx: ExecutionContext,
    ) -> None:
        run_id = str(ctx.run_id)
        task_type, task_version = self._task_for(node_state.node_id)
        output_json, truncated = self._serialize_output(output)

        def work() -> None:
            row = self._repo.get_node(self.db, run_id, node_state.node_id)
            if row is None:
                row = WorkflowNodeRun(
                    workflow_run_id=run_id,
                    node_id=node_state.node_id,
                    task_type=task_type,
                    task_version=task_version,
                    task_run_id=str(ctx.task_run_id),
                    status=node_state.status.value,
                    started_at=node_state.started_at,
                )
                self.db.add(row)
            row.status = node_state.status.value
            row.task_run_id = str(ctx.task_run_id)
            row.finished_at = node_state.finished_at or _now()
            row.output_json = output_json
            row.output_truncated = truncated

            run = self.db.get(WorkflowRun, run_id)
            if run is not None:
                self._touch(run)

        self._transaction(work)
        logger.info(
            "Workflow node succeeded run_id=%s node_id=%s",
            run_id,
            node_state.node_id,
        )

    def on_node_failure(
        self,
        node_state: NodeExecutionState,
        error: ExecutionErrorInfo,
        ctx: ExecutionContext | None,
        stage: str = "execution",
    ) -> None:
        # Resolution-stage failures carry no context and must not fabricate a
        # task_run_id; the node never transitioned to RUNNING. The run id is
        # taken from the workflow-start event in that case.
        run_id = str(ctx.run_id) if ctx is not None else self._run_id
        task_type, task_version = self._task_for(node_state.node_id)

        def work() -> None:
            if run_id is None:
                # No known run (workflow start not observed); nothing to update.
                return
            row = self._repo.get_node(self.db, run_id, node_state.node_id)
            if row is None:
                row = WorkflowNodeRun(
                    workflow_run_id=run_id,
                    node_id=node_state.node_id,
                    task_type=task_type,
                    task_version=task_version,
                    task_run_id=None,
                    status=NodeRunStatus.FAILED.value,
                )
                self.db.add(row)
            if row.task_type == "":
                row.task_type = task_type
                row.task_version = task_version
            row.status = NodeRunStatus.FAILED.value
            row.error_type = error.exception_type
            row.error_message = error.message
            row.finished_at = _now()
            if ctx is not None and ctx.task_run_id is not None:
                row.task_run_id = str(ctx.task_run_id)

            run = self.db.get(WorkflowRun, run_id)
            if run is not None:
                self._touch(run)

        self._transaction(work)
        logger.info(
            "Workflow node failed run_id=%s node_id=%s error_type=%s",
            run_id,
            node_state.node_id,
            error.exception_type,
        )

    def on_workflow_finish(self, result: ExecutionResult) -> None:
        run_id = str(result.state.run_id)
        self._run_id = run_id
        status = result.state.status
        error = result.error

        def work() -> None:
            run = self.db.get(WorkflowRun, run_id)
            if run is None:
                run = WorkflowRun(
                    run_id=run_id,
                    project_id=self.project_id,
                    actor_user_id=self.actor_user_id,
                    workflow_id=result.state.workflow_id,
                    workflow_version=result.state.workflow_version,
                    status=status.value,
                )
                self.db.add(run)
            run.status = status.value
            run.finished_at = result.state.finished_at or _now()
            run.duration_ms = WorkflowRunRepository.compute_duration_ms(
                run.started_at, run.finished_at
            )
            if error is not None:
                run.error_type = error.exception_type
                run.error_message = error.message

            if self.audit:
                action = (
                    AuditAction.WORKFLOW_COMPLETED
                    if status == WorkflowRunStatus.SUCCEEDED
                    else AuditAction.WORKFLOW_FAILED
                )
                AuditLogger.log_action(
                    self.db,
                    self.project_id,
                    action,
                    "WorkflowRun",
                    run_id,
                    self.actor_user_id,
                    comment=f"status={status.value}",
                )

        self._transaction(work)
        logger.info(
            "Workflow run finished run_id=%s status=%s",
            run_id,
            status.value,
        )
