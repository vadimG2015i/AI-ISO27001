"""Comprehensive tests for Milestone 3.4 Risk Register.

Verifies:
1. Risk creation (manual and from Gap Assessment).
2. Project isolation.
3. Inherent risk 5×5 calculation and boundary validation.
4. Treatment strategies — validated against RiskTreatmentStrategy enum.
5. Residual risk cannot decrease without verified effectiveness.
6. Risk acceptance requires RBAC permission and justification.
7. Lifecycle transitions (valid and invalid).
8. Exclusive acceptance — transition_status() cannot set ACCEPTED.
9. Exclusive effectiveness — transition_status() cannot set TREATED.
10. Treatment status protection — VERIFIED only via effectiveness verification.
11. Audit history preservation with complete treatment snapshots.
12. Transaction rollback on error.
13. Risk metrics and overdue treatment plans.
14. AI-generated risk drafts (validated, not auto-persisted).
15. Cross-project isolation via service methods.
16. Regression: existing tests still pass.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from iso_assistant.constants import (
    AuditAction,
    RiskLevel,
    RiskStatus,
    UserRole,
)
from iso_assistant.db.models import (
    Base,
    Project,
    RiskItem,
)
from iso_assistant.db.standards_loader import seed_database_standards
from iso_assistant.domain_config import DomainValidationError, UnauthorizedActionError, UserContext
from iso_assistant.services.gap_analysis import GapAnalysisService
from iso_assistant.services.risk_service import RiskService


@pytest.fixture
def db_session():
    """Fresh in-memory SQLite database with baseline ISO controls."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine)
    session = session_factory()
    seed_database_standards(session)
    yield session
    session.close()


@pytest.fixture
def sample_project(db_session):
    project = Project(
        name="Risk Test Project",
        organization_name="FinTech Corp",
        scope_description="Cloud Infrastructure",
    )
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)
    return project


def make_ctx(db, user_id, role, project_ids):
    import uuid
    from datetime import UTC, datetime, timedelta

    from iso_assistant.constants import MembershipStatus
    from iso_assistant.db.models import AuthSession, LocalUser, ProjectMembership
    user = db.query(LocalUser).filter(LocalUser.id == user_id).first()
    if user is None:
        user = LocalUser(
            id=user_id, username=user_id, display_name=user_id,
            global_role=role.value, auth_method="LOCAL_PASSWORD",
            is_active=True, password_hash="x",
        )
        db.add(user)
        db.flush()
    for pid in project_ids:
        membership = db.query(ProjectMembership).filter(
            ProjectMembership.user_id == user_id,
            ProjectMembership.project_id == pid,
        ).first()
        if membership is None:
            db.add(ProjectMembership(user_id=user_id, project_id=pid, status=MembershipStatus.ACTIVE.value))
    db.commit()
    session_id = str(uuid.uuid4())
    db.add(AuthSession(id=session_id, user_id=user_id, token_hash=session_id,
                       expires_at=datetime.now(UTC) + timedelta(hours=1)))
    db.commit()
    return UserContext(user_id=user_id, role=role, project_ids=frozenset(project_ids), session_id=session_id)


@pytest.fixture
def analyst_ctx(db_session, sample_project):
    return make_ctx(db_session, "analyst_bob", UserRole.ANALYST, {sample_project.id})


@pytest.fixture
def risk_owner_ctx(db_session, sample_project):
    return make_ctx(db_session, "risk_owner_carol", UserRole.RISK_OWNER, {sample_project.id})


@pytest.fixture
def auditor_ctx(db_session, sample_project):
    return make_ctx(db_session, "auditor_alice", UserRole.AUDITOR, {sample_project.id})


@pytest.fixture
def admin_ctx(db_session, sample_project):
    return make_ctx(db_session, "admin_dave", UserRole.ADMINISTRATOR, {sample_project.id})


def _make_risk(db_session, sample_project, user_context):
    """Helper: create a standard risk for reuse in tests."""
    return RiskService.create_risk(
        db=db_session,
        project_id=sample_project.id,
        risk_title="Unpatched web servers",
        asset_or_process="Public-facing web application",
        threat="Remote code execution via known CVE",
        vulnerability="Missing critical security patches",
        impacted_cia="Confidentiality & Integrity",
        inherent_likelihood=4,
        inherent_impact=4,
        treatment_strategy="Mitigate",
        user_context=user_context,
        risk_owner="risk_owner_carol",
        treatment_details="Implement automated patch management pipeline.",
        mapped_controls=["A.8.8"],
    )


def _advance_to_pending(db_session, risk, user_context):
    """Helper: advance a risk to PENDING_EFFECTIVENESS_REVIEW with COMPLETED treatment."""
    risk = RiskService.transition_status(
        db=db_session, risk_id=risk.id,
        new_status=RiskStatus.IN_PROGRESS.value,
        user_context=user_context,
    )
    RiskService.update_treatment(
        db=db_session, risk_id=risk.id, user_context=user_context,
        treatment_status="COMPLETED",
    )
    risk = RiskService.transition_status(
        db=db_session, risk_id=risk.id,
        new_status=RiskStatus.PENDING_EFFECTIVENESS_REVIEW.value,
        user_context=user_context,
    )
    return risk


# ─── 1. Risk creation ───────────────────────────────────────────────


def test_create_risk_manual(db_session, sample_project, analyst_ctx):
    """Manual risk creation with correct inherent scoring."""
    risk = _make_risk(db_session, sample_project, analyst_ctx)

    assert risk.id is not None
    assert risk.project_id == sample_project.id
    assert risk.risk_title == "Unpatched web servers"
    assert risk.inherent_likelihood == 4
    assert risk.inherent_impact == 4
    assert risk.inherent_risk_score == 16
    assert risk.inherent_risk_level == RiskLevel.HIGH.value
    assert risk.status == RiskStatus.OPEN.value
    assert risk.residual_risk_score is None  # No automatic residual
    assert risk.risk_source == "MANUAL"


def test_create_risk_from_gap_assessment(db_session, sample_project, analyst_ctx):
    """Risk derived from a Gap Assessment links correctly."""
    gap_svc = GapAnalysisService()
    assessment = gap_svc.run_ai_assessment_for_control(
        db=db_session,
        project_id=sample_project.id,
        control_id="A.5.15",
        user_context=analyst_ctx,
    )

    risk = RiskService.create_risk_from_gap_assessment(
        db=db_session,
        project_id=sample_project.id,
        gap_assessment_id=assessment.id,
        risk_title="Weak access controls detected",
        asset_or_process="IAM System",
        threat="Unauthorized privileged access",
        vulnerability="No periodic access review process",
        impacted_cia="Confidentiality",
        inherent_likelihood=3,
        inherent_impact=5,
        treatment_strategy="Mitigate",
        user_context=analyst_ctx,
    )

    assert risk.gap_assessment_id == assessment.id
    assert risk.risk_source == f"GAP_ASSESSMENT:{assessment.control_id}"
    assert risk.inherent_risk_score == 15
    assert risk.inherent_risk_level == RiskLevel.HIGH.value


# ─── 2. Project isolation ───────────────────────────────────────────


def test_project_isolation(db_session, analyst_ctx):
    """Risks in different projects are isolated."""
    proj_a = Project(name="Proj A", organization_name="Org A")
    proj_b = Project(name="Proj B", organization_name="Org B")
    db_session.add_all([proj_a, proj_b])
    db_session.commit()

    both_ctx = make_ctx(db_session, analyst_ctx.user_id, analyst_ctx.role, {proj_a.id, proj_b.id})

    RiskService.create_risk(
        db=db_session,
        project_id=proj_a.id,
        risk_title="Risk in A",
        asset_or_process="System A",
        threat="Threat A",
        vulnerability="Vuln A",
        impacted_cia="Availability",
        inherent_likelihood=2,
        inherent_impact=2,
        treatment_strategy="Accept",
        user_context=both_ctx,
    )

    metrics_a = RiskService.get_risk_metrics(db_session, proj_a.id, user_context=both_ctx)
    metrics_b = RiskService.get_risk_metrics(db_session, proj_b.id, user_context=both_ctx)
    assert metrics_a["total_risks"] == 1
    assert metrics_b["total_risks"] == 0


def test_invalid_project_rejected(db_session, analyst_ctx):
    """Risk creation for non-existent project fails."""
    with pytest.raises(DomainValidationError, match="does not exist"):
        RiskService.create_risk(
            db=db_session,
            project_id="non-existent-id",
            risk_title="Bad",
            asset_or_process="X",
            threat="T",
            vulnerability="V",
            impacted_cia="C",
            inherent_likelihood=1,
            inherent_impact=1,
            treatment_strategy="Accept",
            user_context=analyst_ctx,
        )


# ─── 3. Inherent risk boundaries ────────────────────────────────────


def test_5x5_score_boundaries():
    """Verify 5×5 calculation boundaries."""
    assert RiskService.calculate_score_and_level(1, 1) == (1, RiskLevel.VERY_LOW.value)
    assert RiskService.calculate_score_and_level(2, 2) == (4, RiskLevel.VERY_LOW.value)
    assert RiskService.calculate_score_and_level(1, 5) == (5, RiskLevel.LOW.value)
    assert RiskService.calculate_score_and_level(2, 4) == (8, RiskLevel.LOW.value)
    assert RiskService.calculate_score_and_level(3, 3) == (9, RiskLevel.MEDIUM.value)
    assert RiskService.calculate_score_and_level(3, 4) == (12, RiskLevel.MEDIUM.value)
    assert RiskService.calculate_score_and_level(3, 5) == (15, RiskLevel.HIGH.value)
    assert RiskService.calculate_score_and_level(4, 4) == (16, RiskLevel.HIGH.value)
    assert RiskService.calculate_score_and_level(4, 5) == (20, RiskLevel.CRITICAL.value)
    assert RiskService.calculate_score_and_level(5, 5) == (25, RiskLevel.CRITICAL.value)


def test_invalid_likelihood_impact():
    """Out-of-range values rejected."""
    with pytest.raises(DomainValidationError):
        RiskService.calculate_score_and_level(0, 3)
    with pytest.raises(DomainValidationError):
        RiskService.calculate_score_and_level(6, 3)
    with pytest.raises(DomainValidationError):
        RiskService.calculate_score_and_level(3, 0)


# ─── 4. Residual risk cannot decrease without effectiveness verification ───


def test_residual_not_set_on_creation(db_session, sample_project, analyst_ctx):
    """Residual risk is None at creation — not automatically reduced."""
    risk = _make_risk(db_session, sample_project, analyst_ctx)
    assert risk.residual_likelihood is None
    assert risk.residual_impact is None
    assert risk.residual_risk_score is None
    assert risk.residual_risk_level is None


def test_cannot_verify_effectiveness_in_wrong_status(db_session, sample_project, analyst_ctx):
    """Effectiveness verification only allowed when PENDING_EFFECTIVENESS_REVIEW."""
    risk = _make_risk(db_session, sample_project, analyst_ctx)
    assert risk.status == RiskStatus.OPEN.value

    with pytest.raises(DomainValidationError, match="Pending Effectiveness Review"):
        RiskService.verify_effectiveness_and_set_residual(
            db=db_session,
            risk_id=risk.id,
            user_context=analyst_ctx,
            residual_likelihood=2,
            residual_impact=2,
            effectiveness_notes="Patch applied and tested.",
        )


def test_full_lifecycle_with_effectiveness_verification(db_session, sample_project, analyst_ctx):
    """Happy path: OPEN → IN_PROGRESS → PENDING → verify → TREATED → CLOSED."""
    risk = _make_risk(db_session, sample_project, analyst_ctx)

    # OPEN → IN_PROGRESS
    risk = RiskService.transition_status(
        db=db_session, risk_id=risk.id, new_status=RiskStatus.IN_PROGRESS.value,
        user_context=analyst_ctx,
    )
    assert risk.status == RiskStatus.IN_PROGRESS.value

    # Set treatment as COMPLETED before moving to PENDING
    RiskService.update_treatment(
        db=db_session, risk_id=risk.id, user_context=analyst_ctx,
        treatment_status="COMPLETED",
    )

    # IN_PROGRESS → PENDING_EFFECTIVENESS_REVIEW
    risk = RiskService.transition_status(
        db=db_session, risk_id=risk.id,
        new_status=RiskStatus.PENDING_EFFECTIVENESS_REVIEW.value,
        user_context=analyst_ctx,
    )
    assert risk.status == RiskStatus.PENDING_EFFECTIVENESS_REVIEW.value

    # Verify effectiveness and set residual
    risk = RiskService.verify_effectiveness_and_set_residual(
        db=db_session,
        risk_id=risk.id,
        user_context=analyst_ctx,
        residual_likelihood=2,
        residual_impact=2,
        effectiveness_notes="Automated patching deployed and tested successfully.",
    )
    assert risk.status == RiskStatus.TREATED.value
    assert risk.residual_risk_score == 4
    assert risk.residual_risk_level == RiskLevel.VERY_LOW.value
    assert risk.effectiveness_verified_by == analyst_ctx.user_id
    assert risk.treatment_status == "VERIFIED"

    # TREATED → CLOSED
    risk = RiskService.transition_status(
        db=db_session, risk_id=risk.id, new_status=RiskStatus.CLOSED.value,
        user_context=analyst_ctx,
    )
    assert risk.status == RiskStatus.CLOSED.value


def test_residual_cannot_exceed_inherent(db_session, sample_project, analyst_ctx):
    """Residual risk score must not exceed inherent risk score."""
    risk = _make_risk(db_session, sample_project, analyst_ctx)
    # inherent = 4*4=16
    risk = _advance_to_pending(db_session, risk, analyst_ctx)

    with pytest.raises(DomainValidationError, match="cannot exceed inherent"):
        RiskService.verify_effectiveness_and_set_residual(
            db=db_session, risk_id=risk.id, user_context=analyst_ctx,
            residual_likelihood=5, residual_impact=5,  # 25 > 16
            effectiveness_notes="should fail",
        )


# ─── 5. Risk acceptance ─────────────────────────────────────────────


def test_accept_risk_requires_permission(db_session, sample_project, analyst_ctx):
    """Analyst cannot accept risk (lacks ACCEPT_RISK permission)."""
    risk = _make_risk(db_session, sample_project, analyst_ctx)

    with pytest.raises(UnauthorizedActionError):
        RiskService.accept_risk(
            db=db_session, risk_id=risk.id, user_context=analyst_ctx,
            justification="Justification text",
        )


def test_accept_risk_requires_justification(db_session, sample_project, analyst_ctx, risk_owner_ctx):
    """Acceptance without justification is rejected."""
    risk = _make_risk(db_session, sample_project, analyst_ctx)

    with pytest.raises(DomainValidationError, match="non-empty justification"):
        RiskService.accept_risk(
            db=db_session, risk_id=risk.id, user_context=risk_owner_ctx,
            justification="",
        )


def test_accept_risk_happy_path(db_session, sample_project, analyst_ctx, risk_owner_ctx):
    """Risk owner accepts risk with proper justification."""
    risk = _make_risk(db_session, sample_project, analyst_ctx)

    accepted = RiskService.accept_risk(
        db=db_session, risk_id=risk.id, user_context=risk_owner_ctx,
        justification="Risk is within organizational tolerance and cost-benefit analysis supports acceptance.",
        review_due_date=datetime.now(UTC) + timedelta(days=180),
    )

    assert accepted.status == RiskStatus.ACCEPTED.value
    assert accepted.acceptance_justification is not None
    assert accepted.accepted_by == risk_owner_ctx.user_id
    assert accepted.accepted_at is not None
    assert accepted.review_due_date is not None


def test_accept_risk_from_in_progress(db_session, sample_project, analyst_ctx, risk_owner_ctx):
    """Risk can be accepted from IN_PROGRESS status too."""
    risk = _make_risk(db_session, sample_project, analyst_ctx)
    risk = RiskService.transition_status(
        db=db_session, risk_id=risk.id,
        new_status=RiskStatus.IN_PROGRESS.value,
        user_context=analyst_ctx,
    )

    accepted = RiskService.accept_risk(
        db=db_session, risk_id=risk.id, user_context=risk_owner_ctx,
        justification="Cost exceeds benefit of mitigation.",
    )
    assert accepted.status == RiskStatus.ACCEPTED.value


# ─── 6. Exclusive acceptance — transition_status() bypass blocked ───


def test_transition_status_cannot_set_accepted(db_session, sample_project, analyst_ctx, risk_owner_ctx):
    """transition_status() must reject ACCEPTED — only accept_risk() may set it."""
    risk = _make_risk(db_session, sample_project, analyst_ctx)

    with pytest.raises(DomainValidationError, match="accept_risk"):
        RiskService.transition_status(
            db=db_session, risk_id=risk.id,
            new_status=RiskStatus.ACCEPTED.value,
            user_context=risk_owner_ctx,
        )

    # Confirm risk is unchanged
    assert risk.status == RiskStatus.OPEN.value
    assert risk.acceptance_justification is None
    assert risk.accepted_by is None


# ─── 7. Exclusive effectiveness — transition_status() bypass blocked ─


def test_transition_status_cannot_set_treated(db_session, sample_project, analyst_ctx):
    """transition_status() must reject TREATED — only verify_effectiveness may set it."""
    risk = _make_risk(db_session, sample_project, analyst_ctx)
    risk = _advance_to_pending(db_session, risk, analyst_ctx)

    with pytest.raises(DomainValidationError, match="verify_effectiveness"):
        RiskService.transition_status(
            db=db_session, risk_id=risk.id,
            new_status=RiskStatus.TREATED.value,
            user_context=analyst_ctx,
        )

    # Confirm risk is unchanged
    assert risk.status == RiskStatus.PENDING_EFFECTIVENESS_REVIEW.value
    assert risk.residual_risk_score is None


def test_effectiveness_verification_requires_completed_treatment_planned(
    db_session, sample_project, analyst_ctx,
):
    """Cannot verify effectiveness when treatment_status is PLANNED."""
    risk = _make_risk(db_session, sample_project, analyst_ctx)
    risk = RiskService.transition_status(
        db=db_session, risk_id=risk.id,
        new_status=RiskStatus.IN_PROGRESS.value, user_context=analyst_ctx,
    )
    RiskService.update_treatment(
        db=db_session, risk_id=risk.id, user_context=analyst_ctx,
        treatment_status="PLANNED",
    )
    risk = RiskService.transition_status(
        db=db_session, risk_id=risk.id,
        new_status=RiskStatus.PENDING_EFFECTIVENESS_REVIEW.value, user_context=analyst_ctx,
    )

    with pytest.raises(DomainValidationError, match="COMPLETED"):
        RiskService.verify_effectiveness_and_set_residual(
            db=db_session, risk_id=risk.id, user_context=analyst_ctx,
            residual_likelihood=2, residual_impact=2,
            effectiveness_notes="Should fail.",
        )

    # Residual unchanged
    db_session.refresh(risk)
    assert risk.residual_risk_score is None
    assert risk.status == RiskStatus.PENDING_EFFECTIVENESS_REVIEW.value


def test_effectiveness_verification_requires_completed_treatment_in_progress(
    db_session, sample_project, analyst_ctx,
):
    """Cannot verify effectiveness when treatment_status is IN_PROGRESS."""
    risk = _make_risk(db_session, sample_project, analyst_ctx)
    risk = RiskService.transition_status(
        db=db_session, risk_id=risk.id,
        new_status=RiskStatus.IN_PROGRESS.value, user_context=analyst_ctx,
    )
    RiskService.update_treatment(
        db=db_session, risk_id=risk.id, user_context=analyst_ctx,
        treatment_status="IN_PROGRESS",
    )
    risk = RiskService.transition_status(
        db=db_session, risk_id=risk.id,
        new_status=RiskStatus.PENDING_EFFECTIVENESS_REVIEW.value, user_context=analyst_ctx,
    )

    with pytest.raises(DomainValidationError, match="COMPLETED"):
        RiskService.verify_effectiveness_and_set_residual(
            db=db_session, risk_id=risk.id, user_context=analyst_ctx,
            residual_likelihood=2, residual_impact=2,
            effectiveness_notes="Should fail.",
        )

    # Residual unchanged
    db_session.refresh(risk)
    assert risk.residual_risk_score is None


def test_effectiveness_verification_rejects_empty_notes(db_session, sample_project, analyst_ctx):
    """Empty effectiveness_notes are rejected."""
    risk = _make_risk(db_session, sample_project, analyst_ctx)
    risk = _advance_to_pending(db_session, risk, analyst_ctx)

    with pytest.raises(DomainValidationError, match="non-empty effectiveness_notes"):
        RiskService.verify_effectiveness_and_set_residual(
            db=db_session, risk_id=risk.id, user_context=analyst_ctx,
            residual_likelihood=2, residual_impact=2,
            effectiveness_notes="",
        )

    with pytest.raises(DomainValidationError, match="non-empty effectiveness_notes"):
        RiskService.verify_effectiveness_and_set_residual(
            db=db_session, risk_id=risk.id, user_context=analyst_ctx,
            residual_likelihood=2, residual_impact=2,
            effectiveness_notes="   ",
        )

    # Residual unchanged
    db_session.refresh(risk)
    assert risk.residual_risk_score is None


def test_effectiveness_verification_after_completed_treatment(db_session, sample_project, analyst_ctx):
    """Successful verification when treatment_status is COMPLETED."""
    risk = _make_risk(db_session, sample_project, analyst_ctx)
    risk = _advance_to_pending(db_session, risk, analyst_ctx)

    risk = RiskService.verify_effectiveness_and_set_residual(
        db=db_session, risk_id=risk.id, user_context=analyst_ctx,
        residual_likelihood=2, residual_impact=2,
        effectiveness_notes="WAF deployed and penetration test passed.",
    )

    assert risk.status == RiskStatus.TREATED.value
    assert risk.residual_risk_score == 4
    assert risk.residual_risk_level == RiskLevel.VERY_LOW.value
    assert risk.treatment_status == "VERIFIED"
    assert risk.effectiveness_verified_by == analyst_ctx.user_id
    assert risk.effectiveness_verified_at is not None


# ─── 8. Treatment status protection ─────────────────────────────────


def test_update_treatment_cannot_set_verified(db_session, sample_project, analyst_ctx):
    """Manual assignment of VERIFIED through update_treatment() is rejected."""
    risk = _make_risk(db_session, sample_project, analyst_ctx)

    with pytest.raises(DomainValidationError, match="VERIFIED"):
        RiskService.update_treatment(
            db=db_session, risk_id=risk.id, user_context=analyst_ctx,
            treatment_status="VERIFIED",
        )


def test_invalid_treatment_status_rejected(db_session, sample_project, analyst_ctx):
    """Invalid treatment_status values are rejected."""
    risk = _make_risk(db_session, sample_project, analyst_ctx)
    with pytest.raises(DomainValidationError, match="Invalid treatment_status"):
        RiskService.update_treatment(
            db=db_session, risk_id=risk.id, user_context=analyst_ctx,
            treatment_status="DONE",
        )


# ─── 9. Invalid lifecycle transitions ───────────────────────────────


def test_invalid_transition_rejected(db_session, sample_project, analyst_ctx):
    """Cannot skip directly from OPEN to TREATED or CLOSED."""
    risk = _make_risk(db_session, sample_project, analyst_ctx)

    with pytest.raises(DomainValidationError):
        RiskService.transition_status(
            db=db_session, risk_id=risk.id,
            new_status=RiskStatus.TREATED.value,
            user_context=analyst_ctx,
        )

    with pytest.raises(DomainValidationError):
        RiskService.transition_status(
            db=db_session, risk_id=risk.id,
            new_status=RiskStatus.CLOSED.value,
            user_context=analyst_ctx,
        )


# ─── 10. Audit history ──────────────────────────────────────────────


def test_audit_history_recorded(db_session, sample_project, analyst_ctx, risk_owner_ctx):
    """All risk transitions create audit records."""
    risk = _make_risk(db_session, sample_project, analyst_ctx)

    RiskService.transition_status(
        db=db_session, risk_id=risk.id, new_status=RiskStatus.IN_PROGRESS.value,
        user_context=analyst_ctx,
    )

    RiskService.accept_risk(
        db=db_session, risk_id=risk.id, user_context=risk_owner_ctx,
        justification="Accepting this risk.",
    )

    history = RiskService.get_risk_history(db_session, risk.id, user_context=analyst_ctx)
    assert len(history) == 3  # CREATED + UPDATED (IN_PROGRESS) + ACCEPTED
    assert history[0]["action"] == AuditAction.RISK_CREATED.value
    assert history[1]["action"] == AuditAction.RISK_UPDATED.value
    assert history[2]["action"] == AuditAction.RISK_ACCEPTED.value
    assert history[2]["performed_by"] == risk_owner_ctx.user_id


def test_treatment_audit_includes_due_date(db_session, sample_project, analyst_ctx):
    """update_treatment() audit log must include previous and new treatment_due_date."""
    risk = _make_risk(db_session, sample_project, analyst_ctx)

    old_due = datetime(2026, 6, 1, 12, 0, 0)
    RiskService.update_treatment(
        db=db_session, risk_id=risk.id, user_context=analyst_ctx,
        treatment_due_date=old_due,
        treatment_status="PLANNED",
    )

    new_due = datetime(2026, 9, 15, 12, 0, 0)
    RiskService.update_treatment(
        db=db_session, risk_id=risk.id, user_context=analyst_ctx,
        treatment_due_date=new_due,
        treatment_status="IN_PROGRESS",
    )

    # Get the last two audit entries (treatment updates)
    history = RiskService.get_risk_history(db_session, risk.id, user_context=analyst_ctx)
    # history[0] = CREATED, history[1] = first update, history[2] = second update
    assert len(history) >= 3

    first_update = history[1]
    assert first_update["previous_state"]["treatment_due_date"] is None
    assert first_update["new_state"]["treatment_due_date"] == old_due.isoformat()

    second_update = history[2]
    assert second_update["previous_state"]["treatment_due_date"] == old_due.isoformat()
    assert second_update["new_state"]["treatment_due_date"] == new_due.isoformat()
    assert second_update["previous_state"]["treatment_status"] == "PLANNED"
    assert second_update["new_state"]["treatment_status"] == "IN_PROGRESS"


# ─── 11. Treatment plan ─────────────────────────────────────────────


def test_treatment_plan_update(db_session, sample_project, analyst_ctx):
    """Treatment plan updates do not change risk status or residual risk."""
    risk = _make_risk(db_session, sample_project, analyst_ctx)

    updated = RiskService.update_treatment(
        db=db_session,
        risk_id=risk.id,
        user_context=analyst_ctx,
        treatment_details="Deploy WAF and schedule monthly patching.",
        treatment_assignee="infra_team_lead",
        treatment_due_date=datetime.now(UTC) + timedelta(days=30),
        treatment_status="IN_PROGRESS",
    )

    assert updated.treatment_assignee == "infra_team_lead"
    assert updated.treatment_status == "IN_PROGRESS"
    # Status and residual risk are unchanged
    assert updated.status == RiskStatus.OPEN.value
    assert updated.residual_risk_score is None


# ─── 12. Treatment strategy validation ──────────────────────────────


def test_valid_treatment_strategies_accepted(db_session, sample_project, analyst_ctx):
    """All four valid treatment strategies are accepted."""
    for strategy in ("Mitigate", "Avoid", "Transfer", "Accept"):
        risk = RiskService.create_risk(
            db=db_session,
            project_id=sample_project.id,
            risk_title=f"Risk with {strategy}",
            asset_or_process="System",
            threat="Threat",
            vulnerability="Vuln",
            impacted_cia="Confidentiality",
            inherent_likelihood=2,
            inherent_impact=2,
            treatment_strategy=strategy,
            user_context=analyst_ctx,
        )
        assert risk.treatment_strategy == strategy


def test_invalid_treatment_strategy_rejected(db_session, sample_project, analyst_ctx):
    """Arbitrary treatment strategy strings are rejected."""
    with pytest.raises(DomainValidationError, match="Invalid treatment_strategy"):
        RiskService.create_risk(
            db=db_session,
            project_id=sample_project.id,
            risk_title="Bad strategy",
            asset_or_process="X",
            threat="T",
            vulnerability="V",
            impacted_cia="C",
            inherent_likelihood=1,
            inherent_impact=1,
            treatment_strategy="Ignore",
            user_context=analyst_ctx,
        )


# ─── 13. Transaction rollback ───────────────────────────────────────


def test_atomic_rollback_on_audit_failure(db_session, sample_project, analyst_ctx, monkeypatch):
    """If audit logging fails, the risk creation is rolled back."""

    def mock_log_fail(*args, **kwargs):
        raise RuntimeError("Audit log disk failure")

    monkeypatch.setattr(
        "iso_assistant.services.risk_service.AuditLogger.log_action",
        mock_log_fail,
    )

    with pytest.raises(RuntimeError, match="Audit log disk failure"):
        RiskService.create_risk(
            db=db_session,
            project_id=sample_project.id,
            risk_title="Ghost risk",
            asset_or_process="X",
            threat="T",
            vulnerability="V",
            impacted_cia="C",
            inherent_likelihood=1,
            inherent_impact=1,
            treatment_strategy="Accept",
            user_context=analyst_ctx,
        )

    orphan = db_session.query(RiskItem).filter(
        RiskItem.project_id == sample_project.id,
        RiskItem.risk_title == "Ghost risk",
    ).first()
    assert orphan is None


# ─── 14. Risk metrics ───────────────────────────────────────────────


def test_risk_metrics_and_overdue(db_session, sample_project, analyst_ctx, risk_owner_ctx):
    """Metrics reflect status distribution, matrix cells, and overdue count."""
    # Create 2 risks
    risk1 = _make_risk(db_session, sample_project, analyst_ctx)
    risk2 = RiskService.create_risk(
        db=db_session,
        project_id=sample_project.id,
        risk_title="Data leak via misconfigured S3",
        asset_or_process="AWS S3 Buckets",
        threat="Public internet exposure of sensitive data",
        vulnerability="No bucket policy audit process",
        impacted_cia="Confidentiality",
        inherent_likelihood=5,
        inherent_impact=5,
        treatment_strategy="Mitigate",
        user_context=analyst_ctx,
        risk_owner="infra_lead",
    )

    # Set risk2 treatment as overdue
    RiskService.update_treatment(
        db=db_session, risk_id=risk2.id, user_context=analyst_ctx,
        treatment_due_date=datetime.now(UTC) - timedelta(days=10),
    )

    # Accept risk1
    RiskService.accept_risk(
        db=db_session, risk_id=risk1.id, user_context=risk_owner_ctx,
        justification="Within tolerance.",
    )

    metrics = RiskService.get_risk_metrics(db_session, sample_project.id, user_context=analyst_ctx)
    assert metrics["total_risks"] == 2
    assert metrics["accepted_risks"] == 1
    assert metrics["open_risks"] == 1
    assert metrics["overdue_treatment_plans"] == 1

    # Inherent matrix: risk1 at 4,4 and risk2 at 5,5
    assert metrics["risk_matrix_inherent"]["4,4"] == 1
    assert metrics["risk_matrix_inherent"]["5,5"] == 1


# ─── 15. RBAC on create ─────────────────────────────────────────────


def test_viewer_cannot_create_risk(db_session, sample_project, auditor_ctx):
    """Auditor lacks CREATE_RISK permission and should be rejected."""
    with pytest.raises(UnauthorizedActionError):
        RiskService.create_risk(
            db=db_session,
            project_id=sample_project.id,
            risk_title="Should fail",
            asset_or_process="X",
            threat="T",
            vulnerability="V",
            impacted_cia="C",
            inherent_likelihood=1,
            inherent_impact=1,
            treatment_strategy="Accept",
            user_context=auditor_ctx,  # Auditor has no CREATE_RISK
        )


# ─── 16. Invalid mapped control ─────────────────────────────────────


def test_invalid_mapped_control(db_session, sample_project, analyst_ctx):
    """Non-existent control ID in mapped_controls is rejected."""
    with pytest.raises(DomainValidationError, match="does not exist"):
        RiskService.create_risk(
            db=db_session,
            project_id=sample_project.id,
            risk_title="Bad mapping",
            asset_or_process="X",
            threat="T",
            vulnerability="V",
            impacted_cia="C",
            inherent_likelihood=1,
            inherent_impact=1,
            treatment_strategy="Accept",
            user_context=analyst_ctx,
            mapped_controls=["FAKE.99.99"],
        )


# ─── 17. AI-generated risk draft ────────────────────────────────────


def test_ai_risk_draft_returns_validated_drafts(db_session, sample_project, analyst_ctx):
    """AI draft generates validated risk suggestions without persisting them."""
    gap_svc = GapAnalysisService()
    assessment = gap_svc.run_ai_assessment_for_control(
        db=db_session,
        project_id=sample_project.id,
        control_id="A.5.15",
        user_context=analyst_ctx,
    )

    svc = RiskService()
    drafts = svc.generate_ai_risk_draft(
        db=db_session,
        project_id=sample_project.id,
        gap_assessment_id=assessment.id,
        user_context=analyst_ctx,
    )

    assert isinstance(drafts, list)
    assert len(drafts) >= 1

    for draft in drafts:
        assert draft["requires_human_review"] is True
        assert draft["status"] == "DRAFT"
        assert 1 <= draft["inherent_likelihood"] <= 5
        assert 1 <= draft["inherent_impact"] <= 5
        assert draft["inherent_risk_score"] == draft["inherent_likelihood"] * draft["inherent_impact"]
        assert draft["gap_assessment_id"] == assessment.id
        assert "AI_DRAFT:" in draft["risk_source"]
        # Residual is suggested but NOT applied
        assert "ai_suggested_residual_likelihood" in draft
        assert "ai_suggested_residual_impact" in draft

    # Confirm nothing was persisted
    risks = db_session.query(RiskItem).filter(
        RiskItem.project_id == sample_project.id,
    ).all()
    assert len(risks) == 0


def test_ai_risk_draft_requires_run_analysis_permission(db_session, sample_project, auditor_ctx):
    """AI draft requires RUN_ANALYSIS permission."""
    gap_svc = GapAnalysisService()
    assessment = gap_svc.run_ai_assessment_for_control(
        db=db_session,
        project_id=sample_project.id,
        control_id="A.5.15",
        user_context=make_ctx(db_session, "admin_x", UserRole.ADMINISTRATOR, {sample_project.id}),
    )

    svc = RiskService()
    with pytest.raises(UnauthorizedActionError):
        svc.generate_ai_risk_draft(
            db=db_session,
            project_id=sample_project.id,
            gap_assessment_id=assessment.id,
            user_context=auditor_ctx,  # Auditor lacks RUN_ANALYSIS
        )


# ─── 18. Cross-project isolation ────────────────────────────────────


def test_cross_project_risk_history_isolation(db_session, analyst_ctx):
    """get_risk_history only returns audit logs for the requested risk entity."""
    proj_a = Project(name="Proj A", organization_name="Org A")
    proj_b = Project(name="Proj B", organization_name="Org B")
    db_session.add_all([proj_a, proj_b])
    db_session.commit()

    both_ctx = make_ctx(db_session, analyst_ctx.user_id, analyst_ctx.role, {proj_a.id, proj_b.id})

    risk_a = RiskService.create_risk(
        db=db_session, project_id=proj_a.id,
        risk_title="Risk A", asset_or_process="A", threat="T", vulnerability="V",
        impacted_cia="C", inherent_likelihood=1, inherent_impact=1,
        treatment_strategy="Accept", user_context=both_ctx,
    )
    risk_b = RiskService.create_risk(
        db=db_session, project_id=proj_b.id,
        risk_title="Risk B", asset_or_process="B", threat="T", vulnerability="V",
        impacted_cia="C", inherent_likelihood=1, inherent_impact=1,
        treatment_strategy="Accept", user_context=both_ctx,
    )

    history_a = RiskService.get_risk_history(db_session, risk_a.id, user_context=both_ctx)
    history_b = RiskService.get_risk_history(db_session, risk_b.id, user_context=both_ctx)
    assert len(history_a) == 1
    assert len(history_b) == 1
    assert history_a[0]["new_state"]["risk_title"] == "Risk A"
    assert history_b[0]["new_state"]["risk_title"] == "Risk B"


def test_cross_project_metrics_isolation(db_session, analyst_ctx):
    """get_risk_metrics returns only risks belonging to the requested project."""
    proj_a = Project(name="Proj A", organization_name="Org A")
    proj_b = Project(name="Proj B", organization_name="Org B")
    db_session.add_all([proj_a, proj_b])
    db_session.commit()

    both_ctx = make_ctx(db_session, analyst_ctx.user_id, analyst_ctx.role, {proj_a.id, proj_b.id})

    RiskService.create_risk(
        db=db_session, project_id=proj_a.id,
        risk_title="Risk A1", asset_or_process="A", threat="T", vulnerability="V",
        impacted_cia="C", inherent_likelihood=3, inherent_impact=3,
        treatment_strategy="Mitigate", user_context=both_ctx,
    )
    RiskService.create_risk(
        db=db_session, project_id=proj_a.id,
        risk_title="Risk A2", asset_or_process="A", threat="T", vulnerability="V",
        impacted_cia="C", inherent_likelihood=2, inherent_impact=2,
        treatment_strategy="Accept", user_context=both_ctx,
    )
    RiskService.create_risk(
        db=db_session, project_id=proj_b.id,
        risk_title="Risk B1", asset_or_process="B", threat="T", vulnerability="V",
        impacted_cia="C", inherent_likelihood=5, inherent_impact=5,
        treatment_strategy="Avoid", user_context=both_ctx,
    )

    metrics_a = RiskService.get_risk_metrics(db_session, proj_a.id, user_context=both_ctx)
    metrics_b = RiskService.get_risk_metrics(db_session, proj_b.id, user_context=both_ctx)
    assert metrics_a["total_risks"] == 2
    assert metrics_b["total_risks"] == 1
    # Proj B should not see Proj A's 3,3 cell
    assert "3,3" not in metrics_b["risk_matrix_inherent"]
    assert "5,5" in metrics_b["risk_matrix_inherent"]
