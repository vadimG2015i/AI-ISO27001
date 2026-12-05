"""Focused tests for verified SQLite database snapshot directories."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from iso_assistant.services.database_backup_service import (
    ARTIFACT_NAME,
    DATABASE_SNAPSHOT_INVALID,
    DATABASE_SNAPSHOT_VERIFIED,
    FORMAT_VERSION,
    METADATA_NAME,
    SIDECAR_NAME,
    BackupIntegrityError,
    BackupPathError,
    BackupPublishError,
    DatabaseSnapshotService,
    DatabaseSnapshotVerificationResult,
    OfflineConfirmationRequiredError,
    UnsupportedDatabaseError,
)


def _source_engine(path: Path):
    from iso_assistant.db import models  # noqa: F401
    from iso_assistant.db.connection import Base

    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    return engine


def _metadata_path(snapshot: Path) -> Path:
    return snapshot / METADATA_NAME


def _read_metadata(snapshot: Path) -> dict:
    return json.loads(_metadata_path(snapshot).read_text(encoding="utf-8"))


def _write_metadata(snapshot: Path, metadata: dict) -> None:
    raw = json.dumps(
        metadata, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    _metadata_path(snapshot).write_bytes(raw)
    (snapshot / SIDECAR_NAME).write_text(
        hashlib.sha256(raw).hexdigest() + "\n", encoding="ascii"
    )


def _refresh_metadata(snapshot: Path) -> None:
    artifact = snapshot / ARTIFACT_NAME
    connection = sqlite3.connect(artifact)
    try:
        integrity = [
            str(row[0]) for row in connection.execute("PRAGMA integrity_check")
        ]
    finally:
        connection.close()
    metadata = _read_metadata(snapshot)
    metadata["size_bytes"] = artifact.stat().st_size
    metadata["sha256"] = hashlib.sha256(artifact.read_bytes()).hexdigest()
    metadata["integrity_check"] = integrity
    _write_metadata(snapshot, metadata)


def _create_snapshot(tmp_path: Path, engine) -> tuple[Path, object]:
    destination = tmp_path / "snapshot"
    result = DatabaseSnapshotService().create(
        engine=engine,
        destination=destination,
        offline_confirmed=True,
    )
    return destination, result


def test_successful_complete_snapshot_publication(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, result = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()

    assert destination.is_dir()
    assert {entry.name for entry in destination.iterdir()} == {
        ARTIFACT_NAME,
        METADATA_NAME,
        SIDECAR_NAME,
    }
    assert result.status == DATABASE_SNAPSHOT_VERIFIED
    assert result.snapshot_name == "snapshot"
    assert result.integrity_check == ["ok"]
    metadata = _read_metadata(destination)
    assert metadata["format_version"] == FORMAT_VERSION
    assert metadata["status"] == DATABASE_SNAPSHOT_VERIFIED
    assert metadata["artifact_name"] == ARTIFACT_NAME
    with sqlite3.connect(source) as source_db:
        source_rows = source_db.execute("SELECT COUNT(*) FROM evidence").fetchall()
    with sqlite3.connect(destination / ARTIFACT_NAME) as snapshot_db:
        snapshot_rows = snapshot_db.execute("SELECT COUNT(*) FROM evidence").fetchall()
    assert source_rows == snapshot_rows == [(0,)]
    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_VERIFIED
    )


def test_snapshot_uses_wal_mode_and_verifies(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        with engine.connect() as connection:
            assert (
                connection.execute(text("PRAGMA journal_mode")).scalar().lower()
                == "wal"
            )
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()

    assert _read_metadata(destination)["wal_mode"] == "wal"
    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_VERIFIED
    )


def test_open_source_connection_does_not_establish_quiescence(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    connection = engine.connect()
    try:
        assert connection.execute(text("SELECT 1")).scalar() == 1
        destination, result = _create_snapshot(tmp_path, engine)
    finally:
        connection.close()
        engine.dispose()

    assert result.status == DATABASE_SNAPSHOT_VERIFIED
    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_VERIFIED
    )


def test_memory_database_is_rejected(tmp_path):
    engine = create_engine("sqlite:///:memory:")
    try:
        with pytest.raises(UnsupportedDatabaseError):
            DatabaseSnapshotService().create(
                engine=engine,
                destination=tmp_path / "snapshot",
                offline_confirmed=True,
            )
    finally:
        engine.dispose()


def test_same_source_and_destination_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        with pytest.raises(BackupPathError):
            DatabaseSnapshotService().create(
                engine=engine,
                destination=source,
                offline_confirmed=True,
            )
    finally:
        engine.dispose()


def test_existing_destination_is_never_overwritten(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    destination = tmp_path / "snapshot"
    destination.mkdir()
    sentinel = destination / "sentinel.txt"
    sentinel.write_text("keep", encoding="utf-8")
    try:
        with pytest.raises(BackupPublishError):
            DatabaseSnapshotService().create(
                engine=engine,
                destination=destination,
                offline_confirmed=True,
            )
    finally:
        engine.dispose()

    assert sentinel.read_text(encoding="utf-8") == "keep"
    assert not (destination / ARTIFACT_NAME).exists()


def test_offline_confirmation_is_required(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        with pytest.raises(OfflineConfirmationRequiredError):
            DatabaseSnapshotService().create(
                engine=engine,
                destination=tmp_path / "snapshot",
                offline_confirmed=False,
            )
    finally:
        engine.dispose()


def test_checksum_and_integrity_are_verified(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, result = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()

    verification = DatabaseSnapshotService().verify(destination)
    assert verification.status == DATABASE_SNAPSHOT_VERIFIED
    assert result.integrity_check == ["ok"]
    assert any(check.name == "artifact_checksum" for check in verification.checks)


def test_corrupted_artifact_is_detected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    (destination / ARTIFACT_NAME).write_bytes(b"not a sqlite database")

    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_INVALID
    )


def test_changed_artifact_is_detected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    with (destination / ARTIFACT_NAME).open("ab") as handle:
        handle.write(b"changed")

    verification = DatabaseSnapshotService().verify(destination)
    assert verification.status == DATABASE_SNAPSHOT_INVALID
    assert any(
        check.name == "artifact_checksum" and check.status == "FAIL"
        for check in verification.checks
    )


def test_corrupted_metadata_sidecar_is_detected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    _metadata_path(destination).write_text(
        _metadata_path(destination).read_text(encoding="utf-8") + " ",
        encoding="utf-8",
    )

    verification = DatabaseSnapshotService().verify(destination)
    assert verification.status == DATABASE_SNAPSHOT_INVALID
    assert any(
        check.name == "metadata_checksum" and check.status == "FAIL"
        for check in verification.checks
    )


def test_interrupted_creation_before_publication_leaves_no_snapshot(
    tmp_path, monkeypatch
):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)

    def fail_backup(artifact_path, _engine, *, overwrite=False):
        Path(artifact_path).write_bytes(b"partial")
        raise RuntimeError("synthetic interruption")

    monkeypatch.setattr(
        "iso_assistant.services.database_backup_service.backup_sqlite_database",
        fail_backup,
    )
    try:
        with pytest.raises(BackupPublishError):
            DatabaseSnapshotService().create(
                engine=engine,
                destination=tmp_path / "snapshot",
                offline_confirmed=True,
            )
    finally:
        engine.dispose()

    assert not (tmp_path / "snapshot").exists()
    assert not list(tmp_path.glob(".snapshot.part"))


def test_failure_during_publication_leaves_no_snapshot(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)

    def fail_rename(_source, _destination):
        raise OSError("synthetic rename failure")

    monkeypatch.setattr(
        "iso_assistant.services.database_backup_service._rename_no_overwrite",
        fail_rename,
    )
    try:
        with pytest.raises(BackupPublishError):
            DatabaseSnapshotService().create(
                engine=engine,
                destination=tmp_path / "snapshot",
                offline_confirmed=True,
            )
    finally:
        engine.dispose()

    assert not (tmp_path / "snapshot").exists()
    assert not list(tmp_path.glob(".snapshot.part"))


def test_unsupported_format_version_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    metadata = _read_metadata(destination)
    metadata["format_version"] = FORMAT_VERSION - 1
    _write_metadata(destination, metadata)

    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_INVALID
    )


def test_metadata_artifact_name_mismatch_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    metadata = _read_metadata(destination)
    metadata["artifact_name"] = "other.sqlite3"
    _write_metadata(destination, metadata)

    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_INVALID
    )


@pytest.mark.parametrize(
    "artifact_name", ["../database.sqlite3", "nested/database.sqlite3"]
)
def test_unsafe_artifact_names_are_rejected(tmp_path, artifact_name):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    metadata = _read_metadata(destination)
    metadata["artifact_name"] = artifact_name
    _write_metadata(destination, metadata)

    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_INVALID
    )


def test_absolute_artifact_name_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    metadata = _read_metadata(destination)
    metadata["artifact_name"] = str(tmp_path / ARTIFACT_NAME)
    _write_metadata(destination, metadata)

    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_INVALID
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("database_type", "postgresql"),
        ("status", "completed"),
        ("offline_confirmed", False),
    ],
)
def test_invalid_database_type_status_or_offline_flag_is_rejected(
    tmp_path, field, value
):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    metadata = _read_metadata(destination)
    metadata[field] = value
    _write_metadata(destination, metadata)

    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_INVALID
    )


def test_missing_checksum_sidecar_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    (destination / SIDECAR_NAME).unlink()

    verification = DatabaseSnapshotService().verify(destination)
    assert verification.status == DATABASE_SNAPSHOT_INVALID
    assert any(
        check.name == "snapshot_components" and check.status == "FAIL"
        for check in verification.checks
    )


def test_invalid_sha256_metadata_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    metadata = _read_metadata(destination)
    metadata["sha256"] = "not-a-sha256"
    _write_metadata(destination, metadata)

    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_INVALID
    )


def test_invalid_integrity_metadata_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    metadata = _read_metadata(destination)
    metadata["integrity_check"] = ["failed"]
    _write_metadata(destination, metadata)

    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_INVALID
    )


def test_symbolic_link_artifact_is_rejected_where_supported(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    target = tmp_path / "target.sqlite3"
    target.write_bytes(b"target")
    artifact = destination / ARTIFACT_NAME
    artifact.unlink()
    try:
        os.symlink(target, artifact)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links are not supported on this platform")

    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_INVALID
    )


def test_verification_does_not_modify_snapshot(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    before = {path.name: path.read_bytes() for path in destination.iterdir()}

    DatabaseSnapshotService().verify(destination)

    after = {path.name: path.read_bytes() for path in destination.iterdir()}
    assert after == before


def test_malformed_metadata_returns_structured_invalid_result(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    raw = b"{"
    _metadata_path(destination).write_bytes(raw)
    (destination / SIDECAR_NAME).write_text(
        hashlib.sha256(raw).hexdigest() + "\n", encoding="ascii"
    )

    verification = DatabaseSnapshotService().verify(destination)
    assert verification.status == DATABASE_SNAPSHOT_INVALID
    assert any(
        check.name == "metadata_supported" and check.status == "FAIL"
        for check in verification.checks
    )


def test_unexpected_extra_component_is_not_verified(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    (destination / "unexpected.txt").write_text("extra", encoding="utf-8")

    verification = DatabaseSnapshotService().verify(destination)
    assert verification.status == DATABASE_SNAPSHOT_INVALID
    assert "unexpected_components" in verification.warnings


def test_missing_component_is_not_verified(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    (destination / SIDECAR_NAME).unlink()

    verification = DatabaseSnapshotService().verify(destination)
    assert verification.status == DATABASE_SNAPSHOT_INVALID
    assert "missing_components" in verification.warnings


def test_public_result_and_logs_do_not_leak_paths_or_secrets(tmp_path, caplog):
    secret = "SYNTHETIC_DB_BACKUP_SECRET_DO_NOT_LOG"
    source_dir = tmp_path / secret
    source_dir.mkdir()
    source = source_dir / "source.sqlite3"
    engine = _source_engine(source)
    caplog.set_level(logging.INFO)
    try:
        destination, result = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()

    rendered = result.model_dump_json() + caplog.text + str(_read_metadata(destination))
    assert secret not in rendered
    assert str(source) not in rendered
    assert str(destination) not in rendered


def test_missing_parent_directory_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        with pytest.raises(BackupPathError):
            DatabaseSnapshotService().create(
                engine=engine,
                destination=tmp_path / "missing" / "snapshot",
                offline_confirmed=True,
            )
    finally:
        engine.dispose()


def test_snapshot_does_not_call_init_db(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)

    def fail_init_db():
        raise AssertionError("snapshot creation must not initialize the database")

    monkeypatch.setattr("iso_assistant.db.connection.init_db", fail_init_db)
    try:
        _, result = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()

    assert result.status == DATABASE_SNAPSHOT_VERIFIED


@pytest.mark.parametrize(
    "statement",
    [
        "DROP TABLE projects",
        "ALTER TABLE projects DROP COLUMN scope_description",
        "ALTER TABLE projects RENAME COLUMN id TO project_id",
        "ALTER TABLE audit_logs RENAME COLUMN project_id TO project_ref",
    ],
)
def test_snapshot_schema_mismatch_is_rejected(tmp_path, statement):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    connection = sqlite3.connect(destination / ARTIFACT_NAME)
    try:
        connection.execute(statement)
        connection.commit()
    finally:
        connection.close()
    _refresh_metadata(destination)

    verification = DatabaseSnapshotService().verify(destination)
    assert verification.status == DATABASE_SNAPSHOT_INVALID
    assert any(
        check.name == "schema_matches_application" and check.status == "FAIL"
        for check in verification.checks
    )


def test_metadata_extra_field_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    metadata = _read_metadata(destination)
    metadata["unexpected_field"] = "value"
    _write_metadata(destination, metadata)

    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_INVALID
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("size_bytes", "1"),
        ("created_at", "not-a-date"),
        ("created_at", "2026-01-01T00:00:00"),
        ("offline_confirmed", 1),
    ],
)
def test_metadata_strict_types_are_rejected(tmp_path, field, value):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    metadata = _read_metadata(destination)
    metadata[field] = value
    _write_metadata(destination, metadata)

    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_INVALID
    )


def _symlink_or_skip(target: Path, link: Path) -> None:
    try:
        os.symlink(target, link)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links are not supported on this platform")


def test_symlink_metadata_is_rejected_without_reading_target(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    target = tmp_path / "metadata-target"
    secret = "SYNTHETIC_SYMLINK_SECRET"
    target.write_text(secret, encoding="utf-8")
    metadata_path = destination / METADATA_NAME
    metadata_path.unlink()
    _symlink_or_skip(target, metadata_path)

    verification = DatabaseSnapshotService().verify(destination)
    assert verification.status == DATABASE_SNAPSHOT_INVALID
    assert target.read_text(encoding="utf-8") == secret
    assert secret not in verification.model_dump_json()


def test_symlink_sidecar_is_rejected_without_reading_target(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    target = tmp_path / "sidecar-target"
    secret = "SYNTHETIC_SIDECAR_SECRET"
    target.write_text(secret, encoding="utf-8")
    sidecar_path = destination / SIDECAR_NAME
    sidecar_path.unlink()
    _symlink_or_skip(target, sidecar_path)

    verification = DatabaseSnapshotService().verify(destination)
    assert verification.status == DATABASE_SNAPSHOT_INVALID
    assert target.read_text(encoding="utf-8") == secret


def test_symlink_snapshot_directory_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    real = tmp_path / "real-snapshot"
    destination.rename(real)
    _symlink_or_skip(real, destination)

    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_INVALID
    )


def test_directory_instead_of_component_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()
    sidecar_path = destination / SIDECAR_NAME
    sidecar_path.unlink()
    sidecar_path.mkdir()

    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_INVALID
    )


def test_temp_directory_creation_failure_is_safe(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)

    def fail_mkdtemp(*_args, **_kwargs):
        raise OSError("synthetic mkdtemp failure")

    monkeypatch.setattr("tempfile.mkdtemp", fail_mkdtemp)
    try:
        with pytest.raises(BackupPublishError):
            DatabaseSnapshotService().create(
                engine=engine,
                destination=tmp_path / "snapshot",
                offline_confirmed=True,
            )
    finally:
        engine.dispose()
    assert not (tmp_path / "snapshot").exists()


def test_checkpoint_failure_is_safe(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)

    def fail_finalize(_path):
        raise BackupIntegrityError("synthetic checkpoint failure")

    monkeypatch.setattr(
        "iso_assistant.services.database_backup_service._finalize_snapshot_file",
        fail_finalize,
    )
    try:
        with pytest.raises(BackupIntegrityError):
            DatabaseSnapshotService().create(
                engine=engine,
                destination=tmp_path / "snapshot",
                offline_confirmed=True,
            )
    finally:
        engine.dispose()
    assert not (tmp_path / "snapshot").exists()


def test_metadata_write_failure_is_safe(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)

    def fail_write(_path, _data):
        raise BackupPublishError("synthetic metadata write failure")

    monkeypatch.setattr(
        "iso_assistant.services.database_backup_service._write_bytes_fsync",
        fail_write,
    )
    try:
        with pytest.raises(BackupPublishError):
            DatabaseSnapshotService().create(
                engine=engine,
                destination=tmp_path / "snapshot",
                offline_confirmed=True,
            )
    finally:
        engine.dispose()
    assert not (tmp_path / "snapshot").exists()


def test_post_publication_verification_failure_removes_new_snapshot(
    tmp_path, monkeypatch
):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    original_verify = DatabaseSnapshotService.verify
    calls = {"count": 0}

    def verify(self, path):
        calls["count"] += 1
        if calls["count"] == 2:
            return DatabaseSnapshotVerificationResult(
                backup_artifact_id=None,
                status=DATABASE_SNAPSHOT_INVALID,
            )
        return original_verify(self, path)

    monkeypatch.setattr(DatabaseSnapshotService, "verify", verify)
    try:
        with pytest.raises(BackupIntegrityError):
            DatabaseSnapshotService().create(
                engine=engine,
                destination=tmp_path / "snapshot",
                offline_confirmed=True,
            )
    finally:
        engine.dispose()
    assert not (tmp_path / "snapshot").exists()


def test_verification_does_not_call_init_db_or_create_schema(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)
    try:
        destination, _ = _create_snapshot(tmp_path, engine)
    finally:
        engine.dispose()

    def fail_init_db():
        raise AssertionError("verification must not initialize the database")

    monkeypatch.setattr("iso_assistant.db.connection.init_db", fail_init_db)
    before = {path.name: path.read_bytes() for path in destination.iterdir()}

    verification = DatabaseSnapshotService().verify(destination)

    after = {path.name: path.read_bytes() for path in destination.iterdir()}
    assert verification.status == DATABASE_SNAPSHOT_VERIFIED
    assert after == before
