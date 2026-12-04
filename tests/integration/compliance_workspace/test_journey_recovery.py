"""TASK 7.6.2.5 - Crash recovery and reconciliation for the journey."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from iso_assistant.db.models import AssessmentJob, AssessmentJobOperation
from iso_assistant.journey.contracts import JourneyStatus, StageId
from iso_assistant.journey.errors import JourneyRecoveryRequiredError
from iso_assistant.services.journey_orchestrator_service import (
    JourneyOrchestratorService as Svc,
)
from tests.integration.compliance_workspace._journey_fixtures import ctx, seed_document


def _running_op(db, job, *, key="k", stage=StageId.J2_UPLOAD):
    db.add(
        AssessmentJobOperation(
            journey_id=job.id,
            project_id=job.project_id,
            stage=stage.value,
            operation_type="COMPLETE_STAGE",
            operation_key=key,
            status="RUNNING",
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
    )
    db.flush()


def test_clean_recovery_resumes(in_memory_db, sample_project):
    db = in_memory_db
    pid = sample_project.id
    admin = ctx(db, pid)
    doc = seed_document(db, pid)
    state = Svc.start_journey(db, admin, pid, document_id=doc.id)
    job = db.query(AssessmentJob).filter(AssessmentJob.id == state.journey_id).one()
    job.status = JourneyStatus.RECOVERY_REQUIRED.value
    db.flush()

    recovered = Svc.recover_journey(db, admin, pid, state.journey_id)
    assert recovered.status == JourneyStatus.RUNNING


def test_recovery_blocked_by_inflight_operation(in_memory_db, sample_project):
    db = in_memory_db
    pid = sample_project.id
    admin = ctx(db, pid)
    doc = seed_document(db, pid)
    state = Svc.start_journey(db, admin, pid, document_id=doc.id)
    job = db.query(AssessmentJob).filter(AssessmentJob.id == state.journey_id).one()
    job.status = JourneyStatus.RECOVERY_REQUIRED.value
    _running_op(db, job)
    db.flush()

    with pytest.raises(JourneyRecoveryRequiredError):
        Svc.recover_journey(db, admin, pid, state.journey_id)


def test_idempotent_complete_reconciles_orphan_running_op(in_memory_db, sample_project):
    """A crash after the journey advanced but before the op row closed is healed."""
    db = in_memory_db
    pid = sample_project.id
    admin = ctx(db, pid)
    doc = seed_document(db, pid)
    state = Svc.start_journey(db, admin, pid, document_id=doc.id)
    jid = state.journey_id
    Svc.begin_stage(db, admin, pid, jid, StageId.J2_UPLOAD)
    Svc.complete_stage(db, admin, pid, jid, StageId.J2_UPLOAD)

    # Simulate the crash window: the stage advanced but its op row was left RUNNING.
    orphan_key = Svc._derive_operation_key(StageId.J2_UPLOAD, {})
    op = (
        db.query(AssessmentJobOperation)
        .filter(
            AssessmentJobOperation.journey_id == jid,
            AssessmentJobOperation.operation_key == orphan_key,
        )
        .one()
    )
    op.status = "RUNNING"
    db.flush()

    # Re-completing the already-completed stage reconciles the orphan op.
    again = Svc.complete_stage(db, admin, pid, jid, StageId.J2_UPLOAD)
    assert again.current_stage == StageId.J3_INTELLIGENCE
    statuses = [
        o.status
        for o in db.query(AssessmentJobOperation)
        .filter(AssessmentJobOperation.journey_id == jid)
        .all()
    ]
    assert "RUNNING" not in statuses