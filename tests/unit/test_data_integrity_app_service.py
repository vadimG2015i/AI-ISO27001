"""Unit tests for the fail-closed Data Integrity application facade."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from iso_assistant.config import settings
from iso_assistant.constants import UserRole
from iso_assistant.db.models import AssessmentReport, AssessmentReportExport, Document
from iso_assistant.services import data_integrity_app_service as app
from iso_assistant.services.data_integrity_app_service import DataIntegrityAccessError
from tests.conftest import make_user_context


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _document(db, project, upload: Path, name: str, data: bytes) -> Document:
    target = upload / f"{name}.bin"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    doc = Document(
        project_id=project.id,
        filename=f"{name}.pdf",
        stored_path=str(target),
        file_type="PDF",
        file_extension=".pdf",
        file_hash=_sha(data),
        file_size_bytes=len(data),
        extraction_status="SUCCESS",
    )
    db.add(doc)
    db.flush()
    return doc


def _report(db, project) -> AssessmentReport:
    report = AssessmentReport(
        project_id=project.id,
        title="Report",
        report_type="FULL",
        status="FINAL",
        version=1,
        author_user_id="author",
        standard_edition="ISO/IEC 27001:2022",
        profile_id="p",
        profile_version="1",
        analysis_ids_json="[]",
        document_ids_json="[]",
        snapshot_json="{}",
        snapshot_version="1",
        content_fingerprint="f",
    )
    db.add(report)
    db.flush()
    return report


def _export(db, project, report, export_dir: Path, name: str, data: bytes):
    target = export_dir / f"{name}.pdf"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    row = AssessmentReportExport(
        project_id=project.id,
        report_id=report.id,
        report_version=1,
        format="PDF",
        filename=f"{name}.pdf",
        storage_path=str(target),
        size_bytes=len(data),
        mime_type="application/pdf",
        sha256=_sha(data),
        snapshot_fingerprint="f",
        created_by="author",
    )
    db.add(row)
    db.flush()
    return row


@pytest.fixture()
def dirs(tmp_path, monkeypatch):
    upload, export, quarantine = tmp_path / "u", tmp_path / "e", tmp_path / "q"
    monkeypatch.setattr(settings, "upload_dir", upload)
    monkeypatch.setattr(settings, "export_dir", export)
    monkeypatch.setattr(settings, "data_integrity_quarantine_dir", quarantine)
    return upload, export, quarantine


def test_non_admin_is_denied(in_memory_db, sample_project, dirs):
    analyst = make_user_context(in_memory_db, "analyst", UserRole.ANALYST, sample_project.id)
    with pytest.raises(DataIntegrityAccessError):
        app.inventory(analyst, in_memory_db, sample_project.id)


def test_admin_inventory_and_lifecycle_map(in_memory_db, sample_project, dirs):
    upload, _, _ = dirs
    _document(in_memory_db, sample_project, upload, "a", b"alpha")
    in_memory_db.commit()
    admin = make_user_context(in_memory_db, "admin", UserRole.ADMINISTRATOR, sample_project.id)

    result = app.inventory(admin, in_memory_db, sample_project.id)
    assert result.references_checked == 1
    assert app.get_lifecycle_map(admin, in_memory_db)


def test_facade_deletion_flow(in_memory_db, sample_project, dirs):
    _, export, _ = dirs
    report = _report(in_memory_db, sample_project)
    export_row = _export(in_memory_db, sample_project, report, export, "r", b"pdf")
    in_memory_db.commit()
    admin = make_user_context(in_memory_db, "admin", UserRole.ADMINISTRATOR, sample_project.id)

    plan = app.plan_deletion(admin, in_memory_db, "assessment_report_export", export_row.id)
    assert plan.safe is True
    phrase = app.deletion_confirmation_phrase("assessment_report_export", export_row.id)
    assert app.is_valid_deletion_confirmation("assessment_report_export", export_row.id, phrase)

    app.execute_deletion(admin, in_memory_db, plan, phrase)
    assert (
        in_memory_db.query(AssessmentReportExport)
        .filter(AssessmentReportExport.id == export_row.id)
        .first()
        is None
    )


def test_facade_reconciliation_flow(in_memory_db, sample_project, dirs):
    upload, _, _ = dirs
    upload.mkdir(parents=True, exist_ok=True)
    (upload / "orphan.bin").write_bytes(b"orphan")
    in_memory_db.commit()
    admin = make_user_context(in_memory_db, "admin", UserRole.ADMINISTRATOR, sample_project.id)

    plan = app.plan_reconciliation(admin, in_memory_db, sample_project.id)
    phrase = app.reconciliation_confirmation_phrase(plan.run_id)
    result = app.execute_reconciliation(
        admin, in_memory_db, plan, phrase, sample_project.id
    )
    assert len(result.quarantined) == 1