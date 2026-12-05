"""Evidence-based ISO 27001 control assessment engine (Task 7.3.1).

The engine is deliberately deterministic and conservative. It does not treat a
document, a proposed link, or an AI sentence as proof of conformity. A positive
assessment requires accepted passage evidence whose source is still current and
whose control link is accepted. Legacy document links are reported separately and
never counted as passage-level confirmation.

AI may create a draft through :class:`GapAnalysisService`; this service can then
freeze the draft into an immutable snapshot. Human approval creates a new
snapshot version and never rewrites history.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from iso_assistant.constants import (
    AuditAction,
    ComplianceStatus,
    Permission,
    ReviewStatus,
)
from iso_assistant.db.models import (
    AssessmentSnapshot,
    ControlEvidenceLink,
    DocumentPassage,
    Finding,
    GapAssessment,
    ISOControl,
    PassageEvidence,
    PassageEvidenceControlLink,
    Project,
    StatementOfApplicabilityItem,
)
from iso_assistant.domain_config import (
    DomainValidationError,
    UserContext,
    require_trusted_context,
)
from iso_assistant.security.audit_logger import AuditLogger
from iso_assistant.services.passage_evidence_service import (
    SOURCE_CURRENT,
    STATUS_ACCEPTED,
    STATUS_REJECTED,
    PassageEvidenceService,
)
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

SCHEMA_VERSION = "1.0"
ALGORITHM_VERSION = "evidence-first-1.0"
CRITERIA_SOURCE = "INTERNAL_NON_NORMATIVE_HEURISTIC"
APPROVAL_PENDING = "PENDING_HUMAN"
APPROVAL_APPROVED = "APPROVED_HUMAN"
APPROVAL_REJECTED = "REJECTED_HUMAN"


class AssessmentSnapshotView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    snapshot_id: str
    project_id: str
    control_id: str
    control_title: str | None
    snapshot_version: int
    schema_version: str
    algorithm_version: str
    status: str
    rationale: str
    evidence_fingerprint: str
    evidence_count: int
    accepted_evidence_count: int
    proposed_link_count: int
    rejected_link_count: int
    stale_source_count: int
    missing_source_count: int
    finding_ids: list[str]
    approval_status: str
    approved_by: str | None
    approved_at: datetime | None
    approval_notes: str | None
    created_by: str
    created_at: datetime
    supersedes_snapshot_id: str | None
    is_stale: bool


class ComplianceAssessmentService:
    """Coordinate evidence validation, snapshots and human approval."""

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
    def _findings_for_control(
        db: Session, project_id: str, control_id: str
    ) -> list[Finding]:
        rows = (
            db.query(Finding)
            .filter(Finding.project_id == project_id)
            .order_by(Finding.created_at.asc(), Finding.id.asc())
            .all()
        )
        return [
            row
            for row in rows
            if control_id in ComplianceAssessmentService._refs(row.requirement_refs)
        ]

    @staticmethod
    def _evidence_records(
        db: Session, project_id: str, control_id: str
    ) -> list[dict[str, Any]]:
        rows = (
            db.query(PassageEvidence, PassageEvidenceControlLink)
            .join(
                PassageEvidenceControlLink,
                PassageEvidenceControlLink.passage_evidence_id == PassageEvidence.id,
            )
            .filter(
                PassageEvidence.project_id == project_id,
                PassageEvidenceControlLink.project_id == project_id,
                PassageEvidenceControlLink.control_id == control_id,
            )
            .order_by(PassageEvidence.created_at.asc(), PassageEvidence.id.asc())
            .all()
        )
        records: list[dict[str, Any]] = []
        for evidence, link in rows:
            passage = (
                db.query(DocumentPassage)
                .filter(
                    DocumentPassage.id == evidence.passage_id,
                    DocumentPassage.project_id == project_id,
                )
                .first()
                if evidence.passage_id
                else None
            )
            source_status = PassageEvidenceService.source_status(evidence, passage)
            content_verified = bool(
                passage is not None
                and passage.content_hash == evidence.content_hash
                and passage.text == evidence.source_quote
                and passage.start_offset == evidence.start_offset
                and passage.end_offset == evidence.end_offset
            )
            accepted_current = bool(
                evidence.status == STATUS_ACCEPTED
                and link.review_status == STATUS_ACCEPTED
                and source_status == SOURCE_CURRENT
                and content_verified
            )
            records.append(
                {
                    "evidence_id": evidence.id,
                    "document_id": evidence.document_id,
                    "passage_id": evidence.passage_id,
                    "passage_key": evidence.passage_key,
                    "section_key": evidence.section_key,
                    "content_hash": evidence.content_hash,
                    "evidence_status": evidence.status,
                    "link_status": link.review_status,
                    "source_status": source_status,
                    "content_verified": content_verified,
                    "accepted_current": accepted_current,
                    "origin": evidence.origin,
                }
            )
        return records

    @staticmethod
    def _legacy_records(
        db: Session, project_id: str, control_id: str
    ) -> list[dict[str, Any]]:
        rows = (
            db.query(ControlEvidenceLink)
            .filter(
                ControlEvidenceLink.project_id == project_id,
                ControlEvidenceLink.control_id == control_id,
            )
            .order_by(ControlEvidenceLink.created_at.asc(), ControlEvidenceLink.id.asc())
            .all()
        )
        return [
            {
                "link_id": row.id,
                "document_id": row.evidence_id,
                "link_status": row.review_status,
                "source_status": "LEGACY",
            }
            for row in rows
        ]

    @staticmethod
    def compute_evidence_fingerprint(
        db: Session, project_id: str, control_id: str
    ) -> str:
        evidence = ComplianceAssessmentService._evidence_records(db, project_id, control_id)
        legacy = ComplianceAssessmentService._legacy_records(db, project_id, control_id)
        findings = ComplianceAssessmentService._findings_for_control(db, project_id, control_id)
        payload = {
            "algorithm_version": ALGORITHM_VERSION,
            "criteria_source": CRITERIA_SOURCE,
            "control_id": control_id,
            "passage_evidence": sorted(
                [
                    {
                        key: record[key]
                        for key in (
                            "evidence_id",
                            "document_id",
                            "passage_id",
                            "passage_key",
                            "section_key",
                            "content_hash",
                            "evidence_status",
                            "link_status",
                            "source_status",
                            "content_verified",
                            "origin",
                        )
                    }
                    for record in evidence
                ],
                key=lambda item: (
                    item["evidence_id"],
                    item["link_status"],
                    item["source_status"],
                ),
            ),
            "legacy_evidence": sorted(
                legacy, key=lambda item: (item["document_id"], item["link_id"])
            ),
            "findings": sorted(
                [
                    {
                        "finding_id": row.id,
                        "status": row.status,
                        "analysis_id": row.analysis_id,
                    }
                    for row in findings
                ],
                key=lambda item: item["finding_id"],
            ),
        }
        canonical = json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @staticmethod
    def _derive_status(
        evidence: list[dict[str, Any]], findings: list[Finding]
    ) -> tuple[ComplianceStatus, str]:
        accepted = [r for r in evidence if r["accepted_current"]]
        accepted_findings = [f for f in findings if f.status == "ACCEPTED"]
        stale = [r for r in evidence if r["source_status"] == "STALE"]
        missing = [r for r in evidence if r["source_status"] == "MISSING"]
        proposed = [r for r in evidence if r["link_status"] == "PROPOSED"]

        if accepted and accepted_findings:
            return (
                ComplianceStatus.NON_COMPLIANT,
                "Accepted passage evidence is linked to a human-reviewed finding for "
                "this control. This is a draft non-conformity indicator and requires "
                "human approval; absence of evidence alone is never non-conformity.",
            )
        if accepted:
            return (
                ComplianceStatus.PARTIALLY_COMPLIANT,
                "Accepted, current passage evidence confirms part of the control "
                "context. Full conformity is not asserted because no verified "
                "normative criteria set is bundled with this internal heuristic.",
            )
        if evidence:
            parts = ["Evidence exists but is not accepted/current confirmation."]
            if proposed:
                parts.append(f"{len(proposed)} link(s) remain PROPOSED.")
            if stale:
                parts.append(f"{len(stale)} source(s) are STALE.")
            if missing:
                parts.append(f"{len(missing)} source(s) are MISSING.")
            return ComplianceStatus.INSUFFICIENT_EVIDENCE, " ".join(parts)
        return (
            ComplianceStatus.INFORMATION_ABSENT,
            "No passage evidence or accepted legacy document link is available. "
            "Missing information is not proof that the control is absent.",
        )

    @staticmethod
    def _next_version(db: Session, project_id: str, control_id: str) -> int:
        rows = (
            db.query(AssessmentSnapshot.snapshot_version)
            .filter(
                AssessmentSnapshot.project_id == project_id,
                AssessmentSnapshot.control_id == control_id,
            )
            .all()
        )
        return max((int(row[0]) for row in rows), default=0) + 1

    @staticmethod
    def _insert_snapshot(
        db: Session,
        *,
        project_id: str,
        control_id: str,
        status: ComplianceStatus,
        rationale: str,
        evidence_fingerprint: str,
        evidence: list[dict[str, Any]],
        findings: list[Finding],
        created_by: str,
        approval_status: str = APPROVAL_PENDING,
        approved_by: str | None = None,
        approval_notes: str | None = None,
        supersedes_snapshot_id: str | None = None,
    ) -> AssessmentSnapshot:
        last_error: IntegrityError | None = None
        for _ in range(4):
            version = ComplianceAssessmentService._next_version(db, project_id, control_id)
            snapshot = AssessmentSnapshot(
                id=str(uuid.uuid4()),
                project_id=project_id,
                control_id=control_id,
                supersedes_snapshot_id=supersedes_snapshot_id,
                snapshot_version=version,
                schema_version=SCHEMA_VERSION,
                algorithm_version=ALGORITHM_VERSION,
                status=status.value,
                rationale=rationale,
                evidence_fingerprint=evidence_fingerprint,
                evidence_provenance_json=json.dumps(evidence, sort_keys=True),
                finding_ids_json=json.dumps([f.id for f in findings]),
                criteria_json=json.dumps(
                    [
                        {
                            "source": CRITERIA_SOURCE,
                            "version": ALGORITHM_VERSION,
                            "normative": False,
                        }
                    ]
                ),
                approval_status=approval_status,
                approved_by=approved_by,
                approved_at=datetime.now(UTC) if approved_by else None,
                approval_notes=approval_notes,
                created_by=created_by,
            )
            db.add(snapshot)
            try:
                db.flush()
                return snapshot
            except IntegrityError as exc:
                last_error = exc
                db.rollback()
        raise DomainValidationError(
            "Could not allocate a unique assessment snapshot version."
        ) from last_error

    @staticmethod
    def assess_control(
        db: Session,
        project_id: str,
        control_id: str,
        user_context: UserContext | None,
        *,
        commit: bool = True,
    ) -> AssessmentSnapshotView:
        trusted = ComplianceAssessmentService._trusted(
            db, user_context, Permission.RUN_ANALYSIS, project_id
        )
        project = db.query(Project).filter(Project.id == project_id).first()
        if project is None:
            raise DomainValidationError(f"Project '{project_id}' does not exist.")
        control = db.query(ISOControl).filter(ISOControl.id == control_id).first()
        if control is None:
            raise DomainValidationError(f"Control '{control_id}' does not exist.")

        evidence = ComplianceAssessmentService._evidence_records(db, project_id, control_id)
        legacy = ComplianceAssessmentService._legacy_records(db, project_id, control_id)
        findings = ComplianceAssessmentService._findings_for_control(db, project_id, control_id)
        fingerprint = ComplianceAssessmentService.compute_evidence_fingerprint(
            db, project_id, control_id
        )
        status, rationale = ComplianceAssessmentService._derive_status(evidence, findings)
        previous = (
            db.query(AssessmentSnapshot)
            .filter(
                AssessmentSnapshot.project_id == project_id,
                AssessmentSnapshot.control_id == control_id,
            )
            .order_by(AssessmentSnapshot.snapshot_version.desc())
            .first()
        )
        snapshot = ComplianceAssessmentService._insert_snapshot(
            db,
            project_id=project_id,
            control_id=control_id,
            status=status,
            rationale=rationale,
            evidence_fingerprint=fingerprint,
            evidence=evidence,
            findings=findings,
            created_by=trusted.user_id,
            supersedes_snapshot_id=previous.id if previous else None,
        )

        assessment = (
            db.query(GapAssessment)
            .filter(
                GapAssessment.project_id == project_id,
                GapAssessment.control_id == control_id,
            )
            .first()
        )
        if assessment is None:
            assessment = GapAssessment(project_id=project_id, control_id=control_id)
            db.add(assessment)
        assessment.review_status = ReviewStatus.UNDER_REVIEW.value
        assessment.ai_status = status.value
        assessment.ai_compliance_score = 0.0
        assessment.ai_evidence_found = rationale
        assessment.ai_evidence_references = json.dumps(
            [r["evidence_id"] for r in evidence]
        )
        assessment.ai_identified_gaps = ""
        assessment.ai_missing_information = rationale
        assessment.ai_remediation_plan = (
            "Obtain accepted, current passage evidence and human approval."
        )
        assessment.ai_confidence_score = 0.0
        assessment.ai_reasoning = rationale
        assessment.ai_limitations = (
            "Internal non-normative heuristic; not an official ISO criteria set."
        )
        assessment.ai_provider = "RULE_ENGINE"
        assessment.ai_model_name = ALGORITHM_VERSION
        assessment.ai_generated_at = datetime.now(UTC)
        assessment.ai_generation_status = "SUCCESS"
        assessment.ai_schema_version = SCHEMA_VERSION

        try:
            db.flush()
            AuditLogger.log_action(
                db=db,
                project_id=project_id,
                action=AuditAction.ASSESSMENT_AI_GENERATED,
                entity_type="AssessmentSnapshot",
                entity_id=snapshot.id,
                performed_by=trusted.user_id,
                new_state={
                    "control_id": control_id,
                    "snapshot_version": snapshot.snapshot_version,
                    "status": status.value,
                    "evidence_fingerprint": fingerprint,
                    "accepted_evidence_count": sum(
                        1 for r in evidence if r["accepted_current"]
                    ),
                    "legacy_evidence_count": len(legacy),
                    "approval_status": APPROVAL_PENDING,
                },
                comment="Evidence-based assessment snapshot created for human review.",
            )
            if commit:
                db.commit()
                db.refresh(snapshot)
        except Exception:
            db.rollback()
            raise
        return ComplianceAssessmentService.get_snapshot(
            db, snapshot.id, trusted, project_id=project_id
        )

    @staticmethod
    def _validate_approval_status(
        db: Session,
        project_id: str,
        control_id: str,
        status: ComplianceStatus,
        rationale: str,
    ) -> None:
        if status == ComplianceStatus.NOT_APPLICABLE:
            soa = (
                db.query(StatementOfApplicabilityItem)
                .filter(
                    StatementOfApplicabilityItem.project_id == project_id,
                    StatementOfApplicabilityItem.control_id == control_id,
                )
                .first()
            )
            if (
                soa is None
                or soa.is_applicable is not False
                or not (soa.justification or "").strip()
                or not soa.auditor_verified
                or not soa.verified_by
                or soa.verified_at is None
            ):
                raise DomainValidationError(
                    "NOT_APPLICABLE requires a verified SoA exclusion with justification."
                )
        if status in (
            ComplianceStatus.COMPLIANT,
            ComplianceStatus.NON_COMPLIANT,
            ComplianceStatus.PARTIALLY_COMPLIANT,
        ):
            evidence = ComplianceAssessmentService._evidence_records(
                db, project_id, control_id
            )
            if not any(r["accepted_current"] for r in evidence):
                raise DomainValidationError(
                    "A positive or negative conformity decision requires accepted, "
                    "current passage evidence."
                )
            if not rationale.strip():
                raise DomainValidationError(
                    "A human approval rationale is required."
                )

    @staticmethod
    def approve_snapshot(
        db: Session,
        snapshot_id: str,
        status: ComplianceStatus,
        rationale: str,
        user_context: UserContext | None,
        *,
        commit: bool = True,
    ) -> AssessmentSnapshotView:
        trusted = ComplianceAssessmentService._trusted(
            db, user_context, Permission.APPROVE_GAP_ASSESSMENT
        )
        snapshot = db.query(AssessmentSnapshot).filter(
            AssessmentSnapshot.id == snapshot_id
        ).first()
        if snapshot is None:
            raise DomainValidationError("Assessment snapshot not found.")
        trusted.require_project_access(snapshot.project_id)
        if not isinstance(status, ComplianceStatus):
            try:
                status = ComplianceStatus(status)
            except (TypeError, ValueError):
                raise DomainValidationError("Invalid compliance status.") from None
        ComplianceAssessmentService._validate_approval_status(
            db, snapshot.project_id, snapshot.control_id, status, rationale
        )
        evidence = ComplianceAssessmentService._evidence_records(
            db, snapshot.project_id, snapshot.control_id
        )
        findings = ComplianceAssessmentService._findings_for_control(
            db, snapshot.project_id, snapshot.control_id
        )
        approved = ComplianceAssessmentService._insert_snapshot(
            db,
            project_id=snapshot.project_id,
            control_id=snapshot.control_id,
            status=status,
            rationale=rationale,
            evidence_fingerprint=ComplianceAssessmentService.compute_evidence_fingerprint(
                db, snapshot.project_id, snapshot.control_id
            ),
            evidence=evidence,
            findings=findings,
            created_by=trusted.user_id,
            approval_status=APPROVAL_APPROVED,
            approved_by=trusted.user_id,
            approval_notes=rationale,
            supersedes_snapshot_id=snapshot.id,
        )
        try:
            db.flush()
            AuditLogger.log_action(
                db=db,
                project_id=snapshot.project_id,
                action=AuditAction.ASSESSMENT_HUMAN_APPROVED,
                entity_type="AssessmentSnapshot",
                entity_id=approved.id,
                performed_by=trusted.user_id,
                previous_state={
                    "snapshot_id": snapshot.id,
                    "approval_status": snapshot.approval_status,
                },
                new_state={
                    "snapshot_version": approved.snapshot_version,
                    "status": status.value,
                    "approval_status": APPROVAL_APPROVED,
                },
                comment="Human approval recorded as a new immutable snapshot.",
            )
            if commit:
                db.commit()
                db.refresh(approved)
        except Exception:
            db.rollback()
            raise
        return ComplianceAssessmentService.get_snapshot(
            db, approved.id, trusted, project_id=approved.project_id
        )

    @staticmethod
    def reject_snapshot(
        db: Session,
        snapshot_id: str,
        rationale: str,
        user_context: UserContext | None,
        *,
        commit: bool = True,
    ) -> AssessmentSnapshotView:
        trusted = ComplianceAssessmentService._trusted(
            db, user_context, Permission.APPROVE_GAP_ASSESSMENT
        )
        snapshot = db.query(AssessmentSnapshot).filter(
            AssessmentSnapshot.id == snapshot_id
        ).first()
        if snapshot is None:
            raise DomainValidationError("Assessment snapshot not found.")
        trusted.require_project_access(snapshot.project_id)
        evidence = ComplianceAssessmentService._evidence_records(
            db, snapshot.project_id, snapshot.control_id
        )
        findings = ComplianceAssessmentService._findings_for_control(
            db, snapshot.project_id, snapshot.control_id
        )
        rejected = ComplianceAssessmentService._insert_snapshot(
            db,
            project_id=snapshot.project_id,
            control_id=snapshot.control_id,
            status=ComplianceStatus(snapshot.status),
            rationale=rationale,
            evidence_fingerprint=ComplianceAssessmentService.compute_evidence_fingerprint(
                db, snapshot.project_id, snapshot.control_id
            ),
            evidence=evidence,
            findings=findings,
            created_by=trusted.user_id,
            approval_status=APPROVAL_REJECTED,
            approved_by=trusted.user_id,
            approval_notes=rationale,
            supersedes_snapshot_id=snapshot.id,
        )
        try:
            db.flush()
            AuditLogger.log_action(
                db=db,
                project_id=snapshot.project_id,
                action=AuditAction.ASSESSMENT_HUMAN_REJECTED,
                entity_type="AssessmentSnapshot",
                entity_id=rejected.id,
                performed_by=trusted.user_id,
                previous_state={"snapshot_id": snapshot.id},
                new_state={
                    "snapshot_version": rejected.snapshot_version,
                    "approval_status": APPROVAL_REJECTED,
                },
                comment="Human rejection recorded as a new immutable snapshot.",
            )
            if commit:
                db.commit()
                db.refresh(rejected)
        except Exception:
            db.rollback()
            raise
        return ComplianceAssessmentService.get_snapshot(
            db, rejected.id, trusted, project_id=rejected.project_id
        )

    @staticmethod
    def get_snapshot(
        db: Session,
        snapshot_id: str,
        user_context: UserContext | None,
        *,
        project_id: str | None = None,
    ) -> AssessmentSnapshotView:
        trusted = ComplianceAssessmentService._trusted(
            db, user_context, Permission.VIEW_PROJECT
        )
        snapshot = db.query(AssessmentSnapshot).filter(
            AssessmentSnapshot.id == snapshot_id
        ).first()
        if snapshot is None:
            raise DomainValidationError("Assessment snapshot not found.")
        trusted.require_project_access(snapshot.project_id)
        if project_id is not None and snapshot.project_id != project_id:
            raise DomainValidationError("Assessment snapshot not found.")
        return ComplianceAssessmentService._to_view(db, snapshot)

    @staticmethod
    def list_history(
        db: Session,
        project_id: str,
        control_id: str,
        user_context: UserContext | None,
    ) -> list[AssessmentSnapshotView]:
        trusted = ComplianceAssessmentService._trusted(
            db, user_context, Permission.VIEW_PROJECT, project_id
        )
        rows = (
            db.query(AssessmentSnapshot)
            .filter(
                AssessmentSnapshot.project_id == project_id,
                AssessmentSnapshot.control_id == control_id,
            )
            .order_by(AssessmentSnapshot.snapshot_version.asc())
            .all()
        )
        return [ComplianceAssessmentService._to_view(db, row) for row in rows]

    @staticmethod
    def get_latest(
        db: Session,
        project_id: str,
        control_id: str,
        user_context: UserContext | None,
    ) -> AssessmentSnapshotView | None:
        trusted = ComplianceAssessmentService._trusted(
            db, user_context, Permission.VIEW_PROJECT, project_id
        )
        row = (
            db.query(AssessmentSnapshot)
            .filter(
                AssessmentSnapshot.project_id == project_id,
                AssessmentSnapshot.control_id == control_id,
            )
            .order_by(AssessmentSnapshot.snapshot_version.desc())
            .first()
        )
        return ComplianceAssessmentService._to_view(db, row) if row else None

    @staticmethod
    def is_stale(db: Session, snapshot: AssessmentSnapshotView) -> bool:
        current = ComplianceAssessmentService.compute_evidence_fingerprint(
            db, snapshot.project_id, snapshot.control_id
        )
        return current != snapshot.evidence_fingerprint

    @staticmethod
    def _to_view(db: Session, row: AssessmentSnapshot) -> AssessmentSnapshotView:
        evidence = json.loads(row.evidence_provenance_json or "[]")
        finding_ids = json.loads(row.finding_ids_json or "[]")
        control = db.query(ISOControl).filter(ISOControl.id == row.control_id).first()
        stale = (
            ComplianceAssessmentService.compute_evidence_fingerprint(
                db, row.project_id, row.control_id
            )
            != row.evidence_fingerprint
        )
        return AssessmentSnapshotView(
            snapshot_id=row.id,
            project_id=row.project_id,
            control_id=row.control_id,
            control_title=control.title if control else None,
            snapshot_version=row.snapshot_version,
            schema_version=row.schema_version,
            algorithm_version=row.algorithm_version,
            status=row.status,
            rationale=row.rationale,
            evidence_fingerprint=row.evidence_fingerprint,
            evidence_count=len(evidence),
            accepted_evidence_count=sum(
                1 for item in evidence if item.get("accepted_current")
            ),
            proposed_link_count=sum(
                1 for item in evidence if item.get("link_status") == "PROPOSED"
            ),
            rejected_link_count=sum(
                1 for item in evidence if item.get("link_status") == STATUS_REJECTED
            ),
            stale_source_count=sum(
                1 for item in evidence if item.get("source_status") == "STALE"
            ),
            missing_source_count=sum(
                1 for item in evidence if item.get("source_status") == "MISSING"
            ),
            finding_ids=[str(item) for item in finding_ids],
            approval_status=row.approval_status,
            approved_by=row.approved_by,
            approved_at=row.approved_at,
            approval_notes=row.approval_notes,
            created_by=row.created_by,
            created_at=row.created_at,
            supersedes_snapshot_id=row.supersedes_snapshot_id,
            is_stale=stale,
        )


__all__ = [
    "ALGORITHM_VERSION",
    "APPROVAL_APPROVED",
    "APPROVAL_PENDING",
    "APPROVAL_REJECTED",
    "CRITERIA_SOURCE",
    "SCHEMA_VERSION",
    "AssessmentSnapshotView",
    "ComplianceAssessmentService",
]