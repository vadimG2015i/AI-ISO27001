from datetime import UTC, datetime, timedelta

from iso_assistant.constants import AuditAction, UserRole
from iso_assistant.db.models import AuditLog
from iso_assistant.risk.contracts import (
    ActionPriority,
    NotificationType,
    ReviewFrequency,
    ReviewType,
    RiskLevel,
    TreatmentActionStatus,
    TreatmentOption,
)
from iso_assistant.services.risk_assessment_service import RiskAssessmentService


def test_risk_management_e2e_journey(in_memory_db, sample_project, _make_user_context):
    ctx = _make_user_context("risk-admin", UserRole.ADMINISTRATOR, sample_project.id)
    project_id = sample_project.id

    risk = RiskAssessmentService.create_risk(
        in_memory_db,
        ctx,
        project_id,
        title="Синтетический риск",
        risk_owner_id="risk-admin",
        description="Описание",
        risk_category="Operational",
        affected_assets=["Process"],
        threat_description="Threat",
        vulnerability_description="Vulnerability",
        potential_consequences="Confidentiality",
    )
    in_memory_db.commit()

    initial = RiskAssessmentService.assess_risk(
        in_memory_db, ctx, project_id, risk.risk_id, likelihood=4, impact=5
    )
    in_memory_db.commit()
    assert initial.inherent_risk_level == RiskLevel.CRITICAL.value

    action = RiskAssessmentService.create_treatment_action(
        in_memory_db,
        ctx,
        project_id,
        risk.risk_id,
        name="Внедрить MFA",
        action_type=TreatmentOption.MODIFY,
        responsible_user_id="risk-admin",
        priority=ActionPriority.HIGH,
        due_date=datetime.now(UTC) - timedelta(days=1),
    )
    in_memory_db.commit()
    assert action.overdue is True

    started = RiskAssessmentService.transition_treatment_action(
        in_memory_db,
        ctx,
        project_id,
        risk.risk_id,
        action.action_id,
        new_status=TreatmentActionStatus.IN_PROGRESS,
    )
    in_memory_db.commit()
    progress = RiskAssessmentService.get_treatment_progress(
        in_memory_db, ctx, project_id, risk.risk_id
    )
    assert progress.total_actions == 1
    assert progress.active_actions == 1
    assert progress.overdue_actions == 1
    assert started.status == TreatmentActionStatus.IN_PROGRESS.value

    scheduled = RiskAssessmentService.schedule_risk_review(
        in_memory_db,
        ctx,
        project_id,
        risk.risk_id,
        frequency=ReviewFrequency.QUARTERLY,
        review_owner_id="risk-admin",
        reason="Периодический пересмотр",
    )
    in_memory_db.commit()
    assert scheduled.review_required is True

    reviewed = RiskAssessmentService.perform_risk_review(
        in_memory_db,
        ctx,
        project_id,
        risk.risk_id,
        review_type=ReviewType.SCHEDULED,
        new_likelihood=2,
        new_impact=3,
        comment="Меры внедрены",
        decision="CONTINUE",
    )
    in_memory_db.commit()
    assert reviewed.current_risk_level == RiskLevel.MEDIUM.value
    assert reviewed.review_required is False

    residual = RiskAssessmentService.assess_residual_risk(
        in_memory_db,
        ctx,
        project_id,
        risk.risk_id,
        likelihood=1,
        impact=2,
        justification="Компенсирующий контроль проверен",
        action_ids=[action.action_id],
    )
    in_memory_db.commit()
    assert residual.inherent_risk_level == RiskLevel.CRITICAL.value
    assert residual.residual_risk_level == RiskLevel.LOW.value

    notifications = RiskAssessmentService.generate_due_notifications(
        in_memory_db, ctx, project_id
    )
    in_memory_db.commit()
    assert any(
        n.notification_type == NotificationType.ACTION_OVERDUE.value
        for n in notifications
    )

    escalation = RiskAssessmentService.create_escalation(
        in_memory_db,
        ctx,
        project_id,
        risk.risk_id,
        reason="Просроченное действие",
        recipient_id="risk-admin",
    )
    in_memory_db.commit()
    resolved = RiskAssessmentService.resolve_escalation(
        in_memory_db,
        ctx,
        project_id,
        risk.risk_id,
        escalation.escalation_id,
        comment="Решено",
    )
    in_memory_db.commit()
    assert resolved.status == "RESOLVED"

    history = RiskAssessmentService.get_risk_history(
        in_memory_db, ctx, project_id, risk.risk_id
    )
    assert history
    comparison = RiskAssessmentService.compare_initial_and_residual_risk(
        in_memory_db, ctx, project_id, risk.risk_id
    )
    assert comparison["initial"]["level"] == RiskLevel.CRITICAL.value
    assert comparison["residual"]["level"] == RiskLevel.LOW.value
    assert (
        in_memory_db.query(AuditLog)
        .filter(
            AuditLog.project_id == project_id,
            AuditLog.action == AuditAction.RISK_CREATED.value,
        )
        .count()
        == 1
    )