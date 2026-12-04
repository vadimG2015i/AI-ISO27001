"""Integration tests for complete Backup Set creation and verification."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from iso_assistant.db.models import Document, Project
from iso_assistant.services import backup_set_service as module
from iso_assistant.services.backup_set_service import (
    BACKUP_SET_INVALID,
    BACKUP_SET_VERIFIED,
    MANIFEST_NAME,
    SIDECAR_NAME,
    BackupSetIntegrityError,
    BackupSetPublishError,
    BackupSetService,
    BackupSetVerificationService,
)
from tests.unit.test_backup_set_service import _engine, _roots, _seed_reference


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _create(tmp_path: Path, engine, uploads: Path, exports: Path):
    return BackupSetService().create(
        engine=engine,
        destination=tmp_path / "backup-set",
        offline_confirmed=True,
        upload_dir=uploads,
        export_dir=exports,
    )


def _manifest(backup_set: Path) -> dict:
    return json.loads((backup_set / MANIFEST_NAME).read_text(encoding="utf-8"))


def test_complete_backup_set_with_database_and_files(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    upload = uploads / "a.pdf"
    export = exports / "r.pdf"
    upload.write_bytes(b"upload")
    export.write_bytes(b"export")
    orphan = uploads / "orphan.pdf"
    orphan.write_bytes(b"orphan")
    engine = _engine(source)
    try:
        _seed_reference(engine, upload_path=upload, export_path=export)
        source_hash = _sha(source)
        result = _create(tmp_path, engine, uploads, exports)
        assert result.status == BACKUP_SET_VERIFIED
        assert result.file_count == 3
        assert _sha(source) == source_hash

        backup_set = tmp_path / "backup-set"
        verification = BackupSetVerificationService().verify(backup_set)
        assert verification.status == BACKUP_SET_VERIFIED
        manifest = _manifest(backup_set)
        assert manifest["status"] == BACKUP_SET_VERIFIED
        assert manifest["file_count"] == 3
        assert len(manifest["files"]) == 3
        assert sum(item["referenced"] for item in manifest["files"]) == 2
        assert [
            item["relative_path"]
            for item in manifest["files"]
            if not item["referenced"]
        ] == ["uploads/orphan.pdf"]
        for item in manifest["files"]:
            copied = backup_set / "files" / item["relative_path"]
            assert copied.stat().st_size == item["size_bytes"]
            assert _sha(copied) == item["sha256"]
        sidecar = (backup_set / SIDECAR_NAME).read_text(encoding="ascii").strip()
        assert (
            sidecar
            == hashlib.sha256((backup_set / MANIFEST_NAME).read_bytes()).hexdigest()
        )
    finally:
        engine.dispose()


def test_tampered_file_is_detected(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    (uploads / "a.pdf").write_bytes(b"upload")
    engine = _engine(source)
    try:
        _create(tmp_path, engine, uploads, exports)
        target = tmp_path / "backup-set" / "files" / "uploads" / "a.pdf"
        target.write_bytes(b"tampered")
        verification = BackupSetVerificationService().verify(tmp_path / "backup-set")
    finally:
        engine.dispose()

    assert verification.status == BACKUP_SET_INVALID
    assert any(check.name == "file_integrity" for check in verification.checks)


def test_tampered_manifest_is_detected(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    (uploads / "a.pdf").write_bytes(b"upload")
    engine = _engine(source)
    try:
        _create(tmp_path, engine, uploads, exports)
        manifest_path = tmp_path / "backup-set" / MANIFEST_NAME
        manifest_path.write_text("{}")
        verification = BackupSetVerificationService().verify(tmp_path / "backup-set")
    finally:
        engine.dispose()

    assert verification.status == BACKUP_SET_INVALID


def test_missing_file_is_detected(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    (uploads / "a.pdf").write_bytes(b"upload")
    engine = _engine(source)
    try:
        _create(tmp_path, engine, uploads, exports)
        (tmp_path / "backup-set" / "files" / "uploads" / "a.pdf").unlink()
        verification = BackupSetVerificationService().verify(tmp_path / "backup-set")
    finally:
        engine.dispose()

    assert verification.status == BACKUP_SET_INVALID


def test_extra_component_is_detected(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    (uploads / "a.pdf").write_bytes(b"upload")
    engine = _engine(source)
    try:
        _create(tmp_path, engine, uploads, exports)
        (tmp_path / "backup-set" / "files" / "uploads" / "extra.pdf").write_bytes(
            b"extra"
        )
        verification = BackupSetVerificationService().verify(tmp_path / "backup-set")
    finally:
        engine.dispose()

    assert verification.status == BACKUP_SET_INVALID
    assert any(check.name == "file_inventory_matches" for check in verification.checks)


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="symlinks are unavailable")
def test_symlink_target_is_never_read(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    (uploads / "a.pdf").write_bytes(b"upload")
    engine = _engine(source)
    try:
        _create(tmp_path, engine, uploads, exports)
        secret = tmp_path / "secret.txt"
        secret.write_bytes(b"secret")
        target = tmp_path / "backup-set" / "files" / "uploads" / "a.pdf"
        target.unlink()
        try:
            os.symlink(secret, target)
        except (OSError, NotImplementedError):
            pytest.skip("symlink creation is not permitted")
        verification = BackupSetVerificationService().verify(tmp_path / "backup-set")
        assert secret.read_bytes() == b"secret"
    finally:
        engine.dispose()

    assert verification.status == BACKUP_SET_INVALID
    assert any(check.name == "file_tree" for check in verification.checks)


def test_verification_is_read_only(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    (uploads / "a.pdf").write_bytes(b"upload")
    engine = _engine(source)
    try:
        _create(tmp_path, engine, uploads, exports)
        backup_set = tmp_path / "backup-set"
        before = {
            path.relative_to(backup_set).as_posix(): _sha(path)
            for path in backup_set.rglob("*")
            if path.is_file()
        }
        assert (
            BackupSetVerificationService().verify(backup_set).status
            == BACKUP_SET_VERIFIED
        )
        after = {
            path.relative_to(backup_set).as_posix(): _sha(path)
            for path in backup_set.rglob("*")
            if path.is_file()
        }
    finally:
        engine.dispose()

    assert before == after


def test_existing_destination_remains_unchanged(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    (uploads / "a.pdf").write_bytes(b"upload")
    engine = _engine(source)
    try:
        _create(tmp_path, engine, uploads, exports)
        before = _sha(tmp_path / "backup-set" / MANIFEST_NAME)
        with pytest.raises(BackupSetPublishError):
            _create(tmp_path, engine, uploads, exports)
        assert _sha(tmp_path / "backup-set" / MANIFEST_NAME) == before
        assert BackupSetVerificationService().verify(
            tmp_path / "backup-set"
        ).status == (BACKUP_SET_VERIFIED)
    finally:
        engine.dispose()


def test_failed_operation_cleans_only_own_temporary_artifacts(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    (uploads / "a.pdf").write_bytes(b"upload")
    engine = _engine(source)
    before = {path.name for path in tmp_path.iterdir()}

    def fail_copy(_source, _destination):
        raise BackupSetIntegrityError("copy failed")

    monkeypatch.setattr(module, "_copy_file_fsync", fail_copy)
    try:
        with pytest.raises(BackupSetIntegrityError):
            _create(tmp_path, engine, uploads, exports)
        after = {path.name for path in tmp_path.iterdir()}
    finally:
        engine.dispose()

    assert after == before
    assert not (tmp_path / "backup-set").exists()


def _snapshot_wrapper(monkeypatch, mutate):
    original = module.DatabaseSnapshotService.create

    def create_and_mutate(self, **kwargs):
        mutate()
        return original(self, **kwargs)

    monkeypatch.setattr(module.DatabaseSnapshotService, "create", create_and_mutate)


def test_snapshot_added_reference_is_rejected(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    upload = uploads / "a.pdf"
    export = exports / "r.pdf"
    orphan = uploads / "orphan.pdf"
    upload.write_bytes(b"upload")
    export.write_bytes(b"export")
    orphan.write_bytes(b"orphan")
    engine = _engine(source)
    try:
        _seed_reference(engine, upload_path=upload, export_path=export)

        def add_reference():
            with Session(engine) as db:
                project_id = db.query(Project.id).first()[0]
                db.add(
                    Document(
                        project_id=project_id,
                        filename="added.pdf",
                        stored_path=str(orphan),
                        file_type="PDF",
                        file_extension=".pdf",
                        file_hash="d" * 64,
                        file_size_bytes=orphan.stat().st_size,
                    )
                )
                db.commit()

        _snapshot_wrapper(monkeypatch, add_reference)
        with pytest.raises(BackupSetIntegrityError):
            _create(tmp_path, engine, uploads, exports)
        assert not (tmp_path / "backup-set").exists()
        assert not list(tmp_path.glob(".backup-set.*.part"))
    finally:
        engine.dispose()


def test_snapshot_removed_reference_is_rejected(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    upload = uploads / "a.pdf"
    export = exports / "r.pdf"
    upload.write_bytes(b"upload")
    export.write_bytes(b"export")
    engine = _engine(source)
    try:
        _seed_reference(engine, upload_path=upload, export_path=export)

        def remove_reference():
            with Session(engine) as db:
                db.query(Document).delete()
                db.commit()

        _snapshot_wrapper(monkeypatch, remove_reference)
        with pytest.raises(BackupSetIntegrityError):
            _create(tmp_path, engine, uploads, exports)
        assert not (tmp_path / "backup-set").exists()
    finally:
        engine.dispose()


def test_snapshot_changed_reference_is_rejected(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    upload = uploads / "a.pdf"
    other = uploads / "other.pdf"
    export = exports / "r.pdf"
    upload.write_bytes(b"upload")
    other.write_bytes(b"other")
    export.write_bytes(b"export")
    engine = _engine(source)
    try:
        _seed_reference(engine, upload_path=upload, export_path=export)

        def change_reference():
            with Session(engine) as db:
                document = db.query(Document).first()
                document.stored_path = str(other)
                db.commit()

        _snapshot_wrapper(monkeypatch, change_reference)
        with pytest.raises(BackupSetIntegrityError):
            _create(tmp_path, engine, uploads, exports)
        assert not (tmp_path / "backup-set").exists()
    finally:
        engine.dispose()
