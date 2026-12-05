"""Risk treatment effectiveness, residual risk and acceptance tests (7.5.1)."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from iso_assistant.constants import UserRole
from iso_assistant.db.models import (
    AuditLog,
    Document,
    DocumentPassage,
    ISOControl,
    PassageEvidence,
    Project,
    Risk,
)
from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.risk.contracts import (
    ImplementationStatus,
    ResidualRiskConfidence,
    RiskAcceptanceDecisionStatus,
    RiskAcceptanceError,
    RiskLifecycleStatus,
    TreatmentEffectivenessResult,
    TreatmentOption,
)
from iso_assistant.services.risk_assessment_service import RiskAssessmentService
from iso_assistant.soa.implementation_service import ControlImplementationService
from iso_assistant.soa.service import StatementOfApplicabilityService
from tests.conftest import make_user_context

TEXT = "The treatment is implemented and independently tested."


def _context(db, project_id, user_id, role=UserRole.ADMINISTRATOR):
    return make_user_context(db, user_id, role, project_id)


def _risk(db, ctx, project_id):
    view = RiskAssessmentService.create_risk(
        db, ctx, project_id, title="Access risk", risk_category="Access"
    )
    RiskAssessmentService.assess_risk(
        db, ctx, project_id, view.risk_id, likelihood=4, impact=5
    )
    return view


def _complete_treatment(db, ctx, project_id, risk_id):
    planned = RiskAssessmentService.create_treatment_plan(
        db,
        ctx,
        project_id,
        risk_id,
        treatment_option=TreatmentOption.MODIFY,
        treatment_plan="Apply MFA and review access.",
        responsible_user_id=ctx.user_id,
        expected_residual_likelihood=2,
        expected_residual_impact=2,
    )
    treatment_id = planned.treatments[0].treatment_id
    RiskAssessmentService.update_treatment_progress(
        db,
        ctx,
        project_id,
        risk_id,
        treatment_id,
        implementation_status=ImplementationStatus.IN_PROGRESS,
    )
    RiskAssessmentService.update_treatment_progress(
        db,
        ctx,
        project_id,
        risk_id,
        treatment_id,
        implementation_status=ImplementationStatus.COMPLETED,
        comment="Implemented and tested.",
    )
    return treatment_id


def _evidence(db, project_id, created_by):
    document = Document(
        project_id=project_id,
        filename="test.txt",
        file_type="TXT",
        file_extension=".txt",
        file_hash=uuid.uuid4().hex,
        file_size_bytes=len(TEXT),
        extraction_status="SUCCESS",
        raw_text=TEXT,
    )
    db.add(document)
    db.flush()
    passage = DocumentPassage(
        project_id=project_id,
        document_id=document.id,
        passage_key="p1",
        text=TEXT,
        order_index=0,
        start_offset=0,
        end_offset=len(TEXT),
        content_hash=hashlib.sha256(TEXT.encode("utf-8")).hexdigest(),
    )
    db.add(passage)
    db.flush()
    evidence = PassageEvidence(
        project_id=project_id,
        document_id=document.id,
        passage_id=passage.id,
        passage_key="p1",
        source_quote=TEXT,
        start_offset=0,
        end_offset=len(TEXT),
        content_hash=passage.content_hash,
        status="ACCEPTED",
        created_by=created_by,
    )
    db.add(evidence)
    db.flush()
    return evidence


def test_effectiveness_residual_and_acceptance_workflow(in_memory_db, sample_project):
    admin = _context(in_memory_db, sample_project.id, "admin-risk")
    owner = _context(
        in_memory_db, sample_project.id, "owner-risk", UserRole.RISK_OWNER
    )
    risk = _risk(in_memory_db, admin, sample_project.id)
    treatment_id = _complete_treatment(
        in_memory_db, admin, sample_project.id, risk.risk_id
    )
    evidence = _evidence(in_memory_db, sample_project.id, admin.user_id)
    audit_before = in_memory_db.query(AuditLog).count()

    reviewed = RiskAssessmentService.record_treatment_effectiveness(
        in_memory_db,
        admin,
        sample_project.id,
        risk.risk_id,
        treatment_id,
        result=TreatmentEffectivenessResult.EFFECTIVE,
        rationale="Independent test passed.",
        evidence_ids=[evidence.id],
        next_review_at=datetime.now(UTC) + timedelta(days=90),
    )
    review_id = reviewed.treatment_effectiveness_reviews[-1].review_id
    assert reviewed.treatments[0].latest_effectiveness_result == (
        TreatmentEffectivenessResult.EFFECTIVE.value
    )

    residual = RiskAssessmentService.assess_residual_risk(
        in_memory_db,
        admin,
        sample_project.id,
        risk.risk_id,
        likelihood=2,
        impact=2,
        justification="MFA reduced likelihood and impact.",
        treatment_ids=[treatment_id],
        effectiveness_review_ids=[review_id],
        evidence_ids=[evidence.id],
    )
    assert residual.residual_risk_level == "LOW"
    assert residual.residual_confidence == ResidualRiskConfidence.SUPPORTED.value
    assert residual.residual_assessments[-1].methodology_id == "DEMO_5X5"

    submitted = RiskAssessmentService.submit_risk_acceptance(
        in_memory_db,
        admin,
        sample_project.id,
        risk.risk_id,
        acceptance_criterion="Residual risk must be LOW or lower.",
        rationale="Residual is within tolerance.",
        residual_acceptable=True,
        evidence_ids=[evidence.id],
        treatment_ids=[treatment_id],
    )
    assert submitted.treatment_status == (
        RiskLifecycleStatus.PENDING_ACCEPTANCE.value
    )
    decision_id = submitted.acceptance_decisions[-1].decision_id

    with pytest.raises(RiskAcceptanceError):
        RiskAssessmentService.decide_risk_acceptance(
            in_memory_db,
            admin,
            sample_project.id,
            risk.risk_id,
            decision_id,
            decision=RiskAcceptanceDecisionStatus.APPROVED,
            comment="Self approval must fail.",
        )

    accepted = RiskAssessmentService.decide_risk_acceptance(
        in_memory_db,
        owner,
        sample_project.id,
        risk.risk_id,
        decision_id,
        decision=RiskAcceptanceDecisionStatus.APPROVED,
        comment="Approved by risk owner.",
    )
    assert accepted.treatment_status == RiskLifecycleStatus.ACCEPTED.value
    assert accepted.acceptance_decisions[-1].status == (
        RiskAcceptanceDecisionStatus.APPROVED.value
    )
    assert in_memory_db.query(AuditLog).count() > audit_before

    changed = RiskAssessmentService.assess_residual_risk(
        in_memory_db,
        admin,
        sample_project.id,
        risk.risk_id,
        likelihood=2,
        impact=2,
        justification="Reassessed after monitoring.",
        treatment_ids=[treatment_id],
        effectiveness_review_ids=[review_id],
        evidence_ids=[evidence.id],
    )
    assert changed.acceptance_decisions[-1].review_required is True
    assert changed.acceptance_decisions[-1].status == (
        RiskAcceptanceDecisionStatus.APPROVED.value
    )
    assert changed.review_required is True


def test_insufficient_effectiveness_does_not_create_supported_residual(
    in_memory_db, sample_project
):
    admin = _context(in_memory_db, sample_project.id, "admin-risk-2")
    risk = _risk(in_memory_db, admin, sample_project.id)
    treatment_id = _complete_treatment(
        in_memory_db, admin, sample_project.id, risk.risk_id
    )
    reviewed = RiskAssessmentService.record_treatment_effectiveness(
        in_memory_db,
        admin,
        sample_project.id,
        risk.risk_id,
        treatment_id,
        result=TreatmentEffectivenessResult.INSUFFICIENT_EVIDENCE,
        rationale="No independent evidence.",
    )
    residual = RiskAssessmentService.assess_residual_risk(
        in_memory_db,
        admin,
        sample_project.id,
        risk.risk_id,
        likelihood=3,
        impact=3,
        justification="Provisional residual assessment.",
        treatment_ids=[treatment_id],
        effectiveness_review_ids=[
            reviewed.treatment_effectiveness_reviews[-1].review_id
        ],
    )
    assert residual.residual_confidence == (
        ResidualRiskConfidence.INSUFFICIENT_EVIDENCE.value
    )
    groups = RiskAssessmentService.monitor_risks(
        in_memory_db, admin, sample_project.id
    )
    assert any(
        item["risk_id"] == risk.risk_id
        for item in groups["insufficient_evidence"]
    )


def test_risk_acceptance_rbac_and_project_isolation(in_memory_db):
    project_a = Project(
        name="Risk A", organization_name="Org", scope_description="A"
    )
    project_b = Project(
        name="Risk B", organization_name="Org", scope_description="B"
    )
    in_memory_db.add_all([project_a, project_b])
    in_memory_db.flush()
    analyst_a = _context(
        in_memory_db, project_a.id, "analyst-a", UserRole.ANALYST
    )
    owner_a = _context(
        in_memory_db, project_a.id, "owner-a", UserRole.RISK_OWNER
    )
    outsider = _context(
        in_memory_db, project_b.id, "outsider-b", UserRole.RISK_OWNER
    )
    risk = _risk(in_memory_db, analyst_a, project_a.id)
    treatment_id = _complete_treatment(
        in_memory_db, analyst_a, project_a.id, risk.risk_id
    )
    evidence = _evidence(in_memory_db, project_a.id, analyst_a.user_id)
    reviewed = RiskAssessmentService.record_treatment_effectiveness(
        in_memory_db,
        analyst_a,
        project_a.id,
        risk.risk_id,
        treatment_id,
        result=TreatmentEffectivenessResult.EFFECTIVE,
        rationale="Tested.",
        evidence_ids=[evidence.id],
    )
    RiskAssessmentService.assess_residual_risk(
        in_memory_db,
        analyst_a,
        project_a.id,
        risk.risk_id,
        likelihood=2,
        impact=2,
        justification="Reduced.",
        treatment_ids=[treatment_id],
        effectiveness_review_ids=[
            reviewed.treatment_effectiveness_reviews[-1].review_id
        ],
        evidence_ids=[evidence.id],
    )
    submitted = RiskAssessmentService.submit_risk_acceptance(
        in_memory_db,
        analyst_a,
        project_a.id,
        risk.risk_id,
        acceptance_criterion="LOW",
        rationale="Acceptable.",
        residual_acceptable=True,
    )
    decision_id = submitted.acceptance_decisions[-1].decision_id

    with pytest.raises(UnauthorizedActionError):
        RiskAssessmentService.decide_risk_acceptance(
            in_memory_db,
            outsider,
            project_a.id,
            risk.risk_id,
            decision_id,
            decision=RiskAcceptanceDecisionStatus.APPROVED,
            comment="Cross project.",
        )
    with pytest.raises(UnauthorizedActionError):
        RiskAssessmentService.record_treatment_effectiveness(
            in_memory_db,
            outsider,
            project_a.id,
            risk.risk_id,
            treatment_id,
            result=TreatmentEffectivenessResult.EFFECTIVE,
            rationale="Cross project.",
            evidence_ids=[evidence.id],
        )
    assert owner_a.user_id


def test_risk_change_invalidates_linked_control_implementation(in_memory_db):
    project = Project(
        name="Risk SoA Project",
        organization_name="Org",
        scope_description="scope",
    )
    in_memory_db.add(project)
    in_memory_db.flush()
    in_memory_db.add(
        ISOControl(
            id="A.5.15",
            category="Annex A",
            theme="Organizational",
            title="Access control",
            summary="Access rules.",
            guidance="Review access.",
        )
    )
    in_memory_db.flush()
    analyst = _context(
        in_memory_db, project.id, "analyst-soa-risk", UserRole.ANALYST
    )
    admin = _context(
        in_memory_db, project.id, "admin-soa-risk", UserRole.ADMINISTRATOR
    )
    risk = _risk(in_memory_db, analyst, project.id)
    draft = StatementOfApplicabilityService.create_draft(
        in_memory_db, project.id, None, analyst
    )
    for item in draft.items:
        StatementOfApplicabilityService.update_item(
            in_memory_db,
            draft.soa_version_id,
            item.control_id,
            is_applicable=item.is_applicable,
            justification="Reviewed.",
            implementation_status=item.implementation_status,
            responsible_role=item.responsible_role,
            target_date=item.target_date,
            risk_ids=[risk.risk_id],
            treatment_ids=item.treatment_ids,
            evidence_ids=item.evidence_ids,
            assessment_snapshot_id=item.assessment_snapshot_id,
            user_context=analyst,
        )
    StatementOfApplicabilityService.submit_for_review(
        in_memory_db, draft.soa_version_id, analyst
    )
    StatementOfApplicabilityService.approve(
        in_memory_db, draft.soa_version_id, "Approved.", admin
    )
    before = ControlImplementationService.implementation_fingerprint(
        in_memory_db, project.id, "A.5.15"
    )
    RiskAssessmentService.assess_residual_risk(
        in_memory_db,
        analyst,
        project.id,
        risk.risk_id,
        likelihood=2,
        impact=2,
        justification="Residual reassessed.",
    )
    after = ControlImplementationService.implementation_fingerprint(
        in_memory_db, project.id, "A.5.15"
    )
    assert before is not None
    assert after is not None
    assert before != after