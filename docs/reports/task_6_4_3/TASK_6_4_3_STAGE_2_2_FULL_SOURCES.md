# TASK 6.4.3 Stage 2.2 Full Sources

Date: 2026-11-27  
Repository: `C:\projects\backup\1511\AI-ISO27001`

This appendix contains the complete Stage 2.2 source and focused test files.

## `src/iso_assistant/services/database_backup_service.py`

```text
"""Verified SQLite database snapshots with directory-atomic publication.

This module creates a DB-only snapshot. It does not create a full Backup Set,
does not back up files, and does not restore anything. The offline precondition
is an operator confirmation, not technical proof that no other process is
running.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import tempfile
import uuid
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
)
from sqlalchemy import text
from sqlalchemy.engine import Engine

from iso_assistant.db.connection import backup_sqlite_database
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

FORMAT_VERSION = 2
DATABASE_SNAPSHOT_VERIFIED = "database_snapshot_verified"
DATABASE_SNAPSHOT_INVALID = "database_snapshot_invalid"
ARTIFACT_NAME = "database.sqlite3"
METADATA_NAME = "manifest.json"
SIDECAR_NAME = "manifest.json.sha256"
_ALLOWED_ENTRIES = frozenset({ARTIFACT_NAME, METADATA_NAME, SIDECAR_NAME})
_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")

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

    model_config = ConfigDict(frozen=True, extra="forbid")

    format_version: StrictInt
    backup_artifact_id: StrictStr
    created_at: AwareDatetime
    app_version: StrictStr
    database_type: StrictStr
    schema_fingerprint: StrictStr
    wal_mode: StrictStr
    artifact_name: StrictStr
    size_bytes: StrictInt
    sha256: StrictStr
    integrity_check: list[StrictStr]
    status: StrictStr
    offline_confirmed: StrictBool
    checks: list[StrictStr] = Field(default_factory=list)


class DatabaseSnapshotResult(BaseModel):
    """Public result for a successful DB snapshot creation."""

    model_config = ConfigDict(frozen=True)

    backup_artifact_id: str
    snapshot_name: str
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


def _normalize_type(value: Any) -> str:
    return " ".join(str(value).strip().upper().split())


def _normalize_fk_action(value: Any) -> str:
    normalized = str(value or "").strip().upper()
    return normalized or "NO ACTION"


def _orm_schema_payload() -> list[dict[str, Any]]:
    from iso_assistant.db import models  # noqa: F401
    from iso_assistant.db.connection import Base

    payload: list[dict[str, Any]] = []
    for table in sorted(Base.metadata.tables.values(), key=lambda item: item.name):
        if table.name.startswith("sqlite_"):
            continue
        columns: list[dict[str, Any]] = []
        for column in sorted(table.columns, key=lambda item: item.name):
            foreign_keys = []
            for foreign_key in sorted(
                column.foreign_keys,
                key=lambda item: item.target_fullname,
            ):
                target = foreign_key.target_fullname
                if "." in target:
                    target_table, target_column = target.rsplit(".", 1)
                else:
                    target_table, target_column = target, None
                foreign_keys.append(
                    {
                        "target_table": target_table,
                        "target_column": target_column,
                        "on_delete": _normalize_fk_action(foreign_key.ondelete),
                        "on_update": _normalize_fk_action(foreign_key.onupdate),
                    }
                )
            columns.append(
                {
                    "name": column.name,
                    "type": _normalize_type(str(column.type)),
                    "nullable": bool(column.nullable),
                    "primary_key": bool(column.primary_key),
                    "foreign_keys": foreign_keys,
                }
            )
        payload.append({"name": table.name, "columns": columns})
    return payload


def _sqlite_schema_payload(path: Path) -> list[dict[str, Any]]:
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30)
    try:
        table_rows = connection.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
        payload: list[dict[str, Any]] = []
        for (table_name,) in table_rows:
            quoted = table_name.replace('"', '""')
            info_rows = connection.execute(f'PRAGMA table_info("{quoted}")').fetchall()
            columns = [
                {
                    "name": str(row[1]),
                    "type": _normalize_type(row[2]),
                    "nullable": not bool(row[3]),
                    "primary_key": bool(row[5]),
                    "foreign_keys": [],
                }
                for row in sorted(info_rows, key=lambda item: item[1])
            ]
            fk_rows = connection.execute(
                f'PRAGMA foreign_key_list("{quoted}")'
            ).fetchall()
            foreign_keys: dict[str, list[dict[str, Any]]] = {}
            for row in fk_rows:
                from_column = str(row[3])
                foreign_keys.setdefault(from_column, []).append(
                    {
                        "target_table": str(row[2]),
                        "target_column": str(row[4]) if row[4] is not None else None,
                        "on_delete": _normalize_fk_action(row[6]),
                        "on_update": _normalize_fk_action(row[5]),
                    }
                )
            for column in columns:
                column["foreign_keys"] = sorted(
                    foreign_keys.get(column["name"], []),
                    key=lambda item: json.dumps(item, sort_keys=True),
                )
            payload.append({"name": table_name, "columns": columns})
        return payload
    except Exception as exc:
        raise BackupIntegrityError("Could not read the snapshot schema.") from exc
    finally:
        connection.close()


def _schema_payload_fingerprint(payload: list[dict[str, Any]]) -> str:
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return _sha256_bytes(encoded)


def _schema_fingerprint() -> str:
    return _schema_payload_fingerprint(_orm_schema_payload())


def _snapshot_schema_fingerprint(path: Path) -> str:
    return _schema_payload_fingerprint(_sqlite_schema_payload(path))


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


def _finalize_snapshot_file(path: Path) -> None:
    """Checkpoint and close the temporary snapshot so it is a standalone file."""

    try:
        connection = sqlite3.connect(path, timeout=30)
        try:
            checkpoint = connection.execute(
                "PRAGMA wal_checkpoint(TRUNCATE)"
            ).fetchone()
            if not checkpoint or checkpoint[0] != 0 or checkpoint[1] != 0:
                raise BackupIntegrityError("SQLite checkpoint did not complete.")
            mode = connection.execute("PRAGMA journal_mode=DELETE").fetchone()
            if not mode or str(mode[0]).lower() != "delete":
                raise BackupIntegrityError("SQLite journal mode was not changed.")
        finally:
            connection.close()
    except BackupIntegrityError:
        raise
    except Exception as exc:
        raise BackupIntegrityError("Could not finalize the database snapshot.") from exc

    for suffix in ("-wal", "-shm"):
        sidecar = path.with_name(path.name + suffix)
        if sidecar.exists():
            raise BackupIntegrityError("Snapshot sidecars remain after finalization.")


def _fsync_file(path: Path) -> None:
    try:
        with path.open("rb+") as handle:
            os.fsync(handle.fileno())
    except OSError as exc:
        raise BackupPublishError("Could not fsync the database snapshot.") from exc


def _fsync_directory(path: Path) -> None:
    try:
        descriptor = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(descriptor)
    except OSError:
        logger.warning("Directory fsync is not supported on this platform.")
    finally:
        os.close(descriptor)


def _write_bytes_fsync(path: Path, data: bytes) -> None:
    try:
        with path.open("xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    except OSError as exc:
        raise BackupPublishError("Could not write snapshot metadata.") from exc


def _rename_no_overwrite(source: Path, destination: Path) -> None:
    if destination.exists():
        raise BackupPublishError("The destination snapshot already exists.")
    try:
        os.rename(source, destination)
    except FileExistsError as exc:
        raise BackupPublishError("The destination snapshot already exists.") from exc
    except OSError as exc:
        raise BackupPublishError("Could not atomically publish the snapshot.") from exc


def _cleanup_directory(path: Path) -> None:
    try:
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
    except OSError:
        logger.warning("A temporary snapshot directory could not be removed.")


def _lstat_regular_file(path: Path) -> bool:
    try:
        mode = os.lstat(path).st_mode
    except OSError:
        return False
    return stat.S_ISREG(mode) and not stat.S_ISLNK(mode)


def _lstat_directory(path: Path) -> bool:
    try:
        mode = os.lstat(path).st_mode
    except OSError:
        return False
    return stat.S_ISDIR(mode) and not stat.S_ISLNK(mode)


def _is_safe_basename(name: str) -> bool:
    if not name or name in {".", ".."}:
        return False
    if "/" in name or "\\" in name:
        return False
    try:
        path = Path(name)
    except (TypeError, ValueError):
        return False
    return not path.is_absolute() and path.name == name


def _metadata_bytes(metadata: DatabaseSnapshotMetadata) -> bytes:
    return json.dumps(
        metadata.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


class DatabaseSnapshotService:
    """Create and verify DB-only SQLite snapshots."""

    def create(
        self,
        *,
        engine: Engine,
        destination: Path,
        offline_confirmed: bool,
    ) -> DatabaseSnapshotResult:
        """Create a verified DB snapshot directory without modifying the source."""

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
            raise BackupPublishError("The destination snapshot already exists.")

        artifact_id = str(uuid.uuid4())
        wal_mode = _wal_mode(engine)
        schema_fingerprint = _schema_fingerprint()
        try:
            temp_dir = Path(
                tempfile.mkdtemp(
                    dir=destination.parent,
                    prefix=f".{destination.name}.",
                    suffix=".part",
                )
            )
        except OSError as exc:
            raise BackupPublishError(
                "Could not create a temporary snapshot directory."
            ) from exc
        published = False
        try:
            artifact_path = temp_dir / ARTIFACT_NAME
            metadata_path = temp_dir / METADATA_NAME
            sidecar_path = temp_dir / SIDECAR_NAME

            backup_sqlite_database(artifact_path, engine, overwrite=False)
            _finalize_snapshot_file(artifact_path)
            _fsync_file(artifact_path)
            integrity = _integrity_check(artifact_path)
            checksum = _sha256_file(artifact_path)
            size_bytes = artifact_path.stat().st_size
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
                artifact_name=ARTIFACT_NAME,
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
            _write_bytes_fsync(metadata_path, metadata_data)
            _write_bytes_fsync(sidecar_path, sidecar_data)
            _fsync_directory(temp_dir)

            preflight = self.verify(temp_dir)
            if preflight.status != DATABASE_SNAPSHOT_VERIFIED:
                raise BackupIntegrityError("Pre-publication verification failed.")

            _rename_no_overwrite(temp_dir, destination)
            published = True
            _fsync_directory(destination.parent)

            postflight = self.verify(destination)
            if postflight.status != DATABASE_SNAPSHOT_VERIFIED:
                raise BackupIntegrityError("Post-publication verification failed.")
        except Exception as exc:
            if published:
                _cleanup_directory(destination)
            _cleanup_directory(temp_dir)
            if isinstance(exc, DatabaseBackupError):
                raise
            raise BackupPublishError("Snapshot creation failed.") from exc

        logger.info(
            "Database snapshot created backup_artifact_id=%s status=%s",
            artifact_id,
            DATABASE_SNAPSHOT_VERIFIED,
        )
        return DatabaseSnapshotResult(
            backup_artifact_id=artifact_id,
            snapshot_name=destination.name,
            artifact_name=ARTIFACT_NAME,
            metadata_name=METADATA_NAME,
            size_bytes=size_bytes,
            sha256=checksum,
            integrity_check=integrity,
            status=DATABASE_SNAPSHOT_VERIFIED,
            checks=list(metadata.checks),
        )

    def verify(self, snapshot_dir: Path) -> DatabaseSnapshotVerificationResult:
        """Verify a DB snapshot directory without restoring or writing to it."""

        snapshot_dir = snapshot_dir.expanduser()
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

        if not _lstat_directory(snapshot_dir):
            add(
                "snapshot_regular_directory",
                False,
                "Snapshot path is not a regular non-symlink directory.",
            )
            return self._invalid(artifact_id, checks, warnings)
        add(
            "snapshot_regular_directory",
            True,
            "Snapshot path is a regular directory.",
        )
        try:
            entries = {entry.name for entry in snapshot_dir.iterdir()}
        except OSError:
            add("snapshot_readable", False, "Snapshot directory is not readable.")
            return self._invalid(artifact_id, checks, warnings)

        missing = _ALLOWED_ENTRIES - entries
        extra = entries - _ALLOWED_ENTRIES
        add(
            "snapshot_components",
            not missing and not extra,
            "Snapshot contains exactly the required components.",
        )
        if missing:
            warnings.append("missing_components")
        if extra:
            warnings.append("unexpected_components")
        if missing or extra:
            return self._invalid(artifact_id, checks, warnings)

        artifact_path = snapshot_dir / ARTIFACT_NAME
        metadata_path = snapshot_dir / METADATA_NAME
        sidecar_path = snapshot_dir / SIDECAR_NAME

        for label, path in (
            ("artifact", artifact_path),
            ("metadata", metadata_path),
            ("sidecar", sidecar_path),
        ):
            is_regular = _lstat_regular_file(path)
            add(
                f"{label}_regular_file",
                is_regular,
                f"{label} is a regular non-symlink file.",
            )
            if not is_regular:
                return self._invalid(artifact_id, checks, warnings)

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
        except (OSError, UnicodeError):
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

        add(
            "format_version",
            metadata.format_version == FORMAT_VERSION,
            "Metadata format version is supported.",
        )
        add(
            "database_type",
            metadata.database_type.lower() == "sqlite",
            "Metadata describes a SQLite database.",
        )
        add(
            "metadata_status",
            metadata.status == DATABASE_SNAPSHOT_VERIFIED,
            "Metadata describes a verified DB snapshot.",
        )
        add(
            "offline_confirmed",
            metadata.offline_confirmed is True,
            "Metadata records operator offline confirmation.",
        )
        add(
            "artifact_name",
            metadata.artifact_name == ARTIFACT_NAME
            and _is_safe_basename(metadata.artifact_name),
            "Metadata artifact name is the expected safe basename.",
        )
        add(
            "artifact_size",
            metadata.size_bytes > 0,
            "Metadata artifact size is positive.",
        )
        add(
            "artifact_sha256_format",
            bool(_SHA256_PATTERN.fullmatch(metadata.sha256)),
            "Metadata SHA-256 has the expected representation.",
        )
        add(
            "integrity_metadata",
            metadata.integrity_check == ["ok"],
            "Metadata records a successful SQLite integrity result.",
        )

        try:
            size_bytes = artifact_path.stat().st_size
            add("artifact_nonempty", size_bytes > 0, "Artifact is not empty.")
            add(
                "artifact_size_matches",
                size_bytes == metadata.size_bytes,
                "Artifact size matches metadata.",
            )
            actual_checksum = _sha256_file(artifact_path)
            add(
                "artifact_checksum",
                actual_checksum == metadata.sha256,
                "Artifact checksum matches metadata.",
            )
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

        try:
            actual_schema = _snapshot_schema_fingerprint(artifact_path)
            add(
                "schema_matches_application",
                actual_schema == _schema_fingerprint(),
                "Snapshot schema matches the current application schema.",
            )
            add(
                "schema_fingerprint_metadata",
                metadata.schema_fingerprint == _schema_fingerprint(),
                "Metadata schema fingerprint matches the current application schema.",
            )
        except DatabaseBackupError:
            add(
                "schema_matches_application",
                False,
                "Snapshot schema could not be read.",
            )
            add("schema_fingerprint_metadata", False, "Snapshot schema is unavailable.")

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
    "ARTIFACT_NAME",
    "DATABASE_SNAPSHOT_INVALID",
    "DATABASE_SNAPSHOT_VERIFIED",
    "FORMAT_VERSION",
    "METADATA_NAME",
    "SIDECAR_NAME",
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

```text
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
        "ALTER TABLE projects DROP COLUMN name",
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

```
