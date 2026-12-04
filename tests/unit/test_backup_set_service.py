"""Focused tests for Backup Set inventory and publication safety."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from iso_assistant.db import models  # noqa: F401
from iso_assistant.db.connection import Base
from iso_assistant.db.models import (
    AssessmentReport,
    AssessmentReportExport,
    Document,
    Project,
)
from iso_assistant.services import backup_set_service as module
from iso_assistant.services.backup_set_service import (
    BACKUP_SET_VERIFIED,
    BackupSetIncompleteError,
    BackupSetIntegrityError,
    BackupSetInventoryService,
    BackupSetPathError,
    BackupSetPublishError,
    BackupSetService,
    BackupSetVerificationService,
    _safe_relative_path,
    _sha256_file,
)


def _engine(path: Path):
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    return engine


def _seed_reference(
    engine,
    *,
    upload_path: Path | None,
    export_path: Path | None,
) -> None:
    with Session(engine) as db:
        project = Project(name="Project", organization_name="Org")
        db.add(project)
        db.flush()
        if upload_path is not None:
            digest = hashlib.sha256(upload_path.read_bytes()).hexdigest()
            size = upload_path.stat().st_size
        else:
            digest = "a" * 64
            size = 1
        db.add(
            Document(
                project_id=project.id,
                filename="source.pdf",
                stored_path=str(upload_path) if upload_path is not None else None,
                file_type="PDF",
                file_extension=".pdf",
                file_hash=digest,
                file_size_bytes=size,
            )
        )
        report = AssessmentReport(
            project_id=project.id,
            title="Report",
            report_type="ISO27001",
            author_user_id="author",
            standard_edition="2022",
            profile_id="profile",
            profile_version="1",
            snapshot_json="{}",
            snapshot_version="1",
            content_fingerprint="b" * 64,
        )
        db.add(report)
        db.flush()
        if export_path is not None:
            export_digest = hashlib.sha256(export_path.read_bytes()).hexdigest()
            export_size = export_path.stat().st_size
            export_storage = str(export_path)
        else:
            export_digest = "c" * 64
            export_size = 1
            export_storage = ""
        db.add(
            AssessmentReportExport(
                project_id=project.id,
                report_id=report.id,
                report_version=1,
                format="pdf",
                filename="report.pdf",
                storage_path=export_storage,
                size_bytes=export_size,
                mime_type="application/pdf",
                sha256=export_digest,
                snapshot_fingerprint="b" * 64,
                created_by="author",
            )
        )
        db.commit()


def _roots(tmp_path: Path) -> tuple[Path, Path]:
    uploads = tmp_path / "uploads"
    exports = tmp_path / "exports"
    uploads.mkdir()
    exports.mkdir()
    return uploads, exports


def _create(tmp_path: Path, engine, uploads: Path, exports: Path):
    return BackupSetService().create(
        engine=engine,
        destination=tmp_path / "backup-set",
        offline_confirmed=True,
        upload_dir=uploads,
        export_dir=exports,
    )


def _create_to(
    tmp_path: Path,
    engine,
    uploads: Path,
    exports: Path,
    destination: Path,
):
    return BackupSetService().create(
        engine=engine,
        destination=destination,
        offline_confirmed=True,
        upload_dir=uploads,
        export_dir=exports,
    )


def test_inventory_includes_uploads_exports_and_marks_orphans(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    (uploads / "a.pdf").write_bytes(b"upload")
    (exports / "r.pdf").write_bytes(b"export")
    engine = _engine(source)
    try:
        inventory = BackupSetInventoryService(uploads, exports).build(engine)
    finally:
        engine.dispose()

    assert [item.relative_path for item in inventory.files] == [
        "exports/r.pdf",
        "uploads/a.pdf",
    ]
    assert all(item.category in {"uploads", "exports"} for item in inventory.files)
    assert all(item.referenced is False for item in inventory.files)
    assert inventory.missing_referenced == ()
    assert inventory.total_size_bytes == len(b"upload") + len(b"export")


def test_inventory_marks_database_referenced_files(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    upload = uploads / "a.pdf"
    export = exports / "r.pdf"
    upload.write_bytes(b"upload")
    export.write_bytes(b"export")
    engine = _engine(source)
    try:
        _seed_reference(engine, upload_path=upload, export_path=export)
        inventory = BackupSetInventoryService(uploads, exports).build(engine)
    finally:
        engine.dispose()

    assert all(item.referenced for item in inventory.files)
    assert inventory.missing_referenced == ()


def test_missing_referenced_file_is_incomplete(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    export = exports / "r.pdf"
    export.write_bytes(b"export")
    engine = _engine(source)
    try:
        _seed_reference(engine, upload_path=None, export_path=export)
        inventory = BackupSetInventoryService(uploads, exports).build(engine)
        assert len(inventory.missing_referenced) == 1
        with pytest.raises(BackupSetIncompleteError):
            _create(tmp_path, engine, uploads, exports)
        assert not (tmp_path / "backup-set").exists()
    finally:
        engine.dispose()


def test_empty_directories_are_supported(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    engine = _engine(source)
    try:
        result = _create(tmp_path, engine, uploads, exports)
    finally:
        engine.dispose()

    assert result.status == BACKUP_SET_VERIFIED
    assert result.file_count == 0
    assert BackupSetVerificationService().verify(tmp_path / "backup-set").status == (
        BACKUP_SET_VERIFIED
    )


def test_temporary_files_are_excluded(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    (uploads / "keep.pdf").write_bytes(b"keep")
    (uploads / "drop.part").write_bytes(b"part")
    (exports / "drop.tmp").write_bytes(b"tmp")
    engine = _engine(source)
    try:
        inventory = BackupSetInventoryService(uploads, exports).build(engine)
    finally:
        engine.dispose()

    assert [item.relative_path for item in inventory.files] == ["uploads/keep.pdf"]


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="symlinks are unavailable")
def test_symlink_source_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    target = uploads / "target.pdf"
    target.write_bytes(b"target")
    try:
        os.symlink(target, uploads / "link.pdf")
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation is not permitted")
    engine = _engine(source)
    try:
        with pytest.raises(BackupSetPathError):
            BackupSetInventoryService(uploads, exports).build(engine)
    finally:
        engine.dispose()


def test_safe_relative_path_rejects_traversal_absolute_and_unc():
    assert _safe_relative_path("uploads/a.pdf")
    assert not _safe_relative_path("../uploads/a.pdf")
    assert not _safe_relative_path("/uploads/a.pdf")
    assert not _safe_relative_path("C:/uploads/a.pdf")
    assert not _safe_relative_path("\\\\server\\share\\a.pdf")


def test_duplicate_relative_path_is_rejected(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    upload = uploads / "a.pdf"
    upload.write_bytes(b"a")
    monkeypatch.setattr(
        module,
        "_walk_source_files",
        lambda root: [("a.pdf", upload), ("a.pdf", upload)],
    )
    engine = _engine(source)
    try:
        with pytest.raises(BackupSetPathError):
            BackupSetInventoryService(uploads, exports).build(engine)
    finally:
        engine.dispose()


def test_unsafe_root_configuration_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    engine = _engine(source)
    try:
        with pytest.raises(BackupSetPathError):
            BackupSetInventoryService(uploads / "missing", exports)
    finally:
        engine.dispose()


def test_existing_destination_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    (tmp_path / "backup-set").mkdir()
    engine = _engine(source)
    try:
        with pytest.raises(BackupSetPublishError):
            _create(tmp_path, engine, uploads, exports)
    finally:
        engine.dispose()


def test_changed_source_during_copy_is_detected(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    upload = uploads / "a.pdf"
    upload.write_bytes(b"original")
    engine = _engine(source)
    original_copy = module._copy_file_fsync

    def mutate_source(src: Path, dst: Path) -> None:
        original_copy(src, dst)
        src.write_bytes(b"changed")

    monkeypatch.setattr(module, "_copy_file_fsync", mutate_source)
    try:
        with pytest.raises(BackupSetIntegrityError):
            _create(tmp_path, engine, uploads, exports)
        assert not (tmp_path / "backup-set").exists()
        assert not list(tmp_path.glob(".backup-set.*.part"))
    finally:
        engine.dispose()


def test_inventory_failure_is_safe(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    engine = _engine(source)

    def fail_build(_self, _engine):
        raise BackupSetPathError("inventory failed")

    monkeypatch.setattr(BackupSetInventoryService, "build", fail_build, raising=False)
    try:
        with pytest.raises(BackupSetPathError):
            _create(tmp_path, engine, uploads, exports)
        assert not (tmp_path / "backup-set").exists()
    finally:
        engine.dispose()


def test_snapshot_failure_is_safe(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    engine = _engine(source)

    class FailingSnapshot:
        def create(self, **_kwargs):
            raise BackupSetIntegrityError("snapshot failed")

    def init_service(self):
        self.inventory_service = None
        self.snapshot_service = FailingSnapshot()

    monkeypatch.setattr(BackupSetService, "__init__", init_service)
    try:
        with pytest.raises(BackupSetIntegrityError):
            _create(tmp_path, engine, uploads, exports)
        assert not (tmp_path / "backup-set").exists()
        assert not list(tmp_path.glob(".backup-set.*.part"))
    finally:
        engine.dispose()


def test_publication_failure_is_safe(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    engine = _engine(source)

    def fail_rename(_source, _destination):
        raise BackupSetPublishError("publish failed")

    monkeypatch.setattr(module, "_rename_no_overwrite", fail_rename)
    try:
        with pytest.raises(BackupSetPublishError):
            _create(tmp_path, engine, uploads, exports)
        assert not (tmp_path / "backup-set").exists()
        assert not list(tmp_path.glob(".backup-set.*.part"))
    finally:
        engine.dispose()


def test_post_publication_failure_removes_only_new_set(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    engine = _engine(source)
    original_verify = BackupSetVerificationService.verify
    calls = {"count": 0}

    def fail_post(self, path):
        calls["count"] += 1
        if calls["count"] > 1:
            return module.BackupSetVerificationResult(
                backup_set_id=None,
                status=module.BACKUP_SET_INVALID,
                checks=[],
                warnings=[],
            )
        return original_verify(self, path)

    monkeypatch.setattr(BackupSetVerificationService, "verify", fail_post)
    try:
        with pytest.raises(BackupSetIntegrityError):
            _create(tmp_path, engine, uploads, exports)
        assert not (tmp_path / "backup-set").exists()
        assert not list(tmp_path.glob(".backup-set.*.part"))
    finally:
        engine.dispose()


def test_verification_failure_is_safe(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    engine = _engine(source)

    def fail_verify(self, path):
        return module.BackupSetVerificationResult(
            backup_set_id=None,
            status=module.BACKUP_SET_INVALID,
            checks=[],
            warnings=[],
        )

    monkeypatch.setattr(BackupSetVerificationService, "verify", fail_verify)
    try:
        with pytest.raises(BackupSetIntegrityError):
            _create(tmp_path, engine, uploads, exports)
        assert not (tmp_path / "backup-set").exists()
    finally:
        engine.dispose()


def test_manifest_write_failure_is_safe(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    (uploads / "a.pdf").write_bytes(b"upload")
    engine = _engine(source)
    original_write = module._write_bytes_fsync

    def fail_manifest(path: Path, data: bytes) -> None:
        if path.name == module.MANIFEST_NAME:
            raise BackupSetPublishError("manifest write failed")
        original_write(path, data)

    monkeypatch.setattr(module, "_write_bytes_fsync", fail_manifest)
    try:
        with pytest.raises(BackupSetPublishError):
            _create(tmp_path, engine, uploads, exports)
        assert not (tmp_path / "backup-set").exists()
        assert not list(tmp_path.glob(".backup-set.*.part"))
    finally:
        engine.dispose()


def test_sidecar_write_failure_is_safe(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    (uploads / "a.pdf").write_bytes(b"upload")
    engine = _engine(source)
    original_write = module._write_bytes_fsync

    def fail_sidecar(path: Path, data: bytes) -> None:
        if path.name == module.SIDECAR_NAME:
            raise BackupSetPublishError("sidecar write failed")
        original_write(path, data)

    monkeypatch.setattr(module, "_write_bytes_fsync", fail_sidecar)
    try:
        with pytest.raises(BackupSetPublishError):
            _create(tmp_path, engine, uploads, exports)
        assert not (tmp_path / "backup-set").exists()
        assert not list(tmp_path.glob(".backup-set.*.part"))
    finally:
        engine.dispose()


def test_fsync_failure_is_safe(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    (uploads / "a.pdf").write_bytes(b"upload")
    engine = _engine(source)

    def fail_fsync(_path: Path) -> None:
        raise BackupSetPublishError("fsync failed")

    monkeypatch.setattr(module, "_fsync_directory", fail_fsync)
    try:
        with pytest.raises(BackupSetPublishError):
            _create(tmp_path, engine, uploads, exports)
        assert not (tmp_path / "backup-set").exists()
        assert not list(tmp_path.glob(".backup-set.*.part"))
    finally:
        engine.dispose()


def test_cleanup_failure_does_not_publish(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    engine = _engine(source)
    monkeypatch.setattr(module, "_cleanup_directory", lambda _path: None)
    monkeypatch.setattr(
        BackupSetVerificationService,
        "verify",
        lambda self, path: module.BackupSetVerificationResult(
            backup_set_id=None,
            status=module.BACKUP_SET_INVALID,
            checks=[],
            warnings=[],
        ),
    )
    try:
        with pytest.raises(BackupSetIntegrityError):
            _create(tmp_path, engine, uploads, exports)
        assert not (tmp_path / "backup-set").exists()
    finally:
        engine.dispose()


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="symlinks are unavailable")
def test_upload_root_symlink_is_rejected(tmp_path):
    _uploads, exports = _roots(tmp_path)
    real = tmp_path / "real-uploads"
    real.mkdir()
    link = tmp_path / "linked-uploads"
    try:
        os.symlink(real, link, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation is not permitted")
    with pytest.raises(BackupSetPathError):
        BackupSetInventoryService(link, exports)


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="symlinks are unavailable")
def test_export_root_symlink_is_rejected(tmp_path):
    uploads, _exports = _roots(tmp_path)
    real = tmp_path / "real-exports"
    real.mkdir()
    link = tmp_path / "linked-exports"
    try:
        os.symlink(real, link, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation is not permitted")
    with pytest.raises(BackupSetPathError):
        BackupSetInventoryService(uploads, link)


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="symlinks are unavailable")
def test_source_root_parent_symlink_is_rejected(tmp_path):
    _uploads, exports = _roots(tmp_path)
    real_parent = tmp_path / "real-parent"
    real_parent.mkdir()
    (real_parent / "uploads").mkdir()
    link_parent = tmp_path / "linked-parent"
    try:
        os.symlink(real_parent, link_parent, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation is not permitted")
    with pytest.raises(BackupSetPathError):
        BackupSetInventoryService(link_parent / "uploads", exports)


def test_destination_equal_to_upload_root_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    engine = _engine(source)
    try:
        with pytest.raises(BackupSetPathError):
            _create_to(tmp_path, engine, uploads, exports, uploads)
        assert not list(tmp_path.glob(".uploads.*.part"))
    finally:
        engine.dispose()


def test_destination_inside_upload_root_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    engine = _engine(source)
    try:
        with pytest.raises(BackupSetPathError):
            _create_to(tmp_path, engine, uploads, exports, uploads / "backup-set")
        assert not (uploads / "backup-set").exists()
    finally:
        engine.dispose()


def test_destination_equal_to_export_root_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    engine = _engine(source)
    try:
        with pytest.raises(BackupSetPathError):
            _create_to(tmp_path, engine, uploads, exports, exports)
    finally:
        engine.dispose()


def test_destination_inside_export_root_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    engine = _engine(source)
    try:
        with pytest.raises(BackupSetPathError):
            _create_to(tmp_path, engine, uploads, exports, exports / "backup-set")
        assert not (exports / "backup-set").exists()
    finally:
        engine.dispose()


def test_destination_sibling_is_allowed(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    engine = _engine(source)
    try:
        result = _create(tmp_path, engine, uploads, exports)
        assert result.status == BACKUP_SET_VERIFIED
    finally:
        engine.dispose()


def test_directory_is_not_treated_as_regular_file(tmp_path):
    with pytest.raises(BackupSetIntegrityError):
        _sha256_file(tmp_path)


@pytest.mark.skipif(not hasattr(os, "O_NOFOLLOW"), reason="O_NOFOLLOW is unavailable")
def test_hash_rejects_final_symlink_without_lstat(tmp_path):
    target = tmp_path / "target.bin"
    target.write_bytes(b"target")
    link = tmp_path / "link.bin"
    os.symlink(target, link)
    with pytest.raises(BackupSetIntegrityError):
        _sha256_file(link)
