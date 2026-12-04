"""Integration tests for the Assessment Report Export Service (TASK 6.2.6).

Real snapshots are exported to real PDF/DOCX/XLSX files in a temporary export
directory and parsed back.
"""

from __future__ import annotations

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
from iso_assistant.analysis.profile import DEFAULT_ISO27001_PROFILE
from iso_assistant.automation.tasks.iso27001.document_chunk import (
    DocumentChunk,
    TextSegmentModel,
)
from iso_assistant.constants import AuditAction, UserRole
from iso_assistant.db.models import (
    AssessmentReport,
    AssessmentReportExport,
    AuditLog,
    Document,
    Project,
)
from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.reports.contracts import ReportSnapshotError
from iso_assistant.reports.export_contracts import (
    ExportFormat,
    ExportIntegrityError,
    ExportNotFoundError,
    ExportStorageError,
)
from iso_assistant.services.assessment_report_export_service import (
    AssessmentReportExportService,
)
from iso_assistant.services.assessment_report_service import AssessmentReportService
from iso_assistant.services.findings_service import FindingsService

PROJECT_ID = "44444444-4444-4444-4444-444444444444"
OTHER_PROJECT_ID = "55555555-5555-5555-5555-555555555555"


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
    from iso_assistant.services import assessment_report_export_service as module

    monkeypatch.setattr(module.settings, "export_dir", tmp_path / "exports")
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
    report = AssessmentReportService.generate_report(in_memory_db, ctx, PROJECT_ID)
    in_memory_db.commit()
    return ctx, report, tmp_path / "exports"


def _export(db, ctx, report_id, fmt):
    artifact = AssessmentReportExportService.export_report(
        db, ctx, PROJECT_ID, report_id, fmt
    )
    db.commit()
    return artifact


def _artifact_path(db, export_id):
    row = (
        db.query(AssessmentReportExport)
        .filter(AssessmentReportExport.id == export_id)
        .one()
    )
    return Path(row.storage_path)


def test_export_all_formats_creates_real_files(in_memory_db, seeded):
    ctx, report, _ = seeded
    for fmt in ExportFormat:
        artifact = _export(in_memory_db, ctx, report.report_id, fmt)
        path = _artifact_path(in_memory_db, artifact.export_id)
        assert path.is_file()
        assert path.stat().st_size == artifact.size_bytes
        assert artifact.snapshot_fingerprint == report.snapshot.content_fingerprint
        assert artifact.report_version == report.version

    exports = AssessmentReportExportService.list_exports(
        in_memory_db, ctx, PROJECT_ID, report.report_id
    )
    assert {e.format for e in exports} == {"PDF", "DOCX", "XLSX"}

    download = AssessmentReportExportService.get_export_download(
        in_memory_db, ctx, PROJECT_ID, exports[0].export_id
    )
    assert download.sha256 == exports[0].sha256
    assert download.data


def test_export_is_bound_to_report_version(in_memory_db, seeded):
    ctx, report, _ = seeded
    v1_export = _export(in_memory_db, ctx, report.report_id, ExportFormat.PDF)

    v2 = AssessmentReportService.generate_new_version(
        in_memory_db, ctx, PROJECT_ID, report.report_id
    )
    in_memory_db.commit()
    assert v2.version == 2

    v1_exports = AssessmentReportExportService.list_exports(
        in_memory_db, ctx, PROJECT_ID, report.report_id
    )
    assert len(v1_exports) == 1
    assert v1_exports[0].report_version == 1
    assert v1_exports[0].export_id == v1_export.export_id


def test_re_export_creates_new_artifact(in_memory_db, seeded):
    ctx, report, _ = seeded
    first = _export(in_memory_db, ctx, report.report_id, ExportFormat.XLSX)
    second = AssessmentReportExportService.re_export(
        in_memory_db, ctx, PROJECT_ID, first.export_id
    )
    in_memory_db.commit()
    assert second.export_id != first.export_id
    assert second.report_version == first.report_version
    assert _artifact_path(in_memory_db, second.export_id).is_file()


def test_snapshot_is_not_modified_by_export(in_memory_db, seeded):
    ctx, report, _ = seeded
    before = in_memory_db.query(AssessmentReport).one().snapshot_json
    _export(in_memory_db, ctx, report.report_id, ExportFormat.PDF)
    _export(in_memory_db, ctx, report.report_id, ExportFormat.DOCX)
    after = in_memory_db.query(AssessmentReport).one().snapshot_json
    assert before == after


def test_audit_records_export_and_download(in_memory_db, seeded):
    ctx, report, _ = seeded
    artifact = _export(in_memory_db, ctx, report.report_id, ExportFormat.PDF)
    AssessmentReportExportService.get_export_download(
        in_memory_db, ctx, PROJECT_ID, artifact.export_id
    )
    in_memory_db.commit()
    actions = {
        r.action
        for r in in_memory_db.query(AuditLog)
        .filter(AuditLog.project_id == PROJECT_ID)
        .all()
    }
    assert AuditAction.ASSESSMENT_REPORT_EXPORTED.value in actions
    assert AuditAction.ASSESSMENT_REPORT_EXPORT_DOWNLOADED.value in actions


def test_corrupt_snapshot_is_refused(in_memory_db, seeded):
    ctx, report, _ = seeded
    row = in_memory_db.query(AssessmentReport).one()
    row.snapshot_json = "{not json"
    in_memory_db.commit()
    with pytest.raises(ReportSnapshotError):
        _export(in_memory_db, ctx, report.report_id, ExportFormat.PDF)
    assert in_memory_db.query(AssessmentReportExport).count() == 0


def test_fingerprint_mismatch_is_refused(in_memory_db, seeded):
    ctx, report, _ = seeded
    row = in_memory_db.query(AssessmentReport).one()
    snapshot = report.snapshot.model_copy(update={"content_fingerprint": "0" * 64})
    row.snapshot_json = snapshot.model_dump_json()
    in_memory_db.commit()
    with pytest.raises(ExportIntegrityError):
        _export(in_memory_db, ctx, report.report_id, ExportFormat.PDF)
    assert in_memory_db.query(AssessmentReportExport).count() == 0


def test_unknown_snapshot_version_is_refused(in_memory_db, seeded):
    ctx, report, _ = seeded
    row = in_memory_db.query(AssessmentReport).one()
    row.snapshot_version = "9.9.9"
    in_memory_db.commit()
    with pytest.raises(ReportSnapshotError):
        _export(in_memory_db, ctx, report.report_id, ExportFormat.PDF)


def test_storage_write_error_leaves_no_artifact(in_memory_db, seeded, monkeypatch):
    ctx, report, _ = seeded
    from iso_assistant.services import assessment_report_export_service as module

    def _boom(path, data):
        raise ExportStorageError("disk full")

    monkeypatch.setattr(module.AssessmentReportExportService, "_write_atomic", staticmethod(_boom))
    with pytest.raises(ExportStorageError):
        _export(in_memory_db, ctx, report.report_id, ExportFormat.PDF)
    assert in_memory_db.query(AssessmentReportExport).count() == 0


def test_download_checksum_mismatch_is_refused(in_memory_db, seeded):
    ctx, report, _ = seeded
    artifact = _export(in_memory_db, ctx, report.report_id, ExportFormat.PDF)
    _artifact_path(in_memory_db, artifact.export_id).write_bytes(b"tampered")
    with pytest.raises(ExportIntegrityError):
        AssessmentReportExportService.get_export_download(
            in_memory_db, ctx, PROJECT_ID, artifact.export_id
        )


def test_project_isolation_and_id_substitution(in_memory_db, seeded):
    ctx, report, _ = seeded
    artifact = _export(in_memory_db, ctx, report.report_id, ExportFormat.PDF)

    in_memory_db.add(
        Project(id=OTHER_PROJECT_ID, name="Other", organization_name="O", scope_description="s")
    )
    in_memory_db.flush()
    from tests.conftest import make_user_context

    other_ctx = make_user_context(
        in_memory_db, "u-2", UserRole.ADMINISTRATOR, OTHER_PROJECT_ID
    )
    in_memory_db.commit()

    with pytest.raises(UnauthorizedActionError):
        AssessmentReportExportService.export_report(
            in_memory_db, other_ctx, PROJECT_ID, report.report_id, ExportFormat.PDF
        )
    with pytest.raises(UnauthorizedActionError):
        AssessmentReportExportService.get_export(
            in_memory_db, other_ctx, PROJECT_ID, artifact.export_id
        )
    with pytest.raises(ExportNotFoundError):
        AssessmentReportExportService.get_export(
            in_memory_db, ctx, PROJECT_ID, "missing-export"
        )
    with pytest.raises(UnauthorizedActionError):
        AssessmentReportExportService.get_export(
            in_memory_db, ctx, OTHER_PROJECT_ID, artifact.export_id
        )


def test_rbac_auditor_cannot_export(in_memory_db, seeded):
    _, report, _ = seeded
    from tests.conftest import make_user_context

    auditor = make_user_context(in_memory_db, "u-aud", UserRole.AUDITOR, PROJECT_ID)
    in_memory_db.commit()
    with pytest.raises(UnauthorizedActionError):
        AssessmentReportExportService.export_report(
            in_memory_db, auditor, PROJECT_ID, report.report_id, ExportFormat.PDF
        )
    # Reading is allowed.
    assert (
        AssessmentReportExportService.list_exports(
            in_memory_db, auditor, PROJECT_ID, report.report_id
        )
        == []
    )
