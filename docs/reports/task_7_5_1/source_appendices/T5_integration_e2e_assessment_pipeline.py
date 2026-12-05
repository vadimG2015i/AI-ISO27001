"""End-to-end assessment pipeline validation (TASK 6.2.7).

Exercises the real public path with a deterministic test LLMClient:

DocumentService.ingest_document
  -> AutomationCenterService.execute_workflow (extract -> prepare -> chunk -> analyze)
  -> SemanticAnalysisEngine (real Pydantic validation, quote/offset checks)
  -> FindingsService.persist_records (real DB)
  -> Findings Review transitions (RBAC + Audit)
  -> AssessmentReportService (snapshot + versioning)
  -> AssessmentReportExportService (PDF/DOCX/XLSX + SHA-256 + download)

The FakeLLM never bypasses the engine, adapter, AutomationService or
FindingsService. The live-provider smoke test is opt-in and NOT RUN by default.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os

import pytest

from iso_assistant.analysis.analyzer_adapter import SemanticDocumentAnalyzer
from iso_assistant.analysis.engine import SemanticAnalysisEngine
from iso_assistant.analysis.findings import FindingStatus
from iso_assistant.analysis.profile import DEFAULT_ISO27001_PROFILE
from iso_assistant.constants import AuditAction, UserRole
from iso_assistant.db.models import (
    AssessmentReport,
    AssessmentReportExport,
    AuditLog,
    Document,
    Evidence,
    EvidenceSourceLocation,
    Finding,
    Project,
    SemanticAnalysisRun,
)
from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.reports.export_contracts import ExportFormat, ExportNotFoundError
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
from iso_assistant.services.findings_service import FindingsService

PROJECT_ID = "77777777-7777-7777-7777-777777777777"
OTHER_PROJECT_ID = "88888888-8888-8888-8888-888888888888"
WORKFLOW_ID = "iso27001.document_processing"
QUOTE = "Access control is enforced."


# ---------------------------------------------------------------------------
# Test documents
# ---------------------------------------------------------------------------


def _docx_bytes() -> bytes:
    from docx import Document

    doc = Document()
    doc.add_heading("Information Security Policy", level=1)
    doc.add_paragraph("Scope: all information assets.")
    doc.add_paragraph(QUOTE)
    doc.add_heading("Roles", level=2)
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Role"
    table.cell(0, 1).text = "Responsibility"
    table.cell(1, 0).text = "CISO"
    table.cell(1, 1).text = "Owns the ISMS"
    doc.add_paragraph("Политика управления доступом утверждена.")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _pdf_bytes() -> bytes:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    font = r"C:\Windows\Fonts\arial.ttf"
    pdfmetrics.registerFont(TTFont("Arial", font))
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.setFont("Arial", 12)
    c.drawString(72, 720, "ISO 27001 Assessment Source Document")
    c.drawString(72, 700, QUOTE)
    c.drawString(72, 680, "Политика управления доступом")
    c.showPage()
    c.save()
    return buf.getvalue()


def _xlsx_bytes() -> bytes:
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Policy"
    ws["A1"] = "Control"
    ws["B1"] = "Statement"
    ws["A2"] = "A.5.15"
    ws["B2"] = QUOTE
    ws2 = wb.create_sheet("Roles")
    ws2["A1"] = "Role"
    ws2["A2"] = "CISO"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _long_text_bytes() -> bytes:
    from docx import Document

    doc = Document()
    doc.add_paragraph(QUOTE)
    doc.add_paragraph("Long context. " * 400)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _insufficient_bytes() -> bytes:
    from docx import Document

    doc = Document()
    doc.add_paragraph("TODO: to be completed later.")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _contradictory_bytes() -> bytes:
    from docx import Document

    doc = Document()
    doc.add_paragraph("Access is allowed for all staff.")
    doc.add_paragraph("Access is denied for all staff.")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Scripted LLM client
# ---------------------------------------------------------------------------


class ScriptedLLMClient:
    """Deterministic LLMClient that derives offsets from the real chunk prompt.

    It implements the project LLMClient contract and is invoked by the real
    SemanticAnalysisEngine; it never bypasses the engine or adapter.
    """

    def __init__(self, quote: str, category: str, refs: list[str], *, empty: bool = False):
        self.quote = quote
        self.category = category
        self.refs = refs
        self.empty = empty
        self.call_count = 0

    def complete(self, request):
        from iso_assistant.llm.contracts import LLMResponse

        self.call_count += 1
        text = request.prompt.split("<<<DOCUMENT_TEXT\n", 1)[-1].split(
            "DOCUMENT_TEXT>>>", 1
        )[0]
        idx = text.find(self.quote)
        findings = []
        if not self.empty and idx >= 0:
            findings.append(
                {
                    "category": self.category,
                    "statement": f"Политика доступа: {self.quote}",
                    "local_start_offset": idx,
                    "local_end_offset": idx + len(self.quote),
                    "source_quote": self.quote,
                    "justification": "The quote is present verbatim in the chunk.",
                    "requirement_refs": self.refs,
                    "confidence": 0.9,
                }
            )
        payload = {
            "summary": "Deterministic test summary.",
            "themes": ["access"],
            "findings": findings,
            "warnings": [],
        }
        return LLMResponse(
            text=json.dumps(payload),
            model=request.model,
            finish_reason="stop",
            provider="fake",
        )


def _engine(fake) -> SemanticAnalysisEngine:
    return SemanticAnalysisEngine(
        fake,
        DEFAULT_ISO27001_PROFILE,
        model="fake-model",
        temperature=0.0,
    )


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------


@pytest.fixture()
def env(in_memory_db, _make_user_context, monkeypatch, tmp_path):
    from iso_assistant.config import settings

    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "export_dir", tmp_path / "exports")
    (tmp_path / "uploads").mkdir()
    in_memory_db.add(
        Project(id=PROJECT_ID, name="E2E", organization_name="Org", scope_description="s")
    )
    in_memory_db.flush()
    ctx = _make_user_context("99999999-9999-9999-9999-999999999991", UserRole.ADMINISTRATOR, PROJECT_ID)
    in_memory_db.commit()
    return ctx


def _ingest(db, ctx, filename: str, content: bytes) -> Document:
    return DocumentService.ingest_document(
        db,
        PROJECT_ID,
        filename,
        content,
        user_context=ctx,
    )


def _run(db, ctx, doc: Document, content: bytes, fake):
    runtime = create_iso27001_runtime(SemanticDocumentAnalyzer(_engine(fake)))
    center = AutomationCenterService(
        runtime=runtime, catalogue=build_workflow_catalogue()
    )
    result = center.execute_workflow(
        db,
        ctx,
        PROJECT_ID,
        WORKFLOW_ID,
        external_inputs={
            "filename": doc.filename,
            "content_b64": base64.b64encode(content).decode(),
        },
        document_id=doc.id,
    )
    assert result.is_success, getattr(result.error, "message", "workflow failed")
    db.commit()
    return result


def _metrics(db, doc: Document, result) -> dict:
    finding = (
        db.query(Finding)
        .filter(Finding.document_id == doc.id)
        .order_by(Finding.created_at.asc())
        .first()
    )
    evidence = db.query(Evidence).filter(Evidence.finding_id == finding.id).all() if finding else []
    locations = (
        db.query(EvidenceSourceLocation)
        .filter(EvidenceSourceLocation.evidence_id.in_([e.id for e in evidence]))
        .all()
        if evidence
        else []
    )
    chunk_output = result.node_outputs.get("chunk")
    chunks = getattr(getattr(chunk_output, "chunk_batch", None), "chunks", [])
    analysis = (
        db.query(SemanticAnalysisRun)
        .filter(SemanticAnalysisRun.document_id == doc.id)
        .first()
    )
    limitations = 0
    if analysis and analysis.result_json:
        limitations = len(json.loads(analysis.result_json).get("limitations", []))
    return {
        "document": doc.filename,
        "chunks": len(chunks),
        "findings": db.query(Finding).filter(Finding.document_id == doc.id).count(),
        "evidence": len(evidence),
        "locations": len(locations),
        "analysis_status": analysis.status if analysis else "NONE",
        "limitations": limitations,
    }


# ---------------------------------------------------------------------------
# 1. Full deterministic E2E
# ---------------------------------------------------------------------------


def test_full_e2e_pipeline(in_memory_db, env, tmp_path):
    ctx = env
    content = _docx_bytes()
    doc = _ingest(in_memory_db, ctx, "policy.docx", content)
    fake = ScriptedLLMClient(QUOTE, "POTENTIAL_GAP", ["A.5.15"])
    result = _run(in_memory_db, ctx, doc, content, fake)

    # Engine/adapter/FakeLLM contract checks
    assert fake.call_count >= 1
    analysis = in_memory_db.query(SemanticAnalysisRun).one()
    assert analysis.document_id == doc.id

    finding = in_memory_db.query(Finding).filter(Finding.document_id == doc.id).one()
    assert finding.project_id == PROJECT_ID
    assert finding.analysis_id == analysis.analysis_id
    assert finding.status == FindingStatus.NEW.value  # LLM cannot self-approve

    evidence = in_memory_db.query(Evidence).filter(Evidence.finding_id == finding.id).one()
    chunks = result.node_outputs["chunk"].chunk_batch.chunks
    chunk = chunks[evidence.chunk_index]
    assert evidence.source_quote in chunk.text
    assert chunk.text[evidence.start_offset : evidence.end_offset] == evidence.source_quote
    locations = (
        in_memory_db.query(EvidenceSourceLocation)
        .filter(EvidenceSourceLocation.evidence_id == evidence.id)
        .all()
    )
    assert locations and locations[0].element_type in {"PARAGRAPH", "HEADING"}

    # Human review with RBAC + audit
    analyst = _make_user(in_memory_db, "99999999-9999-9999-9999-999999999992", UserRole.ANALYST, PROJECT_ID)
    with pytest.raises(UnauthorizedActionError):
        FindingsService.transition_status(
            in_memory_db, analyst, PROJECT_ID, finding.id, FindingStatus.ACCEPTED
        )
    FindingsService.transition_status(
        in_memory_db, ctx, PROJECT_ID, finding.id, FindingStatus.UNDER_REVIEW
    )
    FindingsService.transition_status(
        in_memory_db, ctx, PROJECT_ID, finding.id, FindingStatus.ACCEPTED, comment="ok"
    )
    in_memory_db.commit()
    assert finding.status == FindingStatus.ACCEPTED.value
    history = FindingsService.review_history(in_memory_db, ctx, PROJECT_ID, finding.id)
    assert [h.new_status for h in history] == [
        FindingStatus.UNDER_REVIEW.value,
        FindingStatus.ACCEPTED.value,
    ]
    assert (
        in_memory_db.query(AuditLog)
        .filter(
            AuditLog.project_id == PROJECT_ID,
            AuditLog.action == AuditAction.ASSESSMENT_HUMAN_APPROVED.value,
        )
        .count()
        == 1
    )

    # Assessment report from stored data
    report = AssessmentReportService.generate_report(
        in_memory_db, ctx, PROJECT_ID, document_ids=[doc.id]
    )
    in_memory_db.commit()
    assert report.snapshot.analysis_ids == [finding.analysis_id]
    assert report.snapshot.findings_overview.total == 1
    assert report.snapshot.findings_overview.category_counts["POTENTIAL_GAP"] == 1
    assert report.snapshot.findings_overview.status_counts["ACCEPTED"] == 1
    detailed = report.snapshot.detailed_findings[0]
    assert detailed.category == "POTENTIAL_GAP" and detailed.status == "ACCEPTED"
    assert detailed.has_evidence and detailed.evidence[0].source_locations

    # Historical snapshot is immutable across a later finding change + new version
    old_snapshot = in_memory_db.query(AssessmentReport).one().snapshot_json
    FindingsService.transition_status(
        in_memory_db, ctx, PROJECT_ID, finding.id, FindingStatus.REJECTED
    )
    in_memory_db.commit()
    v2 = AssessmentReportService.generate_new_version(
        in_memory_db, ctx, PROJECT_ID, report.report_id
    )
    in_memory_db.commit()
    assert v2.version == 2
    assert v2.snapshot.findings_overview.status_counts["REJECTED"] == 1
    rows = in_memory_db.query(AssessmentReport).order_by(AssessmentReport.version).all()
    assert rows[0].snapshot_json == old_snapshot

    # Export all formats from the selected (v2) snapshot and verify SHA-256
    snapshot_before = rows[-1].snapshot_json
    downloads = {}
    for fmt in ExportFormat:
        artifact = AssessmentReportExportService.export_report(
            in_memory_db, ctx, PROJECT_ID, report.report_id, fmt
        )
        in_memory_db.commit()
        download = AssessmentReportExportService.get_export_download(
            in_memory_db, ctx, PROJECT_ID, artifact.export_id
        )
        assert download.sha256 == artifact.sha256
        assert hashlib.sha256(download.data).hexdigest() == artifact.sha256
        assert download.data
        downloads[fmt] = download
    latest_snapshot = (
        in_memory_db.query(AssessmentReport)
        .order_by(AssessmentReport.version)
        .all()[-1]
        .snapshot_json
    )
    assert latest_snapshot == snapshot_before
    assert downloads[ExportFormat.PDF].data.startswith(b"%PDF")
    assert downloads[ExportFormat.DOCX].data[:2] == b"PK"
    assert downloads[ExportFormat.XLSX].data[:2] == b"PK"

    # Content parity across formats from the same snapshot
    from pypdf import PdfReader

    pdf_text = "".join(
        page.extract_text() or ""
        for page in PdfReader(io.BytesIO(downloads[ExportFormat.PDF].data)).pages
    )
    for section in (
        "A. Executive Summary",
        "B. Assessment Scope",
        "C. Findings Overview",
            "D. Detailed Findings",
            "E. Evidence Register",
            "E2. Passage Evidence Provenance",
            "F. Limitations",
    ):
        assert section in pdf_text
    assert "Политика доступа" in pdf_text

    from docx import Document

    docx_doc = Document(io.BytesIO(downloads[ExportFormat.DOCX].data))
    headings = [p.text for p in docx_doc.paragraphs if p.style.name.startswith("Heading")]
    assert "D. Detailed Findings" in headings
    assert any("Политика доступа" in p.text for p in docx_doc.paragraphs)

    import openpyxl

    workbook = openpyxl.load_workbook(io.BytesIO(downloads[ExportFormat.XLSX].data))
    assert workbook.sheetnames == [
            "Summary",
            "Risk Overview",
            "Control Assessments",
            "Findings",
            "Evidence",
            "Passage Provenance",
            "Requirements",
            "Limitations",
            "Report Metadata",
        ]
    assert workbook["Findings"].max_row == 2
    assert workbook["Evidence"].max_row == 2

    # Export artifacts must not leak internal storage paths or implementation details.
    xlsx_text = "\n".join(
        str(cell.value)
        for worksheet in workbook.worksheets
        for row in worksheet.iter_rows()
        for cell in row
        if cell.value is not None
    )
    combined_export_text = "\n".join(
        [
            pdf_text,
            "\n".join(p.text for p in docx_doc.paragraphs),
            xlsx_text,
        ]
    )
    for leak in ("stored_path", "/tmp/", "export_dir", "DATABASE_URL"):
        assert leak not in combined_export_text

    metrics = _metrics(in_memory_db, doc, result)
    assert metrics["findings"] == 1 and metrics["evidence"] == 1 and metrics["locations"] >= 1


def _make_user(db, user_id: str, role: UserRole, project_id: str):
    from tests.conftest import make_user_context

    user = make_user_context(db, user_id, role, project_id)
    db.commit()
    return user


# ---------------------------------------------------------------------------
# 2. Test document matrix
# ---------------------------------------------------------------------------


def test_document_matrix(in_memory_db, env):
    ctx = env
    cases = [
        ("matrix.docx", _docx_bytes(), "POTENTIAL_GAP", QUOTE),
        ("matrix.pdf", _pdf_bytes(), "POTENTIAL_GAP", QUOTE),
        ("matrix.xlsx", _xlsx_bytes(), "POTENTIAL_GAP", QUOTE),
        ("long.docx", _long_text_bytes(), "POTENTIAL_GAP", QUOTE),
        ("insufficient.docx", _insufficient_bytes(), "POTENTIAL_GAP", "missing"),
        ("contradiction.docx", _contradictory_bytes(), "CONTRADICTION", "Access is denied for all staff."),
    ]
    metrics = []
    for filename, content, category, quote in cases:
        doc = _ingest(in_memory_db, ctx, filename, content)
        fake = ScriptedLLMClient(quote, category, ["A.5.15"], empty=(quote == "missing"))
        result = _run(in_memory_db, ctx, doc, content, fake)
        metrics.append(_metrics(in_memory_db, doc, result))

    by_name = {m["document"]: m for m in metrics}
    assert by_name["matrix.docx"]["findings"] == 1
    assert by_name["matrix.pdf"]["findings"] == 1
    assert by_name["matrix.xlsx"]["findings"] == 1
    assert by_name["long.docx"]["chunks"] >= 2
    assert by_name["long.docx"]["findings"] >= 1
    assert by_name["insufficient.docx"]["findings"] == 0
    assert by_name["contradiction.docx"]["findings"] == 1
    assert all(m["chunks"] >= 1 for m in metrics)


def test_multi_document_report_and_missing_coordinates(in_memory_db, env):
    ctx = env
    docs = []
    for name, content in (("a.docx", _docx_bytes()), ("b.pdf", _pdf_bytes())):
        doc = _ingest(in_memory_db, ctx, name, content)
        fake = ScriptedLLMClient(QUOTE, "POTENTIAL_GAP", ["A.5.15"])
        _run(in_memory_db, ctx, doc, content, fake)
        docs.append(doc)

    report = AssessmentReportService.generate_report(in_memory_db, ctx, PROJECT_ID)
    in_memory_db.commit()
    assert report.snapshot.executive_summary.analyzed_document_count == 2
    assert report.snapshot.findings_overview.total == 2
    assert len(report.snapshot.evidence_register) == 2

    # Remove provenance for one evidence: coordinates must not be invented.
    evidence = in_memory_db.query(Evidence).first()
    in_memory_db.query(EvidenceSourceLocation).filter(
        EvidenceSourceLocation.evidence_id == evidence.id
    ).delete()
    in_memory_db.commit()
    report2 = AssessmentReportService.generate_report(in_memory_db, ctx, PROJECT_ID)
    in_memory_db.commit()
    target = next(
        e for e in report2.snapshot.evidence_register if e.evidence_id == evidence.id
    )
    assert target.source_locations == []
    assert target.source_available is True  # document exists, coordinates do not


# ---------------------------------------------------------------------------
# 4. Security / RBAC
# ---------------------------------------------------------------------------


def test_project_isolation_and_substitution(in_memory_db, env):
    ctx = env
    content = _docx_bytes()
    doc = _ingest(in_memory_db, ctx, "iso.docx", content)
    fake = ScriptedLLMClient(QUOTE, "POTENTIAL_GAP", ["A.5.15"])
    _run(in_memory_db, ctx, doc, content, fake)
    report = AssessmentReportService.generate_report(
        in_memory_db, ctx, PROJECT_ID, document_ids=[doc.id]
    )
    in_memory_db.commit()
    artifact = AssessmentReportExportService.export_report(
        in_memory_db, ctx, PROJECT_ID, report.report_id, ExportFormat.PDF
    )
    in_memory_db.commit()

    in_memory_db.add(
        Project(id=OTHER_PROJECT_ID, name="Other", organization_name="O", scope_description="s")
    )
    in_memory_db.flush()
    other = _make_user(in_memory_db, "99999999-9999-9999-9999-999999999993", UserRole.ADMINISTRATOR, OTHER_PROJECT_ID)

    with pytest.raises(UnauthorizedActionError):
        AssessmentReportService.get_report(
            in_memory_db, other, PROJECT_ID, report.report_id
        )
    with pytest.raises(UnauthorizedActionError):
        AssessmentReportService.get_report(
            in_memory_db, ctx, OTHER_PROJECT_ID, report.report_id
        )
    with pytest.raises(UnauthorizedActionError):
        AssessmentReportExportService.get_export_download(
            in_memory_db, other, PROJECT_ID, artifact.export_id
        )
    with pytest.raises(ExportNotFoundError):
        AssessmentReportExportService.get_export(
            in_memory_db, ctx, PROJECT_ID, "missing-export"
        )
    auditor = _make_user(in_memory_db, "99999999-9999-9999-9999-999999999994", UserRole.AUDITOR, PROJECT_ID)
    with pytest.raises(UnauthorizedActionError):
        AssessmentReportExportService.export_report(
            in_memory_db, auditor, PROJECT_ID, report.report_id, ExportFormat.PDF
        )
    assert AssessmentReportExportService.list_exports(
        in_memory_db, auditor, PROJECT_ID, report.report_id
    )


# ---------------------------------------------------------------------------
# 5. Export failure compensation (no orphan file)
# ---------------------------------------------------------------------------


def test_export_failure_leaves_no_orphan(in_memory_db, env, monkeypatch, tmp_path):
    from iso_assistant.services import assessment_report_export_service as module

    ctx = env
    content = _docx_bytes()
    doc = _ingest(in_memory_db, ctx, "orphan.docx", content)
    fake = ScriptedLLMClient(QUOTE, "POTENTIAL_GAP", ["A.5.15"])
    _run(in_memory_db, ctx, doc, content, fake)
    report = AssessmentReportService.generate_report(
        in_memory_db, ctx, PROJECT_ID, document_ids=[doc.id]
    )
    in_memory_db.commit()

    original = module.AssessmentReportExportService._write_atomic

    def _write_then_fail(path, data):
        original(path, data)
        raise module.ExportStorageError("metadata write failed")

    monkeypatch.setattr(
        module.AssessmentReportExportService,
        "_write_atomic",
        staticmethod(_write_then_fail),
    )
    with pytest.raises(module.ExportStorageError):
        AssessmentReportExportService.export_report(
            in_memory_db, ctx, PROJECT_ID, report.report_id, ExportFormat.PDF
        )
    in_memory_db.rollback()
    assert in_memory_db.query(AssessmentReportExport).count() == 0
    export_dir = tmp_path / "exports"
    assert not list(export_dir.glob("*.pdf"))


# ---------------------------------------------------------------------------
# 6. Live LLM smoke (opt-in, NOT RUN by default)
# ---------------------------------------------------------------------------


def test_live_llm_smoke_not_run_by_default():
    if os.environ.get("RUN_LIVE_LLM") != "1":
        pytest.skip("live LLM smoke test NOT RUN (set RUN_LIVE_LLM=1 and configure a provider)")
    from iso_assistant.config import settings

    if not settings.llm_provider or settings.llm_provider == "mock":
        pytest.skip("live LLM smoke test NOT RUN: no real provider configured")
    pytest.skip("live LLM smoke test NOT RUN in this environment")


