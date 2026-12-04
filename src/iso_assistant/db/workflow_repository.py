"""Repository for durable workflow execution history.

Provides query/retrieval helpers for :class:`~iso_assistant.db.models.WorkflowRun`
and :class:`~iso_assistant.db.models.WorkflowNodeRun`. All methods operate on a
caller-supplied :class:`~sqlalchemy.orm.Session`; the caller owns the transaction
boundary. The module performs no commits.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func
from sqlalchemy.orm import Session

from iso_assistant.db.models import WorkflowNodeRun, WorkflowRun

__all__ = ["WorkflowRunRepository"]


class WorkflowRunRepository:
    """Read/write helpers for workflow execution history."""

    # ------------------------------------------------------------------
    # Retrieval
    # ------------------------------------------------------------------

    @staticmethod
    def get_run(db: Session, run_id: str) -> WorkflowRun | None:
        """Return the run with ``run_id`` or ``None``."""
        return db.get(WorkflowRun, run_id)

    @staticmethod
    def list_runs(
        db: Session,
        project_id: str,
        *,
        status: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[WorkflowRun]:
        """Return a project's runs, newest first, optionally filtered by status."""
        query = db.query(WorkflowRun).filter(WorkflowRun.project_id == project_id)
        if status is not None:
            query = query.filter(WorkflowRun.status == status)
        return (
            query.order_by(WorkflowRun.created_at.desc())
            .limit(max(0, limit))
            .offset(max(0, offset))
            .all()
        )

    @staticmethod
    def count_status_counts(db: Session, project_id: str) -> dict[str, int]:
        """Return exact workflow run counts grouped by status for one project.

        The query is read-only and performs aggregation in the database. It does
        not load workflow records into memory and is not limited by a page size.
        """

        counts = {"pending": 0, "running": 0, "succeeded": 0, "failed": 0}
        rows = (
            db.query(WorkflowRun.status, func.count(WorkflowRun.run_id))
            .filter(WorkflowRun.project_id == project_id)
            .group_by(WorkflowRun.status)
            .all()
        )
        for status, count in rows:
            if status in counts:
                counts[status] = int(count)
        return counts

    @staticmethod
    def get_nodes(db: Session, run_id: str) -> list[WorkflowNodeRun]:
        """Return the node runs of ``run_id`` in creation order."""
        return (
            db.query(WorkflowNodeRun)
            .filter(WorkflowNodeRun.workflow_run_id == run_id)
            .order_by(WorkflowNodeRun.created_at.asc())
            .all()
        )

    @staticmethod
    def get_node(db: Session, run_id: str, node_id: str) -> WorkflowNodeRun | None:
        """Return a single node run within a run, or ``None``."""
        return (
            db.query(WorkflowNodeRun)
            .filter(
                WorkflowNodeRun.workflow_run_id == run_id,
                WorkflowNodeRun.node_id == node_id,
            )
            .one_or_none()
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def compute_duration_ms(
        started_at: datetime | None, finished_at: datetime | None
    ) -> int | None:
        """Return elapsed milliseconds, or ``None`` when a bound is missing."""
        if started_at is None or finished_at is None:
            return None
        # Normalize naive timestamps (SQLite) to UTC before subtracting.
        start = started_at if started_at.tzinfo else started_at.replace(tzinfo=UTC)
        end = finished_at if finished_at.tzinfo else finished_at.replace(tzinfo=UTC)
        return int((end - start).total_seconds() * 1000)
