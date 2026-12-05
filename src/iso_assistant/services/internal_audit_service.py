"""Risk-based internal audit programme and engagement domain service.

All writes are flushed into the caller's transaction; no method commits.
"""
from __future__ import annotations

import json
from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from iso_assistant.constants import AuditAction, Permission
from iso_assistant.db.models import (
    ControlImplementation, InformationAsset, InternalAuditAssignment, ISMSGovernanceEvidenceLink,
    InternalAuditProgramCoverageLink, InternalAuditEngagementScopeLink,
    InternalAuditCriterionResult, InternalAuditEngagement, InternalAuditFinding,
    InternalAuditProgram, ISMSObjective, Risk, StatementOfApplicabilityItem,
)
from iso_assistant.domain_config import DomainValidationError
from iso_assistant.services._isms_governance_common import audit, authorize, now_utc, require_member, add_evidence


_SCOPE_MODELS = {
    "OBJECTIVE": ISMSObjective,
    "RISK": Risk,
    "ASSET": InformationAsset,
    "CONTROL_IMPLEMENTATION": ControlImplementation,
    "SOA_ITEM": StatementOfApplicabilityItem,
}


class InternalAuditService:
    @staticmethod
    def _program(db: Session, project_id: str, program_id: str) -> InternalAuditProgram:
        row = db.query(InternalAuditProgram).filter_by(id=program_id, project_id=project_id).one_or_none()
        if row is None:
            raise DomainValidationError("Audit programme was not found in this project.")
        return row

    @staticmethod
    def _engagement(db: Session, project_id: str, engagement_id: str) -> InternalAuditEngagement:
        row = db.query(InternalAuditEngagement).filter_by(id=engagement_id, project_id=project_id).one_or_none()
        if row is None:
            raise DomainValidationError("Audit engagement was not found in this project.")
        return row

    @staticmethod
    def _scope_owners(db: Session, project_id: str, refs: list[dict[str, str]]) -> set[str]:
        owners: set[str] = set()
        owner_fields = {
            "OBJECTIVE": "owner_user_id", "RISK": "risk_owner_id", "ASSET": "owner_user_id",
            "CONTROL_IMPLEMENTATION": "owner_user_id",
        }
        for ref in refs:
            if not isinstance(ref, dict):
                raise DomainValidationError("Scope references must be objects with type and id.")
            kind, record_id = str(ref.get("type", "")).upper(), str(ref.get("id", "")).strip()
            model = _SCOPE_MODELS.get(kind)
            if model is None or not record_id:
                raise DomainValidationError("Unsupported or incomplete audit scope reference.")
            row = db.query(model).filter(model.id == record_id, model.project_id == project_id).one_or_none()
            if row is None:
                raise DomainValidationError(f"Audit scope reference {kind} was not found in this project.")
            owner = getattr(row, owner_fields.get(kind, ""), None)
            if owner:
                owners.add(str(owner))
        return owners

    @classmethod
    def create_program(cls, db: Session, context, project_id: str, *, program_code: str,
                       title: str, period_start: date, period_end: date,
                       risk_based_rationale: str, owner_user_id: str,
                       frequency: str = "ANNUAL", coverage: list[dict[str, str]] | None = None) -> InternalAuditProgram:
        trusted = authorize(db, context, project_id, Permission.MANAGE_INTERNAL_AUDITS)
        code = (program_code or "").strip().upper()
        if not code or not title.strip() or not risk_based_rationale.strip():
            raise DomainValidationError("Programme code, title and risk-based rationale are required.")
        if period_end < period_start:
            raise DomainValidationError("Programme period end cannot precede its start.")
        if frequency not in {"ANNUAL", "SEMIANNUAL", "QUARTERLY", "RISK_TRIGGERED"}:
            raise DomainValidationError("Unsupported audit programme frequency.")
        require_member(db, project_id, owner_user_id, "Programme owner")
        cls._scope_owners(db, project_id, coverage or [])
        existing = db.query(InternalAuditProgram.id).filter_by(project_id=project_id, program_code=code).first()
        if existing:
            raise DomainValidationError("An audit programme with this code already exists in the project.")
        row = InternalAuditProgram(project_id=project_id, program_code=code, title=title.strip(),
            period_start=period_start, period_end=period_end, frequency=frequency,
            risk_based_rationale=risk_based_rationale.strip(), coverage_json=json.dumps(coverage or [], sort_keys=True),
            owner_user_id=owner_user_id, created_by=trusted.user_id)
        db.add(row); db.flush()
        for ref in coverage or []:
            db.add(InternalAuditProgramCoverageLink(project_id=project_id, program_id=row.id,
                entity_type=str(ref["type"]).upper(), entity_id=str(ref["id"]),
                rationale=str(ref.get("rationale", "")), created_by=trusted.user_id))
        audit(db, project_id, AuditAction.INTERNAL_AUDIT_PROGRAM_CREATED, "InternalAuditProgram", row.id,
              trusted.user_id, current={"code": code, "period_start": str(period_start), "period_end": str(period_end)})
        db.flush()
        return row

    @classmethod
    def approve_program(cls, db: Session, context, project_id: str, program_id: str) -> InternalAuditProgram:
        trusted = authorize(db, context, project_id, Permission.APPROVE_INTERNAL_AUDIT)
        row = cls._program(db, project_id, program_id)
        if row.status != "DRAFT":
            raise DomainValidationError("Only a draft audit programme can be approved.")
        if trusted.user_id in {row.created_by, row.owner_user_id}:
            raise DomainValidationError("Programme approver must be independent of its creator and owner.")
        row.status, row.approved_by, row.approved_at = "APPROVED", trusted.user_id, now_utc()
        audit(db, project_id, AuditAction.INTERNAL_AUDIT_PROGRAM_APPROVED, "InternalAuditProgram", row.id, trusted.user_id)
        db.flush(); return row

    @classmethod
    def create_engagement(cls, db: Session, context, project_id: str, program_id: str, *,
                          engagement_code: str, title: str, audit_objective: str, scope: str,
                          criteria: str, method: str, planned_start: date, planned_end: date,
                          lead_auditor_user_id: str, scope_refs: list[dict[str, str]] | None = None) -> InternalAuditEngagement:
        trusted = authorize(db, context, project_id, Permission.MANAGE_INTERNAL_AUDITS)
        program = cls._program(db, project_id, program_id)
        if program.status != "APPROVED":
            raise DomainValidationError("An engagement requires an approved audit programme.")
        if planned_end < planned_start or planned_start < program.period_start or planned_end > program.period_end:
            raise DomainValidationError("Engagement dates must be ordered and fall within the programme period.")
        if not all(x.strip() for x in (engagement_code, title, audit_objective, scope, criteria, method)):
            raise DomainValidationError("Engagement code, title, objective, scope, criteria and method are required.")
        require_member(db, project_id, lead_auditor_user_id, "Lead auditor")
        refs = scope_refs or []
        owners = cls._scope_owners(db, project_id, refs)
        if lead_auditor_user_id in owners or lead_auditor_user_id == program.owner_user_id or lead_auditor_user_id == trusted.user_id:
            raise DomainValidationError("Lead auditor has a known ownership conflict with the audited scope or programme.")
        code = engagement_code.strip().upper()
        if db.query(InternalAuditEngagement.id).filter_by(project_id=project_id, program_id=program_id, engagement_code=code).first():
            raise DomainValidationError("An engagement with this code already exists in the programme.")
        row = InternalAuditEngagement(project_id=project_id, program_id=program_id, engagement_code=code,
            title=title.strip(), audit_objective=audit_objective.strip(), scope=scope.strip(), criteria=criteria.strip(),
            method=method.strip(), scope_refs_json=json.dumps(refs, sort_keys=True), planned_start=planned_start,
            planned_end=planned_end, lead_auditor_user_id=lead_auditor_user_id, created_by=trusted.user_id)
        db.add(row); db.flush()
        for ref in refs:
            db.add(InternalAuditEngagementScopeLink(project_id=project_id, engagement_id=row.id,
                entity_type=str(ref["type"]).upper(), entity_id=str(ref["id"]),
                rationale=str(ref.get("rationale", "")), created_by=trusted.user_id))
        assignment = InternalAuditAssignment(project_id=project_id, engagement_id=row.id,
            auditor_user_id=lead_auditor_user_id, assignment_role="LEAD", independence_status="CLEARED",
            assessed_by=trusted.user_id)
        db.add(assignment)
        audit(db, project_id, AuditAction.INTERNAL_AUDIT_ENGAGEMENT_CREATED, "InternalAuditEngagement", row.id,
              trusted.user_id, current={"program_id": program_id, "lead_auditor_user_id": lead_auditor_user_id})
        db.flush(); return row

    @classmethod
    def assign_auditor(cls, db: Session, context, project_id: str, engagement_id: str, *,
                       auditor_user_id: str, role: str = "AUDITOR") -> InternalAuditAssignment:
        trusted = authorize(db, context, project_id, Permission.MANAGE_INTERNAL_AUDITS)
        engagement = cls._engagement(db, project_id, engagement_id)
        if engagement.status not in {"DRAFT", "APPROVED"}:
            raise DomainValidationError("Auditors cannot be reassigned after fieldwork starts.")
        if role not in {"AUDITOR", "OBSERVER"}:
            raise DomainValidationError("Additional assignment role must be AUDITOR or OBSERVER; the lead is set at engagement creation.")
        require_member(db, project_id, auditor_user_id, "Auditor")
        refs = json.loads(engagement.scope_refs_json or "[]")
        owners = cls._scope_owners(db, project_id, refs)
        conflict = auditor_user_id in owners or auditor_user_id == engagement.created_by
        if conflict:
            raise DomainValidationError("Auditor independence conflict: the auditor owns or created part of the audited scope.")
        if db.query(InternalAuditAssignment.id).filter_by(project_id=project_id, engagement_id=engagement_id, auditor_user_id=auditor_user_id).first():
            raise DomainValidationError("This auditor is already assigned to the engagement.")
        row = InternalAuditAssignment(project_id=project_id, engagement_id=engagement_id,
            auditor_user_id=auditor_user_id, assignment_role=role, independence_status="CLEARED",
            assessed_by=trusted.user_id)
        db.add(row); db.flush()
        audit(db, project_id, AuditAction.INTERNAL_AUDIT_ASSIGNMENT_CREATED, "InternalAuditAssignment", row.id,
              trusted.user_id, current={"engagement_id": engagement_id, "auditor_user_id": auditor_user_id, "independence": "CLEARED"})
        db.flush(); return row

    @classmethod
    def approve_engagement(cls, db: Session, context, project_id: str, engagement_id: str) -> InternalAuditEngagement:
        trusted = authorize(db, context, project_id, Permission.APPROVE_INTERNAL_AUDIT)
        row = cls._engagement(db, project_id, engagement_id)
        if row.status != "DRAFT":
            raise DomainValidationError("Only a draft engagement can be approved.")
        if trusted.user_id == row.created_by:
            raise DomainValidationError("Engagement approver must be independent of its creator.")
        assignments = db.query(InternalAuditAssignment).filter_by(project_id=project_id, engagement_id=row.id).all()
        if not assignments or not any(a.assignment_role == "LEAD" and a.independence_status == "CLEARED" for a in assignments):
            raise DomainValidationError("A cleared lead auditor assignment is required.")
        if any(a.independence_status != "CLEARED" for a in assignments):
            raise DomainValidationError("Every assigned auditor must have a cleared independence assessment.")
        if any(a.auditor_user_id == trusted.user_id for a in assignments):
            raise DomainValidationError("Engagement approver must not be a member of the audit team.")
        row.status, row.approved_by, row.approved_at = "APPROVED", trusted.user_id, now_utc()
        audit(db, project_id, AuditAction.INTERNAL_AUDIT_ENGAGEMENT_APPROVED, "InternalAuditEngagement", row.id, trusted.user_id)
        db.flush(); return row

    @classmethod
    def start_engagement(cls, db: Session, context, project_id: str, engagement_id: str) -> InternalAuditEngagement:
        trusted = authorize(db, context, project_id, Permission.CONDUCT_INTERNAL_AUDIT)
        row = cls._engagement(db, project_id, engagement_id)
        if row.status != "APPROVED":
            raise DomainValidationError("Only an approved engagement can start.")
        assignment = db.query(InternalAuditAssignment.id).filter_by(
            project_id=project_id, engagement_id=row.id, auditor_user_id=trusted.user_id,
            independence_status="CLEARED").first()
        if assignment is None:
            raise DomainValidationError("Only an independently cleared assigned auditor can start fieldwork.")
        row.status, row.actual_start = "IN_PROGRESS", date.today()
        audit(db, project_id, AuditAction.INTERNAL_AUDIT_ENGAGEMENT_STARTED, "InternalAuditEngagement", row.id,
              trusted.user_id, comment="Fieldwork started")
        db.flush(); return row

    @classmethod
    def record_criterion(cls, db: Session, context, project_id: str, engagement_id: str, *,
                         criterion_code: str, criterion_title: str, result: str, rationale: str,
                         evidence_refs: list[dict[str, str]] | None = None) -> InternalAuditCriterionResult:
        trusted = authorize(db, context, project_id, Permission.CONDUCT_INTERNAL_AUDIT)
        engagement = cls._engagement(db, project_id, engagement_id)
        if engagement.status != "IN_PROGRESS":
            raise DomainValidationError("Criterion results can only be recorded during fieldwork.")
        assigned = db.query(InternalAuditAssignment.id).filter_by(project_id=project_id,
            engagement_id=engagement_id, auditor_user_id=trusted.user_id,
            independence_status="CLEARED").filter(InternalAuditAssignment.assignment_role != "OBSERVER").first()
        if assigned is None:
            raise DomainValidationError("Only a cleared auditor assigned to this engagement can record results.")
        if result not in {"PASS", "FAIL", "PARTIAL", "NOT_APPLICABLE"}:
            raise DomainValidationError("Unsupported criterion result.")
        if not criterion_code.strip() or not criterion_title.strip() or not rationale.strip():
            raise DomainValidationError("Criterion code, title and rationale are required.")
        existing = db.query(InternalAuditCriterionResult.id).filter_by(project_id=project_id,
            engagement_id=engagement_id, criterion_code=criterion_code.strip()).first()
        if existing:
            raise DomainValidationError("A criterion result is append-only; record each criterion once per engagement.")
        row = InternalAuditCriterionResult(project_id=project_id, engagement_id=engagement_id,
            criterion_code=criterion_code.strip(), criterion_title=criterion_title.strip(),
            result=result, rationale=rationale.strip(), recorded_by=trusted.user_id)
        db.add(row)
        row.evidence_refs_json = json.dumps(evidence_refs or [], sort_keys=True)
        db.flush()
        add_evidence(db, project_id, "AUDIT_CRITERION", row.id, evidence_refs or [], trusted.user_id, ISMSGovernanceEvidenceLink)
        audit(db, project_id, AuditAction.INTERNAL_AUDIT_CRITERION_RECORDED, "InternalAuditCriterionResult", row.id,
              trusted.user_id, current={"criterion_code": row.criterion_code, "result": result})
        db.flush(); return row

    @classmethod
    def create_finding(cls, db: Session, context, project_id: str, engagement_id: str, *,
                       finding_code: str, finding_type: str, description: str,
                       objective_evidence: str, requirement_reference: str = "",
                       criterion_code: str = "", severity: str = "MEDIUM",
                       evidence_refs: list[dict[str, str]] | None = None) -> InternalAuditFinding:
        trusted = authorize(db, context, project_id, Permission.CONDUCT_INTERNAL_AUDIT)
        engagement = cls._engagement(db, project_id, engagement_id)
        if engagement.status != "IN_PROGRESS":
            raise DomainValidationError("Findings can only be recorded during fieldwork.")
        if db.query(InternalAuditAssignment.id).filter_by(project_id=project_id,
            engagement_id=engagement_id, auditor_user_id=trusted.user_id,
            independence_status="CLEARED").filter(InternalAuditAssignment.assignment_role != "OBSERVER").first() is None:
            raise DomainValidationError("Only a cleared assigned auditor can record a finding.")
        if finding_type not in {"NONCONFORMITY", "OBSERVATION", "IMPROVEMENT_OPPORTUNITY"} or severity not in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}:
            raise DomainValidationError("Invalid finding type or severity.")
        if not all(x.strip() for x in (finding_code, description, objective_evidence)):
            raise DomainValidationError("Finding code, description and objective evidence are required.")
        code = finding_code.strip().upper()
        if db.query(InternalAuditFinding.id).filter_by(project_id=project_id, engagement_id=engagement_id, finding_code=code).first():
            raise DomainValidationError("This finding code already exists in the engagement.")
        row = InternalAuditFinding(project_id=project_id, engagement_id=engagement_id,
            finding_code=code, finding_type=finding_type, severity=severity,
            criterion_code=criterion_code.strip(), requirement_reference=requirement_reference.strip(),
            description=description.strip(), objective_evidence=objective_evidence.strip(), created_by=trusted.user_id)
        db.add(row); db.flush()
        add_evidence(db, project_id, "AUDIT_FINDING", row.id, evidence_refs or [], trusted.user_id, ISMSGovernanceEvidenceLink)
        audit(db, project_id, AuditAction.INTERNAL_AUDIT_FINDING_CREATED, "InternalAuditFinding", row.id,
              trusted.user_id, current={"finding_code": row.finding_code, "type": finding_type, "severity": severity})
        db.flush(); return row

    @classmethod
    def complete_report(cls, db: Session, context, project_id: str, engagement_id: str) -> InternalAuditEngagement:
        trusted = authorize(db, context, project_id, Permission.APPROVE_INTERNAL_AUDIT)
        row = cls._engagement(db, project_id, engagement_id)
        if row.status not in {"IN_PROGRESS", "REPORT_DRAFT"}:
            raise DomainValidationError("Only an in-progress engagement can be completed.")
        if trusted.user_id == row.created_by:
            raise DomainValidationError("Audit report reviewer must be independent of the engagement creator.")
        team_ids = {a.auditor_user_id for a in db.query(InternalAuditAssignment).filter_by(project_id=project_id, engagement_id=row.id).all()}
        if trusted.user_id in team_ids:
            raise DomainValidationError("Audit report reviewer must not be a member of the audit team.")
        criteria = db.query(InternalAuditCriterionResult).filter_by(project_id=project_id, engagement_id=row.id).order_by(InternalAuditCriterionResult.criterion_code).all()
        findings = db.query(InternalAuditFinding).filter_by(project_id=project_id, engagement_id=row.id).order_by(InternalAuditFinding.finding_code).all()
        if not criteria:
            raise DomainValidationError("At least one criterion result is required before report completion.")
        if any(c.recorded_by == trusted.user_id for c in criteria) or any(f.created_by == trusted.user_id for f in findings):
            raise DomainValidationError("Audit report reviewer must be independent of the people who recorded audit work.")
        payload = {"schema_version": 1, "engagement_id": row.id, "engagement_code": row.engagement_code,
            "scope": row.scope, "criteria": row.criteria, "method": row.method,
            "results": [{"code": x.criterion_code, "title": x.criterion_title, "result": x.result,
                         "rationale": x.rationale, "recorded_by": x.recorded_by} for x in criteria],
            "findings": [{"id": x.id, "code": x.finding_code, "type": x.finding_type,
                          "severity": x.severity, "description": x.description,
                          "evidence": x.objective_evidence, "status": x.status} for x in findings]}
        row.report_version += 1
        row.report_snapshot_json = json.dumps(payload, sort_keys=True)
        row.status, row.actual_end, row.completed_at = "COMPLETED", date.today(), now_utc()
        audit(db, project_id, AuditAction.INTERNAL_AUDIT_REPORT_COMPLETED, "InternalAuditEngagement", row.id,
              trusted.user_id, current={"report_version": row.report_version, "criterion_count": len(criteria), "finding_count": len(findings)})
        db.flush(); return row

    @classmethod
    def list_programs(cls, db: Session, context, project_id: str) -> list[InternalAuditProgram]:
        authorize(db, context, project_id, Permission.VIEW_PROJECT)
        return db.query(InternalAuditProgram).filter_by(project_id=project_id).order_by(InternalAuditProgram.period_start.desc()).all()

    @classmethod
    def list_engagements(cls, db: Session, context, project_id: str) -> list[InternalAuditEngagement]:
        authorize(db, context, project_id, Permission.VIEW_PROJECT)
        return db.query(InternalAuditEngagement).filter_by(project_id=project_id).order_by(InternalAuditEngagement.planned_start.desc()).all()
    @classmethod
    def list_findings(cls, db: Session, context, project_id: str, *,
                      engagement_id: str | None = None) -> list[InternalAuditFinding]:
        authorize(db, context, project_id, Permission.VIEW_PROJECT)
        query = db.query(InternalAuditFinding).filter_by(project_id=project_id)
        if engagement_id:
            query = query.filter(InternalAuditFinding.engagement_id == engagement_id)
        return query.order_by(InternalAuditFinding.created_at.desc()).all()
    @classmethod
    def disposition_finding(cls, db: Session, context, project_id: str, finding_id: str, *,
                            disposition: str, close: bool = False) -> InternalAuditFinding:
        trusted = authorize(db, context, project_id, Permission.APPROVE_INTERNAL_AUDIT)
        row = db.query(InternalAuditFinding).filter_by(id=finding_id, project_id=project_id).one_or_none()
        if row is None:
            raise DomainValidationError("Audit finding was not found in this project.")
        engagement = cls._engagement(db, project_id, row.engagement_id)
        if trusted.user_id in {row.created_by, engagement.created_by, engagement.lead_auditor_user_id}:
            raise DomainValidationError("Finding disposition reviewer must be independent of the finding author and audit lead.")
        if row.finding_type == "NONCONFORMITY":
            raise DomainValidationError("A nonconformity finding must be linked to a nonconformity record, not closed by disposition.")
        if row.status not in {"OPEN", "DISPOSITIONED"} or not disposition.strip():
            raise DomainValidationError("An open finding and a documented disposition are required.")
        row.disposition = disposition.strip()
        row.status = "CLOSED" if close else "DISPOSITIONED"
        action = AuditAction.INTERNAL_AUDIT_FINDING_CLOSED if close else AuditAction.INTERNAL_AUDIT_FINDING_DISPOSITIONED
        audit(db, project_id, action, "InternalAuditFinding", row.id, trusted.user_id,
              current={"status": row.status, "disposition": row.disposition})
        db.flush(); return row
