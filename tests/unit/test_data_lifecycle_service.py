"""Unit tests for controlled lifecycle management (Milestone 6.4.4)."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from iso_assistant.constants import UserRole
from iso_assistant.db.models import (
    AssessmentReport,
    AssessmentReportExport,
    ControlEvidenceLink,
    Document,
    ISOControl,
    Project,
)
from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.services import document_service
from iso_assistant.services.data_integrity_service import DataIntegrityService
from iso_assistant.services.data_lifecycle_service import (
    DataLifecycleService,
    deletion_confirmation,
    lifecycle_map,
    reconciliation_confirmation,
)
from tests.conftest import make_user_context


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _document(db, project: Project, upload: Path, name: str, data: bytes) -> Document:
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


def _report(db, project: Project) -> AssessmentReport:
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


def _link(db, project, control: ISOControl, document: Document) -> ControlEvidenceLink:
    link = ControlEvidenceLink(
        project_id=project.id,
        control_id=control.id,
        evidence_id=document.id,
        mapping_source="TEST",
        mapping_reason="test mapping",
    )
    db.add(link)
    db.flush()
    return link


def _control(db) -> ISOControl:
    control = ISOControl(
        id="A.5.1",
        category="Annex A",
        theme="Organizational",
        title="Policies",
        standard_version="ISO/IEC 27001:2022",
    )
    db.add(control)
    db.flush()
    return control


def _admin(db, project):
    return make_user_context(db, "admin", UserRole.ADMINISTRATOR, project.id)


def _service(upload: Path, export: Path, quarantine: Path) -> DataLifecycleService:
    return DataLifecycleService(upload, export, quarantine)


def test_lifecycle_map_has_file_bearing_entities():
    entities = {item.entity_type: item for item in lifecycle_map()}
    assert entities["document"].file_field == "stored_path"
    assert entities["assessment_report_export"].storage_root == "export"
    assert any(edge.blocking for edge in entities["document"].dependents)


def test_dependency_report_blocks_document_with_control_link(
    in_memory_db, sample_project, tmp_path
):
    upload, export, quarantine = tmp_path / "u", tmp_path / "e", tmp_path / "q"
    doc = _document(in_memory_db, sample_project, upload, "a", b"alpha")
    control = _control(in_memory_db)
    _link(in_memory_db, sample_project, control, doc)
    in_memory_db.commit()

    report = _service(upload, export, quarantine).dependency_report(
        in_memory_db, _admin(in_memory_db, sample_project), "document", doc.id
    )

    assert report.exists is True
    assert report.blocking_count >= 1
    assert report.safe_to_delete is False


def test_dependency_report_allows_export(in_memory_db, sample_project, tmp_path):
    upload, export, quarantine = tmp_path / "u", tmp_path / "e", tmp_path / "q"
    report_row = _report(in_memory_db, sample_project)
    export_row = _export(in_memory_db, sample_project, report_row, export, "r", b"pdf")
    in_memory_db.commit()

    report = _service(upload, export, quarantine).dependency_report(
        in_memory_db, _admin(in_memory_db, sample_project), "assessment_report_export", export_row.id
    )

    assert report.safe_to_delete is True
    assert report.blocking_count == 0


def test_export_deletion_removes_row_and_file(in_memory_db, sample_project, tmp_path):
    upload, export, quarantine = tmp_path / "u", tmp_path / "e", tmp_path / "q"
    report_row = _report(in_memory_db, sample_project)
    export_row = _export(in_memory_db, sample_project, report_row, export, "r", b"pdf")
    stored = Path(export_row.storage_path)
    in_memory_db.commit()
    service = _service(upload, export, quarantine)
    admin = _admin(in_memory_db, sample_project)

    plan = service.plan_deletion(
        in_memory_db, admin, "assessment_report_export", export_row.id
    )
    assert plan.safe is True

    result = service.execute_deletion(
        in_memory_db,
        plan,
        deletion_confirmation("assessment_report_export", export_row.id),
        admin,
    )

    assert result.status == "completed"
    assert not stored.exists()
    assert (
        in_memory_db.query(AssessmentReportExport)
        .filter(AssessmentReportExport.id == export_row.id)
        .first()
        is None
    )


def test_export_deletion_wrong_confirmation_is_refused(
    in_memory_db, sample_project, tmp_path
):
    upload, export, quarantine = tmp_path / "u", tmp_path / "e", tmp_path / "q"
    report_row = _report(in_memory_db, sample_project)
    export_row = _export(in_memory_db, sample_project, report_row, export, "r", b"pdf")
    in_memory_db.commit()
    service = _service(upload, export, quarantine)
    admin = _admin(in_memory_db, sample_project)
    plan = service.plan_deletion(
        in_memory_db, admin, "assessment_report_export", export_row.id
    )

    with pytest.raises(PermissionError):
        service.execute_deletion(in_memory_db, plan, "wrong", admin)


def test_document_deletion_blocked_by_control_link(
    in_memory_db, sample_project, tmp_path
):
    upload, export, quarantine = tmp_path / "u", tmp_path / "e", tmp_path / "q"
    doc = _document(in_memory_db, sample_project, upload, "a", b"alpha")
    control = _control(in_memory_db)
    _link(in_memory_db, sample_project, control, doc)
    in_memory_db.commit()
    service = _service(upload, export, quarantine)
    admin = _admin(in_memory_db, sample_project)

    plan = service.plan_deletion(in_memory_db, admin, "document", doc.id)
    assert plan.safe is False
    with pytest.raises(PermissionError):
        service.execute_deletion(
            in_memory_db, plan, deletion_confirmation("document", doc.id), admin
        )


def test_document_deletion_succeeds_without_dependents(
    in_memory_db, sample_project, tmp_path, monkeypatch
):
    upload, export, quarantine = tmp_path / "u", tmp_path / "e", tmp_path / "q"
    doc = _document(in_memory_db, sample_project, upload, "a", b"alpha")
    stored = Path(doc.stored_path)
    in_memory_db.commit()
    monkeypatch.setattr(document_service.settings, "upload_dir", upload)
    service = _service(upload, export, quarantine)
    admin = _admin(in_memory_db, sample_project)

    plan = service.plan_deletion(in_memory_db, admin, "document", doc.id)
    assert plan.safe is True
    service.execute_deletion(
        in_memory_db, plan, deletion_confirmation("document", doc.id), admin
    )

    assert not stored.exists()
    assert in_memory_db.query(Document).filter(Document.id == doc.id).first() is None


def test_reconciliation_quarantines_orphan_without_deleting(
    in_memory_db, sample_project, tmp_path
):
    upload, export, quarantine = tmp_path / "u", tmp_path / "e", tmp_path / "q"
    upload.mkdir(parents=True, exist_ok=True)
    orphan = upload / "orphan.bin"
    orphan.write_bytes(b"orphan")
    in_memory_db.commit()
    service = _service(upload, export, quarantine)
    admin = _admin(in_memory_db, sample_project)

    inventory = DataIntegrityService(upload, export).inventory(
        in_memory_db, admin, sample_project.id
    )
    plan = service.plan_reconciliation(inventory)
    assert any(a.action == "QUARANTINE_ORPHAN_FILE" for a in plan.actions)

    result = service.execute_reconciliation(
        in_memory_db,
        plan,
        reconciliation_confirmation(inventory.run_id),
        admin,
        sample_project.id,
    )

    assert result.status == "completed"
    assert len(result.quarantined) == 1
    assert not orphan.exists()
    assert list(quarantine.iterdir())


def test_reconciliation_wrong_confirmation_is_refused(
    in_memory_db, sample_project, tmp_path
):
    upload, export, quarantine = tmp_path / "u", tmp_path / "e", tmp_path / "q"
    upload.mkdir(parents=True, exist_ok=True)
    (upload / "orphan.bin").write_bytes(b"orphan")
    in_memory_db.commit()
    service = _service(upload, export, quarantine)
    admin = _admin(in_memory_db, sample_project)
    inventory = DataIntegrityService(upload, export).inventory(
        in_memory_db, admin, sample_project.id
    )
    plan = service.plan_reconciliation(inventory)

    with pytest.raises(PermissionError):
        service.execute_reconciliation(in_memory_db, plan, "wrong", admin)


def test_reconciliation_skips_missing_file(in_memory_db, sample_project, tmp_path):
    upload, export, quarantine = tmp_path / "u", tmp_path / "e", tmp_path / "q"
    doc = _document(
        in_memory_db,
        sample_project,
        upload,
        "gone",
        b"x",
    )
    Path(doc.stored_path).unlink()
    in_memory_db.commit()
    service = _service(upload, export, quarantine)
    admin = _admin(in_memory_db, sample_project)
    inventory = DataIntegrityService(upload, export).inventory(
        in_memory_db, admin, sample_project.id
    )
    plan = service.plan_reconciliation(inventory)

    result = service.execute_reconciliation(
        in_memory_db,
        plan,
        reconciliation_confirmation(inventory.run_id),
        admin,
        sample_project.id,
    )

    assert result.quarantined == ()
    assert not quarantine.exists() or not list(quarantine.iterdir())


def test_lifecycle_requires_admin(in_memory_db, sample_project, tmp_path):
    upload, export, quarantine = tmp_path / "u", tmp_path / "e", tmp_path / "q"
    analyst = make_user_context(in_memory_db, "analyst", UserRole.ANALYST, sample_project.id)
    with pytest.raises(UnauthorizedActionError):
        _service(upload, export, quarantine).dependency_report(
            in_memory_db, analyst, "document", "x"
        )