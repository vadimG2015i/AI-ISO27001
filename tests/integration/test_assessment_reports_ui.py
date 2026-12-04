"""Integration tests for the Assessment Reports UI (TASK 6.2.5).

A fake Streamlit module records calls; all data access goes through the real
AssessmentReportService against the in-memory database.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy.orm import sessionmaker

from iso_assistant.analysis.collector import AnalysisRecord
from iso_assistant.analysis.contracts import (
    AnalysisStatus,
    FindingCategory,
    SemanticAnalysisResult,
    SemanticFinding,
    SourceChunkReference,
)
from iso_assistant.analysis.profile import DEFAULT_ISO27001_PROFILE
from iso_assistant.automation.tasks.iso27001.document_chunk import (
    DocumentChunk,
    TextSegmentModel,
)
from iso_assistant.constants import UserRole
from iso_assistant.db.models import Document, Project
from iso_assistant.reports.export_contracts import ExportFormat
from iso_assistant.services.assessment_report_export_service import (
    AssessmentReportExportService,
)
from iso_assistant.services.assessment_report_service import AssessmentReportService
from iso_assistant.services.findings_service import FindingsService
from ui import assessment_reports

PROJECT_ID = "33333333-3333-3333-3333-333333333333"


class _Ctx:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeSt:
    def __init__(self) -> None:
        self.session_state: dict = {}
        self.selectbox_answers: dict = {}
        self.multiselect_answers: dict = {}
        self.text_input_answers: dict = {}
        self.pressed_buttons: set[str] = set()
        self.errors: list[str] = []
        self.successes: list[str] = []
        self.warnings: list[str] = []
        self.infos: list[str] = []
        self.dataframes: list = []
        self.downloads: list[dict] = []

    def subheader(self, *a, **k):
        pass

    def write(self, *a, **k):
        pass

    def markdown(self, *a, **k):
        pass

    def caption(self, *a, **k):
        pass

    def info(self, message):
        self.infos.append(message)

    def warning(self, message):
        self.warnings.append(message)

    def error(self, message):
        self.errors.append(message)

    def success(self, message):
        self.successes.append(message)

    def dataframe(self, data, **k):
        self.dataframes.append(data)

    def selectbox(self, label, options, **k):
        return self.selectbox_answers.get(k.get("key"), options[0])

    def multiselect(self, label, options, **k):
        return self.multiselect_answers.get(k.get("key"), [])

    def text_input(self, label, **k):
        return self.text_input_answers.get(k.get("key"), "")

    def radio(self, label, options, **k):
        return self.session_state.get(k.get("key"), options[0])

    def button(self, label, **k):
        return label in self.pressed_buttons

    def rerun(self):
        pass

    def expander(self, *a, **k):
        return _Ctx()

    def columns(self, spec):
        return [_Ctx() for _ in range(spec)]

    def download_button(self, label, data=None, file_name=None, mime=None, **k):
        self.downloads.append(
            {"label": label, "file_name": file_name, "mime": mime, "data": data}
        )
        return False


def _record():
    text = "Access Control"
    chunk = DocumentChunk(chunk_index=0, text=text, start_offset=0, end_offset=len(text))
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
        analysis_id="a1",
        document_id="d1",
        filename="d1.pdf",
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


@pytest.fixture()
def seeded(in_memory_db, _make_user_context, monkeypatch, tmp_path):
    from iso_assistant.services import assessment_report_export_service as export_module

    monkeypatch.setattr(export_module.settings, "export_dir", tmp_path / "exports")
    in_memory_db.add(
        Project(id=PROJECT_ID, name="Acme", organization_name="O", scope_description="s")
    )
    in_memory_db.flush()
    ctx = _make_user_context("u-1", UserRole.ADMINISTRATOR, PROJECT_ID)
    in_memory_db.add(
        Document(
            id="d1",
            project_id=PROJECT_ID,
            filename="d1.pdf",
            file_type="PDF",
            file_extension=".pdf",
            file_hash="d1",
            file_size_bytes=10,
            extraction_status="SUCCESS",
            raw_text="Access Control",
        )
    )
    in_memory_db.flush()
    FindingsService.persist_from_analysis(in_memory_db, ctx, PROJECT_ID, _record())
    in_memory_db.commit()

    engine = in_memory_db.get_bind()
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    monkeypatch.setattr(assessment_reports, "SessionLocal", TestingSessionLocal)
    return SimpleNamespace(context=ctx), in_memory_db


def test_list_view_renders_reports(seeded, monkeypatch):
    trusted, db = seeded
    AssessmentReportService.generate_report(db, trusted.context, PROJECT_ID)
    db.commit()

    fake = FakeSt()
    monkeypatch.setattr(assessment_reports, "st", fake)
    assessment_reports.render_assessment_reports(trusted, SimpleNamespace(id=PROJECT_ID))

    assert fake.errors == []
    assert len(fake.dataframes) == 1
    assert fake.dataframes[0][0]["Findings"] == 1


def test_detail_view_renders_sections_and_coordinates(seeded, monkeypatch):
    trusted, db = seeded
    report = AssessmentReportService.generate_report(db, trusted.context, PROJECT_ID)
    db.commit()

    fake = FakeSt()
    fake.session_state["assessment_view"] = "Report detail"
    fake.session_state["assessment_selected_report_id"] = report.report_id
    monkeypatch.setattr(assessment_reports, "st", fake)
    assessment_reports.render_assessment_reports(trusted, SimpleNamespace(id=PROJECT_ID))

    assert fake.errors == []
    # scope, analyses, evidence register
    assert len(fake.dataframes) == 3
    evidence_df = fake.dataframes[2]
    assert evidence_df[0]["Coordinates"] == "page 1"
    assert evidence_df[0]["Source"] == "available"


def test_generate_view_creates_report(seeded, monkeypatch):
    trusted, db = seeded
    fake = FakeSt()
    fake.session_state["assessment_view"] = "Generate"
    fake.pressed_buttons.add("Generate report")
    monkeypatch.setattr(assessment_reports, "st", fake)

    assessment_reports.render_assessment_reports(trusted, SimpleNamespace(id=PROJECT_ID))

    assert fake.errors == []
    assert any("Report generated" in m for m in fake.successes)
    reports = AssessmentReportService.list_reports(db, trusted.context, PROJECT_ID)
    assert len(reports) == 1


def test_detail_view_exports_and_downloads(seeded, monkeypatch):
    trusted, db = seeded
    report = AssessmentReportService.generate_report(db, trusted.context, PROJECT_ID)
    db.commit()

    fake = FakeSt()
    fake.session_state["assessment_view"] = "Report detail"
    fake.session_state["assessment_selected_report_id"] = report.report_id
    fake.pressed_buttons.add("Export PDF")
    monkeypatch.setattr(assessment_reports, "st", fake)

    assessment_reports.render_assessment_reports(trusted, SimpleNamespace(id=PROJECT_ID))

    assert fake.errors == []
    assert any("PDF export created" in m for m in fake.successes)
    exports = AssessmentReportExportService.list_exports(
        db, trusted.context, PROJECT_ID, report.report_id
    )
    assert len(exports) == 1
    assert exports[0].format == ExportFormat.PDF.value

    # Re-render without the export button to list and offer the download.
    fake2 = FakeSt()
    fake2.session_state["assessment_view"] = "Report detail"
    fake2.session_state["assessment_selected_report_id"] = report.report_id
    monkeypatch.setattr(assessment_reports, "st", fake2)
    assessment_reports.render_assessment_reports(trusted, SimpleNamespace(id=PROJECT_ID))

    assert fake2.errors == []
    assert len(fake2.downloads) == 1
    assert fake2.downloads[0]["data"]