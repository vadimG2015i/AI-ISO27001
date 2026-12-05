"""Control implementation, ownership and effectiveness monitoring service."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from iso_assistant.constants import AuditAction, MembershipStatus, Permission
from iso_assistant.db.models import (
    ControlEffectivenessReview,
    ControlImplementation,
    DocumentPassage,
    ISOControl,
    LocalUser,
    PassageEvidence,
    PassageEvidenceControlLink,
    ProjectMembership,
    Risk,
    RiskAcceptanceDecision,
    RiskResidualAssessment,
    RiskTreatment,
    RiskTreatmentEffectivenessReview,
    SoAVersionItem,
)
from iso_assistant.domain_config import (
    DomainValidationError,
    UserContext,
    require_trusted_context,
)
from iso_assistant.security.audit_logger import AuditLogger
from iso_assistant.soa.models import EffectivenessResult, ImplementationStatus
from iso_assistant.soa.service import StatementOfApplicabilityService

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    ImplementationStatus.NOT_STARTED.value: {
        ImplementationStatus.PLANNED.value,
        ImplementationStatus.BLOCKED.value,
    },
    ImplementationStatus.PLANNED.value: {
        ImplementationStatus.IN_PROGRESS.value,
        ImplementationStatus.BLOCKED.value,
    },
    ImplementationStatus.IN_PROGRESS.value: {
        ImplementationStatus.IMPLEMENTED.value,
        ImplementationStatus.PARTIALLY_IMPLEMENTED.value,
        ImplementationStatus.BLOCKED.value,
        ImplementationStatus.REQUIRES_REVIEW.value,
    },
    ImplementationStatus.PARTIALLY_IMPLEMENTED.value: {
        ImplementationStatus.IN_PROGRESS.value,
        ImplementationStatus.IMPLEMENTED.value,
        ImplementationStatus.BLOCKED.value,
        ImplementationStatus.REQUIRES_REVIEW.value,
    },
    ImplementationStatus.IMPLEMENTED.value: {
        ImplementationStatus.REQUIRES_REVIEW.value,
        ImplementationStatus.PARTIALLY_IMPLEMENTED.value,
    },
    ImplementationStatus.BLOCKED.value: {
        ImplementationStatus.PLANNED.value,
        ImplementationStatus.IN_PROGRESS.value,
        ImplementationStatus.REQUIRES_REVIEW.value,
    },
    ImplementationStatus.REQUIRES_REVIEW.value: {
        ImplementationStatus.IN_PROGRESS.value,
        ImplementationStatus.IMPLEMENTED.value,
        ImplementationStatus.PARTIALLY_IMPLEMENTED.value,
        ImplementationStatus.BLOCKED.value,
    },
}


class ImplementationView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    implementation_id: str
    project_id: str
    control_id: str
    control_title: str | None
    control_theme: str | None
    control_category: str | None
    soa_version_id: str | None
    owner_user_id: str | None
    assignment_rationale: str
    assigned_at: datetime | None
    start_date: datetime | None
    target_date: datetime | None
    last_reviewed_at: datetime | None
    next_review_at: datetime | None
    implementation_status: str
    implementation_rationale: str
    evidence_ids: list[str]
    stale_evidence_ids: list[str]
    missing_evidence_ids: list[str]
    blocked_reason: str | None
    updated_by: str
    updated_at: datetime
    overdue: bool
    latest_effectiveness_result: str
    follow_up_required: bool
    linked_risk_ids: list[str]
    linked_treatment_ids: list[str]


class EffectivenessReviewView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    review_id: str
    project_id: str
    control_id: str
    implementation_id: str
    review_period_start: datetime
    review_period_end: datetime
    reviewed_at: datetime
    reviewer_id: str
    evidence_ids: list[str]
    result: str
    rationale: str
    deficiencies: str
    follow_up_required: bool
    next_review_at: datetime | None


class ControlImplementationService:
    """Manage operational control implementation and effectiveness reviews."""

    @staticmethod
    def _trusted(
        db: Session,
        user_context: UserContext | None,
        permission: Permission,
        project_id: str | None = None,
    ) -> UserContext:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(permission)
        if project_id is not None:
            trusted.require_project_access(project_id)
        return trusted

    @staticmethod
    def _refs(value: str | None) -> list[str]:
        if not value:
            return []
        try:
            data = json.loads(value)
        except (TypeError, ValueError):
            return []
        return [str(item) for item in data] if isinstance(data, list) else []

    @staticmethod
    def _trigger_linked_risks(
        db: Session,
        row: ControlImplementation,
        event_type: str,
        reason: str,
        source_id: str,
        created_by: str,
    ) -> None:
        from iso_assistant.services.risk_assessment_service import (
            RiskAssessmentService,
        )

        soa_item = (
            db.query(SoAVersionItem)
            .filter(
                SoAVersionItem.project_id == row.project_id,
                SoAVersionItem.control_id == row.control_id,
                SoAVersionItem.soa_version_id == row.soa_version_id,
            )
            .first()
        )
        for risk_id in ControlImplementationService._refs(
            soa_item.risk_ids_json if soa_item else None
        ):
            risk = (
                db.query(Risk)
                .filter(
                    Risk.project_id == row.project_id,
                    Risk.id == risk_id,
                )
                .one_or_none()
            )
            if risk is not None:
                RiskAssessmentService._record_trigger(
                    db,
                    risk,
                    event_type=event_type,
                    reason=reason,
                    source_type="ControlImplementation",
                    source_id=source_id,
                    created_by=created_by,
                )

    @staticmethod
    def _aware(value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value

    @staticmethod
    def _approved_item(
        db: Session, project_id: str, control_id: str
    ) -> SoAVersionItem:
        version = StatementOfApplicabilityService.get_latest_approved(db, project_id)
        if version is None:
            raise DomainValidationError("No approved SoA version exists.")
        item = (
            db.query(SoAVersionItem)
            .filter(
                SoAVersionItem.soa_version_id == version.id,
                SoAVersionItem.control_id == control_id,
            )
            .first()
        )
        if item is None:
            raise DomainValidationError("Control is not in the approved SoA.")
        if not item.is_applicable:
            raise DomainValidationError(
                "Excluded controls are not part of the implementation plan."
            )
        return item

    @staticmethod
    def _get_or_create(
        db: Session, project_id: str, control_id: str, updated_by: str
    ) -> ControlImplementation:
        item = ControlImplementationService._approved_item(db, project_id, control_id)
        row = (
            db.query(ControlImplementation)
            .filter(
                ControlImplementation.project_id == project_id,
                ControlImplementation.control_id == control_id,
            )
            .first()
        )
        if row is None:
            row = ControlImplementation(
                id=str(uuid.uuid4()),
                project_id=project_id,
                control_id=control_id,
                soa_version_id=item.soa_version_id,
                implementation_status=ImplementationStatus.NOT_STARTED.value,
                updated_by=updated_by,
            )
            db.add(row)
            db.flush()
        return row

    @staticmethod
    def _accepted_evidence_ids(db: Session, project_id: str, control_id: str) -> set[str]:
        from iso_assistant.services.passage_evidence_service import (
            SOURCE_CURRENT,
            PassageEvidenceService,
        )

        rows = (
            db.query(PassageEvidence)
            .join(
                PassageEvidenceControlLink,
                PassageEvidenceControlLink.passage_evidence_id == PassageEvidence.id,
            )
            .filter(
                PassageEvidence.project_id == project_id,
                PassageEvidenceControlLink.control_id == control_id,
                PassageEvidence.status == "ACCEPTED",
                PassageEvidenceControlLink.review_status == "ACCEPTED",
            )
            .all()
        )
        accepted: set[str] = set()
        for row in rows:
            passage = (
                db.get(DocumentPassage, row.passage_id)
                if row.passage_id
                else None
            )
            if (
                passage is not None
                and passage.project_id == project_id
                and PassageEvidenceService.source_status(row, passage) == SOURCE_CURRENT
            ):
                accepted.add(row.id)
        return accepted

    @staticmethod
    def _evidence_freshness(
        db: Session, project_id: str, control_id: str, evidence_ids: list[str]
    ) -> tuple[list[str], list[str]]:
        linked = set(evidence_ids)
        if not linked:
            return [], []
        available = {
            str(row[0])
            for row in db.query(PassageEvidence.id)
            .filter(
                PassageEvidence.project_id == project_id,
                PassageEvidence.id.in_(linked),
            )
            .all()
        }
        accepted = ControlImplementationService._accepted_evidence_ids(
            db, project_id, control_id
        )
        return sorted(linked - accepted), sorted(linked - available)

    @staticmethod
    def _latest_effectiveness(
        db: Session, implementation_id: str
    ) -> ControlEffectivenessReview | None:
        return (
            db.query(ControlEffectivenessReview)
            .filter(
                ControlEffectivenessReview.implementation_id == implementation_id
            )
            .order_by(ControlEffectivenessReview.reviewed_at.desc())
            .first()
        )

    @staticmethod
    def _review_view(
        review: ControlEffectivenessReview,
    ) -> EffectivenessReviewView:
        return EffectivenessReviewView(
            review_id=review.id,
            project_id=review.project_id,
            control_id=review.control_id,
            implementation_id=review.implementation_id,
            review_period_start=review.review_period_start,
            review_period_end=review.review_period_end,
            reviewed_at=review.reviewed_at,
            reviewer_id=review.reviewer_id,
            evidence_ids=ControlImplementationService._refs(review.evidence_ids_json),
            result=review.result,
            rationale=review.rationale,
            deficiencies=review.deficiencies,
            follow_up_required=review.follow_up_required,
            next_review_at=review.next_review_at,
        )

    @staticmethod
    def _fingerprint(
        db: Session,
        row: ControlImplementation,
        review: ControlEffectivenessReview | None,
    ) -> str:
        soa_item = (
            db.query(SoAVersionItem)
            .filter(
                SoAVersionItem.project_id == row.project_id,
                SoAVersionItem.control_id == row.control_id,
                SoAVersionItem.soa_version_id == row.soa_version_id,
            )
            .first()
        )
        risk_ids = ControlImplementationService._refs(
            soa_item.risk_ids_json if soa_item else None
        )
        payload = {
            "control_id": row.control_id,
            "soa_version_id": row.soa_version_id,
            "owner_user_id": row.owner_user_id,
            "assignment_rationale": row.assignment_rationale,
            "assigned_at": row.assigned_at.isoformat() if row.assigned_at else None,
            "start_date": row.start_date.isoformat() if row.start_date else None,
            "target_date": row.target_date.isoformat() if row.target_date else None,
            "implementation_status": row.implementation_status,
            "implementation_rationale": row.implementation_rationale,
            "evidence_ids": sorted(ControlImplementationService._refs(row.evidence_ids_json)),
            "blocked_reason": row.blocked_reason,
            "next_review_at": row.next_review_at.isoformat() if row.next_review_at else None,
            "effectiveness": (
                {
                    "review_id": review.id,
                    "result": review.result,
                    "rationale": review.rationale,
                    "reviewed_at": review.reviewed_at.isoformat(),
                    "evidence_ids": sorted(
                        ControlImplementationService._refs(review.evidence_ids_json)
                    ),
                }
                if review
                else None
            ),
            "risk_state": ControlImplementationService._risk_state(
                db, row.project_id, risk_ids
            ),
        }
        canonical = json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @staticmethod
    def _risk_state(db: Session, project_id: str, risk_ids: list[str]) -> list[dict]:
        if not risk_ids:
            return []
        risks = (
            db.query(Risk)
            .filter(Risk.project_id == project_id, Risk.id.in_(risk_ids))
            .all()
        )
        state: list[dict] = []
        for risk in risks:
            treatments = (
                db.query(RiskTreatment)
                .filter(RiskTreatment.risk_id == risk.id)
                .all()
            )
            latest_review = (
                db.query(RiskTreatmentEffectivenessReview)
                .filter(RiskTreatmentEffectivenessReview.risk_id == risk.id)
                .order_by(RiskTreatmentEffectivenessReview.reviewed_at.desc())
                .first()
            )
            latest_residual = (
                db.query(RiskResidualAssessment)
                .filter(RiskResidualAssessment.risk_id == risk.id)
                .order_by(RiskResidualAssessment.assessed_at.desc())
                .first()
            )
            latest_acceptance = (
                db.query(RiskAcceptanceDecision)
                .filter(RiskAcceptanceDecision.risk_id == risk.id)
                .order_by(RiskAcceptanceDecision.submitted_at.desc())
                .first()
            )
            state.append(
                {
                    "risk_id": risk.id,
                    "treatment_status": risk.treatment_status,
                    "review_required": risk.review_required,
                    "review_reason": risk.review_reason or "",
                    "last_review_at": (
                        risk.last_review_at.isoformat()
                        if risk.last_review_at
                        else None
                    ),
                    "next_review_at": (
                        risk.next_review_at.isoformat()
                        if risk.next_review_at
                        else None
                    ),
                    "residual_level": risk.residual_risk_level,
                    "residual_assessed_at": (
                        risk.residual_assessed_at.isoformat()
                        if risk.residual_assessed_at
                        else None
                    ),
                    "treatments": [
                        {
                            "id": item.id,
                            "status": item.implementation_status,
                            "due_date": (
                                item.due_date.isoformat() if item.due_date else None
                            ),
                            "blocked_reason": item.blocked_reason or "",
                        }
                        for item in treatments
                    ],
                    "effectiveness_result": (
                        latest_review.result if latest_review else "NOT_REVIEWED"
                    ),
                    "residual_confidence": (
                        latest_residual.confidence if latest_residual else None
                    ),
                    "acceptance_status": (
                        latest_acceptance.status if latest_acceptance else None
                    ),
                    "acceptance_review_required": bool(
                        latest_acceptance and latest_acceptance.review_required
                    ),
                    "reassessment_triggers": [
                        {
                            "id": trigger.id,
                            "event_type": trigger.event_type,
                            "status": trigger.status,
                        }
                        for trigger in risk.reassessment_triggers
                    ],
                }
            )
        return state

    @staticmethod
    def implementation_fingerprint(
        db: Session, project_id: str, control_id: str
    ) -> str | None:
        row = (
            db.query(ControlImplementation)
            .filter(
                ControlImplementation.project_id == project_id,
                ControlImplementation.control_id == control_id,
            )
            .first()
        )
        if row is None:
            return None
        return ControlImplementationService._fingerprint(
            db,
            row,
            ControlImplementationService._latest_effectiveness(db, row.id),
        )

    @staticmethod
    def _view(
        db: Session, row: ControlImplementation
    ) -> ImplementationView:
        control = db.query(ISOControl).filter(ISOControl.id == row.control_id).first()
        review = ControlImplementationService._latest_effectiveness(db, row.id)
        now = datetime.now(UTC)
        target_date = ControlImplementationService._aware(row.target_date)
        next_review_at = ControlImplementationService._aware(row.next_review_at)
        overdue = bool(
            target_date and target_date < now
            or next_review_at and next_review_at < now
        )
        soa_item = StatementOfApplicabilityService.get_effective_item(
            db, row.project_id, row.control_id
        )
        risk_ids = ControlImplementationService._refs(
            soa_item.risk_ids_json if soa_item else None
        )
        treatment_ids = ControlImplementationService._refs(
            soa_item.treatment_ids_json if soa_item else None
        )
        evidence_ids = ControlImplementationService._refs(row.evidence_ids_json)
        stale_evidence_ids, missing_evidence_ids = (
            ControlImplementationService._evidence_freshness(
                db, row.project_id, row.control_id, evidence_ids
            )
        )
        return ImplementationView(
            implementation_id=row.id,
            project_id=row.project_id,
            control_id=row.control_id,
            control_title=control.title if control else None,
            control_theme=control.theme if control else None,
            control_category=control.category if control else None,
            soa_version_id=row.soa_version_id,
            owner_user_id=row.owner_user_id,
            assignment_rationale=row.assignment_rationale,
            assigned_at=row.assigned_at,
            start_date=row.start_date,
            target_date=row.target_date,
            last_reviewed_at=row.last_reviewed_at,
            next_review_at=row.next_review_at,
            implementation_status=row.implementation_status,
            implementation_rationale=row.implementation_rationale,
            evidence_ids=evidence_ids,
            stale_evidence_ids=stale_evidence_ids,
            missing_evidence_ids=missing_evidence_ids,
            blocked_reason=row.blocked_reason,
            updated_by=row.updated_by,
            updated_at=row.updated_at,
            overdue=overdue,
            latest_effectiveness_result=review.result if review else "Not Reviewed",
            follow_up_required=review.follow_up_required if review else False,
            linked_risk_ids=risk_ids,
            linked_treatment_ids=treatment_ids,
        )

    @staticmethod
    def _audit(
        db: Session,
        project_id: str,
        action: AuditAction,
        entity_id: str,
        performed_by: str,
        *,
        previous_state: dict[str, Any] | None = None,
        new_state: dict[str, Any] | None = None,
        comment: str,
    ) -> None:
        AuditLogger.log_action(
            db=db,
            project_id=project_id,
            action=action,
            entity_type="ControlImplementation",
            entity_id=entity_id,
            performed_by=performed_by,
            previous_state=previous_state,
            new_state=new_state,
            comment=comment,
        )

    @staticmethod
    def assign_owner(
        db: Session,
        project_id: str,
        control_id: str,
        owner_user_id: str,
        rationale: str,
        user_context: UserContext | None,
        *,
        commit: bool = True,
    ) -> ImplementationView:
        trusted = ControlImplementationService._trusted(
            db, user_context, Permission.UPDATE_SOA, project_id
        )
        membership = (
            db.query(ProjectMembership)
            .join(LocalUser, LocalUser.id == ProjectMembership.user_id)
            .filter(
                ProjectMembership.project_id == project_id,
                ProjectMembership.user_id == owner_user_id,
                ProjectMembership.status == MembershipStatus.ACTIVE.value,
                LocalUser.is_active.is_(True),
            )
            .first()
        )
        if membership is None:
            raise DomainValidationError(
                "Owner must be an active member of the project."
            )
        row = ControlImplementationService._get_or_create(
            db, project_id, control_id, trusted.user_id
        )
        previous = {"owner_user_id": row.owner_user_id}
        row.owner_user_id = owner_user_id
        row.assignment_rationale = rationale
        row.assigned_at = datetime.now(UTC)
        row.updated_by = trusted.user_id
        row.updated_at = datetime.now(UTC)
        try:
            db.flush()
            ControlImplementationService._audit(
                db,
                project_id,
                AuditAction.SOA_DECISION_UPDATED,
                row.id,
                trusted.user_id,
                previous_state=previous,
                new_state={
                    "owner_user_id": owner_user_id,
                    "rationale": rationale,
                },
                comment="Control owner assigned.",
            )
            if commit:
                db.commit()
                db.refresh(row)
        except Exception:
            db.rollback()
            raise
        return ControlImplementationService._view(db, row)

    @staticmethod
    def update_plan(
        db: Session,
        project_id: str,
        control_id: str,
        *,
        start_date: datetime | None,
        target_date: datetime | None,
        next_review_at: datetime | None,
        user_context: UserContext | None,
        commit: bool = True,
    ) -> ImplementationView:
        trusted = ControlImplementationService._trusted(
            db, user_context, Permission.UPDATE_SOA, project_id
        )
        row = ControlImplementationService._get_or_create(
            db, project_id, control_id, trusted.user_id
        )
        if start_date and target_date and target_date < start_date:
            raise DomainValidationError("Target date precedes the start date.")
        row.start_date = start_date
        row.target_date = target_date
        row.next_review_at = next_review_at
        row.updated_by = trusted.user_id
        row.updated_at = datetime.now(UTC)
        try:
            db.flush()
            ControlImplementationService._audit(
                db,
                project_id,
                AuditAction.SOA_DECISION_UPDATED,
                row.id,
                trusted.user_id,
                new_state={
                    "start_date": start_date.isoformat() if start_date else None,
                    "target_date": target_date.isoformat() if target_date else None,
                    "next_review_at": next_review_at.isoformat() if next_review_at else None,
                },
                comment="Control implementation plan updated.",
            )
            if commit:
                db.commit()
                db.refresh(row)
        except Exception:
            db.rollback()
            raise
        return ControlImplementationService._view(db, row)

    @staticmethod
    def transition_status(
        db: Session,
        project_id: str,
        control_id: str,
        new_status: str,
        rationale: str,
        blocked_reason: str | None,
        user_context: UserContext | None,
        *,
        commit: bool = True,
    ) -> ImplementationView:
        trusted = ControlImplementationService._trusted(
            db, user_context, Permission.UPDATE_SOA, project_id
        )
        row = ControlImplementationService._get_or_create(
            db, project_id, control_id, trusted.user_id
        )
        if new_status not in ALLOWED_TRANSITIONS[row.implementation_status]:
            raise DomainValidationError(
                f"Invalid implementation transition {row.implementation_status} → {new_status}."
            )
        if new_status == ImplementationStatus.BLOCKED.value and not (
            blocked_reason or ""
        ).strip():
            raise DomainValidationError("BLOCKED requires a reason.")
        if new_status == ImplementationStatus.IMPLEMENTED.value:
            accepted = ControlImplementationService._accepted_evidence_ids(
                db, project_id, control_id
            )
            linked = set(ControlImplementationService._refs(row.evidence_ids_json))
            if not (accepted & linked) and len(rationale.strip()) < 20:
                raise DomainValidationError(
                    "IMPLEMENTED requires accepted current evidence linked to the "
                    "control or a documented rationale of at least 20 characters."
                )
        previous = {"implementation_status": row.implementation_status}
        row.implementation_status = new_status
        row.implementation_rationale = rationale
        row.blocked_reason = blocked_reason if new_status == ImplementationStatus.BLOCKED.value else None
        row.updated_by = trusted.user_id
        row.updated_at = datetime.now(UTC)
        if new_status == ImplementationStatus.IMPLEMENTED.value:
            row.last_reviewed_at = datetime.now(UTC)
        try:
            db.flush()
            ControlImplementationService._audit(
                db,
                project_id,
                AuditAction.SOA_DECISION_UPDATED,
                row.id,
                trusted.user_id,
                previous_state=previous,
                new_state={
                    "implementation_status": new_status,
                    "rationale": rationale,
                    "blocked_reason": row.blocked_reason,
                },
                comment="Control implementation status changed.",
            )
            if commit:
                db.commit()
                db.refresh(row)
        except Exception:
            db.rollback()
            raise
        return ControlImplementationService._view(db, row)

    @staticmethod
    def link_evidence(
        db: Session,
        project_id: str,
        control_id: str,
        evidence_ids: list[str],
        user_context: UserContext | None,
        *,
        commit: bool = True,
    ) -> ImplementationView:
        trusted = ControlImplementationService._trusted(
            db, user_context, Permission.UPDATE_SOA, project_id
        )
        row = ControlImplementationService._get_or_create(
            db, project_id, control_id, trusted.user_id
        )
        if evidence_ids:
            found = {
                str(item[0])
                for item in db.query(PassageEvidence.id)
                .filter(
                    PassageEvidence.project_id == project_id,
                    PassageEvidence.id.in_(evidence_ids),
                )
                .all()
            }
            missing = sorted(set(evidence_ids) - found)
            if missing:
                raise DomainValidationError(
                    "Unknown project evidence ids: " + ", ".join(missing)
                )
        row.evidence_ids_json = json.dumps(sorted(set(evidence_ids)))
        row.updated_by = trusted.user_id
        row.updated_at = datetime.now(UTC)
        try:
            db.flush()
            ControlImplementationService._audit(
                db,
                project_id,
                AuditAction.SOA_VERIFIED,
                row.id,
                trusted.user_id,
                new_state={"evidence_ids": evidence_ids},
                comment="Implementation evidence links updated.",
            )
            ControlImplementationService._trigger_linked_risks(
                db,
                row,
                "CONTROL_EVIDENCE_CHANGED",
                "Linked control evidence changed.",
                row.id,
                trusted.user_id,
            )
            if commit:
                db.commit()
                db.refresh(row)
        except Exception:
            db.rollback()
            raise
        return ControlImplementationService._view(db, row)

    @staticmethod
    def record_effectiveness_review(
        db: Session,
        project_id: str,
        control_id: str,
        *,
        review_period_start: datetime,
        review_period_end: datetime,
        evidence_ids: list[str],
        result: str,
        rationale: str,
        deficiencies: str,
        follow_up_required: bool,
        next_review_at: datetime | None,
        user_context: UserContext | None,
        commit: bool = True,
    ) -> EffectivenessReviewView:
        trusted = ControlImplementationService._trusted(
            db, user_context, Permission.REVIEW_GAP_ASSESSMENT, project_id
        )
        row = ControlImplementationService._get_or_create(
            db, project_id, control_id, trusted.user_id
        )
        if row.implementation_status not in (
            ImplementationStatus.IMPLEMENTED.value,
            ImplementationStatus.PARTIALLY_IMPLEMENTED.value,
        ):
            raise DomainValidationError(
                "Effectiveness review requires an implemented or partially implemented control."
            )
        if result not in {item.value for item in EffectivenessResult}:
            raise DomainValidationError("Invalid effectiveness result.")
        if evidence_ids:
            found = {
                str(item[0])
                for item in db.query(PassageEvidence.id)
                .filter(
                    PassageEvidence.project_id == project_id,
                    PassageEvidence.id.in_(evidence_ids),
                )
                .all()
            }
            missing = sorted(set(evidence_ids) - found)
            if missing:
                raise DomainValidationError(
                    "Unknown project evidence ids: " + ", ".join(missing)
                )
        if result == EffectivenessResult.EFFECTIVE.value:
            accepted = ControlImplementationService._accepted_evidence_ids(
                db, project_id, control_id
            )
            if not accepted:
                raise DomainValidationError(
                    "EFFECTIVE requires accepted current control evidence."
                )
        if review_period_end < review_period_start:
            raise DomainValidationError("Review period end precedes start.")
        review = ControlEffectivenessReview(
            id=str(uuid.uuid4()),
            project_id=project_id,
            control_id=control_id,
            implementation_id=row.id,
            soa_version_id=row.soa_version_id,
            review_period_start=review_period_start,
            review_period_end=review_period_end,
            reviewed_at=datetime.now(UTC),
            reviewer_id=trusted.user_id,
            evidence_ids_json=json.dumps(sorted(set(evidence_ids))),
            result=result,
            rationale=rationale,
            deficiencies=deficiencies,
            follow_up_required=follow_up_required,
            next_review_at=next_review_at,
        )
        db.add(review)
        row.last_reviewed_at = review.reviewed_at
        row.next_review_at = next_review_at
        row.updated_by = trusted.user_id
        row.updated_at = datetime.now(UTC)
        try:
            db.flush()
            ControlImplementationService._audit(
                db,
                project_id,
                AuditAction.SOA_VERIFIED,
                row.id,
                trusted.user_id,
                new_state={
                    "review_id": review.id,
                    "result": result,
                    "rationale": rationale,
                    "follow_up_required": follow_up_required,
                },
                comment="Control effectiveness review recorded.",
            )
            ControlImplementationService._trigger_linked_risks(
                db,
                row,
                "CONTROL_EFFECTIVENESS_CHANGED",
                "Linked control effectiveness review changed.",
                review.id,
                trusted.user_id,
            )
            if commit:
                db.commit()
                db.refresh(review)
        except Exception:
            db.rollback()
            raise
        return ControlImplementationService._review_view(review)

    @staticmethod
    def create_implementation(
        db: Session,
        project_id: str,
        control_id: str,
        user_context: UserContext | None,
        *,
        commit: bool = True,
    ) -> ImplementationView:
        trusted = ControlImplementationService._trusted(
            db, user_context, Permission.UPDATE_SOA, project_id
        )
        existing = (
            db.query(ControlImplementation)
            .filter(
                ControlImplementation.project_id == project_id,
                ControlImplementation.control_id == control_id,
            )
            .first()
        )
        if existing is not None:
            return ControlImplementationService._view(db, existing)
        row = ControlImplementationService._get_or_create(
            db, project_id, control_id, trusted.user_id
        )
        try:
            db.flush()
            ControlImplementationService._audit(
                db,
                project_id,
                AuditAction.SOA_DECISION_UPDATED,
                row.id,
                trusted.user_id,
                new_state={
                    "control_id": control_id,
                    "implementation_status": row.implementation_status,
                },
                comment="Operational control implementation record created explicitly.",
            )
            if commit:
                db.commit()
                db.refresh(row)
        except Exception:
            db.rollback()
            raise
        return ControlImplementationService._view(db, row)

    @staticmethod
    def list_effectiveness_reviews(
        db: Session,
        project_id: str,
        control_id: str,
        user_context: UserContext | None,
    ) -> list[EffectivenessReviewView]:
        ControlImplementationService._trusted(
            db, user_context, Permission.VIEW_PROJECT, project_id
        )
        rows = (
            db.query(ControlEffectivenessReview)
            .filter(
                ControlEffectivenessReview.project_id == project_id,
                ControlEffectivenessReview.control_id == control_id,
            )
            .order_by(ControlEffectivenessReview.reviewed_at.desc())
            .all()
        )
        return [ControlImplementationService._review_view(row) for row in rows]

    @staticmethod
    def get_implementation(
        db: Session,
        project_id: str,
        control_id: str,
        user_context: UserContext | None,
    ) -> ImplementationView | None:
        ControlImplementationService._trusted(
            db, user_context, Permission.VIEW_PROJECT, project_id
        )
        row = (
            db.query(ControlImplementation)
            .filter(
                ControlImplementation.project_id == project_id,
                ControlImplementation.control_id == control_id,
            )
            .first()
        )
        return ControlImplementationService._view(db, row) if row else None

    @staticmethod
    def list_implementations(
        db: Session, project_id: str, user_context: UserContext | None
    ) -> list[ImplementationView]:
        ControlImplementationService._trusted(
            db, user_context, Permission.VIEW_PROJECT, project_id
        )
        rows = (
            db.query(ControlImplementation)
            .filter(ControlImplementation.project_id == project_id)
            .order_by(ControlImplementation.control_id.asc())
            .all()
        )
        return [ControlImplementationService._view(db, row) for row in rows]

    @staticmethod
    def _has_problems(row: ImplementationView) -> bool:
        return bool(
            not row.owner_user_id
            or row.target_date is None
            or row.overdue
            or row.implementation_status == ImplementationStatus.BLOCKED.value
            or row.stale_evidence_ids
            or row.missing_evidence_ids
            or (
                row.implementation_status == ImplementationStatus.IMPLEMENTED.value
                and not row.evidence_ids
            )
            or row.latest_effectiveness_result == "Not Reviewed"
            or row.latest_effectiveness_result == EffectivenessResult.INEFFECTIVE.value
            or row.implementation_status == ImplementationStatus.REQUIRES_REVIEW.value
            or row.follow_up_required
        )

    @staticmethod
    def filter_implementations(
        rows: list[ImplementationView],
        *,
        status: str | None = None,
        owner_user_id: str | None = None,
        due_before: datetime | None = None,
        effectiveness: str | None = None,
        problems_only: bool = False,
        soa_theme: str | None = None,
    ) -> list[ImplementationView]:
        """Pure monitor filtering used by the UI and tests."""

        due_before = ControlImplementationService._aware(due_before)
        filtered: list[ImplementationView] = []
        for row in rows:
            if status and row.implementation_status != status:
                continue
            if owner_user_id:
                if owner_user_id == "unassigned":
                    if row.owner_user_id:
                        continue
                elif row.owner_user_id != owner_user_id:
                    continue
            target_date = ControlImplementationService._aware(row.target_date)
            if due_before and (target_date is None or target_date >= due_before):
                continue
            if effectiveness and row.latest_effectiveness_result != effectiveness:
                continue
            if problems_only and not ControlImplementationService._has_problems(row):
                continue
            if soa_theme and row.control_theme != soa_theme:
                continue
            filtered.append(row)
        return filtered

    @staticmethod
    def monitor(
        db: Session, project_id: str, user_context: UserContext | None
    ) -> dict[str, list[dict[str, Any]]]:
        ControlImplementationService._trusted(
            db, user_context, Permission.VIEW_PROJECT, project_id
        )
        rows = ControlImplementationService.list_implementations(
            db, project_id, user_context
        )
        now = datetime.now(UTC)
        result: dict[str, list[dict[str, Any]]] = {
            "ownerless": [],
            "missing_owner": [],
            "missing_plan": [],
            "overdue": [],
            "blocked": [],
            "stale_evidence": [],
            "implemented_without_evidence": [],
            "missing_effectiveness": [],
            "overdue_effectiveness": [],
            "partially_implemented": [],
            "ineffective": [],
            "requires_review": [],
            "requires_reassessment": [],
        }
        for row in rows:
            item = {
                "control_id": row.control_id,
                "implementation_status": row.implementation_status,
                "owner_user_id": row.owner_user_id,
                "target_date": row.target_date.isoformat() if row.target_date else None,
                "next_review_at": row.next_review_at.isoformat() if row.next_review_at else None,
                "effectiveness_result": row.latest_effectiveness_result,
                "stale_evidence_ids": row.stale_evidence_ids,
                "follow_up_required": row.follow_up_required,
            }
            if not row.owner_user_id:
                result["ownerless"].append(item)
                result["missing_owner"].append(item)
            if row.target_date is None:
                result["missing_plan"].append(item)
            if row.overdue:
                result["overdue"].append(item)
            if row.implementation_status == ImplementationStatus.BLOCKED.value:
                result["blocked"].append(item)
            if row.stale_evidence_ids:
                result["stale_evidence"].append(item)
            if row.implementation_status == ImplementationStatus.IMPLEMENTED.value and not row.evidence_ids:
                result["implemented_without_evidence"].append(item)
            if row.latest_effectiveness_result == "Not Reviewed":
                result["missing_effectiveness"].append(item)
            next_review_at = ControlImplementationService._aware(row.next_review_at)
            if next_review_at and next_review_at < now:
                result["overdue_effectiveness"].append(item)
            if row.implementation_status == ImplementationStatus.PARTIALLY_IMPLEMENTED.value:
                result["partially_implemented"].append(item)
            if row.latest_effectiveness_result == EffectivenessResult.INEFFECTIVE.value:
                result["ineffective"].append(item)
            if (
                row.implementation_status == ImplementationStatus.REQUIRES_REVIEW.value
                or row.follow_up_required
            ):
                result["requires_review"].append(item)
            if row.latest_effectiveness_result in (
                EffectivenessResult.INEFFECTIVE.value,
                EffectivenessResult.PARTIALLY_EFFECTIVE.value,
            ):
                result["requires_reassessment"].append(item)
        return result