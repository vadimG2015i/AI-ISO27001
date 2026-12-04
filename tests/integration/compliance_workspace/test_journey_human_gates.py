"""TASK 7.6.2.5 - Human gates in the compliance workspace journey.

Proves that human-decision stages (J6 evidence verification and J8 human review)
cannot be auto-completed and that privilege is enforced per stage.
"""

from __future__ import annotations

import pytest

from iso_assistant.constants import UserRole
from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.journey.contracts import StageId
from iso_assistant.journey.errors import JourneyStageError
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


def _advance_to_j6(db, admin, pid):
    control = seed_control(db, "A.5.1")
    doc = seed_document(db, pid)
    seed_classification(db, pid, doc.id)
    passage = seed_passage(db, pid, doc.id)
    evidence = seed_evidence(db, pid, doc.id, passage)
    cs = seed_criterion_set(db, pid, control.id)
    state = Svc.start_journey(db, admin, pid, document_id=doc.id)
    jid = state.journey_id
    run_to_stage(db, admin, pid, jid, StageId.J2_UPLOAD)
    run_to_stage(db, admin, pid, jid, StageId.J3_INTELLIGENCE)
    Svc.begin_stage(db, admin, pid, jid, StageId.J4_SCOPE)
    state = Svc.complete_stage(
        db, admin, pid, jid, StageId.J4_SCOPE,
        result_refs={"assessment_id": cs.id},
    )
    run_to_stage(db, admin, pid, jid, StageId.J5_EVIDENCE_DISCOVERY)
    return jid, evidence, cs, control


def test_j6_blocks_until_every_evidence_reviewed(in_memory_db, sample_project):
    db = in_memory_db
    pid = sample_project.id
    admin = ctx(db, pid)
    jid, evidence, _cs, _control = _advance_to_j6(db, admin, pid)

    Svc.begin_stage(db, admin, pid, jid, StageId.J6_EVIDENCE_VERIFICATION)
    with pytest.raises(JourneyStageError):
        Svc.complete_stage(db, admin, pid, jid, StageId.J6_EVIDENCE_VERIFICATION)

    PassageEvidenceService.review_evidence(db, evidence.id, "ACCEPTED", admin)
    done = Svc.complete_stage(db, admin, pid, jid, StageId.J6_EVIDENCE_VERIFICATION)
    assert done.current_stage == StageId.J7_ASSESSMENT


def test_j8_blocks_until_snapshot_approved(in_memory_db, sample_project):
    db = in_memory_db
    pid = sample_project.id
    admin = ctx(db, pid)
    control = seed_control(db, "A.5.1")
    doc = seed_document(db, pid)
    seed_classification(db, pid, doc.id)
    passage = seed_passage(db, pid, doc.id)
    evidence = seed_evidence(db, pid, doc.id, passage)
    cs = seed_criterion_set(db, pid, control.id)
    seed_snapshot(db, pid, control.id, cs.id, version=1,
                  approval_status="PENDING_HUMAN")

    state = Svc.start_journey(db, admin, pid, document_id=doc.id)
    jid = state.journey_id
    run_to_stage(db, admin, pid, jid, StageId.J2_UPLOAD)
    run_to_stage(db, admin, pid, jid, StageId.J3_INTELLIGENCE)
    Svc.begin_stage(db, admin, pid, jid, StageId.J4_SCOPE)
    Svc.complete_stage(db, admin, pid, jid, StageId.J4_SCOPE,
                       result_refs={"assessment_id": cs.id})
    run_to_stage(db, admin, pid, jid, StageId.J5_EVIDENCE_DISCOVERY)
    Svc.begin_stage(db, admin, pid, jid, StageId.J6_EVIDENCE_VERIFICATION)
    PassageEvidenceService.review_evidence(db, evidence.id, "ACCEPTED", admin)
    Svc.complete_stage(db, admin, pid, jid, StageId.J6_EVIDENCE_VERIFICATION)
    run_to_stage(db, admin, pid, jid, StageId.J7_ASSESSMENT)

    Svc.begin_stage(db, admin, pid, jid, StageId.J8_HUMAN_REVIEW)
    with pytest.raises(JourneyStageError):
        Svc.complete_stage(db, admin, pid, jid, StageId.J8_HUMAN_REVIEW)

    seed_snapshot(db, pid, control.id, cs.id, version=2, approval_status="APPROVED")
    done = Svc.complete_stage(db, admin, pid, jid, StageId.J8_HUMAN_REVIEW)
    assert done.current_stage == StageId.J9_RISK_TREATMENT


def test_unprivileged_role_cannot_drive_human_stage(in_memory_db, sample_project):
    db = in_memory_db
    pid = sample_project.id
    admin = ctx(db, pid)
    doc = seed_document(db, pid)
    state = Svc.start_journey(db, admin, pid, document_id=doc.id)
    jid = state.journey_id

    viewer = ctx(db, pid, user_id="u-analyst", role=UserRole.ANALYST)
    with pytest.raises(UnauthorizedActionError):
        Svc.begin_stage(db, viewer, pid, jid, StageId.J6_EVIDENCE_VERIFICATION)