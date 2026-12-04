"""Persistence-level recovery diagnostics and reconciliation for workflow runs.

This service answers a single, deliberately narrow question: *given what is
durably recorded about a workflow run, is it still plausibly executing, or was
it interrupted?* It never re-runs handlers, never invents a new core status and
never mutates ``WorkflowRun.status``.

Design
------
* The core ``status`` column (``pending``/``running``/``succeeded``/``failed``)
  is the source of truth for lifecycle. This service adds a *persistence-level*
  ``recovery_state`` classification (``none``/``active``/``interrupted``/
  ``unknown``) derived from activity metadata (owner/lease/heartbeat).
* Activity metadata is written by
  :class:`~iso_assistant.services.workflow_persistence_observer.DatabasePersistenceObserver`
  on every lifecycle callback (owner id, heartbeat, lease expiry).
* Classification is computed from a single ``now`` so diagnostics are stable
  within a call. Timestamps read back from SQLite are naive and are normalized
  to UTC before comparison.
* Reconciliation uses a single conditional ``UPDATE ... WHERE recovery_state <>
  :new`` so it is idempotent and safe under concurrency: concurrent reconcilers
  that compute the same state do not fight, and ``rowcount`` reports whether a
  change was actually applied.
* Every method revalidates the trusted context, requires ``VIEW_PROJECT`` and
  enforces project access, then scopes to ``project_id`` so a run id from
  another project is reported as not found.

The service never loads node output JSON and never exposes secrets.
"""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict
from sqlalchemy import update
from sqlalchemy.orm import Session

from iso_assistant.constants import AuditAction, Permission
from iso_assistant.db.models import WorkflowRun
from iso_assistant.db.workflow_repository import WorkflowRunRepository
from iso_assistant.domain_config import UserContext, require_trusted_context
from iso_assistant.security.audit_logger import AuditLogger

__all__ = [
    "DEFAULT_LEASE_TIMEOUT_SECONDS",
    "RECOVERY_ACTIVE",
    "RECOVERY_INTERRUPTED",
    "RECOVERY_NONE",
    "RECOVERY_UNKNOWN",
    "WorkflowRecoveryError",
    "WorkflowRecoveryService",
    "WorkflowRunNotFoundError",
    "WorkflowRunRecoveryDiagnostics",
]

# Recovery classification values (persistence-level, never a core status).
RECOVERY_NONE = "none"
RECOVERY_ACTIVE = "active"
RECOVERY_INTERRUPTED = "interrupted"
RECOVERY_UNKNOWN = "unknown"

_RECOVERY_STATES = frozenset(
    {RECOVERY_NONE, RECOVERY_ACTIVE, RECOVERY_INTERRUPTED, RECOVERY_UNKNOWN}
)

# Core statuses that mean the run is finished and cannot be "active".
_TERMINAL_STATUSES = frozenset({"succeeded", "failed"})

# Default lease window used only when the caller does not supply one; the writer
# (observer) owns the real value, this is for diagnostics interpretation only.
DEFAULT_LEASE_TIMEOUT_SECONDS = 30


class WorkflowRecoveryError(RuntimeError):
    """Base class for workflow recovery service errors."""


class WorkflowRunNotFoundError(WorkflowRecoveryError):
    """Raised when a requested run does not exist within the project."""


# ------------------------------------------------------------------
# DTOs
# ------------------------------------------------------------------


class WorkflowRunRecoveryDiagnostics(BaseModel):
    """Read-only recovery diagnostics for a single workflow run."""

    model_config = ConfigDict(frozen=True)

    run_id: str
    project_id: str
    status: str
    recovery_state: str
    owner_id: str | None
    heartbeat_at: datetime | None
    lease_expires_at: datetime | None
    last_activity: datetime | None
    is_active: bool
    is_terminal: bool
    started_at: datetime | None
    finished_at: datetime | None


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------


def _as_utc(value: datetime | None) -> datetime | None:
    """Normalize a possibly-naive (SQLite) timestamp to timezone-aware UTC."""
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _is_terminal(status: str) -> bool:
    return status in _TERMINAL_STATUSES


def _is_lease_active(lease_expires_at: datetime | None, now: datetime) -> bool:
    """True when a lease exists and has not yet expired at ``now``."""
    expires = _as_utc(lease_expires_at)
    return expires is not None and expires > now


def _classify(
    status: str,
    owner_id: str | None,
    lease_expires_at: datetime | None,
    now: datetime,
) -> str:
    """Classify a run's persistence-level recovery state.

    * terminal status              -> ``none`` (finished; nothing to recover)
    * non-terminal + live lease    -> ``active`` (owner is still heartbeating)
    * non-terminal + expired lease -> ``interrupted`` (owner presumed gone)
    * non-terminal + no lease info -> ``unknown`` (legacy/no activity metadata)
    """
    if _is_terminal(status):
        return RECOVERY_NONE
    if lease_expires_at is None and not owner_id:
        return RECOVERY_UNKNOWN
    if _is_lease_active(lease_expires_at, now):
        return RECOVERY_ACTIVE
    if lease_expires_at is not None:
        return RECOVERY_INTERRUPTED
    return RECOVERY_UNKNOWN


def _to_diagnostics(run: WorkflowRun, now: datetime) -> WorkflowRunRecoveryDiagnostics:
    heartbeat = _as_utc(run.heartbeat_at)
    lease = _as_utc(run.lease_expires_at)
    state = _classify(run.status, run.owner_id, run.lease_expires_at, now)
    is_terminal = _is_terminal(run.status)
    is_active = (not is_terminal) and _is_lease_active(run.lease_expires_at, now)
    last_activity = heartbeat or _as_utc(run.started_at)
    return WorkflowRunRecoveryDiagnostics(
        run_id=run.run_id,
        project_id=run.project_id,
        status=run.status,
        recovery_state=state,
        owner_id=run.owner_id,
        heartbeat_at=heartbeat,
        lease_expires_at=lease,
        last_activity=last_activity,
        is_active=is_active,
        is_terminal=is_terminal,
        started_at=_as_utc(run.started_at),
        finished_at=_as_utc(run.finished_at),
    )


# ------------------------------------------------------------------
# Service
# ------------------------------------------------------------------


class WorkflowRecoveryService:
    """Authorized recovery diagnostics and reconciliation for workflow runs."""

    @staticmethod
    def _authorize(
        db: Session, user_context: UserContext | None, project_id: str
    ) -> UserContext:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        return trusted

    @staticmethod
    def _require_run(db: Session, project_id: str, run_id: str) -> WorkflowRun:
        run = WorkflowRunRepository.get_run(db, run_id)
        if run is None or run.project_id != project_id:
            raise WorkflowRunNotFoundError(
                f"Workflow run '{run_id}' was not found in project '{project_id}'."
            )
        return run

    # ------------------------------------------------------------------
    # Read-only diagnostics
    # ------------------------------------------------------------------

    @classmethod
    def get_run_diagnostics(
        cls,
        db: Session,
        user_context: UserContext | None,
        project_id: str,
        run_id: str,
        *,
        now: datetime | None = None,
    ) -> WorkflowRunRecoveryDiagnostics:
        """Return recovery diagnostics for a single run in ``project_id``."""
        cls._authorize(db, user_context, project_id)
        run = cls._require_run(db, project_id, run_id)
        return _to_diagnostics(run, _as_utc(now) or datetime.now(UTC))

    @classmethod
    def find_unfinished_runs(
        cls,
        db: Session,
        user_context: UserContext | None,
        project_id: str,
        *,
        now: datetime | None = None,
    ) -> list[WorkflowRunRecoveryDiagnostics]:
        """Return diagnostics for every non-terminal run in ``project_id``.

        Ordered newest-first. Never loads node output.
        """
        cls._authorize(db, user_context, project_id)
        reference = _as_utc(now) or datetime.now(UTC)
        runs = (
            db.query(WorkflowRun)
            .filter(WorkflowRun.project_id == project_id)
            .order_by(WorkflowRun.created_at.desc())
            .all()
        )
        return [
            _to_diagnostics(run, reference)
            for run in runs
            if not _is_terminal(run.status)
        ]

    @classmethod
    def check_active(
        cls,
        db: Session,
        user_context: UserContext | None,
        project_id: str,
        run_id: str,
        *,
        now: datetime | None = None,
    ) -> bool:
        """Return ``True`` only if the run is non-terminal with a live lease."""
        return cls.get_run_diagnostics(
            db, user_context, project_id, run_id, now=now
        ).is_active

    # ------------------------------------------------------------------
    # Reconciliation (conditional, idempotent UPDATE)
    # ------------------------------------------------------------------

    @classmethod
    def _reconcile(
        cls,
        db: Session,
        project_id: str,
        run_id: str,
        actor_user_id: str,
        new_state: str,
        now: datetime,
    ) -> bool:
        """Apply ``new_state`` via a conditional UPDATE. Returns True if changed.

        The ``WHERE recovery_state <> :new_state`` guard makes the operation
        idempotent (a repeat with the same state is a no-op) and concurrency-safe
        (only one of several racing reconcilers changes the row).
        """
        if new_state not in _RECOVERY_STATES:
            raise WorkflowRecoveryError(f"Invalid recovery state: {new_state!r}")
        result = db.execute(
            update(WorkflowRun)
            .where(
                WorkflowRun.run_id == run_id,
                WorkflowRun.project_id == project_id,
                WorkflowRun.recovery_state != new_state,
            )
            .values(
                recovery_state=new_state,
                recovery_attempted_at=now,
            )
            .execution_options(synchronize_session=False)
        )
        changed = bool(result.rowcount)
        if changed:
            AuditLogger.log_action(
                db,
                project_id,
                AuditAction.WORKFLOW_RECOVERED,
                "WorkflowRun",
                run_id,
                actor_user_id,
                new_state={"recovery_state": new_state},
                comment=f"recovery_state={new_state}",
            )
        return changed

    @classmethod
    def reconcile_run(
        cls,
        db: Session,
        user_context: UserContext | None,
        project_id: str,
        run_id: str,
        *,
        now: datetime | None = None,
        commit: bool = True,
    ) -> WorkflowRunRecoveryDiagnostics:
        """Classify and persist the recovery state of a single run.

        Returns fresh diagnostics reflecting the persisted ``recovery_state``.
        The update is conditional and idempotent; ``commit`` controls whether the
        caller-owned transaction is committed here.
        """
        trusted = cls._authorize(db, user_context, project_id)
        run = cls._require_run(db, project_id, run_id)
        reference = _as_utc(now) or datetime.now(UTC)
        new_state = _classify(run.status, run.owner_id, run.lease_expires_at, reference)
        try:
            cls._reconcile(
                db, project_id, run_id, trusted.user_id, new_state, reference
            )
            if commit:
                db.commit()
        except Exception:
            db.rollback()
            raise
        db.refresh(run)
        return _to_diagnostics(run, reference)

    @classmethod
    def reconcile_all(
        cls,
        db: Session,
        user_context: UserContext | None,
        project_id: str,
        *,
        now: datetime | None = None,
        commit: bool = True,
    ) -> list[WorkflowRunRecoveryDiagnostics]:
        """Reconcile every unfinished run in ``project_id`` in one pass."""
        trusted = cls._authorize(db, user_context, project_id)
        reference = _as_utc(now) or datetime.now(UTC)
        runs = (
            db.query(WorkflowRun)
            .filter(WorkflowRun.project_id == project_id)
            .order_by(WorkflowRun.created_at.desc())
            .all()
        )
        results: list[WorkflowRunRecoveryDiagnostics] = []
        try:
            for run in runs:
                if _is_terminal(run.status):
                    continue
                new_state = _classify(
                    run.status, run.owner_id, run.lease_expires_at, reference
                )
                cls._reconcile(
                    db, project_id, run.run_id, trusted.user_id, new_state, reference
                )
            if commit:
                db.commit()
        except Exception:
            db.rollback()
            raise
        for run in runs:
            if not _is_terminal(run.status):
                db.refresh(run)
                results.append(_to_diagnostics(run, reference))
        return results