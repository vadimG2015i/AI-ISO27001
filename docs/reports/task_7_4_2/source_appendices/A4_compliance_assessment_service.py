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

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from iso_assistant.constants import (
    AuditAction,
    ComplianceStatus,
    Permission,
    ReviewStatus,
)
from iso_assistant.db.models import (
    AssessmentCriterionEvidenceLink,
    AssessmentCriterionSet,
    AssessmentSnapshot,
    ControlEvidenceLink,
    DocumentPassage,
    Finding,
    GapAssessment,
    ISOControl,
    PassageEvidence,
    PassageEvidenceControlLink,
    Project,
    SoAVersion,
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
ALGORITHM_VERSION = "evidence-first-1.1"
CRITERIA_SOURCE = "INTERNAL_NON_NORMATIVE_HEURISTIC"
APPROVAL_PENDING = "PENDING_HUMAN"
APPROVAL_APPROVED = "APPROVED_HUMAN"
APPROVAL_REJECTED = "REJECTED_HUMAN"

COMPLETENESS_NOT_PROVIDED = "NOT_PROVIDED"
COMPLETENESS_UNVERIFIED = "UNVERIFIED"
COMPLETENESS_VERIFIED_COMPLETE = "VERIFIED_COMPLETE"
COMPLETENESS_INCOMPLETE = "INCOMPLETE"
COMPLETENESS_REVISION_REQUIRED = "REVISION_REQUIRED"
COMPLETENESS_STATUSES = (
    COMPLETENESS_NOT_PROVIDED,
    COMPLETENESS_UNVERIFIED,
    COMPLETENESS_VERIFIED_COMPLETE,
    COMPLETENESS_INCOMPLETE,
    COMPLETENESS_REVISION_REQUIRED,
)

SOURCE_UNVERIFIED = "UNVERIFIED"
SOURCE_VERIFIED = "VERIFIED"
SOURCE_NON_NORMATIVE = "NON_NORMATIVE"
SOURCE_REJECTED = "REJECTED"
SOURCE_VERIFICATION_STATUSES = (
    SOURCE_UNVERIFIED,
    SOURCE_VERIFIED,
    SOURCE_NON_NORMATIVE,
    SOURCE_REJECTED,
)

LINK_PROPOSED = "PROPOSED"
LINK_ACCEPTED = "ACCEPTED"
LINK_REJECTED = "REJECTED"
LINK_STATUSES = (LINK_PROPOSED, LINK_ACCEPTED, LINK_REJECTED)
RELATION_SUPPORTS = "SUPPORTS"
RELATION_CONTRADICTS = "CONTRADICTS"
RELATIONS = (RELATION_SUPPORTS, RELATION_CONTRADICTS)


class CriterionInput(BaseModel):
    """Caller-supplied criterion definition and provenance claim.

    ``normative`` and ``source`` are claims only. They become effective only when
    the containing criterion set has been explicitly verified by an authorized
    reviewer.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    criterion_id: str
    description: str
    source: str
    source_type: str = "INTERNAL"
    source_document_id: str | None = None
    source_document_version: str | None = None
    source_location: str | None = None
    version: str
    normative: bool = False
    normative_basis: str | None = None
    applicable: bool = True
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    contradicting_evidence_ids: list[str] = Field(default_factory=list)


class CriterionSetView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    criterion_set_id: str
    project_id: str
    control_id: str
    scope: str
    set_version: str
    source_type: str
    source_title: str
    source_document_id: str | None
    source_document_version: str | None
    source_location: str | None
    criteria: list[dict[str, Any]]
    criteria_fingerprint: str
    completeness_status: str
    source_verification_status: str
    normative_basis: str | None
    verified_by: str | None
    verified_at: datetime | None
    created_by: str
    created_at: datetime
    supersedes_set_id: str | None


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
    preliminary_status: str
    rationale: str
    evidence_fingerprint: str
    criteria: list[dict[str, Any]]
    criterion_set_id: str | None
    criterion_set_version: str | None
    criterion_set_fingerprint: str | None
    completeness_status: str
    source_verification_status: str
    conflicts: list[dict[str, Any]]
    soa_version_id: str | None
    soa_fingerprint: str | None
    soa_workflow_status: str | None
    implementation_fingerprint: str | None
    implementation_status: str | None
    control_owner_id: str | None
    effectiveness_result: str | None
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
    def _criterion_evidence_records(
        db: Session, criterion_set_id: str
    ) -> list[dict[str, Any]]:
        rows = (
            db.query(AssessmentCriterionEvidenceLink)
            .filter(
                AssessmentCriterionEvidenceLink.criterion_set_id == criterion_set_id
            )
            .order_by(
                AssessmentCriterionEvidenceLink.criterion_id.asc(),
                AssessmentCriterionEvidenceLink.relation.asc(),
                AssessmentCriterionEvidenceLink.passage_evidence_id.asc(),
            )
            .all()
        )
        return [
            {
                "criterion_id": row.criterion_id,
                "passage_evidence_id": row.passage_evidence_id,
                "relation": row.relation,
                "review_status": row.review_status,
                "rationale": row.rationale,
                "reviewed_by": row.reviewed_by,
                "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
            }
            for row in rows
        ]

    @staticmethod
    def compute_evidence_fingerprint(
        db: Session,
        project_id: str,
        control_id: str,
        criteria: list[dict[str, Any]] | None = None,
        criterion_set: AssessmentCriterionSet | None = None,
        soa_version: SoAVersion | None = None,
        implementation_fingerprint: str | None = None,
    ) -> str:
        evidence = ComplianceAssessmentService._evidence_records(db, project_id, control_id)
        legacy = ComplianceAssessmentService._legacy_records(db, project_id, control_id)
        findings = ComplianceAssessmentService._findings_for_control(db, project_id, control_id)
        criterion_links = (
            ComplianceAssessmentService._criterion_evidence_records(
                db, criterion_set.id
            )
            if criterion_set is not None
            else []
        )
        payload = {
            "algorithm_version": ALGORITHM_VERSION,
            "criteria_source": CRITERIA_SOURCE,
            "control_id": control_id,
            "criterion_set": {
                "criterion_set_id": criterion_set.id if criterion_set else None,
                "set_version": criterion_set.set_version if criterion_set else None,
                "scope": criterion_set.scope if criterion_set else None,
                "source_type": criterion_set.source_type if criterion_set else None,
                "source_title": criterion_set.source_title if criterion_set else None,
                "source_document_id": (
                    criterion_set.source_document_id if criterion_set else None
                ),
                "source_document_version": (
                    criterion_set.source_document_version if criterion_set else None
                ),
                "source_location": (
                    criterion_set.source_location if criterion_set else None
                ),
                "criteria_fingerprint": (
                    criterion_set.criteria_fingerprint if criterion_set else None
                ),
                "completeness_status": (
                    criterion_set.completeness_status if criterion_set else None
                ),
                "source_verification_status": (
                    criterion_set.source_verification_status if criterion_set else None
                ),
                "normative_basis": (
                    criterion_set.normative_basis if criterion_set else None
                ),
            },
            "criterion_evidence_links": sorted(
                criterion_links,
                key=lambda item: (
                    item["criterion_id"],
                    item["relation"],
                    item["passage_evidence_id"],
                ),
            ),
            "soa": {
                "soa_version_id": soa_version.id if soa_version else None,
                "version_number": (
                    soa_version.version_number if soa_version else None
                ),
                "workflow_status": (
                    soa_version.workflow_status if soa_version else None
                ),
                "fingerprint": soa_version.fingerprint if soa_version else None,
                "catalog_version": (
                    soa_version.catalog_version if soa_version else None
                ),
            },
            "implementation_fingerprint": implementation_fingerprint,
            "criteria": sorted(criteria or [], key=lambda item: item["criterion_id"]),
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
    def _criterion_set_fingerprint(
        source_type: str,
        source_title: str,
        source_document_id: str | None,
        source_document_version: str | None,
        source_location: str | None,
        scope: str,
        set_version: str,
        criteria: list[dict[str, Any]],
    ) -> str:
        payload = {
            "algorithm_version": ALGORITHM_VERSION,
            "scope": scope,
            "set_version": set_version,
            "source_type": source_type,
            "source_title": source_title,
            "source_document_id": source_document_id,
            "source_document_version": source_document_version,
            "source_location": source_location,
            "criteria": sorted(criteria, key=lambda item: item["criterion_id"]),
        }
        canonical = json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @staticmethod
    def _load_latest_criterion_set(
        db: Session, project_id: str, control_id: str, scope: str
    ) -> AssessmentCriterionSet | None:
        return (
            db.query(AssessmentCriterionSet)
            .filter(
                AssessmentCriterionSet.project_id == project_id,
                AssessmentCriterionSet.control_id == control_id,
                AssessmentCriterionSet.scope == scope,
            )
            .order_by(AssessmentCriterionSet.created_at.desc())
            .first()
        )

    @staticmethod
    def _criteria_from_set(
        criterion_set: AssessmentCriterionSet | None,
    ) -> list[dict[str, Any]]:
        if criterion_set is None:
            return []
        try:
            data = json.loads(criterion_set.criteria_json or "[]")
        except (TypeError, ValueError):
            return []
        return [item for item in data if isinstance(item, dict)]

    @staticmethod
    def _evaluate_criteria(
        db: Session,
        criterion_set: AssessmentCriterionSet | None,
        evidence: list[dict[str, Any]],
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        criteria = ComplianceAssessmentService._criteria_from_set(criterion_set)
        accepted_evidence = {
            r["evidence_id"]: r for r in evidence if r["accepted_current"]
        }
        links: list[AssessmentCriterionEvidenceLink] = []
        if criterion_set is not None:
            links = (
                db.query(AssessmentCriterionEvidenceLink)
                .filter(
                    AssessmentCriterionEvidenceLink.project_id
                    == criterion_set.project_id,
                    AssessmentCriterionEvidenceLink.criterion_set_id
                    == criterion_set.id,
                    AssessmentCriterionEvidenceLink.review_status == LINK_ACCEPTED,
                )
                .all()
            )
        results: list[dict[str, Any]] = []
        conflicts: list[dict[str, Any]] = []
        source_verified = (
            criterion_set is not None
            and criterion_set.source_verification_status == SOURCE_VERIFIED
        )
        for criterion in criteria:
            criterion_id = str(criterion.get("criterion_id"))
            supporting = sorted(
                {
                    link.passage_evidence_id
                    for link in links
                    if link.criterion_id == criterion_id
                    and link.relation == RELATION_SUPPORTS
                    and link.passage_evidence_id in accepted_evidence
                }
            )
            contradicting = sorted(
                {
                    link.passage_evidence_id
                    for link in links
                    if link.criterion_id == criterion_id
                    and link.relation == RELATION_CONTRADICTS
                    and link.passage_evidence_id in accepted_evidence
                }
            )
            if supporting and contradicting:
                status = "CONFLICTED"
                rationale = (
                    "Accepted current evidence both supports and contradicts this "
                    "criterion; human conflict resolution is required."
                )
                conflicts.append(
                    {
                        "criterion_id": criterion_id,
                        "supporting_evidence_ids": supporting,
                        "contradicting_evidence_ids": contradicting,
                        "reason": rationale,
                    }
                )
            elif contradicting:
                status = "CONTRADICTED"
                rationale = "Accepted current evidence contradicts this criterion."
            elif supporting:
                status = "SUPPORTED"
                rationale = "Accepted current evidence supports this criterion."
            else:
                status = "NOT_SUPPORTED"
                rationale = "No accepted current evidence supports this criterion."
            normative_verified = bool(
                source_verified
                and criterion.get("normative")
                and (criterion.get("normative_basis") or "").strip()
            )
            results.append(
                {
                    "criterion_id": criterion_id,
                    "description": criterion.get("description"),
                    "source": criterion.get("source"),
                    "source_type": criterion.get("source_type"),
                    "source_document_id": criterion.get("source_document_id"),
                    "source_document_version": criterion.get(
                        "source_document_version"
                    ),
                    "source_location": criterion.get("source_location"),
                    "version": criterion.get("version"),
                    "normative": bool(criterion.get("normative")),
                    "normative_basis": criterion.get("normative_basis"),
                    "normative_verified": normative_verified,
                    "applicable": criterion.get("applicable", True),
                    "status": status,
                    "supporting_evidence_ids": supporting,
                    "contradicting_evidence_ids": contradicting,
                    "rationale": rationale,
                }
            )
        return results, conflicts

    @staticmethod
    def _derive_status(
        evidence: list[dict[str, Any]],
        findings: list[Finding],
        criteria: list[dict[str, Any]],
        completeness_status: str,
        source_verification_status: str,
        in_scope: bool,
    ) -> tuple[ComplianceStatus, str]:
        if not in_scope:
            return (
                ComplianceStatus.OUT_OF_SCOPE,
                "The control is outside the explicitly assessed scope.",
            )
        if not criteria:
            if evidence:
                return (
                    ComplianceStatus.INSUFFICIENT_EVIDENCE,
                    "Evidence exists, but no criterion set is available to confirm "
                    "conformity. A document or finding alone is not proof.",
                )
            return (
                ComplianceStatus.INFORMATION_ABSENT,
                "No passage evidence or accepted legacy document link is available. "
                "Missing information is not proof that the control is absent.",
            )

        applicable = [c for c in criteria if c.get("applicable", True)]
        if not applicable:
            return (
                ComplianceStatus.INSUFFICIENT_EVIDENCE,
                "No applicable criterion is available for this control.",
            )
        conflicts = [c for c in applicable if c["status"] == "CONFLICTED"]
        if conflicts:
            return (
                ComplianceStatus.INSUFFICIENT_EVIDENCE,
                "Unresolved evidence conflicts require human review: "
                + ", ".join(c["criterion_id"] for c in conflicts)
                + ". No conformity conclusion is drawn.",
            )
        set_complete = completeness_status == COMPLETENESS_VERIFIED_COMPLETE
        source_verified = source_verification_status == SOURCE_VERIFIED
        contradicted = [c for c in applicable if c["status"] == "CONTRADICTED"]
        supported = [c for c in applicable if c["status"] == "SUPPORTED"]
        unsupported = [c for c in applicable if c["status"] == "NOT_SUPPORTED"]
        finding_note = (
            f" {len(findings)} existing finding(s) require reviewer attention but "
            "do not by themselves establish conformity or non-conformity."
            if findings
            else ""
        )
        if not source_verified:
            return (
                ComplianceStatus.INSUFFICIENT_EVIDENCE,
                "The criterion source is not verified; no conformity or "
                "non-conformity conclusion is drawn from unverified criteria."
                + finding_note,
            )
        if contradicted:
            return (
                ComplianceStatus.NON_COMPLIANT,
                "Accepted current evidence contradicts criterion(s): "
                + ", ".join(c["criterion_id"] for c in contradicted)
                + ". This is a preliminary draft and requires human approval."
                + finding_note,
            )
        if not set_complete:
            return (
                ComplianceStatus.INSUFFICIENT_EVIDENCE,
                "Criterion-set completeness is not verified; COMPLIANT and "
                "PARTIALLY_COMPLIANT cannot be concluded from an incomplete set."
                + finding_note,
            )
        if len(supported) == len(applicable) and all(
            c["normative_verified"] for c in applicable
        ):
            return (
                ComplianceStatus.COMPLIANT,
                "All applicable criteria in the verified complete normative set are "
                "supported by accepted current evidence. This is a preliminary "
                "draft and requires human approval."
                + finding_note,
            )
        if supported:
            return (
                ComplianceStatus.PARTIALLY_COMPLIANT,
                "Criterion-level support is partial. Supported: "
                + ", ".join(c["criterion_id"] for c in supported)
                + ". Not supported: "
                + ", ".join(c["criterion_id"] for c in unsupported)
                + ". This is a preliminary draft."
                + finding_note,
            )
        return (
            ComplianceStatus.INSUFFICIENT_EVIDENCE,
            "Criteria exist but none is supported by accepted current evidence."
            + finding_note,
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
        preliminary_status: str | None = None,
        criteria: list[dict[str, Any]] | None = None,
        criterion_set: AssessmentCriterionSet | None = None,
        completeness_status: str = COMPLETENESS_NOT_PROVIDED,
        source_verification_status: str = SOURCE_UNVERIFIED,
        conflicts: list[dict[str, Any]] | None = None,
        soa_version: SoAVersion | None = None,
        implementation_fingerprint: str | None = None,
        implementation_status: str | None = None,
        control_owner_id: str | None = None,
        effectiveness_result: str | None = None,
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
                preliminary_status=preliminary_status or status.value,
                rationale=rationale,
                evidence_fingerprint=evidence_fingerprint,
                evidence_provenance_json=json.dumps(evidence, sort_keys=True),
                finding_ids_json=json.dumps([f.id for f in findings]),
                criteria_json=json.dumps(criteria or [], sort_keys=True),
                criterion_set_id=criterion_set.id if criterion_set else None,
                criterion_set_version=(
                    criterion_set.set_version if criterion_set else None
                ),
                criterion_set_fingerprint=(
                    criterion_set.criteria_fingerprint if criterion_set else None
                ),
                completeness_status=completeness_status,
                source_verification_status=source_verification_status,
                conflicts_json=json.dumps(conflicts or [], sort_keys=True),
                soa_version_id=soa_version.id if soa_version else None,
                soa_fingerprint=soa_version.fingerprint if soa_version else None,
                soa_workflow_status=(
                    soa_version.workflow_status if soa_version else None
                ),
                implementation_fingerprint=implementation_fingerprint,
                implementation_status=implementation_status,
                control_owner_id=control_owner_id,
                effectiveness_result=effectiveness_result,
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
    def _criterion_set_view(row: AssessmentCriterionSet) -> CriterionSetView:
        return CriterionSetView(
            criterion_set_id=row.id,
            project_id=row.project_id,
            control_id=row.control_id,
            scope=row.scope,
            set_version=row.set_version,
            source_type=row.source_type,
            source_title=row.source_title,
            source_document_id=row.source_document_id,
            source_document_version=row.source_document_version,
            source_location=row.source_location,
            criteria=ComplianceAssessmentService._criteria_from_set(row),
            criteria_fingerprint=row.criteria_fingerprint,
            completeness_status=row.completeness_status,
            source_verification_status=row.source_verification_status,
            normative_basis=row.normative_basis,
            verified_by=row.verified_by,
            verified_at=row.verified_at,
            created_by=row.created_by,
            created_at=row.created_at,
            supersedes_set_id=row.supersedes_set_id,
        )

    @staticmethod
    def _create_criterion_set(
        db: Session,
        *,
        project_id: str,
        control_id: str,
        scope: str,
        set_version: str,
        source_type: str,
        source_title: str,
        source_document_id: str | None,
        source_document_version: str | None,
        source_location: str | None,
        criteria: list[CriterionInput],
        created_by: str,
    ) -> AssessmentCriterionSet:
        if not criteria:
            raise DomainValidationError("A criterion set requires at least one criterion.")
        ids = [item.criterion_id for item in criteria]
        if len(ids) != len(set(ids)):
            raise DomainValidationError("Criterion ids must be unique within a set.")
        criterion_dicts = [item.model_dump() for item in criteria]
        previous = ComplianceAssessmentService._load_latest_criterion_set(
            db, project_id, control_id, scope
        )
        proposed_ids = sorted(
            {
                evidence_id
                for criterion in criteria
                for evidence_id in (
                    criterion.supporting_evidence_ids
                    + criterion.contradicting_evidence_ids
                )
            }
        )
        if proposed_ids:
            existing = {
                str(item[0])
                for item in db.query(PassageEvidence.id)
                .filter(
                    PassageEvidence.project_id == project_id,
                    PassageEvidence.id.in_(proposed_ids),
                )
                .all()
            }
            missing = sorted(set(proposed_ids) - existing)
            if missing:
                raise DomainValidationError(
                    "Criterion evidence references unknown project evidence: "
                    + ", ".join(missing)
                )
        row = AssessmentCriterionSet(
            id=str(uuid.uuid4()),
            project_id=project_id,
            control_id=control_id,
            supersedes_set_id=previous.id if previous else None,
            scope=scope,
            set_version=set_version,
            source_type=source_type,
            source_title=source_title,
            source_document_id=source_document_id,
            source_document_version=source_document_version,
            source_location=source_location,
            criteria_json=json.dumps(criterion_dicts, sort_keys=True),
            criteria_fingerprint=ComplianceAssessmentService._criterion_set_fingerprint(
                source_type,
                source_title,
                source_document_id,
                source_document_version,
                source_location,
                scope,
                set_version,
                criterion_dicts,
            ),
            completeness_status=COMPLETENESS_UNVERIFIED,
            source_verification_status=SOURCE_UNVERIFIED,
            created_by=created_by,
        )
        db.add(row)
        db.flush()
        for criterion in criteria:
            for relation, evidence_ids in (
                (RELATION_SUPPORTS, criterion.supporting_evidence_ids),
                (RELATION_CONTRADICTS, criterion.contradicting_evidence_ids),
            ):
                for evidence_id in sorted(set(evidence_ids)):
                    db.add(
                        AssessmentCriterionEvidenceLink(
                            id=str(uuid.uuid4()),
                            project_id=project_id,
                            control_id=control_id,
                            criterion_set_id=row.id,
                            criterion_id=criterion.criterion_id,
                            passage_evidence_id=evidence_id,
                            relation=relation,
                            review_status=LINK_PROPOSED,
                            rationale="Caller-proposed association.",
                            created_by=created_by,
                        )
                    )
        db.flush()
        return row

    @staticmethod
    def create_criterion_set(
        db: Session,
        project_id: str,
        control_id: str,
        scope: str,
        set_version: str,
        source_type: str,
        source_title: str,
        source_document_id: str | None,
        source_document_version: str | None,
        source_location: str | None,
        criteria: list[CriterionInput],
        user_context: UserContext | None,
        *,
        commit: bool = True,
    ) -> CriterionSetView:
        trusted = ComplianceAssessmentService._trusted(
            db, user_context, Permission.RUN_ANALYSIS, project_id
        )
        if db.query(Project).filter(Project.id == project_id).first() is None:
            raise DomainValidationError(f"Project '{project_id}' does not exist.")
        if db.query(ISOControl).filter(ISOControl.id == control_id).first() is None:
            raise DomainValidationError(f"Control '{control_id}' does not exist.")
        row = ComplianceAssessmentService._create_criterion_set(
            db,
            project_id=project_id,
            control_id=control_id,
            scope=scope,
            set_version=set_version,
            source_type=source_type,
            source_title=source_title,
            source_document_id=source_document_id,
            source_document_version=source_document_version,
            source_location=source_location,
            criteria=criteria,
            created_by=trusted.user_id,
        )
        try:
            AuditLogger.log_action(
                db=db,
                project_id=project_id,
                action=AuditAction.ASSESSMENT_AI_GENERATED,
                entity_type="AssessmentCriterionSet",
                entity_id=row.id,
                performed_by=trusted.user_id,
                new_state={
                    "control_id": control_id,
                    "scope": scope,
                    "set_version": set_version,
                    "criteria_fingerprint": row.criteria_fingerprint,
                    "completeness_status": row.completeness_status,
                    "source_verification_status": row.source_verification_status,
                },
                comment="Criterion set created as unverified; reviewer verification required.",
            )
            if commit:
                db.commit()
                db.refresh(row)
        except Exception:
            db.rollback()
            raise
        return ComplianceAssessmentService._criterion_set_view(row)

    @staticmethod
    def verify_criterion_set(
        db: Session,
        criterion_set_id: str,
        completeness_status: str,
        source_verification_status: str,
        normative_basis: str | None,
        user_context: UserContext | None,
        *,
        commit: bool = True,
    ) -> CriterionSetView:
        trusted = ComplianceAssessmentService._trusted(
            db, user_context, Permission.APPROVE_GAP_ASSESSMENT
        )
        row = db.query(AssessmentCriterionSet).filter(
            AssessmentCriterionSet.id == criterion_set_id
        ).first()
        if row is None:
            raise DomainValidationError("Criterion set not found.")
        trusted.require_project_access(row.project_id)
        if completeness_status not in COMPLETENESS_STATUSES:
            raise DomainValidationError("Invalid completeness status.")
        if source_verification_status not in SOURCE_VERIFICATION_STATUSES:
            raise DomainValidationError("Invalid source verification status.")
        criteria = ComplianceAssessmentService._criteria_from_set(row)
        if completeness_status == COMPLETENESS_VERIFIED_COMPLETE and not criteria:
            raise DomainValidationError(
                "A complete criterion set requires at least one criterion."
            )
        if (
            completeness_status == COMPLETENESS_VERIFIED_COMPLETE
            and source_verification_status not in (SOURCE_VERIFIED, SOURCE_NON_NORMATIVE)
        ):
            raise DomainValidationError(
                "A complete set requires a verified or explicitly non-normative source."
            )
        if source_verification_status == SOURCE_VERIFIED and not (
            normative_basis or ""
        ).strip():
            raise DomainValidationError(
                "A verified normative source requires a normative basis."
            )
        row.completeness_status = completeness_status
        row.source_verification_status = source_verification_status
        row.normative_basis = normative_basis
        row.verified_by = trusted.user_id
        row.verified_at = datetime.now(UTC)
        try:
            db.flush()
            AuditLogger.log_action(
                db=db,
                project_id=row.project_id,
                action=AuditAction.ASSESSMENT_HUMAN_REVISED,
                entity_type="AssessmentCriterionSet",
                entity_id=row.id,
                performed_by=trusted.user_id,
                new_state={
                    "completeness_status": completeness_status,
                    "source_verification_status": source_verification_status,
                    "normative_basis": normative_basis,
                    "criteria_fingerprint": row.criteria_fingerprint,
                },
                comment="Criterion-set completeness and source verification reviewed.",
            )
            if commit:
                db.commit()
                db.refresh(row)
        except Exception:
            db.rollback()
            raise
        return ComplianceAssessmentService._criterion_set_view(row)

    @staticmethod
    def review_criterion_evidence_link(
        db: Session,
        link_id: str,
        review_status: str,
        rationale: str,
        user_context: UserContext | None,
        *,
        commit: bool = True,
    ) -> dict[str, Any]:
        trusted = ComplianceAssessmentService._trusted(
            db, user_context, Permission.REVIEW_GAP_ASSESSMENT
        )
        link = db.query(AssessmentCriterionEvidenceLink).filter(
            AssessmentCriterionEvidenceLink.id == link_id
        ).first()
        if link is None:
            raise DomainValidationError("Criterion evidence link not found.")
        trusted.require_project_access(link.project_id)
        if review_status not in LINK_STATUSES:
            raise DomainValidationError("Invalid evidence-link review status.")
        if review_status == LINK_ACCEPTED:
            evidence = ComplianceAssessmentService._evidence_records(
                db, link.project_id, link.control_id
            )
            record = next(
                (
                    item
                    for item in evidence
                    if item["evidence_id"] == link.passage_evidence_id
                ),
                None,
            )
            if record is None or not record["accepted_current"]:
                raise DomainValidationError(
                    "An evidence association can be accepted only for accepted, "
                    "current passage evidence linked to the control."
                )
        link.review_status = review_status
        link.rationale = rationale
        link.reviewed_by = trusted.user_id
        link.reviewed_at = datetime.now(UTC)
        try:
            db.flush()
            AuditLogger.log_action(
                db=db,
                project_id=link.project_id,
                action=AuditAction.ASSESSMENT_HUMAN_REVISED,
                entity_type="AssessmentCriterionEvidenceLink",
                entity_id=link.id,
                performed_by=trusted.user_id,
                previous_state={"review_status": LINK_PROPOSED},
                new_state={
                    "review_status": review_status,
                    "criterion_id": link.criterion_id,
                    "passage_evidence_id": link.passage_evidence_id,
                    "relation": link.relation,
                    "rationale": rationale,
                },
                comment="Criterion-evidence association reviewed.",
            )
            if commit:
                db.commit()
                db.refresh(link)
        except Exception:
            db.rollback()
            raise
        return {
            "link_id": link.id,
            "review_status": link.review_status,
            "reviewed_by": link.reviewed_by,
            "reviewed_at": link.reviewed_at,
        }

    @staticmethod
    def get_criterion_set(
        db: Session, criterion_set_id: str, user_context: UserContext | None
    ) -> CriterionSetView:
        trusted = ComplianceAssessmentService._trusted(
            db, user_context, Permission.VIEW_PROJECT
        )
        row = db.query(AssessmentCriterionSet).filter(
            AssessmentCriterionSet.id == criterion_set_id
        ).first()
        if row is None:
            raise DomainValidationError("Criterion set not found.")
        trusted.require_project_access(row.project_id)
        return ComplianceAssessmentService._criterion_set_view(row)

    @staticmethod
    def list_criterion_sets(
        db: Session,
        project_id: str,
        control_id: str,
        user_context: UserContext | None,
        *,
        scope: str | None = None,
    ) -> list[CriterionSetView]:
        trusted = ComplianceAssessmentService._trusted(
            db, user_context, Permission.VIEW_PROJECT, project_id
        )
        query = db.query(AssessmentCriterionSet).filter(
            AssessmentCriterionSet.project_id == project_id,
            AssessmentCriterionSet.control_id == control_id,
        )
        if scope is not None:
            query = query.filter(AssessmentCriterionSet.scope == scope)
        rows = query.order_by(AssessmentCriterionSet.created_at.asc()).all()
        return [ComplianceAssessmentService._criterion_set_view(row) for row in rows]

    @staticmethod
    def assess_control(
        db: Session,
        project_id: str,
        control_id: str,
        user_context: UserContext | None,
        *,
        commit: bool = True,
        criteria: list[CriterionInput] | None = None,
        scope: str = "CONTROL",
        in_scope: bool = True,
        criterion_set_id: str | None = None,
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
        criterion_set = (
            db.query(AssessmentCriterionSet)
            .filter(AssessmentCriterionSet.id == criterion_set_id)
            .first()
            if criterion_set_id
            else ComplianceAssessmentService._load_latest_criterion_set(
                db, project_id, control_id, scope
            )
        )
        if criterion_set is not None:
            trusted.require_project_access(criterion_set.project_id)
            if criterion_set.control_id != control_id:
                raise DomainValidationError("Criterion set belongs to another control.")
        if criteria:
            criterion_set = ComplianceAssessmentService._create_criterion_set(
                db,
                project_id=project_id,
                control_id=control_id,
                scope=scope,
                set_version="caller",
                source_type="CALLER",
                source_title="Caller-supplied criteria",
                source_document_id=None,
                source_document_version=None,
                source_location=None,
                criteria=criteria,
                created_by=trusted.user_id,
            )
        from iso_assistant.soa.service import StatementOfApplicabilityService

        soa_version = StatementOfApplicabilityService.get_latest_approved(
            db, project_id
        )
        from iso_assistant.soa.implementation_service import (
            ControlImplementationService,
        )

        implementation_fingerprint = ControlImplementationService.implementation_fingerprint(
            db, project_id, control_id
        )
        from iso_assistant.db.models import ControlImplementation

        implementation = (
            db.query(ControlImplementation)
            .filter(
                ControlImplementation.project_id == project_id,
                ControlImplementation.control_id == control_id,
            )
            .first()
        )
        criterion_results, conflicts = ComplianceAssessmentService._evaluate_criteria(
            db, criterion_set, evidence
        )
        completeness_status = (
            criterion_set.completeness_status
            if criterion_set
            else COMPLETENESS_NOT_PROVIDED
        )
        source_verification_status = (
            criterion_set.source_verification_status
            if criterion_set
            else SOURCE_UNVERIFIED
        )
        fingerprint = ComplianceAssessmentService.compute_evidence_fingerprint(
            db,
            project_id,
            control_id,
            criterion_results,
            criterion_set,
            soa_version,
            implementation_fingerprint,
        )
        status, rationale = ComplianceAssessmentService._derive_status(
            evidence,
            findings,
            criterion_results,
            completeness_status,
            source_verification_status,
            in_scope,
        )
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
            criteria=criterion_results,
            criterion_set=criterion_set,
            completeness_status=completeness_status,
            source_verification_status=source_verification_status,
            conflicts=conflicts,
            soa_version=soa_version,
            implementation_fingerprint=implementation_fingerprint,
            implementation_status=(
                implementation.implementation_status if implementation else None
            ),
            control_owner_id=implementation.owner_user_id if implementation else None,
            effectiveness_result=(
                ControlImplementationService._latest_effectiveness(
                    db, implementation.id
                ).result
                if implementation
                and ControlImplementationService._latest_effectiveness(
                    db, implementation.id
                )
                else None
            ),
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
            from iso_assistant.soa.service import StatementOfApplicabilityService

            soa = StatementOfApplicabilityService.get_effective_item(
                db, project_id, control_id
            )
            if (
                soa is None
                or soa.is_applicable is not False
                or len((soa.justification or "").strip()) < 10
            ):
                raise DomainValidationError(
                    "NOT_APPLICABLE requires an approved SoA exclusion with a "
                    "substantive justification."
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
    def _validate_criteria_decision(
        criteria: list[dict[str, Any]],
        status: ComplianceStatus,
        completeness_status: str,
        source_verification_status: str,
        conflicts: list[dict[str, Any]],
    ) -> None:
        applicable = [c for c in criteria if c.get("applicable", True)]
        if conflicts and status in (
            ComplianceStatus.COMPLIANT,
            ComplianceStatus.PARTIALLY_COMPLIANT,
            ComplianceStatus.NON_COMPLIANT,
        ):
            raise DomainValidationError(
                "Unresolved evidence conflicts require human review before a "
                "conformity decision can be approved."
            )
        if status in (
            ComplianceStatus.COMPLIANT,
            ComplianceStatus.PARTIALLY_COMPLIANT,
            ComplianceStatus.NON_COMPLIANT,
        ) and not applicable:
            raise DomainValidationError(
                "A conformity decision requires at least one applicable criterion."
            )
        if status == ComplianceStatus.COMPLIANT and (
            completeness_status != COMPLETENESS_VERIFIED_COMPLETE
            or source_verification_status != SOURCE_VERIFIED
        ):
            raise DomainValidationError(
                "COMPLIANT requires a verified complete criterion set from a "
                "verified normative source."
            )
        if status == ComplianceStatus.PARTIALLY_COMPLIANT and (
            completeness_status != COMPLETENESS_VERIFIED_COMPLETE
        ):
            raise DomainValidationError(
                "PARTIALLY_COMPLIANT requires a verified complete criterion set."
            )
        if status == ComplianceStatus.NON_COMPLIANT and (
            source_verification_status != SOURCE_VERIFIED
        ):
            raise DomainValidationError(
                "NON_COMPLIANT requires a verified criterion source."
            )
        if status == ComplianceStatus.COMPLIANT and not all(
            c["status"] == "SUPPORTED" and c.get("normative_verified")
            for c in applicable
        ):
            raise DomainValidationError(
                "COMPLIANT requires every applicable criterion to be supported by "
                "accepted current evidence and to have a verified normative basis."
            )
        if status == ComplianceStatus.PARTIALLY_COMPLIANT and (
            not any(c["status"] == "SUPPORTED" for c in applicable)
            or any(
                c["status"] in ("CONTRADICTED", "CONFLICTED") for c in applicable
            )
        ):
            raise DomainValidationError(
                "PARTIALLY_COMPLIANT requires at least one supported criterion and "
                "no contradicted or conflicted criterion."
            )
        if status == ComplianceStatus.NON_COMPLIANT and not any(
            c["status"] == "CONTRADICTED" for c in applicable
        ):
            raise DomainValidationError(
                "NON_COMPLIANT requires a criterion contradicted by accepted current "
                "evidence; a finding alone is insufficient."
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
        criterion_set = (
            db.query(AssessmentCriterionSet)
            .filter(AssessmentCriterionSet.id == snapshot.criterion_set_id)
            .first()
            if snapshot.criterion_set_id
            else None
        )
        from iso_assistant.soa.service import StatementOfApplicabilityService

        soa_version = (
            db.query(SoAVersion).filter(SoAVersion.id == snapshot.soa_version_id).first()
            if snapshot.soa_version_id
            else StatementOfApplicabilityService.get_latest_approved(
                db, snapshot.project_id
            )
        )
        from iso_assistant.soa.implementation_service import (
            ControlImplementationService,
        )

        implementation_fingerprint = ControlImplementationService.implementation_fingerprint(
            db, snapshot.project_id, snapshot.control_id
        )
        from iso_assistant.db.models import ControlImplementation

        implementation = (
            db.query(ControlImplementation)
            .filter(
                ControlImplementation.project_id == snapshot.project_id,
                ControlImplementation.control_id == snapshot.control_id,
            )
            .first()
        )
        effectiveness = (
            ControlImplementationService._latest_effectiveness(
                db, implementation.id
            )
            if implementation
            else None
        )
        criteria = json.loads(snapshot.criteria_json or "[]")
        conflicts = json.loads(snapshot.conflicts_json or "[]")
        current_fingerprint = ComplianceAssessmentService.compute_evidence_fingerprint(
            db,
            snapshot.project_id,
            snapshot.control_id,
            criteria,
            criterion_set,
            soa_version,
            implementation_fingerprint,
        )
        if current_fingerprint != snapshot.evidence_fingerprint:
            raise DomainValidationError(
                "Evidence, criteria, criterion set or associations changed after the "
                "preliminary assessment; reassessment is required before approval."
            )
        ComplianceAssessmentService._validate_criteria_decision(
            criteria,
            status,
            snapshot.completeness_status or COMPLETENESS_NOT_PROVIDED,
            snapshot.source_verification_status or SOURCE_UNVERIFIED,
            conflicts,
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
                db,
                snapshot.project_id,
                snapshot.control_id,
                criteria,
                criterion_set,
                soa_version,
                implementation_fingerprint,
            ),
            evidence=evidence,
            findings=findings,
            created_by=trusted.user_id,
            approval_status=APPROVAL_APPROVED,
            approved_by=trusted.user_id,
            approval_notes=rationale,
            supersedes_snapshot_id=snapshot.id,
            preliminary_status=snapshot.status,
            criteria=criteria,
            criterion_set=criterion_set,
            completeness_status=(
                snapshot.completeness_status or COMPLETENESS_NOT_PROVIDED
            ),
            source_verification_status=(
                snapshot.source_verification_status or SOURCE_UNVERIFIED
            ),
            conflicts=conflicts,
            soa_version=soa_version,
            implementation_fingerprint=implementation_fingerprint,
            implementation_status=(
                implementation.implementation_status if implementation else None
            ),
            control_owner_id=implementation.owner_user_id if implementation else None,
            effectiveness_result=effectiveness.result if effectiveness else None,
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
        criteria = json.loads(snapshot.criteria_json or "[]")
        conflicts = json.loads(snapshot.conflicts_json or "[]")
        criterion_set = (
            db.query(AssessmentCriterionSet)
            .filter(AssessmentCriterionSet.id == snapshot.criterion_set_id)
            .first()
            if snapshot.criterion_set_id
            else None
        )
        from iso_assistant.soa.service import StatementOfApplicabilityService

        soa_version = (
            db.query(SoAVersion).filter(SoAVersion.id == snapshot.soa_version_id).first()
            if snapshot.soa_version_id
            else StatementOfApplicabilityService.get_latest_approved(
                db, snapshot.project_id
            )
        )
        from iso_assistant.soa.implementation_service import (
            ControlImplementationService,
        )

        implementation_fingerprint = ControlImplementationService.implementation_fingerprint(
            db, snapshot.project_id, snapshot.control_id
        )
        from iso_assistant.db.models import ControlImplementation

        implementation = (
            db.query(ControlImplementation)
            .filter(
                ControlImplementation.project_id == snapshot.project_id,
                ControlImplementation.control_id == snapshot.control_id,
            )
            .first()
        )
        effectiveness = (
            ControlImplementationService._latest_effectiveness(
                db, implementation.id
            )
            if implementation
            else None
        )
        rejected = ComplianceAssessmentService._insert_snapshot(
            db,
            project_id=snapshot.project_id,
            control_id=snapshot.control_id,
            status=ComplianceStatus(snapshot.status),
            rationale=rationale,
            evidence_fingerprint=ComplianceAssessmentService.compute_evidence_fingerprint(
                db,
                snapshot.project_id,
                snapshot.control_id,
                criteria,
                criterion_set,
                soa_version,
                implementation_fingerprint,
            ),
            evidence=evidence,
            findings=findings,
            created_by=trusted.user_id,
            approval_status=APPROVAL_REJECTED,
            approved_by=trusted.user_id,
            approval_notes=rationale,
            supersedes_snapshot_id=snapshot.id,
            preliminary_status=snapshot.status,
            criteria=criteria,
            criterion_set=criterion_set,
            completeness_status=(
                snapshot.completeness_status or COMPLETENESS_NOT_PROVIDED
            ),
            source_verification_status=(
                snapshot.source_verification_status or SOURCE_UNVERIFIED
            ),
            conflicts=conflicts,
            soa_version=soa_version,
            implementation_fingerprint=implementation_fingerprint,
            implementation_status=(
                implementation.implementation_status if implementation else None
            ),
            control_owner_id=implementation.owner_user_id if implementation else None,
            effectiveness_result=effectiveness.result if effectiveness else None,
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
        from iso_assistant.soa.implementation_service import (
            ControlImplementationService,
        )
        from iso_assistant.soa.service import StatementOfApplicabilityService

        criterion_set = (
            db.query(AssessmentCriterionSet)
            .filter(AssessmentCriterionSet.id == snapshot.criterion_set_id)
            .first()
            if snapshot.criterion_set_id
            else None
        )
        soa_version = (
            db.query(SoAVersion).filter(SoAVersion.id == snapshot.soa_version_id).first()
            if snapshot.soa_version_id
            else StatementOfApplicabilityService.get_latest_approved(
                db, snapshot.project_id
            )
        )
        current = ComplianceAssessmentService.compute_evidence_fingerprint(
            db,
            snapshot.project_id,
            snapshot.control_id,
            snapshot.criteria,
            criterion_set,
            soa_version,
            ControlImplementationService.implementation_fingerprint(
                db, snapshot.project_id, snapshot.control_id
            ),
        )
        return current != snapshot.evidence_fingerprint

    @staticmethod
    def _to_view(db: Session, row: AssessmentSnapshot) -> AssessmentSnapshotView:
        evidence = json.loads(row.evidence_provenance_json or "[]")
        finding_ids = json.loads(row.finding_ids_json or "[]")
        criteria = json.loads(row.criteria_json or "[]")
        conflicts = json.loads(row.conflicts_json or "[]")
        from iso_assistant.soa.implementation_service import (
            ControlImplementationService,
        )
        from iso_assistant.soa.service import StatementOfApplicabilityService

        criterion_set = (
            db.query(AssessmentCriterionSet)
            .filter(AssessmentCriterionSet.id == row.criterion_set_id)
            .first()
            if row.criterion_set_id
            else None
        )
        soa_version = (
            db.query(SoAVersion).filter(SoAVersion.id == row.soa_version_id).first()
            if row.soa_version_id
            else StatementOfApplicabilityService.get_latest_approved(
                db, row.project_id
            )
        )
        control = db.query(ISOControl).filter(ISOControl.id == row.control_id).first()
        stale = (
            ComplianceAssessmentService.compute_evidence_fingerprint(
                db,
                row.project_id,
                row.control_id,
                criteria,
                criterion_set,
                soa_version,
                ControlImplementationService.implementation_fingerprint(
                    db, row.project_id, row.control_id
                ),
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
            preliminary_status=row.preliminary_status or row.status,
            rationale=row.rationale,
            evidence_fingerprint=row.evidence_fingerprint,
            criteria=criteria,
            criterion_set_id=row.criterion_set_id,
            criterion_set_version=row.criterion_set_version,
            criterion_set_fingerprint=row.criterion_set_fingerprint,
            completeness_status=(
                row.completeness_status or COMPLETENESS_NOT_PROVIDED
            ),
            source_verification_status=(
                row.source_verification_status or SOURCE_UNVERIFIED
            ),
            conflicts=conflicts,
            soa_version_id=row.soa_version_id,
            soa_fingerprint=row.soa_fingerprint,
            soa_workflow_status=row.soa_workflow_status,
            implementation_fingerprint=row.implementation_fingerprint,
            implementation_status=row.implementation_status,
            control_owner_id=row.control_owner_id,
            effectiveness_result=row.effectiveness_result,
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
    "CriterionInput",
    "CriterionSetView",
]