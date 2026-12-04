from __future__ import annotations

from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from iso_assistant.analysis.persistence import SemanticAnalysisRepository
from iso_assistant.config import settings
from iso_assistant.constants import Permission
from iso_assistant.db.models import (
    Document,
    DocumentPassage,
    ISOControl,
    PassageEvidence,
    PassageEvidenceControlLink,
    Project,
)
from iso_assistant.domain_config import (
    UnauthorizedActionError,
    UserContext,
    require_trusted_context,
)
from iso_assistant.services.assessment_report_export_service import (
    AssessmentReportExportService,
)
from iso_assistant.services.assessment_report_service import AssessmentReportService
from iso_assistant.services.document_service import DocumentService
from iso_assistant.services.findings_service import FindingsService
from iso_assistant.services.risk_assessment_service import RiskAssessmentService
from iso_assistant.services.workflow_history_service import (
    WorkflowHistoryError,
    WorkflowHistoryService,
)

__all__ = [
    "AnalysisHistoryEntry",
    "DocumentControlImplementationSummary",
    "DocumentEvidenceSummary",
    "DocumentFindingSummary",
    "DocumentOverview",
    "DocumentRelatedReportSummary",
    "DocumentRelatedRiskSummary",
    "DocumentSourceLocationSummary",
    "DocumentWorkflowProgress",
    "DocumentWorkspace",
    "DocumentWorkspaceError",
    "DocumentWorkspaceNotFoundError",
    "DocumentWorkspaceService",
    "WorkflowStageEntry",
]


class DocumentWorkspaceError(RuntimeError):
    pass


class DocumentWorkspaceNotFoundError(DocumentWorkspaceError):
    pass


class DocumentOverview(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    document_id: str
    filename: str
    document_type: str
    project_id: str
    project_name: str
    uploaded_at: datetime
    extraction_status: str
    file_size_bytes: int
    content_available: bool


class AnalysisHistoryEntry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    analysis_id: str
    workflow_run_id: str | None
    profile_id: str
    profile_version: str
    status: str
    created_at: datetime
    workflow_status: str | None
    workflow_started_at: datetime | None
    workflow_finished_at: datetime | None
    finding_count: int


class DocumentFindingSummary(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    finding_id: str
    title: str
    category: str
    severity: str | None
    status: str
    analysis_id: str
    workflow_run_id: str | None
    evidence_count: int


class DocumentSourceLocationSummary(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    element_type: str
    page_number: int | None
    paragraph_index: int | None
    sheet_name: str | None
    cell_address: str | None
    table_index: int | None
    row_index: int | None
    column_index: int | None


class DocumentEvidenceSummary(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    evidence_id: str
    finding_id: str
    source_quote: str
    start_offset: int
    end_offset: int
    page_number: int | None
    section: str | None
    source_locations: list[DocumentSourceLocationSummary]


class DocumentRelatedRiskSummary(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    risk_id: str
    title: str
    treatment_status: str
    current_risk_level: str | None
    residual_risk_level: str | None
    treatment_progress: int
    review_required: bool
    review_overdue: bool
    overdue_actions: int
    source_finding_ids: list[str]


class DocumentRelatedReportSummary(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    report_id: str
    title: str
    report_type: str
    status: str
    version: int
    created_at: datetime
    supersedes_report_id: str | None
    is_latest: bool
    matched_by: list[str]


class WorkflowStageEntry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    stage: str
    status: str
    detail: str
    action_label: str | None = None
    action_target: str | None = None
    action_id: str | None = None


class DocumentWorkflowProgress(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    stages: list[WorkflowStageEntry]
    current_stage: str
    next_action_label: str
    next_action_target: str | None
    next_action_id: str | None
    export_count: int


class DocumentControlImplementationSummary(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    implementation_id: str
    control_id: str
    control_title: str | None
    owner_user_id: str | None
    implementation_status: str
    effectiveness_result: str
    overdue: bool
    next_review_at: datetime | None
    evidence_count: int
    stale_evidence_count: int
    linked_risk_count: int
    linked_treatment_count: int


class DocumentWorkspace(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    overview: DocumentOverview
    analyses: list[AnalysisHistoryEntry]
    findings: list[DocumentFindingSummary]
    evidence: list[DocumentEvidenceSummary]
    risks: list[DocumentRelatedRiskSummary]
    reports: list[DocumentRelatedReportSummary]
    control_implementations: list[DocumentControlImplementationSummary]
    finding_status_counts: dict[str, int]
    analysis_count: int
    finding_count: int
    evidence_count: int
    risk_count: int
    report_count: int
    control_implementation_count: int
    export_count: int
    workflow: DocumentWorkflowProgress


class DocumentWorkspaceService:
    @staticmethod
    def get_workspace(
        db: Session,
        user_context: UserContext,
        project_id: str,
        document_id: str,
    ) -> DocumentWorkspace:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)

        try:
            document = DocumentService.get_document(
                db, document_id, user_context=user_context
            )
        except UnauthorizedActionError as exc:
            raise DocumentWorkspaceNotFoundError("Document is not available.") from exc
        if document is None or document.project_id != project_id:
            raise DocumentWorkspaceNotFoundError("Document is not available.")
        project = db.get(Project, project_id)
        if project is None:
            raise DocumentWorkspaceNotFoundError("Document is not available.")

        analyses = SemanticAnalysisRepository.list_by_document(
            db, project_id, document_id
        )
        findings = FindingsService.list_findings(
            db,
            user_context,
            project_id,
            document_id=document_id,
            sort_desc=True,
        )
        finding_ids = {finding.finding_id for finding in findings}
        evidence_ids = {
            evidence.evidence_id
            for finding in findings
            for evidence in finding.evidence
        }

        analysis_entries = [
            DocumentWorkspaceService._analysis_entry(
                db, user_context, project_id, analysis, findings
            )
            for analysis in analyses
        ]
        finding_entries = [
            DocumentFindingSummary(
                finding_id=finding.finding_id,
                title=finding.title,
                category=finding.category.value,
                severity=finding.severity,
                status=finding.status.value,
                analysis_id=finding.analysis_id,
                workflow_run_id=finding.workflow_run_id,
                evidence_count=len(finding.evidence),
            )
            for finding in findings
        ]
        evidence_entries = DocumentWorkspaceService._evidence_entries(
            db, user_context, project_id, findings
        )
        risk_entries = DocumentWorkspaceService._related_risks(
            db, user_context, project_id, finding_ids
        )
        report_entries = DocumentWorkspaceService._related_reports(
            db, user_context, project_id, document_id, finding_ids, evidence_ids
        )
        export_count = sum(
            len(
                AssessmentReportExportService.list_exports(
                    db, user_context, project_id, report.report_id
                )
            )
            for report in report_entries
        )
        control_implementations = DocumentWorkspaceService._control_implementations(
            db, user_context, project_id, document_id
        )

        status_counts: dict[str, int] = {}
        for finding in findings:
            value = finding.status.value
            status_counts[value] = status_counts.get(value, 0) + 1

        content_available = DocumentWorkspaceService._content_available(document)
        workflow = DocumentWorkspaceService._workflow_progress(
            document=document,
            content_available=content_available,
            analyses=analysis_entries,
            findings=findings,
            risks=risk_entries,
            reports=report_entries,
            status_counts=status_counts,
            export_count=export_count,
        )

        return DocumentWorkspace(
            overview=DocumentOverview(
                document_id=document.id,
                filename=document.filename,
                document_type=document.file_type,
                project_id=project.id,
                project_name=project.name,
                uploaded_at=document.uploaded_at,
                extraction_status=document.extraction_status,
                file_size_bytes=document.file_size_bytes,
                content_available=content_available,
            ),
            analyses=analysis_entries,
            findings=finding_entries,
            evidence=evidence_entries,
            risks=risk_entries,
            reports=report_entries,
            control_implementations=control_implementations,
            finding_status_counts=status_counts,
            analysis_count=len(analysis_entries),
            finding_count=len(finding_entries),
            evidence_count=len(evidence_entries),
            risk_count=len(risk_entries),
            report_count=len(report_entries),
            control_implementation_count=len(control_implementations),
            export_count=export_count,
            workflow=workflow,
        )

    @staticmethod
    def _workflow_progress(
        *,
        document: Document,
        content_available: bool,
        analyses: list[AnalysisHistoryEntry],
        findings: list,
        risks: list[DocumentRelatedRiskSummary],
        reports: list[DocumentRelatedReportSummary],
        status_counts: dict[str, int],
        export_count: int,
    ) -> DocumentWorkflowProgress:
        nonterminal_findings = [
            finding
            for finding in findings
            if finding.status.value not in {"ACCEPTED", "REJECTED"}
        ]
        treatment_complete = bool(risks) and all(
            risk.treatment_status in {"ACCEPTED", "CLOSED"}
            or (risk.treatment_status == "TREATED" and risk.treatment_progress == 100)
            for risk in risks
        )
        latest_analysis = analyses[0] if analyses else None
        analysis_complete = (
            latest_analysis is not None and latest_analysis.status == "COMPLETED"
        )
        latest_risk = risks[0] if risks else None
        latest_report = reports[0] if reports else None
        next_finding = nonterminal_findings[0] if nonterminal_findings else None

        stages = [
            WorkflowStageEntry(
                stage="Document",
                status="COMPLETE",
                detail=f"{document.filename} is accessible.",
            ),
            WorkflowStageEntry(
                stage="Processing",
                status=(
                    "COMPLETE"
                    if content_available and document.extraction_status == "SUCCESS"
                    else "CURRENT"
                ),
                detail=(
                    f"Extraction status: {document.extraction_status}; "
                    f"content available: {'yes' if content_available else 'no'}."
                ),
                action_label=None
                if content_available and document.extraction_status == "SUCCESS"
                else "Open Evidence",
                action_target=None
                if content_available and document.extraction_status == "SUCCESS"
                else "Evidence",
            ),
            WorkflowStageEntry(
                stage="Analysis",
                status="COMPLETE" if analysis_complete else "CURRENT",
                detail=(
                    f"{len(analyses)} analysis execution(s); latest status: "
                    f"{latest_analysis.status if latest_analysis else 'not available'}."
                ),
                action_label=None if analysis_complete else "Run analysis",
                action_target=None if analysis_complete else "Automation Center",
                action_id=None,
            ),
            WorkflowStageEntry(
                stage="Findings",
                status="COMPLETE" if findings else "CURRENT",
                detail=(
                    f"{len(findings)} finding(s); status counts: "
                    f"{status_counts or 'none'}."
                ),
                action_label=None if findings else "Open findings",
                action_target=None if findings else "Findings Review",
                action_id=findings[0].finding_id if findings else None,
            ),
            WorkflowStageEntry(
                stage="Review",
                status=(
                    "COMPLETE"
                    if findings and not nonterminal_findings
                    else "CURRENT"
                    if findings
                    else "PENDING"
                ),
                detail=(
                    f"{len(nonterminal_findings)} finding(s) awaiting human review."
                    if findings
                    else "No findings are available for review."
                ),
                action_label="Review findings" if nonterminal_findings else None,
                action_target="Findings Review" if nonterminal_findings else None,
                action_id=next_finding.finding_id if next_finding else None,
            ),
            WorkflowStageEntry(
                stage="Risks",
                status=("COMPLETE" if risks else "CURRENT" if findings else "PENDING"),
                detail=(
                    f"{len(risks)} related risk(s)."
                    if risks
                    else "No related risks have been recorded."
                ),
                action_label=None if risks else "Create risk",
                action_target=None if risks else "Risk Register",
            ),
            WorkflowStageEntry(
                stage="Treatment",
                status=(
                    "COMPLETE"
                    if treatment_complete
                    else "CURRENT"
                    if risks
                    else "PENDING"
                ),
                detail=(
                    f"Treatment statuses: {[risk.treatment_status for risk in risks]}."
                    if risks
                    else "No risks are available for treatment."
                ),
                action_label=None if treatment_complete else "Open risk register",
                action_target=None if treatment_complete else "Risk Register",
                action_id=latest_risk.risk_id if latest_risk else None,
            ),
            WorkflowStageEntry(
                stage="Report",
                status=(
                    "COMPLETE" if reports else "CURRENT" if findings else "PENDING"
                ),
                detail=(
                    f"{len(reports)} stored report(s)."
                    if reports
                    else "No stored report includes this document."
                ),
                action_label=None if reports else "Generate report",
                action_target=None if reports else "Assessment Reports",
                action_id=latest_report.report_id if latest_report else None,
            ),
            WorkflowStageEntry(
                stage="Export",
                status=(
                    "COMPLETE" if export_count else "CURRENT" if reports else "PENDING"
                ),
                detail=f"{export_count} stored report export(s).",
                action_label=None if export_count else "Export report",
                action_target=None if export_count else "Assessment Reports",
                action_id=latest_report.report_id if latest_report else None,
            ),
        ]

        current = next((stage for stage in stages if stage.status == "CURRENT"), None)
        if current is None:
            return DocumentWorkflowProgress(
                stages=stages,
                current_stage="Complete",
                next_action_label="No action required",
                next_action_target=None,
                next_action_id=None,
                export_count=export_count,
            )
        return DocumentWorkflowProgress(
            stages=stages,
            current_stage=current.stage,
            next_action_label=current.action_label or "Continue",
            next_action_target=current.action_target,
            next_action_id=current.action_id,
            export_count=export_count,
        )

    @staticmethod
    def _control_implementations(
        db: Session,
        user_context: UserContext,
        project_id: str,
        document_id: str,
    ) -> list[DocumentControlImplementationSummary]:
        from iso_assistant.soa.implementation_service import (
            ControlImplementationService,
        )

        control_ids = {
            str(row[0])
            for row in db.query(PassageEvidenceControlLink.control_id)
            .join(
                PassageEvidence,
                PassageEvidence.id == PassageEvidenceControlLink.passage_evidence_id,
            )
            .join(DocumentPassage, DocumentPassage.id == PassageEvidence.passage_id)
            .filter(
                PassageEvidence.project_id == project_id,
                DocumentPassage.document_id == document_id,
            )
            .distinct()
            .all()
        }
        if not control_ids:
            return []
        titles = {
            row.id: row.title
            for row in db.query(ISOControl)
            .filter(ISOControl.id.in_(control_ids))
            .all()
        }
        return [
            DocumentControlImplementationSummary(
                implementation_id=item.implementation_id,
                control_id=item.control_id,
                control_title=titles.get(item.control_id),
                owner_user_id=item.owner_user_id,
                implementation_status=item.implementation_status,
                effectiveness_result=item.latest_effectiveness_result,
                overdue=item.overdue,
                next_review_at=item.next_review_at,
                evidence_count=len(item.evidence_ids),
                stale_evidence_count=len(item.stale_evidence_ids),
                linked_risk_count=len(item.linked_risk_ids),
                linked_treatment_count=len(item.linked_treatment_ids),
            )
            for item in ControlImplementationService.list_implementations(
                db, project_id, user_context
            )
            if item.control_id in control_ids
        ]

    @staticmethod
    def _content_available(document: Document) -> bool:
        if not document.stored_path:
            return False
        raw_path = Path(document.stored_path)
        allowed_base = Path(settings.upload_dir).resolve()
        candidate = raw_path if raw_path.is_absolute() else allowed_base / raw_path
        try:
            resolved = candidate.resolve()
        except OSError:
            return False
        if resolved == allowed_base or not resolved.is_relative_to(allowed_base):
            return False
        return resolved.is_file()

    @staticmethod
    def _analysis_entry(
        db: Session,
        user_context: UserContext,
        project_id: str,
        analysis,
        findings,
    ) -> AnalysisHistoryEntry:
        workflow_status: str | None = None
        workflow_started_at: datetime | None = None
        workflow_finished_at: datetime | None = None
        if analysis.workflow_run_id:
            try:
                detail = WorkflowHistoryService.get_workflow_run(
                    db, user_context, project_id, analysis.workflow_run_id
                )
            except WorkflowHistoryError:
                detail = None
            if detail is not None:
                workflow_status = detail.status
                workflow_started_at = detail.started_at
                workflow_finished_at = detail.finished_at
        finding_count = sum(
            1 for finding in findings if finding.analysis_id == analysis.analysis_id
        )
        return AnalysisHistoryEntry(
            analysis_id=analysis.analysis_id,
            workflow_run_id=analysis.workflow_run_id,
            profile_id=analysis.profile_id,
            profile_version=analysis.profile_version,
            status=analysis.status,
            created_at=analysis.created_at,
            workflow_status=workflow_status,
            workflow_started_at=workflow_started_at,
            workflow_finished_at=workflow_finished_at,
            finding_count=finding_count,
        )

    @staticmethod
    def _evidence_entries(
        db: Session,
        user_context: UserContext,
        project_id: str,
        findings,
    ) -> list[DocumentEvidenceSummary]:
        entries: list[DocumentEvidenceSummary] = []
        for finding in findings:
            locations = FindingsService.list_source_locations(
                db, user_context, project_id, finding.finding_id
            )
            by_evidence: dict[str, list] = {}
            for location in locations:
                by_evidence.setdefault(location.evidence_id, []).append(location)
            for evidence in finding.evidence:
                entries.append(
                    DocumentEvidenceSummary(
                        evidence_id=evidence.evidence_id,
                        finding_id=finding.finding_id,
                        source_quote=evidence.source_quote,
                        start_offset=evidence.start_offset,
                        end_offset=evidence.end_offset,
                        page_number=evidence.page_number,
                        section=evidence.section,
                        source_locations=[
                            DocumentSourceLocationSummary(
                                element_type=location.element_type,
                                page_number=location.page_number,
                                paragraph_index=location.paragraph_index,
                                sheet_name=location.sheet_name,
                                cell_address=location.cell_address,
                                table_index=location.table_index,
                                row_index=location.row_index,
                                column_index=location.column_index,
                            )
                            for location in by_evidence.get(evidence.evidence_id, [])
                        ],
                    )
                )
        return entries

    @staticmethod
    def _related_risks(
        db: Session,
        user_context: UserContext,
        project_id: str,
        finding_ids: set[str],
    ) -> list[DocumentRelatedRiskSummary]:
        if not finding_ids:
            return []
        related: list[DocumentRelatedRiskSummary] = []
        for summary in RiskAssessmentService.list_risks(db, user_context, project_id):
            risk = RiskAssessmentService.get_risk(
                db, user_context, project_id, summary.risk_id
            )
            linked = [
                finding_id
                for finding_id in risk.source_finding_ids
                if finding_id in finding_ids
            ]
            if not linked:
                continue
            related.append(
                DocumentRelatedRiskSummary(
                    risk_id=summary.risk_id,
                    title=summary.title,
                    treatment_status=summary.treatment_status,
                    current_risk_level=summary.current_risk_level,
                    residual_risk_level=summary.residual_risk_level,
                    treatment_progress=summary.treatment_progress,
                    review_required=summary.review_required,
                    review_overdue=summary.review_overdue,
                    overdue_actions=summary.overdue_actions,
                    source_finding_ids=linked,
                )
            )
        return related

    @staticmethod
    def _related_reports(
        db: Session,
        user_context: UserContext,
        project_id: str,
        document_id: str,
        finding_ids: set[str],
        evidence_ids: set[str],
    ) -> list[DocumentRelatedReportSummary]:
        related: list[DocumentRelatedReportSummary] = []
        for summary in AssessmentReportService.list_reports(
            db, user_context, project_id
        ):
            sources = AssessmentReportService.get_report_sources(
                db, user_context, project_id, summary.report_id
            )
            matched_by: list[str] = []
            if document_id in sources.document_ids:
                matched_by.append("document")
            if finding_ids.intersection(sources.finding_ids):
                matched_by.append("finding")
            if evidence_ids.intersection(sources.evidence_ids):
                matched_by.append("evidence")
            if not matched_by:
                continue
            related.append(
                DocumentRelatedReportSummary(
                    report_id=summary.report_id,
                    title=summary.title,
                    report_type=summary.report_type,
                    status=summary.status,
                    version=summary.version,
                    created_at=summary.created_at,
                    supersedes_report_id=summary.supersedes_report_id,
                    is_latest=summary.is_latest,
                    matched_by=matched_by,
                )
            )
        return related
