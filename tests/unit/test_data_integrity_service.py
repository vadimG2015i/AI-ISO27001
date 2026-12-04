"""Unit tests for the read-only Data Integrity inventory (Milestone 6.4.4)."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from iso_assistant.constants import UserRole
from iso_assistant.db.models import (
    AssessmentReport,
    AssessmentReportExport,
    Document,
    Project,
)
from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.services.data_integrity_service import (
    CATEGORY_DOCUMENT,
    CATEGORY_EXPORT,
    DataIntegrityService,
    IntegrityIssueCode,
)
from tests.conftest import make_user_context


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write(path: Path, data: bytes) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return _sha(data)


def _document(
    db,
    project: Project,
    upload_dir: Path,
    *,
    name: str,
    data: bytes,
    stored_name: str | None = None,
    file_hash: str | None = None,
    size: int | None = None,
    stored_path: str | None = None,
) -> Document:
    if stored_path is None:
        target = upload_dir / (stored_name or f"{name}.bin")
        _write(target, data)
        stored_path = str(target)
    doc = Document(
        project_id=project.id,
        filename=f"{name}.pdf",
        stored_path=stored_path,
        file_type="PDF",
        file_extension=".pdf",
        file_hash=file_hash or _sha(data),
        file_size_bytes=len(data) if size is None else size,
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


def _export(
    db,
    project: Project,
    report: AssessmentReport,
    export_dir: Path,
    *,
    name: str,
    data: bytes,
    stored_path: str | None = None,
    sha: str | None = None,
    size: int | None = None,
) -> AssessmentReportExport:
    if stored_path is None:
        target = export_dir / f"{name}.pdf"
        _write(target, data)
        stored_path = str(target)
    row = AssessmentReportExport(
        project_id=project.id,
        report_id=report.id,
        report_version=1,
        format="PDF",
        filename=f"{name}.pdf",
        storage_path=stored_path,
        size_bytes=len(data) if size is None else size,
        mime_type="application/pdf",
        sha256=sha or _sha(data),
        snapshot_fingerprint="f",
        created_by="author",
    )
    db.add(row)
    db.flush()
    return row


def _admin(db, project: Project):
    return make_user_context(db, "admin", UserRole.ADMINISTRATOR, project.id)


def test_clean_inventory_has_no_issues(in_memory_db, sample_project, tmp_path):
    upload = tmp_path / "uploads"
    export = tmp_path / "exports"
    _document(in_memory_db, sample_project, upload, name="a", data=b"alpha")
    report = _report(in_memory_db, sample_project)
    _export(in_memory_db, sample_project, report, export, name="r", data=b"report")
    in_memory_db.commit()

    result = DataIntegrityService(upload, export).inventory(
        in_memory_db, _admin(in_memory_db, sample_project), sample_project.id
    )

    assert result.issues == ()
    assert result.counts == {}
    assert result.references_checked == 2
    assert result.files_scanned == 2
    assert result.project_id == sample_project.id


def test_missing_file_detected(in_memory_db, sample_project, tmp_path):
    upload = tmp_path / "uploads"
    export = tmp_path / "exports"
    _document(
        in_memory_db,
        sample_project,
        upload,
        name="missing",
        data=b"x",
        stored_path=str(upload / "does-not-exist.bin"),
    )
    in_memory_db.commit()

    result = DataIntegrityService(upload, export).inventory(
        in_memory_db, _admin(in_memory_db, sample_project), sample_project.id
    )

    assert result.counts.get(IntegrityIssueCode.MISSING_FILE.value) == 1
    issue = result.issues[0]
    assert issue.category == CATEGORY_DOCUMENT
    assert issue.entity_type == "Document"


def test_hash_and_size_mismatch_detected(in_memory_db, sample_project, tmp_path):
    upload = tmp_path / "uploads"
    export = tmp_path / "exports"
    _document(
        in_memory_db,
        sample_project,
        upload,
        name="hash",
        data=b"content",
        file_hash="0" * 64,
    )
    _document(
        in_memory_db,
        sample_project,
        upload,
        name="size",
        data=b"content",
        size=999,
    )
    in_memory_db.commit()

    result = DataIntegrityService(upload, export).inventory(
        in_memory_db, _admin(in_memory_db, sample_project), sample_project.id
    )

    assert result.counts.get(IntegrityIssueCode.HASH_MISMATCH.value) == 1
    assert result.counts.get(IntegrityIssueCode.SIZE_MISMATCH.value) == 1


def test_invalid_path_outside_root_detected(in_memory_db, sample_project, tmp_path):
    upload = tmp_path / "uploads"
    export = tmp_path / "exports"
    outside = tmp_path / "outside.bin"
    outside.write_bytes(b"secret")
    _document(
        in_memory_db,
        sample_project,
        upload,
        name="escape",
        data=b"x",
        stored_path=str(outside),
    )
    in_memory_db.commit()

    result = DataIntegrityService(upload, export).inventory(
        in_memory_db, _admin(in_memory_db, sample_project), sample_project.id
    )

    assert result.counts.get(IntegrityIssueCode.INVALID_PATH.value) == 1
    assert result.issues[0].path is None


def test_orphan_file_detected(in_memory_db, sample_project, tmp_path):
    upload = tmp_path / "uploads"
    export = tmp_path / "exports"
    _document(in_memory_db, sample_project, upload, name="a", data=b"alpha")
    _write(upload / "orphan.bin", b"orphan")
    in_memory_db.commit()

    result = DataIntegrityService(upload, export).inventory(
        in_memory_db, _admin(in_memory_db, sample_project), sample_project.id
    )

    orphans = [i for i in result.issues if i.code == IntegrityIssueCode.ORPHAN_FILE]
    assert len(orphans) == 1
    assert orphans[0].path == "document/orphan.bin"


def test_broken_document_reference_detected(in_memory_db, sample_project, tmp_path):
    upload = tmp_path / "uploads"
    export = tmp_path / "exports"
    report = _report(in_memory_db, sample_project)
    report.document_ids_json = '["missing-doc"]'
    in_memory_db.commit()

    result = DataIntegrityService(upload, export).inventory(
        in_memory_db, _admin(in_memory_db, sample_project), sample_project.id
    )

    broken = [
        i
        for i in result.issues
        if i.code == IntegrityIssueCode.BROKEN_REFERENCE
        and i.entity_type == "AssessmentReport"
    ]
    assert len(broken) == 1


def test_duplicate_reference_detected(in_memory_db, sample_project, tmp_path):
    upload = tmp_path / "uploads"
    export = tmp_path / "exports"
    shared = upload / "shared.bin"
    _write(shared, b"same")
    _document(
        in_memory_db,
        sample_project,
        upload,
        name="one",
        data=b"same",
        stored_path=str(shared),
        file_hash="1" * 64,
    )
    _document(
        in_memory_db,
        sample_project,
        upload,
        name="two",
        data=b"same",
        stored_path=str(shared),
        file_hash="2" * 64,
    )
    in_memory_db.commit()

    result = DataIntegrityService(upload, export).inventory(
        in_memory_db, _admin(in_memory_db, sample_project), sample_project.id
    )

    assert result.counts.get(IntegrityIssueCode.DUPLICATE_REFERENCE.value) == 1


def test_export_missing_file_and_broken_report(in_memory_db, sample_project, tmp_path):
    upload = tmp_path / "uploads"
    export = tmp_path / "exports"
    report = _report(in_memory_db, sample_project)
    _export(
        in_memory_db,
        sample_project,
        report,
        export,
        name="gone",
        data=b"x",
        stored_path=str(export / "gone.pdf"),
    )
    in_memory_db.commit()

    result = DataIntegrityService(upload, export).inventory(
        in_memory_db, _admin(in_memory_db, sample_project), sample_project.id
    )

    assert result.counts.get(IntegrityIssueCode.MISSING_FILE.value) == 1
    assert any(i.category == CATEGORY_EXPORT for i in result.issues)


def test_non_admin_is_denied(in_memory_db, sample_project, tmp_path):
    upload = tmp_path / "uploads"
    export = tmp_path / "exports"
    analyst = make_user_context(in_memory_db, "analyst", UserRole.ANALYST, sample_project.id)
    with pytest.raises(UnauthorizedActionError):
        DataIntegrityService(upload, export).inventory(
            in_memory_db, analyst, sample_project.id
        )


def test_wrong_project_is_denied(in_memory_db, sample_project, tmp_path):
    upload = tmp_path / "uploads"
    export = tmp_path / "exports"
    other = Project(name="Other", organization_name="Org")
    in_memory_db.add(other)
    in_memory_db.flush()
    admin = make_user_context(in_memory_db, "admin", UserRole.ADMINISTRATOR, sample_project.id)
    with pytest.raises(UnauthorizedActionError):
        DataIntegrityService(upload, export).inventory(in_memory_db, admin, other.id)