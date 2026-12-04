"""Secure, application-facing workflow history read service.

Provides authorized retrieval of durable workflow execution history persisted by
the :class:`~iso_assistant.services.workflow_persistence_observer.DatabasePersistenceObserver`.

Design
------
* Every query revalidates the trusted user context, checks the existing
  ``VIEW_PROJECT`` permission and enforces project access, then scopes the query
  to ``project_id`` so a run id from another project can never be read.
* Returns explicit, immutable Pydantic DTOs — never internal SQLAlchemy models.
* Never exposes credentials, session secrets, ``external_inputs`` or raw node
  output content. Only output *availability/truncation* indicators are returned.
* Listing runs never loads node output JSON; node detail is fetched per run.

Permission note
---------------
The existing :class:`~iso_assistant.constants.Permission` enum has no
workflow-specific read permission. ``VIEW_PROJECT`` is the established read
permission used across the service layer for project-scoped reads and is reused
here; no new RBAC mechanism is introduced.
"""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from iso_assistant.analysis.persistence import SemanticAnalysisRepository
from iso_assistant.constants import Permission
from iso_assistant.db.models import Document, WorkflowNodeRun, WorkflowRun
from iso_assistant.db.workflow_repository import WorkflowRunRepository
from iso_assistant.domain_config import UserContext, require_trusted_context

__all__ = [
    "DEFAULT_PAGE_SIZE",
    "MAX_PAGE_SIZE",
    "WorkflowHistoryError",
    "WorkflowHistoryService",
    "WorkflowNodeRunSummary",
    "WorkflowRunDetail",
    "WorkflowRunNotFoundError",
    "WorkflowRunSummary",
]

MAX_PAGE_SIZE = 200
DEFAULT_PAGE_SIZE = 50

_TERMINAL_STATUSES = frozenset({"succeeded", "failed"})


class WorkflowHistoryError(RuntimeError):
    """Base class for workflow history service errors."""


class WorkflowRunNotFoundError(WorkflowHistoryError):
    """Raised when a requested workflow run does not exist in the project."""


# ------------------------------------------------------------------
# DTOs
# ------------------------------------------------------------------


class WorkflowNodeRunSummary(BaseModel):
    """Read-only summary of a single node execution."""

    model_config = ConfigDict(frozen=True)

    node_id: str
    task_type: str
    task_version: str
    task_run_id: str | None
    status: str
    started_at: datetime | None
    finished_at: datetime | None
    error_type: str | None
    error_message: str | None
    output_available: bool
    output_truncated: bool


class WorkflowRunSummary(BaseModel):
    """Read-only summary of a workflow run (no node output content)."""

    model_config = ConfigDict(frozen=True)

    run_id: str
    project_id: str
    actor_user_id: str
    workflow_id: str
    workflow_version: str
    status: str
    started_at: datetime | None
    finished_at: datetime | None
    duration_ms: int | None
    error_type: str | None
    error_message: str | None
    correlation_id: str | None
    created_at: datetime
    is_terminal: bool
    recovery_state: str
    is_active: bool
    last_activity: datetime | None
    lease_expires_at: datetime | None


class WorkflowRunDetail(WorkflowRunSummary):
    """A workflow run together with its node execution history."""

    model_config = ConfigDict(frozen=True)

    nodes: list[WorkflowNodeRunSummary]
    document_id: str | None = None
    document_filename: str | None = None


# ------------------------------------------------------------------
# Mapping helpers
# ------------------------------------------------------------------


def _to_node_summary(node: WorkflowNodeRun) -> WorkflowNodeRunSummary:
    return WorkflowNodeRunSummary(
        node_id=node.node_id,
        task_type=node.task_type,
        task_version=node.task_version,
        task_run_id=node.task_run_id,
        status=node.status,
        started_at=node.started_at,
        finished_at=node.finished_at,
        error_type=node.error_type,
        error_message=node.error_message,
        output_available=node.output_json is not None,
        output_truncated=bool(node.output_truncated),
    )


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _is_lease_active(lease_expires_at: datetime | None, now: datetime) -> bool:
    expires = _as_utc(lease_expires_at)
    return expires is not None and expires > now


def _to_run_summary(run: WorkflowRun) -> WorkflowRunSummary:
    is_terminal = run.status in _TERMINAL_STATUSES
    now = datetime.now(UTC)
    return WorkflowRunSummary(
        run_id=run.run_id,
        project_id=run.project_id,
        actor_user_id=run.actor_user_id,
        workflow_id=run.workflow_id,
        workflow_version=run.workflow_version,
        status=run.status,
        started_at=run.started_at,
        finished_at=run.finished_at,
        duration_ms=run.duration_ms,
        error_type=run.error_type,
        error_message=run.error_message,
        correlation_id=run.correlation_id,
        created_at=run.created_at,
        is_terminal=is_terminal,
        recovery_state=run.recovery_state,
        is_active=(not is_terminal) and _is_lease_active(run.lease_expires_at, now),
        last_activity=_as_utc(run.heartbeat_at) or _as_utc(run.started_at),
        lease_expires_at=_as_utc(run.lease_expires_at),
    )


def _document_for_run(
    db: Session, project_id: str, run_id: str
) -> tuple[str | None, str | None]:
    """Resolve the persisted source document linked to a run, if any."""

    analysis = SemanticAnalysisRepository.find_by_workflow_run(
        db, project_id, run_id
    )
    if analysis is None or not analysis.document_id:
        return None, None
    doc = db.get(Document, analysis.document_id)
    if doc is None or doc.project_id != project_id:
        return None, None
    return doc.id, doc.filename


# ------------------------------------------------------------------
# Service
# ------------------------------------------------------------------


class WorkflowHistoryService:
    """Authorized read access to workflow execution history."""

    @staticmethod
    def _authorize(
        db: Session, user_context: UserContext | None, project_id: str
    ) -> UserContext:
        """Revalidate identity, require VIEW_PROJECT and project access."""
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        return trusted

    @staticmethod
    def _require_run(db: Session, project_id: str, run_id: str) -> WorkflowRun:
        run = WorkflowRunRepository.get_run(db, run_id)
        # Project ownership is enforced by scoping on project_id: a run id from
        # another project is treated as not found.
        if run is None or run.project_id != project_id:
            raise WorkflowRunNotFoundError(
                f"Workflow run '{run_id}' was not found in project '{project_id}'."
            )
        return run

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @classmethod
    def get_workflow_run(
        cls,
        db: Session,
        user_context: UserContext | None,
        project_id: str,
        run_id: str,
    ) -> WorkflowRunDetail:
        """Return a single run with its node history, authorized to ``project_id``."""
        cls._authorize(db, user_context, project_id)
        run = cls._require_run(db, project_id, run_id)
        nodes = WorkflowRunRepository.get_nodes(db, run_id)
        summary = _to_run_summary(run)
        document_id, document_filename = _document_for_run(
            db, project_id, run_id
        )
        return WorkflowRunDetail(
            **summary.model_dump(),
            nodes=[_to_node_summary(n) for n in nodes],
            document_id=document_id,
            document_filename=document_filename,
        )

    @classmethod
    def list_workflow_runs(
        cls,
        db: Session,
        user_context: UserContext | None,
        project_id: str,
        *,
        status: str | None = None,
        correlation_id: str | None = None,
        recovery_state: str | None = None,
        started_from: datetime | None = None,
        started_to: datetime | None = None,
        limit: int = DEFAULT_PAGE_SIZE,
        offset: int = 0,
    ) -> list[WorkflowRunSummary]:
        """List runs for ``project_id`` with pagination and filtering.

        Filters: ``status``, ``correlation_id``, ``recovery_state`` and a
        ``started_from``/``started_to`` range over ``started_at``. Ordered by
        ``created_at`` descending. ``limit`` is clamped to :data:`MAX_PAGE_SIZE`.
        Node output JSON is never loaded.
        """
        cls._authorize(db, user_context, project_id)

        page_size = max(1, min(limit, MAX_PAGE_SIZE))
        query = db.query(WorkflowRun).filter(WorkflowRun.project_id == project_id)
        if status is not None:
            query = query.filter(WorkflowRun.status == status)
        if correlation_id is not None:
            query = query.filter(WorkflowRun.correlation_id == correlation_id)
        if recovery_state is not None:
            query = query.filter(WorkflowRun.recovery_state == recovery_state)
        if started_from is not None:
            query = query.filter(WorkflowRun.started_at >= started_from)
        if started_to is not None:
            query = query.filter(WorkflowRun.started_at <= started_to)

        runs = (
            query.order_by(WorkflowRun.created_at.desc())
            .limit(page_size)
            .offset(max(0, offset))
            .all()
        )
        return [_to_run_summary(run) for run in runs]

    @classmethod
    def get_workflow_node_runs(
        cls,
        db: Session,
        user_context: UserContext | None,
        project_id: str,
        run_id: str,
    ) -> list[WorkflowNodeRunSummary]:
        """Return the node execution history of a run, authorized to ``project_id``."""
        cls._authorize(db, user_context, project_id)
        cls._require_run(db, project_id, run_id)
        nodes = WorkflowRunRepository.get_nodes(db, run_id)
        return [_to_node_summary(node) for node in nodes]