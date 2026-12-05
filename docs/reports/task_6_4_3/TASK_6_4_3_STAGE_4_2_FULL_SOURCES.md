# TASK 6.4.3 Stage 4.2 Full Sources

Date: 2026-11-27  
Repository: `C:\projects\backup\1511\AI-ISO27001`

This appendix contains complete Stage 4.2 source, tests, and documentation changes.

## Appendix 1: Source — `src/iso_assistant/services/restore_activation_service.py`

```text
"""Controlled activation and rollback for a verified Stage 4.1 restore candidate.

This module never claims cross-resource atomicity. It records every phase in an
external recovery journal, keeps a verified safety Backup Set, and rolls back
already-replaced resources when activation or post-activation verification fails.
"""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

from pydantic import BaseModel, ConfigDict, StrictBool, StrictStr
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from iso_assistant.constants import Permission, UserRole
from iso_assistant.db.connection import SessionLocal
from iso_assistant.db.connection import engine as default_engine
from iso_assistant.domain_config import (
    UserContext,
    require_trusted_context,
    require_user_context,
)
from iso_assistant.services.backup_set_service import (
    BACKUP_SET_VERIFIED,
    DATABASE_DIR_NAME,
    EXPORTS_DIR_NAME,
    FILES_DIR_NAME,
    UPLOADS_DIR_NAME,
    BackupSetManifest,
    BackupSetVerificationService,
    _has_unsafe_parent,
    _path_is_symlink_or_reparse,
    _paths_overlap,
    _sha256_file,
)
from iso_assistant.services.database_backup_service import (
    ARTIFACT_NAME as SNAPSHOT_ARTIFACT_NAME,
)
from iso_assistant.services.database_backup_service import (
    VerificationCheck,
    _snapshot_schema_fingerprint,
)
from iso_assistant.services.restore_staging_service import (
    RESTORE_STAGED_VERIFIED,
    _verify_staged,
)
from iso_assistant.utils.correlation import get_correlation_id, use_correlation_id
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

RESTORE_ACTIVATION_REJECTED = "restore_activation_rejected"
RESTORE_SAFETY_BACKUP_FAILED = "restore_safety_backup_failed"
RESTORE_ACTIVATION_FAILED = "restore_activation_failed"
RESTORE_ROLLBACK_COMPLETED = "restore_rollback_completed"
RESTORE_ROLLBACK_FAILED = "restore_rollback_failed"
RESTORE_COMPLETED = "restore_completed"
RESTORE_COMPLETED_AUDIT_PENDING = "restore_completed_audit_pending"

_CONFIRMATION_PREFIX = "RESTORE"


class RestoreActivationError(Exception):
    """Base error for safe activation failures."""


class RestoreActivationRejectedError(RestoreActivationError):
    """Raised when preflight rejects activation."""


class RestoreActivationFailedError(RestoreActivationError):
    """Raised when activation or verification fails."""


class RestoreRollbackFailedError(RestoreActivationError):
    """Raised when rollback cannot restore the previous state."""


class RestoreActivationRequest(BaseModel):
    """Typed request for controlled restore activation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_backup_set: Path
    staged_restore_path: Path
    database_target: Path
    upload_target: Path
    export_target: Path
    staging_parent: Path
    safety_backup_parent: Path
    journal_path: Path
    user_context: Any
    maintenance_confirmed: StrictBool
    confirmation_text: StrictStr
    backup_set_id: StrictStr
    correlation_id: StrictStr | None = None


class RestoreActivationResult(BaseModel):
    """Structured activation result."""

    model_config = ConfigDict(frozen=True)

    operation_id: StrictStr
    backup_set_id: StrictStr | None
    status: StrictStr
    database_status: StrictStr
    upload_status: StrictStr
    export_status: StrictStr
    safety_backup_set_id: StrictStr | None
    safety_backup_status: StrictStr
    pre_activation_checks: list[VerificationCheck]
    post_activation_checks: list[VerificationCheck]
    rollback_status: StrictStr
    warnings: list[str]
    error_code: StrictStr | None
    correlation_id: StrictStr | None


@dataclass(frozen=True)
class _Reference:
    category: str
    record_type: str
    record_id: str
    raw_path: str
    content_hash: str


@dataclass(frozen=True)
class _Relocation:
    reference: _Reference
    relative_path: str
    target_path: Path


@dataclass
class _Preflight:
    manifest: BackupSetManifest
    user_context: UserContext
    relocations: tuple[_Relocation, ...]
    operation_id: str


class _RecoveryJournal:
    """Append-only external journal outside the database and live data."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._descriptor = os.open(
            self.path,
            os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_BINARY", 0),
        )

    def record(self, event: str, **fields: Any) -> None:
        payload = {
            "event": event,
            "timestamp": datetime.now(UTC).isoformat(),
            **fields,
        }
        data = (
            json.dumps(
                payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
            )
            + "\n"
        ).encode("utf-8")
        os.write(self._descriptor, data)
        os.fsync(self._descriptor)

    def close(self) -> None:
        try:
            os.close(self._descriptor)
        except OSError:
            pass


def _safe_error_code(exc: Exception) -> str:
    return type(exc).__name__


def _status_check(name: str, ok: bool, summary: str) -> VerificationCheck:
    return VerificationCheck(
        name=name,
        status="PASS" if ok else "FAIL",
        summary=summary,
    )


def _read_manifest(source: Path) -> BackupSetManifest:
    from iso_assistant.services.backup_set_service import MANIFEST_NAME

    return BackupSetManifest.model_validate_json((source / MANIFEST_NAME).read_bytes())


def _validate_directory(path: Path, operation: str) -> Path:
    absolute = Path(os.path.abspath(path.expanduser()))
    if _path_is_symlink_or_reparse(absolute) or not absolute.is_dir():
        raise RestoreActivationRejectedError(f"The {operation} path is unsafe.")
    if _has_unsafe_parent(absolute):
        raise RestoreActivationRejectedError(f"The {operation} parent is unsafe.")
    return absolute


def _validate_file_target(path: Path) -> Path:
    absolute = Path(os.path.abspath(path.expanduser()))
    if _path_is_symlink_or_reparse(absolute):
        raise RestoreActivationRejectedError("The database target is unsafe.")
    if _has_unsafe_parent(absolute):
        raise RestoreActivationRejectedError("The database target parent is unsafe.")
    if not absolute.parent.is_dir():
        raise RestoreActivationRejectedError("The database target parent is missing.")
    if absolute.exists() and absolute.is_dir():
        raise RestoreActivationRejectedError("The database target is a directory.")
    return absolute


def _same_volume(first: Path, second: Path) -> bool:
    first_path = first if first.exists() else first.parent
    second_path = second if second.exists() else second.parent
    try:
        return os.stat(first_path).st_dev == os.stat(second_path).st_dev
    except OSError:
        return False


def _staged_references(
    staged_db: Path,
) -> list[_Reference]:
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
    references: list[_Reference] = []
    for row in document_rows:
        references.append(
            _Reference("uploads", "document", str(row[0]), row[1] or "", row[2] or "")
        )
    for row in export_rows:
        references.append(
            _Reference(
                "exports",
                "assessment_report_export",
                str(row[0]),
                row[1] or "",
                row[2] or "",
            )
        )
    return references


def _plan_relocations(
    staged_db: Path,
    manifest: BackupSetManifest,
    upload_target: Path,
    export_target: Path,
) -> tuple[_Relocation, ...]:
    relocations: list[_Relocation] = []
    for reference in _staged_references(staged_db):
        if not reference.raw_path or not reference.content_hash:
            raise RestoreActivationRejectedError(
                "The staged database reference is incomplete."
            )
        basename = Path(reference.raw_path).name
        candidates = [
            item
            for item in manifest.files
            if item.category == reference.category
            and item.referenced
            and PurePosixPath(item.relative_path).name == basename
            and item.sha256.lower() == reference.content_hash.lower()
        ]
        if len(candidates) != 1:
            raise RestoreActivationRejectedError(
                "The staged database reference cannot be relocated unambiguously."
            )
        item = candidates[0]
        relative = PurePosixPath(item.relative_path).relative_to(item.category)
        root = upload_target if item.category == UPLOADS_DIR_NAME else export_target
        relocations.append(
            _Relocation(
                reference=reference,
                relative_path=item.relative_path,
                target_path=root / Path(*relative.parts),
            )
        )
    return tuple(relocations)


def _apply_relocations(staged_db: Path, relocations: tuple[_Relocation, ...]) -> None:
    connection = sqlite3.connect(staged_db, timeout=30)
    try:
        for relocation in relocations:
            table = (
                "documents"
                if relocation.reference.record_type == "document"
                else "assessment_report_exports"
            )
            column = (
                "stored_path"
                if relocation.reference.record_type == "document"
                else "storage_path"
            )
            connection.execute(
                f"UPDATE {table} SET {column} = ? WHERE id = ?",
                (str(relocation.target_path), relocation.reference.record_id),
            )
        connection.commit()
    finally:
        connection.close()


def _verify_live_database(
    live_db: Path,
    manifest: BackupSetManifest,
) -> list[VerificationCheck]:
    checks: list[VerificationCheck] = []
    connection = sqlite3.connect(f"file:{live_db}?mode=ro", uri=True, timeout=30)
    try:
        integrity = [
            str(row[0]) for row in connection.execute("PRAGMA integrity_check")
        ]
        foreign_keys = connection.execute("PRAGMA foreign_key_check").fetchall()
        tables = {
            str(row[0])
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
    finally:
        connection.close()
    checks.append(
        _status_check(
            "live_database_integrity",
            integrity == ["ok"],
            "Live SQLite integrity is ok.",
        )
    )
    checks.append(
        _status_check(
            "live_database_foreign_keys",
            not foreign_keys,
            "Live SQLite foreign-key check is clean.",
        )
    )
    try:
        schema = _snapshot_schema_fingerprint(live_db)
    except Exception:  # noqa: BLE001 - verification must return checks
        schema = ""
    checks.append(
        _status_check(
            "live_database_schema",
            schema == manifest.schema_fingerprint,
            "Live SQLite schema matches the restore manifest.",
        )
    )
    required = {"projects", "documents", "assessment_report_exports", "audit_logs"}
    checks.append(
        _status_check(
            "live_application_tables",
            required.issubset(tables),
            "Required application tables are present.",
        )
    )
    return checks


def _verify_live_files(
    upload_target: Path,
    export_target: Path,
    manifest: BackupSetManifest,
) -> list[VerificationCheck]:
    checks: list[VerificationCheck] = []
    files_ok = True
    for item in manifest.files:
        root = upload_target if item.category == UPLOADS_DIR_NAME else export_target
        relative = PurePosixPath(item.relative_path).relative_to(item.category)
        path = root / Path(*relative.parts)
        try:
            files_ok = (
                path.is_file()
                and path.stat().st_size == item.size_bytes
                and _sha256_file(path) == item.sha256
            )
        except Exception:  # noqa: BLE001 - verification must return checks
            files_ok = False
        if not files_ok:
            break
    checks.append(
        _status_check("live_file_hashes", files_ok, "Live files match the manifest.")
    )
    return checks


def _verify_live_references(
    live_db: Path,
    upload_target: Path,
    export_target: Path,
    manifest: BackupSetManifest,
) -> list[VerificationCheck]:
    try:
        references = _staged_references(live_db)
    except Exception:  # noqa: BLE001 - verification must return checks
        return [
            _status_check(
                "live_reference_consistency",
                False,
                "Live database references could not be read.",
            )
        ]
    files_ok = True
    resolved_paths: set[str] = set()
    for reference in references:
        root = (
            upload_target if reference.category == UPLOADS_DIR_NAME else export_target
        )
        path = Path(reference.raw_path)
        try:
            resolved = path.resolve(strict=False)
        except (OSError, RuntimeError):
            files_ok = False
            break
        if not resolved.is_relative_to(root.resolve()) or not resolved.is_file():
            files_ok = False
            break
        if _sha256_file(resolved) != reference.content_hash:
            files_ok = False
            break
        resolved_paths.add(str(resolved))
    return [
        _status_check(
            "live_reference_consistency",
            files_ok
            and len(resolved_paths) == sum(item.referenced for item in manifest.files),
            "Live database references resolve to restored files.",
        )
    ]


class RestoreActivationService:
    """Activate a staged restore candidate with a safety copy and rollback."""

    def __init__(
        self,
        *,
        session_factory: sessionmaker[Session] | None = None,
        engine: Any | None = None,
        backup_service: Any | None = None,
        verification_service: BackupSetVerificationService | None = None,
    ) -> None:
        self.session_factory = session_factory or SessionLocal
        self.engine = engine or default_engine
        self.backup_service = backup_service
        self.verification_service = (
            verification_service or BackupSetVerificationService()
        )

    def _authorize(self, request: RestoreActivationRequest) -> UserContext:
        context = require_user_context(request.user_context)
        if not context.is_trusted():
            raise RestoreActivationRejectedError(
                "A trusted session context is required."
            )
        db = self.session_factory()
        try:
            trusted = require_trusted_context(context, db=db)
        except Exception as exc:
            raise RestoreActivationRejectedError(
                "Session revalidation failed."
            ) from exc
        finally:
            db.close()
        if trusted.role != UserRole.ADMINISTRATOR:
            raise RestoreActivationRejectedError("Administrator role is required.")
        try:
            trusted.require_permission(Permission.RESTORE_EXECUTE)
        except Exception as exc:
            raise RestoreActivationRejectedError(
                "The RESTORE_EXECUTE permission is required."
            ) from exc
        return trusted

    def _preflight(
        self,
        request: RestoreActivationRequest,
        operation_id: str,
    ) -> _Preflight:
        trusted = self._authorize(request)
        expected = f"{_CONFIRMATION_PREFIX} {request.backup_set_id}"
        if request.confirmation_text != expected:
            raise RestoreActivationRejectedError(
                "Typed restore confirmation does not match."
            )
        if not request.maintenance_confirmed:
            raise RestoreActivationRejectedError(
                "Maintenance/offline confirmation is required."
            )

        source = _validate_directory(request.source_backup_set, "Backup Set source")
        staged = _validate_directory(request.staged_restore_path, "staged restore")
        database_target = _validate_file_target(request.database_target)
        upload_target = _validate_directory(request.upload_target, "upload target")
        export_target = _validate_directory(request.export_target, "export target")
        safety_parent = _validate_directory(
            request.safety_backup_parent, "safety backup parent"
        )
        staging_parent = _validate_directory(request.staging_parent, "staging parent")
        journal_path = Path(os.path.abspath(request.journal_path.expanduser()))
        if (
            _path_is_symlink_or_reparse(journal_path)
            or not journal_path.parent.is_dir()
        ):
            raise RestoreActivationRejectedError("The recovery journal path is unsafe.")
        if _has_unsafe_parent(journal_path):
            raise RestoreActivationRejectedError(
                "The recovery journal parent is unsafe."
            )

        verification = self.verification_service.verify(source)
        if verification.status != BACKUP_SET_VERIFIED:
            raise RestoreActivationRejectedError(
                "The source Backup Set is not verified."
            )
        manifest = _read_manifest(source)
        if manifest.backup_set_id != request.backup_set_id:
            raise RestoreActivationRejectedError("The Backup Set ID does not match.")

        plan_path = staged / "restore-plan.json"
        try:
            plan = json.loads(plan_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise RestoreActivationRejectedError(
                "The staged restore plan is invalid."
            ) from exc
        if plan.get("status") != RESTORE_STAGED_VERIFIED:
            raise RestoreActivationRejectedError("The staged restore is not verified.")

        staged_db = staged / DATABASE_DIR_NAME / SNAPSHOT_ARTIFACT_NAME
        _checks, database_status, file_status, reference_status = _verify_staged(
            staged, manifest
        )
        if (
            database_status != "valid"
            or file_status != "valid"
            or reference_status != "valid"
        ):
            raise RestoreActivationRejectedError(
                "The staged restore candidate is invalid."
            )
        if _sha256_file(staged_db) != manifest.database_snapshot.sha256:
            raise RestoreActivationRejectedError(
                "The staged database checksum is invalid."
            )
        if _snapshot_schema_fingerprint(staged_db) != manifest.schema_fingerprint:
            raise RestoreActivationRejectedError(
                "The staged database schema is invalid."
            )

        protected = (source, staged, staging_parent, safety_parent, journal_path)
        targets = (database_target, upload_target, export_target)
        for target in targets:
            for other in protected:
                if _paths_overlap(target, other):
                    raise RestoreActivationRejectedError(
                        "A restore target overlaps a protected path."
                    )
        for index, first in enumerate(targets):
            for second in targets[index + 1 :]:
                if _paths_overlap(first, second):
                    raise RestoreActivationRejectedError("Restore targets overlap.")
        if _paths_overlap(safety_parent, staged) or _paths_overlap(
            safety_parent, journal_path
        ):
            raise RestoreActivationRejectedError("Safety/journal paths overlap.")

        for path in (
            staged,
            staging_parent,
            safety_parent,
            upload_target,
            export_target,
        ):
            if not _same_volume(path, staged):
                raise RestoreActivationRejectedError(
                    "Staging, safety, and targets must share a volume."
                )

        relocations = _plan_relocations(
            staged_db, manifest, upload_target, export_target
        )
        if not relocations and any(item.referenced for item in manifest.files):
            raise RestoreActivationRejectedError(
                "No deterministic relocation was found."
            )

        if self.engine is not None:
            try:
                if self.engine.pool.checkedout() > 0:
                    raise RestoreActivationRejectedError(
                        "The application engine has checked-out connections."
                    )
            except RestoreActivationRejectedError:
                raise
            except Exception as exc:
                raise RestoreActivationRejectedError(
                    "Active connections could not be ruled out."
                ) from exc
        return _Preflight(
            manifest=manifest,
            user_context=trusted,
            relocations=relocations,
            operation_id=operation_id,
        )

    def activate(self, request: RestoreActivationRequest) -> RestoreActivationResult:
        operation_id = str(uuid.uuid4())
        correlation_id = (
            request.correlation_id or get_correlation_id() or str(uuid.uuid4())
        )
        journal: _RecoveryJournal | None = None
        safety_backup_id: str | None = None
        safety_status = "not_checked"
        pre_checks: list[VerificationCheck] = []
        post_checks: list[VerificationCheck] = []
        rollback_status = "not_required"
        database_status = "not_started"
        upload_status = "not_started"
        export_status = "not_started"
        warnings = [
            "Activation is not cross-resource atomic.",
            "Operator maintenance confirmation is an assertion, not proof of quiescence.",
            "Free-space checks are advisory.",
        ]

        with use_correlation_id(correlation_id):
            try:
                preflight = self._preflight(request, operation_id)
            except Exception as exc:  # noqa: BLE001 - activation returns safe results
                logger.warning(
                    "Restore activation rejected operation_id=%s error=%s",
                    operation_id,
                    _safe_error_code(exc),
                )
                return self._result(
                    operation_id,
                    request.backup_set_id,
                    RESTORE_ACTIVATION_REJECTED,
                    database_status,
                    upload_status,
                    export_status,
                    safety_backup_id,
                    safety_status,
                    pre_checks,
                    post_checks,
                    rollback_status,
                    warnings,
                    _safe_error_code(exc),
                    correlation_id,
                )

            manifest = preflight.manifest
            try:
                journal = _RecoveryJournal(
                    Path(os.path.abspath(request.journal_path.expanduser()))
                )
                journal.record(
                    "activation_started",
                    operation_id=operation_id,
                    backup_set_id=manifest.backup_set_id,
                    operator_id=preflight.user_context.user_id,
                    correlation_id=correlation_id,
                )
            except Exception as exc:  # noqa: BLE001 - activation returns safe results
                return self._result(
                    operation_id,
                    manifest.backup_set_id,
                    RESTORE_ACTIVATION_REJECTED,
                    database_status,
                    upload_status,
                    export_status,
                    safety_backup_id,
                    safety_status,
                    pre_checks,
                    post_checks,
                    rollback_status,
                    warnings,
                    _safe_error_code(exc),
                    correlation_id,
                )

            try:
                safety_parent = Path(
                    os.path.abspath(request.safety_backup_parent.expanduser())
                )
                safety_destination = (
                    safety_parent
                    / f"safety-backup-{manifest.backup_set_id}-{operation_id}"
                )
                if self.backup_service is not None:
                    backup_result = self.backup_service.create(
                        engine=self.engine,
                        destination=safety_destination,
                        offline_confirmed=True,
                        upload_dir=request.upload_target,
                        export_dir=request.export_target,
                    )
                else:
                    from iso_assistant.services.backup_set_service import (
                        BackupSetService,
                    )

                    backup_result = BackupSetService().create(
                        engine=self.engine,
                        destination=safety_destination,
                        offline_confirmed=True,
                        upload_dir=request.upload_target,
                        export_dir=request.export_target,
                    )
                safety_backup_id = backup_result.backup_set_id
                safety_verification = self.verification_service.verify(
                    safety_destination
                )
                safety_status = safety_verification.status
                if safety_status != BACKUP_SET_VERIFIED:
                    raise RestoreActivationFailedError("Safety Backup Set is invalid.")
                if journal is not None:
                    journal.record(
                        "safety_backup_verified",
                        operation_id=operation_id,
                        safety_backup_set_id=safety_backup_id,
                        safety_status=safety_status,
                    )
            except Exception as exc:  # noqa: BLE001 - activation returns safe results
                if journal is not None:
                    journal.record(
                        "safety_backup_failed",
                        operation_id=operation_id,
                        error_code=_safe_error_code(exc),
                    )
                return self._result(
                    operation_id,
                    manifest.backup_set_id,
                    RESTORE_SAFETY_BACKUP_FAILED,
                    database_status,
                    upload_status,
                    export_status,
                    safety_backup_id,
                    safety_status,
                    pre_checks,
                    post_checks,
                    rollback_status,
                    warnings,
                    _safe_error_code(exc),
                    correlation_id,
                )

            rollback_dir = (
                Path(os.path.abspath(request.staging_parent.expanduser()))
                / f"rollback-{operation_id}"
            )
            if rollback_dir.exists():
                return self._result(
                    operation_id,
                    manifest.backup_set_id,
                    RESTORE_ACTIVATION_FAILED,
                    database_status,
                    upload_status,
                    export_status,
                    safety_backup_id,
                    safety_status,
                    pre_checks,
                    post_checks,
                    rollback_status,
                    warnings,
                    "RollbackPathExists",
                    correlation_id,
                )
            rollback_dir.mkdir()

            try:
                staged = Path(os.path.abspath(request.staged_restore_path.expanduser()))
                staged_db = staged / DATABASE_DIR_NAME / SNAPSHOT_ARTIFACT_NAME
                _apply_relocations(staged_db, preflight.relocations)
                checks, database_status, file_status, reference_status = _verify_staged(
                    staged, manifest
                )
                pre_checks = checks
                if (
                    database_status != "valid"
                    or file_status != "valid"
                    or reference_status != "valid"
                ):
                    raise RestoreActivationFailedError(
                        "Staged relocation verification failed."
                    )
                if journal is not None:
                    journal.record("staging_ready", operation_id=operation_id)

                live_db = Path(os.path.abspath(request.database_target.expanduser()))
                live_uploads = Path(os.path.abspath(request.upload_target.expanduser()))
                live_exports = Path(os.path.abspath(request.export_target.expanduser()))
                if self.engine is not None:
                    self.engine.dispose()

                database_status = self._activate_database(
                    staged_db, live_db, rollback_dir, journal, operation_id
                )
                upload_status = self._activate_directory(
                    staged / FILES_DIR_NAME / UPLOADS_DIR_NAME,
                    live_uploads,
                    rollback_dir / UPLOADS_DIR_NAME,
                    journal,
                    operation_id,
                    "upload",
                )
                export_status = self._activate_directory(
                    staged / FILES_DIR_NAME / EXPORTS_DIR_NAME,
                    live_exports,
                    rollback_dir / EXPORTS_DIR_NAME,
                    journal,
                    operation_id,
                    "export",
                )

                post_checks = self._post_verify(
                    live_db, live_uploads, live_exports, manifest
                )
                if any(check.status == "FAIL" for check in post_checks):
                    raise RestoreActivationFailedError(
                        "Post-activation verification failed."
                    )
                if journal is not None:
                    journal.record(
                        "activation_completed",
                        operation_id=operation_id,
                        backup_set_id=manifest.backup_set_id,
                        safety_backup_set_id=safety_backup_id,
                    )
                return self._result(
                    operation_id,
                    manifest.backup_set_id,
                    RESTORE_COMPLETED,
                    database_status,
                    upload_status,
                    export_status,
                    safety_backup_id,
                    safety_status,
                    pre_checks,
                    post_checks,
                    rollback_status,
                    warnings,
                    None,
                    correlation_id,
                )
            except Exception as exc:  # noqa: BLE001 - activation returns safe results
                if journal is not None:
                    journal.record(
                        "activation_failed",
                        operation_id=operation_id,
                        phase=self._phase(
                            database_status, upload_status, export_status
                        ),
                        error_code=_safe_error_code(exc),
                    )
                rollback_status = self._rollback(
                    request,
                    rollback_dir,
                    safety_destination,
                    journal,
                    operation_id,
                    database_status,
                    upload_status,
                    export_status,
                )
                status = (
                    RESTORE_ROLLBACK_COMPLETED
                    if rollback_status == "verified"
                    else RESTORE_ROLLBACK_FAILED
                )
                return self._result(
                    operation_id,
                    manifest.backup_set_id,
                    status,
                    database_status,
                    upload_status,
                    export_status,
                    safety_backup_id,
                    safety_status,
                    pre_checks,
                    post_checks,
                    rollback_status,
                    warnings,
                    _safe_error_code(exc),
                    correlation_id,
                )
            finally:
                if journal is not None:
                    journal.close()

    @staticmethod
    def _phase(database: str, upload: str, export: str) -> str:
        if database == "activated":
            if upload == "activated":
                return "export"
            return "upload"
        return "database"

    @staticmethod
    def _result(
        operation_id: str,
        backup_set_id: str | None,
        status: str,
        database_status: str,
        upload_status: str,
        export_status: str,
        safety_backup_set_id: str | None,
        safety_status: str,
        pre_checks: list[VerificationCheck],
        post_checks: list[VerificationCheck],
        rollback_status: str,
        warnings: list[str],
        error_code: str | None,
        correlation_id: str | None,
    ) -> RestoreActivationResult:
        return RestoreActivationResult(
            operation_id=operation_id,
            backup_set_id=backup_set_id,
            status=status,
            database_status=database_status,
            upload_status=upload_status,
            export_status=export_status,
            safety_backup_set_id=safety_backup_set_id,
            safety_backup_status=safety_status,
            pre_activation_checks=pre_checks,
            post_activation_checks=post_checks,
            rollback_status=rollback_status,
            warnings=warnings,
            error_code=error_code,
            correlation_id=correlation_id,
        )

    @staticmethod
    def _activate_database(
        staged_db: Path,
        live_db: Path,
        rollback_dir: Path,
        journal: _RecoveryJournal | None,
        operation_id: str,
    ) -> str:
        rollback_db = rollback_dir / SNAPSHOT_ARTIFACT_NAME
        if live_db.exists():
            os.rename(live_db, rollback_db)
        for suffix in ("-wal", "-shm"):
            sidecar = Path(str(live_db) + suffix)
            if sidecar.exists():
                os.rename(sidecar, Path(str(rollback_db) + suffix))
        try:
            os.rename(staged_db, live_db)
        except Exception:
            if rollback_db.exists():
                os.rename(rollback_db, live_db)
            raise
        if journal is not None:
            journal.record("database_activated", operation_id=operation_id)
        return "activated"

    @staticmethod
    def _activate_directory(
        staged_dir: Path,
        live_dir: Path,
        rollback_dir: Path,
        journal: _RecoveryJournal | None,
        operation_id: str,
        label: str,
    ) -> str:
        if live_dir.exists():
            os.rename(live_dir, rollback_dir)
        try:
            os.rename(staged_dir, live_dir)
        except Exception:
            if rollback_dir.exists():
                os.rename(rollback_dir, live_dir)
            raise
        if journal is not None:
            journal.record(f"{label}_activated", operation_id=operation_id)
        return "activated"

    @staticmethod
    def _post_verify(
        live_db: Path,
        live_uploads: Path,
        live_exports: Path,
        manifest: BackupSetManifest,
    ) -> list[VerificationCheck]:
        checks = _verify_live_database(live_db, manifest)
        checks.extend(_verify_live_files(live_uploads, live_exports, manifest))
        checks.extend(
            _verify_live_references(live_db, live_uploads, live_exports, manifest)
        )
        try:
            engine = create_engine(f"sqlite:///{live_db}")
            try:
                with engine.connect() as connection:
                    connection.exec_driver_sql("SELECT 1 FROM projects LIMIT 1")
                checks.append(
                    _status_check(
                        "service_smoke",
                        True,
                        "A minimal read-only service query succeeded.",
                    )
                )
            finally:
                engine.dispose()
        except Exception:  # noqa: BLE001 - smoke failure must be a failed check
            checks.append(
                _status_check(
                    "service_smoke",
                    False,
                    "A minimal read-only service query failed.",
                )
            )
        return checks

    def _rollback(
        self,
        request: RestoreActivationRequest,
        rollback_dir: Path,
        safety_destination: Path,
        journal: _RecoveryJournal | None,
        operation_id: str,
        database_status: str,
        upload_status: str,
        export_status: str,
    ) -> str:
        try:
            live_db = Path(os.path.abspath(request.database_target.expanduser()))
            live_uploads = Path(os.path.abspath(request.upload_target.expanduser()))
            live_exports = Path(os.path.abspath(request.export_target.expanduser()))
            if export_status == "activated":
                self._rollback_directory(
                    live_exports,
                    rollback_dir / EXPORTS_DIR_NAME,
                    rollback_dir,
                    "failed-exports",
                )
            if upload_status == "activated":
                self._rollback_directory(
                    live_uploads,
                    rollback_dir / UPLOADS_DIR_NAME,
                    rollback_dir,
                    "failed-uploads",
                )
            if database_status == "activated":
                failed_db = rollback_dir / "failed-database.sqlite3"
                if live_db.exists():
                    os.rename(live_db, failed_db)
                rollback_db = rollback_dir / SNAPSHOT_ARTIFACT_NAME
                if rollback_db.exists():
                    os.rename(rollback_db, live_db)
                for suffix in ("-wal", "-shm"):
                    sidecar = Path(str(live_db) + suffix)
                    rollback_sidecar = Path(str(rollback_db) + suffix)
                    if rollback_sidecar.exists():
                        os.rename(rollback_sidecar, sidecar)
            safety_manifest = _read_manifest(safety_destination)
            checks = _verify_live_database(live_db, safety_manifest)
            checks.extend(
                _verify_live_files(live_uploads, live_exports, safety_manifest)
            )
            if any(check.status == "FAIL" for check in checks):
                raise RestoreRollbackFailedError("Rollback verification failed.")
            if journal is not None:
                journal.record("rollback_verified", operation_id=operation_id)
            return "verified"
        except Exception as exc:  # noqa: BLE001 - activation returns safe results
            if journal is not None:
                journal.record(
                    "rollback_failed",
                    operation_id=operation_id,
                    error_code=_safe_error_code(exc),
                )
            return "failed"

    @staticmethod
    def _rollback_directory(
        live_dir: Path,
        rollback_dir: Path,
        parent: Path,
        failed_name: str,
    ) -> None:
        if live_dir.exists():
            os.rename(live_dir, parent / failed_name)
        if rollback_dir.exists():
            os.rename(rollback_dir, live_dir)
```

## Appendix 2: Source — `src/iso_assistant/services/restore_staging_service.py`

```text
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

    def stage(self, request: RestoreRequest) -> RestoreResult:
        """Run read-only preflight and create an isolated restore candidate."""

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
```

## Appendix 3: Source — `src/iso_assistant/constants.py`

```text
"""Domain constants and enumerations for ISO/IEC 27001:2022 Compliance.

Note: In accordance with copyright compliance, this module contains only public
taxonomies, structural clause numbers, standard control identifiers, and domain enums.
No copyrighted verbatim standard text is contained here.
"""

from enum import Enum


class StandardClause(str, Enum):
    """Mandatory Management System clauses in ISO/IEC 27001:2022."""

    CLAUSE_4 = "Clause 4: Context of the Organization"
    CLAUSE_5 = "Clause 5: Leadership"
    CLAUSE_6 = "Clause 6: Planning"
    CLAUSE_7 = "Clause 7: Support"
    CLAUSE_8 = "Clause 8: Operation"
    CLAUSE_9 = "Clause 9: Performance Evaluation"
    CLAUSE_10 = "Clause 10: Improvement"


class AnnexATheme(str, Enum):
    """The 4 reorganized control themes of ISO/IEC 27001:2022 Annex A."""

    ORGANIZATIONAL = "Organizational Controls (A.5)"
    PEOPLE = "People Controls (A.6)"
    PHYSICAL = "Physical Controls (A.7)"
    TECHNOLOGICAL = "Technological Controls (A.8)"


class ComplianceStatus(str, Enum):
    """Compliance assessment result for an individual control or clause.

    Supports both legacy values (Compliant, Partially Compliant, Non-Compliant, Not Applicable)
    and full Phase 3 evidence-first target taxonomy.
    """

    COMPLIANT = "Compliant"
    PARTIALLY_COMPLIANT = "Partially Compliant"
    NON_COMPLIANT = "Non-Compliant"
    NOT_APPLICABLE = "Not Applicable"
    NOT_ASSESSED = "Not Assessed"
    INFORMATION_ABSENT = "Information Absent"
    INSUFFICIENT_EVIDENCE = "Insufficient Evidence"
    OUT_OF_SCOPE = "Out of Scope"


class GapAssessmentWorkflowStatus(str, Enum):
    """Lifecycle workflow state for Gap Assessment evaluations."""

    NOT_ASSESSED = "NOT_ASSESSED"
    AI_DRAFT = "AI_DRAFT"
    UNDER_REVIEW = "UNDER_REVIEW"
    APPROVED_HUMAN = "APPROVED_HUMAN"
    REJECTED_HUMAN = "REJECTED_HUMAN"


class RiskStatus(str, Enum):
    """Lifecycle status of an identified security risk."""

    OPEN = "Open"
    IN_PROGRESS = "In Progress"
    PENDING_EFFECTIVENESS_REVIEW = "Pending Effectiveness Review"
    TREATED = "Treated"
    ACCEPTED = "Accepted"
    CLOSED = "Closed"


class SoAWorkflowStatus(str, Enum):
    """Lifecycle workflow status for Statement of Applicability items."""

    DRAFT = "Draft"
    UNDER_REVIEW = "Under Review"
    APPROVED = "Approved"
    SUPERSEDED = "Superseded"


class UserRole(str, Enum):
    """Role-based access control roles for ISMS management."""

    ANALYST = "ISMS_ANALYST"
    RISK_OWNER = "RISK_OWNER"
    AUDITOR = "ISMS_AUDITOR"
    ADMINISTRATOR = "ADMINISTRATOR"


class Permission(str, Enum):
    """Granular permissions governing compliance actions."""

    VIEW_PROJECT = "VIEW_PROJECT"
    UPLOAD_DOCUMENT = "UPLOAD_DOCUMENT"
    DELETE_DOCUMENT = "DELETE_DOCUMENT"
    RUN_ANALYSIS = "RUN_ANALYSIS"
    REVIEW_GAP_ASSESSMENT = "REVIEW_GAP_ASSESSMENT"
    APPROVE_GAP_ASSESSMENT = "APPROVE_GAP_ASSESSMENT"
    CREATE_RISK = "CREATE_RISK"
    UPDATE_RISK = "UPDATE_RISK"
    ACCEPT_RISK = "ACCEPT_RISK"
    UPDATE_SOA = "UPDATE_SOA"
    VERIFY_SOA = "VERIFY_SOA"
    ADMIN_CONFIG = "ADMIN_CONFIG"
    RESTORE_EXECUTE = "RESTORE_EXECUTE"


# Mapping from UserRole to granted Permissions
ROLE_PERMISSIONS: dict[UserRole, set[Permission]] = {
    UserRole.ANALYST: {
        Permission.VIEW_PROJECT,
        Permission.UPLOAD_DOCUMENT,
        Permission.DELETE_DOCUMENT,
        Permission.RUN_ANALYSIS,
        Permission.CREATE_RISK,
        Permission.UPDATE_RISK,
        Permission.UPDATE_SOA,
    },
    UserRole.RISK_OWNER: {
        Permission.VIEW_PROJECT,
        Permission.CREATE_RISK,
        Permission.UPDATE_RISK,
        Permission.ACCEPT_RISK,
    },
    UserRole.AUDITOR: {
        Permission.VIEW_PROJECT,
        Permission.REVIEW_GAP_ASSESSMENT,
        Permission.APPROVE_GAP_ASSESSMENT,
        Permission.VERIFY_SOA,
    },
    UserRole.ADMINISTRATOR: set(Permission),
}


class MembershipStatus(str, Enum):
    """Lifecycle status of a user's membership in a project."""

    ACTIVE = "ACTIVE"
    INVITED = "INVITED"
    SUSPENDED = "SUSPENDED"
    REVOKED = "REVOKED"


class AuthMethod(str, Enum):
    """Authentication method associated with a local user identity."""

    LOCAL_PASSWORD = "LOCAL_PASSWORD"
    OIDC = "OIDC"
    LDAP = "LDAP"


class SecurityEventType(str, Enum):
    """Security events recorded outside the project-scoped compliance audit log."""

    LOGIN_SUCCEEDED = "LOGIN_SUCCEEDED"
    LOGIN_FAILED = "LOGIN_FAILED"
    ACCOUNT_LOCKED = "ACCOUNT_LOCKED"
    LOGOUT = "LOGOUT"
    PASSWORD_CHANGED = "PASSWORD_CHANGED"
    PASSWORD_RESET_BY_ADMIN = "PASSWORD_RESET_BY_ADMIN"
    ADMIN_BOOTSTRAPPED = "ADMIN_BOOTSTRAPPED"
    USER_CREATED = "USER_CREATED"
    USER_ACTIVATED = "USER_ACTIVATED"
    USER_DEACTIVATED = "USER_DEACTIVATED"
    MEMBERSHIP_GRANTED = "MEMBERSHIP_GRANTED"
    MEMBERSHIP_REVOKED = "MEMBERSHIP_REVOKED"
    ROLE_CHANGED = "ROLE_CHANGED"


class RiskLikelihood(int, Enum):
    """Likelihood rating 1-5 aligned with ISO 27005 5x5 matrix."""

    RARE = 1
    UNLIKELY = 2
    POSSIBLE = 3
    LIKELY = 4
    ALMOST_CERTAIN = 5


class RiskImpact(int, Enum):
    """Impact rating 1-5 aligned with ISO 27005 5x5 matrix."""

    INSIGNIFICANT = 1
    MINOR = 2
    MODERATE = 3
    MAJOR = 4
    CATASTROPHIC = 5


# Descriptive text definitions for 5x5 Likelihood and Impact scales
LIKELIHOOD_DESCRIPTIONS: dict[int, str] = {
    1: "Rare: May occur only in exceptional circumstances (e.g. once every 5+ years)",
    2: "Unlikely: Could occur at some time (e.g. once every 2-5 years)",
    3: "Possible: Might occur at some time (e.g. once a year)",
    4: "Likely: Will probably occur in most circumstances (e.g. multiple times per year)",
    5: "Almost Certain: Expected to occur in most circumstances (e.g. monthly or continuous)",
}

IMPACT_DESCRIPTIONS: dict[int, str] = {
    1: "Insignificant: Negligible financial, operational, or legal impact; no data breach",
    2: "Minor: Minor localized disruption; minor non-sensitive data exposure; low financial loss",
    3: "Moderate: Noticeable operational disruption; localized customer impact; moderate breach",
    4: "Major: Severe operational stoppage; regulatory violation; significant breach of confidential data",
    5: "Catastrophic: Long-term business insolvency; severe regulatory fines; catastrophic multi-system breach",
}


class ReviewStatus(str, Enum):
    """Lifecycle state separating AI-generated assessments from human approvals."""

    AI_DRAFT = "AI Draft"
    UNDER_REVIEW = "Under Review"
    APPROVED_HUMAN = "Human Approved"
    REJECTED_HUMAN = "Human Rejected"


class RiskTreatmentStrategy(str, Enum):
    """ISO 27005 / ISO 31000 aligned risk treatment strategies."""

    MITIGATE = "Mitigate"
    AVOID = "Avoid"
    TRANSFER = "Transfer"
    ACCEPT = "Accept"


class CIAProperty(str, Enum):
    """Information security properties."""

    CONFIDENTIALITY = "Confidentiality"
    INTEGRITY = "Integrity"
    AVAILABILITY = "Availability"
    CONFIDENTIALITY_INTEGRITY = "Confidentiality & Integrity"
    ALL = "Confidentiality, Integrity & Availability"


class AuditAction(str, Enum):
    """Action types recorded in the tamper-evident audit log."""

    DOCUMENT_UPLOAD = "DOCUMENT_UPLOAD"
    DOCUMENT_DELETE = "DOCUMENT_DELETE"
    ASSESSMENT_AI_GENERATED = "ASSESSMENT_AI_GENERATED"
    ASSESSMENT_HUMAN_APPROVED = "ASSESSMENT_HUMAN_APPROVED"
    ASSESSMENT_HUMAN_REVISED = "ASSESSMENT_HUMAN_REVISED"
    ASSESSMENT_HUMAN_REJECTED = "ASSESSMENT_HUMAN_REJECTED"
    ASSESSMENT_REPORT_GENERATED = "ASSESSMENT_REPORT_GENERATED"
    ASSESSMENT_REPORT_EXPORTED = "ASSESSMENT_REPORT_EXPORTED"
    ASSESSMENT_REPORT_EXPORT_DOWNLOADED = "ASSESSMENT_REPORT_EXPORT_DOWNLOADED"
    ASSESSMENT_REPORT_EXPORT_FAILED = "ASSESSMENT_REPORT_EXPORT_FAILED"
    RISK_CREATED = "RISK_CREATED"
    RISK_ASSESSED = "RISK_ASSESSED"
    RISK_TREATMENT_PLANNED = "RISK_TREATMENT_PLANNED"
    RISK_SUBMITTED_FOR_REVIEW = "RISK_SUBMITTED_FOR_REVIEW"
    RISK_TREATMENT_REVIEWED = "RISK_TREATMENT_REVIEWED"
    RISK_ACCEPTED = "RISK_ACCEPTED"
    RISK_CLOSED = "RISK_CLOSED"
    RISK_FINDING_LINKED = "RISK_FINDING_LINKED"
    RISK_FINDING_UNLINKED = "RISK_FINDING_UNLINKED"
    TREATMENT_ACTION_CREATED = "TREATMENT_ACTION_CREATED"
    TREATMENT_ACTION_UPDATED = "TREATMENT_ACTION_UPDATED"
    TREATMENT_ACTION_ASSIGNED = "TREATMENT_ACTION_ASSIGNED"
    TREATMENT_ACTION_STATUS_CHANGED = "TREATMENT_ACTION_STATUS_CHANGED"
    TREATMENT_ACTION_COMPLETED = "TREATMENT_ACTION_COMPLETED"
    TREATMENT_ACTION_BLOCKED = "TREATMENT_ACTION_BLOCKED"
    RISK_REVIEW_SCHEDULED = "RISK_REVIEW_SCHEDULED"
    RISK_REVIEW_PERFORMED = "RISK_REVIEW_PERFORMED"
    RESIDUAL_RISK_ASSESSED = "RESIDUAL_RISK_ASSESSED"
    RISK_ACCEPTANCE_REVIEWED = "RISK_ACCEPTANCE_REVIEWED"
    RISK_ESCALATED = "RISK_ESCALATED"
    RISK_ESCALATION_RESOLVED = "RISK_ESCALATION_RESOLVED"
    RISK_UPDATED = "RISK_UPDATED"
    RISK_TREATED = "RISK_TREATED"
    RISK_AI_DRAFT_GENERATED = "RISK_AI_DRAFT_GENERATED"
    RISK_AI_DRAFT_FAILED = "RISK_AI_DRAFT_FAILED"
    SOA_INITIALIZED = "SOA_INITIALIZED"
    SOA_DECISION_UPDATED = "SOA_DECISION_UPDATED"
    SOA_VERIFIED = "SOA_VERIFIED"
    CONTROL_MAPPED = "CONTROL_MAPPED"
    WORKFLOW_STARTED = "WORKFLOW_STARTED"
    WORKFLOW_COMPLETED = "WORKFLOW_COMPLETED"
    WORKFLOW_FAILED = "WORKFLOW_FAILED"
    WORKFLOW_RECOVERED = "WORKFLOW_RECOVERED"


class RiskLevel(str, Enum):
    """Qualitative risk categorization based on inherent/residual score."""

    VERY_LOW = "Very Low"  # 1 - 4
    LOW = "Low"  # 5 - 8
    MEDIUM = "Medium"  # 9 - 14
    HIGH = "High"  # 15 - 19
    CRITICAL = "Critical"  # 20 - 25


def calculate_risk_level(score: int) -> RiskLevel:
    """Classify a 1-25 risk score into a qualitative risk band."""
    if score >= 20:
        return RiskLevel.CRITICAL
    if score >= 15:
        return RiskLevel.HIGH
    if score >= 9:
        return RiskLevel.MEDIUM
    if score >= 5:
        return RiskLevel.LOW
    return RiskLevel.VERY_LOW
```

## Appendix 4: Test — `tests/unit/test_restore_activation_service.py`

```text
"""Focused tests for Stage 4.2 activation authorization and preflight."""

from __future__ import annotations

from pathlib import Path

from iso_assistant.constants import UserRole
from iso_assistant.domain_config import UserContext
from iso_assistant.services import restore_activation_service as module
from iso_assistant.services.backup_set_service import (
    BackupSetVerificationResult,
    BackupSetVerificationService,
)
from iso_assistant.services.restore_activation_service import (
    RESTORE_ACTIVATION_REJECTED,
    RestoreActivationRequest,
    RestoreActivationService,
)

_ADMIN = UserContext(user_id="admin", role=UserRole.ADMINISTRATOR, session_id="session")


def _request(tmp_path: Path, **overrides) -> RestoreActivationRequest:
    values = {
        "source_backup_set": tmp_path / "backup",
        "staged_restore_path": tmp_path / "staging" / "candidate",
        "database_target": tmp_path / "live.db",
        "upload_target": tmp_path / "live-uploads",
        "export_target": tmp_path / "live-exports",
        "staging_parent": tmp_path / "staging",
        "safety_backup_parent": tmp_path / "safety",
        "journal_path": tmp_path / "journal.jsonl",
        "user_context": _ADMIN,
        "maintenance_confirmed": True,
        "confirmation_text": "RESTORE set-1",
        "backup_set_id": "set-1",
        "correlation_id": "test",
    }
    values.update(overrides)
    return RestoreActivationRequest(**values)


def test_missing_trusted_context_is_rejected(tmp_path):
    service = RestoreActivationService(engine=object())
    result = service.activate(_request(tmp_path, user_context=None))
    assert result.status == RESTORE_ACTIVATION_REJECTED
    assert result.error_code


def test_non_administrator_is_rejected(tmp_path, monkeypatch):
    service = RestoreActivationService(engine=object())
    analyst = UserContext(
        user_id="analyst", role=UserRole.ANALYST, session_id="session"
    )
    monkeypatch.setattr(
        module,
        "require_trusted_context",
        lambda _context, db=None: analyst,
    )
    result = service.activate(_request(tmp_path))
    assert result.status == RESTORE_ACTIVATION_REJECTED
    assert result.error_code == "RestoreActivationRejectedError"


def test_wrong_confirmation_is_rejected(tmp_path, monkeypatch):
    service = RestoreActivationService(engine=object())
    monkeypatch.setattr(
        module,
        "require_trusted_context",
        lambda _context, db=None: _ADMIN,
    )
    result = service.activate(_request(tmp_path, confirmation_text="RESTORE wrong"))
    assert result.status == RESTORE_ACTIVATION_REJECTED


def test_wrong_backup_set_id_is_rejected(tmp_path, monkeypatch):
    service = RestoreActivationService(engine=object())
    monkeypatch.setattr(
        module,
        "require_trusted_context",
        lambda _context, db=None: _ADMIN,
    )
    result = service.activate(
        _request(tmp_path, confirmation_text="RESTORE other", backup_set_id="other")
    )
    assert result.status == RESTORE_ACTIVATION_REJECTED


def test_maintenance_confirmation_is_required(tmp_path, monkeypatch):
    service = RestoreActivationService(engine=object())
    monkeypatch.setattr(
        module,
        "require_trusted_context",
        lambda _context, db=None: _ADMIN,
    )
    result = service.activate(_request(tmp_path, maintenance_confirmed=False))
    assert result.status == RESTORE_ACTIVATION_REJECTED
    assert result.error_code == "RestoreActivationRejectedError"


def test_unverified_staging_is_rejected(tmp_path, monkeypatch):
    service = RestoreActivationService(engine=object())
    monkeypatch.setattr(
        module,
        "require_trusted_context",
        lambda _context, db=None: _ADMIN,
    )
    monkeypatch.setattr(
        BackupSetVerificationService,
        "verify",
        lambda self, _source: BackupSetVerificationResult(
            backup_set_id="set-1",
            status="backup_set_invalid",
            checks=[],
            warnings=[],
        ),
    )
    result = service.activate(_request(tmp_path))
    assert result.status == RESTORE_ACTIVATION_REJECTED
```

## Appendix 5: Test — `tests/integration/test_restore_activation_service.py`

```text
"""Integration tests for controlled restore activation and rollback."""

from __future__ import annotations

import hashlib
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from iso_assistant.constants import UserRole
from iso_assistant.db import models  # noqa: F401
from iso_assistant.db.connection import Base
from iso_assistant.db.models import Document, Project
from iso_assistant.domain_config import UserContext
from iso_assistant.services import restore_activation_service as module
from iso_assistant.services.backup_set_service import BackupSetService
from iso_assistant.services.restore_activation_service import (
    RESTORE_COMPLETED,
    RESTORE_ROLLBACK_COMPLETED,
    RESTORE_ROLLBACK_FAILED,
    RESTORE_SAFETY_BACKUP_FAILED,
    RestoreActivationRequest,
    RestoreActivationService,
)
from iso_assistant.services.restore_staging_service import (
    RestoreRequest,
    RestoreStagingService,
)

_ADMIN = UserContext(user_id="admin", role=UserRole.ADMINISTRATOR, session_id="session")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _seed(path: Path, name: str, upload: Path, export: Path) -> None:
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        project = Project(name=name, organization_name=name)
        db.add(project)
        db.flush()
        db.add(
            Document(
                project_id=project.id,
                filename="a.pdf",
                stored_path=str(upload),
                file_type="PDF",
                file_extension=".pdf",
                file_hash=_sha(upload),
                file_size_bytes=upload.stat().st_size,
            )
        )
        db.commit()
    engine.dispose()


def _prepare(tmp_path: Path):
    live_db = tmp_path / "live.db"
    live_uploads = tmp_path / "live-uploads"
    live_exports = tmp_path / "live-exports"
    incoming_uploads = tmp_path / "incoming-uploads"
    incoming_exports = tmp_path / "incoming-exports"
    staging = tmp_path / "staging"
    safety = tmp_path / "safety"
    for directory in (
        live_uploads,
        live_exports,
        incoming_uploads,
        incoming_exports,
        staging,
        safety,
    ):
        directory.mkdir()
    (live_uploads / "a.pdf").write_bytes(b"old")
    (live_exports / "r.pdf").write_bytes(b"old-export")
    (incoming_uploads / "a.pdf").write_bytes(b"incoming")
    (incoming_exports / "r.pdf").write_bytes(b"incoming-export")
    _seed(live_db, "OLD", live_uploads / "a.pdf", live_exports / "r.pdf")
    incoming_db = tmp_path / "incoming.db"
    _seed(incoming_db, "NEW", incoming_uploads / "a.pdf", incoming_exports / "r.pdf")
    incoming_engine = create_engine(f"sqlite:///{incoming_db}")
    backup = tmp_path / "incoming-backup"
    BackupSetService().create(
        engine=incoming_engine,
        destination=backup,
        offline_confirmed=True,
        upload_dir=incoming_uploads,
        export_dir=incoming_exports,
    )
    incoming_engine.dispose()
    staged = RestoreStagingService().stage(
        RestoreRequest(
            source_backup_set=backup,
            database_target=live_db,
            upload_target=live_uploads,
            export_target=live_exports,
            staging_parent=staging,
            operator_confirmed=True,
        )
    )
    assert staged.staging_path is not None
    request = RestoreActivationRequest(
        source_backup_set=backup,
        staged_restore_path=Path(staged.staging_path),
        database_target=live_db,
        upload_target=live_uploads,
        export_target=live_exports,
        staging_parent=staging,
        safety_backup_parent=safety,
        journal_path=tmp_path / "journal.jsonl",
        user_context=_ADMIN,
        maintenance_confirmed=True,
        confirmation_text=f"RESTORE {staged.backup_set_id}",
        backup_set_id=staged.backup_set_id,
        correlation_id="integration",
    )
    return request, live_db, live_uploads, live_exports, backup, staging, safety


def _service(tmp_path: Path, request: RestoreActivationRequest):
    service = RestoreActivationService(
        engine=create_engine(f"sqlite:///{request.database_target}"),
        backup_service=BackupSetService(),
    )
    service._authorize = lambda _request: _ADMIN
    return service


def test_successful_activation_replaces_live_state_and_keeps_safety(tmp_path):
    request, live_db, live_uploads, live_exports, backup, _staging, safety = _prepare(
        tmp_path
    )
    service = _service(tmp_path, request)
    result = service.activate(request)
    service.engine.dispose()

    assert result.status == RESTORE_COMPLETED
    assert result.database_status == "activated"
    assert result.upload_status == "activated"
    assert result.export_status == "activated"
    assert result.safety_backup_set_id
    assert result.safety_backup_status == "backup_set_verified"
    assert (live_uploads / "a.pdf").read_bytes() == b"incoming"
    assert (live_exports / "r.pdf").read_bytes() == b"incoming-export"
    assert b"NEW" in live_db.read_bytes()
    assert request.journal_path.is_file()
    journal = request.journal_path.read_text(encoding="utf-8")
    assert "activation_completed" in journal
    assert "safety_backup_verified" in journal
    assert len(list(safety.glob("safety-backup-*"))) == 1
    assert backup.is_dir()


def test_safety_backup_failure_leaves_live_untouched(tmp_path, monkeypatch):
    request, live_db, live_uploads, _live_exports, _backup, _staging, _safety = (
        _prepare(tmp_path)
    )
    before = (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes())
    service = _service(tmp_path, request)

    def fail_backup(**_kwargs):
        raise RuntimeError("safety failed")

    monkeypatch.setattr(service.backup_service, "create", fail_backup)
    result = service.activate(request)
    service.engine.dispose()

    assert result.status == RESTORE_SAFETY_BACKUP_FAILED
    assert (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes()) == before


def test_post_activation_failure_rolls_back(tmp_path, monkeypatch):
    request, live_db, live_uploads, _live_exports, _backup, _staging, _safety = (
        _prepare(tmp_path)
    )
    before = (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes())
    service = _service(tmp_path, request)
    monkeypatch.setattr(
        module.RestoreActivationService,
        "_post_verify",
        lambda *_args: [module._status_check("forced", False, "forced failure")],
    )
    result = service.activate(request)
    service.engine.dispose()

    assert result.status == RESTORE_ROLLBACK_COMPLETED
    assert result.rollback_status == "verified"
    assert (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes()) == before


def test_failure_during_upload_activation_rolls_back(tmp_path, monkeypatch):
    request, live_db, live_uploads, _live_exports, _backup, _staging, _safety = (
        _prepare(tmp_path)
    )
    before = (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes())
    service = _service(tmp_path, request)
    original = module.RestoreActivationService._activate_directory

    def fail_upload(staged, live, rollback, journal, operation_id, label):
        if label == "upload":
            original(service, staged, live, rollback, journal, operation_id, label)
            raise RuntimeError("upload activation failed")
        return original(service, staged, live, rollback, journal, operation_id, label)

    monkeypatch.setattr(
        module.RestoreActivationService, "_activate_directory", fail_upload
    )
    result = service.activate(request)
    service.engine.dispose()

    assert result.status == RESTORE_ROLLBACK_COMPLETED
    assert (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes()) == before


def test_rollback_failure_preserves_artifacts(tmp_path, monkeypatch):
    request, _live_db, _live_uploads, _live_exports, _backup, _staging, safety = (
        _prepare(tmp_path)
    )
    service = _service(tmp_path, request)
    monkeypatch.setattr(
        module,
        "_verify_live_database",
        lambda *_args: [module._status_check("forced", False, "forced failure")],
    )
    monkeypatch.setattr(
        module.RestoreActivationService,
        "_rollback",
        lambda *_args, **_kwargs: "failed",
    )
    result = service.activate(request)
    service.engine.dispose()

    assert result.status == RESTORE_ROLLBACK_FAILED
    assert result.rollback_status == "failed"
    assert len(list(safety.glob("safety-backup-*"))) == 1
    assert request.journal_path.is_file()
    assert "activation_failed" in request.journal_path.read_text(encoding="utf-8")
```

## Appendix 6: Test — `tests/unit/test_restore_staging_service.py`

```text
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
```

## Appendix 7: Doc — `docs/architecture/BACKUP_RESTORE_ARCHITECTURE.md`

```text
# Backup, Restore & Recovery Architecture

Status: design specification plus Stage 2/2.1/2.2/3/3.1 Backup Set 
implementation, Stage 4.1 restore staging, and Stage 4.2 controlled activation with 
safety copy and rollback. No retention, scheduling, CLI, or UI is implemented.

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

### Stage 4.1 restore staging status

Stage 4.1 adds `RestoreStagingService` in `src/iso_assistant/services/restore_staging_service.py`. It performs read-only preflight and creates an isolated restore candidate. It does not replace, delete, rename, or overwrite the live database, upload directory, or export directory.

Preflight:

- requires typed operator confirmation;
- runs the existing `BackupSetVerificationService` and requires `backup_set_verified`;
- validates manifest format and relative paths;
- validates database target as a file path and upload/export targets as directory paths;
- rejects target overlap, source overlap, staging overlap, unsafe symlink/reparse-point components, and insufficient reliably detected free space;
- uses canonical, case-insensitive path comparison on Windows.

Staging layout:

```text
restore-staging-<operation-id>-<random>/
  database/
    database.sqlite3
  files/
    uploads/...
    exports/...
  restore-plan.json
  verification.json
```

The staging directory is created exclusively under an approved staging parent. The embedded DB is copied, files are copied with preserved relative paths, sizes and SHA-256 are verified, SQLite `integrity_check` is run read-only, the staged schema fingerprint is compared with the manifest, and staged DB file references are checked against the staged inventory.

Manifest v1 does not store original absolute source paths. Staged references are therefore matched by category and unique basename, and the referenced content hash must match the manifest SHA-256. Ambiguous or missing references fail closed.

`restore_staged_verified` means only that a restore candidate is ready for Stage 4.2. It is not a completed restore. Activation, live replacement, safety copies, and rollback are deferred.

Stage 4.1 remains offline-only and does not prove quiescence. No universal filesystem or power-loss guarantee is claimed.

### Stage 4.2 controlled activation status

Stage 4.2 adds `RestoreActivationService` in `src/iso_assistant/services/restore_activation_service.py`. It activates a Stage 4.1 verified candidate with a verified safety Backup Set, an external recovery journal, and best-effort rollback of already-replaced resources.

Activation preflight:

- requires a trusted, revalidated administrator session with the `RESTORE_EXECUTE` permission;
- requires typed `RESTORE <backup_set_id>` confirmation and maintenance/offline confirmation;
- re-verifies the source Backup Set and the staged candidate (`restore-plan.json`, staged DB checksum, schema fingerprint, staged integrity/foreign-key/file/reference checks);
- rejects target overlap with protected paths, target overlap with each other, unsafe symlink/reparse-point components, and cross-volume staging/safety/targets;
- requires no checked-out application engine connections.

Activation sequence:

1. Append `activation_started` to the external journal.
2. Create and verify a safety Backup Set of the current live state.
3. Relocate staged DB references to the live target paths and re-verify the staged candidate.
4. Dispose the application engine, then rename the live database (with `-wal`/`-shm` sidecars) into the rollback directory and rename the staged database into place.
5. Rename the live upload and export directories into the rollback directory and rename the staged directories into place.
6. Run post-activation verification (live DB integrity/foreign-key/schema/tables, live file hashes, live reference consistency, minimal read-only service smoke).

Rollback:

- on any activation or post-verification failure, already-replaced resources are restored from the rollback directory in reverse order (export, upload, database with sidecars);
- the restored live state is verified against the safety Backup Set manifest;
- `restore_rollback_completed` means rollback verified; `restore_rollback_failed` means the previous state could not be restored and artifacts are preserved for manual recovery.

Stage 4.2 does not claim cross-resource atomicity. The journal, safety Backup Set, and rollback directory are the recovery evidence. `restore_completed` is not a claim of power-loss durability.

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

## Appendix 8: Doc — `docs/deployment/BACKUP_RESTORE_POLICY.md`

```text
# Backup & Recovery Policy

Status: proposed policy for TASK 6.4.3 Stage 4.2. No values are approved 
production requirements.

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

### Stage 4.1 restore staging rules

- Stage 4.1 is preparation only. It never replaces the live database, upload directory, or export directory.
- Restore requires typed operator confirmation, a verified Backup Set, safe target paths, and a staging parent outside the Backup Set and live targets.
- Database targets must be file paths; upload/export targets must be directory paths. Targets must not overlap each other or the Backup Set.
- Staging uses an exclusive unique directory. Existing staging content is never reused or deleted.
- The staged DB is checked read-only for `integrity_check` and schema fingerprint. Staged files are size/hash checked. Staged DB references must resolve to staged files with matching content hashes.
- Manifest v1 lacks original absolute paths; reference matching uses category plus unique basename and fails closed on ambiguity.
- `restore_staged_verified` is not a completed restore. Activation, live replacement, safety copies, and rollback belong to Stage 4.2.
- Cleanup removes only the current operation's staging directory. Live data and the source Backup Set remain unchanged.
- Offline/quiescence limitations remain; free-space checks are advisory.

### Stage 4.2 activation rules

- Activation requires a trusted, revalidated administrator session with the `RESTORE_EXECUTE` permission, typed `RESTORE <backup_set_id>` confirmation, and maintenance/offline confirmation.
- Activation re-verifies the source Backup Set and the staged candidate before touching live data, and requires no checked-out application engine connections.
- A verified safety Backup Set of the current live state is created before any replacement.
- Live database, upload, and export replacement use rename into a per-operation rollback directory; the staged candidate is renamed into place.
- Post-activation verification covers live DB integrity, foreign keys, schema, required tables, file hashes, reference consistency, and a minimal read-only service smoke query.
- On failure, already-replaced resources are rolled back in reverse order and the restored state is verified against the safety manifest. `restore_rollback_failed` preserves artifacts for manual recovery.
- Activation is not cross-resource atomic. The external journal, safety Backup Set, and rollback directory are the recovery evidence.
- `restore_completed` is not a claim of power-loss durability. Retention, scheduling, CLI, and UI remain out of scope.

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
