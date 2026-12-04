"""Integration tests for Stage 4.1 restore staging."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from iso_assistant.db import models  # noqa: F401
from iso_assistant.services import restore_staging_service as module
from iso_assistant.services.backup_set_service import BackupSetService
from iso_assistant.services.restore_staging_service import (
    RESTORE_STAGED_VERIFIED,
    RESTORE_STAGING_FAILED,
    RestoreRequest,
    RestoreStagingService,
)
from tests.unit.test_backup_set_service import _engine, _roots, _seed_reference


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tree_hashes(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): _sha(path)
        for path in root.rglob("*")
        if path.is_file()
    }


def _request(
    tmp_path: Path,
    backup: Path,
    *,
    database_target: Path,
    upload_target: Path,
    export_target: Path,
) -> RestoreRequest:
    staging = tmp_path / "staging"
    staging.mkdir(exist_ok=True)
    return RestoreRequest(
        source_backup_set=backup,
        database_target=database_target,
        upload_target=upload_target,
        export_target=export_target,
        staging_parent=staging,
        operator_confirmed=True,
    )


def _prepare(tmp_path: Path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    upload = uploads / "nested" / "a.pdf"
    export = exports / "reports" / "r.pdf"
    upload.parent.mkdir()
    export.parent.mkdir()
    upload.write_bytes(b"upload")
    export.write_bytes(b"export")
    orphan = uploads / "orphan.pdf"
    orphan.write_bytes(b"orphan")
    engine = _engine(source)
    _seed_reference(engine, upload_path=upload, export_path=export)
    backup = tmp_path / "backup-set"
    BackupSetService().create(
        engine=engine,
        destination=backup,
        offline_confirmed=True,
        upload_dir=uploads,
        export_dir=exports,
    )
    live_db = tmp_path / "live.db"
    live_uploads = tmp_path / "live-uploads"
    live_exports = tmp_path / "live-exports"
    live_db.write_bytes(b"live-db")
    live_uploads.mkdir()
    live_exports.mkdir()
    (live_uploads / "live.pdf").write_bytes(b"live")
    return engine, backup, live_db, live_uploads, live_exports


def test_complete_staging_preserves_nested_paths_and_does_not_touch_live(tmp_path):
    engine, backup, live_db, live_uploads, live_exports = _prepare(tmp_path)
    backup_before = _tree_hashes(backup)
    live_before = (live_db.read_bytes(), _tree_hashes(live_uploads))
    try:
        result = RestoreStagingService().stage(
            _request(
                tmp_path,
                backup,
                database_target=live_db,
                upload_target=live_uploads,
                export_target=live_exports,
            )
        )
    finally:
        engine.dispose()

    assert result.status == RESTORE_STAGED_VERIFIED
    assert result.file_count == 3
    assert result.database_status == "valid"
    assert result.file_status == "valid"
    assert result.reference_status == "valid"
    staging = Path(result.staging_path)
    assert (staging / "files" / "uploads" / "nested" / "a.pdf").is_file()
    assert (staging / "files" / "exports" / "reports" / "r.pdf").is_file()
    assert (staging / "files" / "uploads" / "orphan.pdf").is_file()
    assert _tree_hashes(backup) == backup_before
    assert (live_db.read_bytes(), _tree_hashes(live_uploads)) == live_before
    assert not any(live_exports.iterdir())


def test_tampered_backup_is_rejected_before_staging(tmp_path):
    engine, backup, live_db, live_uploads, live_exports = _prepare(tmp_path)
    try:
        (backup / "files" / "uploads" / "nested" / "a.pdf").write_bytes(b"tampered")
        staging = tmp_path / "staging"
        staging.mkdir()
        result = RestoreStagingService().stage(
            _request(
                tmp_path,
                backup,
                database_target=live_db,
                upload_target=live_uploads,
                export_target=live_exports,
            )
        )
    finally:
        engine.dispose()

    assert result.status == "restore_rejected"
    assert not list(staging.glob("restore-staging-*"))


def test_database_copy_failure_cleans_only_staging(tmp_path, monkeypatch):
    engine, backup, live_db, live_uploads, live_exports = _prepare(tmp_path)
    staging = tmp_path / "staging"
    staging.mkdir()
    original_copy = module._copy_file_fsync

    def fail_db_copy(source: Path, destination: Path) -> None:
        if source.name == "database.sqlite3":
            raise module.RestoreStagingFailedError("db copy failed")
        original_copy(source, destination)

    monkeypatch.setattr(module, "_copy_file_fsync", fail_db_copy)
    try:
        result = RestoreStagingService().stage(
            _request(
                tmp_path,
                backup,
                database_target=live_db,
                upload_target=live_uploads,
                export_target=live_exports,
            )
        )
    finally:
        engine.dispose()

    assert result.status == RESTORE_STAGING_FAILED
    assert result.staging_path is None
    assert not list(staging.glob("restore-staging-*"))


def test_upload_copy_failure_cleans_only_staging(tmp_path, monkeypatch):
    engine, backup, live_db, live_uploads, live_exports = _prepare(tmp_path)
    staging = tmp_path / "staging"
    staging.mkdir()
    original_copy = module._copy_file_fsync

    def fail_upload_copy(source: Path, destination: Path) -> None:
        if "uploads" in source.parts:
            raise module.RestoreStagingFailedError("upload copy failed")
        original_copy(source, destination)

    monkeypatch.setattr(module, "_copy_file_fsync", fail_upload_copy)
    try:
        result = RestoreStagingService().stage(
            _request(
                tmp_path,
                backup,
                database_target=live_db,
                upload_target=live_uploads,
                export_target=live_exports,
            )
        )
    finally:
        engine.dispose()

    assert result.status == RESTORE_STAGING_FAILED
    assert not list(staging.glob("restore-staging-*"))


def test_export_copy_failure_cleans_only_staging(tmp_path, monkeypatch):
    engine, backup, live_db, live_uploads, live_exports = _prepare(tmp_path)
    staging = tmp_path / "staging"
    staging.mkdir()
    original_copy = module._copy_file_fsync

    def fail_export_copy(source: Path, destination: Path) -> None:
        if "exports" in source.parts:
            raise module.RestoreStagingFailedError("export copy failed")
        original_copy(source, destination)

    monkeypatch.setattr(module, "_copy_file_fsync", fail_export_copy)
    try:
        result = RestoreStagingService().stage(
            _request(
                tmp_path,
                backup,
                database_target=live_db,
                upload_target=live_uploads,
                export_target=live_exports,
            )
        )
    finally:
        engine.dispose()

    assert result.status == RESTORE_STAGING_FAILED
    assert not list(staging.glob("restore-staging-*"))


def test_hash_verification_failure_is_not_verified(tmp_path, monkeypatch):
    engine, backup, live_db, live_uploads, live_exports = _prepare(tmp_path)

    def fail_hash(_path: Path) -> str:
        return "0" * 64

    monkeypatch.setattr(module, "_sha256_file", fail_hash)
    try:
        result = RestoreStagingService().stage(
            _request(
                tmp_path,
                backup,
                database_target=live_db,
                upload_target=live_uploads,
                export_target=live_exports,
            )
        )
    finally:
        engine.dispose()

    assert result.status == RESTORE_STAGING_FAILED
    assert result.staging_path is None
    assert not list((tmp_path / "staging").glob("restore-staging-*"))


def test_final_verification_failure_is_not_verified(tmp_path, monkeypatch):
    engine, backup, live_db, live_uploads, live_exports = _prepare(tmp_path)
    monkeypatch.setattr(
        module,
        "_verify_staged",
        lambda _staging, _manifest: (
            [module.VerificationCheck(name="forced", status="FAIL", summary="forced")],
            "invalid",
            "valid",
            "valid",
        ),
    )
    try:
        result = RestoreStagingService().stage(
            _request(
                tmp_path,
                backup,
                database_target=live_db,
                upload_target=live_uploads,
                export_target=live_exports,
            )
        )
    finally:
        engine.dispose()

    assert result.status == "restore_staged_invalid"
    assert result.staging_path is None
    assert not list((tmp_path / "staging").glob("restore-staging-*"))


def test_staged_reference_mismatch_is_detected(tmp_path):
    engine, backup, _live_db, live_uploads, _live_exports = _prepare(tmp_path)
    try:
        manifest = module.BackupSetManifest.model_validate_json(
            (backup / "manifest.json").read_bytes()
        )
        references = [
            (
                "uploads",
                "document",
                "1",
                str(live_uploads / "missing.pdf"),
                "0" * 64,
            )
        ]
        with pytest.raises(module.RestoreStagingFailedError):
            module._map_staged_references(references, manifest.files)
    finally:
        engine.dispose()
