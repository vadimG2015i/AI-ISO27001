"""Management review preparation, immutable input snapshots and decision tracking."""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, time

from sqlalchemy.orm import Session

from iso_assistant.constants import AuditAction, Permission
from iso_assistant.db.models import (
    ISMSCorrectiveAction, ISMSNonconformity, ISMSObjective, ISMSObjectiveMeasurement,
    AssessmentSnapshot, ControlEffectivenessReview, InternalAuditEngagement, InternalAuditFinding, ManagementReview,
    ManagementReviewDecision, ManagementReviewDecisionLink, ManagementReviewSnapshot,
    Risk, SoAVersion,
)
from iso_assistant.domain_config import DomainValidationError
from iso_assistant.services._isms_governance_common import audit, authorize, now_utc, require_member


class ManagementReviewService:
    SNAPSHOT_SCHEMA_VERSION = 1

    @staticmethod
    def _review(db: Session, project_id: str, review_id: str) -> ManagementReview:
        row = db.query(ManagementReview).filter_by(id=review_id, project_id=project_id).one_or_none()
        if row is None:
            raise DomainValidationError("Management review was not found in this project.")
        return row

    @staticmethod
    def _source_payload(db: Session, project_id: str, period_start: date, period_end: date) -> tuple[dict, list[str]]:
        objectives = db.query(ISMSObjective).filter(ISMSObjective.project_id == project_id).all()
        audits = db.query(InternalAuditEngagement).filter(
            InternalAuditEngagement.project_id == project_id,
            InternalAuditEngagement.planned_start <= period_end,
            InternalAuditEngagement.planned_end >= period_start,
        ).all()
        findings = db.query(InternalAuditFinding).filter(
            InternalAuditFinding.project_id == project_id,
            InternalAuditFinding.created_at >= datetime.combine(period_start, time.min),
            InternalAuditFinding.created_at <= datetime.combine(period_end, time.max),
        ).all()
        nonconformities = db.query(ISMSNonconformity).filter(
            ISMSNonconformity.project_id == project_id,
            ISMSNonconformity.detected_at >= datetime.combine(period_start, time.min),
            ISMSNonconformity.detected_at <= datetime.combine(period_end, time.max),
        ).all()
        actions = db.query(ISMSCorrectiveAction).filter_by(project_id=project_id).all()
        risks = db.query(Risk).filter_by(project_id=project_id).all()
        soa_versions = db.query(SoAVersion).filter_by(project_id=project_id).order_by(SoAVersion.version_number.desc()).all()
        effectiveness_reviews = db.query(ControlEffectivenessReview).filter(
            ControlEffectivenessReview.project_id == project_id,
            ControlEffectivenessReview.reviewed_at >= datetime.combine(period_start, time.min),
            ControlEffectivenessReview.reviewed_at <= datetime.combine(period_end, time.max),
        ).all()
        assessment_snapshots = db.query(AssessmentSnapshot).filter(
            AssessmentSnapshot.project_id == project_id,
            AssessmentSnapshot.created_at >= datetime.combine(period_start, time.min),
            AssessmentSnapshot.created_at <= datetime.combine(period_end, time.max),
        ).all()
        measurements = db.query(ISMSObjectiveMeasurement).filter(
            ISMSObjectiveMeasurement.project_id == project_id,
            ISMSObjectiveMeasurement.period_start <= period_end,
            ISMSObjectiveMeasurement.period_end >= period_start,
        ).all()

        def stamp(row):
            value = getattr(row, "updated_at", None) or getattr(row, "created_at", None) or getattr(row, "detected_at", None)
            return value.isoformat() if value else None

        payload = {
            "schema_version": ManagementReviewService.SNAPSHOT_SCHEMA_VERSION,
            "period": {"start": period_start.isoformat(), "end": period_end.isoformat()},
            "objectives": [{"id": r.id, "code": r.objective_code, "status": r.status,
                            "revision": r.revision_number, "updated_at": stamp(r)} for r in objectives],
            "measurements": [{"id": r.id, "objective_id": r.objective_id, "metric_id": r.metric_id,
                              "value": r.measured_value, "period_start": r.period_start.isoformat(),
                              "period_end": r.period_end.isoformat(), "verified": bool(r.verified_at),
                              "updated_at": stamp(r)} for r in measurements],
            "audits": [{"id": r.id, "code": r.engagement_code, "status": r.status,
                        "report_version": r.report_version, "updated_at": stamp(r)} for r in audits],
            "audit_findings": [{"id": r.id, "code": r.finding_code, "type": r.finding_type,
                                "status": r.status, "updated_at": stamp(r)} for r in findings],
            "nonconformities": [{"id": r.id, "code": r.nonconformity_code, "status": r.status,
                                 "severity": r.severity, "updated_at": stamp(r)} for r in nonconformities],
            "corrective_actions": [{"id": r.id, "code": r.action_code, "status": r.status,
                                    "due_date": r.due_date.isoformat(), "updated_at": stamp(r)} for r in actions],
            "risks": [{"id": r.id, "title": r.title, "level": r.current_risk_level or r.inherent_risk_level,
                       "status": r.treatment_status, "updated_at": stamp(r)} for r in risks],
            "soa_versions": [{"id": r.id, "version": r.version_number, "status": r.workflow_status,
                              "fingerprint": r.fingerprint, "updated_at": stamp(r)} for r in soa_versions[:1]],
            "control_effectiveness_reviews": [{"id": r.id, "control_id": r.control_id, "result": r.result,
                                                "reviewed_at": r.reviewed_at.isoformat(), "follow_up_required": r.follow_up_required}
                                               for r in effectiveness_reviews],
            "assessment_snapshots": [{"id": r.id, "control_id": r.control_id, "version": r.snapshot_version,
                                       "status": r.status, "approval_status": r.approval_status,
                                       "created_at": stamp(r)} for r in assessment_snapshots],
        }
        missing = []
        for key in ("objectives", "audits", "risks", "soa_versions", "control_effectiveness_reviews", "assessment_snapshots"):
            if not payload[key]:
                missing.append(key)
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
        return payload, missing

    @classmethod
    def _fingerprint(cls, db: Session, review: ManagementReview) -> tuple[str, dict, list[str]]:
        payload, missing = cls._source_payload(db, review.project_id, review.period_start, review.period_end)
        payload["review"] = {"code": review.review_code, "version": review.version_number, "scope": review.scope}
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()
        return hashlib.sha256(encoded).hexdigest(), payload, missing

    @classmethod
    def create_review(cls, db: Session, context, project_id: str, *, review_code: str,
                      period_start: date, period_end: date, scope: str,
                      chair_user_id: str, supersedes_review_id: str | None = None) -> ManagementReview:
        trusted = authorize(db, context, project_id, Permission.PREPARE_MANAGEMENT_REVIEW)
        code = (review_code or "").strip().upper()
        if not code or not scope.strip() or period_end < period_start:
            raise DomainValidationError("Review code and scope are required; the review period must be valid.")
        require_member(db, project_id, chair_user_id, "Management-review chair")
        version = 1
        old = None
        if supersedes_review_id:
            old = cls._review(db, project_id, supersedes_review_id)
            if old.status != "APPROVED" or old.review_code != code:
                raise DomainValidationError("Only an approved review with the same code can be superseded.")
            version = old.version_number + 1
            old.status = "SUPERSEDED"
        elif db.query(ManagementReview.id).filter_by(project_id=project_id, review_code=code).first():
            raise DomainValidationError("This review code already exists; create a superseding version explicitly.")
        row = ManagementReview(project_id=project_id, review_code=code, version_number=version,
            period_start=period_start, period_end=period_end, scope=scope.strip(),
            chair_user_id=chair_user_id, supersedes_review_id=supersedes_review_id,
            created_by=trusted.user_id)
        db.add(row); db.flush()
        audit(db, project_id, AuditAction.MANAGEMENT_REVIEW_CREATED, "ManagementReview", row.id,
              trusted.user_id, current={"code": code, "version": version, "period_start": str(period_start), "period_end": str(period_end)})
        db.flush(); return row

    @classmethod
    def prepare_snapshot(cls, db: Session, context, project_id: str, review_id: str) -> ManagementReviewSnapshot:
        trusted = authorize(db, context, project_id, Permission.PREPARE_MANAGEMENT_REVIEW)
        review = cls._review(db, project_id, review_id)
        if review.status not in {"DRAFT", "PREPARED"}:
            raise DomainValidationError("A snapshot can only be prepared for a draft or prepared review.")
        fingerprint, payload, missing = cls._fingerprint(db, review)
        current = db.query(ManagementReviewSnapshot).filter_by(project_id=project_id, review_id=review_id).order_by(ManagementReviewSnapshot.snapshot_version.desc()).first()
        version = (current.snapshot_version + 1) if current else 1
        review.completeness_acknowledged_by = None
        review.completeness_acknowledged_at = None
        row = ManagementReviewSnapshot(project_id=project_id, review_id=review_id,
            snapshot_version=version, schema_version=cls.SNAPSHOT_SCHEMA_VERSION,
            source_fingerprint=fingerprint, payload_json=json.dumps(payload, sort_keys=True),
            completeness_status="COMPLETE" if not missing else "PARTIAL",
            missing_inputs_json=json.dumps(missing), created_by=trusted.user_id)
        db.add(row); review.status = "PREPARED"; db.flush()
        audit(db, project_id, AuditAction.MANAGEMENT_REVIEW_SNAPSHOT_CAPTURED, "ManagementReviewSnapshot", row.id,
              trusted.user_id, current={"review_id": review_id, "version": version,
                                        "completeness": row.completeness_status, "missing_inputs": missing})
        db.flush(); return row

    @classmethod
    def snapshot_is_current(cls, db: Session, review: ManagementReview) -> bool:
        latest = db.query(ManagementReviewSnapshot).filter_by(project_id=review.project_id, review_id=review.id).order_by(ManagementReviewSnapshot.snapshot_version.desc()).first()
        if latest is None:
            return False
        fingerprint, _, _ = cls._fingerprint(db, review)
        return fingerprint == latest.source_fingerprint

    @classmethod
    def hold_review(cls, db: Session, context, project_id: str, review_id: str, *,
                    meeting_date, attendees: list[str], minutes: str) -> ManagementReview:
        trusted = authorize(db, context, project_id, Permission.PREPARE_MANAGEMENT_REVIEW)
        row = cls._review(db, project_id, review_id)
        if row.status != "PREPARED":
            raise DomainValidationError("A prepared review is required before the meeting can be marked held.")
        if not cls.snapshot_is_current(db, row):
            raise DomainValidationError("Management-review inputs changed after snapshot capture; refresh the snapshot.")
        if meeting_date is None or not minutes.strip() or not attendees:
            raise DomainValidationError("Meeting date, attendees and retained minutes are required.")
        row.meeting_date, row.attendees_json, row.minutes = meeting_date, json.dumps(attendees), minutes.strip()
        row.status = "HELD"
        audit(db, project_id, AuditAction.MANAGEMENT_REVIEW_HELD, "ManagementReview", row.id,
              trusted.user_id, current={"meeting_date": str(meeting_date), "attendee_count": len(attendees)})
        db.flush(); return row

    @classmethod
    def add_decision(cls, db: Session, context, project_id: str, review_id: str, *,
                     category: str, description: str, rationale: str,
                     owner_user_id: str, due_date: date) -> ManagementReviewDecision:
        trusted = authorize(db, context, project_id, Permission.PREPARE_MANAGEMENT_REVIEW)
        review = cls._review(db, project_id, review_id)
        if review.status != "HELD":
            raise DomainValidationError("Management-review decisions can only be recorded for a held review.")
        allowed = {"SUITABILITY", "ADEQUACY", "EFFECTIVENESS", "CHANGE", "RESOURCE", "IMPROVEMENT", "RISK", "OTHER"}
        if category not in allowed or not description.strip() or not rationale.strip():
            raise DomainValidationError("Decision category, description and rationale are required.")
        if due_date is None:
            raise DomainValidationError("Every management-review decision/action requires a due date.")
        require_member(db, project_id, owner_user_id, "Decision owner")
        row = ManagementReviewDecision(project_id=project_id, review_id=review_id,
            category=category, description=description.strip(), rationale=rationale.strip(),
            owner_user_id=owner_user_id, due_date=due_date, created_by=trusted.user_id)
        db.add(row); db.flush()
        audit(db, project_id, AuditAction.MANAGEMENT_REVIEW_DECISION_CREATED, "ManagementReviewDecision", row.id,
              trusted.user_id, current={"review_id": review_id, "category": category, "owner_user_id": owner_user_id, "due_date": str(due_date)})
        db.flush(); return row

    @classmethod
    def approve_review(cls, db: Session, context, project_id: str, review_id: str, *,
                       acknowledge_partial: bool = False) -> ManagementReview:
        trusted = authorize(db, context, project_id, Permission.APPROVE_MANAGEMENT_REVIEW)
        row = cls._review(db, project_id, review_id)
        if row.status != "HELD":
            raise DomainValidationError("Only a held management review can be approved.")
        if trusted.user_id in {row.created_by, row.chair_user_id}:
            raise DomainValidationError("Management-review approver must be independent of its creator and chair.")
        if not row.meeting_date or not row.minutes.strip() or not json.loads(row.attendees_json or "[]"):
            raise DomainValidationError("Meeting metadata and minutes must be retained before approval.")
        if not cls.snapshot_is_current(db, row):
            raise DomainValidationError("Management-review snapshot is stale; refresh and reconfirm the review.")
        latest_snapshot = db.query(ManagementReviewSnapshot).filter_by(project_id=project_id, review_id=review_id).order_by(ManagementReviewSnapshot.snapshot_version.desc()).first()
        if latest_snapshot and latest_snapshot.completeness_status == "PARTIAL":
            if not acknowledge_partial:
                raise DomainValidationError("Snapshot has missing inputs; explicitly acknowledge the limitations before approval.")
            row.completeness_acknowledged_by, row.completeness_acknowledged_at = trusted.user_id, now_utc()
        decisions = db.query(ManagementReviewDecision.id).filter_by(project_id=project_id, review_id=review_id).all()
        if not decisions:
            raise DomainValidationError("At least one attributable management-review decision/action is required.")
        row.status, row.approved_by, row.approved_at = "APPROVED", trusted.user_id, now_utc()
        audit(db, project_id, AuditAction.MANAGEMENT_REVIEW_APPROVED, "ManagementReview", row.id,
              trusted.user_id, comment=("Partial input limitations explicitly acknowledged." if row.completeness_acknowledged_by else ""),
              current={"approved_at": row.approved_at.isoformat(), "snapshot_current": True,
                       "partial_inputs_acknowledged": bool(row.completeness_acknowledged_by)})
        db.flush(); return row

    @classmethod
    def link_decision(cls, db: Session, context, project_id: str, decision_id: str, *,
                      entity_type: str, entity_id: str, relationship: str = "ADDRESSES",
                      rationale: str = "") -> ManagementReviewDecisionLink:
        trusted = authorize(db, context, project_id, Permission.PREPARE_MANAGEMENT_REVIEW)
        decision = db.query(ManagementReviewDecision).filter_by(id=decision_id, project_id=project_id).one_or_none()
        if decision is None:
            raise DomainValidationError("Management-review decision was not found in this project.")
        review = cls._review(db, project_id, decision.review_id)
        if review.status != "HELD":
            raise DomainValidationError("Decision traceability can only be changed before review approval.")
        targets = {
            "OBJECTIVE": ISMSObjective, "RISK": Risk, "AUDIT_ENGAGEMENT": InternalAuditEngagement,
            "NONCONFORMITY": ISMSNonconformity, "CORRECTIVE_ACTION": ISMSCorrectiveAction,
        }
        model = targets.get(entity_type)
        if model is None or relationship not in {"ADDRESSES", "TRACKS", "REQUIRES"}:
            raise DomainValidationError("Unsupported decision source type or relationship.")
        source = db.query(model.id).filter(model.id == entity_id, model.project_id == project_id).first()
        if source is None:
            raise DomainValidationError("Decision source record was not found in this project.")
        if db.query(ManagementReviewDecisionLink.id).filter_by(project_id=project_id, decision_id=decision_id,
                entity_type=entity_type, entity_id=entity_id).first():
            raise DomainValidationError("This source record is already linked to the decision.")
        row = ManagementReviewDecisionLink(project_id=project_id, decision_id=decision_id,
            entity_type=entity_type, entity_id=entity_id, relationship=relationship,
            rationale=rationale.strip(), created_by=trusted.user_id)
        db.add(row); db.flush()
        audit(db, project_id, AuditAction.MANAGEMENT_REVIEW_DECISION_LINKED, "ManagementReviewDecisionLink", row.id,
              trusted.user_id, current={"decision_id": decision_id, "entity_type": entity_type,
                                       "entity_id": entity_id, "relationship": relationship})
        db.flush(); return row

    @classmethod
    def update_decision_status(cls, db: Session, context, project_id: str, decision_id: str, *, status: str) -> ManagementReviewDecision:
        trusted = authorize(db, context, project_id, Permission.PREPARE_MANAGEMENT_REVIEW)
        row = db.query(ManagementReviewDecision).filter_by(id=decision_id, project_id=project_id).one_or_none()
        if row is None:
            raise DomainValidationError("Management-review decision was not found in this project.")
        if status not in {"OPEN", "IN_PROGRESS", "COMPLETED", "CANCELLED"}:
            raise DomainValidationError("Unsupported decision status.")
        if trusted.user_id != row.owner_user_id and not trusted.has_permission(Permission.ADMIN_CONFIG):
            raise DomainValidationError("Only the assigned decision owner or an administrator can update its status.")
        row.status = status
        if status == "COMPLETED":
            row.completed_by, row.completed_at = trusted.user_id, now_utc()
        else:
            row.completed_by, row.completed_at = None, None
        audit(db, project_id, AuditAction.MANAGEMENT_REVIEW_DECISION_UPDATED, "ManagementReviewDecision", row.id,
              trusted.user_id, current={"status": status})
        db.flush(); return row

    @classmethod
    def list_reviews(cls, db: Session, context, project_id: str) -> list[ManagementReview]:
        authorize(db, context, project_id, Permission.VIEW_PROJECT)
        return db.query(ManagementReview).filter_by(project_id=project_id).order_by(ManagementReview.period_end.desc(), ManagementReview.version_number.desc()).all()

    @classmethod
    def list_decisions(cls, db: Session, context, project_id: str, review_id: str | None = None) -> list[ManagementReviewDecision]:
        authorize(db, context, project_id, Permission.VIEW_PROJECT)
        query = db.query(ManagementReviewDecision).filter_by(project_id=project_id)
        if review_id:
            query = query.filter(ManagementReviewDecision.review_id == review_id)
        return query.order_by(ManagementReviewDecision.due_date.asc()).all()
