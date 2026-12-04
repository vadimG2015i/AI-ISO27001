from __future__ import annotations

import io
import json
import uuid

from iso_assistant.analysis.analyzer_adapter import SemanticDocumentAnalyzer
from iso_assistant.analysis.engine import SemanticAnalysisEngine
from iso_assistant.analysis.findings import FindingStatus
from iso_assistant.analysis.profile import DEFAULT_ISO27001_PROFILE
from iso_assistant.constants import AuditAction, UserRole
from iso_assistant.db.models import (
    AssessmentReport,
    AssessmentReportExport,
    AuditLog,
    Evidence,
    EvidenceSourceLocation,
    Finding,
    Project,
    RiskTreatmentAction,
    SemanticAnalysisRun,
    WorkflowRun,
)
from iso_assistant.llm.contracts import LLMRequest, LLMResponse
from iso_assistant.reports.export_contracts import ExportFormat
from iso_assistant.risk.contracts import (
    TreatmentActionStatus,
    TreatmentOption,
)
from iso_assistant.runtime.composition import (
    build_workflow_catalogue,
    create_iso27001_runtime,
)
from iso_assistant.services.assessment_report_export_service import (
    AssessmentReportExportService,
)
from iso_assistant.services.assessment_report_service import AssessmentReportService
from iso_assistant.services.automation_center_service import AutomationCenterService
from iso_assistant.services.document_service import DocumentService
from iso_assistant.services.document_workspace_service import DocumentWorkspaceService
from iso_assistant.services.findings_service import FindingsService
from iso_assistant.services.risk_assessment_service import RiskAssessmentService
from tests.conftest import make_user_context

WORKFLOW_ID = "iso27001.document_processing"
_OPEN = "<<<DOCUMENT_TEXT\n"
_CLOSE = "\nDOCUMENT_TEXT>>>"
_QUOTE = "Access control is enforced."


def _docx_bytes() -> bytes:
    from docx import Document as DocxDocument

    doc = DocxDocument()
    doc.add_paragraph(_QUOTE)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


class _Client:
    provider_name = "fake"

    def complete(self, request: LLMRequest) -> LLMResponse:
        text = request.prompt
        chunk = text[text.index(_OPEN) + len(_OPEN) : text.index(_CLOSE)]
        quote = chunk[:6]
        payload = json.dumps(
            {
                "summary": "s",
                "themes": ["access"],
                "findings": [
                    {
                        "category": "POTENTIAL_GAP",
                        "statement": "Potential access gap.",
                        "local_start_offset": 0,
                        "local_end_offset": len(quote),
                        "source_quote": quote,
                        "justification": "Opening of the chunk.",
                        "requirement_refs": ["A.5.15"],
                        "confidence": 0.8,
                    }
                ],
                "warnings": [],
            }
        )
        return LLMResponse(text=payload, model="fake", provider="fake")


def _center() -> AutomationCenterService:
    engine = SemanticAnalysisEngine(_Client(), DEFAULT_ISO27001_PROFILE, model="fake")
    runtime = create_iso27001_runtime(SemanticDocumentAnalyzer(engine))
    return AutomationCenterService(
        runtime=runtime, catalogue=build_workflow_catalogue()
    )


def test_complete_operator_journey_and_integrity(
    in_memory_db, _make_user_context, tmp_path, monkeypatch
):
    from iso_assistant.config import settings

    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "export_dir", tmp_path / "exports")
    (tmp_path / "uploads").mkdir()
    (tmp_path / "exports").mkdir()

    pid = str(uuid.uuid4())
    in_memory_db.add(
        Project(
            id=pid,
            name="Operator Journey",
            organization_name="Synthetic",
            scope_description="s",
        )
    )
    in_memory_db.flush()
    ctx = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, pid)
    in_memory_db.commit()

    document = DocumentService.ingest_document(
        in_memory_db, pid, "journey.docx", _docx_bytes(), user_context=ctx
    )
    initial = DocumentWorkspaceService.get_workspace(
        in_memory_db, ctx, pid, document.id
    )
    assert initial.workflow.current_stage == "Analysis"

    result = _center().execute_workflow(
        in_memory_db,
        ctx,
        pid,
        WORKFLOW_ID,
        document_id=document.id,
        external_inputs={"filename": "override.docx", "content_b64": "ignored"},
    )
    assert result.is_success, result.error
    assert result.observer_errors == ()

    analysis = in_memory_db.query(SemanticAnalysisRun).one()
    run = in_memory_db.get(WorkflowRun, analysis.workflow_run_id)
    assert run is not None
    assert run.project_id == pid
    finding = in_memory_db.query(Finding).one()
    assert finding.document_id == document.id
    assert finding.analysis_id == analysis.analysis_id
    evidence = in_memory_db.query(Evidence).one()
    assert evidence.finding_id == finding.id
    locations = in_memory_db.query(EvidenceSourceLocation).all()
    assert locations
    assert all(loc.evidence_id == evidence.id for loc in locations)

    FindingsService.transition_status(
        in_memory_db,
        ctx,
        pid,
        finding.id,
        FindingStatus.ACCEPTED,
        comment="Reviewed",
    )
    risk = RiskAssessmentService.create_risk(
        in_memory_db,
        ctx,
        pid,
        title="Access risk",
        source_finding_ids=[finding.id],
    )
    RiskAssessmentService.assess_risk(
        in_memory_db, ctx, pid, risk.risk_id, likelihood=3, impact=3
    )
    RiskAssessmentService.create_treatment_plan(
        in_memory_db,
        ctx,
        pid,
        risk.risk_id,
        treatment_option=TreatmentOption.MODIFY,
        treatment_plan="Reduce access exposure.",
    )
    action = RiskAssessmentService.create_treatment_action(
        in_memory_db,
        ctx,
        pid,
        risk.risk_id,
        name="Restrict access",
        action_type=TreatmentOption.MODIFY,
    )
    RiskAssessmentService.transition_treatment_action(
        in_memory_db,
        ctx,
        pid,
        risk.risk_id,
        action.action_id,
        new_status=TreatmentActionStatus.IN_PROGRESS,
    )
    RiskAssessmentService.transition_treatment_action(
        in_memory_db,
        ctx,
        pid,
        risk.risk_id,
        action.action_id,
        new_status=TreatmentActionStatus.COMPLETED,
    )
    RiskAssessmentService.submit_for_review(in_memory_db, ctx, pid, risk.risk_id)
    RiskAssessmentService.review_treatment(
        in_memory_db,
        ctx,
        pid,
        risk.risk_id,
        decision="TREATED",
        comment="Accepted treatment outcome.",
    )

    report = AssessmentReportService.generate_report(in_memory_db, ctx, pid)
    AssessmentReportExportService.export_report(
        in_memory_db, ctx, pid, report.report_id, ExportFormat.PDF
    )
    in_memory_db.commit()

    stored_report = in_memory_db.get(AssessmentReport, report.report_id)
    snapshot_before = stored_report.snapshot_json
    export = in_memory_db.query(AssessmentReportExport).one()
    assert export.report_id == report.report_id
    assert export.report_version == stored_report.version

    workspace = DocumentWorkspaceService.get_workspace(
        in_memory_db, ctx, pid, document.id
    )
    assert workspace.workflow.current_stage == "Complete"
    assert all(stage.status == "COMPLETE" for stage in workspace.workflow.stages)
    assert workspace.analysis_count == 1
    assert workspace.finding_count == 1
    assert workspace.evidence_count == 1
    assert workspace.risk_count == 1
    assert workspace.report_count == 1
    assert workspace.export_count == 1
    assert workspace.risks[0].source_finding_ids == [finding.id]
    assert "document" in workspace.reports[0].matched_by

    repeated = DocumentWorkspaceService.get_workspace(
        in_memory_db, ctx, pid, document.id
    )
    assert repeated.finding_count == workspace.finding_count
    assert repeated.export_count == workspace.export_count
    assert in_memory_db.query(Finding).count() == 1
    assert in_memory_db.query(AssessmentReportExport).count() == 1
    assert (
        in_memory_db.get(AssessmentReport, report.report_id).snapshot_json
        == snapshot_before
    )

    actions = in_memory_db.query(RiskTreatmentAction).all()
    assert len(actions) == 1
    assert actions[0].status == TreatmentActionStatus.COMPLETED.value
    audit_actions = {
        row.action
        for row in in_memory_db.query(AuditLog).filter(AuditLog.project_id == pid).all()
    }
    assert AuditAction.ASSESSMENT_HUMAN_APPROVED in audit_actions
    assert AuditAction.RISK_TREATMENT_PLANNED in audit_actions
    assert AuditAction.TREATMENT_ACTION_COMPLETED in audit_actions
    assert AuditAction.ASSESSMENT_REPORT_GENERATED in audit_actions
    assert AuditAction.ASSESSMENT_REPORT_EXPORTED in audit_actions

    other_pid = str(uuid.uuid4())
    in_memory_db.add(
        Project(
            id=other_pid,
            name="Other",
            organization_name="Synthetic",
            scope_description="s",
        )
    )
    in_memory_db.commit()
    other_ctx = make_user_context(
        in_memory_db, str(uuid.uuid4()), UserRole.ADMINISTRATOR, other_pid
    )
    in_memory_db.commit()
    from iso_assistant.services.document_workspace_service import (
        DocumentWorkspaceNotFoundError,
    )

    try:
        DocumentWorkspaceService.get_workspace(
            in_memory_db, other_ctx, other_pid, document.id
        )
    except DocumentWorkspaceNotFoundError:
        pass
    else:
        raise AssertionError("cross-project workspace access was not rejected")
