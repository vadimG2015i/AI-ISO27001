"""Journey Orchestrator Service (TASK 7.6.2.2).

A thin, secure coordination layer over the existing ISO 27001 domain services. It
owns *journey state and sequencing* only. It never re-implements domain logic, never
duplicates domain truth, and never approves anything on the user's behalf.

Conventions (identical to the other services):
- every method is a ``@staticmethod``;
- authorization is ``require_trusted_context`` -> ``require_permission`` ->
  ``require_project_access``;
- queries are project-scoped; cross-project ids raise ``JourneyNotFoundError`` so the
  existence of another project's journey is never disclosed;
- mutations write an ``AuditLog`` row via :class:`AuditLogger` and DO NOT commit; the
  caller owns the transaction, so the journey change and its audit row commit together;
- concurrency is protected with an optimistic ``revision`` guard (conditional UPDATE);
- stage completion is *verification-based* against the authoritative domain services.

The orchestrator performs no domain mutation, so a retry can never create a duplicate
domain record; durable operation records (``assessment_job_operations``) still guard
re-execution and concurrent claims and provide an explicit recovery-required state.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from iso_assistant.constants import AuditAction, Permission
from iso_assistant.db.models import AssessmentJob, AssessmentJobOperation, Document
from iso_assistant.domain_config import UserContext, require_trusted_context
from iso_assistant.journey.contracts import (
    JOURNEY_ACTIVE_STATUSES,
    JOURNEY_TRANSITIONS,
    STAGE_ORDER,
    STAGE_TRANSITIONS,
    JourneyState,
    JourneyStatus,
    JourneySummary,
    StageId,
    StageState,
    StageStatus,
)
from iso_assistant.journey.errors import (
    JourneyConflictError,
    JourneyNotFoundError,
    JourneyRecoveryRequiredError,
    JourneyStageError,
    JourneyTransitionError,
)
from iso_assistant.security.audit_logger import AuditLogger

# Stage -> permission required to advance/complete that stage.
_STAGE_PERMISSION: dict[StageId, Permission] = {
    StageId.J2_UPLOAD: Permission.UPLOAD_DOCUMENT,
    StageId.J3_INTELLIGENCE: Permission.RUN_ANALYSIS,
    StageId.J4_SCOPE: Permission.RUN_ANALYSIS,
    StageId.J5_EVIDENCE_DISCOVERY: Permission.RUN_ANALYSIS,
    StageId.J6_EVIDENCE_VERIFICATION: Permission.REVIEW_GAP_ASSESSMENT,
    StageId.J7_ASSESSMENT: Permission.RUN_ANALYSIS,
    StageId.J8_HUMAN_REVIEW: Permission.REVIEW_GAP_ASSESSMENT,
    StageId.J9_RISK_TREATMENT: Permission.CREATE_RISK,
    StageId.J10_REPORT: Permission.RUN_ANALYSIS,
}

# Only this stage may be skipped (no applicable risk work). All other stages must be
# completed with verified domain results.
_SKIPPABLE: frozenset[StageId] = frozenset({StageId.J9_RISK_TREATMENT})

# Operation statuses.
_OP_PENDING = "PENDING"
_OP_RUNNING = "RUNNING"
_OP_SUCCEEDED = "SUCCEEDED"
_OP_FAILED = "FAILED"
_OP_RECONCILIATION_REQUIRED = "RECONCILIATION_REQUIRED"


def _now() -> datetime:
    return datetime.now(UTC)


def _loads_list(value: str | None) -> list:
    if not value:
        return []
    try:
        data = json.loads(value)
    except (ValueError, TypeError):
        return []
    return data if isinstance(data, list) else []


def _dumps(value: object) -> str:
    return json.dumps(value, default=str)


def _next_stage(stage: StageId) -> StageId | None:
    idx = STAGE_ORDER.index(stage)
    if idx + 1 < len(STAGE_ORDER):
        return STAGE_ORDER[idx + 1]
    return None


class JourneyOrchestratorService:
    """Persistent, resumable journey coordination over existing domain services."""

    # ------------------------------------------------------------------
    # Authorization / lookup helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _trusted(db: Session, user_context: UserContext, permission: Permission) -> UserContext:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(permission)
        return trusted

    @staticmethod
    def _load(db: Session, project_id: str, journey_id: str) -> AssessmentJob:
        job = (
            db.query(AssessmentJob)
            .filter(
                AssessmentJob.id == journey_id,
                AssessmentJob.project_id == project_id,
            )
            .one_or_none()
        )
        if job is None:
            # Same error for "missing" and "other project" (no existence leak).
            raise JourneyNotFoundError(
                f"Journey '{journey_id}' was not found in project '{project_id}'."
            )
        return job

    # ------------------------------------------------------------------
    # View builders (session-independent)
    # ------------------------------------------------------------------

    @staticmethod
    def _stage_states(job: AssessmentJob) -> tuple[StageState, ...]:
        states: list[StageState] = []
        for raw in _loads_list(job.stage_state):
            try:
                states.append(StageState.model_validate(raw))
            except (ValueError, TypeError):
                continue
        return tuple(states)

    @staticmethod
    def _to_state(job: AssessmentJob) -> JourneyState:
        return JourneyState(
            journey_id=job.id,
            project_id=job.project_id,
            document_id=job.document_id,
            assessment_id=job.assessment_id,
            report_id=job.report_id,
            current_stage=StageId(job.current_stage),
            status=JourneyStatus(job.status),
            stage_statuses=JourneyOrchestratorService._stage_states(job),
            state_version=job.state_version,
            revision=job.revision,
            started_by=job.started_by,
            created_at=job.created_at,
            updated_at=job.updated_at,
            completed_at=job.completed_at,
            last_error=job.last_error,
        )

    @staticmethod
    def _initial_stage_states() -> list[dict]:
        return [
            StageState(
                stage=stage,
                status=StageStatus.PENDING,
                required_permission=_STAGE_PERMISSION[stage].value,
            ).model_dump(mode="json")
            for stage in STAGE_ORDER
        ]

    # ------------------------------------------------------------------
    # Concurrency primitives
    # ------------------------------------------------------------------

    @staticmethod
    def _guarded_update(
        db: Session, job: AssessmentJob, expected_revision: int, values: dict
    ) -> None:
        """Apply ``values`` only if the persisted revision still matches.

        Raises :class:`JourneyConflictError` when a concurrent writer changed the row.
        The ``revision`` is incremented as part of the same conditional UPDATE.
        """

        payload = dict(values)
        payload["revision"] = job.revision + 1
        payload["updated_at"] = _now()
        result = (
            db.query(AssessmentJob)
            .filter(
                AssessmentJob.id == job.id,
                AssessmentJob.revision == expected_revision,
            )
            .update(payload, synchronize_session=False)
        )
        if result == 0:
            raise JourneyConflictError(
                "The journey was modified by another request; reload and retry."
            )
        db.refresh(job)

    @staticmethod
    def _set_stage_state(
        states: list[dict], stage: StageId, **changes: object
    ) -> list[dict]:
        updated: list[dict] = []
        for raw in states:
            item = dict(raw)
            if item.get("stage") == stage.value:
                item.update(changes)
            updated.append(item)
        return updated

    @staticmethod
    def _stage_status(states: list[dict], stage: StageId) -> StageStatus | None:
        for raw in states:
            if raw.get("stage") == stage.value:
                try:
                    return StageStatus(raw.get("status"))
                except (ValueError, TypeError):
                    return None
        return None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    @staticmethod
    def start_journey(
        db: Session,
        user_context: UserContext,
        project_id: str,
        *,
        document_id: str | None = None,
    ) -> JourneyState:
        """Create a journey, or return the existing active one (idempotent start)."""

        trusted = JourneyOrchestratorService._trusted(
            db, user_context, Permission.VIEW_PROJECT
        )
        trusted.require_project_access(project_id)
        if document_id is not None:
            JourneyOrchestratorService._require_document_in_project(
                db, project_id, document_id, trusted
            )

        existing = (
            db.query(AssessmentJob)
            .filter(
                AssessmentJob.project_id == project_id,
                AssessmentJob.status.in_(
                    [s.value for s in JOURNEY_ACTIVE_STATUSES]
                ),
            )
            .order_by(AssessmentJob.created_at.desc())
            .first()
        )
        if existing is not None and (
            document_id is None or existing.document_id == document_id
        ):
            return JourneyOrchestratorService._to_state(existing)

        job = AssessmentJob(
            project_id=project_id,
            document_id=document_id,
            status=JourneyStatus.READY.value,
            current_stage=STAGE_ORDER[0].value,
            stage_state=_dumps(JourneyOrchestratorService._initial_stage_states()),
            state_version=1,
            revision=1,
            started_by=trusted.user_id,
        )
        try:
            # The partial unique index is the concurrency guarantee: a racing
            # transaction that also inserts an active journey for the same
            # project/document fails here instead of creating a duplicate.
            with db.begin_nested():
                db.add(job)
                db.flush()
        except IntegrityError:
            winner = (
                db.query(AssessmentJob)
                .filter(
                    AssessmentJob.project_id == project_id,
                    AssessmentJob.document_id == document_id,
                    AssessmentJob.status.in_(
                        [s.value for s in JOURNEY_ACTIVE_STATUSES]
                    ),
                )
                .order_by(AssessmentJob.created_at.desc())
                .first()
            )
            if winner is not None:
                return JourneyOrchestratorService._to_state(winner)
            raise JourneyConflictError(
                "A concurrent start created an active journey; reload and retry."
            ) from None
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.JOURNEY_CREATED,
            "AssessmentJob",
            job.id,
            trusted.user_id,
            new_state={
                "status": job.status,
                "document_id": document_id,
                "current_stage": job.current_stage,
            },
        )
        db.flush()
        return JourneyOrchestratorService._to_state(job)

    @staticmethod
    def get_journey(
        db: Session, user_context: UserContext, project_id: str, journey_id: str
    ) -> JourneyState:
        trusted = JourneyOrchestratorService._trusted(
            db, user_context, Permission.VIEW_PROJECT
        )
        trusted.require_project_access(project_id)
        return JourneyOrchestratorService._to_state(
            JourneyOrchestratorService._load(db, project_id, journey_id)
        )

    @staticmethod
    def list_journeys(
        db: Session,
        user_context: UserContext,
        project_id: str,
        *,
        limit: int | None = 100,
        offset: int = 0,
    ) -> list[JourneySummary]:
        trusted = JourneyOrchestratorService._trusted(
            db, user_context, Permission.VIEW_PROJECT
        )
        trusted.require_project_access(project_id)
        query = (
            db.query(AssessmentJob)
            .filter(AssessmentJob.project_id == project_id)
            .order_by(AssessmentJob.created_at.desc())
        )
        if offset:
            query = query.offset(offset)
        if limit is not None:
            query = query.limit(limit)
        rows = query.all()
        return [
            JourneySummary(
                journey_id=row.id,
                project_id=row.project_id,
                document_id=row.document_id,
                current_stage=StageId(row.current_stage),
                status=JourneyStatus(row.status),
                revision=row.revision,
                started_by=row.started_by,
                created_at=row.created_at,
                updated_at=row.updated_at,
                completed_at=row.completed_at,
            )
            for row in rows
        ]

    @staticmethod
    def pause_journey(
        db: Session,
        user_context: UserContext,
        project_id: str,
        journey_id: str,
        *,
        expected_revision: int | None = None,
    ) -> JourneyState:
        trusted = JourneyOrchestratorService._trusted(
            db, user_context, Permission.VIEW_PROJECT
        )
        trusted.require_project_access(project_id)
        job = JourneyOrchestratorService._load(db, project_id, journey_id)
        rev = job.revision if expected_revision is None else expected_revision
        JourneyOrchestratorService._assert_transition(
            JourneyStatus(job.status), JourneyStatus.PAUSED
        )
        JourneyOrchestratorService._guarded_update(
            db, job, rev, {"status": JourneyStatus.PAUSED.value}
        )
        AuditLogger.log_action(
            db, project_id, AuditAction.JOURNEY_PAUSED, "AssessmentJob", job.id,
            trusted.user_id, new_state={"status": JourneyStatus.PAUSED.value},
        )
        db.flush()
        return JourneyOrchestratorService._to_state(job)

    @staticmethod
    def resume_journey(
        db: Session,
        user_context: UserContext,
        project_id: str,
        journey_id: str,
        *,
        expected_revision: int | None = None,
    ) -> JourneyState:
        trusted = JourneyOrchestratorService._trusted(
            db, user_context, Permission.VIEW_PROJECT
        )
        trusted.require_project_access(project_id)
        job = JourneyOrchestratorService._load(db, project_id, journey_id)
        rev = job.revision if expected_revision is None else expected_revision
        JourneyOrchestratorService._assert_transition(
            JourneyStatus(job.status), JourneyStatus.RUNNING
        )
        JourneyOrchestratorService._guarded_update(
            db, job, rev, {"status": JourneyStatus.RUNNING.value}
        )
        AuditLogger.log_action(
            db, project_id, AuditAction.JOURNEY_RESUMED, "AssessmentJob", job.id,
            trusted.user_id, new_state={"status": JourneyStatus.RUNNING.value},
        )
        db.flush()
        return JourneyOrchestratorService._to_state(job)

    @staticmethod
    def cancel_journey(
        db: Session,
        user_context: UserContext,
        project_id: str,
        journey_id: str,
        *,
        expected_revision: int | None = None,
    ) -> JourneyState:
        trusted = JourneyOrchestratorService._trusted(
            db, user_context, Permission.VIEW_PROJECT
        )
        trusted.require_project_access(project_id)
        job = JourneyOrchestratorService._load(db, project_id, journey_id)
        rev = job.revision if expected_revision is None else expected_revision
        JourneyOrchestratorService._assert_transition(
            JourneyStatus(job.status), JourneyStatus.CANCELLED
        )
        JourneyOrchestratorService._guarded_update(
            db, job, rev, {"status": JourneyStatus.CANCELLED.value}
        )
        AuditLogger.log_action(
            db, project_id, AuditAction.JOURNEY_CANCELLED, "AssessmentJob", job.id,
            trusted.user_id, new_state={"status": JourneyStatus.CANCELLED.value},
        )
        db.flush()
        return JourneyOrchestratorService._to_state(job)

    # ------------------------------------------------------------------
    # Stage operations
    # ------------------------------------------------------------------

    @staticmethod
    def begin_stage(
        db: Session,
        user_context: UserContext,
        project_id: str,
        journey_id: str,
        stage: StageId,
        *,
        expected_revision: int | None = None,
    ) -> JourneyState:
        trusted = JourneyOrchestratorService._trusted(
            db, user_context, _STAGE_PERMISSION[stage]
        )
        trusted.require_project_access(project_id)
        job = JourneyOrchestratorService._load(db, project_id, journey_id)
        rev = job.revision if expected_revision is None else expected_revision
        states = _loads_list(job.stage_state)
        current = JourneyOrchestratorService._stage_status(states, stage)
        if current == StageStatus.COMPLETED:
            return JourneyOrchestratorService._to_state(job)
        JourneyOrchestratorService._assert_stage_transition(
            current or StageStatus.PENDING, StageStatus.RUNNING
        )
        JourneyOrchestratorService._assert_stage_mutable(job, stage)
        if JourneyStatus(job.status) != JourneyStatus.RUNNING:
            JourneyOrchestratorService._assert_transition(
                JourneyStatus(job.status), JourneyStatus.RUNNING
            )
        new_states = JourneyOrchestratorService._set_stage_state(
            states, stage, status=StageStatus.RUNNING.value, started_at=_now().isoformat()
        )
        JourneyOrchestratorService._guarded_update(
            db,
            job,
            rev,
            {"status": JourneyStatus.RUNNING.value, "stage_state": _dumps(new_states)},
        )
        AuditLogger.log_action(
            db, project_id, AuditAction.JOURNEY_STAGE_STARTED, "AssessmentJob", job.id,
            trusted.user_id, new_state={"stage": stage.value},
        )
        db.flush()
        return JourneyOrchestratorService._to_state(job)

    @staticmethod
    def complete_stage(
        db: Session,
        user_context: UserContext,
        project_id: str,
        journey_id: str,
        stage: StageId,
        *,
        result_refs: dict[str, str] | None = None,
        operation_key: str | None = None,
        expected_revision: int | None = None,
    ) -> JourneyState:
        trusted = JourneyOrchestratorService._trusted(
            db, user_context, _STAGE_PERMISSION[stage]
        )
        trusted.require_project_access(project_id)
        job = JourneyOrchestratorService._load(db, project_id, journey_id)
        rev = job.revision if expected_revision is None else expected_revision
        states = _loads_list(job.stage_state)
        current = JourneyOrchestratorService._stage_status(states, stage)
        if current == StageStatus.COMPLETED:
            # Idempotent completion. Reconcile a lingering PENDING/RUNNING op row
            # (e.g. a crash between the journey update and the op update) so the
            # stage does not remain falsely "ambiguous" for recovery/retry.
            JourneyOrchestratorService._reconcile_completed_operation(
                db, job, stage, result_refs, operation_key
            )
            return JourneyOrchestratorService._to_state(job)
        JourneyOrchestratorService._assert_stage_mutable(job, stage)
        if current not in (StageStatus.RUNNING, StageStatus.WAITING_FOR_USER):
            raise JourneyTransitionError(
                f"Stage '{stage.value}' must be started before it can complete."
            )

        refs = dict(result_refs or {})
        op_key = operation_key or JourneyOrchestratorService._derive_operation_key(
            stage, refs
        )

        # Verification-based completion (never inferred from a button click).
        # Validation happens before the operation is claimed so a deterministic
        # "not satisfied" result never leaves an ambiguous in-flight operation.
        ok, reason, verified_refs = JourneyOrchestratorService.validate_stage_completion(
            db, trusted, job, stage, refs
        )
        if not ok:
            raise JourneyStageError(reason, error_code="STAGE_NOT_SATISFIED")
        refs.update(verified_refs)

        JourneyOrchestratorService._claim_operation(db, job, stage, op_key, trusted.user_id)

        new_states = JourneyOrchestratorService._set_stage_state(
            states,
            stage,
            status=StageStatus.COMPLETED.value,
            result_refs=refs,
            finished_at=_now().isoformat(),
            error_code=None,
            sanitized_error=None,
        )
        next_stage = _next_stage(stage)
        all_done = next_stage is None
        values: dict = {
            "stage_state": _dumps(new_states),
            "current_stage": (next_stage.value if next_stage else stage.value),
            "status": (
                JourneyStatus.COMPLETED.value
                if all_done
                else JourneyStatus.RUNNING.value
            ),
        }
        if refs.get("document_id"):
            values["document_id"] = refs["document_id"]
        if refs.get("assessment_id"):
            values["assessment_id"] = refs["assessment_id"]
        if refs.get("report_id"):
            values["report_id"] = refs["report_id"]
        if all_done:
            values["completed_at"] = _now()
        JourneyOrchestratorService._guarded_update(db, job, rev, values)
        JourneyOrchestratorService._finish_operation(db, job, stage, op_key, refs)
        AuditLogger.log_action(
            db, project_id, AuditAction.JOURNEY_STAGE_COMPLETED, "AssessmentJob", job.id,
            trusted.user_id, new_state={"stage": stage.value, "result_refs": refs},
        )
        if all_done:
            AuditLogger.log_action(
                db, project_id, AuditAction.JOURNEY_COMPLETED, "AssessmentJob", job.id,
                trusted.user_id, new_state={"status": JourneyStatus.COMPLETED.value},
            )
        db.flush()
        return JourneyOrchestratorService._to_state(job)

    @staticmethod
    def wait_for_user(
        db: Session,
        user_context: UserContext,
        project_id: str,
        journey_id: str,
        stage: StageId,
        *,
        reason: str = "",
        expected_revision: int | None = None,
    ) -> JourneyState:
        trusted = JourneyOrchestratorService._trusted(
            db, user_context, _STAGE_PERMISSION[stage]
        )
        trusted.require_project_access(project_id)
        job = JourneyOrchestratorService._load(db, project_id, journey_id)
        rev = job.revision if expected_revision is None else expected_revision
        states = _loads_list(job.stage_state)
        current = JourneyOrchestratorService._stage_status(states, stage)
        JourneyOrchestratorService._assert_stage_mutable(job, stage)
        JourneyOrchestratorService._assert_stage_transition(
            current or StageStatus.PENDING, StageStatus.WAITING_FOR_USER
        )
        JourneyOrchestratorService._assert_transition(
            JourneyStatus(job.status), JourneyStatus.WAITING_FOR_USER
        )
        new_states = JourneyOrchestratorService._set_stage_state(
            states, stage, status=StageStatus.WAITING_FOR_USER.value, waiting_reason=reason
        )
        JourneyOrchestratorService._guarded_update(
            db,
            job,
            rev,
            {
                "status": JourneyStatus.WAITING_FOR_USER.value,
                "stage_state": _dumps(new_states),
            },
        )
        AuditLogger.log_action(
            db, project_id, AuditAction.JOURNEY_WAITING_FOR_USER, "AssessmentJob", job.id,
            trusted.user_id, new_state={"stage": stage.value, "reason": reason},
        )
        db.flush()
        return JourneyOrchestratorService._to_state(job)

    @staticmethod
    def fail_stage(
        db: Session,
        user_context: UserContext,
        project_id: str,
        journey_id: str,
        stage: StageId,
        *,
        error_code: str = "STAGE_FAILED",
        sanitized_error: str = "",
        expected_revision: int | None = None,
    ) -> JourneyState:
        trusted = JourneyOrchestratorService._trusted(
            db, user_context, _STAGE_PERMISSION[stage]
        )
        trusted.require_project_access(project_id)
        job = JourneyOrchestratorService._load(db, project_id, journey_id)
        rev = job.revision if expected_revision is None else expected_revision
        JourneyOrchestratorService._assert_stage_mutable(job, stage)
        states = _loads_list(job.stage_state)
        current = JourneyOrchestratorService._stage_status(states, stage)
        JourneyOrchestratorService._assert_stage_transition(
            current or StageStatus.PENDING, StageStatus.FAILED
        )
        new_states = JourneyOrchestratorService._set_stage_state(
            states,
            stage,
            status=StageStatus.FAILED.value,
            error_code=error_code,
            sanitized_error=sanitized_error[:500],
            finished_at=_now().isoformat(),
        )
        JourneyOrchestratorService._guarded_update(
            db,
            job,
            rev,
            {
                "status": JourneyStatus.FAILED.value,
                "stage_state": _dumps(new_states),
                "last_error": sanitized_error[:500] or error_code,
            },
        )
        AuditLogger.log_action(
            db, project_id, AuditAction.JOURNEY_STAGE_FAILED, "AssessmentJob", job.id,
            trusted.user_id, new_state={"stage": stage.value, "error_code": error_code},
        )
        db.flush()
        return JourneyOrchestratorService._to_state(job)

    @staticmethod
    def skip_stage(
        db: Session,
        user_context: UserContext,
        project_id: str,
        journey_id: str,
        stage: StageId,
        *,
        reason: str = "",
        expected_revision: int | None = None,
    ) -> JourneyState:
        trusted = JourneyOrchestratorService._trusted(
            db, user_context, _STAGE_PERMISSION[stage]
        )
        trusted.require_project_access(project_id)
        if stage not in _SKIPPABLE:
            raise JourneyTransitionError(
                f"Stage '{stage.value}' is not skippable; it must be completed."
            )
        if not reason.strip():
            raise JourneyTransitionError(
                "A reason is required to skip an optional stage."
            )
        job = JourneyOrchestratorService._load(db, project_id, journey_id)
        rev = job.revision if expected_revision is None else expected_revision
        JourneyOrchestratorService._assert_stage_mutable(job, stage)
        states = _loads_list(job.stage_state)
        current = JourneyOrchestratorService._stage_status(states, stage)
        JourneyOrchestratorService._assert_stage_transition(
            current or StageStatus.PENDING, StageStatus.SKIPPED
        )
        new_states = JourneyOrchestratorService._set_stage_state(
            states,
            stage,
            status=StageStatus.SKIPPED.value,
            waiting_reason=reason,
            finished_at=_now().isoformat(),
        )
        next_stage = _next_stage(stage)
        all_done = next_stage is None
        values: dict = {
            "stage_state": _dumps(new_states),
            "current_stage": (next_stage.value if next_stage else stage.value),
            "status": (
                JourneyStatus.COMPLETED.value if all_done else JourneyStatus.RUNNING.value
            ),
        }
        if all_done:
            values["completed_at"] = _now()
        JourneyOrchestratorService._guarded_update(db, job, rev, values)
        AuditLogger.log_action(
            db, project_id, AuditAction.JOURNEY_STAGE_SKIPPED, "AssessmentJob", job.id,
            trusted.user_id, new_state={"stage": stage.value, "reason": reason},
        )
        if all_done:
            AuditLogger.log_action(
                db, project_id, AuditAction.JOURNEY_COMPLETED, "AssessmentJob", job.id,
                trusted.user_id, new_state={"status": JourneyStatus.COMPLETED.value},
            )
        db.flush()
        return JourneyOrchestratorService._to_state(job)

    @staticmethod
    def retry_stage(
        db: Session,
        user_context: UserContext,
        project_id: str,
        journey_id: str,
        stage: StageId,
        *,
        expected_revision: int | None = None,
    ) -> JourneyState:
        trusted = JourneyOrchestratorService._trusted(
            db, user_context, _STAGE_PERMISSION[stage]
        )
        trusted.require_project_access(project_id)
        job = JourneyOrchestratorService._load(db, project_id, journey_id)
        rev = job.revision if expected_revision is None else expected_revision
        JourneyOrchestratorService._assert_stage_mutable(job, stage)
        # A prior operation still marked RUNNING is ambiguous; require reconciliation.
        ambiguous = (
            db.query(AssessmentJobOperation)
            .filter(
                AssessmentJobOperation.journey_id == job.id,
                AssessmentJobOperation.stage == stage.value,
                AssessmentJobOperation.status == _OP_RUNNING,
            )
            .first()
        )
        if ambiguous is not None:
            raise JourneyRecoveryRequiredError(
                "A previous attempt for this stage did not record a result; "
                "reconcile before retrying."
            )
        states = _loads_list(job.stage_state)
        current = JourneyOrchestratorService._stage_status(states, stage)
        JourneyOrchestratorService._assert_stage_transition(
            current or StageStatus.PENDING, StageStatus.RUNNING
        )
        JourneyOrchestratorService._assert_transition(
            JourneyStatus(job.status), JourneyStatus.RUNNING
        )
        new_states = JourneyOrchestratorService._set_stage_state(
            states,
            stage,
            status=StageStatus.RUNNING.value,
            error_code=None,
            sanitized_error=None,
            started_at=_now().isoformat(),
        )
        JourneyOrchestratorService._guarded_update(
            db,
            job,
            rev,
            {"status": JourneyStatus.RUNNING.value, "stage_state": _dumps(new_states), "last_error": None},
        )
        db.flush()
        return JourneyOrchestratorService._to_state(job)

    # ------------------------------------------------------------------
    # Recovery & validation
    # ------------------------------------------------------------------

    @staticmethod
    def recover_journey(
        db: Session,
        user_context: UserContext,
        project_id: str,
        journey_id: str,
        *,
        expected_revision: int | None = None,
    ) -> JourneyState:
        """Revalidate access and recover an interrupted journey.

        Revalidation happens through ``_trusted`` (session/role/membership). A
        journey in ``RECOVERY_REQUIRED`` with no ambiguous in-flight operation is
        moved back to ``RUNNING`` so it can resume; otherwise the state is returned
        unchanged for controlled intervention.
        """

        trusted = JourneyOrchestratorService._trusted(
            db, user_context, Permission.VIEW_PROJECT
        )
        trusted.require_project_access(project_id)
        job = JourneyOrchestratorService._load(db, project_id, journey_id)
        if JourneyStatus(job.status) != JourneyStatus.RECOVERY_REQUIRED:
            return JourneyOrchestratorService._to_state(job)
        rev = job.revision if expected_revision is None else expected_revision
        ambiguous = (
            db.query(AssessmentJobOperation)
            .filter(
                AssessmentJobOperation.journey_id == job.id,
                AssessmentJobOperation.status.in_([_OP_RUNNING, _OP_RECONCILIATION_REQUIRED]),
            )
            .first()
        )
        if ambiguous is not None:
            raise JourneyRecoveryRequiredError(
                "The journey has an unresolved in-flight operation; "
                "controlled intervention is required."
            )
        JourneyOrchestratorService._assert_transition(
            JourneyStatus(job.status), JourneyStatus.RUNNING
        )
        JourneyOrchestratorService._guarded_update(
            db, job, rev, {"status": JourneyStatus.RUNNING.value, "last_error": None}
        )
        AuditLogger.log_action(
            db, project_id, AuditAction.JOURNEY_RESUMED, "AssessmentJob", job.id,
            trusted.user_id, new_state={"status": JourneyStatus.RUNNING.value, "recovered": True},
        )
        db.flush()
        return JourneyOrchestratorService._to_state(job)

    @staticmethod
    def get_next_action(
        db: Session, user_context: UserContext, project_id: str, journey_id: str
    ) -> dict:
        trusted = JourneyOrchestratorService._trusted(
            db, user_context, Permission.VIEW_PROJECT
        )
        trusted.require_project_access(project_id)
        job = JourneyOrchestratorService._load(db, project_id, journey_id)
        states = JourneyOrchestratorService._stage_states(job)
        waiting = next(
            (s for s in states if s.status == StageStatus.WAITING_FOR_USER), None
        )
        return {
            "journey_id": job.id,
            "status": job.status,
            "current_stage": job.current_stage,
            "waiting_stage": waiting.stage.value if waiting else None,
            "waiting_reason": waiting.waiting_reason if waiting else "",
            "required_permission": (
                _STAGE_PERMISSION[StageId(job.current_stage)].value
                if job.current_stage in {s.value for s in STAGE_ORDER}
                else None
            ),
        }

    @staticmethod
    def validate_stage_completion(
        db: Session,
        trusted: UserContext,
        job: AssessmentJob,
        stage: StageId,
        refs: dict[str, str] | None = None,
    ) -> tuple[bool, str, dict[str, str]]:
        """Verify authoritative domain state for ``stage``.

        Returns ``(ok, reason, refs)``. The orchestrator never mutates domain data;
        it only reads the authoritative services. ``refs`` carries identifiers supplied
        by the caller for the stage being completed (e.g. the criterion set created
        during J4 or the report generated during J10) that are not yet persisted on the
        journey; they take precedence over the stored journey fields.
        """

        # Public entry point: revalidate the session and view permission so a stale
        # or under-privileged context cannot verify/complete a stage.
        trusted = require_trusted_context(trusted, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        project_id = job.project_id
        if not trusted.has_project_access(project_id):
            from iso_assistant.journey.errors import JourneyNotFoundError

            raise JourneyNotFoundError(
                f"Journey for project '{project_id}' is not accessible."
            )
        supplied = refs or {}
        document_id = supplied.get("document_id") or job.document_id
        assessment_id = supplied.get("assessment_id") or job.assessment_id
        report_id = supplied.get("report_id") or job.report_id

        if stage == StageId.J2_UPLOAD:
            if not document_id:
                return False, "No document is associated with this journey.", {}
            doc = JourneyOrchestratorService._require_document_in_project(
                db, project_id, document_id, trusted
            )
            return True, "", {"document_id": doc.id}

        if stage == StageId.J3_INTELLIGENCE:
            if not document_id:
                return False, "No document is associated with this journey.", {}
            from iso_assistant.services.document_intelligence_service import (
                DocumentIntelligenceService,
            )

            classification = DocumentIntelligenceService.get_classification(
                db, document_id, trusted
            )
            if classification is None:
                return False, "Document intelligence has not been run.", {}
            if classification.status != "COMPLETED":
                return (
                    False,
                    f"Document intelligence status is '{classification.status}'.",
                    {},
                )
            return True, "", {"document_id": document_id}

        if stage == StageId.J4_SCOPE:
            if not assessment_id:
                return False, "No assessment scope (criterion set) is confirmed.", {}
            from iso_assistant.services.compliance_assessment_service import (
                ComplianceAssessmentService,
            )

            criterion_set = ComplianceAssessmentService.get_criterion_set(
                db, assessment_id, trusted
            )
            if criterion_set.project_id != project_id:
                return False, "Criterion set is outside this project.", {}
            if criterion_set.verified_by is None:
                return False, "Criterion set has not been verified by a reviewer.", {}
            return True, "", {"assessment_id": criterion_set.criterion_set_id}

        if stage == StageId.J5_EVIDENCE_DISCOVERY:
            if not document_id:
                return False, "No document is associated with this journey.", {}
            from iso_assistant.services.passage_evidence_service import (
                PassageEvidenceService,
            )

            evidence = PassageEvidenceService.list_for_document(
                db, project_id, document_id, trusted
            )
            if not evidence:
                return False, "No candidate evidence has been discovered.", {}
            return True, "", {"document_id": document_id}

        if stage == StageId.J6_EVIDENCE_VERIFICATION:
            from iso_assistant.services.passage_evidence_service import (
                PassageEvidenceService,
            )

            if not document_id:
                return False, "No document is associated with this journey.", {}
            evidence = PassageEvidenceService.list_for_document(
                db, project_id, document_id, trusted
            )
            if not evidence:
                return False, "No evidence is available to verify.", {}
            # J6 is complete only when EVERY evidence record for the document has a
            # human decision (ACCEPTED/REJECTED). A single reviewed record is not
            # sufficient while others remain PROPOSED/unknown.
            unreviewed = [
                e for e in evidence if e.status not in ("ACCEPTED", "REJECTED")
            ]
            if unreviewed:
                return (
                    False,
                    (f"{len(unreviewed)} of {len(evidence)} evidence record(s) "
                    "have not been reviewed by a human."),
                    {},
                )
            return True, "", {"document_id": document_id}

        if stage == StageId.J7_ASSESSMENT:
            from iso_assistant.services.compliance_assessment_service import (
                ComplianceAssessmentService,
            )

            if not assessment_id:
                return False, "No assessment scope is set.", {}
            criterion_set = ComplianceAssessmentService.get_criterion_set(
                db, assessment_id, trusted
            )
            if criterion_set.project_id != project_id:
                return False, "Criterion set is outside this project.", {}
            # Snapshots are per control; the criterion set identifies the control.
            latest = ComplianceAssessmentService.get_latest(
                db, project_id, criterion_set.control_id, trusted
            )
            if latest is None:
                return False, "No compliance assessment snapshot exists.", {}
            return True, "", {"assessment_id": criterion_set.criterion_set_id}

        if stage == StageId.J8_HUMAN_REVIEW:
            from iso_assistant.services.compliance_assessment_service import (
                ComplianceAssessmentService,
            )

            if not assessment_id:
                return False, "No assessment scope is set.", {}
            criterion_set = ComplianceAssessmentService.get_criterion_set(
                db, assessment_id, trusted
            )
            if criterion_set.project_id != project_id:
                return False, "Criterion set is outside this project.", {}
            # The current (latest) snapshot must carry a human decision. Merely
            # having one decided snapshot in history is not sufficient: an older
            # superseded version does not prove the current assessment was reviewed.
            latest = ComplianceAssessmentService.get_latest(
                db, project_id, criterion_set.control_id, trusted
            )
            if latest is None:
                return False, "No compliance assessment snapshot exists.", {}
            if latest.approval_status not in ("APPROVED", "REJECTED"):
                return (
                    False,
                    (f"Human review is still pending (approval_status="
                    f"'{latest.approval_status}')."),
                    {},
                )
            return True, "", {"assessment_id": criterion_set.criterion_set_id}

        if stage == StageId.J9_RISK_TREATMENT:
            # Option B: there is no reliable, unambiguous "risk treatment complete"
            # criterion in the existing risk model tied to a journey. J9 therefore
            # cannot be completed via complete_stage(); it must be explicitly
            # skipped (with a reason) at the correct point in the sequence.
            return (
                False,
                ("J9 risk treatment cannot be auto-completed; it must be explicitly "
                "skipped with a reason."),
                {},
            )

        if stage == StageId.J10_REPORT:
            if not report_id:
                return False, "No assessment report has been generated.", {}
            from iso_assistant.services.assessment_report_service import (
                AssessmentReportService,
            )

            report = AssessmentReportService.get_report(
                db, trusted, project_id, report_id
            )
            return True, "", {"report_id": report.report_id}

        return False, f"Unknown stage '{stage.value}'.", {}

    # ------------------------------------------------------------------
    # Operation records (idempotency / concurrency)
    # ------------------------------------------------------------------

    @staticmethod
    def _derive_operation_key(stage: StageId, refs: dict[str, str]) -> str:
        stable = ":".join(f"{k}={refs[k]}" for k in sorted(refs) if k in
                          ("document_id", "assessment_id", "report_id"))
        return f"{stage.value}:complete:{stable or 'default'}"

    @staticmethod
    def _claim_operation(
        db: Session, job: AssessmentJob, stage: StageId, op_key: str, user_id: str
    ) -> None:
        """Insert (or reuse) the durable operation row under a savepoint.

        A duplicate key means another attempt already exists: SUCCEEDED -> the caller
        is completing an already-finished operation (idempotent); RUNNING/PENDING ->
        a concurrent attempt is in flight (conflict).
        """

        try:
            with db.begin_nested():
                db.add(
                    AssessmentJobOperation(
                        journey_id=job.id,
                        project_id=job.project_id,
                        stage=stage.value,
                        operation_type="COMPLETE_STAGE",
                        operation_key=op_key,
                        status=_OP_RUNNING,
                        created_at=_now(),
                        updated_at=_now(),
                    )
                )
                db.flush()
            return
        except IntegrityError:
            existing = (
                db.query(AssessmentJobOperation)
                .filter(
                    AssessmentJobOperation.journey_id == job.id,
                    AssessmentJobOperation.operation_key == op_key,
                )
                .one_or_none()
            )
            if existing is None:
                raise JourneyConflictError(
                    "The stage operation is already being processed."
                ) from None
            if existing.status == _OP_SUCCEEDED:
                # Idempotent: the operation already completed successfully.
                raise JourneyConflictError(
                    "This stage operation already completed successfully."
                )
            if existing.status == _OP_FAILED:
                # A failed operation is safe to re-claim (no domain side effect was
                # recorded); move it back to RUNNING for a controlled retry.
                existing.status = _OP_RUNNING
                existing.updated_at = _now()
                db.flush()
                return
            raise JourneyConflictError(
                "This stage operation is already in progress."
            )

    @staticmethod
    def _reconcile_completed_operation(
        db: Session,
        job: AssessmentJob,
        stage: StageId,
        result_refs: dict[str, str] | None,
        operation_key: str | None,
    ) -> None:
        """Mark a lingering op SUCCEEDED when the stage is already COMPLETED.

        The journey stage is the authoritative completion signal; a PENDING/RUNNING
        op row for a completed stage is reconciled (never duplicated) so recovery
        and retry do not treat the stage as ambiguous.
        """

        refs = dict(result_refs or {})
        op_key = operation_key or JourneyOrchestratorService._derive_operation_key(
            stage, refs
        )
        op = (
            db.query(AssessmentJobOperation)
            .filter(
                AssessmentJobOperation.journey_id == job.id,
                AssessmentJobOperation.operation_key == op_key,
            )
            .one_or_none()
        )
        if op is not None and op.status in (_OP_PENDING, _OP_RUNNING):
            op.status = _OP_SUCCEEDED
            op.result_refs = _dumps(refs) if refs else op.result_refs
            op.updated_at = _now()
            db.flush()

    @staticmethod
    def _finish_operation(
        db: Session,
        job: AssessmentJob,
        stage: StageId,
        op_key: str,
        refs: dict[str, str],
    ) -> None:
        op = (
            db.query(AssessmentJobOperation)
            .filter(
                AssessmentJobOperation.journey_id == job.id,
                AssessmentJobOperation.operation_key == op_key,
            )
            .one_or_none()
        )
        if op is None:
            return
        op.status = _OP_SUCCEEDED
        op.result_refs = _dumps(refs)
        op.updated_at = _now()
        db.flush()

    # ------------------------------------------------------------------
    # Internal transition guards & validators
    # ------------------------------------------------------------------

    @staticmethod
    def _assert_transition(current: JourneyStatus, target: JourneyStatus) -> None:
        if target not in JOURNEY_TRANSITIONS.get(current, frozenset()):
            raise JourneyTransitionError(
                f"Journey transition '{current.value}' -> '{target.value}' is not allowed."
            )

    @staticmethod
    def _assert_stage_transition(current: StageStatus, target: StageStatus) -> None:
        if target not in STAGE_TRANSITIONS.get(current, frozenset()):
            raise JourneyTransitionError(
                f"Stage transition '{current.value}' -> '{target.value}' is not allowed."
            )

    @staticmethod
    def _assert_stage_mutable(job: AssessmentJob, stage: StageId) -> None:
        """Guard every stage-mutating method.

        Enforces the sequence invariant: only the current stage of a non-terminal
        journey may be mutated. This blocks acting on a future stage (e.g. skipping
        J9 while still on J2) or on a completed/cancelled journey, independently of
        the UI or the caller.
        """

        if JourneyStatus(job.status) in (
            JourneyStatus.COMPLETED,
            JourneyStatus.CANCELLED,
        ):
            raise JourneyTransitionError(
                f"Journey is terminal ('{JourneyStatus(job.status).value}'); "
                "it cannot be modified."
            )
        if StageId(job.current_stage) != stage:
            raise JourneyTransitionError(
                f"Stage '{stage.value}' is not the current stage "
                f"('{job.current_stage}')."
            )

    @staticmethod
    def _require_document_in_project(
        db: Session, project_id: str, document_id: str, trusted: UserContext
    ) -> Document:
        from iso_assistant.services.document_service import DocumentService

        doc = DocumentService.get_document(db, document_id, trusted)
        if doc is None or doc.project_id != project_id:
            raise JourneyStageError(
                "The document does not belong to this project.",
                error_code="DOCUMENT_NOT_IN_PROJECT",
            )
        return doc


__all__ = ["JourneyOrchestratorService"]