from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest

from iso_assistant.analysis.collector import AnalysisRecord
from iso_assistant.analysis.contracts import (
    AnalysisStatus,
    FindingCategory,
    SemanticAnalysisResult,
    SemanticFinding,
    SourceChunkReference,
)
from iso_assistant.analysis.findings import FindingStatus
from iso_assistant.analysis.profile import DEFAULT_ISO27001_PROFILE
from iso_assistant.automation.tasks.iso27001.document_chunk import (
    DocumentChunk,
    TextSegmentModel,
)
from iso_assistant.config import settings
from iso_assistant.constants import UserRole
from iso_assistant.db.models import (
    Document,
    Finding,
    Project,
    Risk,
    SemanticAnalysisRun,
)
from iso_assistant.reports.export_contracts import ExportFormat
from iso_assistant.services.assessment_report_export_service import (
    AssessmentReportExportService,
)
from iso_assistant.services.assessment_report_service import AssessmentReportService
from iso_assistant.services.document_service import DocumentService
from iso_assistant.services.document_workspace_service import (
    DocumentWorkspaceNotFoundError,
    DocumentWorkspaceService,
)
from iso_assistant.services.findings_service import FindingsService
from iso_assistant.services.risk_assessment_service import RiskAssessmentService


def _project(db, pid: str, name: str = "P") -> None:
    db.add(Project(id=pid, name=name, organization_name="O", scope_description="s"))
    db.flush()


def _docx_bytes() -> bytes:
    import io

    from docx import Document as DocxDocument

    doc = DocxDocument()
    doc.add_paragraph("Access Control")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _record(document_id: str, analysis_id: str = "a1"):
    text = "Access Control"
    chunk = DocumentChunk(
        chunk_index=0, text=text, start_offset=0, end_offset=len(text)
    )
    finding = SemanticFinding(
        finding_id="f0",
        category=FindingCategory.POTENTIAL_GAP,
        statement="Access control statement.",
        source_refs=[
            SourceChunkReference(
                chunk_index=0,
                chunk_id="chunk-0",
                start_offset=0,
                end_offset=6,
                quote="Access",
            )
        ],
        justification="j",
        requirement_refs=["A.5.15"],
    )
    result = SemanticAnalysisResult(
        analysis_id=analysis_id,
        document_id=document_id,
        filename="policy.docx",
        provider="ollama",
        model="m",
        profile_id=DEFAULT_ISO27001_PROFILE.profile_id,
        profile_version=DEFAULT_ISO27001_PROFILE.version,
        standard_edition=DEFAULT_ISO27001_PROFILE.standard_edition,
        status=AnalysisStatus.COMPLETED,
        summary="s",
        findings=[finding],
        analyzed_chunk_count=1,
    )
    segment = TextSegmentModel(
        segment_index=0,
        element_type="PAGE",
        raw_start=0,
        raw_end=len(text),
        prepared_start=0,
        prepared_end=len(text),
        text=text,
        page_number=1,
    )
    return AnalysisRecord(result=result, chunks=[chunk], segments=[segment])


def _seed_document(
    db,
    pid: str,
    filename: str,
    *,
    extraction_status: str = "SUCCESS",
    with_content: bool = True,
):
    content = _docx_bytes() if with_content else b""
    stored_path = None
    if with_content:
        path = Path(settings.upload_dir) / filename
        path.write_bytes(content)
        stored_path = str(path)
    document = Document(
        id=str(uuid.uuid4()),
        project_id=pid,
        filename=filename,
        stored_path=stored_path,
        file_type="DOCX",
        file_extension=".docx",
        file_hash=str(uuid.uuid4()),
        file_size_bytes=len(content),
        extraction_status=extraction_status,
        uploaded_at=datetime.now(UTC),
    )
    db.add(document)
    db.flush()
    return document


def _seed_analysis(
    db,
    pid: str,
    document_id: str,
    *,
    analysis_id: str | None = None,
    status: str = "COMPLETED",
):
    analysis_id = analysis_id or str(uuid.uuid4())
    run = SemanticAnalysisRun(
        id=str(uuid.uuid4()),
        analysis_id=analysis_id,
        project_id=pid,
        document_id=document_id,
        provider="fake",
        model="fake",
        profile_id=DEFAULT_ISO27001_PROFILE.profile_id,
        profile_version=DEFAULT_ISO27001_PROFILE.version,
        standard_edition=DEFAULT_ISO27001_PROFILE.standard_edition,
        status=status,
        result_json="{}",
        created_at=datetime.now(UTC),
    )
    db.add(run)
    db.flush()
    return run


def _seed_finding(
    db,
    pid: str,
    document_id: str,
    analysis_id: str,
    *,
    status: str,
    finding_key: str = "f0",
):
    finding = Finding(
        id=str(uuid.uuid4()),
        project_id=pid,
        document_id=document_id,
        analysis_id=analysis_id,
        finding_key=finding_key,
        category="POTENTIAL_GAP",
        title="Access finding",
        description="d",
        justification="j",
        status=status,
        requirement_refs="[]",
        standard_edition=DEFAULT_ISO27001_PROFILE.standard_edition,
        created_at=datetime.now(UTC),
    )
    db.add(finding)
    db.flush()
    return finding


def _seed_risk(
    db,
    pid: str,
    finding_id: str,
    *,
    treatment_status: str,
):
    risk = Risk(
        id=str(uuid.uuid4()),
        project_id=pid,
        title="Access risk",
        source_finding_ids_json=json.dumps([finding_id]),
        assessment_methodology_id="DEMO_5X5",
        assessment_methodology_version="1.0.0",
        treatment_status=treatment_status,
        created_by="test",
        created_at=datetime.now(UTC),
    )
    db.add(risk)
    db.flush()
    return risk


def test_document_workspace_aggregates_existing_relationships(
    in_memory_db, _make_user_context, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    (tmp_path / "uploads").mkdir()

    pid = str(uuid.uuid4())
    _project(in_memory_db, pid, "Acme")
    ctx = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, pid)
    in_memory_db.commit()

    document = DocumentService.ingest_document(
        in_memory_db,
        pid,
        "policy.docx",
        _docx_bytes(),
        user_context=ctx,
    )
    FindingsService.persist_from_analysis(in_memory_db, ctx, pid, _record(document.id))
    finding = in_memory_db.query(Finding).one()
    RiskAssessmentService.create_risk(
        in_memory_db,
        ctx,
        pid,
        title="Access risk",
        source_finding_ids=[finding.id],
    )
    report = AssessmentReportService.generate_report(in_memory_db, ctx, pid)
    AssessmentReportExportService.export_report(
        in_memory_db, ctx, pid, report.report_id, ExportFormat.PDF
    )
    FindingsService.transition_status(
        in_memory_db,
        ctx,
        pid,
        finding.id,
        FindingStatus.ACCEPTED,
        comment="Reviewed",
    )
    in_memory_db.commit()

    workspace = DocumentWorkspaceService.get_workspace(
        in_memory_db, ctx, pid, document.id
    )

    assert workspace.overview.document_id == document.id
    assert workspace.overview.filename == "policy.docx"
    assert workspace.overview.project_name == "Acme"
    assert workspace.overview.content_available is True
    assert workspace.analysis_count == 1
    assert workspace.finding_count == 1
    assert workspace.evidence_count == 1
    assert workspace.risk_count == 1
    assert workspace.report_count == 1
    assert workspace.export_count == 1
    assert workspace.finding_status_counts == {"ACCEPTED": 1}
    assert len(workspace.workflow.stages) == 9
    assert workspace.workflow.current_stage == "Treatment"
    assert workspace.workflow.next_action_target == "Risk Register"
    assert workspace.analyses[0].workflow_run_id is None
    assert workspace.analyses[0].finding_count == 1
    assert workspace.findings[0].finding_id == finding.id
    assert workspace.evidence[0].finding_id == finding.id
    assert workspace.evidence[0].source_locations
    assert workspace.risks[0].source_finding_ids == [finding.id]
    assert "document" in workspace.reports[0].matched_by


def test_document_workspace_rejects_other_project_document(
    in_memory_db, _make_user_context, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    (tmp_path / "uploads").mkdir()

    pid_a, pid_b = str(uuid.uuid4()), str(uuid.uuid4())
    _project(in_memory_db, pid_a, "A")
    _project(in_memory_db, pid_b, "B")
    ctx_a = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, pid_a)
    ctx_b = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, pid_b)
    in_memory_db.commit()
    document = DocumentService.ingest_document(
        in_memory_db,
        pid_b,
        "b.docx",
        _docx_bytes(),
        user_context=ctx_b,
    )

    with pytest.raises(DocumentWorkspaceNotFoundError):
        DocumentWorkspaceService.get_workspace(in_memory_db, ctx_a, pid_a, document.id)


def test_document_workspace_allows_unlinked_legacy_document(
    in_memory_db, _make_user_context, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    (tmp_path / "uploads").mkdir()

    pid = str(uuid.uuid4())
    _project(in_memory_db, pid)
    ctx = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, pid)
    in_memory_db.commit()
    document = DocumentService.ingest_document(
        in_memory_db,
        pid,
        "legacy.docx",
        _docx_bytes(),
        user_context=ctx,
    )

    workspace = DocumentWorkspaceService.get_workspace(
        in_memory_db, ctx, pid, document.id
    )

    assert workspace.analysis_count == 0
    assert workspace.finding_count == 0
    assert workspace.evidence_count == 0
    assert workspace.risk_count == 0
    assert workspace.report_count == 0
    assert workspace.analyses == []
    assert workspace.findings == []
    assert workspace.evidence == []
    assert workspace.risks == []
    assert workspace.reports == []


def test_processing_failure_is_current_processing_stage(
    in_memory_db, _make_user_context, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    (tmp_path / "uploads").mkdir()
    pid = str(uuid.uuid4())
    _project(in_memory_db, pid)
    ctx = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, pid)
    in_memory_db.commit()
    document = _seed_document(
        in_memory_db,
        pid,
        "failed.docx",
        extraction_status="FAILED",
        with_content=False,
    )

    workspace = DocumentWorkspaceService.get_workspace(
        in_memory_db, ctx, pid, document.id
    )

    assert workspace.workflow.current_stage == "Processing"
    assert workspace.overview.content_available is False
    assert workspace.analysis_count == 0


def test_new_document_starts_at_analysis(
    in_memory_db, _make_user_context, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    (tmp_path / "uploads").mkdir()
    pid = str(uuid.uuid4())
    _project(in_memory_db, pid)
    ctx = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, pid)
    in_memory_db.commit()
    document = _seed_document(in_memory_db, pid, "new.docx")

    workspace = DocumentWorkspaceService.get_workspace(
        in_memory_db, ctx, pid, document.id
    )

    assert workspace.workflow.current_stage == "Analysis"
    assert workspace.workflow.next_action_label == "Run analysis"


def test_failed_analysis_does_not_complete_workflow(
    in_memory_db, _make_user_context, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    (tmp_path / "uploads").mkdir()
    pid = str(uuid.uuid4())
    _project(in_memory_db, pid)
    ctx = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, pid)
    in_memory_db.commit()
    document = _seed_document(in_memory_db, pid, "failed-analysis.docx")
    _seed_analysis(in_memory_db, pid, document.id, status="FAILED")

    workspace = DocumentWorkspaceService.get_workspace(
        in_memory_db, ctx, pid, document.id
    )

    assert workspace.analysis_count == 1
    assert workspace.analyses[0].status == "FAILED"
    assert workspace.workflow.current_stage == "Analysis"
    assert workspace.workflow.next_action_label == "Run analysis"


def test_rejected_finding_completes_review_stage(
    in_memory_db, _make_user_context, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    (tmp_path / "uploads").mkdir()
    pid = str(uuid.uuid4())
    _project(in_memory_db, pid)
    ctx = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, pid)
    in_memory_db.commit()
    document = _seed_document(in_memory_db, pid, "rejected.docx")
    analysis = _seed_analysis(in_memory_db, pid, document.id)
    _seed_finding(
        in_memory_db, pid, document.id, analysis.analysis_id, status="REJECTED"
    )

    workspace = DocumentWorkspaceService.get_workspace(
        in_memory_db, ctx, pid, document.id
    )

    review = next(s for s in workspace.workflow.stages if s.stage == "Review")
    assert review.status == "COMPLETE"
    assert workspace.workflow.current_stage == "Risks"


def test_treatment_in_progress_is_current_treatment(
    in_memory_db, _make_user_context, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    (tmp_path / "uploads").mkdir()
    pid = str(uuid.uuid4())
    _project(in_memory_db, pid)
    ctx = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, pid)
    in_memory_db.commit()
    document = _seed_document(in_memory_db, pid, "treatment.docx")
    analysis = _seed_analysis(in_memory_db, pid, document.id)
    finding = _seed_finding(
        in_memory_db, pid, document.id, analysis.analysis_id, status="ACCEPTED"
    )
    _seed_risk(in_memory_db, pid, finding.id, treatment_status="IN_PROGRESS")

    workspace = DocumentWorkspaceService.get_workspace(
        in_memory_db, ctx, pid, document.id
    )

    assert workspace.workflow.current_stage == "Treatment"
    assert workspace.workflow.next_action_target == "Risk Register"


def test_under_review_is_current_review(
    in_memory_db, _make_user_context, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    (tmp_path / "uploads").mkdir()
    pid = str(uuid.uuid4())
    _project(in_memory_db, pid)
    ctx = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, pid)
    in_memory_db.commit()
    document = _seed_document(in_memory_db, pid, "under-review.docx")
    analysis = _seed_analysis(in_memory_db, pid, document.id)
    _seed_finding(
        in_memory_db,
        pid,
        document.id,
        analysis.analysis_id,
        status="UNDER_REVIEW",
    )

    workspace = DocumentWorkspaceService.get_workspace(
        in_memory_db, ctx, pid, document.id
    )

    review = next(s for s in workspace.workflow.stages if s.stage == "Review")
    assert review.status == "CURRENT"
    assert workspace.workflow.current_stage == "Review"


def test_needs_more_evidence_is_current_review(
    in_memory_db, _make_user_context, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    (tmp_path / "uploads").mkdir()
    pid = str(uuid.uuid4())
    _project(in_memory_db, pid)
    ctx = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, pid)
    in_memory_db.commit()
    document = _seed_document(in_memory_db, pid, "needs-evidence.docx")
    analysis = _seed_analysis(in_memory_db, pid, document.id)
    _seed_finding(
        in_memory_db,
        pid,
        document.id,
        analysis.analysis_id,
        status="NEEDS_MORE_EVIDENCE",
    )

    workspace = DocumentWorkspaceService.get_workspace(
        in_memory_db, ctx, pid, document.id
    )

    review = next(s for s in workspace.workflow.stages if s.stage == "Review")
    assert review.status == "CURRENT"
    assert workspace.workflow.current_stage == "Review"


def test_mixed_finding_states_keep_review_current(
    in_memory_db, _make_user_context, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    (tmp_path / "uploads").mkdir()
    pid = str(uuid.uuid4())
    _project(in_memory_db, pid)
    ctx = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, pid)
    in_memory_db.commit()
    document = _seed_document(in_memory_db, pid, "mixed.docx")
    analysis = _seed_analysis(in_memory_db, pid, document.id)
    _seed_finding(
        in_memory_db,
        pid,
        document.id,
        analysis.analysis_id,
        status="ACCEPTED",
        finding_key="f0",
    )
    _seed_finding(
        in_memory_db,
        pid,
        document.id,
        analysis.analysis_id,
        status="UNDER_REVIEW",
        finding_key="f1",
    )

    workspace = DocumentWorkspaceService.get_workspace(
        in_memory_db, ctx, pid, document.id
    )

    review = next(s for s in workspace.workflow.stages if s.stage == "Review")
    assert review.status == "CURRENT"
    assert workspace.workflow.current_stage == "Review"
    assert workspace.finding_count == 2


def test_treated_risk_without_progress_is_current_treatment(
    in_memory_db, _make_user_context, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    (tmp_path / "uploads").mkdir()
    pid = str(uuid.uuid4())
    _project(in_memory_db, pid)
    ctx = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, pid)
    in_memory_db.commit()
    document = _seed_document(in_memory_db, pid, "treated-no-progress.docx")
    analysis = _seed_analysis(in_memory_db, pid, document.id)
    finding = _seed_finding(
        in_memory_db,
        pid,
        document.id,
        analysis.analysis_id,
        status="ACCEPTED",
    )
    _seed_risk(
        in_memory_db,
        pid,
        finding.id,
        treatment_status="TREATED",
    )

    workspace = DocumentWorkspaceService.get_workspace(
        in_memory_db, ctx, pid, document.id
    )

    treatment = next(s for s in workspace.workflow.stages if s.stage == "Treatment")
    assert treatment.status == "CURRENT"
    assert workspace.workflow.current_stage == "Treatment"


def test_accepted_risk_completes_treatment(
    in_memory_db, _make_user_context, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    (tmp_path / "uploads").mkdir()
    pid = str(uuid.uuid4())
    _project(in_memory_db, pid)
    ctx = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, pid)
    in_memory_db.commit()
    document = _seed_document(in_memory_db, pid, "accepted-risk.docx")
    analysis = _seed_analysis(in_memory_db, pid, document.id)
    finding = _seed_finding(
        in_memory_db,
        pid,
        document.id,
        analysis.analysis_id,
        status="ACCEPTED",
    )
    _seed_risk(
        in_memory_db,
        pid,
        finding.id,
        treatment_status="ACCEPTED",
    )

    workspace = DocumentWorkspaceService.get_workspace(
        in_memory_db, ctx, pid, document.id
    )

    treatment = next(s for s in workspace.workflow.stages if s.stage == "Treatment")
    assert treatment.status == "COMPLETE"
    assert workspace.workflow.current_stage == "Report"


def test_report_without_export_is_current_export(
    in_memory_db, _make_user_context, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    (tmp_path / "uploads").mkdir()
    pid = str(uuid.uuid4())
    _project(in_memory_db, pid)
    ctx = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, pid)
    in_memory_db.commit()
    document = DocumentService.ingest_document(
        in_memory_db, pid, "report.docx", _docx_bytes(), user_context=ctx
    )
    FindingsService.persist_from_analysis(in_memory_db, ctx, pid, _record(document.id))
    finding = in_memory_db.query(Finding).one()
    finding.status = "ACCEPTED"
    _seed_risk(in_memory_db, pid, finding.id, treatment_status="CLOSED")
    AssessmentReportService.generate_report(in_memory_db, ctx, pid)
    in_memory_db.commit()

    workspace = DocumentWorkspaceService.get_workspace(
        in_memory_db, ctx, pid, document.id
    )

    assert workspace.report_count == 1
    assert workspace.export_count == 0
    assert workspace.workflow.current_stage == "Export"


def test_all_stages_complete_with_export(
    in_memory_db, _make_user_context, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    (tmp_path / "uploads").mkdir()
    pid = str(uuid.uuid4())
    _project(in_memory_db, pid)
    ctx = _make_user_context(str(uuid.uuid4()), UserRole.ADMINISTRATOR, pid)
    in_memory_db.commit()
    document = DocumentService.ingest_document(
        in_memory_db, pid, "complete.docx", _docx_bytes(), user_context=ctx
    )
    FindingsService.persist_from_analysis(in_memory_db, ctx, pid, _record(document.id))
    finding = in_memory_db.query(Finding).one()
    finding.status = "ACCEPTED"
    _seed_risk(in_memory_db, pid, finding.id, treatment_status="CLOSED")
    report = AssessmentReportService.generate_report(in_memory_db, ctx, pid)
    AssessmentReportExportService.export_report(
        in_memory_db, ctx, pid, report.report_id, ExportFormat.PDF
    )
    in_memory_db.commit()

    workspace = DocumentWorkspaceService.get_workspace(
        in_memory_db, ctx, pid, document.id
    )

    assert workspace.export_count == 1
    assert workspace.workflow.current_stage == "Complete"
    assert all(stage.status == "COMPLETE" for stage in workspace.workflow.stages)
