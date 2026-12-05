"""Journey Orchestrator hardening tests (TASK 7.6.2.2-A).

Behaviour-level tests for: concurrent start (DB guarantee), stale revision across
independent sessions, repeated operation keys, ambiguous-operation recovery, the
human-gate boundary, project isolation of linked objects, RBAC on public methods,
illegal transitions, safe retry, J9 skip and contract immutability.

Multi-session tests use a file-backed SQLite database so the two sessions use
independent connections (an in-memory ``:memory:`` engine shares one connection and
cannot exercise the conditional-UPDATE / unique-index guarantees).
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from iso_assistant.constants import UserRole
from iso_assistant.db.connection import Base
from iso_assistant.db.models import (
    AssessmentJob,
    AssessmentJobOperation,
    Document,
    DocumentClassification,
    Project,
)
from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.journey.contracts import JourneyStatus, StageId, StageState, StageStatus
from iso_assistant.journey.errors import (
    JourneyConflictError,
    JourneyNotFoundError,
    JourneyRecoveryRequiredError,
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


# ---------------------------------------------------------------------------
# File-backed multi-session fixture
# ---------------------------------------------------------------------------


@pytest.fixture()
def file_db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path/'j.db'}")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    s1 = Session()
    project = Project(name="P", organization_name="O")
    s1.add(project)
    s1.flush()
    ctx = _ctx(s1, project.id)
    s1.commit()
    try:
        yield engine, Session, project.id, ctx
    finally:
        s1.close()


# ---------------------------------------------------------------------------
# Concurrency: start_journey
# ---------------------------------------------------------------------------


def test_concurrent_start_single_active(file_db):
    engine, Session, project_id, ctx = file_db
    s1 = Session()
    s2 = Session()
    try:
        doc = _document(s1, project_id)
        s1.commit()
        a = Svc.start_journey(s1, ctx, project_id, document_id=doc.id)
        s1.commit()
        # Second independent session starts for the same project/document.
        b = Svc.start_journey(s2, ctx, project_id, document_id=doc.id)
        s2.commit()
        assert a.journey_id == b.journey_id
        assert s2.query(AssessmentJob).filter(
            AssessmentJob.project_id == project_id
        ).count() == 1
    finally:
        s1.close()
        s2.close()


def test_db_rejects_second_active_for_same_document(file_db):
    engine, Session, project_id, ctx = file_db
    s1 = Session()
    s2 = Session()
    try:
        doc = _document(s1, project_id)
        s1.commit()
        Svc.start_journey(s1, ctx, project_id, document_id=doc.id)
        s1.commit()
        # A raw second active insert for the same project/document must be rejected
        # by the partial unique index (the DB-level guarantee).
        s2.add(
            AssessmentJob(
                project_id=project_id,
                document_id=doc.id,
                status=JourneyStatus.RUNNING.value,
                current_stage=StageId.J2_UPLOAD.value,
                stage_state="[]",
                state_version=1,
                revision=1,
                started_by="u",
            )
        )
        with pytest.raises(IntegrityError):
            s2.flush()
    finally:
        s1.close()
        s2.close()


# ---------------------------------------------------------------------------
# Concurrency: stale revision across sessions
# ---------------------------------------------------------------------------


def test_stale_revision_across_sessions(file_db):
    engine, Session, project_id, ctx = file_db
    s1 = Session()
    s2 = Session()
    try:
        doc = _document(s1, project_id)
        s1.commit()
        state = Svc.start_journey(s1, ctx, project_id, document_id=doc.id)
        stale_revision = state.revision
        s1.commit()

        # s1 advances (revision increases).
        Svc.begin_stage(s1, ctx, project_id, state.journey_id, StageId.J2_UPLOAD)
        s1.commit()

        # s2 uses the stale revision -> conflict, no overwrite.
        with pytest.raises(JourneyConflictError):
            Svc.pause_journey(
                s2, ctx, project_id, state.journey_id,
                expected_revision=stale_revision,
            )
    finally:
        s1.close()
        s2.close()


# ---------------------------------------------------------------------------
# Operation records: repeated keys
# ---------------------------------------------------------------------------


def _op_key(stage: StageId) -> str:
    return f"{stage.value}:complete:default"


def test_repeated_success_is_idempotent(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    doc = _document(in_memory_db, sample_project.id)
    state = Svc.start_journey(in_memory_db, ctx, sample_project.id, document_id=doc.id)
    Svc.begin_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    Svc.complete_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    again = Svc.complete_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    assert again.current_stage == StageId.J3_INTELLIGENCE
    succeeded = in_memory_db.query(AssessmentJobOperation).filter(
        AssessmentJobOperation.journey_id == state.journey_id,
        AssessmentJobOperation.operation_key == _op_key(StageId.J2_UPLOAD),
        AssessmentJobOperation.status == "SUCCEEDED",
    ).count()
    assert succeeded == 1


def test_running_operation_blocks_and_failed_reclaims(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    doc = _document(in_memory_db, sample_project.id)
    state = Svc.start_journey(in_memory_db, ctx, sample_project.id, document_id=doc.id)
    Svc.begin_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)

    job = in_memory_db.query(AssessmentJob).filter(AssessmentJob.id == state.journey_id).one()
    in_memory_db.add(
        AssessmentJobOperation(
            journey_id=job.id, project_id=job.project_id, stage=StageId.J2_UPLOAD.value,
            operation_type="COMPLETE_STAGE", operation_key=_op_key(StageId.J2_UPLOAD),
            status="RUNNING", created_at=datetime.now(UTC), updated_at=datetime.now(UTC),
        )
    )
    in_memory_db.flush()
    # RUNNING duplicate -> conflict (not treated as success).
    with pytest.raises(JourneyConflictError):
        Svc.complete_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)

    # Flip to FAILED -> a controlled retry re-claims and completes.
    op = in_memory_db.query(AssessmentJobOperation).filter(
        AssessmentJobOperation.journey_id == job.id,
        AssessmentJobOperation.operation_key == _op_key(StageId.J2_UPLOAD),
    ).one()
    op.status = "FAILED"
    in_memory_db.flush()
    done = Svc.complete_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    assert done.current_stage == StageId.J3_INTELLIGENCE


def test_completed_stage_reconciles_lingering_running_op(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    doc = _document(in_memory_db, sample_project.id)
    state = Svc.start_journey(in_memory_db, ctx, sample_project.id, document_id=doc.id)
    Svc.begin_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    Svc.complete_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)

    # Simulate a crash that left the op RUNNING after the stage completed.
    job = in_memory_db.query(AssessmentJob).filter(AssessmentJob.id == state.journey_id).one()
    op = in_memory_db.query(AssessmentJobOperation).filter(
        AssessmentJobOperation.journey_id == job.id,
        AssessmentJobOperation.operation_key == _op_key(StageId.J2_UPLOAD),
    ).one()
    op.status = "RUNNING"
    in_memory_db.flush()

    # Re-completing the already-completed stage reconciles the op (no new row).
    Svc.complete_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    refreshed = in_memory_db.query(AssessmentJobOperation).filter(
        AssessmentJobOperation.journey_id == job.id,
        AssessmentJobOperation.operation_key == _op_key(StageId.J2_UPLOAD),
    ).one()
    assert refreshed.status == "SUCCEEDED"
    assert in_memory_db.query(AssessmentJobOperation).filter(
        AssessmentJobOperation.journey_id == job.id
    ).count() == 1


# ---------------------------------------------------------------------------
# Ambiguous operation / recovery
# ---------------------------------------------------------------------------


def test_recover_blocked_by_running_op_but_not_by_failed(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    state = Svc.start_journey(in_memory_db, ctx, sample_project.id)
    job = in_memory_db.query(AssessmentJob).filter(AssessmentJob.id == state.journey_id).one()
    job.status = JourneyStatus.RECOVERY_REQUIRED.value
    in_memory_db.add(
        AssessmentJobOperation(
            journey_id=job.id, project_id=job.project_id, stage=StageId.J2_UPLOAD.value,
            operation_type="COMPLETE_STAGE", operation_key="k", status="FAILED",
            created_at=datetime.now(UTC), updated_at=datetime.now(UTC),
        )
    )
    in_memory_db.flush()
    # FAILED is not ambiguous -> recovery proceeds.
    recovered = Svc.recover_journey(in_memory_db, ctx, sample_project.id, state.journey_id)
    assert recovered.status == JourneyStatus.RUNNING

    # Now with a RUNNING op -> recovery requires intervention.
    job.status = JourneyStatus.RECOVERY_REQUIRED.value
    in_memory_db.query(AssessmentJobOperation).filter(
        AssessmentJobOperation.journey_id == job.id
    ).one().status = "RUNNING"
    in_memory_db.flush()
    with pytest.raises(JourneyRecoveryRequiredError):
        Svc.recover_journey(in_memory_db, ctx, sample_project.id, state.journey_id)


# ---------------------------------------------------------------------------
# Human gate
# ---------------------------------------------------------------------------


def test_waiting_is_not_approval_and_real_state_required(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    # Journey with NO document yet.
    state = Svc.start_journey(in_memory_db, ctx, sample_project.id)
    Svc.begin_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    waiting = Svc.wait_for_user(
        in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD,
        reason="awaiting upload",
    )
    assert waiting.status == JourneyStatus.WAITING_FOR_USER
    # Completing while still waiting and without the real domain object is rejected.
    with pytest.raises(JourneyStageError):
        Svc.complete_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)

    # Provide the real domain state, then completion is allowed.
    doc = _document(in_memory_db, sample_project.id, hash_="hg")
    job = in_memory_db.query(AssessmentJob).filter(AssessmentJob.id == state.journey_id).one()
    job.document_id = doc.id
    in_memory_db.flush()
    done = Svc.complete_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    assert done.current_stage == StageId.J3_INTELLIGENCE


# ---------------------------------------------------------------------------
# Project isolation of linked objects
# ---------------------------------------------------------------------------


def test_start_rejects_foreign_document(in_memory_db, sample_project):
    other = Project(name="Other", organization_name="Other")
    in_memory_db.add(other)
    in_memory_db.flush()
    foreign_doc = _document(in_memory_db, other.id, hash_="foreign")
    ctx = _ctx(in_memory_db, sample_project.id)
    # DocumentService enforces project access and raises an access error (no leak).
    with pytest.raises(UnauthorizedActionError):
        Svc.start_journey(in_memory_db, ctx, sample_project.id, document_id=foreign_doc.id)


# ---------------------------------------------------------------------------
# RBAC on public methods
# ---------------------------------------------------------------------------


def test_non_member_denied_on_all_public_methods(in_memory_db, sample_project):
    other = Project(name="Other", organization_name="Other")
    in_memory_db.add(other)
    in_memory_db.flush()
    outsider = _ctx(in_memory_db, other.id, user_id="u-outsider")
    jid = "does-not-matter"
    calls = [
        lambda: Svc.start_journey(in_memory_db, outsider, sample_project.id),
        lambda: Svc.get_journey(in_memory_db, outsider, sample_project.id, jid),
        lambda: Svc.list_journeys(in_memory_db, outsider, sample_project.id),
        lambda: Svc.pause_journey(in_memory_db, outsider, sample_project.id, jid),
        lambda: Svc.resume_journey(in_memory_db, outsider, sample_project.id, jid),
        lambda: Svc.cancel_journey(in_memory_db, outsider, sample_project.id, jid),
        lambda: Svc.begin_stage(in_memory_db, outsider, sample_project.id, jid, StageId.J2_UPLOAD),
        lambda: Svc.complete_stage(in_memory_db, outsider, sample_project.id, jid, StageId.J2_UPLOAD),
        lambda: Svc.wait_for_user(in_memory_db, outsider, sample_project.id, jid, StageId.J2_UPLOAD),
        lambda: Svc.fail_stage(in_memory_db, outsider, sample_project.id, jid, StageId.J2_UPLOAD),
        lambda: Svc.skip_stage(in_memory_db, outsider, sample_project.id, jid, StageId.J9_RISK_TREATMENT),
        lambda: Svc.retry_stage(in_memory_db, outsider, sample_project.id, jid, StageId.J2_UPLOAD),
        lambda: Svc.recover_journey(in_memory_db, outsider, sample_project.id, jid),
        lambda: Svc.get_next_action(in_memory_db, outsider, sample_project.id, jid),
    ]
    for call in calls:
        with pytest.raises(UnauthorizedActionError):
            call()


def test_stage_permission_enforced(in_memory_db, sample_project):
    # ANALYST lacks REVIEW_GAP_ASSESSMENT required by J6.
    analyst = _ctx(in_memory_db, sample_project.id, user_id="u-analyst", role=UserRole.ANALYST)
    state = Svc.start_journey(in_memory_db, analyst, sample_project.id)
    with pytest.raises(UnauthorizedActionError):
        Svc.begin_stage(
            in_memory_db, analyst, sample_project.id, state.journey_id,
            StageId.J6_EVIDENCE_VERIFICATION,
        )


# ---------------------------------------------------------------------------
# Illegal transitions & safe retry
# ---------------------------------------------------------------------------


def test_illegal_transitions_rejected(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    doc = _document(in_memory_db, sample_project.id)
    state = Svc.start_journey(in_memory_db, ctx, sample_project.id, document_id=doc.id)
    # Complete a PENDING stage -> rejected.
    with pytest.raises(JourneyTransitionError):
        Svc.complete_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    # Skip a mandatory stage -> rejected.
    with pytest.raises(JourneyTransitionError):
        Svc.skip_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    # Cancel then resume -> rejected (terminal).
    Svc.cancel_journey(in_memory_db, ctx, sample_project.id, state.journey_id)
    with pytest.raises(JourneyTransitionError):
        Svc.resume_journey(in_memory_db, ctx, sample_project.id, state.journey_id)


def test_safe_retry_after_failure(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    doc = _document(in_memory_db, sample_project.id)
    state = Svc.start_journey(in_memory_db, ctx, sample_project.id, document_id=doc.id)
    Svc.begin_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    failed = Svc.fail_stage(
        in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD,
        sanitized_error="boom",
    )
    assert failed.status == JourneyStatus.FAILED
    retried = Svc.retry_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    assert retried.status == JourneyStatus.RUNNING
    done = Svc.complete_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    assert done.current_stage == StageId.J3_INTELLIGENCE


def test_completed_stage_not_reexecuted(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    doc = _document(in_memory_db, sample_project.id)
    state = Svc.start_journey(in_memory_db, ctx, sample_project.id, document_id=doc.id)
    Svc.begin_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    done = Svc.complete_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    rev = done.revision
    again = Svc.complete_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    assert again.revision == rev  # no state change / no re-execution


# ---------------------------------------------------------------------------
# Contract immutability
# ---------------------------------------------------------------------------


def test_result_refs_is_immutable_and_serializes():
    source = {"document_id": "d1"}
    stage = StageState(stage=StageId.J2_UPLOAD, status=StageStatus.COMPLETED, result_refs=source)
    # Mutating the original input dict must not affect the model.
    source["document_id"] = "hacked"
    assert stage.result_refs["document_id"] == "d1"
    # The mapping itself rejects mutation.
    with pytest.raises(TypeError):
        stage.result_refs["document_id"] = "x"
    # JSON round-trip still works.
    dumped = stage.model_dump(mode="json")
    assert dumped["result_refs"] == {"document_id": "d1"}
    restored = StageState.model_validate(dumped)
    assert restored.result_refs["document_id"] == "d1"