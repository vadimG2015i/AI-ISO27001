"""Journey Orchestrator service tests (TASK 7.6.2.2).

Covers persistence, RBAC/project isolation, lifecycle & stage transitions,
verification-based completion, idempotency, optimistic concurrency, recovery,
audit and the human-gate boundary. Domain truth is read through the real
services; only test *data* (documents, classifications) is seeded directly.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from iso_assistant.constants import UserRole
from iso_assistant.db.models import (
    AssessmentJob,
    AssessmentJobOperation,
    AuditLog,
    Document,
    DocumentClassification,
    Project,
)
from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.journey.contracts import JourneyStatus, StageId, StageStatus
from iso_assistant.journey.errors import (
    JourneyConflictError,
    JourneyNotFoundError,
    JourneyStageError,
    JourneyTransitionError,
)
from iso_assistant.services.journey_orchestrator_service import (
    JourneyOrchestratorService as Svc,
)
from tests.conftest import make_user_context


def _ctx(db, project_id, user_id="u-admin", role=UserRole.ADMINISTRATOR):
    return make_user_context(db, user_id, role, project_id)


def _document(db, project_id, *, hash_="h1"):
    doc = Document(
        project_id=project_id,
        filename="a.pdf",
        file_type="PDF",
        file_hash=hash_,
        file_size_bytes=10,
        extraction_status="SUCCESS",
    )
    db.add(doc)
    db.flush()
    return doc


def _classification(db, project_id, document_id, *, status="COMPLETED"):
    row = DocumentClassification(
        project_id=project_id,
        document_id=document_id,
        category="POLICY",
        status=status,
        review_status="PROPOSED",
    )
    db.add(row)
    db.flush()
    return row


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------


def test_start_and_get_persists(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    state = Svc.start_journey(in_memory_db, ctx, sample_project.id)
    assert state.status == JourneyStatus.READY
    assert state.current_stage == StageId.J2_UPLOAD
    in_memory_db.commit()

    fetched = Svc.get_journey(in_memory_db, ctx, sample_project.id, state.journey_id)
    assert fetched.journey_id == state.journey_id
    assert fetched.status == JourneyStatus.READY


def test_start_is_idempotent(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    a = Svc.start_journey(in_memory_db, ctx, sample_project.id)
    b = Svc.start_journey(in_memory_db, ctx, sample_project.id)
    assert a.journey_id == b.journey_id
    assert in_memory_db.query(AssessmentJob).count() == 1


def test_list_journeys(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    Svc.start_journey(in_memory_db, ctx, sample_project.id)
    rows = Svc.list_journeys(in_memory_db, ctx, sample_project.id)
    assert len(rows) == 1


# ---------------------------------------------------------------------------
# RBAC / isolation
# ---------------------------------------------------------------------------


def test_non_member_cannot_start(in_memory_db, sample_project):
    other = Project(name="Other", organization_name="Other")
    in_memory_db.add(other)
    in_memory_db.flush()
    outsider = _ctx(in_memory_db, other.id, user_id="u-outsider")
    with pytest.raises(UnauthorizedActionError):
        Svc.start_journey(in_memory_db, outsider, sample_project.id)


def test_cross_project_journey_hidden(in_memory_db, sample_project):
    admin = _ctx(in_memory_db, sample_project.id)
    state = Svc.start_journey(in_memory_db, admin, sample_project.id)
    in_memory_db.commit()

    other = Project(name="Other", organization_name="Other")
    in_memory_db.add(other)
    in_memory_db.flush()
    other_ctx = _ctx(in_memory_db, other.id, user_id="u-other")
    with pytest.raises(JourneyNotFoundError):
        Svc.get_journey(in_memory_db, other_ctx, other.id, state.journey_id)


# ---------------------------------------------------------------------------
# Stage progression & verification
# ---------------------------------------------------------------------------


def test_complete_j2_requires_document(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    state = Svc.start_journey(in_memory_db, ctx, sample_project.id)
    Svc.begin_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    # No document yet -> stage cannot complete.
    with pytest.raises(JourneyStageError):
        Svc.complete_stage(
            in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD
        )


def test_complete_j2_with_document(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    doc = _document(in_memory_db, sample_project.id)
    state = Svc.start_journey(in_memory_db, ctx, sample_project.id, document_id=doc.id)
    Svc.begin_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    done = Svc.complete_stage(
        in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD
    )
    assert done.current_stage == StageId.J3_INTELLIGENCE
    j2 = next(s for s in done.stage_statuses if s.stage == StageId.J2_UPLOAD)
    assert j2.status == StageStatus.COMPLETED


def test_complete_j3_requires_classification(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    doc = _document(in_memory_db, sample_project.id, hash_="h2")
    state = Svc.start_journey(in_memory_db, ctx, sample_project.id, document_id=doc.id)
    # complete J2
    Svc.begin_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    state = Svc.complete_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    # J3 without classification
    Svc.begin_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J3_INTELLIGENCE)
    with pytest.raises(JourneyStageError):
        Svc.complete_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J3_INTELLIGENCE)
    # add classification and retry
    _classification(in_memory_db, sample_project.id, doc.id, status="COMPLETED")
    done = Svc.complete_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J3_INTELLIGENCE)
    assert done.current_stage == StageId.J4_SCOPE


def test_complete_is_idempotent(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    doc = _document(in_memory_db, sample_project.id)
    state = Svc.start_journey(in_memory_db, ctx, sample_project.id, document_id=doc.id)
    Svc.begin_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    Svc.complete_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    again = Svc.complete_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    assert again.current_stage == StageId.J3_INTELLIGENCE
    # only one successful operation row for J2
    ops = (
        in_memory_db.query(AssessmentJobOperation)
        .filter(AssessmentJobOperation.stage == StageId.J2_UPLOAD.value)
        .all()
    )
    assert len([o for o in ops if o.status == "SUCCEEDED"]) == 1


# ---------------------------------------------------------------------------
# Concurrency / revision
# ---------------------------------------------------------------------------


def test_stale_revision_rejected(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    doc = _document(in_memory_db, sample_project.id)
    state = Svc.start_journey(in_memory_db, ctx, sample_project.id, document_id=doc.id)
    Svc.begin_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    with pytest.raises(JourneyConflictError):
        Svc.pause_journey(
            in_memory_db, ctx, sample_project.id, state.journey_id,
            expected_revision=999,
        )


def test_double_begin_stage_conflicts(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    doc = _document(in_memory_db, sample_project.id)
    state = Svc.start_journey(in_memory_db, ctx, sample_project.id, document_id=doc.id)
    Svc.begin_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    # beginning an already-RUNNING stage is not an allowed transition
    with pytest.raises(JourneyTransitionError):
        Svc.begin_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)


# ---------------------------------------------------------------------------
# Human gate, skip, pause/resume/cancel
# ---------------------------------------------------------------------------


def test_wait_for_user_then_complete(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    doc = _document(in_memory_db, sample_project.id)
    state = Svc.start_journey(in_memory_db, ctx, sample_project.id, document_id=doc.id)
    Svc.begin_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    waiting = Svc.wait_for_user(
        in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD,
        reason="confirm scope",
    )
    assert waiting.status == JourneyStatus.WAITING_FOR_USER
    done = Svc.complete_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    assert done.current_stage == StageId.J3_INTELLIGENCE


def test_skip_only_risk_stage(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    state = Svc.start_journey(in_memory_db, ctx, sample_project.id)
    with pytest.raises(JourneyTransitionError):
        Svc.skip_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)


def test_pause_resume_cancel(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    state = Svc.start_journey(in_memory_db, ctx, sample_project.id)
    # READY -> RUNNING via begin
    Svc.begin_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    paused = Svc.pause_journey(in_memory_db, ctx, sample_project.id, state.journey_id)
    assert paused.status == JourneyStatus.PAUSED
    resumed = Svc.resume_journey(in_memory_db, ctx, sample_project.id, state.journey_id)
    assert resumed.status == JourneyStatus.RUNNING
    cancelled = Svc.cancel_journey(in_memory_db, ctx, sample_project.id, state.journey_id)
    assert cancelled.status == JourneyStatus.CANCELLED


def test_completed_is_terminal(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    state = Svc.start_journey(in_memory_db, ctx, sample_project.id)
    Svc.cancel_journey(in_memory_db, ctx, sample_project.id, state.journey_id)
    with pytest.raises(JourneyTransitionError):
        Svc.resume_journey(in_memory_db, ctx, sample_project.id, state.journey_id)


# ---------------------------------------------------------------------------
# Recovery
# ---------------------------------------------------------------------------


def test_recover_requires_intervention_when_operation_in_flight(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    state = Svc.start_journey(in_memory_db, ctx, sample_project.id)
    job = in_memory_db.query(AssessmentJob).filter(AssessmentJob.id == state.journey_id).one()
    job.status = JourneyStatus.RECOVERY_REQUIRED.value
    in_memory_db.add(
        AssessmentJobOperation(
            journey_id=job.id, project_id=job.project_id, stage=StageId.J2_UPLOAD.value,
            operation_type="COMPLETE_STAGE", operation_key="k", status="RUNNING",
            created_at=datetime.now(UTC), updated_at=datetime.now(UTC),
        )
    )
    in_memory_db.flush()
    from iso_assistant.journey.errors import JourneyRecoveryRequiredError

    with pytest.raises(JourneyRecoveryRequiredError):
        Svc.recover_journey(in_memory_db, ctx, sample_project.id, state.journey_id)


# ---------------------------------------------------------------------------
# Audit
# ---------------------------------------------------------------------------


def test_audit_events_recorded(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    state = Svc.start_journey(in_memory_db, ctx, sample_project.id)
    in_memory_db.flush()
    actions = {
        row.action
        for row in in_memory_db.query(AuditLog)
        .filter(AuditLog.entity_id == state.journey_id)
        .all()
    }
    assert "JOURNEY_CREATED" in actions