"""TASK 7.6.2.5 - Full J2 -> J10 end-to-end compliance workspace journey.

Drives the real :class:`JourneyOrchestratorService` through every stage using the
real authoritative domain services for verification (document intelligence,
passage evidence, compliance assessment and the assessment report service). Only
test *data* is seeded; the journey, verification and persistence are real.
"""

from __future__ import annotations

import pytest

from iso_assistant.journey.contracts import JourneyStatus, StageId, StageStatus
from iso_assistant.journey.errors import JourneyStageError
from iso_assistant.services.assessment_report_service import AssessmentReportService
from iso_assistant.services.journey_orchestrator_service import (
    JourneyOrchestratorService as Svc,
)
from iso_assistant.services.passage_evidence_service import PassageEvidenceService
from tests.integration.compliance_workspace._journey_fixtures import (
    ctx,
    run_to_stage,
    seed_classification,
    seed_control,
    seed_criterion_set,
    seed_document,
    seed_evidence,
    seed_passage,
    seed_snapshot,
)


def _status(state, stage):
    return next(s for s in state.stage_statuses if s.stage == stage).status


def test_full_journey_j2_through_j10(in_memory_db, sample_project):
    db = in_memory_db
    pid = sample_project.id
    admin = ctx(db, pid)

    control = seed_control(db, "A.5.1")
    doc = seed_document(db, pid)
    seed_classification(db, pid, doc.id, status="COMPLETED")
    passage = seed_passage(db, pid, doc.id)
    evidence = seed_evidence(db, pid, doc.id, passage, status="PROPOSED")
    criterion_set = seed_criterion_set(db, pid, control.id, verified=True)
    seed_snapshot(db, pid, control.id, criterion_set.id, version=1,
                  approval_status="PENDING_HUMAN")

    state = Svc.start_journey(db, admin, pid, document_id=doc.id)
    jid = state.journey_id
    assert state.current_stage == StageId.J2_UPLOAD

    # J2 - Upload: document present in project.
    state = run_to_stage(db, admin, pid, jid, StageId.J2_UPLOAD)
    assert state.current_stage == StageId.J3_INTELLIGENCE
    assert _status(state, StageId.J2_UPLOAD) == StageStatus.COMPLETED

    # J3 - Intelligence: classification COMPLETED.
    state = run_to_stage(db, admin, pid, jid, StageId.J3_INTELLIGENCE)
    assert state.current_stage == StageId.J4_SCOPE

    # J4 - Scope: criterion set id arrives via result_refs and is persisted.
    Svc.begin_stage(db, admin, pid, jid, StageId.J4_SCOPE)
    state = Svc.complete_stage(
        db, admin, pid, jid, StageId.J4_SCOPE,
        result_refs={"assessment_id": criterion_set.id},
    )
    assert state.current_stage == StageId.J5_EVIDENCE_DISCOVERY

    # J5 - Evidence discovery: candidate evidence exists.
    state = run_to_stage(db, admin, pid, jid, StageId.J5_EVIDENCE_DISCOVERY)
    assert state.current_stage == StageId.J6_EVIDENCE_VERIFICATION

    # J6 - Verification: cannot complete while evidence is unreviewed.
    Svc.begin_stage(db, admin, pid, jid, StageId.J6_EVIDENCE_VERIFICATION)
    with pytest.raises(JourneyStageError):
        Svc.complete_stage(db, admin, pid, jid, StageId.J6_EVIDENCE_VERIFICATION)
    # Human decision through the real evidence service.
    PassageEvidenceService.review_evidence(
        db, evidence.id, "ACCEPTED", admin, notes="accepted in E2E"
    )
    state = Svc.complete_stage(db, admin, pid, jid, StageId.J6_EVIDENCE_VERIFICATION)
    assert state.current_stage == StageId.J7_ASSESSMENT

    # J7 - Assessment: a snapshot exists for the criterion set's control.
    state = run_to_stage(db, admin, pid, jid, StageId.J7_ASSESSMENT)
    assert state.current_stage == StageId.J8_HUMAN_REVIEW

    # J8 - Human review: pending snapshot blocks completion.
    Svc.begin_stage(db, admin, pid, jid, StageId.J8_HUMAN_REVIEW)
    with pytest.raises(JourneyStageError):
        Svc.complete_stage(db, admin, pid, jid, StageId.J8_HUMAN_REVIEW)
    # Approve by writing the next immutable snapshot version.
    seed_snapshot(db, pid, control.id, criterion_set.id, version=2,
                  approval_status="APPROVED")
    state = Svc.complete_stage(db, admin, pid, jid, StageId.J8_HUMAN_REVIEW)
    assert state.current_stage == StageId.J9_RISK_TREATMENT

    # J9 - Risk treatment: optional, explicitly skipped with a reason.
    state = Svc.skip_stage(
        db, admin, pid, jid, StageId.J9_RISK_TREATMENT,
        reason="No risk treatment required for this pilot.",
    )
    assert state.current_stage == StageId.J10_REPORT
    assert _status(state, StageId.J9_RISK_TREATMENT) == StageStatus.SKIPPED

    # J10 - Report: generate through the real report service, then complete.
    report = AssessmentReportService.generate_report(db, admin, pid)
    Svc.begin_stage(db, admin, pid, jid, StageId.J10_REPORT)
    state = Svc.complete_stage(
        db, admin, pid, jid, StageId.J10_REPORT,
        result_refs={"report_id": report.report_id},
    )

    assert state.status == JourneyStatus.COMPLETED
    assert state.completed_at is not None
    assert _status(state, StageId.J10_REPORT) == StageStatus.COMPLETED
    assert all(
        s.status in (StageStatus.COMPLETED, StageStatus.SKIPPED)
        for s in state.stage_statuses
    )