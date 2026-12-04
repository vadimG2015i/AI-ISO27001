"""Unit tests for Phase 3 Domain Configuration (Milestone 3.1).

Verifies:
- 5x5 Likelihood and Impact boundaries (1 to 5 only).
- Risk score calculation (likelihood * impact, 1 to 25).
- Qualitative RiskLevel bands (Very Low, Low, Medium, High, Critical).
- Inherent risk vs Residual risk validation.
- RBAC roles and permissions (ANALYST, RISK_OWNER, AUDITOR, ADMINISTRATOR).
- Target statuses for Gap Assessment and SoA workflows.
"""

import pytest
from pydantic import ValidationError

from iso_assistant.constants import (
    IMPACT_DESCRIPTIONS,
    LIKELIHOOD_DESCRIPTIONS,
    Permission,
    RiskImpact,
    RiskLevel,
    RiskLikelihood,
    RiskTreatmentStrategy,
    UserRole,
)
from iso_assistant.domain_config import (
    DomainConfigSummary,
    InherentResidualRiskEvaluation,
    RiskAssessmentModel,
    UnauthorizedActionError,
    UserContext,
)


def test_5x5_risk_score_and_levels():
    """Verify all 5x5 boundary scores map to proper qualitative levels."""
    # Min score: 1x1 = 1 (Very Low)
    model_min = RiskAssessmentModel(likelihood=1, impact=1)
    assert model_min.score == 1
    assert model_min.level == RiskLevel.VERY_LOW

    # Intermediate scores:
    # 2x2 = 4 (Very Low)
    assert RiskAssessmentModel(likelihood=2, impact=2).level == RiskLevel.VERY_LOW
    # 1x5 = 5 (Low)
    assert RiskAssessmentModel(likelihood=1, impact=5).level == RiskLevel.LOW
    # 2x4 = 8 (Low)
    assert RiskAssessmentModel(likelihood=2, impact=4).level == RiskLevel.LOW
    # 3x3 = 9 (Medium)
    assert RiskAssessmentModel(likelihood=3, impact=3).level == RiskLevel.MEDIUM
    # 2x5 = 10 (Medium)
    assert RiskAssessmentModel(likelihood=2, impact=5).level == RiskLevel.MEDIUM
    # 3x5 = 15 (High)
    assert RiskAssessmentModel(likelihood=3, impact=5).level == RiskLevel.HIGH
    # 4x4 = 16 (High)
    assert RiskAssessmentModel(likelihood=4, impact=4).level == RiskLevel.HIGH
    # 4x5 = 20 (Critical)
    assert RiskAssessmentModel(likelihood=4, impact=5).level == RiskLevel.CRITICAL
    # Max score: 5x5 = 25 (Critical)
    model_max = RiskAssessmentModel(likelihood=5, impact=5)
    assert model_max.score == 25
    assert model_max.level == RiskLevel.CRITICAL


def test_risk_assessment_model_rejects_out_of_range():
    """Likelihood and impact must strictly be between 1 and 5."""
    with pytest.raises(ValidationError):
        RiskAssessmentModel(likelihood=0, impact=3)

    with pytest.raises(ValidationError):
        RiskAssessmentModel(likelihood=6, impact=3)

    with pytest.raises(ValidationError):
        RiskAssessmentModel(likelihood=3, impact=0)

    with pytest.raises(ValidationError):
        RiskAssessmentModel(likelihood=3, impact=6)


def test_risk_assessment_model_rejects_inconsistent_score():
    """Explicit score passing must match likelihood * impact."""
    with pytest.raises(ValidationError) as exc_info:
        RiskAssessmentModel(likelihood=3, impact=3, score=10)
    assert "Provided risk score 10 does not match likelihood * impact (9)" in str(exc_info.value)


def test_likelihood_and_impact_descriptions():
    """Descriptions must exist for every scale value 1..5."""
    for val in range(1, 6):
        assert val in LIKELIHOOD_DESCRIPTIONS
        assert val in IMPACT_DESCRIPTIONS
        assert len(LIKELIHOOD_DESCRIPTIONS[val]) > 0
        assert len(IMPACT_DESCRIPTIONS[val]) > 0

    model = RiskAssessmentModel(likelihood=RiskLikelihood.POSSIBLE.value, impact=RiskImpact.MAJOR.value)
    assert "Possible" in model.likelihood_description
    assert "Major" in model.impact_description


def test_inherent_and_residual_risk_evaluation():
    """Inherent and residual risk evaluation structure works cleanly."""
    inherent = RiskAssessmentModel(likelihood=4, impact=4)  # Score 16 (High)
    residual = RiskAssessmentModel(likelihood=2, impact=3)  # Score 6 (Low)

    evaluation = InherentResidualRiskEvaluation(
        inherent=inherent,
        residual=residual,
        treatment_strategy=RiskTreatmentStrategy.MITIGATE,
        treatment_details="Implement automated MFA and logging.",
        treatment_verified=True,
    )
    assert evaluation.inherent.score == 16
    assert evaluation.residual.score == 6
    assert evaluation.treatment_verified is True


def test_unverified_residual_reduction_rejected():
    """Residual risk cannot be lower than inherent risk if treatment is unverified."""
    inherent = RiskAssessmentModel(likelihood=4, impact=4)  # Score 16 (High)
    residual = RiskAssessmentModel(likelihood=2, impact=3)  # Score 6 (Low)

    with pytest.raises(ValidationError) as exc_info:
        InherentResidualRiskEvaluation(
            inherent=inherent,
            residual=residual,
            treatment_strategy=RiskTreatmentStrategy.MITIGATE,
            treatment_details="Plan exists but effectiveness unverified.",
            treatment_verified=False,
        )
    assert "Unverified risk reduction prohibited" in str(exc_info.value)


def test_user_roles_and_permissions():
    """Verify RBAC definitions and permission enforcement."""
    auditor = UserContext(user_id="auditor_01", role=UserRole.AUDITOR)
    assert auditor.has_permission(Permission.APPROVE_GAP_ASSESSMENT) is True
    assert auditor.has_permission(Permission.VERIFY_SOA) is True
    assert auditor.has_permission(Permission.UPLOAD_DOCUMENT) is False

    analyst = UserContext(user_id="analyst_01", role=UserRole.ANALYST)
    assert analyst.has_permission(Permission.UPLOAD_DOCUMENT) is True
    assert analyst.has_permission(Permission.RUN_ANALYSIS) is True
    assert analyst.has_permission(Permission.APPROVE_GAP_ASSESSMENT) is False

    # Enforcing permissions via require_permission
    auditor.require_permission(Permission.APPROVE_GAP_ASSESSMENT)
    with pytest.raises(UnauthorizedActionError):
        analyst.require_permission(Permission.APPROVE_GAP_ASSESSMENT)

    admin = UserContext(user_id="admin_01", role=UserRole.ADMINISTRATOR)
    for perm in Permission:
        assert admin.has_permission(perm) is True


def test_domain_config_summary_contains_all_phase3_statuses():
    """Summary contains the target taxonomy required for Phase 3."""
    summary = DomainConfigSummary()
    assert "Information Absent" in summary.supported_compliance_statuses
    assert "Not Assessed" in summary.supported_compliance_statuses
    assert "Insufficient Evidence" in summary.supported_compliance_statuses
    assert "AI_DRAFT" in summary.supported_gap_workflow_statuses
    assert "APPROVED_HUMAN" in summary.supported_gap_workflow_statuses
    assert "Open" in summary.supported_risk_statuses
    assert "Treated" in summary.supported_risk_statuses
    assert "Pending Effectiveness Review" in summary.supported_risk_statuses
    assert "Draft" in summary.supported_soa_workflow_statuses
    assert "Approved" in summary.supported_soa_workflow_statuses
    assert summary.max_risk_score == 25
    assert summary.min_risk_score == 1
