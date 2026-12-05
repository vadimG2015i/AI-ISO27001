"""Unit tests for the PDF/DOCX/XLSX renderers (TASK 6.2.6).

Real files are generated and parsed back; no renderer is mocked.
"""

from __future__ import annotations

import io
import json
from datetime import UTC, datetime
from types import SimpleNamespace

from iso_assistant.analysis.contracts import (
    AnalysisStatus,
    FindingCategory,
    SemanticAnalysisResult,
)
from iso_assistant.analysis.findings import (
    EvidenceSourceLocationView,
    EvidenceView,
    FindingStatus,
)
from iso_assistant.analysis.profile import DEFAULT_ISO27001_PROFILE
from iso_assistant.reports.contracts import (
    AssessmentReportSnapshot,
    ReportRisk,
    RiskOverview,
)
from iso_assistant.reports.export_renderers import render_docx, render_pdf, render_xlsx
from iso_assistant.services.assessment_report_service import ReportSnapshotBuilder

NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
PROFILE_ID = DEFAULT_ISO27001_PROFILE.profile_id
PROFILE_VERSION = DEFAULT_ISO27001_PROFILE.version
EDITION = DEFAULT_ISO27001_PROFILE.standard_edition
CYRILLIC = "Политика управления доступом"
LONG_QUOTE = "Контроль доступа " + "x" * 600


def _finding(finding_id="f1", title="Access", description="Desc", status=FindingStatus.NEW):
    return SimpleNamespace(
        finding_id=finding_id,
        analysis_id="a1",
        document_id="d1",
        category=FindingCategory.POTENTIAL_GAP.value,
        title=title,
        description=description,
        justification="Justification",
        confidence=0.7,
        status=status.value,
        requirement_refs=json.dumps(["A.5.15"]),
        standard_edition=EDITION,
    )


def _evidence(evidence_id="e1", quote="Access", with_location=True):
    view = EvidenceView(
        evidence_id=evidence_id,
        finding_id="f1",
        document_id="d1",
        chunk_index=0,
        chunk_id="chunk-0",
        source_quote=quote,
        start_offset=0,
        end_offset=len(quote),
        page_number=None,
        section=None,
    )
    locations = {}
    if with_location:
        locations[evidence_id] = [
            EvidenceSourceLocationView(
                evidence_id=evidence_id,
                document_id="d1",
                element_type="PAGE",
                page_number=1,
                paragraph_index=None,
                sheet_name=None,
                cell_address=None,
                table_index=None,
                row_index=None,
                column_index=None,
                prepared_start=0,
                prepared_end=len(quote),
            )
        ]
    return view, locations


def _snapshot():
    analysis = SimpleNamespace(
        id="run-a1",
        analysis_id="a1",
        document_id="d1",
        provider="ollama",
        model="m",
        profile_id=PROFILE_ID,
        profile_version=PROFILE_VERSION,
        status=AnalysisStatus.COMPLETED.value,
    )
    result = SemanticAnalysisResult(
        analysis_id="a1",
        document_id="d1",
        filename="d1.pdf",
        provider="ollama",
        model="m",
        profile_id=PROFILE_ID,
        profile_version=PROFILE_VERSION,
        standard_edition=EDITION,
        status=AnalysisStatus.COMPLETED,
        summary="s",
        findings=[],
        analyzed_chunk_count=1,
    )
    ev, locs = _evidence(quote=LONG_QUOTE)
    finding = _finding(title=CYRILLIC, description=CYRILLIC)
    snapshot = ReportSnapshotBuilder.build(
        project=SimpleNamespace(name="Проект", scope_description="Охват"),
        report_title="Отчёт",
        report_type="ISO27001_ASSESSMENT",
        standard_edition=EDITION,
        profile_id=PROFILE_ID,
        profile_version=PROFILE_VERSION,
        generated_at=NOW,
        report_version=1,
        initiator_user_id="u1",
        analysis_ids=["a1"],
        document_ids=["d1"],
        analyses=[analysis],
        results={"a1": result},
        findings=[finding],
        evidence_by_finding={"f1": [ev]},
        locations_by_evidence=locs,
        history_by_finding={},
        document_names={"d1": "d1.pdf"},
        document_status={"d1": "SUCCESS"},
        document_types={"d1": "PDF"},
    )
    return snapshot


def test_pdf_has_all_sections_and_cyrillic():
    data = render_pdf(_snapshot(), report_id="r1")
    assert data.startswith(b"%PDF")

    from pypdf import PdfReader

    text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)
    for section in (
        "A. Executive Summary",
        "B. Assessment Scope",
        "C. Findings Overview",
        "D. Detailed Findings",
        "E. Evidence Register",
        "F. Limitations",
    ):
        assert section in text
    assert CYRILLIC in text
    assert "fragment only" not in text  # provenance is present


def test_pdf_long_quote_not_truncated():
    from pypdf import PdfReader

    data = render_pdf(_snapshot(), report_id="r1")
    text = "".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)
    assert LONG_QUOTE[-20:] in text


def test_pdf_without_coordinates_says_fragment_only():
    from pypdf import PdfReader

    ev, locs = _evidence(quote="Access", with_location=False)
    snapshot = _snapshot()
    # Rebuild with an evidence that has no source locations.
    finding = _finding()
    rebuilt = ReportSnapshotBuilder.build(
        project=SimpleNamespace(name="P", scope_description="s"),
        report_title="R",
        report_type="ISO27001_ASSESSMENT",
        standard_edition=EDITION,
        profile_id=PROFILE_ID,
        profile_version=PROFILE_VERSION,
        generated_at=NOW,
        report_version=1,
        initiator_user_id="u1",
        analysis_ids=["a1"],
        document_ids=["d1"],
        analyses=[
            SimpleNamespace(
                id="run-a1",
                analysis_id="a1",
                document_id="d1",
                provider="p",
                model="m",
                profile_id=PROFILE_ID,
                profile_version=PROFILE_VERSION,
                status=AnalysisStatus.COMPLETED.value,
            )
        ],
        results={
            "a1": SemanticAnalysisResult(
                analysis_id="a1",
                document_id="d1",
                filename="d1.pdf",
                provider="p",
                model="m",
                profile_id=PROFILE_ID,
                profile_version=PROFILE_VERSION,
                standard_edition=EDITION,
                status=AnalysisStatus.COMPLETED,
                summary="s",
                findings=[],
                analyzed_chunk_count=1,
            )
        },
        findings=[finding],
        evidence_by_finding={"f1": [ev]},
        locations_by_evidence=locs,
        history_by_finding={},
        document_names={"d1": "d1.pdf"},
        document_status={"d1": "SUCCESS"},
        document_types={"d1": "PDF"},
    )
    assert snapshot is not None
    data = render_pdf(rebuilt, report_id="r1")
    text = "".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)
    assert "fragment only" in text


def test_docx_sections_styles_and_cyrillic():
    from docx import Document

    document = Document(io.BytesIO(render_docx(_snapshot(), report_id="r1")))
    headings = [p.text for p in document.paragraphs if p.style.name.startswith("Heading")]
    for section in (
        "A. Executive Summary",
        "B. Assessment Scope",
        "C. Findings Overview",
        "D. Detailed Findings",
        "E. Evidence Register",
        "F. Limitations",
    ):
        assert section in headings
    all_text = "\n".join(p.text for p in document.paragraphs)
    assert CYRILLIC in all_text
    assert len(document.tables) >= 3
    assert document.core_properties.comments.startswith("fingerprint=")


def test_xlsx_sheets_counts_and_formula_injection():
    from openpyxl import load_workbook

    snapshot = _snapshot()
    workbook = load_workbook(io.BytesIO(render_xlsx(snapshot, report_id="r1")))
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
    findings = workbook["Findings"]
    assert findings.max_row == 2  # header + one finding
    evidence = workbook["Evidence"]
    assert evidence.max_row == 2
    assert evidence.cell(row=2, column=4).value == LONG_QUOTE
    assert evidence.cell(row=2, column=8).value == 1  # page
    requirements = workbook["Requirements"]
    assert requirements.cell(row=2, column=2).value == "A.5.15"


def test_xlsx_formula_injection_is_text():
    from openpyxl import load_workbook

    finding = _finding(title="=SUM(A1:A2)")
    snapshot = _snapshot()
    rebuilt = snapshot.model_copy(
        update={
            "detailed_findings": [
                f.model_copy(update={"title": "=SUM(A1:A2)"})
                for f in snapshot.detailed_findings
            ]
        }
    )
    workbook = load_workbook(io.BytesIO(render_xlsx(rebuilt, report_id="r1")))
    cell = workbook["Findings"].cell(row=2, column=5)
    assert cell.value == "=SUM(A1:A2)"
    assert cell.data_type == "s"
    assert finding.title.startswith("=")


def test_xlsx_empty_values_are_safe():
    from openpyxl import load_workbook

    snapshot = _snapshot()
    workbook = load_workbook(io.BytesIO(render_xlsx(snapshot, report_id="r1")))
    ws = workbook["Evidence"]
    assert ws.cell(row=2, column=9).value is None  # section not available
    assert ws.cell(row=2, column=12).value == "yes"


def test_snapshot_unchanged_by_renderers():
    snapshot = _snapshot()
    before = snapshot.model_dump_json()
    render_pdf(snapshot, report_id="r1")
    render_docx(snapshot, report_id="r1")
    render_xlsx(snapshot, report_id="r1")
    assert snapshot.model_dump_json() == before
    assert isinstance(snapshot, AssessmentReportSnapshot)