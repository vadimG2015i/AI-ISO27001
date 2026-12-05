# TASK 6.4.3 Stage 3 Full Sources

Date: 2026-11-27  
Repository: `C:\projects\backup\1511\AI-ISO27001`

This appendix contains the complete Stage 3 source and test files.

## `src/iso_assistant/services/backup_set_service.py`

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
class BackupSetInventory:
    """Result of source-file and database-reference inventory."""

    files: tuple[InventoriedFile, ...]
    missing_referenced: tuple[BackupSetMissingReference, ...]

    @property
    def total_size_bytes(self) -> int:
        return sum(item.size_bytes for item in self.files)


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


def _resolve_root(path: Path, label: str) -> Path:
    root = path.expanduser().resolve()
    if not _lstat_directory(root):
        raise BackupSetPathError(f"The {label} root is not a regular directory.")
    return root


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
        with path.open("rb+") as handle:
            os.fsync(handle.fileno())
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
    try:
        with source.open("rb") as src, destination.open("xb") as dst:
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
        for category, record_type, record_id, raw_path in self._database_references(
            engine
        ):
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
        return BackupSetInventory(
            files=tuple(updated), missing_referenced=tuple(missing)
        )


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

        destination = destination.expanduser().resolve()
        if not destination.parent.is_dir():
            raise BackupSetPathError("The destination parent directory does not exist.")
        if destination.exists():
            raise BackupSetPublishError("The destination Backup Set already exists.")

        inventory_service = self.inventory_service or BackupSetInventoryService(
            upload_dir or settings.upload_dir,
            export_dir or settings.export_dir,
        )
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

## `tests/unit/test_backup_set_service.py`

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

```

## `tests/integration/test_backup_set_service.py`

```text
"""Integration tests for complete Backup Set creation and verification."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest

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

```
