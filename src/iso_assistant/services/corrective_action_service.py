"""Nonconformity and corrective-action lifecycle with independent effectiveness review."""
from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from iso_assistant.constants import AuditAction, Permission
from iso_assistant.db.models import (
    ISMSCorrectiveAction, ISMSGovernanceEvidenceLink, ISMSNonconformity,
    InternalAuditFinding, InternalAuditEngagement, Finding, AssessmentSnapshot,
    ControlEffectivenessReview,
)
from iso_assistant.domain_config import DomainValidationError
from iso_assistant.services._isms_governance_common import (
    add_evidence, audit, authorize, now_utc, require_member,
)


class CorrectiveActionService:
    @staticmethod
    def _nc(db: Session, project_id: str, nc_id: str) -> ISMSNonconformity:
        row = db.query(ISMSNonconformity).filter_by(id=nc_id, project_id=project_id).one_or_none()
        if row is None:
            raise DomainValidationError("Nonconformity was not found in this project.")
        return row

    @staticmethod
    def _action(db: Session, project_id: str, action_id: str) -> ISMSCorrectiveAction:
        row = db.query(ISMSCorrectiveAction).filter_by(id=action_id, project_id=project_id).one_or_none()
        if row is None:
            raise DomainValidationError("Corrective action was not found in this project.")
        return row

    @classmethod
    def create_nonconformity(cls, db: Session, context, project_id: str, *,
            nonconformity_code: str, requirement_reference: str, description: str,
            objective_evidence: str, owner_user_id: str, severity: str = "MEDIUM",
            impact: str = "", source_type: str = "MANUAL", source_id: str | None = None,
            evidence_refs: list[dict[str, str]] | None = None) -> ISMSNonconformity:
        trusted = authorize(db, context, project_id, Permission.MANAGE_NONCONFORMITIES)
        code = (nonconformity_code or "").strip().upper()
        if not all(x.strip() for x in (code, requirement_reference, description, objective_evidence)):
            raise DomainValidationError("Code, requirement, description and objective evidence are required.")
        if severity not in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}:
            raise DomainValidationError("Unsupported nonconformity severity.")
        if source_type == "INTERNAL_AUDIT_FINDING":
            finding = db.query(InternalAuditFinding).filter_by(id=source_id, project_id=project_id).one_or_none()
            if finding is None or finding.finding_type != "NONCONFORMITY":
                raise DomainValidationError("Source audit finding must be a nonconformity finding in this project.")
            engagement = db.query(InternalAuditEngagement).filter_by(id=finding.engagement_id, project_id=project_id).one_or_none()
            if engagement is None or engagement.status not in {"COMPLETED", "CLOSED"}:
                raise DomainValidationError("An audit finding can only be registered as a nonconformity after its report is completed.")
            if finding.nonconformity_id:
                raise DomainValidationError("The audit finding is already linked to a nonconformity.")
        elif source_type == "EXISTING_FINDING":
            if db.query(Finding.id).filter_by(id=source_id, project_id=project_id).first() is None:
                raise DomainValidationError("Source finding was not found in this project.")
        elif source_type == "ASSESSMENT_SNAPSHOT":
            if db.query(AssessmentSnapshot.id).filter_by(id=source_id, project_id=project_id).first() is None:
                raise DomainValidationError("Source assessment snapshot was not found in this project.")
        elif source_type == "CONTROL_EFFECTIVENESS_REVIEW":
            if db.query(ControlEffectivenessReview.id).filter_by(id=source_id, project_id=project_id).first() is None:
                raise DomainValidationError("Source control-effectiveness review was not found in this project.")
        elif source_type == "MANUAL":
            if source_id:
                raise DomainValidationError("Manual nonconformities must not claim an external source ID.")
        else:
            raise DomainValidationError("Unsupported nonconformity source type.")
        require_member(db, project_id, owner_user_id, "Nonconformity owner")
        if source_id and db.query(ISMSNonconformity.id).filter_by(project_id=project_id, source_type=source_type, source_id=source_id).first():
            raise DomainValidationError("This source record is already linked to a nonconformity.")
        if db.query(ISMSNonconformity.id).filter_by(project_id=project_id, nonconformity_code=code).first():
            raise DomainValidationError("A nonconformity with this code already exists in the project.")
        row = ISMSNonconformity(project_id=project_id, nonconformity_code=code,
            source_type=source_type, source_id=source_id, requirement_reference=requirement_reference.strip(),
            description=description.strip(), objective_evidence=objective_evidence.strip(), impact=impact.strip(),
            severity=severity, owner_user_id=owner_user_id, created_by=trusted.user_id)
        db.add(row); db.flush()
        add_evidence(db, project_id, "NONCONFORMITY", row.id, evidence_refs or [], trusted.user_id, ISMSGovernanceEvidenceLink)
        if source_type == "INTERNAL_AUDIT_FINDING":
            finding.nonconformity_id, finding.status = row.id, "LINKED_TO_NC"
        audit(db, project_id, AuditAction.NONCONFORMITY_CREATED, "ISMSNonconformity", row.id,
              trusted.user_id, current={"code": code, "source_type": source_type, "source_id": source_id, "severity": severity})
        db.flush(); return row

    @classmethod
    def record_correction_and_containment(cls, db: Session, context, project_id: str, nc_id: str, *,
                                          correction: str, containment: str) -> ISMSNonconformity:
        trusted = authorize(db, context, project_id, Permission.MANAGE_NONCONFORMITIES)
        row = cls._nc(db, project_id, nc_id)
        if row.status in {"CLOSED", "CANCELLED"}:
            raise DomainValidationError("A closed or cancelled nonconformity cannot be edited.")
        if not correction.strip() or not containment.strip():
            raise DomainValidationError("Correction and containment actions must both be documented.")
        previous = {"status": row.status}
        row.correction, row.containment, row.status = correction.strip(), containment.strip(), "CONTAINED"
        audit(db, project_id, AuditAction.NONCONFORMITY_UPDATED, "ISMSNonconformity", row.id,
              trusted.user_id, previous=previous, current={"status": row.status, "correction": row.correction})
        db.flush(); return row

    @classmethod
    def record_cause_analysis(cls, db: Session, context, project_id: str, nc_id: str, *,
                              cause_analysis: str) -> ISMSNonconformity:
        trusted = authorize(db, context, project_id, Permission.MANAGE_NONCONFORMITIES)
        row = cls._nc(db, project_id, nc_id)
        if row.status not in {"CONTAINED", "CAUSE_ANALYSIS", "ACTION_PLANNED", "IMPLEMENTING"}:
            raise DomainValidationError("Correction and containment must be recorded before cause analysis.")
        if not cause_analysis.strip():
            raise DomainValidationError("Cause analysis is required.")
        row.cause_analysis, row.status = cause_analysis.strip(), "ACTION_PLANNED"
        audit(db, project_id, AuditAction.NONCONFORMITY_UPDATED, "ISMSNonconformity", row.id,
              trusted.user_id, current={"status": row.status, "cause_analysis": row.cause_analysis})
        db.flush(); return row

    @classmethod
    def create_action(cls, db: Session, context, project_id: str, nc_id: str, *,
                      action_code: str, description: str, owner_user_id: str,
                      due_date: date) -> ISMSCorrectiveAction:
        trusted = authorize(db, context, project_id, Permission.MANAGE_CORRECTIVE_ACTIONS)
        nc = cls._nc(db, project_id, nc_id)
        if nc.status not in {"ACTION_PLANNED", "IMPLEMENTING"} or not nc.cause_analysis:
            raise DomainValidationError("Documented cause analysis is required before corrective actions are planned.")
        code = (action_code or "").strip().upper()
        if not code or not description.strip():
            raise DomainValidationError("Corrective-action code and description are required.")
        if due_date < date.today():
            raise DomainValidationError("Corrective-action due date cannot be in the past.")
        require_member(db, project_id, owner_user_id, "Corrective-action owner")
        if db.query(ISMSCorrectiveAction.id).filter_by(project_id=project_id, nonconformity_id=nc_id, action_code=code).first():
            raise DomainValidationError("This corrective-action code already exists for the nonconformity.")
        row = ISMSCorrectiveAction(project_id=project_id, nonconformity_id=nc_id,
            action_code=code, description=description.strip(), owner_user_id=owner_user_id,
            due_date=due_date, created_by=trusted.user_id)
        db.add(row); nc.status = "ACTION_PLANNED"
        db.flush()
        audit(db, project_id, AuditAction.CORRECTIVE_ACTION_CREATED, "ISMSCorrectiveAction", row.id,
              trusted.user_id, current={"nonconformity_id": nc_id, "owner_user_id": owner_user_id, "due_date": str(due_date)})
        db.flush(); return row

    @classmethod
    def start_action(cls, db: Session, context, project_id: str, action_id: str) -> ISMSCorrectiveAction:
        trusted = authorize(db, context, project_id, Permission.MANAGE_CORRECTIVE_ACTIONS)
        row = cls._action(db, project_id, action_id)
        if row.status != "OPEN":
            raise DomainValidationError("Only an open corrective action can be started.")
        if trusted.user_id != row.owner_user_id and not trusted.has_permission(Permission.ADMIN_CONFIG):
            raise DomainValidationError("Only the assigned owner or an administrator can start this action.")
        row.status = "IN_PROGRESS"
        nc = cls._nc(db, project_id, row.nonconformity_id); nc.status = "IMPLEMENTING"
        audit(db, project_id, AuditAction.CORRECTIVE_ACTION_CREATED, "ISMSCorrectiveAction", row.id,
              trusted.user_id, comment="Corrective action started")
        db.flush(); return row

    @classmethod
    def mark_implemented(cls, db: Session, context, project_id: str, action_id: str, *,
                          implementation_notes: str,
                          evidence_refs: list[dict[str, str]] | None = None) -> ISMSCorrectiveAction:
        trusted = authorize(db, context, project_id, Permission.MANAGE_CORRECTIVE_ACTIONS)
        row = cls._action(db, project_id, action_id)
        if row.status not in {"OPEN", "IN_PROGRESS", "INEFFECTIVE"}:
            raise DomainValidationError("Corrective action is not in an implementable state.")
        if trusted.user_id != row.owner_user_id and not trusted.has_permission(Permission.ADMIN_CONFIG):
            raise DomainValidationError("Only the assigned owner or an administrator can record implementation.")
        if not implementation_notes.strip():
            raise DomainValidationError("Implementation notes are required.")
        row.status, row.implementation_notes = "IMPLEMENTED", implementation_notes.strip()
        row.implemented_by, row.implemented_at = trusted.user_id, now_utc()
        row.verification_notes, row.verified_by, row.verified_at, row.effectiveness_passed = "", None, None, None
        add_evidence(db, project_id, "CORRECTIVE_ACTION", row.id, evidence_refs or [], trusted.user_id, ISMSGovernanceEvidenceLink)
        nc = cls._nc(db, project_id, row.nonconformity_id); nc.status = "EFFECTIVENESS_REVIEW"
        audit(db, project_id, AuditAction.CORRECTIVE_ACTION_IMPLEMENTED, "ISMSCorrectiveAction", row.id,
              trusted.user_id, current={"status": row.status, "implemented_by": trusted.user_id})
        db.flush(); return row

    @classmethod
    def verify_effectiveness(cls, db: Session, context, project_id: str, action_id: str, *,
                             effective: bool, verification_notes: str) -> ISMSCorrectiveAction:
        trusted = authorize(db, context, project_id, Permission.VERIFY_CORRECTIVE_ACTION)
        row = cls._action(db, project_id, action_id)
        if row.status != "IMPLEMENTED":
            raise DomainValidationError("Only an implemented action can undergo effectiveness verification.")
        if trusted.user_id in {row.implemented_by, row.owner_user_id, row.created_by}:
            raise DomainValidationError("Effectiveness verifier must be independent of the action owner, implementer and creator.")
        if not verification_notes.strip():
            raise DomainValidationError("Verification notes are required.")
        row.effectiveness_passed, row.verification_notes = bool(effective), verification_notes.strip()
        row.verified_by, row.verified_at = trusted.user_id, now_utc()
        row.status = "EFFECTIVE" if effective else "INEFFECTIVE"
        nc = cls._nc(db, project_id, row.nonconformity_id)
        actions = db.query(ISMSCorrectiveAction).filter_by(project_id=project_id, nonconformity_id=nc.id).all()
        if effective and actions and all(a.id == row.id or a.status == "EFFECTIVE" for a in actions):
            nc.status, nc.closed_by, nc.closed_at = "CLOSED", trusted.user_id, now_utc()
            nc.closure_rationale = "All corrective actions were independently verified effective."
            if nc.source_type == "INTERNAL_AUDIT_FINDING" and nc.source_id:
                source_finding = db.query(InternalAuditFinding).filter_by(id=nc.source_id, project_id=project_id).one_or_none()
                if source_finding is not None:
                    source_finding.status = "CLOSED"
                    source_finding.disposition = nc.closure_rationale
            audit(db, project_id, AuditAction.NONCONFORMITY_CLOSED, "ISMSNonconformity", nc.id,
                  trusted.user_id, comment=nc.closure_rationale)
        elif not effective:
            nc.status, nc.closed_by, nc.closed_at = "ACTION_PLANNED", None, None
            nc.closure_rationale = ""
        audit(db, project_id, AuditAction.CORRECTIVE_ACTION_VERIFIED, "ISMSCorrectiveAction", row.id,
              trusted.user_id, current={"effective": bool(effective), "status": row.status})
        db.flush(); return row

    @classmethod
    def reopen_nonconformity(cls, db: Session, context, project_id: str, nc_id: str, *, rationale: str) -> ISMSNonconformity:
        trusted = authorize(db, context, project_id, Permission.MANAGE_NONCONFORMITIES)
        row = cls._nc(db, project_id, nc_id)
        if row.status != "CLOSED" or not rationale.strip():
            raise DomainValidationError("Only a closed nonconformity can be reopened, with a documented rationale.")
        row.status, row.closed_by, row.closed_at, row.closure_rationale = "ACTION_PLANNED", None, None, rationale.strip()
        if row.source_type == "INTERNAL_AUDIT_FINDING" and row.source_id:
            source_finding = db.query(InternalAuditFinding).filter_by(id=row.source_id, project_id=project_id).one_or_none()
            if source_finding is not None:
                source_finding.status = "LINKED_TO_NC"
                source_finding.disposition = rationale.strip()
        audit(db, project_id, AuditAction.NONCONFORMITY_REOPENED, "ISMSNonconformity", row.id,
              trusted.user_id, comment=rationale.strip())
        db.flush(); return row

    @classmethod
    def list_nonconformities(cls, db: Session, context, project_id: str) -> list[ISMSNonconformity]:
        authorize(db, context, project_id, Permission.VIEW_PROJECT)
        return db.query(ISMSNonconformity).filter_by(project_id=project_id).order_by(ISMSNonconformity.detected_at.desc()).all()

    @classmethod
    def list_actions(cls, db: Session, context, project_id: str, nc_id: str | None = None) -> list[ISMSCorrectiveAction]:
        authorize(db, context, project_id, Permission.VIEW_PROJECT)
        query = db.query(ISMSCorrectiveAction).filter_by(project_id=project_id)
        if nc_id:
            query = query.filter(ISMSCorrectiveAction.nonconformity_id == nc_id)
        return query.order_by(ISMSCorrectiveAction.due_date.asc()).all()
