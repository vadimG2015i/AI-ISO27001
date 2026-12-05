"""Risk Assessment Service Layer (TASK 6.3.1).

Creates and manages project risks independently from findings, using the
existing UserContext/RBAC/Audit and project-scoped queries. The numeric level is
computed by the versioned, deterministic profile engine; the LLM never changes
risk state or accepts a risk.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from iso_assistant.constants import AuditAction, Permission
from iso_assistant.db.models import (
    AuditLog,
    Finding,
    LocalUser,
    PassageEvidence,
    ProjectMembership,
    Risk,
    RiskAcceptanceDecision,
    RiskEscalation,
    RiskNotification,
    RiskReassessmentTrigger,
    RiskResidualAssessment,
    RiskReview,
    RiskReviewRecord,
    RiskTreatment,
    RiskTreatmentAction,
    RiskTreatmentEffectivenessReview,
)
from iso_assistant.domain_config import UserContext, require_trusted_context
from iso_assistant.risk.contracts import (
    ActionPriority,
    EscalationStatus,
    ImplementationStatus,
    NotificationStatus,
    NotificationType,
    ResidualRiskAssessmentView,
    ResidualRiskConfidence,
    ReassessmentTriggerStatus,
    ReassessmentTriggerView,
    ReviewFrequency,
    ReviewTaskStatus,
    ReviewType,
    RiskAcceptanceDecisionStatus,
    RiskAcceptanceDecisionView,
    RiskAcceptanceError,
    RiskEscalationView,
    RiskHistoryEntry,
    RiskIntegrityError,
    RiskLevel,
    RiskLifecycleStatus,
    RiskNotFoundError,
    RiskNotificationView,
    RiskReviewRecordView,
    RiskReviewView,
    RiskSummary,
    RiskTransitionError,
    RiskTreatmentActionView,
    RiskTreatmentView,
    RiskView,
    TreatmentActionStatus,
    TreatmentEffectivenessResult,
    TreatmentEffectivenessReviewView,
    TreatmentOption,
    TreatmentProgressView,
)
from iso_assistant.risk.profiles import calculate_risk_level, get_profile
from iso_assistant.security.audit_logger import AuditLogger
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

_TRANSITIONS: dict[RiskLifecycleStatus, set[RiskLifecycleStatus]] = {
    RiskLifecycleStatus.DRAFT: {RiskLifecycleStatus.ASSESSED},
    RiskLifecycleStatus.ASSESSED: {
        RiskLifecycleStatus.TREATMENT_PLANNED,
        RiskLifecycleStatus.ACCEPTED,
    },
    RiskLifecycleStatus.TREATMENT_PLANNED: {
        RiskLifecycleStatus.IN_PROGRESS,
        RiskLifecycleStatus.ACCEPTED,
    },
    RiskLifecycleStatus.IN_PROGRESS: {
        RiskLifecycleStatus.PENDING_REVIEW,
        RiskLifecycleStatus.TREATMENT_PLANNED,
    },
    RiskLifecycleStatus.PENDING_REVIEW: {
        RiskLifecycleStatus.TREATED,
        RiskLifecycleStatus.IN_PROGRESS,
    },
    RiskLifecycleStatus.TREATED: {
        RiskLifecycleStatus.PENDING_ACCEPTANCE,
        RiskLifecycleStatus.ACCEPTED,
        RiskLifecycleStatus.CLOSED,
    },
    RiskLifecycleStatus.PENDING_ACCEPTANCE: {
        RiskLifecycleStatus.ACCEPTED,
        RiskLifecycleStatus.IN_PROGRESS,
    },
    RiskLifecycleStatus.ACCEPTED: {
        RiskLifecycleStatus.CLOSED,
        RiskLifecycleStatus.IN_PROGRESS,
    },
    RiskLifecycleStatus.CLOSED: set(),
}

_ACTION_TRANSITIONS: dict[TreatmentActionStatus, set[TreatmentActionStatus]] = {
    TreatmentActionStatus.PLANNED: {
        TreatmentActionStatus.IN_PROGRESS,
        TreatmentActionStatus.CANCELLED,
    },
    TreatmentActionStatus.IN_PROGRESS: {
        TreatmentActionStatus.BLOCKED,
        TreatmentActionStatus.COMPLETED,
        TreatmentActionStatus.CANCELLED,
    },
    TreatmentActionStatus.BLOCKED: {
        TreatmentActionStatus.IN_PROGRESS,
        TreatmentActionStatus.CANCELLED,
    },
    TreatmentActionStatus.COMPLETED: set(),
    TreatmentActionStatus.CANCELLED: set(),
}

_REVIEW_FREQUENCY_DAYS = {
    ReviewFrequency.MONTHLY: 30,
    ReviewFrequency.QUARTERLY: 91,
    ReviewFrequency.SEMI_ANNUALLY: 182,
    ReviewFrequency.ANNUALLY: 365,
}

_ACCEPT_DECISION = "ACCEPT"
_TREAT_DECISION = "TREATED"
_REWORK_DECISION = "REWORK"


def _now() -> datetime:
    return datetime.now(UTC)


def _loads(value: str | None) -> list[str]:
    if not value:
        return []
    try:
        data = json.loads(value)
    except (ValueError, TypeError):
        return []
    return [str(item) for item in data] if isinstance(data, list) else []


def _dumps(values: list[str]) -> str:
    return json.dumps(list(values))


def _sort_key(value: datetime) -> datetime:
    """Normalize SQLite naive timestamps for deterministic ordering."""

    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


class RiskAssessmentService:
    """Create, assess, treat, review and close project risks."""

    # ------------------------------------------------------------------
    # Reads
    # ------------------------------------------------------------------

    @staticmethod
    def get_risk(
        db: Session, user_context: UserContext, project_id: str, risk_id: str
    ) -> RiskView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        return RiskAssessmentService._to_view(
            RiskAssessmentService._get_scoped(db, project_id, risk_id)
        )

    @staticmethod
    def list_risks(
        db: Session,
        user_context: UserContext,
        project_id: str,
        *,
        status: str | None = None,
        level: str | None = None,
    ) -> list[RiskSummary]:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        query = db.query(Risk).filter(Risk.project_id == project_id)
        if status:
            query = query.filter(Risk.treatment_status == status)
        if level:
            query = query.filter(Risk.inherent_risk_level == level)
        summaries = []
        for risk in query.order_by(Risk.created_at.desc()).all():
            latest = (
                db.query(RiskReview)
                .filter(RiskReview.risk_id == risk.id)
                .order_by(RiskReview.reviewed_at.desc())
                .first()
            )
            actions = RiskAssessmentService._actions_for(db, risk.id)
            progress = RiskAssessmentService._progress_for_actions(actions)
            overdue = sum(1 for a in actions if RiskAssessmentService._is_overdue(a))
            review_overdue = bool(
                risk.next_review_at
                and _sort_key(risk.next_review_at) < _sort_key(_now())
            )
            latest_effectiveness = RiskAssessmentService._latest_effectiveness(
                db, risk.id
            )
            latest_residual = RiskAssessmentService._latest_residual_assessment(
                db, risk.id
            )
            latest_acceptance = RiskAssessmentService._latest_acceptance(db, risk.id)
            summaries.append(
                RiskSummary(
                    risk_id=risk.id,
                    title=risk.title,
                    risk_category=risk.risk_category,
                    inherent_risk_level=risk.inherent_risk_level,
                    current_risk_level=risk.current_risk_level,
                    residual_risk_level=risk.residual_risk_level,
                    residual_likelihood=risk.residual_likelihood,
                    residual_impact=risk.residual_impact,
                    residual_confidence=(
                        latest_residual.confidence
                        if latest_residual
                        else ResidualRiskConfidence.INSUFFICIENT_EVIDENCE.value
                    ),
                    treatment_effectiveness_result=(
                        latest_effectiveness.result
                        if latest_effectiveness
                        else TreatmentEffectivenessResult.NOT_REVIEWED.value
                    ),
                    acceptance_status=(
                        latest_acceptance.status
                        if latest_acceptance
                        else (
                            "ACCEPTED"
                            if risk.treatment_status
                            == RiskLifecycleStatus.ACCEPTED.value
                            else "NOT_SUBMITTED"
                        )
                    ),
                    acceptance_review_required=bool(
                        latest_acceptance and latest_acceptance.review_required
                    ),
                    treatment_status=risk.treatment_status,
                    treatment_progress=progress,
                    treatment_owner_id=risk.risk_owner_id,
                    next_review_at=risk.next_review_at,
                    review_required=risk.review_required,
                    review_overdue=review_overdue,
                    review_owner_id=risk.review_owner_id,
                    last_review_at=risk.last_review_at,
                    reassessment_required=bool(
                        db.query(RiskReassessmentTrigger)
                        .filter(
                            RiskReassessmentTrigger.risk_id == risk.id,
                            RiskReassessmentTrigger.status
                            == ReassessmentTriggerStatus.OPEN.value,
                        )
                        .count()
                    ),
                    overdue_actions=overdue,
                    risk_owner_id=risk.risk_owner_id,
                    source_finding_count=len(_loads(risk.source_finding_ids_json)),
                    latest_review_at=latest.reviewed_at if latest else None,
                )
            )
        return summaries

    @staticmethod
    def get_risk_history(
        db: Session, user_context: UserContext, project_id: str, risk_id: str
    ) -> list[RiskHistoryEntry]:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        RiskAssessmentService._get_scoped(db, project_id, risk_id)
        entries: list[RiskHistoryEntry] = []
        reviews = (
            db.query(RiskReview)
            .filter(RiskReview.risk_id == risk_id)
            .order_by(RiskReview.reviewed_at.asc())
            .all()
        )
        for review in reviews:
            entries.append(
                RiskHistoryEntry(
                    entry_type="REVIEW",
                    timestamp=review.reviewed_at,
                    actor_user_id=review.reviewer_id,
                    action=review.decision,
                    detail=f"{review.previous_state} -> {review.new_state}: {review.comment}",
                )
            )
        logs = (
            db.query(AuditLog)
            .filter(
                AuditLog.project_id == project_id,
                AuditLog.entity_type == "Risk",
                AuditLog.entity_id == risk_id,
            )
            .order_by(AuditLog.timestamp.asc())
            .all()
        )
        for log in logs:
            entries.append(
                RiskHistoryEntry(
                    entry_type="AUDIT",
                    timestamp=log.timestamp,
                    actor_user_id=log.performed_by,
                    action=log.action,
                    detail=log.comment or "",
                )
            )
        entries.sort(key=lambda e: _sort_key(e.timestamp))
        return entries

    # ------------------------------------------------------------------
    # Creation / linkage
    # ------------------------------------------------------------------

    @staticmethod
    def create_risk(
        db: Session,
        user_context: UserContext,
        project_id: str,
        *,
        title: str,
        description: str = "",
        risk_category: str = "",
        source_finding_ids: list[str] | None = None,
        affected_assets: list[str] | None = None,
        threat_description: str = "",
        vulnerability_description: str = "",
        potential_consequences: str = "",
        methodology_id: str = "DEMO_5X5",
        methodology_version: str = "1.0.0",
        risk_owner_id: str | None = None,
    ) -> RiskView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.CREATE_RISK)
        trusted.require_project_access(project_id)
        if not title.strip():
            raise RiskIntegrityError("Risk title must not be empty.")
        try:
            profile = get_profile(methodology_id, methodology_version)
        except KeyError:
            profile = None
        if profile is None:
            from iso_assistant.services.risk_governance_service import (
                RiskGovernanceService,
            )

            profile = RiskGovernanceService.methodology_profile(
                db, project_id, methodology_id, methodology_version
            )
        if profile is None:
            raise RiskIntegrityError(
                "Unknown risk assessment methodology version."
            )
        finding_ids = RiskAssessmentService._validate_findings(
            db, project_id, source_finding_ids or []
        )
        risk = Risk(
            project_id=project_id,
            title=title.strip(),
            description=description,
            risk_category=risk_category,
            source_finding_ids_json=_dumps(finding_ids),
            affected_assets_json=_dumps(affected_assets or []),
            threat_description=threat_description,
            vulnerability_description=vulnerability_description,
            potential_consequences=potential_consequences,
            assessment_methodology_id=profile.profile_id,
            assessment_methodology_version=profile.version,
            treatment_status=RiskLifecycleStatus.DRAFT.value,
            review_frequency=ReviewFrequency.QUARTERLY.value,
            risk_owner_id=risk_owner_id,
            created_by=trusted.user_id,
        )
        db.add(risk)
        db.flush()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.RISK_CREATED,
            "Risk",
            risk.id,
            trusted.user_id,
            new_state={"title": risk.title, "profile": f"{profile.profile_id} v{profile.version}"},
        )
        db.flush()
        return RiskAssessmentService._to_view(risk)

    @staticmethod
    def link_findings(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        finding_ids: list[str],
    ) -> RiskView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        risk = RiskAssessmentService._get_scoped(db, project_id, risk_id)
        valid = RiskAssessmentService._validate_findings(db, project_id, finding_ids)
        current = _loads(risk.source_finding_ids_json)
        merged = list(dict.fromkeys(current + valid))
        risk.source_finding_ids_json = _dumps(merged)
        risk.updated_at = _now()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.RISK_FINDING_LINKED,
            "Risk",
            risk.id,
            trusted.user_id,
            new_state={"finding_ids": valid},
        )
        db.flush()
        return RiskAssessmentService._to_view(risk)

    @staticmethod
    def unlink_finding(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        finding_id: str,
    ) -> RiskView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        risk = RiskAssessmentService._get_scoped(db, project_id, risk_id)
        current = _loads(risk.source_finding_ids_json)
        if finding_id not in current:
            raise RiskIntegrityError("Finding is not linked to this risk.")
        risk.source_finding_ids_json = _dumps([f for f in current if f != finding_id])
        risk.updated_at = _now()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.RISK_FINDING_UNLINKED,
            "Risk",
            risk.id,
            trusted.user_id,
            new_state={"finding_id": finding_id},
        )
        db.flush()
        return RiskAssessmentService._to_view(risk)

    # ------------------------------------------------------------------
    # Assessment / treatment
    # ------------------------------------------------------------------

    @staticmethod
    def _profile_for_risk(db: Session, risk: Risk):
        try:
            return get_profile(
                risk.assessment_methodology_id,
                risk.assessment_methodology_version,
            )
        except KeyError:
            from iso_assistant.services.risk_governance_service import (
                RiskGovernanceService,
            )

            profile = RiskGovernanceService.methodology_profile(
                db,
                risk.project_id,
                risk.assessment_methodology_id,
                risk.assessment_methodology_version,
            )
            if profile is None:
                raise RiskIntegrityError(
                    "Unknown risk assessment methodology version."
                )
            return profile

    @staticmethod
    def calculate_risk_level(
        methodology_id: str, methodology_version: str, likelihood: int, impact: int
    ) -> RiskLevel:
        profile = get_profile(methodology_id, methodology_version)
        return calculate_risk_level(profile, likelihood, impact)

    @staticmethod
    def assess_risk(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        *,
        likelihood: int,
        impact: int,
    ) -> RiskView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        risk = RiskAssessmentService._get_scoped(db, project_id, risk_id)
        RiskAssessmentService._transition(risk, RiskLifecycleStatus.ASSESSED)
        profile = RiskAssessmentService._profile_for_risk(db, risk)
        level = calculate_risk_level(profile, likelihood, impact)
        risk.likelihood = likelihood
        risk.impact = impact
        risk.inherent_risk_level = level.value
        risk.current_likelihood = likelihood
        risk.current_impact = impact
        risk.current_risk_level = level.value
        risk.treatment_status = RiskLifecycleStatus.ASSESSED.value
        risk.updated_at = _now()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.RISK_ASSESSED,
            "Risk",
            risk.id,
            trusted.user_id,
            new_state={
                "likelihood": likelihood,
                "impact": impact,
                "level": level.value,
                "profile": f"{profile.profile_id} v{profile.version}",
            },
        )
        db.flush()
        return RiskAssessmentService._to_view(risk)

    @staticmethod
    def create_treatment_plan(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        *,
        treatment_option: TreatmentOption,
        treatment_plan: str,
        responsible_user_id: str | None = None,
        due_date: datetime | None = None,
        expected_residual_likelihood: int | None = None,
        expected_residual_impact: int | None = None,
    ) -> RiskView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        risk = RiskAssessmentService._get_scoped(db, project_id, risk_id)
        if risk.treatment_status not in {
            RiskLifecycleStatus.ASSESSED.value,
            RiskLifecycleStatus.TREATMENT_PLANNED.value,
            RiskLifecycleStatus.IN_PROGRESS.value,
        }:
            raise RiskTransitionError("Treatment planning is not allowed from the current state.")
        profile = RiskAssessmentService._profile_for_risk(db, risk)
        residual_level = None
        if expected_residual_likelihood is not None and expected_residual_impact is not None:
            residual_level = calculate_risk_level(
                profile, expected_residual_likelihood, expected_residual_impact
            ).value
        treatment = RiskTreatment(
            risk_id=risk.id,
            treatment_option=treatment_option.value,
            treatment_plan=treatment_plan,
            responsible_user_id=responsible_user_id,
            due_date=due_date,
            implementation_status=ImplementationStatus.PLANNED.value,
            expected_residual_likelihood=expected_residual_likelihood,
            expected_residual_impact=expected_residual_impact,
            residual_risk_level=residual_level,
        )
        db.add(treatment)
        risk.treatment_status = RiskLifecycleStatus.TREATMENT_PLANNED.value
        risk.updated_at = _now()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.RISK_TREATMENT_PLANNED,
            "Risk",
            risk.id,
            trusted.user_id,
            new_state={"option": treatment_option.value, "residual_level": residual_level},
        )
        RiskAssessmentService._record_trigger(
            db,
            risk,
            event_type="TREATMENT_CHANGED",
            reason="Risk treatment plan changed.",
            source_type="RiskTreatment",
            source_id=treatment.id,
            created_by=trusted.user_id,
        )
        RiskAssessmentService._refresh_children(db, risk)
        return RiskAssessmentService._to_view(risk)

    @staticmethod
    def assign_treatment_owner(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        treatment_id: str,
        *,
        responsible_user_id: str,
        reason: str,
    ) -> RiskView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        risk = RiskAssessmentService._get_scoped(db, project_id, risk_id)
        treatment = RiskAssessmentService._get_treatment(db, risk, treatment_id)
        RiskAssessmentService._validate_project_user(
            db, project_id, responsible_user_id
        )
        previous = treatment.responsible_user_id
        treatment.responsible_user_id = responsible_user_id
        treatment.updated_at = _now()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.TREATMENT_ACTION_ASSIGNED,
            "RiskTreatment",
            treatment.id,
            trusted.user_id,
            new_state={
                "previous_responsible_user_id": previous,
                "responsible_user_id": responsible_user_id,
            },
            comment=reason,
        )
        RiskAssessmentService._record_trigger(
            db,
            risk,
            event_type="TREATMENT_OWNER_CHANGED",
            reason="Treatment owner changed.",
            source_type="RiskTreatment",
            source_id=treatment.id,
            created_by=trusted.user_id,
        )
        db.flush()
        return RiskAssessmentService._to_view(risk)

    @staticmethod
    def update_treatment_plan(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        treatment_id: str,
        *,
        treatment_plan: str,
        due_date: datetime | None,
        reason: str,
    ) -> RiskView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        risk = RiskAssessmentService._get_scoped(db, project_id, risk_id)
        treatment = RiskAssessmentService._get_treatment(db, risk, treatment_id)
        previous = {
            "treatment_plan": treatment.treatment_plan,
            "due_date": treatment.due_date.isoformat() if treatment.due_date else None,
        }
        treatment.treatment_plan = treatment_plan
        treatment.due_date = due_date
        treatment.updated_at = _now()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.RISK_UPDATED,
            "RiskTreatment",
            treatment.id,
            trusted.user_id,
            new_state={
                "previous": previous,
                "treatment_plan": treatment_plan,
                "due_date": due_date.isoformat() if due_date else None,
            },
            comment=reason,
        )
        RiskAssessmentService._record_trigger(
            db,
            risk,
            event_type="TREATMENT_PLAN_CHANGED",
            reason="Treatment plan or due date changed.",
            source_type="RiskTreatment",
            source_id=treatment.id,
            created_by=trusted.user_id,
        )
        db.flush()
        return RiskAssessmentService._to_view(risk)

    @staticmethod
    def update_treatment_progress(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        treatment_id: str,
        *,
        implementation_status: ImplementationStatus,
        blocked_reason: str | None = None,
        comment: str = "",
    ) -> RiskView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        risk = RiskAssessmentService._get_scoped(db, project_id, risk_id)
        treatment = RiskAssessmentService._get_treatment(db, risk, treatment_id)
        previous_status = treatment.implementation_status
        if (
            implementation_status == ImplementationStatus.BLOCKED
            and not (blocked_reason or "").strip()
        ):
            raise RiskTransitionError("A blocked treatment requires a reason.")
        treatment.implementation_status = implementation_status.value
        treatment.status_reason = comment or treatment.status_reason
        treatment.blocked_reason = (
            blocked_reason.strip()
            if implementation_status == ImplementationStatus.BLOCKED
            else ""
        )
        treatment.completed_at = (
            _now()
            if implementation_status == ImplementationStatus.COMPLETED
            else None
        )
        treatment.updated_at = _now()
        if implementation_status == ImplementationStatus.IN_PROGRESS:
            risk.treatment_status = RiskLifecycleStatus.IN_PROGRESS.value
        risk.updated_at = _now()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.RISK_UPDATED,
            "Risk",
            risk.id,
            trusted.user_id,
            new_state={
                "previous_status": previous_status,
                "treatment_id": treatment.id,
                "implementation_status": implementation_status.value,
                "blocked_reason": treatment.blocked_reason,
            },
            comment=comment,
        )
        RiskAssessmentService._record_trigger(
            db,
            risk,
            event_type="TREATMENT_STATUS_CHANGED",
            reason="Treatment implementation status changed.",
            source_type="RiskTreatment",
            source_id=treatment.id,
            created_by=trusted.user_id,
        )
        db.flush()
        return RiskAssessmentService._to_view(risk)

    @staticmethod
    def submit_for_review(
        db: Session, user_context: UserContext, project_id: str, risk_id: str
    ) -> RiskView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        risk = RiskAssessmentService._get_scoped(db, project_id, risk_id)
        if risk.treatment_status not in {RiskLifecycleStatus.IN_PROGRESS.value}:
            raise RiskTransitionError("Only an in-progress treatment can be submitted for review.")
        RiskAssessmentService._transition(risk, RiskLifecycleStatus.PENDING_REVIEW)
        risk.updated_at = _now()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.RISK_SUBMITTED_FOR_REVIEW,
            "Risk",
            risk.id,
            trusted.user_id,
        )
        db.flush()
        return RiskAssessmentService._to_view(risk)

    @staticmethod
    def review_treatment(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        *,
        decision: str,
        comment: str = "",
    ) -> RiskView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        risk = RiskAssessmentService._get_scoped(db, project_id, risk_id)
        if risk.treatment_status != RiskLifecycleStatus.PENDING_REVIEW.value:
            raise RiskTransitionError("Risk is not pending review.")
        previous = risk.treatment_status
        if decision == _TREAT_DECISION:
            new_status = RiskLifecycleStatus.TREATED
        elif decision == _REWORK_DECISION:
            new_status = RiskLifecycleStatus.IN_PROGRESS
        else:
            raise RiskTransitionError("Review decision must be TREATED or REWORK.")
        RiskAssessmentService._transition(risk, new_status)
        risk.updated_at = _now()
        db.add(
            RiskReview(
                risk_id=risk.id,
                reviewer_id=trusted.user_id,
                previous_state=previous,
                new_state=new_status.value,
                decision=decision,
                comment=comment,
            )
        )
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.RISK_TREATMENT_REVIEWED,
            "Risk",
            risk.id,
            trusted.user_id,
            new_state={"decision": decision, "status": new_status.value},
            comment=comment,
        )
        RiskAssessmentService._refresh_children(db, risk)
        return RiskAssessmentService._to_view(risk)

    @staticmethod
    def accept_risk(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        *,
        comment: str,
    ) -> RiskView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.ACCEPT_RISK)
        trusted.require_project_access(project_id)
        if not comment.strip():
            raise RiskAcceptanceError("Acceptance requires a justification comment.")
        risk = RiskAssessmentService._get_scoped(db, project_id, risk_id)
        if risk.treatment_status == RiskLifecycleStatus.CLOSED.value:
            raise RiskTransitionError("A closed risk cannot be accepted.")
        residual = next(
            (
                t
                for t in risk.treatments
                if t.residual_risk_level
            ),
            None,
        )
        if residual is None:
            raise RiskAcceptanceError(
                "Acceptance requires a saved residual risk level from a treatment plan."
            )
        previous = risk.treatment_status
        RiskAssessmentService._transition(risk, RiskLifecycleStatus.ACCEPTED)
        if risk.next_review_at is None:
            risk.next_review_at = RiskAssessmentService._next_review_at(
                risk.review_frequency, risk.review_interval_days, _now()
            )
        risk.review_required = True
        risk.review_reason = "Accepted risk requires periodic review."
        risk.updated_at = _now()
        db.add(
            RiskReview(
                risk_id=risk.id,
                reviewer_id=trusted.user_id,
                previous_state=previous,
                new_state=RiskLifecycleStatus.ACCEPTED.value,
                decision=_ACCEPT_DECISION,
                comment=comment,
            )
        )
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.RISK_ACCEPTED,
            "Risk",
            risk.id,
            trusted.user_id,
            new_state={"residual_level": residual.residual_risk_level},
            comment=comment,
        )
        RiskAssessmentService._refresh_children(db, risk)
        return RiskAssessmentService._to_view(risk)

    @staticmethod
    def close_risk(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        *,
        comment: str = "",
    ) -> RiskView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        risk = RiskAssessmentService._get_scoped(db, project_id, risk_id)
        if risk.treatment_status not in {
            RiskLifecycleStatus.TREATED.value,
            RiskLifecycleStatus.ACCEPTED.value,
        }:
            raise RiskTransitionError("Only a treated or accepted risk can be closed.")
        if not risk.risk_owner_id:
            raise RiskTransitionError("A risk owner must be assigned before closing.")
        if not risk.treatments:
            raise RiskTransitionError("A treatment plan is required before closing.")
        if risk.treatment_status == RiskLifecycleStatus.ACCEPTED.value and not any(
            r.decision == _ACCEPT_DECISION for r in risk.reviews
        ):
            raise RiskAcceptanceError("Accepted risk has no acceptance review on record.")
        previous = risk.treatment_status
        RiskAssessmentService._transition(risk, RiskLifecycleStatus.CLOSED)
        risk.updated_at = _now()
        db.add(
            RiskReview(
                risk_id=risk.id,
                reviewer_id=trusted.user_id,
                previous_state=previous,
                new_state=RiskLifecycleStatus.CLOSED.value,
                decision="CLOSED",
                comment=comment,
            )
        )
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.RISK_CLOSED,
            "Risk",
            risk.id,
            trusted.user_id,
            comment=comment,
        )
        RiskAssessmentService._refresh_children(db, risk)
        return RiskAssessmentService._to_view(risk)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _actions_for(db: Session, risk_id: str) -> list[RiskTreatmentAction]:
        return (
            db.query(RiskTreatmentAction)
            .filter(RiskTreatmentAction.risk_id == risk_id)
            .order_by(RiskTreatmentAction.created_at.asc())
            .all()
        )

    @staticmethod
    def _is_overdue(action: RiskTreatmentAction) -> bool:
        return bool(
            action.due_date
            and action.status
            not in {
                TreatmentActionStatus.COMPLETED.value,
                TreatmentActionStatus.CANCELLED.value,
            }
            and _sort_key(action.due_date) < _sort_key(_now())
        )

    @staticmethod
    def _progress_for_actions(actions: list[RiskTreatmentAction]) -> int:
        counted = [
            a
            for a in actions
            if a.status != TreatmentActionStatus.CANCELLED.value
        ]
        if not counted:
            return 0
        return round(sum(a.progress_percent for a in counted) / len(counted))

    @staticmethod
    def _action_view(action: RiskTreatmentAction) -> RiskTreatmentActionView:
        return RiskTreatmentActionView(
            action_id=action.id,
            project_id=action.project_id,
            risk_id=action.risk_id,
            name=action.name,
            description=action.description,
            action_type=action.action_type,
            expected_result=action.expected_result,
            responsible_user_id=action.responsible_user_id,
            planned_start_at=action.planned_start_at,
            due_date=action.due_date,
            completed_at=action.completed_at,
            priority=action.priority,
            status=action.status,
            progress_percent=action.progress_percent,
            comment=action.comment,
            blocked_reason=action.blocked_reason,
            created_by=action.created_by,
            created_at=action.created_at,
            updated_at=action.updated_at,
            overdue=RiskAssessmentService._is_overdue(action),
        )

    @staticmethod
    def _get_action(
        db: Session, project_id: str, risk_id: str, action_id: str
    ) -> RiskTreatmentAction:
        action = (
            db.query(RiskTreatmentAction)
            .filter(
                RiskTreatmentAction.id == action_id,
                RiskTreatmentAction.project_id == project_id,
                RiskTreatmentAction.risk_id == risk_id,
            )
            .one_or_none()
        )
        if action is None:
            raise RiskNotFoundError("Treatment action not found in this project.")
        return action

    @staticmethod
    def _next_review_at(frequency: str, interval_days: int | None, base: datetime) -> datetime:
        if frequency == ReviewFrequency.CUSTOM.value:
            if not interval_days or interval_days <= 0:
                raise RiskIntegrityError("CUSTOM review frequency requires a positive interval.")
            return base + timedelta(days=interval_days)
        days = _REVIEW_FREQUENCY_DAYS.get(ReviewFrequency(frequency))
        if days is None:
            raise RiskIntegrityError("Unsupported review frequency.")
        return base + timedelta(days=days)

    @staticmethod
    def _add_notification(
        db: Session,
        *,
        project_id: str,
        risk_id: str,
        recipient_id: str,
        notification_type: NotificationType,
        title: str,
        message: str,
        treatment_action_id: str | None = None,
        dedupe_key: str,
    ) -> RiskNotification:
        existing = (
            db.query(RiskNotification)
            .filter(
                RiskNotification.project_id == project_id,
                RiskNotification.dedupe_key == dedupe_key,
            )
            .one_or_none()
        )
        if existing is not None:
            return existing
        notification = RiskNotification(
            project_id=project_id,
            risk_id=risk_id,
            treatment_action_id=treatment_action_id,
            recipient_id=recipient_id,
            notification_type=notification_type.value,
            title=title,
            message=message,
            status=NotificationStatus.UNREAD.value,
            dedupe_key=dedupe_key,
        )
        db.add(notification)
        db.flush()
        return notification

    # ------------------------------------------------------------------
    # Treatment actions (TASK 6.3.2)
    # ------------------------------------------------------------------

    @staticmethod
    def create_treatment_action(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        *,
        name: str,
        action_type: TreatmentOption,
        description: str = "",
        expected_result: str = "",
        responsible_user_id: str | None = None,
        planned_start_at: datetime | None = None,
        due_date: datetime | None = None,
        priority: ActionPriority = ActionPriority.MEDIUM,
    ) -> RiskTreatmentActionView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        risk = RiskAssessmentService._get_scoped(db, project_id, risk_id)
        if not name.strip():
            raise RiskIntegrityError("Treatment action name must not be empty.")
        action = RiskTreatmentAction(
            project_id=project_id,
            risk_id=risk.id,
            name=name.strip(),
            description=description,
            action_type=action_type.value,
            expected_result=expected_result,
            responsible_user_id=responsible_user_id,
            planned_start_at=planned_start_at,
            due_date=due_date,
            priority=priority.value,
            status=TreatmentActionStatus.PLANNED.value,
            progress_percent=0,
            created_by=trusted.user_id,
        )
        db.add(action)
        db.flush()
        if risk.treatment_status in {
            RiskLifecycleStatus.ASSESSED.value,
            RiskLifecycleStatus.DRAFT.value,
        }:
            risk.treatment_status = RiskLifecycleStatus.TREATMENT_PLANNED.value
        risk.updated_at = _now()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.TREATMENT_ACTION_CREATED,
            "RiskTreatmentAction",
            action.id,
            trusted.user_id,
            new_state={"risk_id": risk.id, "name": action.name, "type": action.action_type},
        )
        db.flush()
        return RiskAssessmentService._action_view(action)

    @staticmethod
    def update_treatment_action(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        action_id: str,
        *,
        name: str | None = None,
        description: str | None = None,
        expected_result: str | None = None,
        due_date: datetime | None = None,
        priority: ActionPriority | None = None,
        progress_percent: int | None = None,
        comment: str | None = None,
    ) -> RiskTreatmentActionView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        RiskAssessmentService._get_scoped(db, project_id, risk_id)
        action = RiskAssessmentService._get_action(db, project_id, risk_id, action_id)
        previous = RiskAssessmentService._action_view(action)
        if name is not None:
            if not name.strip():
                raise RiskIntegrityError("Treatment action name must not be empty.")
            action.name = name.strip()
        if description is not None:
            action.description = description
        if expected_result is not None:
            action.expected_result = expected_result
        if due_date is not None:
            action.due_date = due_date
        if priority is not None:
            action.priority = priority.value
        if progress_percent is not None:
            if action.status == TreatmentActionStatus.COMPLETED.value:
                action.progress_percent = 100
            elif action.status == TreatmentActionStatus.CANCELLED.value:
                action.progress_percent = 0
            else:
                action.progress_percent = max(0, min(99, progress_percent))
        if comment is not None:
            action.comment = comment
        action.updated_at = _now()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.TREATMENT_ACTION_UPDATED,
            "RiskTreatmentAction",
            action.id,
            trusted.user_id,
            previous_state=previous.model_dump(mode="json"),
            new_state=RiskAssessmentService._action_view(action).model_dump(mode="json"),
        )
        db.flush()
        return RiskAssessmentService._action_view(action)

    @staticmethod
    def assign_treatment_action(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        action_id: str,
        *,
        responsible_user_id: str | None,
    ) -> RiskTreatmentActionView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        RiskAssessmentService._get_scoped(db, project_id, risk_id)
        action = RiskAssessmentService._get_action(db, project_id, risk_id, action_id)
        action.responsible_user_id = responsible_user_id
        action.updated_at = _now()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.TREATMENT_ACTION_ASSIGNED,
            "RiskTreatmentAction",
            action.id,
            trusted.user_id,
            new_state={"responsible_user_id": responsible_user_id},
        )
        db.flush()
        return RiskAssessmentService._action_view(action)

    @staticmethod
    def transition_treatment_action(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        action_id: str,
        *,
        new_status: TreatmentActionStatus,
        comment: str = "",
        blocked_reason: str = "",
    ) -> RiskTreatmentActionView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        risk = RiskAssessmentService._get_scoped(db, project_id, risk_id)
        action = RiskAssessmentService._get_action(db, project_id, risk_id, action_id)
        current = TreatmentActionStatus(action.status)
        if new_status == current:
            return RiskAssessmentService._action_view(action)
        if new_status not in _ACTION_TRANSITIONS.get(current, set()):
            raise RiskTransitionError(
                f"Cannot transition treatment action from {current.value} to {new_status.value}."
            )
        if new_status == TreatmentActionStatus.BLOCKED and not blocked_reason.strip():
            raise RiskIntegrityError("A blocked action requires a reason.")
        if new_status == TreatmentActionStatus.CANCELLED and not comment.strip():
            raise RiskIntegrityError("A cancelled action requires a comment.")
        action.status = new_status.value
        action.updated_at = _now()
        if new_status == TreatmentActionStatus.COMPLETED:
            action.completed_at = _now()
            action.progress_percent = 100
        elif new_status == TreatmentActionStatus.CANCELLED:
            action.progress_percent = 0
        elif new_status == TreatmentActionStatus.IN_PROGRESS:
            action.progress_percent = max(1, action.progress_percent)
        elif new_status == TreatmentActionStatus.PLANNED:
            action.progress_percent = 0
        if new_status == TreatmentActionStatus.BLOCKED:
            action.blocked_reason = blocked_reason
        if comment:
            action.comment = comment
        if new_status == TreatmentActionStatus.IN_PROGRESS:
            risk.treatment_status = RiskLifecycleStatus.IN_PROGRESS.value
            risk.updated_at = _now()
        action_audit = (
            AuditAction.TREATMENT_ACTION_COMPLETED
            if new_status == TreatmentActionStatus.COMPLETED
            else AuditAction.TREATMENT_ACTION_BLOCKED
            if new_status == TreatmentActionStatus.BLOCKED
            else AuditAction.TREATMENT_ACTION_STATUS_CHANGED
        )
        AuditLogger.log_action(
            db,
            project_id,
            action_audit,
            "RiskTreatmentAction",
            action.id,
            trusted.user_id,
            previous_state={"status": current.value},
            new_state={"status": new_status.value, "progress": action.progress_percent},
            comment=comment or blocked_reason or None,
        )
        db.flush()
        return RiskAssessmentService._action_view(action)

    @staticmethod
    def list_treatment_actions(
        db: Session, user_context: UserContext, project_id: str, risk_id: str
    ) -> list[RiskTreatmentActionView]:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        RiskAssessmentService._get_scoped(db, project_id, risk_id)
        return [
            RiskAssessmentService._action_view(a)
            for a in RiskAssessmentService._actions_for(db, risk_id)
        ]

    @staticmethod
    def get_treatment_action(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        action_id: str,
    ) -> RiskTreatmentActionView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        RiskAssessmentService._get_scoped(db, project_id, risk_id)
        return RiskAssessmentService._action_view(
            RiskAssessmentService._get_action(db, project_id, risk_id, action_id)
        )

    @staticmethod
    def get_treatment_progress(
        db: Session, user_context: UserContext, project_id: str, risk_id: str
    ) -> TreatmentProgressView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        RiskAssessmentService._get_scoped(db, project_id, risk_id)
        actions = RiskAssessmentService._actions_for(db, risk_id)
        due_dates = [
            a.due_date
            for a in actions
            if a.due_date
            and a.status
            not in {
                TreatmentActionStatus.COMPLETED.value,
                TreatmentActionStatus.CANCELLED.value,
            }
        ]
        return TreatmentProgressView(
            risk_id=risk_id,
            total_actions=len(actions),
            completed_actions=sum(
                1 for a in actions if a.status == TreatmentActionStatus.COMPLETED.value
            ),
            active_actions=sum(
                1 for a in actions if a.status == TreatmentActionStatus.IN_PROGRESS.value
            ),
            blocked_actions=sum(
                1 for a in actions if a.status == TreatmentActionStatus.BLOCKED.value
            ),
            overdue_actions=sum(
                1 for a in actions if RiskAssessmentService._is_overdue(a)
            ),
            progress_percent=RiskAssessmentService._progress_for_actions(actions),
            next_due_at=min(due_dates, key=_sort_key) if due_dates else None,
        )

    # ------------------------------------------------------------------
    # Reviews and residual risk (TASK 6.3.2)
    # ------------------------------------------------------------------

    @staticmethod
    def schedule_risk_review(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        *,
        frequency: ReviewFrequency,
        interval_days: int | None = None,
        next_review_at: datetime | None = None,
        review_owner_id: str | None = None,
        reason: str = "",
    ) -> RiskView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        risk = RiskAssessmentService._get_scoped(db, project_id, risk_id)
        base = _now()
        next_at = next_review_at or RiskAssessmentService._next_review_at(
            frequency.value, interval_days, base
        )
        risk.review_frequency = frequency.value
        risk.review_interval_days = interval_days
        risk.next_review_at = next_at
        risk.review_owner_id = review_owner_id
        risk.review_required = True
        risk.review_reason = reason
        risk.updated_at = _now()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.RISK_REVIEW_SCHEDULED,
            "Risk",
            risk.id,
            trusted.user_id,
            new_state={
                "frequency": frequency.value,
                "next_review_at": next_at.isoformat(),
                "owner": review_owner_id,
            },
            comment=reason or None,
        )
        db.flush()
        return RiskAssessmentService._to_view(risk)

    @staticmethod
    def perform_risk_review(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        *,
        review_type: ReviewType,
        comment: str = "",
        decision: str = "",
        reason: str = "",
        new_likelihood: int | None = None,
        new_impact: int | None = None,
        new_treatment_strategy: str | None = None,
        actions_result: str = "",
    ) -> RiskView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        risk = RiskAssessmentService._get_scoped(db, project_id, risk_id)
        profile = RiskAssessmentService._profile_for_risk(db, risk)
        new_level = risk.current_risk_level
        if new_likelihood is not None or new_impact is not None:
            likelihood = new_likelihood if new_likelihood is not None else risk.current_likelihood
            impact = new_impact if new_impact is not None else risk.current_impact
            if likelihood is None or impact is None:
                raise RiskIntegrityError("Both likelihood and impact are required for review.")
            new_level = calculate_risk_level(profile, likelihood, impact).value
        now = _now()
        record = RiskReviewRecord(
            project_id=project_id,
            risk_id=risk.id,
            reviewer_id=trusted.user_id,
            review_date=now,
            review_type=review_type.value,
            review_reason=reason,
            previous_likelihood=risk.current_likelihood,
            previous_impact=risk.current_impact,
            previous_risk_level=risk.current_risk_level,
            new_likelihood=new_likelihood,
            new_impact=new_impact,
            new_risk_level=new_level,
            previous_treatment_strategy=risk.treatment_status,
            new_treatment_strategy=new_treatment_strategy,
            actions_result=actions_result,
            comment=comment,
            decision=decision,
        )
        db.add(record)
        if new_likelihood is not None:
            risk.current_likelihood = new_likelihood
        if new_impact is not None:
            risk.current_impact = new_impact
        if new_level:
            risk.current_risk_level = new_level
        risk.last_review_at = now
        risk.review_required = False
        risk.review_reason = ""
        risk.next_review_at = RiskAssessmentService._next_review_at(
            risk.review_frequency, risk.review_interval_days, now
        )
        risk.updated_at = now
        if risk.treatment_status == RiskLifecycleStatus.ACCEPTED.value:
            if decision == "REOPEN":
                RiskAssessmentService._transition(
                    risk, RiskLifecycleStatus.IN_PROGRESS
                )
                audit_action = AuditAction.RISK_ACCEPTANCE_REVIEWED
            elif decision == "KEEP_ACCEPTED":
                audit_action = AuditAction.RISK_ACCEPTANCE_REVIEWED
            else:
                audit_action = AuditAction.RISK_REVIEW_PERFORMED
        else:
            audit_action = AuditAction.RISK_REVIEW_PERFORMED
        AuditLogger.log_action(
            db,
            project_id,
            audit_action,
            "Risk",
            risk.id,
            trusted.user_id,
            new_state={
                "review_type": review_type.value,
                "decision": decision,
                "level": new_level,
                "next_review_at": risk.next_review_at.isoformat(),
            },
            comment=comment or reason or None,
        )
        RiskAssessmentService._refresh_children(db, risk)
        return RiskAssessmentService._to_view(risk)

    @staticmethod
    def list_risk_reviews(
        db: Session, user_context: UserContext, project_id: str, risk_id: str
    ) -> list[RiskReviewRecordView]:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        RiskAssessmentService._get_scoped(db, project_id, risk_id)
        records = (
            db.query(RiskReviewRecord)
            .filter(RiskReviewRecord.risk_id == risk_id)
            .order_by(RiskReviewRecord.review_date.asc())
            .all()
        )
        return [
            RiskReviewRecordView(
                review_record_id=r.id,
                risk_id=r.risk_id,
                reviewer_id=r.reviewer_id,
                review_date=r.review_date,
                review_type=r.review_type,
                review_reason=r.review_reason,
                previous_likelihood=r.previous_likelihood,
                previous_impact=r.previous_impact,
                previous_risk_level=r.previous_risk_level,
                new_likelihood=r.new_likelihood,
                new_impact=r.new_impact,
                new_risk_level=r.new_risk_level,
                previous_treatment_strategy=r.previous_treatment_strategy,
                new_treatment_strategy=r.new_treatment_strategy,
                actions_result=r.actions_result,
                comment=r.comment,
                decision=r.decision,
            )
            for r in records
        ]

    @staticmethod
    def get_overdue_reviews(
        db: Session, user_context: UserContext, project_id: str
    ) -> list[RiskSummary]:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        now = _now()
        risks = (
            db.query(Risk)
            .filter(
                Risk.project_id == project_id,
                Risk.next_review_at.isnot(None),
                Risk.next_review_at < now,
            )
            .order_by(Risk.next_review_at.asc())
            .all()
        )
        summaries = RiskAssessmentService.list_risks(db, user_context, project_id)
        by_id = {s.risk_id: s for s in summaries}
        return [by_id[r.id] for r in risks if r.id in by_id]

    @staticmethod
    def reschedule_risk_review(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        *,
        next_review_at: datetime,
        reason: str = "",
    ) -> RiskView:
        return RiskAssessmentService.schedule_risk_review(
            db,
            user_context,
            project_id,
            risk_id,
            frequency=ReviewFrequency.CUSTOM,
            interval_days=None,
            next_review_at=next_review_at,
            review_owner_id=None,
            reason=reason,
        )

    @staticmethod
    def get_residual_risk_history(
        db: Session, user_context: UserContext, project_id: str, risk_id: str
    ) -> list[RiskReviewRecordView]:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        RiskAssessmentService._get_scoped(db, project_id, risk_id)
        records = (
            db.query(RiskReviewRecord)
            .filter(
                RiskReviewRecord.risk_id == risk_id,
                RiskReviewRecord.review_type == ReviewType.POST_TREATMENT.value,
            )
            .order_by(RiskReviewRecord.review_date.asc())
            .all()
        )
        return [
            RiskReviewRecordView(
                review_record_id=r.id,
                risk_id=r.risk_id,
                reviewer_id=r.reviewer_id,
                review_date=r.review_date,
                review_type=r.review_type,
                review_reason=r.review_reason,
                previous_likelihood=r.previous_likelihood,
                previous_impact=r.previous_impact,
                previous_risk_level=r.previous_risk_level,
                new_likelihood=r.new_likelihood,
                new_impact=r.new_impact,
                new_risk_level=r.new_risk_level,
                previous_treatment_strategy=r.previous_treatment_strategy,
                new_treatment_strategy=r.new_treatment_strategy,
                actions_result=r.actions_result,
                comment=r.comment,
                decision=r.decision,
            )
            for r in records
        ]

    @staticmethod
    def compare_initial_and_residual_risk(
        db: Session, user_context: UserContext, project_id: str, risk_id: str
    ) -> dict:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        risk = RiskAssessmentService._get_scoped(db, project_id, risk_id)
        return {
            "initial": {
                "likelihood": risk.likelihood,
                "impact": risk.impact,
                "level": risk.inherent_risk_level,
            },
            "current": {
                "likelihood": risk.current_likelihood,
                "impact": risk.current_impact,
                "level": risk.current_risk_level,
            },
            "residual": {
                "likelihood": risk.residual_likelihood,
                "impact": risk.residual_impact,
                "level": risk.residual_risk_level,
                "assessed_at": risk.residual_assessed_at,
                "justification": risk.residual_justification,
                "action_ids": _loads(risk.residual_action_ids_json),
            },
        }

    # ------------------------------------------------------------------
    # Treatment effectiveness, residual confidence and acceptance (7.5.1)
    # ------------------------------------------------------------------

    @staticmethod
    def _validate_evidence_ids(
        db: Session, project_id: str, evidence_ids: list[str]
    ) -> list[str]:
        unique = list(dict.fromkeys(evidence_ids))
        if not unique:
            return []
        found = {
            str(row[0])
            for row in db.query(PassageEvidence.id)
            .filter(
                PassageEvidence.project_id == project_id,
                PassageEvidence.id.in_(unique),
            )
            .all()
        }
        unknown = sorted(set(unique) - found)
        if unknown:
            raise RiskIntegrityError(
                "Unknown project evidence ids: " + ", ".join(unknown)
            )
        return unique

    @staticmethod
    def _latest_effectiveness(
        db: Session, risk_id: str, treatment_id: str | None = None
    ) -> RiskTreatmentEffectivenessReview | None:
        query = db.query(RiskTreatmentEffectivenessReview).filter(
            RiskTreatmentEffectivenessReview.risk_id == risk_id
        )
        if treatment_id:
            query = query.filter(
                RiskTreatmentEffectivenessReview.treatment_id == treatment_id
            )
        return query.order_by(
            RiskTreatmentEffectivenessReview.reviewed_at.desc()
        ).first()

    @staticmethod
    def _latest_residual_assessment(
        db: Session, risk_id: str
    ) -> RiskResidualAssessment | None:
        return (
            db.query(RiskResidualAssessment)
            .filter(RiskResidualAssessment.risk_id == risk_id)
            .order_by(RiskResidualAssessment.assessed_at.desc())
            .first()
        )

    @staticmethod
    def _latest_acceptance(
        db: Session, risk_id: str
    ) -> RiskAcceptanceDecision | None:
        return (
            db.query(RiskAcceptanceDecision)
            .filter(RiskAcceptanceDecision.risk_id == risk_id)
            .order_by(RiskAcceptanceDecision.submitted_at.desc())
            .first()
        )

    @staticmethod
    def _mark_acceptance_review_required(
        db: Session, risk: Risk, reason: str
    ) -> None:
        decision = RiskAssessmentService._latest_acceptance(db, risk.id)
        if decision and decision.status == RiskAcceptanceDecisionStatus.APPROVED.value:
            decision.review_required = True
            decision.review_reason = reason
        risk.review_required = True
        risk.review_reason = reason

    @staticmethod
    def record_treatment_effectiveness(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        treatment_id: str,
        *,
        result: TreatmentEffectivenessResult,
        rationale: str,
        evidence_ids: list[str] | None = None,
        next_review_at: datetime | None = None,
        follow_up_required: bool = False,
    ) -> RiskView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        risk = RiskAssessmentService._get_scoped(db, project_id, risk_id)
        treatment = RiskAssessmentService._get_treatment(db, risk, treatment_id)
        if treatment.implementation_status != ImplementationStatus.COMPLETED.value:
            raise RiskTransitionError(
                "Effectiveness review requires a completed treatment."
            )
        if not rationale.strip():
            raise RiskIntegrityError("Effectiveness review requires a rationale.")
        evidence = RiskAssessmentService._validate_evidence_ids(
            db, project_id, evidence_ids or []
        )
        if result == TreatmentEffectivenessResult.EFFECTIVE and not evidence:
            raise RiskIntegrityError(
                "An effective treatment review requires accepted evidence."
            )
        review = RiskTreatmentEffectivenessReview(
            project_id=project_id,
            risk_id=risk.id,
            treatment_id=treatment.id,
            result=result.value,
            rationale=rationale,
            evidence_ids_json=_dumps(evidence),
            reviewer_id=trusted.user_id,
            reviewed_at=_now(),
            next_review_at=next_review_at,
            follow_up_required=follow_up_required,
        )
        db.add(review)
        risk.updated_at = _now()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.RISK_TREATMENT_REVIEWED,
            "RiskTreatment",
            treatment.id,
            trusted.user_id,
            new_state={"result": result.value, "evidence_ids": evidence},
            comment=rationale,
        )
        RiskAssessmentService._mark_acceptance_review_required(
            db, risk, "Treatment effectiveness was reassessed."
        )
        RiskAssessmentService._record_trigger(
            db,
            risk,
            event_type="TREATMENT_INEFFECTIVE"
            if result == TreatmentEffectivenessResult.INEFFECTIVE
            else "TREATMENT_EFFECTIVENESS_CHANGED",
            reason="Treatment effectiveness review changed.",
            source_type="RiskTreatmentEffectivenessReview",
            source_id=review.id,
            created_by=trusted.user_id,
        )
        RiskAssessmentService._refresh_children(db, risk)
        return RiskAssessmentService._to_view(risk)

    @staticmethod
    def list_treatment_effectiveness(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        treatment_id: str | None = None,
    ) -> list[TreatmentEffectivenessReviewView]:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        RiskAssessmentService._get_scoped(db, project_id, risk_id)
        query = db.query(RiskTreatmentEffectivenessReview).filter(
            RiskTreatmentEffectivenessReview.risk_id == risk_id
        )
        if treatment_id:
            query = query.filter(
                RiskTreatmentEffectivenessReview.treatment_id == treatment_id
            )
        rows = query.order_by(
            RiskTreatmentEffectivenessReview.reviewed_at.desc()
        ).all()
        return [
            TreatmentEffectivenessReviewView(
                review_id=row.id,
                project_id=row.project_id,
                risk_id=row.risk_id,
                treatment_id=row.treatment_id,
                result=row.result,
                rationale=row.rationale,
                evidence_ids=_loads(row.evidence_ids_json),
                reviewer_id=row.reviewer_id,
                reviewed_at=row.reviewed_at,
                next_review_at=row.next_review_at,
                follow_up_required=row.follow_up_required,
            )
            for row in rows
        ]

    @staticmethod
    def assess_residual_risk(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        *,
        likelihood: int,
        impact: int,
        justification: str,
        action_ids: list[str] | None = None,
        treatment_ids: list[str] | None = None,
        effectiveness_review_ids: list[str] | None = None,
        evidence_ids: list[str] | None = None,
    ) -> RiskView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        risk = RiskAssessmentService._get_scoped(db, project_id, risk_id)
        if not justification.strip():
            raise RiskIntegrityError("Residual risk assessment requires a justification.")
        profile = RiskAssessmentService._profile_for_risk(db, risk)
        level = calculate_risk_level(profile, likelihood, impact)
        valid_actions = {
            a.id for a in RiskAssessmentService._actions_for(db, risk.id)
        }
        selected_actions = list(dict.fromkeys(action_ids or []))
        unknown = set(selected_actions) - valid_actions
        if unknown:
            raise RiskIntegrityError("Residual assessment references unknown actions.")
        valid_treatments = {t.id for t in risk.treatments}
        selected_treatments = list(dict.fromkeys(treatment_ids or []))
        unknown_treatments = set(selected_treatments) - valid_treatments
        if unknown_treatments:
            raise RiskIntegrityError(
                "Residual assessment references unknown treatments."
            )
        selected_reviews = list(dict.fromkeys(effectiveness_review_ids or []))
        valid_reviews = {
            row.id
            for row in db.query(RiskTreatmentEffectivenessReview)
            .filter(
                RiskTreatmentEffectivenessReview.risk_id == risk.id,
                RiskTreatmentEffectivenessReview.id.in_(selected_reviews),
            )
            .all()
        } if selected_reviews else set()
        if set(selected_reviews) - valid_reviews:
            raise RiskIntegrityError(
                "Residual assessment references unknown effectiveness reviews."
            )
        evidence = RiskAssessmentService._validate_evidence_ids(
            db, project_id, evidence_ids or []
        )
        results = [
            row.result
            for row in db.query(RiskTreatmentEffectivenessReview)
            .filter(
                RiskTreatmentEffectivenessReview.risk_id == risk.id,
                RiskTreatmentEffectivenessReview.id.in_(selected_reviews),
            )
            .all()
        ] if selected_reviews else []
        if results and all(
            item == TreatmentEffectivenessResult.EFFECTIVE.value for item in results
        ):
            confidence = ResidualRiskConfidence.SUPPORTED.value
        elif any(
            item
            in {
                TreatmentEffectivenessResult.PARTIALLY_EFFECTIVE.value,
                TreatmentEffectivenessResult.EFFECTIVE.value,
            }
            for item in results
        ):
            confidence = ResidualRiskConfidence.PARTIALLY_SUPPORTED.value
        else:
            confidence = ResidualRiskConfidence.INSUFFICIENT_EVIDENCE.value
        now = _now()
        risk.residual_likelihood = likelihood
        risk.residual_impact = impact
        risk.residual_risk_level = level.value
        risk.residual_assessed_at = now
        risk.residual_justification = justification
        risk.residual_action_ids_json = _dumps(selected_actions)
        risk.updated_at = now
        assessment = RiskResidualAssessment(
            project_id=project_id,
            risk_id=risk.id,
            inherent_likelihood=risk.likelihood,
            inherent_impact=risk.impact,
            inherent_risk_level=risk.inherent_risk_level,
            current_likelihood=risk.current_likelihood,
            current_impact=risk.current_impact,
            current_risk_level=risk.current_risk_level,
            residual_likelihood=likelihood,
            residual_impact=impact,
            residual_risk_level=level.value,
            methodology_id=profile.profile_id,
            methodology_version=profile.version,
            treatment_ids_json=_dumps(selected_treatments),
            effectiveness_review_ids_json=_dumps(selected_reviews),
            evidence_ids_json=_dumps(evidence),
            confidence=confidence,
            rationale=justification,
            assessed_by=trusted.user_id,
            assessed_at=now,
        )
        db.add(assessment)
        record = RiskReviewRecord(
            project_id=project_id,
            risk_id=risk.id,
            reviewer_id=trusted.user_id,
            review_date=now,
            review_type=ReviewType.POST_TREATMENT.value,
            review_reason="Residual risk reassessment",
            previous_likelihood=risk.current_likelihood,
            previous_impact=risk.current_impact,
            previous_risk_level=risk.current_risk_level,
            new_likelihood=likelihood,
            new_impact=impact,
            new_risk_level=level.value,
            actions_result=", ".join(selected_actions),
            comment=justification,
            decision="RESIDUAL_ASSESSED",
        )
        db.add(record)
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.RESIDUAL_RISK_ASSESSED,
            "Risk",
            risk.id,
            trusted.user_id,
            new_state={
                "likelihood": likelihood,
                "impact": impact,
                "level": level.value,
                "confidence": confidence,
                "actions": selected_actions,
                "treatments": selected_treatments,
                "effectiveness_reviews": selected_reviews,
            },
            comment=justification,
        )
        RiskAssessmentService._mark_acceptance_review_required(
            db, risk, "Residual risk was reassessed."
        )
        RiskAssessmentService._record_trigger(
            db,
            risk,
            event_type="RESIDUAL_RISK_CHANGED",
            reason="Residual risk was reassessed.",
            source_type="RiskResidualAssessment",
            source_id=assessment.id,
            created_by=trusted.user_id,
        )
        RiskAssessmentService._refresh_children(db, risk)
        return RiskAssessmentService._to_view(risk)

    @staticmethod
    def list_residual_assessments(
        db: Session, user_context: UserContext, project_id: str, risk_id: str
    ) -> list[ResidualRiskAssessmentView]:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        RiskAssessmentService._get_scoped(db, project_id, risk_id)
        rows = (
            db.query(RiskResidualAssessment)
            .filter(RiskResidualAssessment.risk_id == risk_id)
            .order_by(RiskResidualAssessment.assessed_at.asc())
            .all()
        )
        return [
            ResidualRiskAssessmentView(
                assessment_id=row.id,
                project_id=row.project_id,
                risk_id=row.risk_id,
                inherent_likelihood=row.inherent_likelihood,
                inherent_impact=row.inherent_impact,
                inherent_risk_level=row.inherent_risk_level,
                current_likelihood=row.current_likelihood,
                current_impact=row.current_impact,
                current_risk_level=row.current_risk_level,
                residual_likelihood=row.residual_likelihood,
                residual_impact=row.residual_impact,
                residual_risk_level=row.residual_risk_level,
                methodology_id=row.methodology_id,
                methodology_version=row.methodology_version,
                treatment_ids=_loads(row.treatment_ids_json),
                effectiveness_review_ids=_loads(row.effectiveness_review_ids_json),
                evidence_ids=_loads(row.evidence_ids_json),
                confidence=row.confidence,
                rationale=row.rationale,
                assessed_by=row.assessed_by,
                assessed_at=row.assessed_at,
            )
            for row in rows
        ]

    @staticmethod
    def submit_risk_acceptance(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        *,
        acceptance_criterion: str,
        rationale: str,
        residual_acceptable: bool,
        residual_assessment_id: str | None = None,
        evidence_ids: list[str] | None = None,
        treatment_ids: list[str] | None = None,
        valid_until: datetime | None = None,
        appetite_profile_id: str | None = None,
        acceptance_criterion_id: str | None = None,
        require_approved_criterion: bool = False,
    ) -> RiskView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        risk = RiskAssessmentService._get_scoped(db, project_id, risk_id)
        assessment = (
            db.query(RiskResidualAssessment)
            .filter(
                RiskResidualAssessment.id == residual_assessment_id,
                RiskResidualAssessment.risk_id == risk.id,
            )
            .one_or_none()
            if residual_assessment_id
            else RiskAssessmentService._latest_residual_assessment(db, risk.id)
        )
        if assessment is None:
            raise RiskAcceptanceError(
                "Acceptance requires a saved residual risk assessment."
            )
        if not acceptance_criterion.strip() or not rationale.strip():
            raise RiskAcceptanceError(
                "Acceptance requires a criterion and a rationale."
            )
        criterion_status = "NOT_AVAILABLE"
        criterion_result = "NOT_EVALUATED"
        criterion_rule = ""
        profile_id = appetite_profile_id
        profile_version = None
        criterion_id = acceptance_criterion_id
        criterion_version = None
        if acceptance_criterion_id:
            from iso_assistant.services.risk_governance_service import (
                RiskGovernanceService,
            )

            criterion = RiskGovernanceService.get_criterion(
                db, project_id, acceptance_criterion_id
            )
            if criterion.status != "APPROVED":
                raise RiskAcceptanceError(
                    "Acceptance requires an approved criterion."
                )
            profile = RiskGovernanceService.get_profile(
                db, project_id, criterion.appetite_profile_id
            )
            criterion_result, criterion_rule = (
                RiskGovernanceService.evaluate_criterion(
                    criterion,
                    residual_risk_level=assessment.residual_risk_level,
                    residual_confidence=assessment.confidence,
                    residual_acceptable=residual_acceptable,
                )
            )
            residual_acceptable = criterion_result == "PASS"
            criterion_status = criterion.status
            criterion_id = criterion.id
            criterion_version = criterion.version
            profile_id = profile.id
            profile_version = profile.version
        elif require_approved_criterion:
            raise RiskAcceptanceError(
                "Acceptance requires an approved criterion."
            )
        evidence = RiskAssessmentService._validate_evidence_ids(
            db, project_id, evidence_ids or []
        )
        selected_treatments = list(dict.fromkeys(treatment_ids or []))
        valid_treatments = {t.id for t in risk.treatments}
        if set(selected_treatments) - valid_treatments:
            raise RiskIntegrityError("Acceptance references unknown treatments.")
        previous = risk.treatment_status
        decision = RiskAcceptanceDecision(
            project_id=project_id,
            risk_id=risk.id,
            residual_assessment_id=assessment.id,
            status=RiskAcceptanceDecisionStatus.PENDING.value,
            acceptance_criterion=acceptance_criterion,
            residual_likelihood=assessment.residual_likelihood,
            residual_impact=assessment.residual_impact,
            residual_risk_level=assessment.residual_risk_level,
            residual_acceptable=residual_acceptable,
            methodology_id=assessment.methodology_id,
            methodology_version=assessment.methodology_version,
            appetite_profile_id=profile_id,
            appetite_profile_version=profile_version,
            acceptance_criterion_id=criterion_id,
            acceptance_criterion_version=criterion_version,
            criterion_status=criterion_status,
            criterion_result=criterion_result,
            criterion_rule=criterion_rule,
            rationale=rationale,
            evidence_ids_json=_dumps(evidence),
            treatment_ids_json=_dumps(selected_treatments),
            submitted_by=trusted.user_id,
            submitted_at=_now(),
            valid_until=valid_until,
        )
        db.add(decision)
        risk.treatment_status = RiskLifecycleStatus.PENDING_ACCEPTANCE.value
        risk.review_required = True
        risk.review_reason = "Risk acceptance decision is pending."
        risk.updated_at = _now()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.RISK_ACCEPTANCE_REVIEWED,
            "Risk",
            risk.id,
            trusted.user_id,
            new_state={
                "previous_treatment_status": previous,
                "decision_id": decision.id,
                "status": decision.status,
                "residual_level": assessment.residual_risk_level,
                "criterion_id": criterion_id,
                "criterion_version": criterion_version,
                "criterion_result": criterion_result,
                "methodology_id": assessment.methodology_id,
                "methodology_version": assessment.methodology_version,
            },
            comment=rationale,
        )
        RiskAssessmentService._record_trigger(
            db,
            risk,
            event_type="ACCEPTANCE_SUBMITTED",
            reason="Risk acceptance decision is pending.",
            source_type="RiskAcceptanceDecision",
            source_id=decision.id,
            created_by=trusted.user_id,
        )
        RiskAssessmentService._refresh_children(db, risk)
        return RiskAssessmentService._to_view(risk)

    @staticmethod
    def decide_risk_acceptance(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        decision_id: str,
        *,
        decision: RiskAcceptanceDecisionStatus,
        comment: str,
    ) -> RiskView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(
            Permission.ACCEPT_RISK
            if decision == RiskAcceptanceDecisionStatus.APPROVED
            else Permission.UPDATE_RISK
        )
        trusted.require_project_access(project_id)
        risk = RiskAssessmentService._get_scoped(db, project_id, risk_id)
        row = (
            db.query(RiskAcceptanceDecision)
            .filter(
                RiskAcceptanceDecision.id == decision_id,
                RiskAcceptanceDecision.risk_id == risk.id,
            )
            .one_or_none()
        )
        if row is None:
            raise RiskAcceptanceError("Acceptance decision not found for this risk.")
        if row.status != RiskAcceptanceDecisionStatus.PENDING.value:
            raise RiskTransitionError("Acceptance decision is not pending.")
        if row.submitted_by == trusted.user_id:
            raise RiskAcceptanceError(
                "The submitter cannot decide their own acceptance request."
            )
        if decision not in {
            RiskAcceptanceDecisionStatus.APPROVED,
            RiskAcceptanceDecisionStatus.REJECTED,
            RiskAcceptanceDecisionStatus.RETURNED,
        }:
            raise RiskTransitionError("Invalid acceptance decision.")
        previous = risk.treatment_status
        row.status = decision.value
        row.decided_by = trusted.user_id
        row.decided_at = _now()
        if decision == RiskAcceptanceDecisionStatus.APPROVED:
            RiskAssessmentService._transition(risk, RiskLifecycleStatus.ACCEPTED)
            risk.review_required = True
            risk.review_reason = "Accepted risk requires periodic review."
        else:
            RiskAssessmentService._transition(risk, RiskLifecycleStatus.IN_PROGRESS)
            risk.review_required = True
            risk.review_reason = (
                "Risk acceptance was returned for additional treatment."
                if decision == RiskAcceptanceDecisionStatus.RETURNED
                else "Risk acceptance was rejected."
            )
        risk.updated_at = _now()
        db.add(
            RiskReview(
                risk_id=risk.id,
                reviewer_id=trusted.user_id,
                previous_state=previous,
                new_state=risk.treatment_status,
                decision=decision.value,
                comment=comment,
            )
        )
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.RISK_ACCEPTANCE_REVIEWED,
            "Risk",
            risk.id,
            trusted.user_id,
            new_state={
                "previous_treatment_status": previous,
                "decision_id": row.id,
                "status": decision.value,
                "treatment_status": risk.treatment_status,
            },
            comment=comment,
        )
        RiskAssessmentService._record_trigger(
            db,
            risk,
            event_type="ACCEPTANCE_REVIEW_REQUIRED"
            if decision == RiskAcceptanceDecisionStatus.APPROVED
            else "ACCEPTANCE_CHANGED",
            reason="Risk acceptance decision changed.",
            source_type="RiskAcceptanceDecision",
            source_id=row.id,
            created_by=trusted.user_id,
        )
        RiskAssessmentService._refresh_children(db, risk)
        return RiskAssessmentService._to_view(risk)

    @staticmethod
    def list_acceptance_decisions(
        db: Session, user_context: UserContext, project_id: str, risk_id: str
    ) -> list[RiskAcceptanceDecisionView]:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        RiskAssessmentService._get_scoped(db, project_id, risk_id)
        rows = (
            db.query(RiskAcceptanceDecision)
            .filter(RiskAcceptanceDecision.risk_id == risk_id)
            .order_by(RiskAcceptanceDecision.submitted_at.asc())
            .all()
        )
        return [
            RiskAcceptanceDecisionView(
                decision_id=row.id,
                project_id=row.project_id,
                risk_id=row.risk_id,
                residual_assessment_id=row.residual_assessment_id,
                status=row.status,
                acceptance_criterion=row.acceptance_criterion,
                residual_likelihood=row.residual_likelihood,
                residual_impact=row.residual_impact,
                residual_risk_level=row.residual_risk_level,
                residual_acceptable=row.residual_acceptable,
                methodology_id=row.methodology_id,
                methodology_version=row.methodology_version,
                appetite_profile_id=row.appetite_profile_id,
                appetite_profile_version=row.appetite_profile_version,
                acceptance_criterion_id=row.acceptance_criterion_id,
                acceptance_criterion_version=row.acceptance_criterion_version,
                criterion_status=row.criterion_status,
                criterion_result=row.criterion_result,
                criterion_rule=row.criterion_rule,
                rationale=row.rationale,
                evidence_ids=_loads(row.evidence_ids_json),
                treatment_ids=_loads(row.treatment_ids_json),
                submitted_by=row.submitted_by,
                submitted_at=row.submitted_at,
                decided_by=row.decided_by,
                decided_at=row.decided_at,
                valid_until=row.valid_until,
                review_required=row.review_required,
                review_reason=row.review_reason,
            )
            for row in rows
        ]

    @staticmethod
    def monitor_risks(
        db: Session, user_context: UserContext, project_id: str
    ) -> dict:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        summaries = RiskAssessmentService.list_risks(
            db, user_context, project_id
        )
        groups: dict[str, list[dict]] = {
            "overdue_actions": [],
            "blocked_treatments": [],
            "missing_owner": [],
            "ineffective_treatments": [],
            "insufficient_evidence": [],
            "residual_above_acceptable": [],
            "pending_acceptance": [],
            "acceptance_review_required": [],
            "overdue_effectiveness": [],
        }
        now = _now()
        for summary in summaries:
            item = summary.model_dump(mode="json")
            if summary.overdue_actions:
                groups["overdue_actions"].append(item)
            if not summary.treatment_owner_id:
                groups["missing_owner"].append(item)
            if summary.treatment_effectiveness_result == (
                TreatmentEffectivenessResult.INEFFECTIVE.value
            ):
                groups["ineffective_treatments"].append(item)
            if summary.residual_confidence == (
                ResidualRiskConfidence.INSUFFICIENT_EVIDENCE.value
            ):
                groups["insufficient_evidence"].append(item)
            if summary.acceptance_status == (
                RiskAcceptanceDecisionStatus.PENDING.value
            ):
                groups["pending_acceptance"].append(item)
            if summary.acceptance_review_required:
                groups["acceptance_review_required"].append(item)
            if summary.review_overdue:
                groups["overdue_effectiveness"].append(item)
            decision = RiskAssessmentService._latest_acceptance(db, summary.risk_id)
            if (
                decision
                and decision.status
                in {
                    RiskAcceptanceDecisionStatus.APPROVED.value,
                    RiskAcceptanceDecisionStatus.PENDING.value,
                }
                and decision.residual_acceptable is False
            ):
                groups["residual_above_acceptable"].append(item)
            for treatment in (
                db.query(RiskTreatment)
                .filter(RiskTreatment.risk_id == summary.risk_id)
                .all()
            ):
                if treatment.implementation_status == ImplementationStatus.BLOCKED.value:
                    groups["blocked_treatments"].append(
                        {**item, "treatment_id": treatment.id}
                    )
                review = RiskAssessmentService._latest_effectiveness(
                    db, summary.risk_id, treatment.id
                )
                if (
                    review
                    and review.next_review_at
                    and _sort_key(review.next_review_at) < _sort_key(now)
                ):
                    groups["overdue_effectiveness"].append(
                        {**item, "treatment_id": treatment.id}
                    )
        return groups

    # ------------------------------------------------------------------
    # Continuous review and reassessment workflow (TASK 7.5.2)
    # ------------------------------------------------------------------

    @staticmethod
    def _record_trigger(
        db: Session,
        risk: Risk,
        *,
        event_type: str,
        reason: str,
        source_type: str = "",
        source_id: str = "",
        required_action: str = "REASSESS",
        created_by: str = "system",
        old_version: str = "",
        new_version: str = "",
    ) -> RiskReassessmentTrigger | None:
        dedupe_key = f"{event_type}:{source_type}:{source_id}"
        existing = (
            db.query(RiskReassessmentTrigger)
            .filter(
                RiskReassessmentTrigger.project_id == risk.project_id,
                RiskReassessmentTrigger.dedupe_key == dedupe_key,
            )
            .one_or_none()
        )
        if existing is not None:
            return None
        trigger = RiskReassessmentTrigger(
            project_id=risk.project_id,
            risk_id=risk.id,
            event_type=event_type,
            source_type=source_type,
            source_id=source_id,
            reason=reason,
            required_action=required_action,
            old_version=old_version,
            new_version=new_version,
            status=ReassessmentTriggerStatus.OPEN.value,
            dedupe_key=dedupe_key,
            created_by=created_by,
            created_at=_now(),
        )
        db.add(trigger)
        risk.review_required = True
        risk.review_reason = reason
        risk.updated_at = _now()
        return trigger

    @staticmethod
    def _trigger_view(row: RiskReassessmentTrigger) -> ReassessmentTriggerView:
        return ReassessmentTriggerView(
            trigger_id=row.id,
            project_id=row.project_id,
            risk_id=row.risk_id,
            event_type=row.event_type,
            source_type=row.source_type,
            source_id=row.source_id,
            reason=row.reason,
            required_action=row.required_action,
            old_version=row.old_version,
            new_version=row.new_version,
            status=row.status,
            created_by=row.created_by,
            created_at=row.created_at,
            resolved_at=row.resolved_at,
            resolved_by=row.resolved_by,
            resolution=row.resolution,
        )

    @staticmethod
    def list_reassessment_triggers(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str | None = None,
        status: str | None = None,
    ) -> list[ReassessmentTriggerView]:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        query = db.query(RiskReassessmentTrigger).filter(
            RiskReassessmentTrigger.project_id == project_id
        )
        if risk_id:
            query = query.filter(RiskReassessmentTrigger.risk_id == risk_id)
        if status:
            query = query.filter(RiskReassessmentTrigger.status == status)
        rows = query.order_by(RiskReassessmentTrigger.created_at.asc()).all()
        return [RiskAssessmentService._trigger_view(row) for row in rows]

    @staticmethod
    def acknowledge_trigger(
        db: Session,
        user_context: UserContext,
        project_id: str,
        trigger_id: str,
        *,
        comment: str = "",
    ) -> ReassessmentTriggerView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        row = (
            db.query(RiskReassessmentTrigger)
            .filter(
                RiskReassessmentTrigger.id == trigger_id,
                RiskReassessmentTrigger.project_id == project_id,
            )
            .one_or_none()
        )
        if row is None:
            raise RiskIntegrityError("Reassessment trigger not found.")
        if row.status != ReassessmentTriggerStatus.OPEN.value:
            raise RiskTransitionError("Only open triggers can be acknowledged.")
        row.status = ReassessmentTriggerStatus.ACKNOWLEDGED.value
        row.resolved_by = trusted.user_id
        row.resolution = comment
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.RISK_UPDATED,
            "RiskReassessmentTrigger",
            row.id,
            trusted.user_id,
            new_state={"status": row.status},
            comment=comment,
        )
        db.flush()
        return RiskAssessmentService._trigger_view(row)

    @staticmethod
    def resolve_trigger(
        db: Session,
        user_context: UserContext,
        project_id: str,
        trigger_id: str,
        *,
        resolution: str,
        dismiss: bool = False,
    ) -> ReassessmentTriggerView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        row = (
            db.query(RiskReassessmentTrigger)
            .filter(
                RiskReassessmentTrigger.id == trigger_id,
                RiskReassessmentTrigger.project_id == project_id,
            )
            .one_or_none()
        )
        if row is None:
            raise RiskIntegrityError("Reassessment trigger not found.")
        if row.status not in {
            ReassessmentTriggerStatus.OPEN.value,
            ReassessmentTriggerStatus.ACKNOWLEDGED.value,
        }:
            raise RiskTransitionError("Only open or acknowledged triggers can be resolved.")
        if not resolution.strip():
            raise RiskIntegrityError("Trigger resolution requires a reason.")
        row.status = (
            ReassessmentTriggerStatus.DISMISSED.value
            if dismiss
            else ReassessmentTriggerStatus.RESOLVED.value
        )
        row.resolved_at = _now()
        row.resolved_by = trusted.user_id
        row.resolution = resolution
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.RISK_UPDATED,
            "RiskReassessmentTrigger",
            row.id,
            trusted.user_id,
            new_state={"status": row.status, "resolution": resolution},
        )
        db.flush()
        return RiskAssessmentService._trigger_view(row)

    @staticmethod
    def schedule_review(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        *,
        review_type: ReviewType,
        owner_id: str,
        due_at: datetime,
        reason: str,
    ) -> RiskView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        risk = RiskAssessmentService._get_scoped(db, project_id, risk_id)
        RiskAssessmentService._validate_project_user(db, project_id, owner_id)
        previous = risk.treatment_status
        task = RiskReview(
            risk_id=risk.id,
            reviewer_id=trusted.user_id,
            previous_state=previous,
            new_state=previous,
            decision="SCHEDULED",
            comment=reason,
            review_type=review_type.value,
            status=ReviewTaskStatus.PLANNED.value,
            owner_id=owner_id,
            due_at=due_at,
            reason=reason,
            reviewed_at=_now(),
        )
        db.add(task)
        risk.review_owner_id = owner_id
        risk.next_review_at = due_at
        risk.review_required = True
        risk.review_reason = reason
        risk.updated_at = _now()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.RISK_REVIEW_SCHEDULED,
            "Risk",
            risk.id,
            trusted.user_id,
            new_state={
                "review_type": review_type.value,
                "owner_id": owner_id,
                "due_at": due_at.isoformat(),
            },
            comment=reason,
        )
        RiskAssessmentService._refresh_children(db, risk)
        return RiskAssessmentService._to_view(risk)

    @staticmethod
    def start_review(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        review_id: str,
    ) -> RiskView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        risk = RiskAssessmentService._get_scoped(db, project_id, risk_id)
        task = RiskAssessmentService._get_review_task(db, risk, review_id)
        if task.status != ReviewTaskStatus.PLANNED.value:
            raise RiskTransitionError("Only a planned review can be started.")
        task.status = ReviewTaskStatus.IN_PROGRESS.value
        task.started_at = _now()
        task.reviewer_id = trusted.user_id
        risk.updated_at = _now()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.RISK_UPDATED,
            "RiskReview",
            task.id,
            trusted.user_id,
            new_state={"status": task.status},
        )
        db.flush()
        return RiskAssessmentService._to_view(risk)

    @staticmethod
    def complete_review(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        review_id: str,
        *,
        decision: str,
        comment: str,
        next_review_at: datetime | None = None,
    ) -> RiskView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        risk = RiskAssessmentService._get_scoped(db, project_id, risk_id)
        task = RiskAssessmentService._get_review_task(db, risk, review_id)
        if task.status not in {
            ReviewTaskStatus.PLANNED.value,
            ReviewTaskStatus.IN_PROGRESS.value,
            ReviewTaskStatus.RETURNED.value,
        }:
            raise RiskTransitionError("Review task is not open.")
        now = _now()
        task.status = ReviewTaskStatus.COMPLETED.value
        task.completed_at = now
        task.reviewed_at = now
        task.decision = decision
        task.comment = comment
        task.new_state = risk.treatment_status
        risk.last_review_at = now
        risk.review_required = False
        risk.review_reason = ""
        if next_review_at:
            risk.next_review_at = next_review_at
        risk.updated_at = now
        db.add(
            RiskReviewRecord(
                project_id=project_id,
                risk_id=risk.id,
                reviewer_id=trusted.user_id,
                review_date=now,
                review_type=task.review_type,
                review_reason=task.reason or comment,
                comment=comment,
                decision=decision,
            )
        )
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.RISK_REVIEW_SCHEDULED,
            "RiskReview",
            task.id,
            trusted.user_id,
            new_state={"status": task.status, "decision": decision},
            comment=comment,
        )
        RiskAssessmentService._refresh_children(db, risk)
        return RiskAssessmentService._to_view(risk)

    @staticmethod
    def return_review(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        review_id: str,
        *,
        reason: str,
    ) -> RiskView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        risk = RiskAssessmentService._get_scoped(db, project_id, risk_id)
        task = RiskAssessmentService._get_review_task(db, risk, review_id)
        if task.status == ReviewTaskStatus.COMPLETED.value:
            raise RiskTransitionError("Completed review cannot be returned.")
        if not reason.strip():
            raise RiskIntegrityError("Returning a review requires a reason.")
        task.status = ReviewTaskStatus.RETURNED.value
        task.reason = reason
        task.comment = reason
        risk.review_required = True
        risk.review_reason = reason
        risk.updated_at = _now()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.RISK_UPDATED,
            "RiskReview",
            task.id,
            trusted.user_id,
            new_state={"status": task.status, "reason": reason},
        )
        db.flush()
        return RiskAssessmentService._to_view(risk)

    @staticmethod
    def reschedule_review(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        review_id: str,
        *,
        due_at: datetime,
        reason: str,
    ) -> RiskView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        risk = RiskAssessmentService._get_scoped(db, project_id, risk_id)
        task = RiskAssessmentService._get_review_task(db, risk, review_id)
        if task.status == ReviewTaskStatus.COMPLETED.value:
            raise RiskTransitionError("Completed review cannot be rescheduled.")
        if not reason.strip():
            raise RiskIntegrityError("Rescheduling requires a reason.")
        previous = task.due_at
        task.due_at = due_at
        task.reason = reason
        risk.next_review_at = due_at
        risk.updated_at = _now()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.RISK_UPDATED,
            "RiskReview",
            task.id,
            trusted.user_id,
            new_state={
                "previous_due_at": previous.isoformat() if previous else None,
                "due_at": due_at.isoformat(),
                "reason": reason,
            },
        )
        db.flush()
        return RiskAssessmentService._to_view(risk)

    @staticmethod
    def _get_review_task(db: Session, risk: Risk, review_id: str) -> RiskReview:
        task = (
            db.query(RiskReview)
            .filter(RiskReview.id == review_id, RiskReview.risk_id == risk.id)
            .one_or_none()
        )
        if task is None:
            raise RiskIntegrityError("Review task not found for this risk.")
        return task

    @staticmethod
    def list_review_tasks(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str | None = None,
    ) -> list[RiskReviewView]:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        query = db.query(RiskReview).join(
            Risk, Risk.id == RiskReview.risk_id
        ).filter(Risk.project_id == project_id)
        if risk_id:
            query = query.filter(RiskReview.risk_id == risk_id)
        rows = query.order_by(RiskReview.reviewed_at.desc()).all()
        return [
            RiskReviewView(
                review_id=row.id,
                risk_id=row.risk_id,
                reviewer_id=row.reviewer_id,
                previous_state=row.previous_state,
                new_state=row.new_state,
                decision=row.decision,
                comment=row.comment,
                reviewed_at=row.reviewed_at,
                review_type=row.review_type,
                status=row.status,
                owner_id=row.owner_id,
                due_at=row.due_at,
                started_at=row.started_at,
                completed_at=row.completed_at,
                reason=row.reason,
                source_event_type=row.source_event_type,
                source_event_id=row.source_event_id,
            )
            for row in rows
        ]

    @staticmethod
    def review_queue(
        db: Session, user_context: UserContext, project_id: str
    ) -> dict:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        summaries = RiskAssessmentService.list_risks(
            db, user_context, project_id
        )
        groups = RiskAssessmentService.monitor_risks(
            db, user_context, project_id
        )
        triggers = RiskAssessmentService.list_reassessment_triggers(
            db, user_context, project_id, status=ReassessmentTriggerStatus.OPEN.value
        )
        tasks = RiskAssessmentService.list_review_tasks(
            db, user_context, project_id
        )
        queue = {
            "overdue_review": [],
            "reassessment_required": [],
            "acceptance_review_required": groups["acceptance_review_required"],
            "ineffective_treatment": groups["ineffective_treatments"],
            "residual_above_acceptance": groups["residual_above_acceptable"],
            "missing_evidence": groups["insufficient_evidence"],
            "stale_evidence": groups["insufficient_evidence"],
            "overdue_treatment": groups["overdue_actions"],
            "ownerless_risk": groups["missing_owner"],
            "pending_approval": groups["pending_acceptance"],
            "open_triggers": [
                trigger.model_dump(mode="json") for trigger in triggers
            ],
            "open_reviews": [
                task.model_dump(mode="json")
                for task in tasks
                if task.status
                in {
                    ReviewTaskStatus.PLANNED.value,
                    ReviewTaskStatus.IN_PROGRESS.value,
                    ReviewTaskStatus.RETURNED.value,
                }
            ],
        }
        for summary in summaries:
            item = summary.model_dump(mode="json")
            if summary.review_overdue:
                queue["overdue_review"].append(item)
            if summary.reassessment_required:
                queue["reassessment_required"].append(item)
        return queue

    @staticmethod
    def escalation_queue(
        db: Session, user_context: UserContext, project_id: str
    ) -> list[dict]:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        queue = RiskAssessmentService.review_queue(
            db, user_context, project_id
        )
        escalations: list[dict] = []
        for summary in RiskAssessmentService.list_risks(
            db, user_context, project_id
        ):
            recipients = []
            if summary.review_owner_id:
                recipients.append(summary.review_owner_id)
            if summary.treatment_owner_id:
                recipients.append(summary.treatment_owner_id)
            if (
                summary.acceptance_status
                == RiskAcceptanceDecisionStatus.PENDING.value
            ):
                recipients.append("authorized_approver")
            recipients.append("project_administrator")
            if (
                summary.review_overdue
                or summary.reassessment_required
                or summary.overdue_actions
                or summary.acceptance_review_required
            ):
                escalations.append(
                    {
                        "risk_id": summary.risk_id,
                        "title": summary.title,
                        "recipients": sorted(set(recipients)),
                        "reason": summary.review_reason
                        or "Risk requires attention.",
                        "queue_size": sum(
                            len(items) for items in queue.values()
                        ),
                    }
                )
        return escalations

    # ------------------------------------------------------------------
    # Notifications and escalations (TASK 6.3.2)
    # ------------------------------------------------------------------

    @staticmethod
    def generate_due_notifications(
        db: Session, user_context: UserContext, project_id: str
    ) -> list[RiskNotificationView]:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        now = _now()
        today = now.date().isoformat()
        risks = db.query(Risk).filter(Risk.project_id == project_id).all()
        for risk in risks:
            recipient = risk.review_owner_id or risk.risk_owner_id or risk.created_by
            for action in RiskAssessmentService._actions_for(db, risk.id):
                if RiskAssessmentService._is_overdue(action):
                    ntype = NotificationType.ACTION_OVERDUE
                    title = "Treatment action overdue"
                elif action.due_date and _sort_key(action.due_date) <= now + timedelta(days=7):
                    ntype = NotificationType.ACTION_DUE_SOON
                    title = "Treatment action due soon"
                elif action.status == TreatmentActionStatus.BLOCKED.value:
                    ntype = NotificationType.ACTION_BLOCKED
                    title = "Treatment action blocked"
                else:
                    continue
                RiskAssessmentService._add_notification(
                    db,
                    project_id=project_id,
                    risk_id=risk.id,
                    recipient_id=action.responsible_user_id or recipient,
                    notification_type=ntype,
                    title=title,
                    message=f"Action '{action.name}' is {action.status.lower()}.",
                    treatment_action_id=action.id,
                    dedupe_key=f"{ntype.value}:{action.id}:{today}",
                )
            if risk.next_review_at and _sort_key(risk.next_review_at) <= now:
                ntype = NotificationType.REVIEW_OVERDUE
                title = "Risk review overdue"
            elif risk.next_review_at and _sort_key(risk.next_review_at) <= now + timedelta(days=7):
                ntype = NotificationType.REVIEW_DUE
                title = "Risk review due"
            elif (
                risk.treatment_status == RiskLifecycleStatus.ACCEPTED.value
                and risk.next_review_at
                and _sort_key(risk.next_review_at) <= now + timedelta(days=7)
            ):
                ntype = NotificationType.ACCEPTANCE_REVIEW_DUE
                title = "Accepted risk review due"
            else:
                continue
            RiskAssessmentService._add_notification(
                db,
                project_id=project_id,
                risk_id=risk.id,
                recipient_id=recipient,
                notification_type=ntype,
                title=title,
                message=f"Risk '{risk.title}' requires review.",
                dedupe_key=f"{ntype.value}:{risk.id}:{today}",
            )
        db.flush()
        return RiskAssessmentService.list_notifications(db, user_context, project_id)

    @staticmethod
    def list_notifications(
        db: Session,
        user_context: UserContext,
        project_id: str,
        *,
        unread_only: bool = False,
    ) -> list[RiskNotificationView]:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        query = db.query(RiskNotification).filter(
            RiskNotification.project_id == project_id
        )
        if unread_only:
            query = query.filter(RiskNotification.status == NotificationStatus.UNREAD.value)
        rows = query.order_by(RiskNotification.created_at.asc()).all()
        return [
            RiskNotificationView(
                notification_id=n.id,
                project_id=n.project_id,
                risk_id=n.risk_id,
                treatment_action_id=n.treatment_action_id,
                recipient_id=n.recipient_id,
                notification_type=n.notification_type,
                title=n.title,
                message=n.message,
                status=n.status,
                created_at=n.created_at,
                read_at=n.read_at,
            )
            for n in rows
        ]

    @staticmethod
    def mark_notification_read(
        db: Session,
        user_context: UserContext,
        project_id: str,
        notification_id: str,
    ) -> RiskNotificationView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        notification = (
            db.query(RiskNotification)
            .filter(
                RiskNotification.id == notification_id,
                RiskNotification.project_id == project_id,
            )
            .one_or_none()
        )
        if notification is None:
            raise RiskNotFoundError("Notification not found in this project.")
        notification.status = NotificationStatus.READ.value
        notification.read_at = _now()
        db.flush()
        return RiskNotificationView(
            notification_id=notification.id,
            project_id=notification.project_id,
            risk_id=notification.risk_id,
            treatment_action_id=notification.treatment_action_id,
            recipient_id=notification.recipient_id,
            notification_type=notification.notification_type,
            title=notification.title,
            message=notification.message,
            status=notification.status,
            created_at=notification.created_at,
            read_at=notification.read_at,
        )

    @staticmethod
    def list_overdue_treatments(
        db: Session, user_context: UserContext, project_id: str
    ) -> list[RiskTreatmentActionView]:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        actions = (
            db.query(RiskTreatmentAction)
            .filter(RiskTreatmentAction.project_id == project_id)
            .order_by(RiskTreatmentAction.due_date.asc())
            .all()
        )
        return [
            RiskAssessmentService._action_view(a)
            for a in actions
            if RiskAssessmentService._is_overdue(a)
        ]

    @staticmethod
    def create_escalation(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        *,
        reason: str,
        recipient_id: str,
        comment: str = "",
        treatment_action_id: str | None = None,
        review_record_id: str | None = None,
    ) -> RiskEscalationView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        risk = RiskAssessmentService._get_scoped(db, project_id, risk_id)
        if treatment_action_id:
            RiskAssessmentService._get_action(
                db, project_id, risk.id, treatment_action_id
            )
        escalation = RiskEscalation(
            project_id=project_id,
            risk_id=risk.id,
            treatment_action_id=treatment_action_id,
            review_record_id=review_record_id,
            reason=reason,
            recipient_id=recipient_id,
            comment=comment,
            status=EscalationStatus.OPEN.value,
            created_by=trusted.user_id,
        )
        db.add(escalation)
        db.flush()
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.RISK_ESCALATED,
            "RiskEscalation",
            escalation.id,
            trusted.user_id,
            new_state={"risk_id": risk.id, "recipient": recipient_id},
            comment=reason,
        )
        db.flush()
        return RiskEscalationView(
            escalation_id=escalation.id,
            project_id=escalation.project_id,
            risk_id=escalation.risk_id,
            treatment_action_id=escalation.treatment_action_id,
            review_record_id=escalation.review_record_id,
            reason=escalation.reason,
            recipient_id=escalation.recipient_id,
            comment=escalation.comment,
            status=escalation.status,
            created_by=escalation.created_by,
            created_at=escalation.created_at,
            resolved_at=escalation.resolved_at,
            resolved_by=escalation.resolved_by,
        )

    @staticmethod
    def list_escalations(
        db: Session, user_context: UserContext, project_id: str, risk_id: str
    ) -> list[RiskEscalationView]:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        RiskAssessmentService._get_scoped(db, project_id, risk_id)
        rows = (
            db.query(RiskEscalation)
            .filter(
                RiskEscalation.project_id == project_id,
                RiskEscalation.risk_id == risk_id,
            )
            .order_by(RiskEscalation.created_at.asc())
            .all()
        )
        return [
            RiskEscalationView(
                escalation_id=e.id,
                project_id=e.project_id,
                risk_id=e.risk_id,
                treatment_action_id=e.treatment_action_id,
                review_record_id=e.review_record_id,
                reason=e.reason,
                recipient_id=e.recipient_id,
                comment=e.comment,
                status=e.status,
                created_by=e.created_by,
                created_at=e.created_at,
                resolved_at=e.resolved_at,
                resolved_by=e.resolved_by,
            )
            for e in rows
        ]

    @staticmethod
    def resolve_escalation(
        db: Session,
        user_context: UserContext,
        project_id: str,
        risk_id: str,
        escalation_id: str,
        *,
        comment: str = "",
    ) -> RiskEscalationView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.UPDATE_RISK)
        trusted.require_project_access(project_id)
        RiskAssessmentService._get_scoped(db, project_id, risk_id)
        escalation = (
            db.query(RiskEscalation)
            .filter(
                RiskEscalation.id == escalation_id,
                RiskEscalation.project_id == project_id,
                RiskEscalation.risk_id == risk_id,
            )
            .one_or_none()
        )
        if escalation is None:
            raise RiskNotFoundError("Escalation not found in this project.")
        escalation.status = EscalationStatus.RESOLVED.value
        escalation.resolved_at = _now()
        escalation.resolved_by = trusted.user_id
        if comment:
            escalation.comment = comment
        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.RISK_ESCALATION_RESOLVED,
            "RiskEscalation",
            escalation.id,
            trusted.user_id,
            comment=comment or None,
        )
        db.flush()
        return RiskEscalationView(
            escalation_id=escalation.id,
            project_id=escalation.project_id,
            risk_id=escalation.risk_id,
            treatment_action_id=escalation.treatment_action_id,
            review_record_id=escalation.review_record_id,
            reason=escalation.reason,
            recipient_id=escalation.recipient_id,
            comment=escalation.comment,
            status=escalation.status,
            created_by=escalation.created_by,
            created_at=escalation.created_at,
            resolved_at=escalation.resolved_at,
            resolved_by=escalation.resolved_by,
        )

    @staticmethod
    def _validate_findings(db: Session, project_id: str, finding_ids: list[str]) -> list[str]:
        unique = list(dict.fromkeys(finding_ids))
        if not unique:
            return []
        found = {
            f[0]
            for f in db.query(Finding.id)
            .filter(Finding.project_id == project_id, Finding.id.in_(unique))
            .all()
        }
        missing = set(unique) - found
        if missing:
            raise RiskIntegrityError(
                "One or more findings do not belong to this project: "
                + ", ".join(sorted(missing))
            )
        return unique

    @staticmethod
    def _transition(risk: Risk, new_status: RiskLifecycleStatus) -> None:
        current = RiskLifecycleStatus(risk.treatment_status)
        if new_status == current:
            return
        if new_status not in _TRANSITIONS.get(current, set()):
            raise RiskTransitionError(
                f"Cannot transition risk from {current.value} to {new_status.value}."
            )
        risk.treatment_status = new_status.value

    @staticmethod
    def _get_scoped(db: Session, project_id: str, risk_id: str) -> Risk:
        risk = (
            db.query(Risk)
            .filter(Risk.id == risk_id, Risk.project_id == project_id)
            .one_or_none()
        )
        if risk is None:
            raise RiskNotFoundError(f"Risk '{risk_id}' was not found in project '{project_id}'.")
        return risk

    @staticmethod
    def _refresh_children(db: Session, risk: Risk) -> None:
        """Expire cached child collections so views include rows added this call."""

        db.flush()
        db.expire(
            risk,
            [
                "treatments",
                "reviews",
                "treatment_actions",
                "review_records",
                "treatment_effectiveness_reviews",
                "residual_assessments",
                "acceptance_decisions",
                "reassessment_triggers",
            ],
        )

    @staticmethod
    def _validate_project_user(db: Session, project_id: str, user_id: str) -> None:
        user = (
            db.query(LocalUser)
            .filter(LocalUser.id == user_id, LocalUser.is_active.is_(True))
            .one_or_none()
        )
        membership = (
            db.query(ProjectMembership)
            .filter(
                ProjectMembership.project_id == project_id,
                ProjectMembership.user_id == user_id,
                ProjectMembership.status == "ACTIVE",
            )
            .one_or_none()
        )
        if user is None or membership is None:
            raise RiskIntegrityError("Responsible user is not an active project member.")

    @staticmethod
    def _get_treatment(db: Session, risk: Risk, treatment_id: str) -> RiskTreatment:
        treatment = (
            db.query(RiskTreatment)
            .filter(RiskTreatment.id == treatment_id, RiskTreatment.risk_id == risk.id)
            .one_or_none()
        )
        if treatment is None:
            raise RiskNotFoundError("Treatment not found for this risk.")
        return treatment

    @staticmethod
    def _to_view(risk: Risk) -> RiskView:
        effectiveness_reviews = sorted(
            risk.treatment_effectiveness_reviews,
            key=lambda x: _sort_key(x.reviewed_at),
        )
        residual_assessments = sorted(
            risk.residual_assessments, key=lambda x: _sort_key(x.assessed_at)
        )
        acceptance_decisions = sorted(
            risk.acceptance_decisions, key=lambda x: _sort_key(x.submitted_at)
        )
        latest_residual = residual_assessments[-1] if residual_assessments else None
        latest_acceptance = acceptance_decisions[-1] if acceptance_decisions else None
        acceptance_status = (
            latest_acceptance.status
            if latest_acceptance
            else (
                "ACCEPTED"
                if risk.treatment_status == RiskLifecycleStatus.ACCEPTED.value
                else "NOT_SUBMITTED"
            )
        )
        return RiskView(
            risk_id=risk.id,
            project_id=risk.project_id,
            title=risk.title,
            description=risk.description,
            risk_category=risk.risk_category,
            source_finding_ids=_loads(risk.source_finding_ids_json),
            affected_assets=_loads(risk.affected_assets_json),
            threat_description=risk.threat_description,
            vulnerability_description=risk.vulnerability_description,
            potential_consequences=risk.potential_consequences,
            assessment_methodology_id=risk.assessment_methodology_id,
            assessment_methodology_version=risk.assessment_methodology_version,
            appetite_profile_id=risk.appetite_profile_id,
            appetite_profile_version=risk.appetite_profile_version,
            likelihood=risk.likelihood,
            impact=risk.impact,
            inherent_risk_level=risk.inherent_risk_level,
            current_likelihood=risk.current_likelihood,
            current_impact=risk.current_impact,
            current_risk_level=risk.current_risk_level,
            residual_likelihood=risk.residual_likelihood,
            residual_impact=risk.residual_impact,
            residual_risk_level=risk.residual_risk_level,
            residual_assessed_at=risk.residual_assessed_at,
            residual_justification=risk.residual_justification,
            residual_action_ids=_loads(risk.residual_action_ids_json),
            residual_confidence=(
                latest_residual.confidence
                if latest_residual
                else ResidualRiskConfidence.INSUFFICIENT_EVIDENCE.value
            ),
            acceptance_status=acceptance_status,
            review_frequency=risk.review_frequency,
            review_interval_days=risk.review_interval_days,
            next_review_at=risk.next_review_at,
            last_review_at=risk.last_review_at,
            review_owner_id=risk.review_owner_id,
            review_required=risk.review_required,
            review_reason=risk.review_reason,
            treatment_status=risk.treatment_status,
            risk_owner_id=risk.risk_owner_id,
            created_by=risk.created_by,
            created_at=risk.created_at,
            updated_at=risk.updated_at,
            treatments=[
                RiskTreatmentView(
                    treatment_id=t.id,
                    risk_id=t.risk_id,
                    treatment_option=t.treatment_option,
                    treatment_plan=t.treatment_plan,
                    responsible_user_id=t.responsible_user_id,
                    due_date=t.due_date,
                    implementation_status=t.implementation_status,
                    expected_residual_likelihood=t.expected_residual_likelihood,
                    expected_residual_impact=t.expected_residual_impact,
                    residual_risk_level=t.residual_risk_level,
                    blocked_reason=t.blocked_reason or "",
                    status_reason=t.status_reason or "",
                    completed_at=t.completed_at,
                    latest_effectiveness_result=(
                        next(
                            (
                                review.result
                                for review in reversed(effectiveness_reviews)
                                if review.treatment_id == t.id
                            ),
                            TreatmentEffectivenessResult.NOT_REVIEWED.value,
                        )
                    ),
                    effectiveness_review_count=sum(
                        1 for review in effectiveness_reviews if review.treatment_id == t.id
                    ),
                    created_at=t.created_at,
                    updated_at=t.updated_at,
                )
                for t in sorted(risk.treatments, key=lambda x: _sort_key(x.created_at))
            ],
            treatment_actions=[
                RiskAssessmentService._action_view(a)
                for a in sorted(
                    risk.treatment_actions, key=lambda x: _sort_key(x.created_at)
                )
            ],
            reviews=[
                RiskReviewView(
                    review_id=r.id,
                    risk_id=r.risk_id,
                    reviewer_id=r.reviewer_id,
                    previous_state=r.previous_state,
                    new_state=r.new_state,
                    decision=r.decision,
                    comment=r.comment,
                    reviewed_at=r.reviewed_at,
                    review_type=r.review_type,
                    status=r.status,
                    owner_id=r.owner_id,
                    due_at=r.due_at,
                    started_at=r.started_at,
                    completed_at=r.completed_at,
                    reason=r.reason,
                    source_event_type=r.source_event_type,
                    source_event_id=r.source_event_id,
                )
                for r in sorted(risk.reviews, key=lambda x: _sort_key(x.reviewed_at))
            ],
            review_records=[
                RiskReviewRecordView(
                    review_record_id=r.id,
                    risk_id=r.risk_id,
                    reviewer_id=r.reviewer_id,
                    review_date=r.review_date,
                    review_type=r.review_type,
                    review_reason=r.review_reason,
                    previous_likelihood=r.previous_likelihood,
                    previous_impact=r.previous_impact,
                    previous_risk_level=r.previous_risk_level,
                    new_likelihood=r.new_likelihood,
                    new_impact=r.new_impact,
                    new_risk_level=r.new_risk_level,
                    previous_treatment_strategy=r.previous_treatment_strategy,
                    new_treatment_strategy=r.new_treatment_strategy,
                    actions_result=r.actions_result,
                    comment=r.comment,
                    decision=r.decision,
                )
                for r in sorted(
                    risk.review_records, key=lambda x: _sort_key(x.review_date)
                )
            ],
            treatment_effectiveness_reviews=[
                TreatmentEffectivenessReviewView(
                    review_id=row.id,
                    project_id=row.project_id,
                    risk_id=row.risk_id,
                    treatment_id=row.treatment_id,
                    result=row.result,
                    rationale=row.rationale,
                    evidence_ids=_loads(row.evidence_ids_json),
                    reviewer_id=row.reviewer_id,
                    reviewed_at=row.reviewed_at,
                    next_review_at=row.next_review_at,
                    follow_up_required=row.follow_up_required,
                )
                for row in effectiveness_reviews
            ],
            residual_assessments=[
                ResidualRiskAssessmentView(
                    assessment_id=row.id,
                    project_id=row.project_id,
                    risk_id=row.risk_id,
                    inherent_likelihood=row.inherent_likelihood,
                    inherent_impact=row.inherent_impact,
                    inherent_risk_level=row.inherent_risk_level,
                    current_likelihood=row.current_likelihood,
                    current_impact=row.current_impact,
                    current_risk_level=row.current_risk_level,
                    residual_likelihood=row.residual_likelihood,
                    residual_impact=row.residual_impact,
                    residual_risk_level=row.residual_risk_level,
                    methodology_id=row.methodology_id,
                    methodology_version=row.methodology_version,
                    treatment_ids=_loads(row.treatment_ids_json),
                    effectiveness_review_ids=_loads(row.effectiveness_review_ids_json),
                    evidence_ids=_loads(row.evidence_ids_json),
                    confidence=row.confidence,
                    rationale=row.rationale,
                    assessed_by=row.assessed_by,
                    assessed_at=row.assessed_at,
                )
                for row in residual_assessments
            ],
            acceptance_decisions=[
                RiskAcceptanceDecisionView(
                    decision_id=row.id,
                    project_id=row.project_id,
                    risk_id=row.risk_id,
                    residual_assessment_id=row.residual_assessment_id,
                    status=row.status,
                    acceptance_criterion=row.acceptance_criterion,
                    residual_likelihood=row.residual_likelihood,
                    residual_impact=row.residual_impact,
                    residual_risk_level=row.residual_risk_level,
                    residual_acceptable=row.residual_acceptable,
                    methodology_id=row.methodology_id,
                    methodology_version=row.methodology_version,
                    appetite_profile_id=row.appetite_profile_id,
                    appetite_profile_version=row.appetite_profile_version,
                    acceptance_criterion_id=row.acceptance_criterion_id,
                    acceptance_criterion_version=row.acceptance_criterion_version,
                    criterion_status=row.criterion_status,
                    criterion_result=row.criterion_result,
                    criterion_rule=row.criterion_rule,
                    rationale=row.rationale,
                    evidence_ids=_loads(row.evidence_ids_json),
                    treatment_ids=_loads(row.treatment_ids_json),
                    submitted_by=row.submitted_by,
                    submitted_at=row.submitted_at,
                    decided_by=row.decided_by,
                    decided_at=row.decided_at,
                    valid_until=row.valid_until,
                    review_required=row.review_required,
                    review_reason=row.review_reason,
                )
                for row in acceptance_decisions
            ],
            reassessment_triggers=[
                RiskAssessmentService._trigger_view(row)
                for row in sorted(
                    risk.reassessment_triggers,
                    key=lambda item: _sort_key(item.created_at),
                )
            ],
        )


__all__ = ["RiskAssessmentService"]