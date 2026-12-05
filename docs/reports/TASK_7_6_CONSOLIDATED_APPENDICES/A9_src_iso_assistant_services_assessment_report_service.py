"""Assessment Report Service Layer (TASK 6.2.5).

Builds immutable, versioned, traceable ISO 27001 assessment reports from data
that is already persisted by the Findings & Evidence engine (TASK 6.2.2/6.2.4)
and the semantic analysis engine (TASK 6.2.1).

Design boundaries
-----------------
* No second findings/evidence/RBAC/audit mechanism: reads go through
  :class:`~iso_assistant.services.findings_service.FindingsService` and the
  existing models; writes use the existing ``AuditLogger``.
* No LLM call and no free-form text generation: every statement is derived from
  stored rows.
* Every operation revalidates the trusted context, checks the existing
  ``Permission`` model and enforces project access before touching data.
* A report is an immutable snapshot. A new version is a new row; the previous
  snapshot is never rewritten.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from iso_assistant.analysis.contracts import FindingCategory, SemanticAnalysisResult
from iso_assistant.analysis.findings import FindingStatus
from iso_assistant.analysis.profile import DEFAULT_ISO27001_PROFILE
from iso_assistant.constants import AuditAction, Permission
from iso_assistant.db.models import (
    AssessmentReport,
    AssessmentSnapshot,
    AssetRiskLink,
    AuditLog,
    ControlEvidenceLink,
    Document,
    DocumentPassage,
    DocumentSection,
    Evidence,
    EvidenceSourceLocation,
Finding,
    ISOControl,
    InformationAsset,
    PassageEvidence,
    PassageEvidenceControlLink,
    Project,
    Risk,
    SemanticAnalysisRun,
)
from iso_assistant.domain_config import UserContext, require_trusted_context
from iso_assistant.reports.contracts import (
    AssessmentReportSnapshot,
    AssessmentReportSummary,
    AssessmentReportView,
    AssessmentScope,
    ExecutiveSummary,
    FindingsOverview,
    ReportAnalysis,
    ReportAssessmentSnapshot,
    ReportControlProvenance,
    ReportDocument,
    ReportEvidence,
    ReportEvidenceReviewStatus,
    ReportEvidenceType,
    ReportFinding,
    ReportIntegrityError,
    ReportLimitations,
    ReportNotFoundError,
    ReportPassageEvidenceProvenance,
ReportReviewEvent,
    ReportRisk,
    ReportAssetContext,
    ReportScopeOption,
    ReportScopeOptions,
    ReportSnapshotError,
    ReportSourceIntegrity,
    ReportSourceLocation,
    ReportSources,
    ReportStatus,
    ReportType,
    RiskOverview,
)
from iso_assistant.security.audit_logger import AuditLogger
from iso_assistant.services.findings_service import FindingsService
from iso_assistant.services.passage_evidence_service import PassageEvidenceService
from iso_assistant.services.risk_assessment_service import RiskAssessmentService
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

SNAPSHOT_VERSION = "10.0.0"
LEGACY_SNAPSHOT_VERSION = "1.0.0"
LEGACY_PROVENANCE_SNAPSHOT_VERSION = "2.0.0"
LEGACY_ASSESSMENT_SNAPSHOT_VERSION = "3.0.0"
LEGACY_CRITERION_SNAPSHOT_VERSION = "4.0.0"
LEGACY_SOA_SNAPSHOT_VERSION = "5.0.0"
LEGACY_IMPLEMENTATION_SNAPSHOT_VERSION = "6.0.0"
LEGACY_RISK_SNAPSHOT_VERSION = "7.0.0"
LEGACY_GOVERNANCE_SNAPSHOT_VERSION = "8.0.0"
LEGACY_ASSET_SNAPSHOT_VERSION = "9.0.0"
SUPPORTED_SNAPSHOT_VERSIONS = (
    LEGACY_SNAPSHOT_VERSION,
    LEGACY_PROVENANCE_SNAPSHOT_VERSION,
    LEGACY_ASSESSMENT_SNAPSHOT_VERSION,
    LEGACY_CRITERION_SNAPSHOT_VERSION,
    LEGACY_SOA_SNAPSHOT_VERSION,
    LEGACY_IMPLEMENTATION_SNAPSHOT_VERSION,
    LEGACY_RISK_SNAPSHOT_VERSION,
    LEGACY_GOVERNANCE_SNAPSHOT_VERSION,
    LEGACY_ASSET_SNAPSHOT_VERSION,
    SNAPSHOT_VERSION,
)
DEFAULT_REPORT_TYPE = ReportType.ISO27001_ASSESSMENT
DEFAULT_REPORT_TITLE = "ISO 27001 Assessment Report"

_HUMAN_REVIEW_NOTE = (
    "Human review status reflects reviewer decisions only. ACCEPTED means a "
    "reviewer accepted the finding; it does not assert ISO conformity. "
    "REJECTED means a reviewer rejected the finding. NEW and UNDER_REVIEW are "
    "not confirmed results, and POTENTIAL_GAP is not a proven non-conformity."
)


def _now() -> datetime:
    return datetime.now(UTC)


def _refs(value) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value]
    if not value:
        return []
    try:
        data = json.loads(value)
    except (ValueError, TypeError):
        return []
    return [str(item) for item in data] if isinstance(data, list) else []


class ReportSnapshotBuilder:
    """Pure builder that assembles a validated snapshot from stored data."""

    @staticmethod
    def build(
        *,
        project: Project,
        report_id: str | None = None,
        report_title: str,
        report_type: str,
        standard_edition: str,
        profile_id: str,
        profile_version: str,
        generated_at: datetime,
        report_version: int,
        initiator_user_id: str,
        analysis_ids: list[str],
        document_ids: list[str],
        analyses: list[SemanticAnalysisRun],
        results: dict[str, SemanticAnalysisResult],
        findings: list,
        evidence_by_finding: dict[str, list],
        locations_by_evidence: dict[str, list],
        history_by_finding: dict[str, list],
        document_names: dict[str, str],
document_status: dict[str, str],
        document_types: dict[str, str],
        risks: list | None = None,
        asset_links_by_risk: dict[str, list] | None = None,
        evidence_provenance: list[ReportControlProvenance] | None = None,
        excluded_provenance: list[ReportPassageEvidenceProvenance] | None = None,
        assessment_snapshots: list[ReportAssessmentSnapshot] | None = None,
    ) -> AssessmentReportSnapshot:
        risks = risks or []
        category_counts = {c.value: 0 for c in FindingCategory}
        status_counts = {s.value: 0 for s in FindingStatus}
        limitations: list[str] = [_HUMAN_REVIEW_NOTE]
        evidence_register: list[ReportEvidence] = []
        detailed: list[ReportFinding] = []

        catalog = DEFAULT_ISO27001_PROFILE.control_catalog

        for finding in findings:
            category = finding.category
            status = finding.status
            category_counts[category] = category_counts.get(category, 0) + 1
            status_counts[status] = status_counts.get(status, 0) + 1

            doc_id = finding.document_id
            filename = document_names.get(doc_id) if doc_id else None
            if doc_id and doc_id not in document_names:
                limitations.append(
                    f"Source document '{doc_id}' for finding '{finding.finding_id}' "
                    "is unavailable."
                )

            unknown_refs = [
                ref
                for ref in _refs(finding.requirement_refs)
                if catalog and ref not in catalog
            ]
            if unknown_refs:
                limitations.append(
                    f"Finding '{finding.finding_id}' references unknown ISO "
                    f"requirement(s): {', '.join(unknown_refs)}."
                )

            evidence_views: list[ReportEvidence] = []
            for ev in evidence_by_finding.get(finding.finding_id, []):
                locs = [
                    ReportSourceLocation(
                        element_type=loc.element_type,
                        page_number=loc.page_number,
                        paragraph_index=loc.paragraph_index,
                        sheet_name=loc.sheet_name,
                        cell_address=loc.cell_address,
                        table_index=loc.table_index,
                        row_index=loc.row_index,
                        column_index=loc.column_index,
                        prepared_start=loc.prepared_start,
                        prepared_end=loc.prepared_end,
                    )
                    for loc in locations_by_evidence.get(ev.evidence_id, [])
                ]
                if not locs:
                    limitations.append(
                        f"Evidence '{ev.evidence_id}' has no source coordinates "
                        "(provenance unavailable)."
                    )
                evidence_views.append(
                    ReportEvidence(
                        evidence_id=ev.evidence_id,
                        finding_id=ev.finding_id,
                        document_id=ev.document_id,
                        document_filename=(
                            document_names.get(ev.document_id) if ev.document_id else None
                        ),
                        chunk_index=ev.chunk_index,
                        chunk_id=ev.chunk_id,
                        source_quote=ev.source_quote,
                        start_offset=ev.start_offset,
                        end_offset=ev.end_offset,
                        page_number=ev.page_number,
                        section=ev.section,
                        source_locations=locs,
                        source_available=bool(ev.document_id and ev.document_id in document_names),
                    )
                )
                evidence_register.append(evidence_views[-1])

            if not evidence_views:
                limitations.append(
                    f"Finding '{finding.finding_id}' has no evidence attached."
                )

            history = [
                ReportReviewEvent(
                    action=h.action,
                    actor_user_id=h.actor_user_id,
                    previous_status=h.previous_status,
                    new_status=h.new_status,
                    comment=h.comment,
                    timestamp=h.timestamp,
                )
                for h in history_by_finding.get(finding.finding_id, [])
            ]

            detailed.append(
                ReportFinding(
                    finding_id=finding.finding_id,
                    analysis_id=finding.analysis_id,
                    document_id=finding.document_id,
                    document_filename=filename,
                    category=category,
                    title=finding.title,
                    description=finding.description,
                    justification=finding.justification,
                    confidence=finding.confidence,
                    status=status,
                    requirement_refs=_refs(finding.requirement_refs),
                    standard_edition=finding.standard_edition,
                    evidence=evidence_views,
                    review_history=history,
                    has_evidence=bool(evidence_views),
                    human_reviewed=status
                    in (FindingStatus.ACCEPTED.value, FindingStatus.REJECTED.value),
                )
            )

        # Analysis-level limitations (warnings / insufficient context).
        for analysis in analyses:
            result = results.get(analysis.analysis_id)
            if result is None:
                limitations.append(
                    f"Analysis '{analysis.analysis_id}' result could not be parsed; "
                    "only stored metadata is reported."
                )
                continue
            if result.status.value == "INSUFFICIENT_CONTEXT":
                limitations.append(
                    f"Analysis '{analysis.analysis_id}' has insufficient context."
                )
            for warning in result.warnings:
                limitations.append(f"Analysis '{analysis.analysis_id}': {warning}")
            for limitation in result.limitations:
                limitations.append(f"Analysis '{analysis.analysis_id}': {limitation}")

        for doc_id, status in document_status.items():
            if status and status != "SUCCESS":
                limitations.append(
                    f"Document '{document_names.get(doc_id, doc_id)}' extraction "
                    f"status is {status}; content may be incomplete."
                )

        if not analyses:
            limitations.append("No semantic analyses were included in this report.")

        pending = status_counts.get(FindingStatus.NEW.value, 0) + status_counts.get(
            FindingStatus.UNDER_REVIEW.value, 0
        )
        if pending:
            limitations.append(f"{pending} finding(s) are awaiting human review.")

        scope_documents = [
            ReportDocument(
                document_id=doc_id,
                filename=document_names.get(doc_id, doc_id),
                file_type=document_types.get(doc_id, ""),
                extraction_status=document_status.get(doc_id, ""),
                available=doc_id in document_names,
            )
            for doc_id in document_ids
        ]
        scope_analyses = [
            ReportAnalysis(
                analysis_id=a.analysis_id,
                analysis_run_id=a.id,
                document_id=a.document_id,
                filename=(
                    document_names.get(a.document_id, a.document_id)
                    if a.document_id
                    else ""
                ),
                provider=a.provider,
                model=a.model,
                profile_id=a.profile_id,
                profile_version=a.profile_version,
                status=a.status,
                analyzed_chunk_count=(
                    results[a.analysis_id].analyzed_chunk_count
                    if a.analysis_id in results
                    else 0
                ),
                finding_count=sum(
                    1 for f in findings if f.analysis_id == a.analysis_id
                ),
            )
            for a in analyses
        ]

        available_sources = [d.filename for d in scope_documents if d.available]
        unavailable_sources = [d.filename for d in scope_documents if not d.available]

        risk_level_counts: dict[str, int] = {}
        risk_status_counts: dict[str, int] = {}
        report_risks: list[ReportRisk] = []
        for risk in risks:
            level = risk.inherent_risk_level or "NOT_ASSESSED"
            risk_level_counts[level] = risk_level_counts.get(level, 0) + 1
            status = risk.treatment_status
            risk_status_counts[status] = risk_status_counts.get(status, 0) + 1
            residual = next(
                (t.residual_risk_level for t in risk.treatments if t.residual_risk_level),
                None,
            )
            latest_effectiveness = (
                sorted(
                    risk.treatment_effectiveness_reviews,
                    key=lambda item: item.reviewed_at,
                )[-1]
                if risk.treatment_effectiveness_reviews
                else None
            )
            latest_residual = (
                sorted(
                    risk.residual_assessments,
                    key=lambda item: item.assessed_at,
                )[-1]
                if risk.residual_assessments
                else None
            )
            latest_acceptance = (
                sorted(
                    risk.acceptance_decisions,
                    key=lambda item: item.submitted_at,
                )[-1]
                if risk.acceptance_decisions
                else None
            )
            report_risks.append(
                ReportRisk(
                    risk_id=risk.id,
                    title=risk.title,
                    risk_category=risk.risk_category,
                    inherent_risk_level=risk.inherent_risk_level,
                    treatment_status=status,
                    last_review_at=risk.last_review_at,
                    review_required=risk.review_required,
                    review_reason=risk.review_reason,
                    reassessment_required=any(
                        row.status == "OPEN"
                        for row in risk.reassessment_triggers
                    ),
                    methodology_id=risk.assessment_methodology_id,
                    methodology_version=risk.assessment_methodology_version,
                    appetite_profile_id=(
                        latest_acceptance.appetite_profile_id
                        if latest_acceptance
                        else None
                    ),
                    appetite_profile_version=(
                        latest_acceptance.appetite_profile_version
                        if latest_acceptance
                        else None
                    ),
                    acceptance_criterion_id=(
                        latest_acceptance.acceptance_criterion_id
                        if latest_acceptance
                        else None
                    ),
                    acceptance_criterion_version=(
                        latest_acceptance.acceptance_criterion_version
                        if latest_acceptance
                        else None
                    ),
                    criterion_status=(
                        latest_acceptance.criterion_status
                        if latest_acceptance
                        else "NOT_AVAILABLE"
                    ),
                    criterion_result=(
                        latest_acceptance.criterion_result
                        if latest_acceptance
                        else "NOT_EVALUATED"
                    ),
                    risk_owner_id=risk.risk_owner_id,
                    source_finding_count=len(_refs(risk.source_finding_ids_json)),
                    residual_risk_level=risk.residual_risk_level or residual,
                    residual_likelihood=risk.residual_likelihood,
                    residual_impact=risk.residual_impact,
                    residual_confidence=(
                        latest_residual.confidence if latest_residual else None
                    ),
                    treatment_effectiveness_result=(
                        latest_effectiveness.result if latest_effectiveness else None
                    ),
                    acceptance_status=(
                        latest_acceptance.status
                        if latest_acceptance
                        else (
                            "ACCEPTED"
                            if risk.treatment_status == "ACCEPTED"
                            else "NOT_SUBMITTED"
                        )
                    ),
                    residual_assessed_at=risk.residual_assessed_at,
                    evidence_ids=_refs(
                        latest_residual.evidence_ids_json if latest_residual else None
                    ),
                    current_risk_level=risk.current_risk_level,
                    treatment_progress=RiskAssessmentService._progress_for_actions(
                        list(risk.treatment_actions)
                    ),
                    next_review_at=risk.next_review_at,
                    overdue_actions=sum(
                        1
                        for a in risk.treatment_actions
                        if RiskAssessmentService._is_overdue(a)
                    ),
                    assets=AssessmentReportService._asset_contexts(
                        (asset_links_by_risk or {}).get(risk.id, [])
                    ),
                )
            )
        risk_overview = RiskOverview(
            total=len(report_risks),
            level_counts=risk_level_counts,
            status_counts=risk_status_counts,
            risks=report_risks,
        )

        snapshot = AssessmentReportSnapshot(
            snapshot_version=SNAPSHOT_VERSION,
            report_id=report_id,
            report_type=report_type,
            report_title=report_title,
            standard_edition=standard_edition,
            profile_id=profile_id,
            profile_version=profile_version,
            generated_at=generated_at,
            report_version=report_version,
            initiator_user_id=initiator_user_id,
            analysis_ids=analysis_ids,
            document_ids=document_ids,
            content_fingerprint="",
            executive_summary=ExecutiveSummary(
                project_name=project.name,
                scope_description=project.scope_description,
                analyzed_document_count=len(document_ids),
                analysis_count=len(analyses),
                finding_count=len(findings),
                category_counts=category_counts,
                status_counts=status_counts,
                limitations=list(limitations),
                generated_at=generated_at,
                report_version=report_version,
                standard_edition=standard_edition,
            ),
            scope=AssessmentScope(
                documents=scope_documents,
                analyses=scope_analyses,
                standard_edition=standard_edition,
                profile_id=profile_id,
                profile_version=profile_version,
                available_sources=available_sources,
                unavailable_sources=unavailable_sources,
                processing_limitations=list(limitations),
            ),
            findings_overview=FindingsOverview(
                total=len(findings),
                category_counts=category_counts,
                status_counts=status_counts,
            ),
            detailed_findings=detailed,
            evidence_register=evidence_register,
            evidence_provenance=evidence_provenance or [],
            excluded_provenance=excluded_provenance or [],
            assessment_snapshots=assessment_snapshots or [],
            risk_overview=risk_overview,
            limitations=ReportLimitations(items=list(limitations)),
        )
        return snapshot.model_copy(
            update={"content_fingerprint": ReportSnapshotBuilder.fingerprint(snapshot)}
        )

    @staticmethod
    def fingerprint(snapshot: AssessmentReportSnapshot) -> str:
        data = snapshot.model_dump(mode="json")
        data.pop("generated_at", None)
        data.pop("content_fingerprint", None)
        if snapshot.snapshot_version == LEGACY_SNAPSHOT_VERSION:
            for field in (
                "report_id",
                "evidence_provenance",
                "excluded_provenance",
                "assessment_snapshots",
            ):
                data.pop(field, None)
        elif snapshot.snapshot_version == LEGACY_PROVENANCE_SNAPSHOT_VERSION:
            data.pop("assessment_snapshots", None)
        elif snapshot.snapshot_version == LEGACY_ASSESSMENT_SNAPSHOT_VERSION:
            data["assessment_snapshots"] = [
                {
                    key: value
                    for key, value in assessment.items()
                    if key not in ("preliminary_status", "criteria")
                }
                for assessment in data.get("assessment_snapshots", [])
            ]
        elif snapshot.snapshot_version == LEGACY_CRITERION_SNAPSHOT_VERSION:
            data["assessment_snapshots"] = [
                {
                    key: value
                    for key, value in assessment.items()
                    if key
                    not in (
                        "criterion_set_id",
                        "criterion_set_version",
                        "criterion_set_fingerprint",
                        "completeness_status",
                        "source_verification_status",
                        "conflicts",
                    )
                }
                for assessment in data.get("assessment_snapshots", [])
            ]
        elif snapshot.snapshot_version == LEGACY_SOA_SNAPSHOT_VERSION:
            data["assessment_snapshots"] = [
                {
                    key: value
                    for key, value in assessment.items()
                    if key
                    not in (
                        "soa_version_id",
                        "soa_fingerprint",
                        "soa_workflow_status",
                    )
                }
                for assessment in data.get("assessment_snapshots", [])
            ]
        elif snapshot.snapshot_version == LEGACY_IMPLEMENTATION_SNAPSHOT_VERSION:
            data["assessment_snapshots"] = [
                {
                    key: value
                    for key, value in assessment.items()
                    if key
                    not in (
                        "implementation_fingerprint",
                        "implementation_status",
                        "control_owner_id",
                        "effectiveness_result",
                    )
                }
                for assessment in data.get("assessment_snapshots", [])
            ]
        elif snapshot.snapshot_version == LEGACY_GOVERNANCE_SNAPSHOT_VERSION:
            data["risk_overview"] = {
                **data.get("risk_overview", {}),
                "risks": [
                    {
                        key: value
                        for key, value in risk.items()
                        if key
                        not in (
                            "methodology_id",
                            "methodology_version",
                            "appetite_profile_id",
                            "appetite_profile_version",
                            "acceptance_criterion_id",
                            "acceptance_criterion_version",
                            "criterion_status",
                            "criterion_result",
                        )
                    }
                    for risk in data.get("risk_overview", {}).get("risks", [])
                ],
            }
        elif snapshot.snapshot_version == LEGACY_ASSET_SNAPSHOT_VERSION:
            data["risk_overview"] = {
                **data.get("risk_overview", {}),
                "risks": [
                    {
                        key: value
                        for key, value in risk.items()
                        if key not in ("assets",)
                    }
                    for risk in data.get("risk_overview", {}).get("risks", [])
                ],
            }
        elif snapshot.snapshot_version == LEGACY_RISK_SNAPSHOT_VERSION:
            data["risk_overview"] = {
                **data.get("risk_overview", {}),
                "risks": [
                    {
                        key: value
                        for key, value in risk.items()
                        if key
                        not in (
                            "residual_likelihood",
                            "residual_impact",
                            "residual_confidence",
                            "treatment_effectiveness_result",
                            "acceptance_status",
                            "residual_assessed_at",
                            "evidence_ids",
                            "methodology_id",
                            "methodology_version",
                            "appetite_profile_id",
                            "appetite_profile_version",
                            "acceptance_criterion_id",
                            "acceptance_criterion_version",
                            "criterion_status",
                            "criterion_result",
                            "assets",
                        )
                    }
                    for risk in data.get("risk_overview", {}).get("risks", [])
                ],
            }
        canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class AssessmentReportService:
    """Generate, persist and read immutable assessment report snapshots."""

    # ------------------------------------------------------------------
    # Asset context helpers (TASK 7.6.1)
    # ------------------------------------------------------------------

    @staticmethod
    def _load_asset_links(db: Session, project_id: str) -> dict[str, list]:
        """Return {risk_id: [InformationAsset, ...]} for the project."""
        links = (
            db.query(AssetRiskLink)
            .filter(AssetRiskLink.project_id == project_id)
            .order_by(AssetRiskLink.created_at.asc())
            .all()
        )
        by_risk: dict[str, list] = {}
        cache: dict[str, InformationAsset] = {}
        for link in links:
            asset = cache.get(link.asset_id)
            if asset is None:
                asset = (
                    db.query(InformationAsset)
                    .filter(
                        InformationAsset.id == link.asset_id,
                        InformationAsset.project_id == project_id,
                    )
                    .one_or_none()
                )
                if asset is not None:
                    cache[link.asset_id] = asset
            if asset is not None:
                by_risk.setdefault(link.risk_id, []).append(asset)
        return by_risk

    @staticmethod
    def _asset_fingerprint(asset: InformationAsset) -> str:
        payload = {
            "asset_id": asset.id,
            "asset_code": asset.asset_code,
            "name": asset.name,
            "category": asset.category,
            "business_criticality": asset.business_criticality,
            "information_classification": asset.information_classification,
            "confidentiality": asset.confidentiality,
            "integrity": asset.integrity,
            "availability": asset.availability,
            "status": asset.status,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @staticmethod
    def _asset_contexts(assets: list) -> list[ReportAssetContext]:
        contexts: list[ReportAssetContext] = []
        for asset in assets:
            contexts.append(
                ReportAssetContext(
                    asset_id=asset.id,
                    asset_code=asset.asset_code,
                    name=asset.name,
                    category=asset.category,
                    business_criticality=asset.business_criticality,
                    information_classification=asset.information_classification,
                    confidentiality=asset.confidentiality,
                    integrity=asset.integrity,
                    availability=asset.availability,
                    relation_type="AFFECTS",
                    asset_fingerprint=AssessmentReportService._asset_fingerprint(asset),
                )
            )
        return contexts

    # ------------------------------------------------------------------
    # Generation
    # ------------------------------------------------------------------

    @staticmethod
    def generate_report(
        db: Session,
        user_context: UserContext,
        project_id: str,
        *,
        document_ids: list[str] | None = None,
        analysis_ids: list[str] | None = None,
        title: str | None = None,
        report_type: ReportType = DEFAULT_REPORT_TYPE,
    ) -> AssessmentReportView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_permission(Permission.RUN_ANALYSIS)
        trusted.require_project_access(project_id)

        project = db.query(Project).filter(Project.id == project_id).one_or_none()
        if project is None:
            raise ReportIntegrityError("Project not found.")

        return AssessmentReportService._generate(
            db,
            trusted,
            project,
            document_ids=document_ids,
            analysis_ids=analysis_ids,
            title=title,
            report_type=report_type,
            supersedes_report_id=None,
        )

    @staticmethod
    def generate_new_version(
        db: Session,
        user_context: UserContext,
        project_id: str,
        report_id: str,
        *,
        title: str | None = None,
    ) -> AssessmentReportView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_permission(Permission.RUN_ANALYSIS)
        trusted.require_project_access(project_id)

        previous = AssessmentReportService._get_scoped(db, project_id, report_id)
        previous_snapshot = AssessmentReportService._parse_snapshot(previous)
        project = db.query(Project).filter(Project.id == project_id).one()
        return AssessmentReportService._generate(
            db,
            trusted,
            project,
            document_ids=previous_snapshot.document_ids or None,
            analysis_ids=previous_snapshot.analysis_ids or None,
            title=title or previous.title,
            report_type=ReportType(previous.report_type),
            supersedes_report_id=previous.id,
        )

    @staticmethod
    def _generate(
        db: Session,
        trusted: UserContext,
        project: Project,
        *,
        document_ids: list[str] | None,
        analysis_ids: list[str] | None,
        title: str | None,
        report_type: ReportType,
        supersedes_report_id: str | None,
    ) -> AssessmentReportView:
        project_id = project.id
        analyses = AssessmentReportService._resolve_analyses(
            db, project_id, document_ids, analysis_ids
        )
        analysis_id_list = [a.analysis_id for a in analyses]
        document_id_list = AssessmentReportService._resolve_documents(
            db, project_id, analyses, document_ids
        )

        findings = AssessmentReportService._load_findings(db, project_id, analysis_id_list)
        evidence_by_finding, locations_by_evidence, history_by_finding = (
            AssessmentReportService._load_evidence_and_history(
                db, project_id, findings
            )
        )
        document_names, document_status, document_types = (
            AssessmentReportService._load_documents(
                db, project_id, document_id_list, findings
            )
        )
        results = AssessmentReportService._load_results(db, analyses)
        risks = (
            db.query(Risk)
            .filter(Risk.project_id == project_id)
            .order_by(Risk.created_at.asc())
            .all()
        )
        asset_links_by_risk = AssessmentReportService._load_asset_links(db, project_id)
        evidence_provenance, excluded_provenance = (
            AssessmentReportService._load_passage_provenance(
                db, project_id, document_id_list
            )
        )
        assessment_snapshots = AssessmentReportService._load_assessment_snapshots(
            db, project_id
        )

        generated_at = _now()
        report_id = str(uuid.uuid4())
        last = (
            db.query(AssessmentReport)
            .filter(
                AssessmentReport.project_id == project_id,
                AssessmentReport.report_type == report_type.value,
            )
            .order_by(AssessmentReport.version.desc())
            .first()
        )
        version = (last.version + 1) if last is not None else 1
        if supersedes_report_id is None and last is not None:
            supersedes_report_id = last.id

        report_title = title or f"{DEFAULT_REPORT_TITLE} — {project.name}"
        snapshot = ReportSnapshotBuilder.build(
            project=project,
            report_id=report_id,
            report_title=report_title,
            report_type=report_type.value,
            standard_edition=DEFAULT_ISO27001_PROFILE.standard_edition,
            profile_id=DEFAULT_ISO27001_PROFILE.profile_id,
            profile_version=DEFAULT_ISO27001_PROFILE.version,
            generated_at=generated_at,
            report_version=version,
            initiator_user_id=trusted.user_id,
            analysis_ids=analysis_id_list,
            document_ids=document_id_list,
            analyses=analyses,
            results=results,
            findings=findings,
            evidence_by_finding=evidence_by_finding,
            locations_by_evidence=locations_by_evidence,
            history_by_finding=history_by_finding,
            document_names=document_names,
document_status=document_status,
            document_types=document_types,
            risks=risks,
            asset_links_by_risk=asset_links_by_risk,
            evidence_provenance=evidence_provenance,
            excluded_provenance=excluded_provenance,
            assessment_snapshots=assessment_snapshots,
        )

        row = AssessmentReport(
            id=report_id,
            project_id=project_id,
            supersedes_report_id=supersedes_report_id,
            title=report_title,
            report_type=report_type.value,
            status=ReportStatus.FINAL.value,
            version=version,
            author_user_id=trusted.user_id,
            standard_edition=snapshot.standard_edition,
            profile_id=snapshot.profile_id,
            profile_version=snapshot.profile_version,
            analysis_ids_json=json.dumps(analysis_id_list),
            document_ids_json=json.dumps(document_id_list),
            snapshot_json=snapshot.model_dump_json(),
            snapshot_version=snapshot.snapshot_version,
            content_fingerprint=snapshot.content_fingerprint,
        )
        db.add(row)
        db.flush()

        AuditLogger.log_action(
            db,
            project_id,
            AuditAction.ASSESSMENT_REPORT_GENERATED,
            "AssessmentReport",
            row.id,
            trusted.user_id,
            new_state={
                "version": version,
                "analysis_count": len(analyses),
                "document_count": len(document_id_list),
                "finding_count": len(findings),
                "snapshot_version": snapshot.snapshot_version,
                "provenance_control_count": len(evidence_provenance),
                "excluded_provenance_count": len(excluded_provenance),
                "content_fingerprint": snapshot.content_fingerprint,
            },
            comment=f"report_type={report_type.value}",
        )
        db.flush()
        return AssessmentReportService._to_view(row, snapshot)

    @staticmethod
    def list_scope_options(
        db: Session, user_context: UserContext, project_id: str
    ) -> ReportScopeOptions:
        """Return the documents and analyses a report may be scoped to."""

        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)

        documents = (
            db.query(Document)
            .filter(Document.project_id == project_id)
            .order_by(Document.uploaded_at.asc())
            .all()
        )
        analyses = (
            db.query(SemanticAnalysisRun)
            .filter(SemanticAnalysisRun.project_id == project_id)
            .order_by(SemanticAnalysisRun.created_at.asc())
            .all()
        )
        return ReportScopeOptions(
            documents=[
                ReportScopeOption(
                    option_id=d.id,
                    label=d.filename,
                    detail=f"{d.file_type} · {d.extraction_status}",
                )
                for d in documents
            ],
            analyses=[
                ReportScopeOption(
                    option_id=a.analysis_id,
                    label=a.analysis_id,
                    detail=f"{a.profile_id} v{a.profile_version} · {a.status}",
                )
                for a in analyses
            ],
        )

    # ------------------------------------------------------------------
    # Reads
    # ------------------------------------------------------------------

    @staticmethod
    def get_report(
        db: Session, user_context: UserContext, project_id: str, report_id: str
    ) -> AssessmentReportView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        row = AssessmentReportService._get_scoped(db, project_id, report_id)
        return AssessmentReportService._to_view(row, AssessmentReportService._parse_snapshot(row))

    @staticmethod
    def list_reports(
        db: Session,
        user_context: UserContext,
        project_id: str,
        *,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[AssessmentReportSummary]:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)

        rows = (
            db.query(AssessmentReport)
            .filter(AssessmentReport.project_id == project_id)
            .order_by(AssessmentReport.created_at.desc())
            .all()
        )
        latest_by_type: dict[str, int] = {}
        for row in rows:
            current = latest_by_type.get(row.report_type, -1)
            if row.version > current:
                latest_by_type[row.report_type] = row.version

        summaries: list[AssessmentReportSummary] = []
        for row in rows:
            snapshot = AssessmentReportService._parse_snapshot(row)
            summaries.append(
                AssessmentReportSummary(
                    report_id=row.id,
                    title=row.title,
                    report_type=row.report_type,
                    status=row.status,
                    version=row.version,
                    supersedes_report_id=row.supersedes_report_id,
                    author_user_id=row.author_user_id,
                    created_at=row.created_at,
                    analysis_count=len(snapshot.analysis_ids),
                    document_count=len(snapshot.document_ids),
                    finding_count=snapshot.findings_overview.total,
                    is_latest=row.version == latest_by_type.get(row.report_type),
                )
            )
        if offset:
            summaries = summaries[offset:]
        if limit is not None:
            summaries = summaries[:limit]
        return summaries

    @staticmethod
    def get_report_sources(
        db: Session, user_context: UserContext, project_id: str, report_id: str
    ) -> ReportSources:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        row = AssessmentReportService._get_scoped(db, project_id, report_id)
        snapshot = AssessmentReportService._parse_snapshot(row)
        return ReportSources(
            report_id=row.id,
            analysis_ids=list(snapshot.analysis_ids),
            document_ids=list(snapshot.document_ids),
            finding_ids=[f.finding_id for f in snapshot.detailed_findings],
            evidence_ids=[e.evidence_id for e in snapshot.evidence_register],
            source_location_count=sum(
                len(e.source_locations) for e in snapshot.evidence_register
            ),
        )

    # ------------------------------------------------------------------
    # Scope resolution & integrity
    # ------------------------------------------------------------------

    @staticmethod
    def _resolve_analyses(
        db: Session,
        project_id: str,
        document_ids: list[str] | None,
        analysis_ids: list[str] | None,
    ) -> list[SemanticAnalysisRun]:
        if document_ids:
            requested = set(document_ids)
            found = (
                db.query(Document.id)
                .filter(Document.project_id == project_id, Document.id.in_(requested))
                .all()
            )
            if {r[0] for r in found} != requested:
                raise ReportIntegrityError(
                    "One or more requested documents do not belong to this project."
                )

        query = db.query(SemanticAnalysisRun).filter(
            SemanticAnalysisRun.project_id == project_id
        )
        if analysis_ids is not None:
            query = query.filter(SemanticAnalysisRun.analysis_id.in_(analysis_ids))
        if document_ids is not None:
            query = query.filter(SemanticAnalysisRun.document_id.in_(document_ids))
        analyses = query.order_by(SemanticAnalysisRun.created_at.asc()).all()

        if analysis_ids is not None:
            found_ids = {a.analysis_id for a in analyses}
            missing = set(analysis_ids) - found_ids
            if missing:
                raise ReportIntegrityError(
                    "One or more requested analyses do not belong to this project: "
                    + ", ".join(sorted(missing))
                )
        return analyses

    @staticmethod
    def _resolve_documents(
        db: Session,
        project_id: str,
        analyses: list[SemanticAnalysisRun],
        document_ids: list[str] | None,
    ) -> list[str]:
        ids: list[str] = []
        if document_ids is not None:
            ids.extend(document_ids)
        for analysis in analyses:
            if analysis.document_id and analysis.document_id not in ids:
                ids.append(analysis.document_id)
        # Deterministic order, de-duplicated.
        return sorted(set(ids))

    @staticmethod
    def _load_findings(db: Session, project_id: str, analysis_ids: list[str]) -> list:
        if not analysis_ids:
            return []
        rows = (
            db.query(Finding)
            .filter(
                Finding.project_id == project_id,
                Finding.analysis_id.in_(analysis_ids),
            )
            .order_by(Finding.created_at.asc(), Finding.id.asc())
            .all()
        )
        return [FindingsService._to_view(db, row) for row in rows]

    @staticmethod
    def _load_evidence_and_history(db: Session, project_id: str, findings: list):
        finding_ids = [f.finding_id for f in findings]
        evidence_by_finding: dict[str, list] = {}
        locations_by_evidence: dict[str, list] = {}
        history_by_finding: dict[str, list] = {}

        if not finding_ids:
            return evidence_by_finding, locations_by_evidence, history_by_finding

        evidence_rows = (
            db.query(Evidence).filter(Evidence.finding_id.in_(finding_ids)).all()
        )
        evidence_ids: list[str] = []
        for ev in evidence_rows:
            if ev.project_id != project_id:
                raise ReportIntegrityError(
                    f"Evidence '{ev.id}' does not belong to this project."
                )
            evidence_by_finding.setdefault(ev.finding_id, []).append(
                FindingsService._evidence_view(ev)
            )
            evidence_ids.append(ev.id)

        if evidence_ids:
            location_rows = (
                db.query(EvidenceSourceLocation)
                .filter(EvidenceSourceLocation.evidence_id.in_(evidence_ids))
                .order_by(EvidenceSourceLocation.prepared_start.asc())
                .all()
            )
            project_doc_ids = {
                d[0]
                for d in db.query(Document.id)
                .filter(Document.project_id == project_id)
                .all()
            }
            for loc in location_rows:
                if loc.document_id is not None and loc.document_id not in project_doc_ids:
                    raise ReportIntegrityError(
                        f"Source location '{loc.id}' references a document outside "
                        "this project."
                    )
                locations_by_evidence.setdefault(loc.evidence_id, []).append(
                    FindingsService._source_location_view(loc)
                )

        history_rows = (
            db.query(AuditLog)
            .filter(
                AuditLog.project_id == project_id,
                AuditLog.entity_type == "Finding",
                AuditLog.entity_id.in_(finding_ids),
            )
            .order_by(AuditLog.timestamp.asc())
            .all()
        )
        for row in history_rows:
            history_by_finding.setdefault(row.entity_id, []).append(
                FindingsService._history_entry(row)
            )
        return evidence_by_finding, locations_by_evidence, history_by_finding

    @staticmethod
    def _review_status(value: str | None) -> ReportEvidenceReviewStatus:
        try:
            return ReportEvidenceReviewStatus(value)
        except (TypeError, ValueError):
            return ReportEvidenceReviewStatus.PROPOSED

    @staticmethod
    def _load_passage_provenance(
        db: Session, project_id: str, document_ids: list[str]
    ) -> tuple[list[ReportControlProvenance], list[ReportPassageEvidenceProvenance]]:
        """Build immutable passage and legacy document provenance.

        All reads are project-scoped. The returned records are plain Pydantic
        values; no live row is referenced by the snapshot.
        """

        if not document_ids:
            return [], []

        evidence_rows = (
            db.query(PassageEvidence)
            .filter(
                PassageEvidence.project_id == project_id,
                PassageEvidence.document_id.in_(document_ids),
            )
            .order_by(PassageEvidence.created_at.asc(), PassageEvidence.id.asc())
            .all()
        )
        evidence_ids = [row.id for row in evidence_rows]
        link_rows = (
            db.query(PassageEvidenceControlLink)
            .filter(
                PassageEvidenceControlLink.project_id == project_id,
                PassageEvidenceControlLink.passage_evidence_id.in_(evidence_ids),
            )
            .order_by(
                PassageEvidenceControlLink.created_at.asc(),
                PassageEvidenceControlLink.id.asc(),
            )
            .all()
            if evidence_ids
            else []
        )
        links_by_evidence: dict[str, list[PassageEvidenceControlLink]] = {}
        for link in link_rows:
            links_by_evidence.setdefault(link.passage_evidence_id, []).append(link)

        passage_ids = [row.passage_id for row in evidence_rows if row.passage_id]
        passage_rows = (
            db.query(DocumentPassage)
            .filter(
                DocumentPassage.project_id == project_id,
                DocumentPassage.id.in_(passage_ids),
            )
            .all()
            if passage_ids
            else []
        )
        passages = {row.id: row for row in passage_rows}

        document_rows = (
            db.query(Document)
            .filter(
                Document.project_id == project_id,
                Document.id.in_(document_ids),
            )
            .all()
        )
        documents = {row.id: row for row in document_rows}

        section_keys = {
            row.section_key for row in evidence_rows if row.section_key
        }
        section_rows = (
            db.query(DocumentSection)
            .filter(
                DocumentSection.project_id == project_id,
                DocumentSection.document_id.in_(document_ids),
                DocumentSection.section_key.in_(section_keys),
            )
            .all()
            if section_keys
            else []
        )
        sections = {
            (row.document_id, row.section_key): row for row in section_rows
        }

        control_ids = {link.control_id for link in link_rows}
        control_rows = (
            db.query(ISOControl).filter(ISOControl.id.in_(control_ids)).all()
            if control_ids
            else []
        )
        controls = {row.id: row for row in control_rows}

        grouped: dict[str, list[ReportPassageEvidenceProvenance]] = {}
        excluded: list[ReportPassageEvidenceProvenance] = []

        for evidence in evidence_rows:
            passage = passages.get(evidence.passage_id)
            document = documents.get(evidence.document_id)
            section = sections.get((evidence.document_id, evidence.section_key))
            source_integrity = ReportSourceIntegrity(
                PassageEvidenceService.source_status(evidence, passage)
            )
            evidence_status = AssessmentReportService._review_status(evidence.status)
            excerpt = (
                evidence.source_quote[:500] if evidence.source_quote else None
            )
            for link in links_by_evidence.get(evidence.id, []):
                control = controls.get(link.control_id)
                record = ReportPassageEvidenceProvenance(
                    provenance_id=f"{evidence.id}:{link.control_id}",
                    evidence_id=evidence.id,
                    evidence_type=ReportEvidenceType.PASSAGE,
                    control_id=link.control_id,
                    control_title=control.title if control is not None else None,
                    document_id=evidence.document_id,
                    document_filename=(
                        document.filename if document is not None else None
                    ),
                    section_id=section.id if section is not None else None,
                    section_key=evidence.section_key,
                    passage_id=evidence.passage_id,
                    passage_key=evidence.passage_key,
                    start_offset=evidence.start_offset,
                    end_offset=evidence.end_offset,
                    content_hash=evidence.content_hash,
                    excerpt=excerpt,
                    source_quote=evidence.source_quote,
                    evidence_status=evidence_status,
                    source_integrity=source_integrity,
                    origin=evidence.origin,
                    created_by=evidence.created_by,
                    created_at=evidence.created_at,
                    reviewed_by=evidence.reviewed_by,
                    reviewed_at=evidence.reviewed_at,
                    review_notes=evidence.review_notes,
                    link_id=link.id,
                    mapping_source=link.mapping_source,
                    mapping_reason=link.mapping_reason,
                    confidence_score=link.confidence_score,
                    link_review_status=AssessmentReportService._review_status(
                        link.review_status
                    ),
                    link_reviewed_by=link.reviewed_by,
                    link_reviewed_at=link.reviewed_at,
                    link_created_by=link.created_by,
                    link_created_at=link.created_at,
                )
                if evidence.status == "REJECTED":
                    excluded.append(record)
                else:
                    grouped.setdefault(link.control_id, []).append(record)

        legacy_links = (
            db.query(ControlEvidenceLink)
            .filter(
                ControlEvidenceLink.project_id == project_id,
                ControlEvidenceLink.evidence_id.in_(document_ids),
            )
            .order_by(
                ControlEvidenceLink.created_at.asc(),
                ControlEvidenceLink.id.asc(),
            )
            .all()
        )
        legacy_control_ids = {link.control_id for link in legacy_links}
        legacy_controls = (
            db.query(ISOControl)
            .filter(ISOControl.id.in_(legacy_control_ids))
            .all()
            if legacy_control_ids
            else []
        )
        legacy_control_map = {row.id: row for row in legacy_controls}
        for link in legacy_links:
            document = documents.get(link.evidence_id)
            control = legacy_control_map.get(link.control_id)
            status = AssessmentReportService._review_status(link.review_status)
            record = ReportPassageEvidenceProvenance(
                provenance_id=f"legacy:{link.id}",
                evidence_id=link.evidence_id,
                evidence_type=ReportEvidenceType.LEGACY_DOCUMENT,
                control_id=link.control_id,
                control_title=control.title if control is not None else None,
                document_id=link.evidence_id,
                document_filename=(
                    document.filename if document is not None else None
                ),
                section_id=None,
                section_key=None,
                passage_id=None,
                passage_key=None,
                start_offset=None,
                end_offset=None,
                content_hash=None,
                excerpt=None,
                source_quote=None,
                evidence_status=status,
                source_integrity=ReportSourceIntegrity.LEGACY,
                origin=None,
                created_by=None,
                created_at=link.created_at,
                reviewed_by=link.reviewed_by,
                reviewed_at=link.reviewed_at,
                review_notes=link.review_notes,
                link_id=link.id,
                mapping_source=link.mapping_source,
                mapping_reason=link.mapping_reason,
                confidence_score=link.confidence_score,
                link_review_status=status,
                link_reviewed_by=link.reviewed_by,
                link_reviewed_at=link.reviewed_at,
                link_created_by=None,
                link_created_at=link.created_at,
            )
            if status == ReportEvidenceReviewStatus.REJECTED:
                excluded.append(record)
            else:
                grouped.setdefault(link.control_id, []).append(record)

        provenance = [
            ReportControlProvenance(
                control_id=control_id,
                control_title=(
                    controls[control_id].title
                    if control_id in controls
                    else legacy_control_map.get(control_id).title
                    if control_id in legacy_control_map
                    else None
                ),
                evidence=sorted(
                    grouped[control_id],
                    key=lambda item: (
                        item.evidence_type.value,
                        item.evidence_id,
                        item.link_id or "",
                    ),
                ),
            )
            for control_id in sorted(grouped)
        ]
        excluded.sort(
            key=lambda item: (
                item.evidence_type.value,
                item.evidence_id,
                item.link_id or "",
            )
        )
        return provenance, excluded

    @staticmethod
    def _load_assessment_snapshots(
        db: Session, project_id: str
    ) -> list[ReportAssessmentSnapshot]:
        from iso_assistant.services.compliance_assessment_service import (
            ComplianceAssessmentService,
        )

        rows = (
            db.query(AssessmentSnapshot)
            .filter(AssessmentSnapshot.project_id == project_id)
            .order_by(
                AssessmentSnapshot.control_id.asc(),
                AssessmentSnapshot.snapshot_version.asc(),
            )
            .all()
        )
        latest: dict[str, AssessmentSnapshot] = {}
        for row in rows:
            latest[row.control_id] = row
        controls = {
            row.id: row.title
            for row in db.query(ISOControl)
            .filter(ISOControl.id.in_(list(latest)))
            .all()
        }
        result: list[ReportAssessmentSnapshot] = []
        for control_id in sorted(latest):
            row = latest[control_id]
            evidence = json.loads(row.evidence_provenance_json or "[]")
            criteria = json.loads(row.criteria_json or "[]")
            conflicts = json.loads(row.conflicts_json or "[]")
            criterion_set = None
            if row.criterion_set_id:
                from iso_assistant.db.models import AssessmentCriterionSet

                criterion_set = db.query(AssessmentCriterionSet).filter(
                    AssessmentCriterionSet.id == row.criterion_set_id
                ).first()
            soa_version = None
            if row.soa_version_id:
                from iso_assistant.db.models import SoAVersion

                soa_version = db.query(SoAVersion).filter(
                    SoAVersion.id == row.soa_version_id
                ).first()
            from iso_assistant.soa.implementation_service import (
                ControlImplementationService,
            )

            implementation_fingerprint = (
                ControlImplementationService.implementation_fingerprint(
                    db, row.project_id, row.control_id
                )
            )
            result.append(
                ReportAssessmentSnapshot(
                    snapshot_id=row.id,
                    control_id=row.control_id,
                    control_title=controls.get(row.control_id),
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
                        row.completeness_status or "NOT_PROVIDED"
                    ),
                    source_verification_status=(
                        row.source_verification_status or "UNVERIFIED"
                    ),
                    conflicts=conflicts,
                    soa_version_id=row.soa_version_id,
                    soa_fingerprint=row.soa_fingerprint,
                    soa_workflow_status=row.soa_workflow_status,
                    implementation_fingerprint=row.implementation_fingerprint,
                    implementation_status=row.implementation_status,
                    control_owner_id=row.control_owner_id,
                    effectiveness_result=row.effectiveness_result,
                    approval_status=row.approval_status,
                    approved_by=row.approved_by,
                    approved_at=row.approved_at,
                    created_by=row.created_by,
                    created_at=row.created_at,
                    supersedes_snapshot_id=row.supersedes_snapshot_id,
                    finding_ids=[
                        str(item)
                        for item in json.loads(row.finding_ids_json or "[]")
                    ],
                    accepted_evidence_count=sum(
                        1 for item in evidence if item.get("accepted_current")
                    ),
                    stale_source_count=sum(
                        1
                        for item in evidence
                        if item.get("source_status") == "STALE"
                    ),
                    missing_source_count=sum(
                        1
                        for item in evidence
                        if item.get("source_status") == "MISSING"
                    ),
                    is_stale=(
                        ComplianceAssessmentService.compute_evidence_fingerprint(
                            db,
                            project_id,
                            row.control_id,
                            criteria,
                            criterion_set,
                            soa_version,
                            implementation_fingerprint,
                        )
                        != row.evidence_fingerprint
                    ),
                )
            )
        return result

    @staticmethod
    def _load_documents(db: Session, project_id: str, document_ids: list[str], findings):
        ids = set(document_ids)
        for finding in findings:
            if finding.document_id:
                ids.add(finding.document_id)
        rows = (
            db.query(Document)
            .filter(Document.project_id == project_id, Document.id.in_(ids))
            .all()
            if ids
            else []
        )
        names = {row.id: row.filename for row in rows}
        status = {row.id: row.extraction_status for row in rows}
        types = {row.id: row.file_type for row in rows}
        return names, status, types

    @staticmethod
    def _load_results(
        db: Session, analyses: list[SemanticAnalysisRun]
    ) -> dict[str, SemanticAnalysisResult]:
        results: dict[str, SemanticAnalysisResult] = {}
        for analysis in analyses:
            try:
                results[analysis.analysis_id] = SemanticAnalysisResult.model_validate_json(
                    analysis.result_json
                )
            except Exception:  # noqa: BLE001 - malformed stored result is a limitation
                logger.warning(
                    "Could not parse stored analysis result for %s", analysis.analysis_id
                )
        return results

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _get_scoped(db: Session, project_id: str, report_id: str) -> AssessmentReport:
        row = (
            db.query(AssessmentReport)
            .filter(
                AssessmentReport.id == report_id,
                AssessmentReport.project_id == project_id,
            )
            .one_or_none()
        )
        if row is None:
            raise ReportNotFoundError(
                f"Report '{report_id}' was not found in project '{project_id}'."
            )
        return row

    @staticmethod
    def _parse_snapshot(row: AssessmentReport) -> AssessmentReportSnapshot:
        try:
            snapshot = AssessmentReportSnapshot.model_validate_json(row.snapshot_json)
        except Exception as exc:
            raise ReportSnapshotError(
                f"Stored snapshot for report '{row.id}' is invalid."
            ) from exc
        if snapshot.snapshot_version != row.snapshot_version:
            raise ReportSnapshotError(
                f"Snapshot version mismatch for report '{row.id}'."
            )
        if snapshot.snapshot_version not in SUPPORTED_SNAPSHOT_VERSIONS:
            raise ReportSnapshotError(
                f"Unsupported snapshot version '{snapshot.snapshot_version}'."
            )
        return snapshot

    @staticmethod
    def _to_view(
        row: AssessmentReport, snapshot: AssessmentReportSnapshot
    ) -> AssessmentReportView:
        return AssessmentReportView(
            report_id=row.id,
            project_id=row.project_id,
            title=row.title,
            report_type=row.report_type,
            status=row.status,
            version=row.version,
            supersedes_report_id=row.supersedes_report_id,
            author_user_id=row.author_user_id,
            standard_edition=row.standard_edition,
            profile_id=row.profile_id,
            profile_version=row.profile_version,
            created_at=row.created_at,
            snapshot=snapshot,
        )


__all__ = [
    "LEGACY_SNAPSHOT_VERSION",
    "SNAPSHOT_VERSION",
    "SUPPORTED_SNAPSHOT_VERSIONS",
    "AssessmentReportService",
    "ReportSnapshotBuilder",
]
