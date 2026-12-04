"""Focused tests for Stage 4.1 restore preflight and staging contracts."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from iso_assistant.db import models  # noqa: F401
from iso_assistant.services import restore_staging_service as module
from iso_assistant.services.backup_set_service import (
    SIDECAR_NAME,
    BackupSetService,
)
from iso_assistant.services.restore_staging_service import (
    RESTORE_REJECTED,
    RESTORE_STAGED_VERIFIED,
    RESTORE_STAGING_FAILED,
    RestoreRequest,
    RestoreStagingService,
)
from tests.unit.test_backup_set_service import _engine, _roots, _seed_reference


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _backup(tmp_path: Path, engine, uploads: Path, exports: Path) -> Path:
    destination = tmp_path / "backup-set"
    BackupSetService().create(
        engine=engine,
        destination=destination,
        offline_confirmed=True,
        upload_dir=uploads,
        export_dir=exports,
    )
    return destination


def _request(
    tmp_path: Path,
    backup: Path,
    *,
    database_target: Path | None = None,
    upload_target: Path | None = None,
    export_target: Path | None = None,
    staging_parent: Path | None = None,
    confirmed: bool = True,
) -> RestoreRequest:
    staging = staging_parent or (tmp_path / "staging")
    staging.mkdir(exist_ok=True)
    return RestoreRequest(
        source_backup_set=backup,
        database_target=database_target or (tmp_path / "live.db"),
        upload_target=upload_target or (tmp_path / "live-uploads"),
        export_target=export_target or (tmp_path / "live-exports"),
        staging_parent=staging,
        operator_confirmed=confirmed,
    )


def test_verified_backup_is_staged(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    upload = uploads / "a.pdf"
    export = exports / "r.pdf"
    upload.write_bytes(b"upload")
    export.write_bytes(b"export")
    engine = _engine(source)
    try:
        _seed_reference(engine, upload_path=upload, export_path=export)
        backup = _backup(tmp_path, engine, uploads, exports)
        result = RestoreStagingService().stage(_request(tmp_path, backup))
    finally:
        engine.dispose()

    assert result.status == RESTORE_STAGED_VERIFIED
    assert result.database_status == "valid"
    assert result.file_status == "valid"
    assert result.reference_status == "valid"
    assert result.staging_path is not None
    assert (Path(result.staging_path) / "restore-plan.json").is_file()
    assert (Path(result.staging_path) / "verification.json").is_file()


def test_operator_confirmation_is_required(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    engine = _engine(source)
    try:
        backup = _backup(tmp_path, engine, uploads, exports)
        result = RestoreStagingService().stage(
            _request(tmp_path, backup, confirmed=False)
        )
    finally:
        engine.dispose()

    assert result.status == RESTORE_REJECTED
    assert result.error_code == "RestoreRejectedError"
    assert result.staging_path is None


def test_tampered_backup_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    (uploads / "a.pdf").write_bytes(b"upload")
    engine = _engine(source)
    try:
        backup = _backup(tmp_path, engine, uploads, exports)
        (backup / "manifest.json").write_text("{}")
        result = RestoreStagingService().stage(_request(tmp_path, backup))
    finally:
        engine.dispose()

    assert result.status == RESTORE_REJECTED
    assert result.staging_path is None


def test_database_target_inside_upload_target_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    engine = _engine(source)
    try:
        backup = _backup(tmp_path, engine, uploads, exports)
        live_uploads = tmp_path / "live-uploads"
        live_uploads.mkdir()
        result = RestoreStagingService().stage(
            _request(
                tmp_path,
                backup,
                database_target=live_uploads / "app.db",
                upload_target=live_uploads,
            )
        )
    finally:
        engine.dispose()

    assert result.status == RESTORE_REJECTED
    assert result.error_code == "RestoreRejectedError"


def test_staging_parent_overlapping_source_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    engine = _engine(source)
    try:
        backup = _backup(tmp_path, engine, uploads, exports)
        result = RestoreStagingService().stage(
            _request(tmp_path, backup, staging_parent=tmp_path)
        )
    finally:
        engine.dispose()

    assert result.status == RESTORE_REJECTED
    assert result.error_code == "RestoreRejectedError"


def test_database_target_directory_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    engine = _engine(source)
    try:
        backup = _backup(tmp_path, engine, uploads, exports)
        database_target = tmp_path / "live.db"
        database_target.mkdir()
        result = RestoreStagingService().stage(
            _request(tmp_path, backup, database_target=database_target)
        )
    finally:
        engine.dispose()

    assert result.status == RESTORE_REJECTED
    assert result.error_code == "RestoreRejectedError"


def test_insufficient_free_space_is_rejected(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    engine = _engine(source)
    try:
        backup = _backup(tmp_path, engine, uploads, exports)
        monkeypatch.setattr(
            module.shutil,
            "disk_usage",
            lambda _path: type("Usage", (), {"free": 1})(),
        )
        result = RestoreStagingService().stage(_request(tmp_path, backup))
    finally:
        engine.dispose()

    assert result.status == RESTORE_REJECTED
    assert result.error_code == "RestoreRejectedError"


def test_existing_staging_destination_failure_is_safe(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    engine = _engine(source)
    try:
        backup = _backup(tmp_path, engine, uploads, exports)
        request = _request(tmp_path, backup)

        def fail_mkdtemp(**_kwargs):
            raise FileExistsError("staging exists")

        monkeypatch.setattr(module.tempfile, "mkdtemp", fail_mkdtemp)
        result = RestoreStagingService().stage(request)
    finally:
        engine.dispose()

    assert result.status == RESTORE_STAGING_FAILED
    assert result.staging_path is None
    assert result.error_code == "FileExistsError"


def test_unsafe_manifest_path_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    (uploads / "a.pdf").write_bytes(b"upload")
    engine = _engine(source)
    try:
        backup = _backup(tmp_path, engine, uploads, exports)
        manifest_path = backup / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["files"][0]["relative_path"] = "../escape.pdf"
        data = json.dumps(
            manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
        manifest_path.write_bytes(data)
        (backup / SIDECAR_NAME).write_text(
            hashlib.sha256(data).hexdigest() + "\n", encoding="ascii"
        )
        result = RestoreStagingService().stage(_request(tmp_path, backup))
    finally:
        engine.dispose()

    assert result.status == RESTORE_REJECTED
    assert result.error_code == "RestoreRejectedError"


def test_staged_verification_failure_is_not_reported_as_verified(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    uploads, exports = _roots(tmp_path)
    (uploads / "a.pdf").write_bytes(b"upload")
    engine = _engine(source)
    try:
        backup = _backup(tmp_path, engine, uploads, exports)
        monkeypatch.setattr(
            module,
            "_verify_staged",
            lambda _staging, _manifest: (
                [
                    module.VerificationCheck(
                        name="forced", status="FAIL", summary="forced"
                    )
                ],
                "invalid",
                "valid",
                "valid",
            ),
        )
        result = RestoreStagingService().stage(_request(tmp_path, backup))
    finally:
        engine.dispose()

    assert result.status == "restore_staged_invalid"
    assert result.staging_path is None
    assert result.error_code == "StagedVerificationFailed"
    assert not list((tmp_path / "staging").glob("restore-staging-*"))


def test_rejected_source_is_not_manifest_reread(tmp_path, monkeypatch):
    def fail_read(_source):
        raise AssertionError("manifest must not be reread after rejection")

    monkeypatch.setattr(module, "_read_manifest", fail_read)
    request = _request(tmp_path, tmp_path / "missing-backup", confirmed=True)
    result = RestoreStagingService().stage(request)
    assert result.status == RESTORE_REJECTED
    assert result.backup_set_id is None
