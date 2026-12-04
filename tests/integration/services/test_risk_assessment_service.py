"""Integration tests for the Risk Assessment Service (TASK 6.3.1)."""

from __future__ import annotations

import pytest

from iso_assistant.constants import AuditAction, UserRole
from iso_assistant.db.models import AuditLog, Finding, Project, Risk
from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.risk.contracts import (
    ImplementationStatus,
    RiskAcceptanceError,
    RiskIntegrityError,
    RiskLevel,
    RiskLifecycleStatus,
    RiskNotFoundError,
    RiskTransitionError,
    TreatmentOption,
)
from iso_assistant.services.risk_assessment_service import RiskAssessmentService


def _finding(db, project_id: str, *, key: str = "F-1", category: str = "POTENTIAL_GAP") -> Finding:
    finding = Finding(
        project_id=project_id,
        analysis_id="analysis-1",
        finding_key=key,
        category=category,
        title="Finding",
        description="Description",
        justification="Justification",
        standard_edition="ISO/IEC 27001:2022",
    )
    db.add(finding)
    db.flush()
    return finding


def _create(db, ctx, project_id: str, **kwargs):
    params = {"title": "Unauthorised access"}
    params.update(kwargs)
    return RiskAssessmentService.create_risk(db, ctx, project_id, **params)


def test_create_risk_is_independent_from_findings(in_memory_db, sample_project, _make_user_context):
    ctx = _make_user_context("u-admin", UserRole.ADMINISTRATOR, sample_project.id)
    finding = _finding(in_memory_db, sample_project.id)

    view = _create(
        in_memory_db,
        ctx,
        sample_project.id,
        source_finding_ids=[finding.id],
        risk_owner_id="u-admin",
        affected_assets=["APP-1"],
        methodology_id="DEMO_5X5",
        methodology_version="1.0.0",
    )
    in_memory_db.commit()

    assert view.project_id == sample_project.id
    assert view.title == "Unauthorised access"
    assert view.source_finding_ids == [finding.id]
    assert view.affected_assets == ["APP-1"]
    assert view.treatment_status == RiskLifecycleStatus.DRAFT.value
    assert view.likelihood is None and view.impact is None
    assert view.inherent_risk_level is None
    assert view.risk_owner_id == "u-admin"


def test_assess_risk_uses_versioned_profile(in_memory_db, sample_project, _make_user_context):
    ctx = _make_user_context("u-admin", UserRole.ADMINISTRATOR, sample_project.id)
    risk = _create(in_memory_db, ctx, sample_project.id)

    assessed = RiskAssessmentService.assess_risk(
        in_memory_db, ctx, sample_project.id, risk.risk_id, likelihood=3, impact=4
    )
    in_memory_db.commit()

    assert assessed.likelihood == 3 and assessed.impact == 4
    assert assessed.inherent_risk_level == RiskLevel.HIGH.value
    assert assessed.treatment_status == RiskLifecycleStatus.ASSESSED.value


def test_assess_risk_rejects_out_of_scale_rating(in_memory_db, sample_project, _make_user_context):
    ctx = _make_user_context("u-admin", UserRole.ADMINISTRATOR, sample_project.id)
    risk = _create(in_memory_db, ctx, sample_project.id)

    with pytest.raises(ValueError):
        RiskAssessmentService.assess_risk(
            in_memory_db, ctx, sample_project.id, risk.risk_id, likelihood=0, impact=3
        )


def test_link_and_unlink_findings_are_project_scoped(
    in_memory_db, sample_project, _make_user_context
):
    ctx = _make_user_context("u-admin", UserRole.ADMINISTRATOR, sample_project.id)
    first = _finding(in_memory_db, sample_project.id, key="F-1")
    second = _finding(in_memory_db, sample_project.id, key="F-2")
    other_project = Project(
        id="99999999-9999-9999-9999-999999999999",
        name="Other",
        organization_name="O",
        scope_description="s",
    )
    in_memory_db.add(other_project)
    in_memory_db.flush()
    foreign = _finding(in_memory_db, other_project.id, key="F-OTHER")
    risk = _create(in_memory_db, ctx, sample_project.id)

    linked = RiskAssessmentService.link_findings(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        [first.id, second.id, first.id],
    )
    in_memory_db.commit()
    assert linked.source_finding_ids == [first.id, second.id]

    with pytest.raises(RiskIntegrityError):
        RiskAssessmentService.link_findings(
            in_memory_db, ctx, sample_project.id, risk.risk_id, [foreign.id]
        )

    unlinked = RiskAssessmentService.unlink_finding(
        in_memory_db, ctx, sample_project.id, risk.risk_id, first.id
    )
    in_memory_db.commit()
    assert unlinked.source_finding_ids == [second.id]
    with pytest.raises(RiskIntegrityError):
        RiskAssessmentService.unlink_finding(
            in_memory_db, ctx, sample_project.id, risk.risk_id, first.id
        )


def test_create_risk_rejects_empty_title(in_memory_db, sample_project, _make_user_context):
    ctx = _make_user_context("u-admin", UserRole.ADMINISTRATOR, sample_project.id)
    with pytest.raises(RiskIntegrityError):
        _create(in_memory_db, ctx, sample_project.id, title="   ")


def test_full_treatment_lifecycle(in_memory_db, sample_project, _make_user_context):
    ctx = _make_user_context("u-admin", UserRole.ADMINISTRATOR, sample_project.id)
    risk = _create(in_memory_db, ctx, sample_project.id, risk_owner_id="u-admin")
    RiskAssessmentService.assess_risk(
        in_memory_db, ctx, sample_project.id, risk.risk_id, likelihood=4, impact=5
    )

    planned = RiskAssessmentService.create_treatment_plan(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        treatment_option=TreatmentOption.MODIFY,
        treatment_plan="Apply MFA",
        responsible_user_id="u-admin",
        expected_residual_likelihood=2,
        expected_residual_impact=2,
    )
    in_memory_db.commit()
    assert planned.treatment_status == RiskLifecycleStatus.TREATMENT_PLANNED.value
    assert planned.treatments[0].residual_risk_level == RiskLevel.LOW.value
    treatment_id = planned.treatments[0].treatment_id

    in_progress = RiskAssessmentService.update_treatment_progress(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        treatment_id,
        implementation_status=ImplementationStatus.IN_PROGRESS,
    )
    in_memory_db.commit()
    assert in_progress.treatment_status == RiskLifecycleStatus.IN_PROGRESS.value

    pending = RiskAssessmentService.submit_for_review(
        in_memory_db, ctx, sample_project.id, risk.risk_id
    )
    in_memory_db.commit()
    assert pending.treatment_status == RiskLifecycleStatus.PENDING_REVIEW.value

    treated = RiskAssessmentService.review_treatment(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        decision="TREATED",
        comment="MFA verified",
    )
    in_memory_db.commit()
    assert treated.treatment_status == RiskLifecycleStatus.TREATED.value
    assert treated.reviews[-1].decision == "TREATED"

    accepted = RiskAssessmentService.accept_risk(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        comment="Residual accepted by owner",
    )
    in_memory_db.commit()
    assert accepted.treatment_status == RiskLifecycleStatus.ACCEPTED.value

    closed = RiskAssessmentService.close_risk(
        in_memory_db, ctx, sample_project.id, risk.risk_id, comment="closed"
    )
    in_memory_db.commit()
    assert closed.treatment_status == RiskLifecycleStatus.CLOSED.value
    assert closed.reviews[-1].decision == "CLOSED"

    history = RiskAssessmentService.get_risk_history(
        in_memory_db, ctx, sample_project.id, risk.risk_id
    )
    in_memory_db.commit()
    assert [h.action for h in history].count(AuditAction.RISK_ACCEPTED.value) == 1
    assert any(h.action == "TREATED" for h in history)


def test_review_rework_returns_to_in_progress(in_memory_db, sample_project, _make_user_context):
    ctx = _make_user_context("u-admin", UserRole.ADMINISTRATOR, sample_project.id)
    risk = _create(in_memory_db, ctx, sample_project.id)
    RiskAssessmentService.assess_risk(
        in_memory_db, ctx, sample_project.id, risk.risk_id, likelihood=3, impact=3
    )
    planned = RiskAssessmentService.create_treatment_plan(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        treatment_option=TreatmentOption.RETAIN,
        treatment_plan="Monitor",
        expected_residual_likelihood=2,
        expected_residual_impact=2,
    )
    RiskAssessmentService.update_treatment_progress(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        planned.treatments[0].treatment_id,
        implementation_status=ImplementationStatus.IN_PROGRESS,
    )
    RiskAssessmentService.submit_for_review(
        in_memory_db, ctx, sample_project.id, risk.risk_id
    )
    rework = RiskAssessmentService.review_treatment(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        decision="REWORK",
        comment="Needs more evidence",
    )
    in_memory_db.commit()
    assert rework.treatment_status == RiskLifecycleStatus.IN_PROGRESS.value
    assert rework.reviews[-1].decision == "REWORK"


def test_accept_requires_residual_level_and_comment(
    in_memory_db, sample_project, _make_user_context
):
    ctx = _make_user_context("u-risk", UserRole.RISK_OWNER, sample_project.id)
    risk = _create(in_memory_db, ctx, sample_project.id)
    RiskAssessmentService.assess_risk(
        in_memory_db, ctx, sample_project.id, risk.risk_id, likelihood=3, impact=3
    )
    RiskAssessmentService.create_treatment_plan(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        treatment_option=TreatmentOption.MODIFY,
        treatment_plan="Plan without residual estimate",
    )
    with pytest.raises(RiskAcceptanceError):
        RiskAssessmentService.accept_risk(
            in_memory_db, ctx, sample_project.id, risk.risk_id, comment="accept"
        )

    RiskAssessmentService.create_treatment_plan(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        treatment_option=TreatmentOption.MODIFY,
        treatment_plan="Plan with residual estimate",
        expected_residual_likelihood=1,
        expected_residual_impact=2,
    )
    with pytest.raises(RiskAcceptanceError):
        RiskAssessmentService.accept_risk(
            in_memory_db, ctx, sample_project.id, risk.risk_id, comment="   "
        )

    accepted = RiskAssessmentService.accept_risk(
        in_memory_db, ctx, sample_project.id, risk.risk_id, comment="accepted"
    )
    in_memory_db.commit()
    assert accepted.treatment_status == RiskLifecycleStatus.ACCEPTED.value


def test_close_requires_owner_treatment_and_acceptance_review(
    in_memory_db, sample_project, _make_user_context
):
    ctx = _make_user_context("u-admin", UserRole.ADMINISTRATOR, sample_project.id)
    risk = _create(in_memory_db, ctx, sample_project.id)
    RiskAssessmentService.assess_risk(
        in_memory_db, ctx, sample_project.id, risk.risk_id, likelihood=2, impact=2
    )
    RiskAssessmentService.create_treatment_plan(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        treatment_option=TreatmentOption.MODIFY,
        treatment_plan="Fix",
        expected_residual_likelihood=1,
        expected_residual_impact=1,
    )
    with pytest.raises(RiskTransitionError):
        RiskAssessmentService.close_risk(in_memory_db, ctx, sample_project.id, risk.risk_id)

    RiskAssessmentService.accept_risk(
        in_memory_db, ctx, sample_project.id, risk.risk_id, comment="accept"
    )
    # Owner is still missing: closing must fail even after acceptance.
    with pytest.raises(RiskTransitionError):
        RiskAssessmentService.close_risk(in_memory_db, ctx, sample_project.id, risk.risk_id)


def test_invalid_transition_is_rejected(in_memory_db, sample_project, _make_user_context):
    ctx = _make_user_context("u-admin", UserRole.ADMINISTRATOR, sample_project.id)
    risk = _create(in_memory_db, ctx, sample_project.id)
    with pytest.raises(RiskTransitionError):
        RiskAssessmentService.submit_for_review(
            in_memory_db, ctx, sample_project.id, risk.risk_id
        )


def test_rbac_and_project_isolation(in_memory_db, sample_project, _make_user_context):
    admin = _make_user_context("u-admin", UserRole.ADMINISTRATOR, sample_project.id)
    analyst = _make_user_context("u-analyst", UserRole.ANALYST, sample_project.id)
    auditor = _make_user_context("u-auditor", UserRole.AUDITOR, sample_project.id)
    risk = _create(in_memory_db, admin, sample_project.id)

    with pytest.raises(UnauthorizedActionError):
        _create(in_memory_db, auditor, sample_project.id)
    with pytest.raises(UnauthorizedActionError):
        RiskAssessmentService.assess_risk(
            in_memory_db, auditor, sample_project.id, risk.risk_id, likelihood=1, impact=1
        )

    other = Project(
        id="99999999-9999-9999-9999-999999999999",
        name="Other",
        organization_name="O",
        scope_description="s",
    )
    in_memory_db.add(other)
    in_memory_db.flush()
    other_admin = _make_user_context("u-other", UserRole.ADMINISTRATOR, other.id)

    with pytest.raises(RiskNotFoundError):
        RiskAssessmentService.get_risk(in_memory_db, other_admin, other.id, risk.risk_id)
    with pytest.raises(UnauthorizedActionError):
        RiskAssessmentService.get_risk(in_memory_db, admin, other.id, risk.risk_id)

    # Analyst may create/update but may not accept.
    analyst_risk = _create(in_memory_db, analyst, sample_project.id)
    RiskAssessmentService.assess_risk(
        in_memory_db, analyst, sample_project.id, analyst_risk.risk_id, likelihood=1, impact=1
    )
    with pytest.raises(UnauthorizedActionError):
        RiskAssessmentService.accept_risk(
            in_memory_db, analyst, sample_project.id, analyst_risk.risk_id, comment="no"
        )


def test_list_and_summary_filters(in_memory_db, sample_project, _make_user_context):
    ctx = _make_user_context("u-admin", UserRole.ADMINISTRATOR, sample_project.id)
    low = _create(in_memory_db, ctx, sample_project.id, title="Low")
    high = _create(in_memory_db, ctx, sample_project.id, title="High")
    RiskAssessmentService.assess_risk(
        in_memory_db, ctx, sample_project.id, low.risk_id, likelihood=1, impact=1
    )
    RiskAssessmentService.assess_risk(
        in_memory_db, ctx, sample_project.id, high.risk_id, likelihood=5, impact=5
    )
    in_memory_db.commit()

    summaries = RiskAssessmentService.list_risks(in_memory_db, ctx, sample_project.id)
    assert {s.title for s in summaries} == {"Low", "High"}
    highs = RiskAssessmentService.list_risks(
        in_memory_db, ctx, sample_project.id, level=RiskLevel.CRITICAL.value
    )
    assert [s.risk_id for s in highs] == [high.risk_id]
    assessed = RiskAssessmentService.list_risks(
        in_memory_db, ctx, sample_project.id, status=RiskLifecycleStatus.ASSESSED.value
    )
    assert len(assessed) == 2


def test_audit_rows_are_written_for_creation_and_assessment(
    in_memory_db, sample_project, _make_user_context
):
    ctx = _make_user_context("u-admin", UserRole.ADMINISTRATOR, sample_project.id)
    risk = _create(in_memory_db, ctx, sample_project.id)
    RiskAssessmentService.assess_risk(
        in_memory_db, ctx, sample_project.id, risk.risk_id, likelihood=2, impact=2
    )
    in_memory_db.commit()

    actions = {
        row.action
        for row in in_memory_db.query(AuditLog)
        .filter(AuditLog.project_id == sample_project.id, AuditLog.entity_id == risk.risk_id)
        .all()
    }
    assert AuditAction.RISK_CREATED.value in actions
    assert AuditAction.RISK_ASSESSED.value in actions


def test_risk_rows_are_isolated_by_project(in_memory_db, sample_project, _make_user_context):
    ctx = _make_user_context("u-admin", UserRole.ADMINISTRATOR, sample_project.id)
    _create(in_memory_db, ctx, sample_project.id)
    in_memory_db.commit()

    assert in_memory_db.query(Risk).filter(Risk.project_id == sample_project.id).count() == 1
    assert (
        in_memory_db.query(Risk)
        .filter(Risk.project_id == "00000000-0000-0000-0000-000000000000")
        .count()
        == 0
    )