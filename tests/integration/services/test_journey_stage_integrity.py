"""Journey stage-integrity & domain-gate regression tests (TASK 7.6.2.2-B).

Reproduces the audited defects: acting on a non-current/future stage, terminal-journey
mutation, J9 auto-completion, and incomplete J6/J8 domain gates. Uses real domain
models as the source of truth (PassageEvidence, AssessmentCriterionSet,
AssessmentSnapshot); only test data is seeded directly.
"""

from __future__ import annotations

import json

import pytest

from iso_assistant.constants import UserRole
from iso_assistant.db.models import (
    AssessmentCriterionSet,
    AssessmentJob,
    AssessmentSnapshot,
    Document,
    ISOControl,
    PassageEvidence,
)
from iso_assistant.journey.contracts import STAGE_ORDER, JourneyStatus, StageId, StageStatus
from iso_assistant.journey.errors import JourneyStageError, JourneyTransitionError
from iso_assistant.services.journey_orchestrator_service import (
    JourneyOrchestratorService as Svc,
)
from tests.conftest import make_user_context


def _ctx(db, project_id, user_id="u-admin", role=UserRole.ADMINISTRATOR):
    return make_user_context(db, user_id, role, project_id)


def _document(db, project_id, *, hash_="h1"):
    doc = Document(
        project_id=project_id, filename="a.pdf", file_type="PDF",
        file_hash=hash_, file_size_bytes=10, extraction_status="SUCCESS",
    )
    db.add(doc)
    db.flush()
    return doc


def _evidence(db, project_id, document_id, *, status="PROPOSED", key="k1"):
    ev = PassageEvidence(
        project_id=project_id, document_id=document_id, passage_key=key,
        source_quote="q", start_offset=0, end_offset=1, content_hash="c",
        origin="MANUAL", status=status, created_by="u",
    )
    db.add(ev)
    db.flush()
    return ev


def _control(db, control_id="A.5.1"):
    ctrl = db.query(ISOControl).filter(ISOControl.id == control_id).one_or_none()
    if ctrl is None:
        ctrl = ISOControl(
            id=control_id, category="Annex A", theme="Organizational",
            title="Control", standard_version="ISO/IEC 27001:2022", is_active=True,
        )
        db.add(ctrl)
        db.flush()
    return ctrl


def _criterion_set(db, project_id, control_id="A.5.1"):
    cs = AssessmentCriterionSet(
        project_id=project_id, control_id=control_id, scope="CONTROL",
        set_version="1.0", source_type="MANUAL", source_title="t",
        criteria_fingerprint="f", created_by="u",
    )
    db.add(cs)
    db.flush()
    return cs


def _snapshot(db, project_id, control_id, *, approval_status="PENDING_HUMAN", version=1):
    snap = AssessmentSnapshot(
        project_id=project_id, control_id=control_id, snapshot_version=version,
        schema_version="1.0", algorithm_version="1.0", status="CONFORMITY",
        rationale="r", evidence_fingerprint="f", approval_status=approval_status,
        created_by="u",
    )
    db.add(snap)
    db.flush()
    return snap


def _fast_forward(db, job, to_stage, *, document_id=None, assessment_id=None,
                  to_status=StageStatus.RUNNING):
    """Set the journey to ``to_stage`` with prior stages COMPLETED."""

    states = []
    for stage in STAGE_ORDER:
        if stage == to_stage:
            status = to_status
        elif STAGE_ORDER.index(stage) < STAGE_ORDER.index(to_stage):
            status = StageStatus.COMPLETED
        else:
            status = StageStatus.PENDING
        states.append(
            {"stage": stage.value, "status": status.value, "required_permission": None,
             "waiting_reason": "", "result_refs": {}, "error_code": None,
             "sanitized_error": None, "started_at": None, "finished_at": None}
        )
    job.current_stage = to_stage.value
    job.status = JourneyStatus.RUNNING.value
    job.stage_state = json.dumps(states)
    if document_id is not None:
        job.document_id = document_id
    if assessment_id is not None:
        job.assessment_id = assessment_id
    db.flush()
    return job


# ---------------------------------------------------------------------------
# 3. Stage sequence
# ---------------------------------------------------------------------------


def test_cannot_act_on_future_stage(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    state = Svc.start_journey(in_memory_db, ctx, sample_project.id)  # current J2
    jid = state.journey_id
    with pytest.raises(JourneyTransitionError):
        Svc.wait_for_user(in_memory_db, ctx, sample_project.id, jid, StageId.J3_INTELLIGENCE)
    with pytest.raises(JourneyTransitionError):
        Svc.fail_stage(in_memory_db, ctx, sample_project.id, jid, StageId.J3_INTELLIGENCE)
    with pytest.raises(JourneyTransitionError):
        Svc.retry_stage(in_memory_db, ctx, sample_project.id, jid, StageId.J3_INTELLIGENCE)
    with pytest.raises(JourneyTransitionError):
        Svc.complete_stage(in_memory_db, ctx, sample_project.id, jid, StageId.J3_INTELLIGENCE)
    with pytest.raises(JourneyTransitionError):
        Svc.skip_stage(
            in_memory_db, ctx, sample_project.id, jid, StageId.J9_RISK_TREATMENT,
            reason="no risk work",
        )


def test_cannot_skip_j9_before_mandatory_stages(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    state = Svc.start_journey(in_memory_db, ctx, sample_project.id)  # current J2
    with pytest.raises(JourneyTransitionError):
        Svc.skip_stage(
            in_memory_db, ctx, sample_project.id, state.journey_id,
            StageId.J9_RISK_TREATMENT, reason="no risk work",
        )


def test_cannot_modify_completed_stage_or_terminal_journey(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    doc = _document(in_memory_db, sample_project.id)
    state = Svc.start_journey(in_memory_db, ctx, sample_project.id, document_id=doc.id)
    Svc.begin_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    Svc.complete_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    # current is now J3; acting on completed J2 is rejected.
    with pytest.raises(JourneyTransitionError):
        Svc.fail_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J2_UPLOAD)
    # terminal journey cannot be mutated.
    Svc.cancel_journey(in_memory_db, ctx, sample_project.id, state.journey_id)
    with pytest.raises(JourneyTransitionError):
        Svc.begin_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J3_INTELLIGENCE)
    with pytest.raises(JourneyTransitionError):
        Svc.fail_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J3_INTELLIGENCE)


# ---------------------------------------------------------------------------
# 4. J9 — Option B (skip only)
# ---------------------------------------------------------------------------


def test_j9_cannot_be_completed_only_skipped(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    state = Svc.start_journey(in_memory_db, ctx, sample_project.id)
    job = in_memory_db.query(AssessmentJob).filter(AssessmentJob.id == state.journey_id).one()
    _fast_forward(in_memory_db, job, StageId.J9_RISK_TREATMENT)
    # complete_stage must be rejected (no auto-verifiable risk criterion).
    with pytest.raises(JourneyStageError):
        Svc.complete_stage(
            in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J9_RISK_TREATMENT
        )
    # skip requires a reason (J9 not yet started -> PENDING).
    _fast_forward(in_memory_db, job, StageId.J9_RISK_TREATMENT, to_status=StageStatus.PENDING)
    with pytest.raises(JourneyTransitionError):
        Svc.skip_stage(
            in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J9_RISK_TREATMENT
        )
    # skip with reason advances to J10.
    done = Svc.skip_stage(
        in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J9_RISK_TREATMENT,
        reason="no applicable risk work",
    )
    assert done.current_stage == StageId.J10_REPORT


# ---------------------------------------------------------------------------
# 5. J6 — evidence completeness
# ---------------------------------------------------------------------------


def test_j6_requires_all_evidence_reviewed(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    doc = _document(in_memory_db, sample_project.id)

    # No evidence -> not satisfied.
    state = Svc.start_journey(in_memory_db, ctx, sample_project.id, document_id=doc.id)
    job = in_memory_db.query(AssessmentJob).filter(AssessmentJob.id == state.journey_id).one()
    _fast_forward(in_memory_db, job, StageId.J6_EVIDENCE_VERIFICATION, document_id=doc.id)
    with pytest.raises(JourneyStageError):
        Svc.complete_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J6_EVIDENCE_VERIFICATION)

    # One reviewed, one not -> still not satisfied.
    _evidence(in_memory_db, sample_project.id, doc.id, status="ACCEPTED", key="k1")
    _evidence(in_memory_db, sample_project.id, doc.id, status="PROPOSED", key="k2")
    with pytest.raises(JourneyStageError):
        Svc.complete_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J6_EVIDENCE_VERIFICATION)

    # All reviewed -> satisfied.
    in_memory_db.query(PassageEvidence).filter(
        PassageEvidence.project_id == sample_project.id,
        PassageEvidence.passage_key == "k2",
    ).one().status = "REJECTED"
    in_memory_db.flush()
    done = Svc.complete_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J6_EVIDENCE_VERIFICATION)
    assert done.current_stage == StageId.J7_ASSESSMENT


# ---------------------------------------------------------------------------
# 6. J8 — human review completeness (latest snapshot decided)
# ---------------------------------------------------------------------------


def test_j8_requires_current_snapshot_decision(in_memory_db, sample_project):
    ctx = _ctx(in_memory_db, sample_project.id)
    _control(in_memory_db, "A.5.1")
    cs = _criterion_set(in_memory_db, sample_project.id, control_id="A.5.1")

    state = Svc.start_journey(in_memory_db, ctx, sample_project.id)
    job = in_memory_db.query(AssessmentJob).filter(AssessmentJob.id == state.journey_id).one()
    _fast_forward(in_memory_db, job, StageId.J8_HUMAN_REVIEW, assessment_id=cs.id)

    # No snapshot -> not satisfied.
    with pytest.raises(JourneyStageError):
        Svc.complete_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J8_HUMAN_REVIEW)

    # Pending snapshot -> not satisfied.
    _snapshot(in_memory_db, sample_project.id, "A.5.1", approval_status="PENDING_HUMAN")
    in_memory_db.flush()
    with pytest.raises(JourneyStageError):
        Svc.complete_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J8_HUMAN_REVIEW)

    # A newer APPROVED snapshot -> satisfied (latest wins).
    _snapshot(in_memory_db, sample_project.id, "A.5.1", approval_status="APPROVED", version=2)
    in_memory_db.flush()
    done = Svc.complete_stage(in_memory_db, ctx, sample_project.id, state.journey_id, StageId.J8_HUMAN_REVIEW)
    assert done.current_stage == StageId.J9_RISK_TREATMENT