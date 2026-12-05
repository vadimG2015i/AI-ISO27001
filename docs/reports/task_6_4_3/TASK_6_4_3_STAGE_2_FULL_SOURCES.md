# TASK 6.4.3 Stage 2 Full Sources

## `src/iso_assistant/services/database_backup_service.py`

```python
"""Verified SQLite database snapshots for TASK 6.4.3 Stage 2.

This module creates a DB-only snapshot. It does not create a full Backup Set,
does not back up files, and does not restore anything. The offline precondition
is an operator confirmation, not technical proof that no other process is
running.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import tempfile
import uuid
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.engine import Engine

from iso_assistant.db.connection import backup_sqlite_database
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

FORMAT_VERSION = 1
DATABASE_SNAPSHOT_VERIFIED = "database_snapshot_verified"
DATABASE_SNAPSHOT_INVALID = "database_snapshot_invalid"

_CHECK_SQLITE_ONLINE_BACKUP = "sqlite_online_backup"
_CHECK_INTEGRITY = "integrity_check"
_CHECK_SHA256 = "sha256"
_CHECK_ATOMIC_PUBLISH = "atomic_publish"
_CHECK_POST_PUBLICATION = "post_publication_verification"


class DatabaseBackupError(Exception):
    """Base error for safe database snapshot failures."""


class UnsupportedDatabaseError(DatabaseBackupError):
    """Raised when the configured database is not file-backed SQLite."""


class OfflineConfirmationRequiredError(DatabaseBackupError):
    """Raised when the operator has not confirmed the offline precondition."""


class BackupPathError(DatabaseBackupError):
    """Raised for invalid source or destination paths."""


class BackupIntegrityError(DatabaseBackupError):
    """Raised when the created snapshot fails integrity or checksum checks."""


class BackupPublishError(DatabaseBackupError):
    """Raised when the snapshot cannot be published atomically."""


class DatabaseSnapshotMetadata(BaseModel):
    """Versioned metadata describing one DB-only snapshot."""

    model_config = ConfigDict(frozen=True)

    format_version: int
    backup_artifact_id: str
    created_at: datetime
    app_version: str
    database_type: str
    schema_fingerprint: str
    wal_mode: str
    artifact_name: str
    size_bytes: int
    sha256: str
    integrity_check: list[str]
    status: str
    offline_confirmed: bool
    checks: list[str] = Field(default_factory=list)


class DatabaseSnapshotResult(BaseModel):
    """Public result for a successful DB snapshot creation."""

    model_config = ConfigDict(frozen=True)

    backup_artifact_id: str
    artifact_name: str
    metadata_name: str
    size_bytes: int
    sha256: str
    integrity_check: list[str]
    status: str
    checks: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class VerificationCheck(BaseModel):
    """One structured verification check."""

    model_config = ConfigDict(frozen=True)

    name: str
    status: str
    summary: str


class DatabaseSnapshotVerificationResult(BaseModel):
    """Structured verification result without absolute paths."""

    model_config = ConfigDict(frozen=True)

    backup_artifact_id: str | None
    status: str
    checks: list[VerificationCheck] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _app_version() -> str:
    try:
        return version("iso-assistant")
    except PackageNotFoundError:
        return "unknown"
    except Exception:  # noqa: BLE001 - metadata lookup must not fail backup
        return "unknown"


def _schema_fingerprint() -> str:
    from iso_assistant.db import models  # noqa: F401
    from iso_assistant.db.connection import Base

    payload: list[Any] = []
    for table in sorted(Base.metadata.tables.values(), key=lambda item: item.name):
        columns = sorted(
            (
                column.name,
                str(column.type),
                bool(column.nullable),
            )
            for column in table.columns
        )
        payload.append((table.name, columns))
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return _sha256_bytes(encoded)


def _source_path(engine: Engine) -> Path:
    database = engine.url.database
    if not database:
        raise UnsupportedDatabaseError(
            "The configured database is not file-backed SQLite."
        )
    if engine.dialect.name != "sqlite":
        raise UnsupportedDatabaseError("Only SQLite database snapshots are supported.")
    if database == ":memory:":
        raise UnsupportedDatabaseError(
            "In-memory SQLite databases cannot be snapshotted."
        )
    return Path(database).expanduser().resolve()


def _wal_mode(engine: Engine) -> str:
    try:
        with engine.connect() as connection:
            value = connection.execute(text("PRAGMA journal_mode")).scalar()
            return str(value or "unknown").lower()
    except Exception as exc:
        raise BackupIntegrityError("Could not read SQLite journal mode.") from exc


def _integrity_check(path: Path) -> list[str]:
    try:
        connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30)
        try:
            rows = connection.execute("PRAGMA integrity_check").fetchall()
        finally:
            connection.close()
    except Exception as exc:
        raise BackupIntegrityError("SQLite integrity check failed.") from exc
    values = [str(row[0]) for row in rows]
    if values != ["ok"]:
        raise BackupIntegrityError("SQLite integrity check did not return ok.")
    return values


def _fsync_file(path: Path) -> None:
    try:
        with path.open("rb+") as handle:
            os.fsync(handle.fileno())
    except OSError as exc:
        raise BackupPublishError("Could not fsync the database snapshot.") from exc


def _publish_no_overwrite(temp_path: Path, destination: Path) -> None:
    if destination.exists():
        raise BackupPublishError("The destination artifact already exists.")
    try:
        os.link(temp_path, destination)
    except FileExistsError as exc:
        raise BackupPublishError("The destination artifact already exists.") from exc
    except OSError as exc:
        raise BackupPublishError("Could not atomically publish the snapshot.") from exc
    try:
        temp_path.unlink()
    except OSError:
        logger.warning("Published snapshot temporary file could not be removed.")


def _unlink_quietly(path: Path) -> None:
    try:
        path.unlink()
    except OSError:
        pass


def _metadata_bytes(metadata: DatabaseSnapshotMetadata) -> bytes:
    return json.dumps(
        metadata.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _publish_bytes_no_overwrite(data: bytes, destination: Path) -> None:
    if destination.exists():
        raise BackupPublishError("The destination metadata already exists.")
    descriptor, temp_name = tempfile.mkstemp(
        dir=destination.parent, prefix=f".{destination.name}.", suffix=".part"
    )
    temp_path = Path(temp_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        _publish_no_overwrite(temp_path, destination)
    except Exception:
        _unlink_quietly(temp_path)
        raise


class DatabaseSnapshotService:
    """Create and verify DB-only SQLite snapshots."""

    def create(
        self,
        *,
        engine: Engine,
        destination: Path,
        offline_confirmed: bool,
    ) -> DatabaseSnapshotResult:
        """Create a verified DB snapshot without modifying the source database."""

        if not offline_confirmed:
            raise OfflineConfirmationRequiredError(
                "Offline operation must be confirmed by the operator."
            )

        source = _source_path(engine)
        destination = destination.expanduser().resolve()
        if source == destination:
            raise BackupPathError("Source and destination must differ.")
        if not destination.parent.is_dir():
            raise BackupPathError("The destination parent directory does not exist.")
        if destination.exists():
            raise BackupPublishError("The destination artifact already exists.")

        artifact_id = str(uuid.uuid4())
        wal_mode = _wal_mode(engine)
        schema_fingerprint = _schema_fingerprint()
        metadata_path = destination.with_name(destination.name + ".manifest.json")
        sidecar_path = metadata_path.with_name(metadata_path.name + ".sha256")
        for path in (metadata_path, sidecar_path):
            if path.exists():
                raise BackupPublishError("The destination metadata already exists.")

        descriptor, temp_name = tempfile.mkstemp(
            dir=destination.parent,
            prefix=f".{destination.name}.",
            suffix=".part",
        )
        os.close(descriptor)
        temp_path = Path(temp_name)
        published: list[Path] = []
        try:
            backup_sqlite_database(temp_path, engine, overwrite=True)
            _fsync_file(temp_path)
            integrity = _integrity_check(temp_path)
            checksum = _sha256_file(temp_path)
            size_bytes = temp_path.stat().st_size
            if size_bytes == 0:
                raise BackupIntegrityError("The database snapshot is empty.")

            metadata = DatabaseSnapshotMetadata(
                format_version=FORMAT_VERSION,
                backup_artifact_id=artifact_id,
                created_at=datetime.now(UTC),
                app_version=_app_version(),
                database_type=engine.dialect.name,
                schema_fingerprint=schema_fingerprint,
                wal_mode=wal_mode,
                artifact_name=destination.name,
                size_bytes=size_bytes,
                sha256=checksum,
                integrity_check=integrity,
                status=DATABASE_SNAPSHOT_VERIFIED,
                offline_confirmed=True,
                checks=[
                    _CHECK_SQLITE_ONLINE_BACKUP,
                    _CHECK_INTEGRITY,
                    _CHECK_SHA256,
                    _CHECK_ATOMIC_PUBLISH,
                    _CHECK_POST_PUBLICATION,
                ],
            )
            metadata_data = _metadata_bytes(metadata)
            sidecar_data = (_sha256_bytes(metadata_data) + "\n").encode("ascii")

            _publish_no_overwrite(temp_path, destination)
            published.append(destination)
            _publish_bytes_no_overwrite(metadata_data, metadata_path)
            published.append(metadata_path)
            _publish_bytes_no_overwrite(sidecar_data, sidecar_path)
            published.append(sidecar_path)

            verification = self.verify(destination, metadata_path)
            if verification.status != DATABASE_SNAPSHOT_VERIFIED:
                raise BackupIntegrityError("Post-publication verification failed.")
        except Exception:
            for path in published:
                _unlink_quietly(path)
            _unlink_quietly(temp_path)
            raise

        logger.info(
            "Database snapshot created backup_artifact_id=%s status=%s",
            artifact_id,
            DATABASE_SNAPSHOT_VERIFIED,
        )
        return DatabaseSnapshotResult(
            backup_artifact_id=artifact_id,
            artifact_name=destination.name,
            metadata_name=metadata_path.name,
            size_bytes=size_bytes,
            sha256=checksum,
            integrity_check=integrity,
            status=DATABASE_SNAPSHOT_VERIFIED,
            checks=list(metadata.checks),
        )

    def verify(
        self,
        artifact_path: Path,
        metadata_path: Path | None = None,
    ) -> DatabaseSnapshotVerificationResult:
        """Verify a DB snapshot without restoring or writing to it."""

        artifact_path = artifact_path.expanduser()
        metadata_path = metadata_path or artifact_path.with_name(
            artifact_path.name + ".manifest.json"
        )
        sidecar_path = metadata_path.with_name(metadata_path.name + ".sha256")
        checks: list[VerificationCheck] = []
        warnings: list[str] = []
        artifact_id: str | None = None

        def add(name: str, ok: bool, summary: str) -> None:
            checks.append(
                VerificationCheck(
                    name=name,
                    status="PASS" if ok else "FAIL",
                    summary=summary,
                )
            )

        try:
            metadata_bytes = metadata_path.read_bytes()
            add("metadata_readable", True, "Metadata file is readable.")
        except OSError:
            add("metadata_readable", False, "Metadata file is not readable.")
            return self._invalid(artifact_id, checks, warnings)

        try:
            sidecar = sidecar_path.read_text(encoding="ascii").strip()
            add(
                "metadata_checksum",
                sidecar == _sha256_bytes(metadata_bytes),
                "Metadata checksum matches the sidecar.",
            )
        except OSError:
            add(
                "metadata_checksum", False, "Metadata checksum sidecar is not readable."
            )

        try:
            metadata = DatabaseSnapshotMetadata.model_validate_json(metadata_bytes)
            artifact_id = metadata.backup_artifact_id
            add("metadata_supported", True, "Metadata format is supported.")
        except Exception:  # noqa: BLE001 - verification must return a result
            add("metadata_supported", False, "Metadata format is not supported.")
            return self._invalid(artifact_id, checks, warnings)

        if metadata.status != DATABASE_SNAPSHOT_VERIFIED:
            add(
                "metadata_status",
                False,
                "Metadata does not describe a verified snapshot.",
            )
        else:
            add("metadata_status", True, "Metadata describes a verified DB snapshot.")

        try:
            if not artifact_path.is_file():
                add("artifact_regular_file", False, "Artifact is not a regular file.")
                return self._invalid(artifact_id, checks, warnings)
            add("artifact_regular_file", True, "Artifact is a regular file.")
            size_bytes = artifact_path.stat().st_size
            add("artifact_nonempty", size_bytes > 0, "Artifact is not empty.")
            if size_bytes != metadata.size_bytes:
                add("artifact_size", False, "Artifact size does not match metadata.")
            else:
                add("artifact_size", True, "Artifact size matches metadata.")
            actual_checksum = _sha256_file(artifact_path)
            add(
                "artifact_checksum",
                actual_checksum == metadata.sha256,
                "Artifact checksum matches metadata.",
            )
            if ".part" in artifact_path.name:
                add("artifact_not_temporary", False, "Artifact name looks temporary.")
            else:
                add("artifact_not_temporary", True, "Artifact name is not temporary.")
        except OSError:
            add("artifact_readable", False, "Artifact is not readable.")
            return self._invalid(artifact_id, checks, warnings)

        try:
            integrity = _integrity_check(artifact_path)
            add(
                "integrity_check",
                integrity == metadata.integrity_check,
                "Integrity check matches metadata.",
            )
        except DatabaseBackupError:
            add("integrity_check", False, "Integrity check failed.")

        current_schema = _schema_fingerprint()
        add(
            "schema_fingerprint",
            current_schema == metadata.schema_fingerprint,
            "Schema fingerprint matches the current application schema.",
        )

        failed = any(check.status == "FAIL" for check in checks)
        return DatabaseSnapshotVerificationResult(
            backup_artifact_id=artifact_id,
            status=DATABASE_SNAPSHOT_INVALID if failed else DATABASE_SNAPSHOT_VERIFIED,
            checks=checks,
            warnings=warnings,
        )

    @staticmethod
    def _invalid(
        artifact_id: str | None,
        checks: list[VerificationCheck],
        warnings: list[str],
    ) -> DatabaseSnapshotVerificationResult:
        return DatabaseSnapshotVerificationResult(
            backup_artifact_id=artifact_id,
            status=DATABASE_SNAPSHOT_INVALID,
            checks=checks,
            warnings=warnings,
        )


__all__ = [
    "DATABASE_SNAPSHOT_INVALID",
    "DATABASE_SNAPSHOT_VERIFIED",
    "BackupIntegrityError",
    "BackupPathError",
    "BackupPublishError",
    "DatabaseBackupError",
    "DatabaseSnapshotMetadata",
    "DatabaseSnapshotResult",
    "DatabaseSnapshotService",
    "DatabaseSnapshotVerificationResult",
    "OfflineConfirmationRequiredError",
    "UnsupportedDatabaseError",
    "VerificationCheck",
]
```

## `tests/unit/test_database_backup_service.py`

```python
"""Focused tests for verified SQLite database snapshots."""

from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from iso_assistant.services.database_backup_service import (
    DATABASE_SNAPSHOT_INVALID,
    DATABASE_SNAPSHOT_VERIFIED,
    BackupPathError,
    BackupPublishError,
    DatabaseSnapshotService,
    OfflineConfirmationRequiredError,
    UnsupportedDatabaseError,
)


def _source_engine(path: Path) -> object:
    engine = create_engine(f"sqlite:///{path}")
    with engine.begin() as connection:
        connection.execute(
            text("CREATE TABLE evidence (id INTEGER PRIMARY KEY, value TEXT)")
        )
        connection.execute(
            text("INSERT INTO evidence (value) VALUES (:value)"),
            {"value": "synthetic-evidence"},
        )
    return engine


def _metadata(path: Path) -> dict:
    metadata_path = path.with_name(path.name + ".manifest.json")
    return json.loads(metadata_path.read_text(encoding="utf-8"))


def test_successful_snapshot_preserves_rows_and_metadata(tmp_path):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "snapshot.sqlite3"
    engine = _source_engine(source)

    result = DatabaseSnapshotService().create(
        engine=engine,
        destination=destination,
        offline_confirmed=True,
    )

    assert result.status == DATABASE_SNAPSHOT_VERIFIED
    assert result.integrity_check == ["ok"]
    assert result.sha256
    metadata = _metadata(destination)
    assert metadata["status"] == DATABASE_SNAPSHOT_VERIFIED
    assert metadata["artifact_name"] == destination.name
    assert metadata["offline_confirmed"] is True
    with sqlite3.connect(destination) as connection:
        rows = connection.execute("SELECT value FROM evidence").fetchall()
    assert rows == [("synthetic-evidence",)]
    with sqlite3.connect(source) as connection:
        source_rows = connection.execute("SELECT value FROM evidence").fetchall()
    assert source_rows == [("synthetic-evidence",)]


def test_snapshot_uses_wal_mode_and_verifies(tmp_path):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "snapshot.sqlite3"
    engine = _source_engine(source)
    with engine.connect() as connection:
        assert connection.execute(text("PRAGMA journal_mode")).scalar().lower() == "wal"

    DatabaseSnapshotService().create(
        engine=engine,
        destination=destination,
        offline_confirmed=True,
    )

    metadata = _metadata(destination)
    assert metadata["wal_mode"] == "wal"
    verification = DatabaseSnapshotService().verify(destination)
    assert verification.status == DATABASE_SNAPSHOT_VERIFIED


def test_snapshot_with_open_source_connection_succeeds(tmp_path):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "snapshot.sqlite3"
    engine = _source_engine(source)
    connection = engine.connect()
    try:
        assert connection.execute(text("SELECT 1")).scalar() == 1
        result = DatabaseSnapshotService().create(
            engine=engine,
            destination=destination,
            offline_confirmed=True,
        )
    finally:
        connection.close()

    assert result.status == DATABASE_SNAPSHOT_VERIFIED
    assert (
        DatabaseSnapshotService().verify(destination).status
        == DATABASE_SNAPSHOT_VERIFIED
    )


def test_memory_database_is_rejected(tmp_path):
    engine = create_engine("sqlite:///:memory:")

    with pytest.raises(UnsupportedDatabaseError):
        DatabaseSnapshotService().create(
            engine=engine,
            destination=tmp_path / "snapshot.sqlite3",
            offline_confirmed=True,
        )


def test_same_source_and_destination_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)

    with pytest.raises(BackupPathError):
        DatabaseSnapshotService().create(
            engine=engine,
            destination=source,
            offline_confirmed=True,
        )


def test_existing_artifact_is_not_overwritten(tmp_path):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "snapshot.sqlite3"
    engine = _source_engine(source)
    service = DatabaseSnapshotService()
    service.create(engine=engine, destination=destination, offline_confirmed=True)

    with pytest.raises(BackupPublishError):
        service.create(engine=engine, destination=destination, offline_confirmed=True)


def test_offline_confirmation_is_required(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)

    with pytest.raises(OfflineConfirmationRequiredError):
        DatabaseSnapshotService().create(
            engine=engine,
            destination=tmp_path / "snapshot.sqlite3",
            offline_confirmed=False,
        )


def test_checksum_and_integrity_are_verified(tmp_path):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "snapshot.sqlite3"
    engine = _source_engine(source)
    service = DatabaseSnapshotService()
    result = service.create(
        engine=engine, destination=destination, offline_confirmed=True
    )

    verification = service.verify(destination)
    assert verification.status == DATABASE_SNAPSHOT_VERIFIED
    assert result.integrity_check == ["ok"]
    assert any(check.name == "artifact_checksum" for check in verification.checks)


def test_corrupted_artifact_is_detected(tmp_path):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "snapshot.sqlite3"
    engine = _source_engine(source)
    service = DatabaseSnapshotService()
    service.create(engine=engine, destination=destination, offline_confirmed=True)
    destination.write_bytes(b"not a sqlite database")

    verification = service.verify(destination)
    assert verification.status == DATABASE_SNAPSHOT_INVALID


def test_changed_artifact_is_detected(tmp_path):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "snapshot.sqlite3"
    engine = _source_engine(source)
    service = DatabaseSnapshotService()
    service.create(engine=engine, destination=destination, offline_confirmed=True)
    with destination.open("ab") as handle:
        handle.write(b"changed")

    verification = service.verify(destination)
    assert verification.status == DATABASE_SNAPSHOT_INVALID
    assert any(
        check.name == "artifact_checksum" and check.status == "FAIL"
        for check in verification.checks
    )


def test_corrupted_metadata_sidecar_is_detected(tmp_path):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "snapshot.sqlite3"
    engine = _source_engine(source)
    service = DatabaseSnapshotService()
    service.create(engine=engine, destination=destination, offline_confirmed=True)
    metadata_path = destination.with_name(destination.name + ".manifest.json")
    metadata_path.write_text(
        metadata_path.read_text(encoding="utf-8") + " ", encoding="utf-8"
    )

    verification = service.verify(destination)
    assert verification.status == DATABASE_SNAPSHOT_INVALID
    assert any(
        check.name == "metadata_checksum" and check.status == "FAIL"
        for check in verification.checks
    )


def test_interrupted_creation_does_not_publish_artifact(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "snapshot.sqlite3"
    engine = _source_engine(source)

    def fail_backup(temp_path, _engine, *, overwrite=False):
        Path(temp_path).write_bytes(b"partial")
        raise RuntimeError("synthetic interruption")

    monkeypatch.setattr(
        "iso_assistant.services.database_backup_service.backup_sqlite_database",
        fail_backup,
    )

    with pytest.raises(RuntimeError):
        DatabaseSnapshotService().create(
            engine=engine,
            destination=destination,
            offline_confirmed=True,
        )

    assert not destination.exists()
    assert not list(tmp_path.glob(".snapshot.sqlite3.*.part"))


def test_publish_error_does_not_publish_artifact(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "snapshot.sqlite3"
    engine = _source_engine(source)

    def fail_link(_source, _destination):
        raise OSError("synthetic link failure")

    monkeypatch.setattr("os.link", fail_link)

    with pytest.raises(BackupPublishError):
        DatabaseSnapshotService().create(
            engine=engine,
            destination=destination,
            offline_confirmed=True,
        )

    assert not destination.exists()


def test_fsync_error_does_not_publish_artifact(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "snapshot.sqlite3"
    engine = _source_engine(source)

    def fail_fsync(_path):
        raise BackupPublishError("synthetic fsync failure")

    monkeypatch.setattr(
        "iso_assistant.services.database_backup_service._fsync_file",
        fail_fsync,
    )

    with pytest.raises(BackupPublishError):
        DatabaseSnapshotService().create(
            engine=engine,
            destination=destination,
            offline_confirmed=True,
        )

    assert not destination.exists()


def test_public_result_and_logs_do_not_leak_paths_or_secrets(tmp_path, caplog):
    secret = "SYNTHETIC_DB_BACKUP_SECRET_DO_NOT_LOG"
    source_dir = tmp_path / secret
    source_dir.mkdir()
    source = source_dir / "source.sqlite3"
    destination = tmp_path / "snapshot.sqlite3"
    engine = _source_engine(source)
    caplog.set_level(logging.INFO)

    result = DatabaseSnapshotService().create(
        engine=engine,
        destination=destination,
        offline_confirmed=True,
    )

    rendered = result.model_dump_json() + caplog.text + _metadata(destination).__str__()
    assert secret not in rendered
    assert str(source) not in rendered
    assert str(destination) not in rendered


def test_verification_does_not_modify_artifact(tmp_path):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "snapshot.sqlite3"
    engine = _source_engine(source)
    service = DatabaseSnapshotService()
    service.create(engine=engine, destination=destination, offline_confirmed=True)
    before = destination.read_bytes()

    service.verify(destination)

    assert destination.read_bytes() == before


def test_missing_parent_directory_is_rejected(tmp_path):
    source = tmp_path / "source.sqlite3"
    engine = _source_engine(source)

    with pytest.raises(BackupPathError):
        DatabaseSnapshotService().create(
            engine=engine,
            destination=tmp_path / "missing" / "snapshot.sqlite3",
            offline_confirmed=True,
        )


def test_snapshot_does_not_call_init_db(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "snapshot.sqlite3"
    engine = _source_engine(source)

    def fail_init_db():
        raise AssertionError("snapshot creation must not initialize the database")

    monkeypatch.setattr("iso_assistant.db.connection.init_db", fail_init_db)

    result = DatabaseSnapshotService().create(
        engine=engine,
        destination=destination,
        offline_confirmed=True,
    )

    assert result.status == DATABASE_SNAPSHOT_VERIFIED
```
