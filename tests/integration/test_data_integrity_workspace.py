"""Integration test: full Data Integrity workspace cycle (Milestone 6.4.4)."""

from __future__ import annotations

import hashlib

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from iso_assistant.config import settings
from iso_assistant.constants import AuditAction, UserRole
from iso_assistant.db.connection import Base
from iso_assistant.db.models import (
    AssessmentReport,
    AssessmentReportExport,
    AuditLog,
    Document,
    Project,
)
from iso_assistant.services import data_integrity_app_service as app
from iso_assistant.services.data_integrity_service import IntegrityIssueCode
from tests.conftest import make_user_context


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture()
def workspace(tmp_path, monkeypatch):
    upload = tmp_path / "uploads"
    export = tmp_path / "exports"
    quarantine = tmp_path / "quarantine"
    monkeypatch.setattr(settings, "upload_dir", upload)
    monkeypatch.setattr(settings, "export_dir", export)
    monkeypatch.setattr(settings, "data_integrity_quarantine_dir", quarantine)

    engine = create_engine(f"sqlite:///{tmp_path / 'app.db'}")
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(autocommit=False, autoflush=False, bind=engine)()
    yield session, upload, export, quarantine, engine
    session.close()
    engine.dispose()


def _seed(session, upload, export):
    project = Project(name="P", organization_name="Org")
    session.add(project)
    session.flush()

    doc_file = upload / "doc.bin"
    doc_file.parent.mkdir(parents=True, exist_ok=True)
    doc_file.write_bytes(b"document")
    doc = Document(
        project_id=project.id,
        filename="doc.pdf",
        stored_path=str(doc_file),
        file_type="PDF",
        file_extension=".pdf",
        file_hash=_sha(b"document"),
        file_size_bytes=len(b"document"),
        extraction_status="SUCCESS",
    )
    session.add(doc)

    report = AssessmentReport(
        project_id=project.id,
        title="R",
        report_type="FULL",
        status="FINAL",
        version=1,
        author_user_id="a",
        standard_edition="ISO/IEC 27001:2022",
        profile_id="p",
        profile_version="1",
        analysis_ids_json="[]",
        document_ids_json="[]",
        snapshot_json="{}",
        snapshot_version="1",
        content_fingerprint="f",
    )
    session.add(report)
    session.flush()

    export_file = export / "report.pdf"
    export_file.parent.mkdir(parents=True, exist_ok=True)
    export_file.write_bytes(b"report")
    export_row = AssessmentReportExport(
        project_id=project.id,
        report_id=report.id,
        report_version=1,
        format="PDF",
        filename="report.pdf",
        storage_path=str(export_file),
        size_bytes=len(b"report"),
        mime_type="application/pdf",
        sha256=_sha(b"report"),
        snapshot_fingerprint="f",
        created_by="a",
    )
    session.add(export_row)

    orphan = upload / "orphan.bin"
    orphan.write_bytes(b"orphan")
    session.commit()
    return project, doc, export_row, orphan


def test_full_cycle(workspace):
    session, upload, export, quarantine, _ = workspace
    project, _doc, export_row, orphan = _seed(session, upload, export)
    admin = make_user_context(session, "admin", UserRole.ADMINISTRATOR, project.id)

    # Read-only inventory must not create audit rows.
    before = session.query(AuditLog).count()
    inventory = app.inventory(admin, session, project.id)
    after = session.query(AuditLog).count()
    assert before == after
    assert inventory.counts.get(IntegrityIssueCode.ORPHAN_FILE.value) == 1

    # Reconciliation quarantines (moves) the orphan, never deletes it.
    plan = app.plan_reconciliation(admin, session, project.id)
    result = app.execute_reconciliation(
        admin,
        session,
        plan,
        app.reconciliation_confirmation_phrase(plan.run_id),
        project.id,
    )
    assert len(result.quarantined) == 1
    assert not orphan.exists()
    assert list(quarantine.iterdir())

    # Controlled deletion of the export removes row + file.
    del_plan = app.plan_deletion(admin, session, "assessment_report_export", export_row.id)
    assert del_plan.safe is True
    app.execute_deletion(
        admin,
        session,
        del_plan,
        app.deletion_confirmation_phrase("assessment_report_export", export_row.id),
    )
    assert (
        session.query(AssessmentReportExport)
        .filter(AssessmentReportExport.id == export_row.id)
        .first()
        is None
    )
    assert not (export / "report.pdf").exists()

    actions = {row.action for row in session.query(AuditLog).all()}
    assert AuditAction.DATA_FILE_QUARANTINED.value in actions
    assert AuditAction.DATA_LIFECYCLE_DELETION.value in actions


def test_non_admin_cannot_run_inventory(workspace):
    session, upload, export, _, _ = workspace
    project, *_ = _seed(session, upload, export)
    analyst = make_user_context(session, "analyst", UserRole.ANALYST, project.id)
    with pytest.raises(app.DataIntegrityAccessError):
        app.inventory(analyst, session, project.id)