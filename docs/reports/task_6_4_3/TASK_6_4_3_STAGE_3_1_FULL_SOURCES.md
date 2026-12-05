# TASK 6.4.3 Stage 3.1 Full Sources

Date: 2026-11-27  
Repository: `C:\projects\backup\1511\AI-ISO27001`

This appendix contains complete Stage 3.1 source, tests, and documentation changes.

## Appendix 1: Source — `src/iso_assistant/services/backup_set_service.py`

```text
"""Verified directory-based Backup Sets for SQLite data and local files.

This module creates DB-only snapshots plus uploaded documents and exported report
artifacts. It does not implement restore, retention, scheduling, CLI, or RBAC.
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
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path, PurePosixPath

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

from iso_assistant.config import settings
from iso_assistant.services.database_backup_service import (
    ARTIFACT_NAME as SNAPSHOT_ARTIFACT_NAME,
)
from iso_assistant.services.database_backup_service import (
    DATABASE_SNAPSHOT_VERIFIED,
    DatabaseSnapshotMetadata,
    DatabaseSnapshotService,
    DatabaseSnapshotVerificationResult,
    VerificationCheck,
)
from iso_assistant.services.database_backup_service import (
    METADATA_NAME as SNAPSHOT_METADATA_NAME,
)
from iso_assistant.services.database_backup_service import (
    SIDECAR_NAME as SNAPSHOT_SIDECAR_NAME,
)
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

BACKUP_SET_FORMAT_VERSION = 1
BACKUP_SET_VERIFIED = "backup_set_verified"
BACKUP_SET_INCOMPLETE = "backup_set_incomplete"
BACKUP_SET_INVALID = "backup_set_invalid"

DATABASE_DIR_NAME = "database"
FILES_DIR_NAME = "files"
UPLOADS_DIR_NAME = "uploads"
EXPORTS_DIR_NAME = "exports"
MANIFEST_NAME = "manifest.json"
SIDECAR_NAME = "manifest.json.sha256"

_ALLOWED_TOP_LEVEL = frozenset(
    {DATABASE_DIR_NAME, FILES_DIR_NAME, MANIFEST_NAME, SIDECAR_NAME}
)
_ALLOWED_FILES_ENTRIES = frozenset({UPLOADS_DIR_NAME, EXPORTS_DIR_NAME})
_TEMP_SUFFIXES = (".part", ".tmp", ".temp", ".swp", ".swx", "~")
_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
_OPEN_BINARY = getattr(os, "O_BINARY", 0)
_OPEN_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_SOURCE_OPEN_FLAGS = os.O_RDONLY | _OPEN_BINARY | _OPEN_NOFOLLOW
_DESTINATION_OPEN_FLAGS = (
    os.O_WRONLY | os.O_CREAT | os.O_EXCL | _OPEN_BINARY | _OPEN_NOFOLLOW
)


class BackupSetError(Exception):
    """Base error for safe Backup Set failures."""


class BackupSetPathError(BackupSetError):
    """Raised for unsafe or invalid Backup Set paths."""


class BackupSetIncompleteError(BackupSetError):
    """Raised when a referenced source file is missing or unsafe."""


class BackupSetIntegrityError(BackupSetError):
    """Raised when source or copied content fails integrity checks."""


class BackupSetPublishError(BackupSetError):
    """Raised when a Backup Set cannot be published atomically."""


class BackupSetFileEntry(BaseModel):
    """One copied file in a Backup Set manifest."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    relative_path: StrictStr
    category: StrictStr
    source_role: StrictStr
    size_bytes: StrictInt
    sha256: StrictStr
    referenced: StrictBool
    inventory_status: StrictStr
    verification_status: StrictStr


class BackupSetMissingReference(BaseModel):
    """A database reference that could not be resolved to a safe source file."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    category: StrictStr
    record_type: StrictStr
    record_id: StrictStr
    reason: StrictStr


class BackupSetDatabaseSnapshot(BaseModel):
    """Embedded DB snapshot metadata for a Backup Set."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    directory: StrictStr
    artifact_name: StrictStr
    metadata_name: StrictStr
    sidecar_name: StrictStr
    size_bytes: StrictInt
    sha256: StrictStr
    schema_fingerprint: StrictStr
    status: StrictStr


class BackupSetManifest(BaseModel):
    """Versioned manifest for one complete Backup Set."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    format_version: StrictInt
    backup_set_id: StrictStr
    created_at: AwareDatetime
    app_version: StrictStr
    database_type: StrictStr
    database_snapshot: BackupSetDatabaseSnapshot
    schema_fingerprint: StrictStr
    status: StrictStr
    offline_confirmed: StrictBool
    file_count: StrictInt
    total_size_bytes: StrictInt
    files: list[BackupSetFileEntry]
    missing_referenced: list[BackupSetMissingReference] = Field(default_factory=list)


class BackupSetResult(BaseModel):
    """Public result for a successful Backup Set creation."""

    model_config = ConfigDict(frozen=True)

    backup_set_id: str
    backup_set_name: str
    status: str
    file_count: int
    total_size_bytes: int
    database_snapshot_status: str
    checks: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class BackupSetVerificationResult(BaseModel):
    """Structured read-only Backup Set verification result."""

    model_config = ConfigDict(frozen=True)

    backup_set_id: str | None
    status: str
    checks: list[VerificationCheck] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


@dataclass(frozen=True)
class InventoriedFile:
    """Internal inventory entry with its absolute source path."""

    relative_path: str
    category: str
    source_path: Path
    size_bytes: int
    sha256: str
    referenced: bool


@dataclass(frozen=True)
class InventoriedReference:
    """Internal database file reference used for snapshot consistency checks."""

    category: str
    record_type: str
    record_id: str
    raw_path: str | None


@dataclass(frozen=True)
class BackupSetInventory:
    """Result of source-file and database-reference inventory."""

    files: tuple[InventoriedFile, ...]
    missing_referenced: tuple[BackupSetMissingReference, ...]
    references: tuple[InventoriedReference, ...] = ()

    @property
    def total_size_bytes(self) -> int:
        return sum(item.size_bytes for item in self.files)


def _open_regular_file(path: Path, flags: int) -> int:
    """Open a file without following a final symlink where the platform supports it."""

    descriptor = os.open(path, flags)
    try:
        mode = os.fstat(descriptor).st_mode
        if not stat.S_ISREG(mode) or stat.S_ISLNK(mode):
            raise BackupSetIntegrityError("A file is not a regular non-symlink file.")
        return descriptor
    except Exception:
        os.close(descriptor)
        raise


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        descriptor = _open_regular_file(path, _SOURCE_OPEN_FLAGS)
    except OSError as exc:
        raise BackupSetIntegrityError("A file could not be opened safely.") from exc
    with os.fdopen(descriptor, "rb") as handle:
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


def _is_temp_name(name: str) -> bool:
    lowered = name.lower()
    return lowered.endswith(_TEMP_SUFFIXES)


def _safe_relative_path(value: str) -> bool:
    if not value or "\\" in value or ":" in value:
        return False
    path = PurePosixPath(value)
    if path.is_absolute():
        return False
    parts = path.parts
    if not parts or any(part in {"", ".", ".."} for part in parts):
        return False
    return not value.startswith(("/", "\\"))


def _relative_path(root: Path, path: Path) -> str:
    relative = path.relative_to(root).as_posix()
    if not _safe_relative_path(relative):
        raise BackupSetPathError("A source file path is not safe.")
    return relative


def _path_is_symlink_or_reparse(path: Path) -> bool:
    try:
        mode = os.lstat(path).st_mode
    except OSError:
        return False
    if stat.S_ISLNK(mode):
        return True
    is_junction = getattr(os.path, "isjunction", None)
    if is_junction is not None:
        try:
            return bool(is_junction(path))
        except OSError:
            return False
    return False


def _has_unsafe_parent(path: Path) -> bool:
    absolute = Path(os.path.abspath(path))
    for parent in absolute.parents:
        if _path_is_symlink_or_reparse(parent):
            return True
    return False


def _path_key(path: Path) -> str:
    return os.path.normcase(os.path.abspath(path))


def _paths_overlap(first: Path, second: Path) -> bool:
    first_key = _path_key(first)
    second_key = _path_key(second)
    try:
        common = os.path.commonpath([first_key, second_key])
    except ValueError:
        return False
    return common in {first_key, second_key}


def _resolve_root(path: Path, label: str) -> Path:
    absolute = Path(os.path.abspath(path.expanduser()))
    if _path_is_symlink_or_reparse(absolute):
        raise BackupSetPathError(f"The {label} root is a symlink or reparse point.")
    if _has_unsafe_parent(absolute):
        raise BackupSetPathError(
            f"The {label} root has a symlink or reparse-point parent."
        )
    if not _lstat_directory(absolute):
        raise BackupSetPathError(f"The {label} root is not a regular directory.")
    try:
        with os.scandir(absolute) as entries:
            next(entries, None)
    except OSError as exc:
        raise BackupSetPathError(f"The {label} root is not readable.") from exc
    return absolute.resolve(strict=False)


def _walk_source_files(root: Path) -> list[tuple[str, Path]]:
    results: list[tuple[str, Path]] = []
    stack = [root]
    while stack:
        directory = stack.pop()
        try:
            entries = list(os.scandir(directory))
        except OSError as exc:
            raise BackupSetPathError("A source directory is not readable.") from exc
        for entry in entries:
            if _is_temp_name(entry.name):
                continue
            path = Path(entry.path)
            try:
                mode = os.lstat(path).st_mode
            except OSError as exc:
                raise BackupSetPathError(
                    "A source entry could not be inspected."
                ) from exc
            if stat.S_ISLNK(mode):
                raise BackupSetPathError(
                    "A symlink in the source roots is not supported."
                )
            if stat.S_ISDIR(mode):
                stack.append(path)
                continue
            if not stat.S_ISREG(mode):
                raise BackupSetPathError("A non-regular source file is not supported.")
            results.append((_relative_path(root, path), path))
    results.sort(key=lambda item: item[0])
    return results


def _read_snapshot_metadata(snapshot_dir: Path) -> DatabaseSnapshotMetadata:
    path = snapshot_dir / SNAPSHOT_METADATA_NAME
    try:
        return DatabaseSnapshotMetadata.model_validate_json(path.read_bytes())
    except Exception as exc:
        raise BackupSetIntegrityError(
            "The embedded database snapshot metadata is invalid."
        ) from exc


def _snapshot_references(
    snapshot_path: Path,
) -> list[tuple[str, str, str, str | None]]:
    try:
        connection = sqlite3.connect(
            f"file:{snapshot_path}?mode=ro", uri=True, timeout=30
        )
        try:
            document_rows = connection.execute(
                "SELECT id, stored_path FROM documents"
            ).fetchall()
            export_rows = connection.execute(
                "SELECT id, storage_path FROM assessment_report_exports"
            ).fetchall()
        finally:
            connection.close()
    except Exception as exc:
        raise BackupSetIntegrityError(
            "The embedded database snapshot references could not be read."
        ) from exc

    references: list[tuple[str, str, str, str | None]] = []
    for row in document_rows:
        references.append((UPLOADS_DIR_NAME, "document", str(row[0]), row[1]))
    for row in export_rows:
        references.append(
            (EXPORTS_DIR_NAME, "assessment_report_export", str(row[0]), row[1])
        )
    return references


def _manifest_bytes(manifest: BackupSetManifest) -> bytes:
    return json.dumps(
        manifest.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _write_bytes_fsync(path: Path, data: bytes) -> None:
    try:
        with path.open("xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    except OSError as exc:
        raise BackupSetPublishError("Could not write Backup Set metadata.") from exc


def _fsync_file(path: Path) -> None:
    try:
        descriptor = _open_regular_file(path, os.O_RDWR | _OPEN_BINARY | _OPEN_NOFOLLOW)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise BackupSetPublishError("Could not fsync a Backup Set file.") from exc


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


def _rename_no_overwrite(source: Path, destination: Path) -> None:
    if destination.exists():
        raise BackupSetPublishError("The destination Backup Set already exists.")
    try:
        os.rename(source, destination)
    except FileExistsError as exc:
        raise BackupSetPublishError(
            "The destination Backup Set already exists."
        ) from exc
    except OSError as exc:
        raise BackupSetPublishError(
            "Could not atomically publish the Backup Set."
        ) from exc


def _cleanup_directory(path: Path) -> None:
    try:
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
    except OSError:
        logger.warning("A temporary Backup Set directory could not be removed.")


def _cleanup_owned_destination(path: Path, expected_id: str) -> None:
    manifest_path = path / MANIFEST_NAME
    try:
        manifest = BackupSetManifest.model_validate_json(manifest_path.read_bytes())
    except Exception:  # noqa: BLE001 - cleanup must not delete an unverified directory
        logger.warning("A published Backup Set could not be identified for cleanup.")
        return
    if manifest.backup_set_id != expected_id:
        logger.warning(
            "A published Backup Set identity did not match; cleanup skipped."
        )
        return
    _cleanup_directory(path)


def _copy_file_fsync(source: Path, destination: Path) -> None:
    if not _lstat_regular_file(source):
        raise BackupSetIntegrityError(
            "A source file is not a regular non-symlink file."
        )
    source_fd: int | None = None
    try:
        source_fd = _open_regular_file(source, _SOURCE_OPEN_FLAGS)
        destination_fd = _open_regular_file(destination, _DESTINATION_OPEN_FLAGS)
    except OSError as exc:
        if source_fd is not None:
            os.close(source_fd)
        raise BackupSetIntegrityError(
            "A source file could not be opened safely."
        ) from exc
    except Exception:
        if source_fd is not None:
            os.close(source_fd)
        raise
    try:
        with os.fdopen(source_fd, "rb") as src, os.fdopen(destination_fd, "wb") as dst:
            shutil.copyfileobj(src, dst, 1024 * 1024)
            dst.flush()
            os.fsync(dst.fileno())
    except OSError as exc:
        raise BackupSetIntegrityError("A source file could not be copied.") from exc


class BackupSetInventoryService:
    """Inventory source files and resolve database file references."""

    def __init__(self, upload_dir: Path, export_dir: Path) -> None:
        self.upload_dir = _resolve_root(upload_dir, "upload")
        self.export_dir = _resolve_root(export_dir, "export")

    def _roots(self) -> tuple[tuple[str, Path], ...]:
        return (
            (UPLOADS_DIR_NAME, self.upload_dir),
            (EXPORTS_DIR_NAME, self.export_dir),
        )

    @staticmethod
    def _resolve_reference(root: Path, raw: str | None) -> str | None:
        if raw is None or not raw.strip():
            return None
        candidate = Path(raw).expanduser()
        if not candidate.is_absolute():
            candidate = root / candidate
        try:
            resolved = candidate.resolve(strict=False)
        except (OSError, RuntimeError):
            return None
        if candidate != resolved or not resolved.is_relative_to(root):
            return None
        if not _lstat_regular_file(resolved):
            return None
        return resolved.relative_to(root).as_posix()

    def _database_references(
        self, engine: Engine
    ) -> list[tuple[str, str, str, str | None]]:
        references: list[tuple[str, str, str, str | None]] = []
        with engine.connect() as connection:
            document_rows = connection.execute(
                text("SELECT id, stored_path FROM documents")
            ).fetchall()
            export_rows = connection.execute(
                text("SELECT id, storage_path FROM assessment_report_exports")
            ).fetchall()
        for row in document_rows:
            mapping = row._mapping
            references.append(
                (
                    UPLOADS_DIR_NAME,
                    "document",
                    str(mapping["id"]),
                    mapping["stored_path"],
                )
            )
        for row in export_rows:
            mapping = row._mapping
            references.append(
                (
                    EXPORTS_DIR_NAME,
                    "assessment_report_export",
                    str(mapping["id"]),
                    mapping["storage_path"],
                )
            )
        return references

    def build(self, engine: Engine) -> BackupSetInventory:
        files: dict[str, InventoriedFile] = {}
        for category, root in self._roots():
            for root_relative_path, source_path in _walk_source_files(root):
                relative_path = f"{category}/{root_relative_path}"
                if relative_path in files:
                    raise BackupSetPathError(
                        "A duplicate relative file path was found."
                    )
                size_bytes = source_path.stat().st_size
                files[relative_path] = InventoriedFile(
                    relative_path=relative_path,
                    category=category,
                    source_path=source_path,
                    size_bytes=size_bytes,
                    sha256=_sha256_file(source_path),
                    referenced=False,
                )

        referenced_paths: set[str] = set()
        missing: list[BackupSetMissingReference] = []
        references: list[InventoriedReference] = []
        for category, record_type, record_id, raw_path in self._database_references(
            engine
        ):
            references.append(
                InventoriedReference(
                    category=category,
                    record_type=record_type,
                    record_id=record_id,
                    raw_path=raw_path,
                )
            )
            root_relative_path = self._resolve_reference(
                self.upload_dir if category == UPLOADS_DIR_NAME else self.export_dir,
                raw_path,
            )
            relative_path = (
                f"{category}/{root_relative_path}"
                if root_relative_path is not None
                else None
            )
            if relative_path is None or relative_path not in files:
                reason = (
                    "missing_or_unsafe" if relative_path is None else "not_inventoried"
                )
                missing.append(
                    BackupSetMissingReference(
                        category=category,
                        record_type=record_type,
                        record_id=record_id,
                        reason=reason,
                    )
                )
                continue
            referenced_paths.add(relative_path)

        updated: list[InventoriedFile] = []
        for relative_path, item in files.items():
            referenced = relative_path in referenced_paths
            updated.append(
                InventoriedFile(
                    relative_path=item.relative_path,
                    category=item.category,
                    source_path=item.source_path,
                    size_bytes=item.size_bytes,
                    sha256=item.sha256,
                    referenced=referenced,
                )
            )
        updated.sort(key=lambda item: item.relative_path)
        missing.sort(key=lambda item: (item.category, item.record_type, item.record_id))
        references.sort(
            key=lambda item: (
                item.category,
                item.record_type,
                item.record_id,
                item.raw_path or "",
            )
        )
        return BackupSetInventory(
            files=tuple(updated),
            missing_referenced=tuple(missing),
            references=tuple(references),
        )


def _validate_destination(
    destination: Path, inventory_service: BackupSetInventoryService
) -> Path:
    absolute = Path(os.path.abspath(destination.expanduser()))
    if _path_is_symlink_or_reparse(absolute):
        raise BackupSetPathError("The destination is a symlink or reparse point.")
    if _has_unsafe_parent(absolute):
        raise BackupSetPathError(
            "The destination has a symlink or reparse-point parent."
        )
    if not absolute.parent.is_dir():
        raise BackupSetPathError("The destination parent directory does not exist.")
    for _category, root in inventory_service._roots():
        if _paths_overlap(absolute, root):
            raise BackupSetPathError("The destination overlaps a source storage root.")
    return absolute.resolve(strict=False)


class BackupSetService:
    """Create and verify complete directory-based Backup Sets."""

    def __init__(
        self,
        inventory_service: BackupSetInventoryService | None = None,
        snapshot_service: DatabaseSnapshotService | None = None,
    ) -> None:
        self.inventory_service = inventory_service
        self.snapshot_service = snapshot_service or DatabaseSnapshotService()

    def create(
        self,
        *,
        engine: Engine,
        destination: Path,
        offline_confirmed: bool,
        upload_dir: Path | None = None,
        export_dir: Path | None = None,
    ) -> BackupSetResult:
        """Create a verified Backup Set without modifying source data."""

        if not offline_confirmed:
            raise BackupSetPathError(
                "Offline operation must be confirmed by the operator."
            )

        source = engine.url.database
        if not source or engine.dialect.name != "sqlite" or source == ":memory:":
            raise BackupSetPathError(
                "Only file-backed SQLite Backup Sets are supported."
            )

        inventory_service = self.inventory_service or BackupSetInventoryService(
            upload_dir or settings.upload_dir,
            export_dir or settings.export_dir,
        )
        destination = _validate_destination(destination, inventory_service)
        if destination.exists():
            raise BackupSetPublishError("The destination Backup Set already exists.")

        inventory = inventory_service.build(engine)
        if inventory.missing_referenced:
            raise BackupSetIncompleteError(
                "The Backup Set is incomplete because a database file reference is missing."
            )

        backup_set_id = str(uuid.uuid4())
        try:
            temp_dir = Path(
                tempfile.mkdtemp(
                    dir=destination.parent,
                    prefix=f".{destination.name}.",
                    suffix=".part",
                )
            )
        except OSError as exc:
            raise BackupSetPublishError(
                "Could not create a temporary Backup Set directory."
            ) from exc

        published = False
        try:
            snapshot_dir = temp_dir / DATABASE_DIR_NAME
            self.snapshot_service.create(
                engine=engine,
                destination=snapshot_dir,
                offline_confirmed=True,
            )
            snapshot_metadata = _read_snapshot_metadata(snapshot_dir)
            if snapshot_metadata.status != DATABASE_SNAPSHOT_VERIFIED:
                raise BackupSetIntegrityError(
                    "The embedded database snapshot is not verified."
                )

            snapshot_references = _snapshot_references(
                snapshot_dir / SNAPSHOT_ARTIFACT_NAME
            )
            inventory_references = [
                (
                    item.category,
                    item.record_type,
                    item.record_id,
                    item.raw_path,
                )
                for item in inventory.references
            ]
            if sorted(
                snapshot_references,
                key=lambda item: (item[0], item[1], item[2], item[3] or ""),
            ) != sorted(
                inventory_references,
                key=lambda item: (item[0], item[1], item[2], item[3] or ""),
            ):
                raise BackupSetIntegrityError(
                    "The embedded snapshot references are inconsistent with inventory."
                )
            inventory_paths = {item.relative_path for item in inventory.files}
            for category, _record_type, _record_id, raw_path in snapshot_references:
                root = (
                    inventory_service.upload_dir
                    if category == UPLOADS_DIR_NAME
                    else inventory_service.export_dir
                )
                root_relative_path = inventory_service._resolve_reference(
                    root, raw_path
                )
                relative_path = (
                    f"{category}/{root_relative_path}"
                    if root_relative_path is not None
                    else None
                )
                if relative_path not in inventory_paths:
                    raise BackupSetIntegrityError(
                        "The embedded snapshot references an un-inventoried file."
                    )

            files_root = temp_dir / FILES_DIR_NAME
            for category in (UPLOADS_DIR_NAME, EXPORTS_DIR_NAME):
                (files_root / category).mkdir(parents=True, exist_ok=True)
            for item in inventory.files:
                destination_path = files_root / item.relative_path
                destination_path.parent.mkdir(parents=True, exist_ok=True)
                pre_copy_hash = _sha256_file(item.source_path)
                if pre_copy_hash != item.sha256:
                    raise BackupSetIntegrityError(
                        "A source file changed before copying."
                    )
                _copy_file_fsync(item.source_path, destination_path)
                copied_hash = _sha256_file(destination_path)
                post_copy_hash = _sha256_file(item.source_path)
                if copied_hash != item.sha256 or post_copy_hash != item.sha256:
                    raise BackupSetIntegrityError(
                        "A source file changed during copying."
                    )
                if destination_path.stat().st_size != item.size_bytes:
                    raise BackupSetIntegrityError(
                        "A copied file size does not match the source."
                    )
                _fsync_file(destination_path)
            _fsync_directory(files_root)

            file_entries = [
                BackupSetFileEntry(
                    relative_path=item.relative_path,
                    category=item.category,
                    source_role=item.category,
                    size_bytes=item.size_bytes,
                    sha256=item.sha256,
                    referenced=item.referenced,
                    inventory_status="referenced" if item.referenced else "orphan",
                    verification_status="verified",
                )
                for item in inventory.files
            ]
            total_size = snapshot_metadata.size_bytes + inventory.total_size_bytes
            manifest = BackupSetManifest(
                format_version=BACKUP_SET_FORMAT_VERSION,
                backup_set_id=backup_set_id,
                created_at=datetime.now(UTC),
                app_version=_app_version(),
                database_type="sqlite",
                database_snapshot=BackupSetDatabaseSnapshot(
                    directory=DATABASE_DIR_NAME,
                    artifact_name=SNAPSHOT_ARTIFACT_NAME,
                    metadata_name=SNAPSHOT_METADATA_NAME,
                    sidecar_name=SNAPSHOT_SIDECAR_NAME,
                    size_bytes=snapshot_metadata.size_bytes,
                    sha256=snapshot_metadata.sha256,
                    schema_fingerprint=snapshot_metadata.schema_fingerprint,
                    status=snapshot_metadata.status,
                ),
                schema_fingerprint=snapshot_metadata.schema_fingerprint,
                status=BACKUP_SET_VERIFIED,
                offline_confirmed=True,
                file_count=len(file_entries),
                total_size_bytes=total_size,
                files=file_entries,
                missing_referenced=[],
            )
            manifest_data = _manifest_bytes(manifest)
            sidecar_data = (_sha256_bytes(manifest_data) + "\n").encode("ascii")
            _write_bytes_fsync(temp_dir / MANIFEST_NAME, manifest_data)
            _write_bytes_fsync(temp_dir / SIDECAR_NAME, sidecar_data)
            _fsync_directory(temp_dir)

            preflight = BackupSetVerificationService().verify(temp_dir)
            if preflight.status != BACKUP_SET_VERIFIED:
                raise BackupSetIntegrityError(
                    "Pre-publication Backup Set verification failed."
                )

            _rename_no_overwrite(temp_dir, destination)
            published = True
            _fsync_directory(destination.parent)

            postflight = BackupSetVerificationService().verify(destination)
            if postflight.status != BACKUP_SET_VERIFIED:
                raise BackupSetIntegrityError(
                    "Post-publication Backup Set verification failed."
                )
        except Exception as exc:
            if published:
                _cleanup_owned_destination(destination, backup_set_id)
            _cleanup_directory(temp_dir)
            if isinstance(exc, BackupSetError):
                raise
            raise BackupSetPublishError("Backup Set creation failed.") from exc

        logger.info(
            "Backup set created backup_set_id=%s status=%s",
            backup_set_id,
            BACKUP_SET_VERIFIED,
        )
        return BackupSetResult(
            backup_set_id=backup_set_id,
            backup_set_name=destination.name,
            status=BACKUP_SET_VERIFIED,
            file_count=len(file_entries),
            total_size_bytes=total_size,
            database_snapshot_status=snapshot_metadata.status,
            checks=["database_snapshot", "file_inventory", "sha256", "atomic_publish"],
        )


class BackupSetVerificationService:
    """Read-only verification for complete Backup Sets."""

    def __init__(self, snapshot_service: DatabaseSnapshotService | None = None) -> None:
        self.snapshot_service = snapshot_service or DatabaseSnapshotService()

    @staticmethod
    def _invalid(
        backup_set_id: str | None,
        checks: list[VerificationCheck],
        warnings: list[str],
    ) -> BackupSetVerificationResult:
        return BackupSetVerificationResult(
            backup_set_id=backup_set_id,
            status=BACKUP_SET_INVALID,
            checks=checks,
            warnings=warnings,
        )

    @staticmethod
    def _walk_backup_files(files_root: Path) -> dict[str, Path]:
        results: dict[str, Path] = {}
        stack = [files_root]
        while stack:
            directory = stack.pop()
            try:
                entries = list(os.scandir(directory))
            except OSError:
                raise BackupSetPathError("The Backup Set file tree is not readable.")
            for entry in entries:
                if _is_temp_name(entry.name):
                    raise BackupSetPathError(
                        "A temporary file in the Backup Set is not allowed."
                    )
                path = Path(entry.path)
                try:
                    mode = os.lstat(path).st_mode
                except OSError as exc:
                    raise BackupSetPathError(
                        "A Backup Set entry could not be inspected."
                    ) from exc
                if stat.S_ISLNK(mode):
                    raise BackupSetPathError(
                        "A symlink in the Backup Set is not allowed."
                    )
                if stat.S_ISDIR(mode):
                    stack.append(path)
                    continue
                if not stat.S_ISREG(mode):
                    raise BackupSetPathError(
                        "A non-regular Backup Set file is not allowed."
                    )
                relative = _relative_path(files_root, path)
                if relative in results:
                    raise BackupSetPathError(
                        "A duplicate Backup Set file path was found."
                    )
                results[relative] = path
        return results

    def verify(self, backup_set_dir: Path) -> BackupSetVerificationResult:
        """Verify a Backup Set directory without writing to it."""

        backup_set_dir = backup_set_dir.expanduser()
        checks: list[VerificationCheck] = []
        warnings: list[str] = []
        backup_set_id: str | None = None

        def add(name: str, ok: bool, summary: str) -> None:
            checks.append(
                VerificationCheck(
                    name=name,
                    status="PASS" if ok else "FAIL",
                    summary=summary,
                )
            )

        if not _lstat_directory(backup_set_dir):
            add(
                "backup_set_regular_directory",
                False,
                "Backup Set is not a regular directory.",
            )
            return self._invalid(backup_set_id, checks, warnings)
        add("backup_set_regular_directory", True, "Backup Set is a regular directory.")

        try:
            entries = {entry.name for entry in backup_set_dir.iterdir()}
        except OSError:
            add("backup_set_readable", False, "Backup Set directory is not readable.")
            return self._invalid(backup_set_id, checks, warnings)
        missing = _ALLOWED_TOP_LEVEL - entries
        extra = entries - _ALLOWED_TOP_LEVEL
        add(
            "backup_set_components",
            not missing and not extra,
            "Backup Set contains exactly the required components.",
        )
        if missing:
            warnings.append("missing_components")
        if extra:
            warnings.append("unexpected_components")
        if missing or extra:
            return self._invalid(backup_set_id, checks, warnings)

        database_dir = backup_set_dir / DATABASE_DIR_NAME
        files_dir = backup_set_dir / FILES_DIR_NAME
        manifest_path = backup_set_dir / MANIFEST_NAME
        sidecar_path = backup_set_dir / SIDECAR_NAME

        for label, path in (
            ("database_directory", database_dir),
            ("files_directory", files_dir),
            ("manifest", manifest_path),
            ("sidecar", sidecar_path),
        ):
            is_regular = (
                _lstat_directory(path)
                if label.endswith("directory")
                else _lstat_regular_file(path)
            )
            add(
                f"{label}_regular",
                is_regular,
                f"{label} has the required non-symlink type.",
            )
            if not is_regular:
                return self._invalid(backup_set_id, checks, warnings)

        try:
            files_entries = {entry.name for entry in files_dir.iterdir()}
        except OSError:
            add("files_readable", False, "Backup Set file tree is not readable.")
            return self._invalid(backup_set_id, checks, warnings)
        files_missing = _ALLOWED_FILES_ENTRIES - files_entries
        files_extra = files_entries - _ALLOWED_FILES_ENTRIES
        add(
            "files_components",
            not files_missing and not files_extra,
            "Backup Set contains exactly the required file categories.",
        )
        if files_missing or files_extra:
            return self._invalid(backup_set_id, checks, warnings)
        for category in (UPLOADS_DIR_NAME, EXPORTS_DIR_NAME):
            category_dir = files_dir / category
            is_directory = _lstat_directory(category_dir)
            add(
                f"{category}_directory",
                is_directory,
                f"{category} is a regular directory.",
            )
            if not is_directory:
                return self._invalid(backup_set_id, checks, warnings)

        snapshot_result: DatabaseSnapshotVerificationResult = (
            self.snapshot_service.verify(database_dir)
        )
        add(
            "database_snapshot",
            snapshot_result.status == DATABASE_SNAPSHOT_VERIFIED,
            "Embedded database snapshot is verified.",
        )
        if snapshot_result.status != DATABASE_SNAPSHOT_VERIFIED:
            return self._invalid(backup_set_id, checks, warnings)

        try:
            snapshot_metadata = _read_snapshot_metadata(database_dir)
        except BackupSetIntegrityError:
            add(
                "database_snapshot_metadata",
                False,
                "Embedded snapshot metadata is invalid.",
            )
            return self._invalid(backup_set_id, checks, warnings)
        add("database_snapshot_metadata", True, "Embedded snapshot metadata is valid.")

        try:
            manifest_bytes = manifest_path.read_bytes()
            add("manifest_readable", True, "Manifest is readable.")
        except OSError:
            add("manifest_readable", False, "Manifest is not readable.")
            return self._invalid(backup_set_id, checks, warnings)

        try:
            sidecar = sidecar_path.read_text(encoding="ascii").strip()
            add(
                "manifest_checksum",
                sidecar == _sha256_bytes(manifest_bytes),
                "Manifest checksum matches the sidecar.",
            )
        except (OSError, UnicodeError):
            add(
                "manifest_checksum", False, "Manifest checksum sidecar is not readable."
            )
            return self._invalid(backup_set_id, checks, warnings)

        try:
            manifest = BackupSetManifest.model_validate_json(manifest_bytes)
            backup_set_id = manifest.backup_set_id
            add("manifest_supported", True, "Manifest format is supported.")
        except Exception:  # noqa: BLE001 - verification must return a result
            add("manifest_supported", False, "Manifest format is not supported.")
            return self._invalid(backup_set_id, checks, warnings)

        add(
            "manifest_status",
            manifest.status == BACKUP_SET_VERIFIED,
            "Manifest describes a complete verified Backup Set.",
        )
        add(
            "manifest_format",
            manifest.format_version == BACKUP_SET_FORMAT_VERSION
            and bool(manifest.backup_set_id),
            "Manifest format version and Backup Set ID are supported.",
        )
        add(
            "database_snapshot_layout",
            manifest.database_snapshot.directory == DATABASE_DIR_NAME
            and manifest.database_snapshot.artifact_name == SNAPSHOT_ARTIFACT_NAME
            and manifest.database_snapshot.metadata_name == SNAPSHOT_METADATA_NAME
            and manifest.database_snapshot.sidecar_name == SNAPSHOT_SIDECAR_NAME,
            "Manifest database snapshot layout is supported.",
        )
        add(
            "offline_confirmed",
            manifest.offline_confirmed is True,
            "Manifest records operator offline confirmation.",
        )
        add(
            "database_type",
            manifest.database_type.lower() == "sqlite",
            "Manifest describes a SQLite database.",
        )
        add(
            "schema_fingerprint",
            manifest.schema_fingerprint == snapshot_metadata.schema_fingerprint
            and manifest.database_snapshot.schema_fingerprint
            == snapshot_metadata.schema_fingerprint,
            "Manifest and snapshot schema fingerprints match.",
        )
        add(
            "database_snapshot_metadata_matches",
            manifest.database_snapshot.size_bytes == snapshot_metadata.size_bytes
            and manifest.database_snapshot.sha256 == snapshot_metadata.sha256
            and manifest.database_snapshot.status == snapshot_metadata.status,
            "Manifest database snapshot metadata matches the embedded snapshot.",
        )
        add(
            "missing_referenced",
            not manifest.missing_referenced,
            "Manifest has no missing database file references.",
        )
        if manifest.missing_referenced:
            return self._invalid(backup_set_id, checks, warnings)

        manifest_paths: set[str] = set()
        for item in manifest.files:
            if (
                not _safe_relative_path(item.relative_path)
                or item.relative_path in manifest_paths
            ):
                add(
                    "file_inventory",
                    False,
                    "Manifest file inventory contains an unsafe path.",
                )
                return self._invalid(backup_set_id, checks, warnings)
            manifest_paths.add(item.relative_path)
            expected_category = item.relative_path.split("/", 1)[0]
            if item.category != expected_category or item.source_role != item.category:
                add("file_inventory", False, "Manifest file category is inconsistent.")
                return self._invalid(backup_set_id, checks, warnings)
            expected_inventory_status = "referenced" if item.referenced else "orphan"
            if item.inventory_status != expected_inventory_status:
                add(
                    "file_inventory",
                    False,
                    "Manifest file reference status is inconsistent.",
                )
                return self._invalid(backup_set_id, checks, warnings)
        add("file_inventory", True, "Manifest file inventory is safe and unique.")

        try:
            actual_files = self._walk_backup_files(files_dir)
        except BackupSetPathError:
            add("file_tree", False, "Backup Set file tree contains an unsafe entry.")
            return self._invalid(backup_set_id, checks, warnings)
        add("file_tree", True, "Backup Set file tree contains only regular files.")
        if set(actual_files) != manifest_paths:
            add(
                "file_inventory_matches",
                False,
                "Manifest file inventory does not match the Backup Set contents.",
            )
            return self._invalid(backup_set_id, checks, warnings)
        add(
            "file_inventory_matches",
            True,
            "Manifest file inventory matches the Backup Set contents.",
        )

        for item in manifest.files:
            path = actual_files[item.relative_path]
            size_bytes = path.stat().st_size
            actual_hash = _sha256_file(path)
            if (
                not _SHA256_PATTERN.fullmatch(item.sha256)
                or size_bytes != item.size_bytes
                or actual_hash != item.sha256
                or item.verification_status != "verified"
            ):
                add(
                    "file_integrity",
                    False,
                    "A Backup Set file failed integrity verification.",
                )
                return self._invalid(backup_set_id, checks, warnings)
        add(
            "file_integrity",
            True,
            "Every Backup Set file matches its size and SHA-256.",
        )

        expected_total = snapshot_metadata.size_bytes + sum(
            item.size_bytes for item in manifest.files
        )
        add(
            "manifest_statistics",
            manifest.file_count == len(manifest.files)
            and manifest.total_size_bytes == expected_total,
            "Manifest statistics match the actual content.",
        )
        if (
            manifest.file_count != len(manifest.files)
            or manifest.total_size_bytes != expected_total
        ):
            return self._invalid(backup_set_id, checks, warnings)
        if any(check.status == "FAIL" for check in checks):
            return self._invalid(backup_set_id, checks, warnings)

        return BackupSetVerificationResult(
            backup_set_id=backup_set_id,
            status=BACKUP_SET_VERIFIED,
            checks=checks,
            warnings=warnings,
        )

```

## Appendix 2: Unit tests — `tests/unit/test_backup_set_service.py`

```text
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

```

## Appendix 3: Integration tests — `tests/integration/test_backup_set_service.py`

```text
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

```

## Appendix 4: Architecture documentation — `docs/architecture/BACKUP_RESTORE_ARCHITECTURE.md`

```text
# Backup, Restore & Recovery Architecture

Status: design specification plus Stage 2/2.1/2.2/3 DB snapshot and complete Backup Set implementation. No restore, retention, scheduling, CLI, or RBAC is implemented.

## 1. Scope

This document defines the target architecture for a local Backup Set that can restore both the SQLite database and the filesystem data required by AI-ISO27001. It is based on the Stage 0 discovery and the currently implemented code.

Implemented baseline:

- SQLite is the only supported database backend.
- `backup_sqlite_database()` and `restore_sqlite_database_backup()` are low-level building blocks.
- `get_database_diagnostics()` provides read-only SQLite integrity checks.
- `UserContext`, `ROLE_PERMISSIONS`, `AuditLogger`, and interactive CLI administrator authentication exist.
- No backup/restore permission, audit action, service, manifest, retention, or CLI command exists yet.

Future PostgreSQL or other backends are out of scope until a real implementation exists.

### Stage 2.1 implementation status

`DatabaseSnapshotService` creates a DB-only SQLite snapshot as one directory:

```text
<snapshot-name>/
  database.sqlite3
  manifest.json
  manifest.json.sha256
```

The service creates a unique temporary directory in the destination parent, writes and verifies all three components there, and publishes the complete directory with a same-volume directory rename. The destination is never overwritten. A crash before publication leaves no valid final snapshot; a crash after publication leaves the complete directory. Post-publication verification failure removes only the newly published directory.

The result status is `database_snapshot_verified`; it is not a full Backup Set and must not be treated as one.

The service is offline-only. `offline_confirmed=True` is an operator assertion, not technical proof that no writers exist. An open SQLAlchemy connection does not establish quiescence. No file backup, restore, retention, CLI, or RBAC is implemented.

Atomic rename is atomic at the directory boundary on the current platform. It is not a universal durability guarantee across every filesystem or power-loss scenario. On Windows, an existing destination causes rename to fail and is never overwritten. On POSIX, the pre-check plus rename is not a race-free no-replace primitive; a future production hardening may need a platform-specific no-replace operation.

### Stage 2.2 implementation status

Stage 2.2 hardens the DB-only snapshot without changing its scope:

- Metadata format is version 2 with `extra="forbid"`, strict field types, and a timezone-aware `created_at`.
- The schema fingerprint is derived from deterministic ORM and snapshot SQLite table/column/type/nullability/primary-key/foreign-key payloads. SQLite's implicit `NO ACTION` foreign-key actions are normalized to the ORM representation.
- Verification reads the snapshot schema read-only and compares it with both the current application schema and the metadata fingerprint. It never calls `init_db()`, migrations, or repairs.
- Snapshot components must be regular non-symlink files or directories. Symlinks, directories in file positions, missing components, and unexpected components are rejected before file contents are read.
- The temporary snapshot is finalized with `PRAGMA wal_checkpoint(TRUNCATE)` and `PRAGMA journal_mode=DELETE`; checkpoint failure, a non-`delete` journal mode, or remaining `-wal`/`-shm` files fail closed.
- Publication remains directory-atomic with pre-publication and post-publication verification. Any failure removes only the newly created temporary or published directory and never modifies the source.
- Public results and logs contain no absolute paths, connection strings, secrets, or document contents.

Stage 2.2 still does not implement a full Backup Set, file backup, restore, retention, CLI, RBAC, or a technical quiesce gate.

### Stage 3 implementation status

Stage 3 adds `BackupSetService`, `BackupSetInventoryService`, and `BackupSetVerificationService` in `src/iso_assistant/services/backup_set_service.py`. A Backup Set is one directory:

```text
backup-set-<id>/
  database/
    database.sqlite3
    manifest.json
    manifest.json.sha256
  files/
    uploads/
      ...
    exports/
      ...
  manifest.json
  manifest.json.sha256
```

The embedded `database/` directory is a Stage 2.2 DB snapshot and is verified with the existing `DatabaseSnapshotService`. The service does not duplicate SQLite snapshot logic.

Inventory covers regular, non-symlink files under `upload_dir` and `export_dir`. Temporary suffixes (`.part`, `.tmp`, `.temp`, `.swp`, `.swx`, `~`) are excluded. Database references are read from `documents.stored_path` and `assessment_report_exports.storage_path`; absolute and relative references are accepted only when they resolve inside the corresponding root without symlink or traversal. Missing, unsafe, or non-inventoried references make the Backup Set incomplete and prevent publication.

The manifest is version 1, strict, timezone-aware, and includes the embedded DB snapshot metadata, schema fingerprint, file inventory with SHA-256/size/reference status, counts, and total size. Its checksum is stored in `manifest.json.sha256`; there is no self-referential checksum.

Publication is directory-atomic inside the destination parent. Pre-publication and post-publication verification are mandatory. Failure cleanup removes only the current temporary directory or a newly published directory whose manifest ID matches the current operation.

Verification is read-only. It checks top-level and file-category structure, manifest and sidecar checksums, strict manifest fields, embedded DB snapshot verification, file inventory consistency, regular-file types, sizes, SHA-256, statistics, and the absence of missing/extra/unsafe components. It never follows symlinks or repairs content.

Stage 3 still does not implement restore, retention, scheduling, CLI, RBAC, audit actions, online backup, or a technical quiesce gate.

### Stage 3.1 hardening status

Stage 3.1 adds targeted hardening without changing the Backup Set format:

- Configured upload/export roots are checked for symlinks, junctions/reparse points, missing/non-directory/inaccessible state before resolution. Existing symlink or reparse-point parent components are rejected. Ordinary Windows paths remain valid.
- The destination is canonicalized and checked against both source roots with case-insensitive path comparison on Windows. Equal, nested, or otherwise overlapping destinations are rejected before any temporary directory is created. Existing symlink/reparse-point destination components are rejected.
- After the embedded SQLite snapshot is created, document and report-export references are read from that snapshot through a read-only SQLite connection. They must exactly match the references used for the initial inventory and must all resolve to inventoried files. Any added, removed, or changed reference aborts publication.
- Source and Backup Set files are opened with `O_NOFOLLOW` where the platform exposes it, and the opened descriptor is validated with `fstat`. Hashing and copying remain streaming.
- On Windows, `O_NOFOLLOW` is unavailable. Final-symlink protection therefore relies on the pre-open `lstat` checks; parent-directory substitution and concurrent filesystem races remain residual risks. The implementation does not claim race-free protection.
- Verification remains read-only and continues to reject symlinks, unsafe paths, missing/extra components, hash mismatches, and manifest/sidecar inconsistency.

Stage 3.1 remains offline-only. `offline_confirmed` is an operator assertion, not proof that all writers are stopped.

## 2. Backup Set Boundaries

A Backup Set is one logical, versioned copy of all data required to recover the application.

Included:

- The SQLite database file.
- Original uploaded documents under `settings.upload_dir`.
- Generated report exports under `settings.export_dir`.

Excluded by default:

- `settings.standards_dir`: static reference material that can be restored from the application package. It is not tenant data. It may be included only as an optional explicit policy setting.
- The backup root itself and any directory nested under it.
- Temporary files ending in `.part`, `.tmp`, or editor/temp artifacts.
- Symlinks and any path that resolves outside the configured roots.
- Database `-wal` and `-shm` sidecars as independent files; they are handled through the SQLite online backup API.

Rules:

- Store files by relative path under `files/upload/...` and `files/export/...`.
- Never store absolute paths in the manifest.
- A file referenced by the DB but missing on disk is recorded as `missing_referenced`; the Backup Set is `incomplete` for restore purposes.
- A regular file present on disk but not referenced by the DB is included and marked `orphan`; it is not silently discarded.
- A symlink is skipped and recorded as `unsafe_entry`; it is never followed.
- A file that changes during an online copy is detected by comparing pre/post SHA-256; the Backup Set is marked `incomplete` and must be retried.

### Consistency problem

SQLite and the filesystem cannot be committed as one atomic transaction. A DB snapshot from time T1 and files copied at T2 are not guaranteed to describe the same application state.

Supported protocol until an application maintenance gate exists:

1. Stop the application and all writers.
2. Wait for active SQLite connections to close.
3. Verify that no process holds the DB.
4. Create the DB backup.
5. Copy files.
6. Verify hashes and manifest.
7. Publish.

Online backup while writers are active is not supported by this architecture. A future maintenance mode may add a write-quiesce gate; until then, offline backup is the only supported mode.

## 3. Storage Format Decision

Compare options:

| Option | Portability | Atomic publish | Partial-file risk | Per-file restore | Verdict |
| --- | --- | --- | --- | --- | --- |
| Directory Backup Set | High on local FS | Directory rename on same FS | Low if temp dir is used | Easy | Recommended |
| Single archive (tar/zip) | High | Hard; archive must be complete | High if interrupted | Requires extraction | Not recommended as primary |
| DB-only copy | High | File copy | High | Not applicable | Insufficient |

Recommendation: use a directory-based Backup Set with a manifest and SHA-256 sidecar. It supports atomic publication by renaming a fully written temporary directory, per-file verification, and selective file recovery without archive extraction. Archive export can be a later optional copy format, not the source of truth.

## 4. Components and Contracts

The names below are design contracts, not existing classes.

### 4.1 `BackupService`

Purpose: create a complete Backup Set.

Inputs:

- `BackupRequest(operator: UserContext, backup_root: Path, label: str | None)`
- Trusted DB session for authorization and audit.

Outputs:

- `BackupResult(backup_set_id, status, manifest_path, warnings)`

State changes: creates a temporary directory, DB snapshot, file copies, manifest, final directory, and audit rows. Never modifies source data.

Errors: `BackupPreflightError`, `QuiesceRequiredError`, `BackupIntegrityError`, `BackupPublishError`, `AuthorizationError`. On failure, the final Backup Set is never published; the temporary directory is retained for diagnosis or removed by retention policy.

### 4.2 `BackupManifest`

Purpose: describe and verify the Backup Set.

Inputs: canonical manifest data.

Outputs: versioned manifest plus `manifest.sha256`.

State changes: none at runtime; it is data.

Required fields:

- `format_version`
- `backup_set_id`
- `created_at` with timezone
- `app_version`
- `db_type`
- `db_schema_fingerprint`
- `wal_mode`
- `db_checksum_sha256`
- `db_integrity_result`
- `files[]` with relative path, size, SHA-256, role (`upload`/`export`), and `referenced`/`orphan`/`missing_referenced`
- `file_count`
- `record_counts` only when safe and available
- `status`
- `operator_user_id`
- `manifest_checksum_sha256`

The manifest checksum detects accidental modification. It does not prove authenticity. Authenticity requires protected filesystem permissions and, optionally, a future digital signature. A matching checksum alone must not be described as “trusted”.

### 4.3 `BackupVerificationService`

Purpose: verify a Backup Set without restoring it.

Inputs: `backup_set_id` or path, read-only DB engine if needed.

Outputs: `VerificationResult(status, checks, warnings)`.

State changes: none.

Checks: manifest checksum, file hashes, DB checksum, SQLite `integrity_check`, schema fingerprint compatibility, required-file presence.

### 4.4 `BackupInventoryService`

Purpose: list Backup Sets and statuses.

Inputs: backup root, optional status filter.

Outputs: `BackupSummary(backup_set_id, created_at, status, size, warnings)`.

State changes: none.

### 4.5 `RestoreValidationService`

Purpose: decide whether a restore can proceed.

Inputs: Backup Set, target paths, trusted context.

Outputs: `RestoreValidationResult(can_restore, blockers, warnings)`.

State changes: none.

Checks: manifest, hashes, DB integrity, schema compatibility, target path, active connections, free space, required directories.

### 4.6 `RestoreService`

Purpose: controlled restore.

Inputs: `RestoreRequest(backup_set_id, target_root, operator, confirmation)`.

Outputs: `RestoreResult(status, safety_copy_id, warnings)`.

State changes: replaces target DB and files, creates safety copy, writes audit rows. It must never delete the source Backup Set.

Errors: `RestoreValidationError`, `RestorePreflightError`, `RestoreReplaceError`, `RestoreSmokeError`. Rollback uses the safety copy.

### 4.7 `RetentionService`

Purpose: rotate old Backup Sets.

Inputs: retention policy, trusted context.

Outputs: `RetentionResult(deleted, retained, warnings)`.

State changes: deletes only Backup Sets that are not the last verified copy and pass verification. Every deletion is audited.

## 5. Backup Protocol

| Step | Action | On error | Disk residue | Retry |
| --- | --- | --- | --- | --- |
| 1 | Validate config, paths, free space | Fail before writes | None | Yes |
| 2 | Authorize trusted operator | Fail before writes | None | Yes |
| 3 | Quiesce writers and verify no active DB connections | Fail; do not proceed | None | Yes, after stopping writers |
| 4 | Create temp Backup Set directory | Fail | Temp dir | Yes, new temp dir |
| 5 | SQLite online backup to temp DB | Fail | Temp dir | Yes |
| 6 | Verify DB integrity and checksum | Fail; mark temp incomplete | Temp dir | Yes |
| 7 | Copy files and hash them | Fail; mark temp incomplete | Temp dir | Yes |
| 8 | Write and verify manifest | Fail; mark temp incomplete | Temp dir | Yes |
| 9 | Flush/fsync files and directory | Fail; mark temp incomplete | Temp dir | Yes |
| 10 | Atomically rename temp dir to final ID | Fail; keep temp | Temp dir | Yes, new ID |
| 11 | Audit completion | Fail does not invalidate published set; report warning | Final set | Manual audit follow-up |

A partial temporary directory is never visible as a completed Backup Set. `BackupInventoryService` may report it separately as `incomplete` only if the policy explicitly includes temp-directory scanning; default inventory ignores temp dirs.

WAL and open connections: offline mode requires no active connections. Online mode is unsupported until a quiesce gate exists. Concurrent writes during file copy cause hash mismatch and `incomplete`.

Disk exhaustion: preflight checks free space; OS errors during copy mark the temp set incomplete and stop publication.

Process interruption: temp dir remains; final set is absent. Retry creates a new temp dir. Cleanup is a retention task, never part of restore.

## 6. Restore Protocol

Preconditions:

- Backup Set is complete and `verified`.
- Manifest and all hashes match.
- DB integrity and schema fingerprint are compatible.
- Target paths are explicit and allowed.
- No application process or other connection holds the target DB.
- Enough free space exists for restore and safety copy.
- Required directories exist or can be created.

Sequence:

1. Validate Backup Set.
2. Validate target environment.
3. Require typed operator confirmation.
4. Stop/quiesce application and close connections.
5. Create safety copy of current DB and files.
6. Prepare restored DB and files in temporary target directories.
7. Verify restored DB integrity and file references.
8. Replace target DB and directories in a controlled order.
9. Run post-restore smoke checks.
10. Keep safety copy until smoke checks pass.
11. Audit the result.

Rollback:

| Failure point | Rollback |
| --- | --- |
| Before replacement | Discard temp target; keep original untouched |
| During DB replacement | Restore DB from safety copy |
| During file replacement | Restore affected directory from safety copy |
| Post-restore smoke failure | Restore all from safety copy and mark restore failed |
| Audit failure after successful restore | Keep restore result; report audit gap for manual follow-up |

Atomicity limit: the DB and multiple directories cannot be swapped as one atomic operation on a normal filesystem. The protocol provides verification and rollback, not a single atomic transaction. The safety copy is retained until the operator confirms success.

## 7. Retention, RPO and RTO

Retention parameters are configuration, not business rules invented by the backup service:

- `max_backup_sets`: unset means no automatic count-based deletion.
- `max_age_days`: unset means no age-based deletion.
- `min_keep`: unset means keep at least the last verified copy; deletion is still blocked if it would remove the only verified copy.
- `min_free_bytes`: unset means no preflight threshold; OS errors still fail safely.
- `schedule`: unset means manual only.
- `storage_root`: required; no default inside the source tree.
- `excluded_from_rotation`: Backup Sets pinned by policy are never deleted.

Safe behavior when a value is missing is conservative: do not delete, do not schedule, and report the missing policy in the inventory.

Proposed RPO/RTO for a local installation, not approved requirements:

- RPO: 24 hours.
- RTO: 4 hours.

Product owner must confirm acceptable data loss, downtime, backup frequency, retention, storage location, encryption, offsite copy, and restore-test cadence.

Deletion is a separate operation. It verifies the remaining copies and never deletes the last known verified copy.

## 8. RBAC and Audit

Existing roles: `ISMS_ANALYST`, `RISK_OWNER`, `ISMS_AUDITOR`, `ADMINISTRATOR`. Existing permissions do not include backup/restore. Proposed new permissions, not yet implemented:

- `BACKUP_CREATE`
- `BACKUP_VIEW`
- `BACKUP_VERIFY`
- `RESTORE_EXECUTE`
- `RETENTION_MANAGE`

Initial mapping: `ADMINISTRATOR` only. No analyst, risk owner, or auditor access to backup contents.

Re-authentication:

- Backup, inventory, verification: interactive administrator authentication through the existing CLI pattern.
- Restore: interactive administrator authentication plus typed confirmation containing the Backup Set ID.
- Retention/delete: interactive administrator authentication plus typed confirmation.

No `--admin` flag is accepted as proof of authority. The CLI must use the existing trusted-session mechanism; it must not bypass RBAC.

Proposed audit actions, not yet implemented:

- `BACKUP_STARTED`
- `BACKUP_COMPLETED`
- `BACKUP_FAILED`
- `BACKUP_VERIFIED`
- `BACKUP_VERIFICATION_FAILED`
- `RESTORE_STARTED`
- `RESTORE_COMPLETED`
- `RESTORE_FAILED`
- `RETENTION_DELETED`
- `RETENTION_FAILED`

Audit fields: operator user ID, Backup Set ID, operation, result, UTC time, safe error type. Never store document contents, secrets, passwords, connection strings, or tracebacks.

## 9. CLI and Operator Scenarios

Future commands:

| Command | Arguments | Permission | Confirmation | Exit codes |
| --- | --- | --- | --- | --- |
| `backup create` | optional label | `BACKUP_CREATE` | none beyond auth | 0 success, 1 failure, 2 usage, 130 cancel |
| `backup verify` | backup set ID | `BACKUP_VERIFY` | none | 0 verified, 1 invalid, 2 usage |
| `backup list` | optional status | `BACKUP_VIEW` | none | 0 success, 1 failure, 2 usage |
| `restore validate` | backup set ID | `RESTORE_EXECUTE` | none | 0 can restore, 1 blocked, 2 usage |
| `restore execute` | backup set ID, target root | `RESTORE_EXECUTE` | typed `RESTORE <id>` | 0 success, 1 failure, 2 usage, 130 cancel |
| `backup retention` | policy action | `RETENTION_MANAGE` | typed `DELETE <id>` | 0 success, 1 failure, 2 usage, 130 cancel |

Output must be safe: Backup Set ID, status, counts, and safe error codes only. No absolute source paths, secrets, or document content.

Service-only operations: manifest creation, checksum calculation, DB online backup, file hashing, safety-copy creation, and rollback. CLI is an adapter and must not implement recovery logic.

## 10. Test Strategy

| Test | Expected result | Must remain unchanged |
| --- | --- | --- |
| Backup with active WAL | Offline backup succeeds only after quiesce; online attempt is rejected | Source DB and files |
| Backup with open connections | `QuiesceRequiredError`; no final set | Source DB and files |
| Backup integrity | `verified` only after DB and file hashes pass | Backup Set |
| Corrupt manifest | `corrupt`; restore blocked | Backup Set |
| Changed file/checksum mismatch | `incomplete` or `corrupt`; restore blocked | Backup Set |
| Interrupted backup | No final set; temp remains | Source data |
| Disk full | No final set; safe error | Source data |
| Repeated backup | New unique ID; no overwrite | Existing sets |
| Restore with active connections | Blocked before replacement | Target DB and files |
| Invalid/incompatible schema | Blocked | Target DB and files |
| Restore failure | Original target restored from safety copy | Target data |
| Rollback after replace error | Safety copy used; original state restored | Target data |
| Restore documents/exports | Files and DB references match | Backup Set |
| Missing/orphan files | Reported; required missing blocks restore | Source data |
| RBAC | Non-admin denied | Data |
| Audit | Safe fields only | Data |
| CLI without trusted context | Denied; no `--admin` bypass | Data |
| Retention | Last verified copy never deleted | Remaining sets |

## 11. Sequence Diagrams

Backup:

```mermaid
sequenceDiagram
    participant Operator
    participant CLI
    participant BackupService
    participant DB
    participant Files
    participant Audit
    Operator->>CLI: backup create
    CLI->>DB: authenticate admin
    CLI->>BackupService: create(request, trusted context)
    BackupService->>BackupService: preflight and quiesce
    BackupService->>DB: online backup to temp
    BackupService->>Files: copy and hash
    BackupService->>BackupService: write and verify manifest
    BackupService->>Files: atomic publish
    BackupService->>Audit: BACKUP_COMPLETED
    BackupService-->>CLI: result
```

Restore:

```mermaid
sequenceDiagram
    participant Operator
    participant CLI
    participant RestoreService
    participant Safety
    participant Target
    participant Audit
    Operator->>CLI: restore execute <id>
    CLI->>Target: authenticate admin
    CLI->>RestoreService: validate and confirm
    RestoreService->>Target: preflight and quiesce
    RestoreService->>Safety: create safety copy
    RestoreService->>Target: prepare temp restore
    RestoreService->>Target: verify and replace
    RestoreService->>Target: smoke checks
    RestoreService->>Audit: RESTORE_COMPLETED
    RestoreService-->>CLI: result
```

## 12. Open Questions

- Is offline-only backup acceptable for the production operating model?
- Where is the backup root stored, and what are its permissions?
- Are file-storage backups required for every backup or only on demand?
- What retention values and RPO/RTO are approved?
- Is a digital signature required for manifest authenticity?
- Should `standards_dir` ever be part of a Backup Set?
- How will restore audit be completed if the restored DB replaces the session used for authentication?
```

## Appendix 5: Policy documentation — `docs/deployment/BACKUP_RESTORE_POLICY.md`

```text
# Backup & Recovery Policy

Status: proposed policy for TASK 6.4.3 Stage 3. No values are approved production requirements.

## 1. Scope

This policy applies to the local AI-ISO27001 installation and its SQLite database plus filesystem data. It does not cover PostgreSQL or other backends until they are implemented.

## 2. Backup Set Contents

### Stage 2 offline precondition

The implemented DB snapshot is offline-only and is published as one directory containing `database.sqlite3`, `manifest.json`, and `manifest.json.sha256`. Before creating a snapshot, the application and every process that can write to the database or modify document/export files must be stopped. The operator confirmation required by the service is not technical proof that no writers remain, and an open SQLAlchemy connection does not establish quiescence.

A snapshot is eligible for use only when verification returns `database_snapshot_verified`. Verification requires strict versioned metadata, matching metadata checksum, regular non-symlink components, matching artifact size and SHA-256, SQLite `integrity_check` returning `ok`, and an actual snapshot schema that matches both the current application schema and the metadata fingerprint. A snapshot with a missing or unexpected component, unsafe component type, schema mismatch, stale fingerprint, failed checkpoint/finalization, or failed post-publication check is invalid and must not be treated as recoverable.

### Stage 3 Backup Set policy

A complete Backup Set contains the embedded verified DB snapshot, all regular non-symlink files under `upload_dir` and `export_dir`, and a versioned manifest with SHA-256 sidecar. The operator must confirm offline mode before creation. The service does not claim to detect every active process or to guarantee quiescence. Online backup with active writers is unsupported.

Rules:

- A database reference to a missing, unsafe, outside-root, or non-inventoried file makes the Backup Set incomplete; it is never published as complete.
- Orphan files are copied and marked `orphan`; they are never deleted.
- Temporary `.part`, `.tmp`, `.temp`, `.swp`, `.swx`, and `~` artifacts are excluded.
- Symlinks and non-regular files are rejected, never followed.
- Absolute paths, `..`, drive/UNC paths, and paths outside the configured roots are rejected.
- Every copied file is hashed and size-checked before and after copying; a source change aborts publication.
- An existing destination is never overwritten.
- Verification is read-only and rejects missing, extra, tampered, or unsafe components.
- Restore, retention, scheduling, online consistency, CLI, UI, and RBAC remain out of scope for this stage.

### Stage 3.1 hardening rules

- A configured upload/export root that is a symlink, junction, reparse point, missing path, non-directory, or inaccessible directory is rejected.
- Existing symlink or reparse-point parent components of a source root or destination are rejected. Ordinary Windows paths are not rejected.
- The destination must not equal, contain, or be contained by either source root. Overlap is checked with canonical, case-insensitive paths on Windows before temporary-directory creation.
- After the embedded DB snapshot is created, its document/export references must exactly match the initial inventory references and resolve to inventoried files. A changed, added, or removed reference aborts publication.
- Files are opened with `O_NOFOLLOW` where supported and validated with `fstat`. Hashing and copying remain streaming.
- Windows does not expose `O_NOFOLLOW`; final-symlink protection relies on pre-open `lstat` checks. Concurrent filesystem substitution and parent-directory races are residual risks on trusted local storage.
- No universal filesystem, race-free, or power-loss guarantee is claimed. Backup creation remains offline-only and does not prove quiescence.

Mandatory:

- SQLite database.
- `upload_dir` original documents.
- `export_dir` generated report exports.

Optional:

- `standards_dir` only if explicitly enabled; it is normally restored from the application package.

Excluded:

- The backup root and nested backup directories.
- Temporary files and symlinks.
- Paths outside the configured roots.

## 3. Configuration Parameters

| Parameter | Meaning | Safe behavior when unset |
| --- | --- | --- |
| `backup_root` | Required storage root outside source data | Backup creation fails; no default inside the source tree |
| `max_backup_sets` | Maximum retained sets | No count-based deletion |
| `max_age_days` | Maximum age | No age-based deletion |
| `min_keep` | Minimum retained sets | Keep at least the last verified copy; never delete the only verified copy |
| `min_free_bytes` | Minimum free space for backup | No preflight threshold; OS failures still abort safely |
| `schedule` | Automatic creation schedule | Manual only |
| `retention_enabled` | Enable automatic rotation | Disabled |
| `pinned_backup_sets` | Sets excluded from rotation | None |
| `include_standards` | Include `standards_dir` | Disabled |
| `restore_safety_copy_retention` | How long to keep safety copies | Keep until operator confirms success |

Missing values must be reported by inventory and must not be silently replaced with permissive defaults.

## 4. Retention and Rotation

- Deletion is a separate, audited operation.
- Verify a Backup Set before deleting it.
- Never delete the last known verified Backup Set.
- Verify remaining sets after deletion.
- Never delete a pinned set.
- Temporary incomplete directories are not Backup Sets and are cleaned only by a separate retention task after the retention interval.

## 5. RPO and RTO Proposals

These are proposals only:

- Local single-installation RPO: 24 hours.
- Local single-installation RTO: 4 hours.

The product owner must approve or replace these values. Required inputs:

- Acceptable data loss window.
- Acceptable downtime.
- Backup frequency and schedule.
- Retention duration.
- Backup storage location and capacity.
- Offsite or offline copy requirement.
- Encryption and access-control requirements.
- Restore-test frequency.
- Whether `standards_dir` must be recoverable with the application.

## 6. Storage and Protection

- Store Backup Sets outside the source tree and outside the configured data roots.
- Restrict backup-root permissions to the service account and administrators.
- Protect backup contents as sensitive data; they include document text and audit history.
- Do not store passwords, tokens, connection strings, or document contents in the manifest.
- Record only relative paths and hashes.
- Treat manifest checksum as corruption detection, not authenticity.
- Authenticity requires protected permissions and, optionally, a future digital signature.

## 7. Restore Policy

- Restore only from a `verified` Backup Set.
- Require typed confirmation with the Backup Set ID.
- Require administrator authentication.
- Stop the application and close DB connections before replacement.
- Create a safety copy before any replacement.
- Keep the safety copy until post-restore smoke checks pass.
- If audit cannot be written after restore, report an audit gap for manual follow-up.

## 8. Open Decisions

1. Approve RPO/RTO.
2. Approve retention count and age.
3. Approve backup storage location and capacity.
4. Decide whether backups must be encrypted.
5. Decide whether an offsite/offline copy is required.
6. Decide whether restore drills are scheduled and by whom.
7. Decide whether `standards_dir` is part of recovery.
8. Decide whether manifest authenticity requires a digital signature.
```

