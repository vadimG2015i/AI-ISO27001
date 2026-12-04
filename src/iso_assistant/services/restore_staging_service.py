"""Read-only restore preflight and isolated staging for Backup Sets.

Stage 4.1 never replaces the live database, upload directory, or export
directory. A successful result means only that a restore candidate is staged
and verified for a later controlled activation stage.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from pydantic import BaseModel, ConfigDict, StrictBool, StrictInt, StrictStr

from iso_assistant.constants import Permission
from iso_assistant.domain_config import require_admin_permission
from iso_assistant.services.backup_set_service import (
    BACKUP_SET_VERIFIED,
    DATABASE_DIR_NAME,
    EXPORTS_DIR_NAME,
    FILES_DIR_NAME,
    MANIFEST_NAME,
    UPLOADS_DIR_NAME,
    BackupSetFileEntry,
    BackupSetManifest,
    BackupSetVerificationService,
    _cleanup_directory,
    _copy_file_fsync,
    _has_unsafe_parent,
    _path_is_symlink_or_reparse,
    _paths_overlap,
    _safe_relative_path,
    _sha256_file,
)
from iso_assistant.services.database_backup_service import (
    ARTIFACT_NAME as SNAPSHOT_ARTIFACT_NAME,
)
from iso_assistant.services.database_backup_service import (
    VerificationCheck,
    _snapshot_schema_fingerprint,
)
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

RESTORE_REJECTED = "restore_rejected"
RESTORE_STAGING_FAILED = "restore_staging_failed"
RESTORE_STAGED_VERIFIED = "restore_staged_verified"
RESTORE_STAGED_INVALID = "restore_staged_invalid"

STAGING_DIR_PREFIX = "restore-staging-"


class RestoreStagingError(Exception):
    """Base error for safe restore staging failures."""


class RestoreRejectedError(RestoreStagingError):
    """Raised when preflight rejects a restore request."""


class RestoreStagingFailedError(RestoreStagingError):
    """Raised when staging or staging verification fails."""


class RestoreRequest(BaseModel):
    """Typed request for Stage 4.1 restore preparation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_backup_set: Path
    database_target: Path
    upload_target: Path
    export_target: Path
    staging_parent: Path
    operator_confirmed: StrictBool


class RestoreResult(BaseModel):
    """Structured Stage 4.1 result without live replacement."""

    model_config = ConfigDict(frozen=True)

    operation_id: StrictStr
    backup_set_id: StrictStr | None
    manifest_version: StrictInt | None
    status: StrictStr
    staging_path: StrictStr | None
    file_count: StrictInt
    total_bytes: StrictInt
    database_status: StrictStr
    file_status: StrictStr
    reference_status: StrictStr
    checks: list[VerificationCheck]
    warnings: list[str]
    error_code: StrictStr | None
    target_fingerprints: dict[StrictStr, StrictStr]


@dataclass(frozen=True)
class _Preflight:
    manifest: BackupSetManifest
    operation_id: str


def _safe_error_code(exc: Exception) -> str:
    return type(exc).__name__


def _target_fingerprints(request: RestoreRequest) -> dict[str, str]:
    values = {
        "database": request.database_target,
        "upload": request.upload_target,
        "export": request.export_target,
        "staging_parent": request.staging_parent,
    }
    return {
        key: hashlib.sha256(
            os.path.normcase(os.path.abspath(path.expanduser())).encode("utf-8")
        ).hexdigest()
        for key, path in values.items()
    }


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    data = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    with path.open("xb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def _validate_target(
    path: Path,
    *,
    kind: str,
    operation: str,
) -> Path:
    absolute = Path(os.path.abspath(path.expanduser()))
    if _path_is_symlink_or_reparse(absolute):
        raise RestoreRejectedError(f"The {operation} target is unsafe.")
    if _has_unsafe_parent(absolute):
        raise RestoreRejectedError(f"The {operation} target parent is unsafe.")
    if not absolute.parent.is_dir():
        raise RestoreRejectedError(f"The {operation} target parent is missing.")
    if kind == "file":
        if absolute.exists() and absolute.is_dir():
            raise RestoreRejectedError(f"The {operation} target is a directory.")
    elif kind == "directory":
        if absolute.exists() and not absolute.is_dir():
            raise RestoreRejectedError(f"The {operation} target is not a directory.")
    else:
        raise RestoreRejectedError("The target kind is unsupported.")
    return absolute


def _read_manifest(source: Path) -> BackupSetManifest:
    try:
        return BackupSetManifest.model_validate_json(
            (source / MANIFEST_NAME).read_bytes()
        )
    except Exception as exc:
        raise RestoreRejectedError("The Backup Set manifest is invalid.") from exc


def _staged_references(
    staged_db: Path,
) -> list[tuple[str, str, str, str | None, str | None]]:
    try:
        connection = sqlite3.connect(f"file:{staged_db}?mode=ro", uri=True, timeout=30)
        try:
            document_rows = connection.execute(
                "SELECT id, stored_path, file_hash FROM documents"
            ).fetchall()
            export_rows = connection.execute(
                "SELECT id, storage_path, sha256 FROM assessment_report_exports"
            ).fetchall()
        finally:
            connection.close()
    except Exception as exc:
        raise RestoreStagingFailedError(
            "The staged database references could not be read."
        ) from exc

    references: list[tuple[str, str, str, str | None, str | None]] = []
    for row in document_rows:
        references.append((UPLOADS_DIR_NAME, "document", str(row[0]), row[1], row[2]))
    for row in export_rows:
        references.append(
            (EXPORTS_DIR_NAME, "assessment_report_export", str(row[0]), row[1], row[2])
        )
    return references


def _map_staged_references(
    references: list[tuple[str, str, str, str | None, str | None]],
    files: list[BackupSetFileEntry],
) -> set[str]:
    mapped: set[str] = set()
    for category, _record_type, _record_id, raw_path, content_hash in references:
        if not raw_path or not content_hash:
            raise RestoreStagingFailedError(
                "The staged database has an incomplete file reference."
            )
        basename = Path(raw_path).name
        candidates = [
            item
            for item in files
            if item.category == category
            and item.referenced
            and PurePosixPath(item.relative_path).name == basename
        ]
        if len(candidates) != 1:
            raise RestoreStagingFailedError(
                "The staged database reference is ambiguous or missing."
            )
        candidate = candidates[0]
        if candidate.sha256.lower() != str(content_hash).lower():
            raise RestoreStagingFailedError(
                "The staged database reference hash does not match the manifest."
            )
        mapped.add(candidate.relative_path)
    return mapped


def _verify_staged(
    staging_dir: Path,
    manifest: BackupSetManifest,
) -> tuple[list[VerificationCheck], str, str, str]:
    checks: list[VerificationCheck] = []

    def add(name: str, ok: bool, summary: str) -> None:
        checks.append(
            VerificationCheck(
                name=name,
                status="PASS" if ok else "FAIL",
                summary=summary,
            )
        )

    staged_db = staging_dir / DATABASE_DIR_NAME / SNAPSHOT_ARTIFACT_NAME
    try:
        connection = sqlite3.connect(f"file:{staged_db}?mode=ro", uri=True, timeout=30)
        try:
            integrity_rows = connection.execute("PRAGMA integrity_check").fetchall()
            foreign_key_rows = connection.execute("PRAGMA foreign_key_check").fetchall()
        finally:
            connection.close()
        integrity = [str(row[0]) for row in integrity_rows]
    except Exception:  # noqa: BLE001 - verification must return a result
        integrity = []
        foreign_key_rows = []
    database_ok = integrity == ["ok"] and not foreign_key_rows
    add("staged_database_integrity", database_ok, "Staged SQLite integrity is ok.")
    add(
        "staged_database_foreign_keys",
        not foreign_key_rows,
        "Staged SQLite foreign-key check is clean.",
    )
    if not database_ok:
        return checks, "invalid", "not_checked", "not_checked"

    try:
        schema_fingerprint = _snapshot_schema_fingerprint(staged_db)
    except Exception:  # noqa: BLE001 - verification must return a result
        schema_fingerprint = ""
    schema_ok = schema_fingerprint == manifest.schema_fingerprint
    add(
        "staged_database_schema",
        schema_ok,
        "Staged SQLite schema matches the manifest fingerprint.",
    )
    if not schema_ok:
        return checks, "invalid", "not_checked", "not_checked"

    file_ok = True
    for item in manifest.files:
        staged_file = staging_dir / FILES_DIR_NAME / item.relative_path
        try:
            size_ok = staged_file.stat().st_size == item.size_bytes
            hash_ok = _sha256_file(staged_file) == item.sha256
        except Exception:  # noqa: BLE001 - verification must return a result
            size_ok = False
            hash_ok = False
        if not size_ok or not hash_ok:
            file_ok = False
            break
    add("staged_file_hashes", file_ok, "Staged files match size and SHA-256.")
    if not file_ok:
        return checks, "invalid", "not_checked", "not_checked"

    try:
        references = _staged_references(staged_db)
        mapped = _map_staged_references(references, manifest.files)
    except RestoreStagingFailedError:
        add(
            "staged_reference_consistency", False, "Staged references are inconsistent."
        )
        return checks, "invalid", "not_checked", "invalid"

    referenced_paths = {
        item.relative_path for item in manifest.files if item.referenced
    }
    reference_ok = mapped == referenced_paths
    add(
        "staged_reference_consistency",
        reference_ok,
        "Staged database references match the staged file inventory.",
    )
    if not reference_ok:
        return checks, "invalid", "valid", "invalid"

    add("staged_verification", True, "Staged restore candidate is verified.")
    return checks, "valid", "valid", "valid"


class RestoreStagingService:
    """Prepare and verify a restore candidate without touching live data."""

    def __init__(
        self,
        verification_service: BackupSetVerificationService | None = None,
    ) -> None:
        self.verification_service = (
            verification_service or BackupSetVerificationService()
        )

    def _preflight(self, request: RestoreRequest, operation_id: str) -> _Preflight:
        if not request.operator_confirmed:
            raise RestoreRejectedError("Operator confirmation is required.")

        source = Path(os.path.abspath(request.source_backup_set.expanduser()))
        if _path_is_symlink_or_reparse(source) or not source.is_dir():
            raise RestoreRejectedError("The Backup Set source is invalid.")
        if _has_unsafe_parent(source):
            raise RestoreRejectedError("The Backup Set source parent is unsafe.")

        verification = self.verification_service.verify(source)
        if verification.status != BACKUP_SET_VERIFIED:
            raise RestoreRejectedError("The Backup Set is not verified.")
        manifest = _read_manifest(source)

        database_target = _validate_target(
            request.database_target, kind="file", operation="database"
        )
        upload_target = _validate_target(
            request.upload_target, kind="directory", operation="upload"
        )
        export_target = _validate_target(
            request.export_target, kind="directory", operation="export"
        )
        staging_parent = Path(os.path.abspath(request.staging_parent.expanduser()))
        if _path_is_symlink_or_reparse(staging_parent) or not staging_parent.is_dir():
            raise RestoreRejectedError("The staging parent is invalid.")
        if _has_unsafe_parent(staging_parent):
            raise RestoreRejectedError("The staging parent has an unsafe parent.")

        targets = (database_target, upload_target, export_target)
        for index, first in enumerate(targets):
            for second in targets[index + 1 :]:
                if _paths_overlap(first, second):
                    raise RestoreRejectedError("Restore targets overlap.")
            if _paths_overlap(first, source):
                raise RestoreRejectedError("A restore target overlaps the Backup Set.")
        if _paths_overlap(staging_parent, source) or any(
            _paths_overlap(staging_parent, target) for target in targets
        ):
            raise RestoreRejectedError("The staging path overlaps a protected path.")

        for item in manifest.files:
            if not _safe_relative_path(item.relative_path):
                raise RestoreRejectedError("The manifest contains an unsafe path.")
            expected_category = item.relative_path.split("/", 1)[0]
            if item.category != expected_category:
                raise RestoreRejectedError("The manifest category is inconsistent.")

        try:
            free_bytes = shutil.disk_usage(staging_parent).free
        except OSError:
            free_bytes = 0
        if free_bytes and free_bytes < manifest.total_size_bytes:
            raise RestoreRejectedError("Insufficient staging free space.")

        return _Preflight(manifest=manifest, operation_id=operation_id)

    def stage(
        self, request: RestoreRequest, user_context: Any | None = None
    ) -> RestoreResult:
        """Run read-only preflight and create an isolated restore candidate."""

        if user_context is not None:
            require_admin_permission(user_context, Permission.RESTORE_EXECUTE)
        operation_id = str(uuid.uuid4())
        try:
            preflight = self._preflight(request, operation_id)
        except Exception as exc:  # noqa: BLE001 - preflight returns a safe result
            logger.warning(
                "Restore rejected operation_id=%s error=%s",
                operation_id,
                _safe_error_code(exc),
            )
            return RestoreResult(
                operation_id=operation_id,
                backup_set_id=None,
                manifest_version=None,
                status=RESTORE_REJECTED,
                staging_path=None,
                file_count=0,
                total_bytes=0,
                database_status="not_checked",
                file_status="not_checked",
                reference_status="not_checked",
                checks=[],
                warnings=[],
                error_code=_safe_error_code(exc),
                target_fingerprints=_target_fingerprints(request),
            )

        operation_id = preflight.operation_id
        manifest = preflight.manifest
        staging_dir: Path | None = None
        checks: list[VerificationCheck] = []
        warnings: list[str] = [
            "Free-space check is advisory and does not guarantee writes.",
            (
                "Staged references are matched by category and unique basename; "
                "manifest v1 does not store original absolute paths."
            ),
        ]
        try:
            staging_dir = Path(
                tempfile.mkdtemp(
                    dir=Path(os.path.abspath(request.staging_parent.expanduser())),
                    prefix=f"{STAGING_DIR_PREFIX}{operation_id}-",
                )
            )
            database_dir = staging_dir / DATABASE_DIR_NAME
            files_dir = staging_dir / FILES_DIR_NAME
            database_dir.mkdir()
            (files_dir / UPLOADS_DIR_NAME).mkdir(parents=True)
            (files_dir / EXPORTS_DIR_NAME).mkdir(parents=True)

            source = Path(os.path.abspath(request.source_backup_set.expanduser()))
            source_db = source / DATABASE_DIR_NAME / SNAPSHOT_ARTIFACT_NAME
            staged_db = database_dir / SNAPSHOT_ARTIFACT_NAME
            _copy_file_fsync(source_db, staged_db)
            if _sha256_file(staged_db) != manifest.database_snapshot.sha256:
                raise RestoreStagingFailedError("The staged database hash is invalid.")

            for item in manifest.files:
                source_file = source / FILES_DIR_NAME / item.relative_path
                staged_file = files_dir / item.relative_path
                staged_file.parent.mkdir(parents=True, exist_ok=True)
                _copy_file_fsync(source_file, staged_file)
                if (
                    staged_file.stat().st_size != item.size_bytes
                    or _sha256_file(staged_file) != item.sha256
                ):
                    raise RestoreStagingFailedError("A staged file hash is invalid.")

            checks, database_status, file_status, reference_status = _verify_staged(
                staging_dir, manifest
            )
            plan = {
                "operation_id": operation_id,
                "backup_set_id": manifest.backup_set_id,
                "manifest_version": manifest.format_version,
                "status": (
                    RESTORE_STAGED_VERIFIED
                    if database_status == "valid"
                    and file_status == "valid"
                    and reference_status == "valid"
                    else RESTORE_STAGED_INVALID
                ),
                "file_count": manifest.file_count,
                "total_bytes": manifest.total_size_bytes,
                "database_status": database_status,
                "file_status": file_status,
                "reference_status": reference_status,
                "warnings": warnings,
            }
            verification = {
                "operation_id": operation_id,
                "backup_set_id": manifest.backup_set_id,
                "checks": [check.model_dump() for check in checks],
            }
            _write_json(staging_dir / "restore-plan.json", plan)
            _write_json(staging_dir / "verification.json", verification)

            if plan["status"] != RESTORE_STAGED_VERIFIED:
                _cleanup_directory(staging_dir)
                return RestoreResult(
                    operation_id=operation_id,
                    backup_set_id=manifest.backup_set_id,
                    manifest_version=manifest.format_version,
                    status=RESTORE_STAGED_INVALID,
                    staging_path=None,
                    file_count=manifest.file_count,
                    total_bytes=manifest.total_size_bytes,
                    database_status=database_status,
                    file_status=file_status,
                    reference_status=reference_status,
                    checks=checks,
                    warnings=warnings,
                    error_code="StagedVerificationFailed",
                    target_fingerprints=_target_fingerprints(request),
                )

            logger.info(
                "Restore staged operation_id=%s backup_set_id=%s status=%s",
                operation_id,
                manifest.backup_set_id,
                RESTORE_STAGED_VERIFIED,
            )
            return RestoreResult(
                operation_id=operation_id,
                backup_set_id=manifest.backup_set_id,
                manifest_version=manifest.format_version,
                status=RESTORE_STAGED_VERIFIED,
                staging_path=str(staging_dir),
                file_count=manifest.file_count,
                total_bytes=manifest.total_size_bytes,
                database_status=database_status,
                file_status=file_status,
                reference_status=reference_status,
                checks=checks,
                warnings=warnings,
                error_code=None,
                target_fingerprints=_target_fingerprints(request),
            )
        except Exception as exc:  # noqa: BLE001 - staging returns a safe result
            if staging_dir is not None:
                _cleanup_directory(staging_dir)
            logger.warning(
                "Restore staging failed operation_id=%s error=%s",
                operation_id,
                _safe_error_code(exc),
            )
            return RestoreResult(
                operation_id=operation_id,
                backup_set_id=manifest.backup_set_id,
                manifest_version=manifest.format_version,
                status=RESTORE_STAGING_FAILED,
                staging_path=None,
                file_count=manifest.file_count,
                total_bytes=manifest.total_size_bytes,
                database_status="not_checked",
                file_status="not_checked",
                reference_status="not_checked",
                checks=checks,
                warnings=warnings,
                error_code=_safe_error_code(exc),
                target_fingerprints=_target_fingerprints(request),
            )
