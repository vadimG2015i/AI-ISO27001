"""Risk appetite, criteria and methodology governance tests (TASK 7.5.3)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from iso_assistant.constants import UserRole
from iso_assistant.db.models import (
    AuditLog,
    Project,
    Risk,
    RiskReassessmentTrigger,
    RiskScoringMethodologyVersion,
)
from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.risk.contracts import (
    CriterionResult,
    CriterionRuleType,
    GovernanceStatus,
    RiskAcceptanceDecisionStatus,
    RiskAcceptanceError,
    RiskLevel,
)
from iso_assistant.services.risk_assessment_service import RiskAssessmentService
from iso_assistant.services.risk_governance_service import RiskGovernanceService
from tests.conftest import make_user_context


def _ctx(db, project_id, user_id, role=UserRole.ADMINISTRATOR):
    return make_user_context(db, user_id, role, project_id)


def _profile(db, ctx, project_id, *, key="APPETITE", version="1.0"):
    return RiskGovernanceService.create_profile(
        db,
        ctx,
        project_id,
        profile_key=key,
        version=version,
        name="Risk appetite",
        scope="Project",
        description="Approved appetite.",
    )


def _approve_profile(db, ctx, project_id, profile):
    RiskGovernanceService.submit_profile(db, ctx, project_id, profile.profile_id)
    return RiskGovernanceService.approve_profile(
        db, ctx, project_id, profile.profile_id
    )


def _criterion(db, ctx, project_id, profile_id, *, version="1.0"):
    return RiskGovernanceService.create_criterion(
        db,
        ctx,
        project_id,
        appetite_profile_id=profile_id,
        criterion_key="RESIDUAL",
        version=version,
        meaning="Residual risk must be LOW or lower.",
        applicability="All project risks.",
        rule_type=CriterionRuleType.MAX_RESIDUAL_LEVEL.value,
        rule_value=RiskLevel.LOW.value,
        basis="Approved appetite.",
        source="Board policy.",
    )


def _approve_criterion(db, ctx, project_id, criterion):
    RiskGovernanceService.submit_criterion(db, ctx, project_id, criterion.criterion_id)
    return RiskGovernanceService.approve_criterion(
        db, ctx, project_id, criterion.criterion_id
    )


def _methodology(db, ctx, project_id, *, version="1.0"):
    return RiskGovernanceService.create_methodology(
        db,
        ctx,
        project_id,
        methodology_id="CUSTOM_5X5",
        version=version,
        title="Custom 5x5",
        likelihood_scale={1: "Rare", 2: "Unlikely", 3: "Possible", 4: "Likely", 5: "Almost certain"},
        impact_scale={1: "Insignificant", 2: "Minor", 3: "Moderate", 4: "Major", 5: "Catastrophic"},
        thresholds=[(4, "LOW"), (9, "MEDIUM"), (16, "HIGH"), (25, "CRITICAL")],
        algorithm_version="1.0",
    )


def _approve_methodology(db, ctx, project_id, methodology):
    RiskGovernanceService.submit_methodology(
        db, ctx, project_id, methodology.methodology_version_id
    )
    return RiskGovernanceService.approve_methodology(
        db, ctx, project_id, methodology.methodology_version_id
    )


def test_profile_and_criterion_lifecycle_is_immutable_after_approval(
    in_memory_db, sample_project
):
    author = _ctx(in_memory_db, sample_project.id, "author-gov")
    approver = _ctx(in_memory_db, sample_project.id, "approver-gov")
    audit_before = in_memory_db.query(AuditLog).count()

    profile = _profile(in_memory_db, author, sample_project.id)
    updated = RiskGovernanceService.update_profile(
        in_memory_db,
        author,
        sample_project.id,
        profile.profile_id,
        description="Updated draft.",
    )
    assert updated.status == GovernanceStatus.DRAFT.value
    approved = _approve_profile(in_memory_db, approver, sample_project.id, updated)
    assert approved.status == GovernanceStatus.APPROVED.value
    assert approved.approver_id == approver.user_id

    with pytest.raises(Exception):
        RiskGovernanceService.update_profile(
            in_memory_db,
            author,
            sample_project.id,
            approved.profile_id,
            description="Cannot edit approved.",
        )

    criterion = _criterion(
        in_memory_db, author, sample_project.id, approved.profile_id
    )
    approved_criterion = _approve_criterion(
        in_memory_db, approver, sample_project.id, criterion
    )
    assert approved_criterion.status == GovernanceStatus.APPROVED.value
    assert in_memory_db.query(AuditLog).count() > audit_before


def test_risk_acceptance_uses_approved_criterion_and_fails_closed(
    in_memory_db, sample_project
):
    author = _ctx(in_memory_db, sample_project.id, "author-accept")
    approver = _ctx(in_memory_db, sample_project.id, "approver-accept")
    profile = _approve_profile(
        in_memory_db, approver, sample_project.id, _profile(
            in_memory_db, author, sample_project.id
        )
    )
    criterion = _approve_criterion(
        in_memory_db,
        approver,
        sample_project.id,
        _criterion(in_memory_db, author, sample_project.id, profile.profile_id),
    )
    risk = RiskAssessmentService.create_risk(
        in_memory_db, author, sample_project.id, title="Acceptance risk"
    )
    RiskAssessmentService.assess_risk(
        in_memory_db, author, sample_project.id, risk.risk_id, likelihood=3, impact=3
    )
    RiskAssessmentService.assess_residual_risk(
        in_memory_db,
        author,
        sample_project.id,
        risk.risk_id,
        likelihood=2,
        impact=2,
        justification="Reduced by treatment.",
    )

    with pytest.raises(RiskAcceptanceError):
        RiskAssessmentService.submit_risk_acceptance(
            in_memory_db,
            author,
            sample_project.id,
            risk.risk_id,
            acceptance_criterion="Residual must be LOW.",
            rationale="Please accept.",
            residual_acceptable=True,
            require_approved_criterion=True,
        )

    submitted = RiskAssessmentService.submit_risk_acceptance(
        in_memory_db,
        author,
        sample_project.id,
        risk.risk_id,
        acceptance_criterion="Residual must be LOW.",
        rationale="Residual is LOW.",
        residual_acceptable=False,
        acceptance_criterion_id=criterion.criterion_id,
        require_approved_criterion=True,
    )
    decision = submitted.acceptance_decisions[-1]
    assert decision.criterion_result == CriterionResult.PASS.value
    assert decision.residual_acceptable is True
    assert decision.methodology_id == "DEMO_5X5"
    assert decision.appetite_profile_id == profile.profile_id

    decided = RiskAssessmentService.decide_risk_acceptance(
        in_memory_db,
        approver,
        sample_project.id,
        risk.risk_id,
        decision.decision_id,
        decision=RiskAcceptanceDecisionStatus.APPROVED,
        comment="Approved within appetite.",
    )
    assert decided.acceptance_status == RiskAcceptanceDecisionStatus.APPROVED.value

    profile_v2 = _approve_profile(
        in_memory_db,
        approver,
        sample_project.id,
        _profile(in_memory_db, author, sample_project.id, version="2.0"),
    )
    criterion_v2 = _approve_criterion(
        in_memory_db,
        approver,
        sample_project.id,
        _criterion(
            in_memory_db,
            author,
            sample_project.id,
            profile_v2.profile_id,
            version="2.0",
        ),
    )
    triggers = in_memory_db.query(RiskReassessmentTrigger).filter(
        RiskReassessmentTrigger.risk_id == risk.risk_id
    ).all()
    event_types = {item.event_type for item in triggers}
    assert "RISK_APPETITE_CHANGED" in event_types
    assert "ACCEPTANCE_CRITERION_CHANGED" in event_types
    assert any(item.old_version == "1.0" and item.new_version == "2.0" for item in triggers)

    history = RiskGovernanceService.profile_history(
        in_memory_db, author, sample_project.id, "APPETITE"
    )
    linked = RiskGovernanceService.profile_linked_risks(
        in_memory_db, author, sample_project.id, profile.profile_id
    )
    assert len(history) == 2
    assert linked["linked_risk_count"] == 1
    assert linked["previous_decision_count"] >= 1
    assert criterion_v2.version == "2.0"


def test_methodology_versioning_is_selective_and_preserves_old_assessment(
    in_memory_db, sample_project
):
    author = _ctx(in_memory_db, sample_project.id, "author-method")
    approver = _ctx(in_memory_db, sample_project.id, "approver-method")
    v1 = _approve_methodology(
        in_memory_db,
        approver,
        sample_project.id,
        _methodology(in_memory_db, author, sample_project.id, version="1.0"),
    )
    risk = RiskAssessmentService.create_risk(
        in_memory_db,
        author,
        sample_project.id,
        title="Methodology risk",
        methodology_id="CUSTOM_5X5",
        methodology_version="1.0",
    )
    assessed = RiskAssessmentService.assess_risk(
        in_memory_db, author, sample_project.id, risk.risk_id, likelihood=4, impact=4
    )
    assert assessed.assessment_methodology_version == "1.0"
    assert assessed.inherent_risk_level == RiskLevel.HIGH.value

    v2 = _approve_methodology(
        in_memory_db,
        approver,
        sample_project.id,
        _methodology(in_memory_db, author, sample_project.id, version="2.0"),
    )
    v1_row = in_memory_db.query(RiskScoringMethodologyVersion).filter(
        RiskScoringMethodologyVersion.id == v1.methodology_version_id
    ).one()
    assert v1_row.status == GovernanceStatus.SUPERSEDED.value
    assert v2.is_active is True

    triggers = in_memory_db.query(RiskReassessmentTrigger).filter(
        RiskReassessmentTrigger.risk_id == risk.risk_id,
        RiskReassessmentTrigger.event_type == "SCORING_METHODOLOGY_CHANGED",
    ).all()
    assert len(triggers) == 1
    assert triggers[0].old_version == "1.0"
    assert triggers[0].new_version == "2.0"

    unchanged = in_memory_db.query(Risk).filter(Risk.id == risk.risk_id).one()
    assert unchanged.assessment_methodology_version == "1.0"
    assert unchanged.inherent_risk_level == RiskLevel.HIGH.value

    new_risk = RiskAssessmentService.create_risk(
        in_memory_db,
        author,
        sample_project.id,
        title="New methodology risk",
        methodology_id="CUSTOM_5X5",
        methodology_version="2.0",
    )
    assert new_risk.assessment_methodology_version == "2.0"


def test_governance_rbac_and_project_isolation(in_memory_db, sample_project):
    author = _ctx(in_memory_db, sample_project.id, "author-rbac")
    auditor = _ctx(
        in_memory_db, sample_project.id, "auditor-gov", UserRole.AUDITOR
    )
    other_project = Project(
        name="Other",
        organization_name="Other Org",
        scope_description="Other scope",
    )
    in_memory_db.add(other_project)
    in_memory_db.flush()
    other = _ctx(in_memory_db, other_project.id, "other-user")

    with pytest.raises(UnauthorizedActionError):
        RiskGovernanceService.create_profile(
            in_memory_db,
            auditor,
            sample_project.id,
            profile_key="NO",
            version="1.0",
            name="Nope",
        )

    profile = _profile(in_memory_db, author, sample_project.id)
    with pytest.raises(UnauthorizedActionError):
        RiskGovernanceService.list_profiles(in_memory_db, other, sample_project.id)
    assert profile.project_id == sample_project.id