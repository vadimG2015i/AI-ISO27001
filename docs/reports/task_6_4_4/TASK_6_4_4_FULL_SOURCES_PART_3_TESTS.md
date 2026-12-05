# Source appendix: TASK_6_4_4_FULL_SOURCES_PART_3_TESTS.md


## `tests/unit/test_data_integrity_service.py`

````python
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
````


## `tests/unit/test_data_lifecycle_service.py`

````python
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
````


## `tests/unit/test_data_integrity_app_service.py`

````python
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
````


## `tests/integration/test_data_integrity_ui.py`

````python
"""UI tests for the Data Integrity dashboard (Milestone 6.4.4)."""

from __future__ import annotations

from types import SimpleNamespace

from iso_assistant.constants import UserRole
from iso_assistant.domain_config import UserContext
from ui import data_integrity


class _Ctx:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeSt:
    def __init__(self, buttons: dict[str, bool] | None = None):
        self.errors = []
        self.warnings = []
        self.infos = []
        self.session_state = {}
        self._buttons = buttons or {}

    def title(self, *a, **k):
        pass

    def caption(self, *a, **k):
        pass

    def subheader(self, *a, **k):
        pass

    def write(self, *a, **k):
        pass

    def markdown(self, *a, **k):
        pass

    def info(self, message):
        self.infos.append(message)

    def warning(self, message):
        self.warnings.append(message)

    def error(self, message):
        self.errors.append(message)

    def success(self, message):
        self.infos.append(message)

    def divider(self, *a, **k):
        pass

    def columns(self, spec):
        count = spec if isinstance(spec, int) else len(spec)
        return [_Ctx() for _ in range(count)]

    def tabs(self, labels):
        return [_Ctx() for _ in labels]

    def form(self, *a, **k):
        return _Ctx()

    def text_input(self, label, value="", **k):
        return value

    def checkbox(self, label, **k):
        return False

    def selectbox(self, label, options, **k):
        return options[0] if options else None

    def button(self, label, *a, **k):
        return self._buttons.get(label, False)

    def form_submit_button(self, *a, **k):
        return False


class _FakeDb:
    def close(self):
        pass


def _trusted(role: UserRole):
    context = UserContext(user_id="u", role=role, session_id="s")
    return SimpleNamespace(context=context)


def _patch_db(monkeypatch):
    monkeypatch.setattr(data_integrity, "_open_db", lambda: _FakeDb())
    monkeypatch.setattr(data_integrity.app, "get_lifecycle_map", lambda *a, **k: ())


def test_non_admin_is_denied(monkeypatch):
    fake = FakeSt()
    monkeypatch.setattr(data_integrity, "st", fake)
    data_integrity.render_data_integrity(_trusted(UserRole.ANALYST), None)
    assert fake.errors


def test_admin_sees_dashboard_without_errors(monkeypatch):
    fake = FakeSt()
    monkeypatch.setattr(data_integrity, "st", fake)
    _patch_db(monkeypatch)
    data_integrity.render_data_integrity(_trusted(UserRole.ADMINISTRATOR), None)
    assert fake.errors == []


def test_admin_inventory_renders_issues(monkeypatch):
    fake = FakeSt(buttons={"Run integrity inventory": True})
    monkeypatch.setattr(data_integrity, "st", fake)
    _patch_db(monkeypatch)

    from iso_assistant.services.data_integrity_service import (
        IntegrityInventory,
        IntegrityIssue,
        IntegrityIssueCode,
    )

    inventory = IntegrityInventory(
        run_id="run-1",
        checked_at="2026-01-01T00:00:00+00:00",
        project_id="p",
        issues=(
            IntegrityIssue(
                code=IntegrityIssueCode.MISSING_FILE,
                category="document",
                entity_type="Document",
                entity_id="d1",
                project_id="p",
                path="document/x.bin",
                detail="missing",
            ),
        ),
        files_scanned=1,
        references_checked=1,
        counts={"MISSING_FILE": 1},
    )
    monkeypatch.setattr(data_integrity.app, "inventory", lambda *a, **k: inventory)

    data_integrity.render_data_integrity(_trusted(UserRole.ADMINISTRATOR), None)
    assert fake.errors == []
    assert any("Inventory run-1" in m for m in fake.infos)
````


## `tests/integration/test_data_integrity_workspace.py`

````python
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
````
