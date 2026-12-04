"""Integration tests for risk treatment monitoring (TASK 6.3.2)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from iso_assistant.constants import UserRole
from iso_assistant.db.models import Project, RiskNotification
from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.risk.contracts import (
    ActionPriority,
    NotificationType,
    ReviewFrequency,
    ReviewType,
    RiskIntegrityError,
    RiskLevel,
    RiskNotFoundError,
    RiskTransitionError,
    TreatmentActionStatus,
    TreatmentOption,
)
from iso_assistant.services.risk_assessment_service import RiskAssessmentService


def _risk(db, ctx, project_id: str, **kwargs):
    return RiskAssessmentService.create_risk(
        db, ctx, project_id, title="Monitored risk", risk_owner_id="u-admin", **kwargs
    )


def _assess(db, ctx, project_id: str, risk_id: str, likelihood: int = 4, impact: int = 5):
    return RiskAssessmentService.assess_risk(
        db, ctx, project_id, risk_id, likelihood=likelihood, impact=impact
    )


def test_treatment_action_lifecycle_and_progress(
    in_memory_db, sample_project, _make_user_context
):
    ctx = _make_user_context("u-admin", UserRole.ADMINISTRATOR, sample_project.id)
    risk = _risk(in_memory_db, ctx, sample_project.id)
    _assess(in_memory_db, ctx, sample_project.id, risk.risk_id)

    action = RiskAssessmentService.create_treatment_action(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        name="Apply MFA",
        action_type=TreatmentOption.MODIFY,
        responsible_user_id="u-admin",
        priority=ActionPriority.HIGH,
    )
    in_memory_db.commit()
    assert action.status == TreatmentActionStatus.PLANNED.value
    assert action.progress_percent == 0

    started = RiskAssessmentService.transition_treatment_action(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        action.action_id,
        new_status=TreatmentActionStatus.IN_PROGRESS,
    )
    in_memory_db.commit()
    assert started.progress_percent >= 1

    blocked = RiskAssessmentService.transition_treatment_action(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        action.action_id,
        new_status=TreatmentActionStatus.BLOCKED,
        blocked_reason="Waiting for vendor",
    )
    in_memory_db.commit()
    assert blocked.status == TreatmentActionStatus.BLOCKED.value
    assert blocked.blocked_reason == "Waiting for vendor"

    resumed = RiskAssessmentService.transition_treatment_action(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        action.action_id,
        new_status=TreatmentActionStatus.IN_PROGRESS,
    )
    in_memory_db.commit()
    assert resumed.status == TreatmentActionStatus.IN_PROGRESS.value

    completed = RiskAssessmentService.transition_treatment_action(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        action.action_id,
        new_status=TreatmentActionStatus.COMPLETED,
    )
    in_memory_db.commit()
    assert completed.status == TreatmentActionStatus.COMPLETED.value
    assert completed.progress_percent == 100
    assert completed.completed_at is not None

    progress = RiskAssessmentService.get_treatment_progress(
        in_memory_db, ctx, sample_project.id, risk.risk_id
    )
    assert progress.total_actions == 1
    assert progress.completed_actions == 1
    assert progress.progress_percent == 100


def test_blocked_and_cancelled_require_reason(in_memory_db, sample_project, _make_user_context):
    ctx = _make_user_context("u-admin", UserRole.ADMINISTRATOR, sample_project.id)
    risk = _risk(in_memory_db, ctx, sample_project.id)
    action = RiskAssessmentService.create_treatment_action(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        name="Action",
        action_type=TreatmentOption.RETAIN,
    )
    in_memory_db.commit()

    with pytest.raises(RiskIntegrityError):
        RiskAssessmentService.transition_treatment_action(
            in_memory_db,
            ctx,
            sample_project.id,
            risk.risk_id,
            action.action_id,
            new_status=TreatmentActionStatus.CANCELLED,
        )
    RiskAssessmentService.transition_treatment_action(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        action.action_id,
        new_status=TreatmentActionStatus.IN_PROGRESS,
    )
    with pytest.raises(RiskIntegrityError):
        RiskAssessmentService.transition_treatment_action(
            in_memory_db,
            ctx,
            sample_project.id,
            risk.risk_id,
            action.action_id,
            new_status=TreatmentActionStatus.BLOCKED,
        )


def test_invalid_action_transition_is_rejected(
    in_memory_db, sample_project, _make_user_context
):
    ctx = _make_user_context("u-admin", UserRole.ADMINISTRATOR, sample_project.id)
    risk = _risk(in_memory_db, ctx, sample_project.id)
    action = RiskAssessmentService.create_treatment_action(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        name="Action",
        action_type=TreatmentOption.MODIFY,
    )
    in_memory_db.commit()
    with pytest.raises(RiskTransitionError):
        RiskAssessmentService.transition_treatment_action(
            in_memory_db,
            ctx,
            sample_project.id,
            risk.risk_id,
            action.action_id,
            new_status=TreatmentActionStatus.COMPLETED,
        )


def test_overdue_action_is_computed_not_assigned(
    in_memory_db, sample_project, _make_user_context
):
    ctx = _make_user_context("u-admin", UserRole.ADMINISTRATOR, sample_project.id)
    risk = _risk(in_memory_db, ctx, sample_project.id)
    past = datetime.now(UTC) - timedelta(days=1)
    action = RiskAssessmentService.create_treatment_action(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        name="Overdue",
        action_type=TreatmentOption.MODIFY,
        due_date=past,
    )
    in_memory_db.commit()
    assert action.overdue is True
    overdue = RiskAssessmentService.list_overdue_treatments(
        in_memory_db, ctx, sample_project.id
    )
    assert [a.action_id for a in overdue] == [action.action_id]
    refreshed = RiskAssessmentService.get_treatment_action(
        in_memory_db, ctx, sample_project.id, risk.risk_id, action.action_id
    )
    assert refreshed.status == TreatmentActionStatus.PLANNED.value


def test_review_scheduling_and_performance(in_memory_db, sample_project, _make_user_context):
    ctx = _make_user_context("u-admin", UserRole.ADMINISTRATOR, sample_project.id)
    risk = _risk(in_memory_db, ctx, sample_project.id)
    _assess(in_memory_db, ctx, sample_project.id, risk.risk_id)

    scheduled = RiskAssessmentService.schedule_risk_review(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        frequency=ReviewFrequency.QUARTERLY,
        review_owner_id="u-admin",
        reason="Periodic",
    )
    in_memory_db.commit()
    assert scheduled.review_frequency == ReviewFrequency.QUARTERLY.value
    assert scheduled.next_review_at is not None
    assert scheduled.review_required is True

    reviewed = RiskAssessmentService.perform_risk_review(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        review_type=ReviewType.SCHEDULED,
        new_likelihood=2,
        new_impact=3,
        comment="Controls effective",
        decision="CONTINUE",
    )
    in_memory_db.commit()
    assert reviewed.current_risk_level == RiskLevel.MEDIUM.value
    assert reviewed.last_review_at is not None
    assert reviewed.review_required is False
    records = RiskAssessmentService.list_risk_reviews(
        in_memory_db, ctx, sample_project.id, risk.risk_id
    )
    assert len(records) == 1
    assert records[0].previous_risk_level == RiskLevel.CRITICAL.value


def test_residual_risk_does_not_rewrite_initial(
    in_memory_db, sample_project, _make_user_context
):
    ctx = _make_user_context("u-admin", UserRole.ADMINISTRATOR, sample_project.id)
    risk = _risk(in_memory_db, ctx, sample_project.id)
    _assess(in_memory_db, ctx, sample_project.id, risk.risk_id)
    action = RiskAssessmentService.create_treatment_action(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        name="Fix",
        action_type=TreatmentOption.MODIFY,
    )
    in_memory_db.commit()

    residual = RiskAssessmentService.assess_residual_risk(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        likelihood=1,
        impact=2,
        justification="Compensating control verified",
        action_ids=[action.action_id],
    )
    in_memory_db.commit()
    assert residual.inherent_risk_level == RiskLevel.CRITICAL.value
    assert residual.residual_risk_level == RiskLevel.LOW.value
    assert residual.residual_action_ids == [action.action_id]
    history = RiskAssessmentService.get_residual_risk_history(
        in_memory_db, ctx, sample_project.id, risk.risk_id
    )
    assert len(history) == 1
    comparison = RiskAssessmentService.compare_initial_and_residual_risk(
        in_memory_db, ctx, sample_project.id, risk.risk_id
    )
    assert comparison["initial"]["level"] == RiskLevel.CRITICAL.value
    assert comparison["residual"]["level"] == RiskLevel.LOW.value


def test_residual_risk_requires_justification_and_known_actions(
    in_memory_db, sample_project, _make_user_context
):
    ctx = _make_user_context("u-admin", UserRole.ADMINISTRATOR, sample_project.id)
    risk = _risk(in_memory_db, ctx, sample_project.id)
    with pytest.raises(RiskIntegrityError):
        RiskAssessmentService.assess_residual_risk(
            in_memory_db,
            ctx,
            sample_project.id,
            risk.risk_id,
            likelihood=1,
            impact=1,
            justification="",
        )
    with pytest.raises(RiskIntegrityError):
        RiskAssessmentService.assess_residual_risk(
            in_memory_db,
            ctx,
            sample_project.id,
            risk.risk_id,
            likelihood=1,
            impact=1,
            justification="ok",
            action_ids=["missing"],
        )


def test_notifications_are_deduplicated(in_memory_db, sample_project, _make_user_context):
    ctx = _make_user_context("u-admin", UserRole.ADMINISTRATOR, sample_project.id)
    risk = _risk(in_memory_db, ctx, sample_project.id)
    RiskAssessmentService.create_treatment_action(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        name="Overdue",
        action_type=TreatmentOption.MODIFY,
        due_date=datetime.now(UTC) - timedelta(days=1),
    )
    in_memory_db.commit()

    first = RiskAssessmentService.generate_due_notifications(
        in_memory_db, ctx, sample_project.id
    )
    second = RiskAssessmentService.generate_due_notifications(
        in_memory_db, ctx, sample_project.id
    )
    in_memory_db.commit()
    assert len(first) == len(second) >= 1
    assert (
        in_memory_db.query(RiskNotification)
        .filter(RiskNotification.project_id == sample_project.id)
        .count()
        == len(first)
    )
    assert any(
        n.notification_type == NotificationType.ACTION_OVERDUE.value for n in first
    )


def test_mark_notification_read(in_memory_db, sample_project, _make_user_context):
    ctx = _make_user_context("u-admin", UserRole.ADMINISTRATOR, sample_project.id)
    risk = _risk(in_memory_db, ctx, sample_project.id)
    RiskAssessmentService.create_treatment_action(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        name="Overdue",
        action_type=TreatmentOption.MODIFY,
        due_date=datetime.now(UTC) - timedelta(days=1),
    )
    in_memory_db.commit()
    notifications = RiskAssessmentService.generate_due_notifications(
        in_memory_db, ctx, sample_project.id
    )
    updated = RiskAssessmentService.mark_notification_read(
        in_memory_db, ctx, sample_project.id, notifications[0].notification_id
    )
    in_memory_db.commit()
    assert updated.status == "READ"
    assert updated.read_at is not None


def test_escalation_lifecycle(in_memory_db, sample_project, _make_user_context):
    ctx = _make_user_context("u-admin", UserRole.ADMINISTRATOR, sample_project.id)
    risk = _risk(in_memory_db, ctx, sample_project.id)
    escalation = RiskAssessmentService.create_escalation(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        reason="Overdue treatment",
        recipient_id="u-admin",
    )
    in_memory_db.commit()
    assert escalation.status == "OPEN"
    resolved = RiskAssessmentService.resolve_escalation(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        escalation.escalation_id,
        comment="Resolved",
    )
    in_memory_db.commit()
    assert resolved.status == "RESOLVED"
    assert resolved.resolved_by == "u-admin"


def test_monitoring_rbac_and_project_isolation(
    in_memory_db, sample_project, _make_user_context
):
    admin = _make_user_context("u-admin", UserRole.ADMINISTRATOR, sample_project.id)
    auditor = _make_user_context("u-auditor", UserRole.AUDITOR, sample_project.id)
    risk = _risk(in_memory_db, admin, sample_project.id)

    with pytest.raises(UnauthorizedActionError):
        RiskAssessmentService.create_treatment_action(
            in_memory_db,
            auditor,
            sample_project.id,
            risk.risk_id,
            name="Nope",
            action_type=TreatmentOption.MODIFY,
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
        RiskAssessmentService.list_treatment_actions(
            in_memory_db, other_admin, other.id, risk.risk_id
        )
    with pytest.raises(UnauthorizedActionError):
        RiskAssessmentService.list_treatment_actions(
            in_memory_db, admin, other.id, risk.risk_id
        )


def test_risk_summary_contains_monitoring_fields(
    in_memory_db, sample_project, _make_user_context
):
    ctx = _make_user_context("u-admin", UserRole.ADMINISTRATOR, sample_project.id)
    risk = _risk(in_memory_db, ctx, sample_project.id)
    _assess(in_memory_db, ctx, sample_project.id, risk.risk_id)
    RiskAssessmentService.create_treatment_action(
        in_memory_db,
        ctx,
        sample_project.id,
        risk.risk_id,
        name="Action",
        action_type=TreatmentOption.MODIFY,
    )
    in_memory_db.commit()
    summary = RiskAssessmentService.list_risks(
        in_memory_db, ctx, sample_project.id
    )[0]
    assert summary.current_risk_level == RiskLevel.CRITICAL.value
    assert summary.treatment_progress == 0
    assert summary.overdue_actions == 0
    assert summary.review_required is False