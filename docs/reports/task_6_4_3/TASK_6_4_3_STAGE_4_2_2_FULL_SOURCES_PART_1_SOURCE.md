# TASK 6.4.3 Stage 4.2.2 Full Sources — PART_1_SOURCE

Date: 2026-11-28  
Repository: `C:\projects\backup\1511\AI-ISO27001`

Complete source contents for the Stage 4.2.2 fail-closed rename intent correction. No abbreviations or ellipses.

## Source 1: `src/iso_assistant/services/restore_activation_service.py`

```text
"""Controlled activation and rollback for a verified Stage 4.1 restore candidate.

This module never claims cross-resource atomicity or power-loss durability. It
records every individual filesystem rename in an external, operation-specific,
append-only recovery journal, keeps a verified safety Backup Set, and rolls back
already-replaced resources by reversing the journaled renames when activation or
post-activation verification fails.

Reliability properties:

- A successful physical rename is tracked in memory immediately after
  ``os.rename`` returns, before any journal completion record is written. A
  journal failure therefore cannot hide a completed move from rollback.
- Journal writes are best-effort. A journal failure degrades the recovery
  evidence but never prevents a best-effort rollback from in-memory state.
- Each activation uses a new, exclusively created, operation-specific journal.
  Every record carries the operation ID, and recovery inspection rejects
  mixed-operation or malformed journals.
- Recovery inspection is read-only and never executes recovery.
"""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

from pydantic import BaseModel, ConfigDict, StrictBool, StrictStr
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

_CONFIRMATION_PREFIX = "RESTORE"

# The database and its WAL/SHM sidecars move as one set.
_DB_SUFFIXES: tuple[str, ...] = ("", "-wal", "-shm")
_SIDECAR_SUFFIXES: tuple[str, ...] = ("-wal", "-shm")

# Terminal journal events.
_TERMINAL_EVENTS = frozenset(
    {"activation_completed", "rollback_verified", "rollback_failed"}
)

_JOURNAL_DEGRADED_WARNING = (
    "Recovery journal is degraded; recovery evidence may be incomplete."
)


class RestoreActivationError(Exception):
    """Base error for safe activation failures."""


class RestoreActivationRejectedError(RestoreActivationError):
    """Raised when preflight rejects activation."""


class RestoreActivationFailedError(RestoreActivationError):
    """Raised when activation or verification fails."""


class RestoreRollbackFailedError(RestoreActivationError):
    """Raised when rollback cannot restore the previous state."""


class RestoreJournalError(RestoreActivationError):
    """Raised when the recovery journal cannot be created or is invalid."""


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
    journal_status: StrictStr
    warnings: list[str]
    error_code: StrictStr | None
    correlation_id: StrictStr | None
    recovery_state: StrictStr = "not_applicable"
    next_safe_step: StrictStr | None = None


@dataclass(frozen=True)
class RecoveryInspection:
    """Read-only analysis of an external recovery journal."""

    state: str
    journal_status: str
    operation_id: str | None
    last_event: str | None
    completed_renames: int = 0
    unresolved_renames: tuple[dict[str, Any], ...] = ()
    filesystem_observations: tuple[dict[str, Any], ...] = ()
    rollback_dir_exists: bool = False
    safety_backup_exists: bool = False
    next_safe_step: str | None = None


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
    rollback_dir: Path
    safety_destination: Path


@dataclass(frozen=True)
class _FileMove:
    """A single completed ``os.rename(src, dst)`` tracked in memory."""

    step: str
    kind: str
    src: Path
    dst: Path


@dataclass
class _RunState:
    """Mutable per-operation state shared across journal helpers."""

    journal_degraded: bool = False
    warnings: list[str] = field(default_factory=list)

    def degrade(self) -> None:
        self.journal_degraded = True
        if _JOURNAL_DEGRADED_WARNING not in self.warnings:
            self.warnings.append(_JOURNAL_DEGRADED_WARNING)


class _RecoveryJournal:
    """Append-only, operation-specific external journal.

    The journal is created exclusively: an existing path is rejected so a new
    operation can never append to another operation's journal.
    """

    def __init__(self, path: Path, operation_id: str) -> None:
        self.path = path
        self.operation_id = operation_id
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self._descriptor = os.open(
                self.path,
                os.O_WRONLY
                | os.O_CREAT
                | os.O_APPEND
                | os.O_EXCL
                | getattr(os, "O_BINARY", 0),
            )
        except FileExistsError as exc:
            raise RestoreJournalError(
                "The recovery journal path already exists."
            ) from exc

    def record(self, event: str, phase: str, **fields: Any) -> None:
        payload = {
            "event": event,
            "phase": phase,
            "operation_id": self.operation_id,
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


def _safe_record(
    journal: _RecoveryJournal | None,
    state: _RunState,
    event: str,
    phase: str,
    **fields: Any,
) -> bool:
    """Best-effort journal append. Returns False on degradation."""

    if journal is None:
        return False
    try:
        journal.record(event, phase, **fields)
        return True
    except Exception:  # noqa: BLE001 - journal failure must not abort recovery
        state.degrade()
        return False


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


def _validate_sidecar(path: Path) -> None:
    if _path_is_symlink_or_reparse(path):
        raise RestoreActivationRejectedError("A database sidecar is unsafe.")
    if path.exists() and not path.is_file():
        raise RestoreActivationRejectedError(
            "A database sidecar is not a regular file."
        )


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
    expected_sidecars: tuple[str, ...] | None = None,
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
    if expected_sidecars is not None:
        sidecars_ok = True
        for suffix in _SIDECAR_SUFFIXES:
            present = Path(str(live_db) + suffix).exists()
            if present != (suffix in expected_sidecars):
                sidecars_ok = False
                break
        checks.append(
            _status_check(
                "live_database_sidecar_set",
                sidecars_ok,
                "Live database sidecar set matches the staged set.",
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


def _iter_existing(base: Path, suffixes: tuple[str, ...]) -> list[Path]:
    return [
        Path(str(base) + suffix)
        for suffix in suffixes
        if Path(str(base) + suffix).exists()
    ]


def _journaled_rename(
    journal: _RecoveryJournal | None,
    state: _RunState,
    phase: str,
    step: str,
    kind: str,
    src: Path,
    dst: Path,
    completed: list[_FileMove],
    *,
    raise_on_journal_failure: bool,
) -> _FileMove:
    """Rename ``src`` to ``dst`` with a strict activation intent guarantee.

    For activation (``raise_on_journal_failure`` is True) the sequence is
    strict: the ``rename_started`` intent must be written and fsynced
    successfully before ``os.rename`` is called. If the intent record fails,
    no physical rename occurs and a controlled error is raised.

    For rollback (``raise_on_journal_failure`` is False) journaling is
    best-effort: a failed intent or completion record never blocks the
    physical rollback.

    In both modes the move is appended to ``completed`` as soon as
    ``os.rename`` succeeds, before the completion record is written, so a
    journal failure after a successful rename cannot hide the move.
    """

    started = _safe_record(
        journal,
        state,
        "rename_started",
        phase,
        step=step,
        kind=kind,
        src=str(src),
        dst=str(dst),
    )
    if not started and raise_on_journal_failure:
        # Fail closed: never rename without a persisted, fsynced intent.
        raise RestoreActivationFailedError(
            "Journal intent write failed before the physical rename."
        )
    os.rename(src, dst)
    move = _FileMove(step=step, kind=kind, src=src, dst=dst)
    completed.append(move)
    recorded = _safe_record(
        journal,
        state,
        "rename_completed",
        phase,
        step=step,
        kind=kind,
        src=str(src),
        dst=str(dst),
    )
    if not recorded and raise_on_journal_failure:
        raise RestoreActivationFailedError(
            "Journal completion failed after a successful rename."
        )
    return move


def _move_set(
    journal: _RecoveryJournal | None,
    state: _RunState,
    phase: str,
    step: str,
    kind: str,
    src_base: Path,
    dst_base: Path,
    suffixes: tuple[str, ...],
    completed: list[_FileMove],
    *,
    raise_on_journal_failure: bool,
) -> None:
    for src in _iter_existing(src_base, suffixes):
        if kind == "database" and src != src_base:
            _validate_sidecar(src)
        suffix = src.name[len(src_base.name) :]
        dst = Path(str(dst_base) + suffix)
        _journaled_rename(
            journal,
            state,
            phase,
            step,
            kind,
            src,
            dst,
            completed,
            raise_on_journal_failure=raise_on_journal_failure,
        )


def _reverse_moves(
    journal: _RecoveryJournal | None,
    state: _RunState,
    completed: list[_FileMove],
) -> None:
    for move in reversed(completed):
        _journaled_rename(
            journal,
            state,
            "rollback",
            f"rollback:{move.step}",
            move.kind,
            move.dst,
            move.src,
            completed,
            raise_on_journal_failure=False,
        )


def _safe_path_for_inspection(raw: str) -> Path | None:
    try:
        path = Path(raw)
    except (TypeError, ValueError):
        return None
    if not path.is_absolute():
        return None
    if _path_is_symlink_or_reparse(path):
        return None
    return path


def _observe_rename(src: Path, dst: Path) -> dict[str, Any]:
    src_exists = src.exists()
    dst_exists = dst.exists()
    if src_exists and not dst_exists:
        outcome = "not_applied"
    elif not src_exists and dst_exists:
        outcome = "applied"
    elif src_exists and dst_exists:
        outcome = "ambiguous"
    else:
        outcome = "unknown"
    return {
        "src": str(src),
        "dst": str(dst),
        "src_exists": src_exists,
        "dst_exists": dst_exists,
        "outcome": outcome,
    }


def inspect_recovery(
    journal_path: Path,
    operation_id: str,
    rollback_dir: Path,
    safety_destination: Path,
) -> RecoveryInspection:
    """Read-only analysis of an operation-specific recovery journal.

    This never writes to disk and never executes recovery. It validates that
    every record belongs to ``operation_id``, detects unresolved
    ``rename_started`` intents, and reports malformed or inconsistent evidence
    as ``invalid_evidence`` rather than guessing.
    """

    rollback_exists = rollback_dir.exists()
    safety_exists = safety_destination.exists()
    if not journal_path.is_file():
        return RecoveryInspection(
            state="no_journal",
            journal_status="missing",
            operation_id=operation_id,
            last_event=None,
            next_safe_step=(
                "No journal exists; verify live state manually before any action."
            ),
            rollback_dir_exists=rollback_exists,
            safety_backup_exists=safety_exists,
        )

    try:
        raw = journal_path.read_text(encoding="utf-8")
    except OSError:
        return RecoveryInspection(
            state="invalid_evidence",
            journal_status="invalid",
            operation_id=operation_id,
            last_event=None,
            next_safe_step=(
                "The journal cannot be read; investigate manually before any action."
            ),
            rollback_dir_exists=rollback_exists,
            safety_backup_exists=safety_exists,
        )

    events: list[dict[str, Any]] = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            return RecoveryInspection(
                state="invalid_evidence",
                journal_status="invalid",
                operation_id=operation_id,
                last_event=None,
                next_safe_step=(
                    "The journal contains a malformed record; investigate manually "
                    "before any action."
                ),
                rollback_dir_exists=rollback_exists,
                safety_backup_exists=safety_exists,
            )
        if not isinstance(record, dict) or record.get("operation_id") != operation_id:
            return RecoveryInspection(
                state="invalid_evidence",
                journal_status="invalid",
                operation_id=operation_id,
                last_event=None,
                next_safe_step=(
                    "The journal contains records from another operation; investigate "
                    "manually before any action."
                ),
                rollback_dir_exists=rollback_exists,
                safety_backup_exists=safety_exists,
            )
        events.append(record)

    last_event = events[-1].get("event") if events else None
    completed_renames = sum(
        1 for event in events if event.get("event") == "rename_completed"
    )

    # Pair rename_started with rename_completed by (step, src, dst).
    completions = {
        (event.get("step"), event.get("src"), event.get("dst"))
        for event in events
        if event.get("event") == "rename_completed"
    }
    unresolved: list[dict[str, Any]] = []
    observations: list[dict[str, Any]] = []
    for event in events:
        if event.get("event") != "rename_started":
            continue
        key = (event.get("step"), event.get("src"), event.get("dst"))
        if key in completions:
            continue
        src = _safe_path_for_inspection(event.get("src", ""))
        dst = _safe_path_for_inspection(event.get("dst", ""))
        if src is None or dst is None:
            unresolved.append(
                {
                    "step": event.get("step"),
                    "src": event.get("src"),
                    "dst": event.get("dst"),
                    "outcome": "unsafe_path",
                }
            )
            continue
        observation = _observe_rename(src, dst)
        observation["step"] = event.get("step")
        unresolved.append(observation)
        observations.append(observation)

    saw_rollback = any(event.get("phase") == "rollback" for event in events)
    terminal = [event for event in events if event.get("event") in _TERMINAL_EVENTS]

    if terminal:
        final = terminal[-1].get("event")
        if final == "activation_completed":
            state = "completed"
            step = "No action required; activation completed."
        elif final == "rollback_verified":
            state = "rollback_completed"
            step = "No action required; rollback verified the previous state."
        else:
            state = "rollback_failed"
            step = (
                "Rollback failed. Inspect the rollback directory and safety Backup "
                "Set, then restore manually from the safety Backup Set."
            )
        return RecoveryInspection(
            state=state,
            journal_status="ok",
            operation_id=operation_id,
            last_event=last_event,
            completed_renames=completed_renames,
            unresolved_renames=tuple(unresolved),
            filesystem_observations=tuple(observations),
            rollback_dir_exists=rollback_exists,
            safety_backup_exists=safety_exists,
            next_safe_step=step,
        )

    if unresolved:
        ambiguous = any(
            item.get("outcome") in ("ambiguous", "unknown", "unsafe_path")
            for item in unresolved
        )
        step = (
            "Unresolved rename intent detected; investigate the filesystem manually "
            "before any action. Do not run destructive commands."
            if ambiguous
            else "Unresolved rename intent detected; reverse the journaled rename from "
            "the recorded source/destination after manual review."
        )
        state = "incomplete_rollback" if saw_rollback else "incomplete_activation"
        return RecoveryInspection(
            state=state,
            journal_status="ok",
            operation_id=operation_id,
            last_event=last_event,
            completed_renames=completed_renames,
            unresolved_renames=tuple(unresolved),
            filesystem_observations=tuple(observations),
            rollback_dir_exists=rollback_exists,
            safety_backup_exists=safety_exists,
            next_safe_step=step,
        )

    state = "incomplete_rollback" if saw_rollback else "incomplete_activation"
    step = (
        "Rollback did not finish. Reverse the journaled renames from the rollback "
        "directory, or restore from the safety Backup Set."
        if saw_rollback
        else "Activation did not finish. Do not start the application. Reverse the "
        "journaled renames from the rollback directory, or restore from the safety "
        "Backup Set."
    )
    return RecoveryInspection(
        state=state,
        journal_status="ok",
        operation_id=operation_id,
        last_event=last_event,
        completed_renames=completed_renames,
        unresolved_renames=tuple(unresolved),
        filesystem_observations=tuple(observations),
        rollback_dir_exists=rollback_exists,
        safety_backup_exists=safety_exists,
        next_safe_step=step,
    )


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
        for suffix in _SIDECAR_SUFFIXES:
            sidecar = Path(str(database_target) + suffix)
            if sidecar.exists():
                _validate_sidecar(sidecar)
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

        rollback_dir = staging_parent / f"rollback-{operation_id}"
        safety_destination = (
            safety_parent / f"safety-backup-{manifest.backup_set_id}-{operation_id}"
        )

        # Same-volume validation now includes the database target and every
        # rename destination.
        for path in (
            staged,
            staging_parent,
            safety_parent,
            upload_target,
            export_target,
            database_target,
            rollback_dir,
            safety_destination,
        ):
            if not _same_volume(path, staged):
                raise RestoreActivationRejectedError(
                    "Staging, safety, targets, and rollback paths must share a volume."
                )

        # Protected-path overlap matrix. Intentionally related pairs (rollback
        # inside staging, safety destination inside safety parent) are allowed.
        targets = (
            ("database", database_target),
            ("uploads", upload_target),
            ("exports", export_target),
        )
        for index, (first_label, first) in enumerate(targets):
            for second_label, second in targets[index + 1 :]:
                if _paths_overlap(first, second):
                    raise RestoreActivationRejectedError(
                        f"Restore targets overlap: {first_label}/{second_label}."
                    )
        protected = (
            ("source", source),
            ("staged", staged),
            ("staging_parent", staging_parent),
            ("safety_parent", safety_parent),
            ("journal", journal_path),
            ("rollback_dir", rollback_dir),
            ("safety_destination", safety_destination),
        )
        for target_label, target in targets:
            for other_label, other in protected:
                if _paths_overlap(target, other):
                    raise RestoreActivationRejectedError(
                        f"A restore target overlaps a protected path: "
                        f"{target_label}/{other_label}."
                    )
        # Journal must not overlap source, staged, targets, safety, or rollback.
        for other_label, other in (
            ("source", source),
            ("staged", staged),
            ("staging_parent", staging_parent),
            ("safety_destination", safety_destination),
            ("rollback_dir", rollback_dir),
        ):
            if _paths_overlap(journal_path, other):
                raise RestoreActivationRejectedError(
                    f"The recovery journal overlaps a protected path: {other_label}."
                )
        # Rollback directory must not overlap source, staged, targets, safety, journal.
        for other_label, other in (
            ("source", source),
            ("staged", staged),
            ("safety_destination", safety_destination),
            ("journal", journal_path),
        ):
            if _paths_overlap(rollback_dir, other):
                raise RestoreActivationRejectedError(
                    f"The rollback directory overlaps a protected path: {other_label}."
                )
        for target_label, target in targets:
            if _paths_overlap(rollback_dir, target):
                raise RestoreActivationRejectedError(
                    f"The rollback directory overlaps a target: {target_label}."
                )
        # Safety destination must not overlap source, staged, targets, journal,
        # or rollback.
        for other_label, other in (
            ("source", source),
            ("staged", staged),
            ("journal", journal_path),
            ("rollback_dir", rollback_dir),
        ):
            if _paths_overlap(safety_destination, other):
                raise RestoreActivationRejectedError(
                    f"The safety Backup Set overlaps a protected path: {other_label}."
                )
        for target_label, target in targets:
            if _paths_overlap(safety_destination, target):
                raise RestoreActivationRejectedError(
                    f"The safety Backup Set overlaps a target: {target_label}."
                )
        # Staging parent must not overlap source, targets, journal, or the
        # safety destination. The staged candidate and rollback directory are
        # intentionally inside the staging parent.
        for other_label, other in (
            ("source", source),
            ("journal", journal_path),
            ("safety_destination", safety_destination),
        ):
            if _paths_overlap(staging_parent, other):
                raise RestoreActivationRejectedError(
                    f"The staging parent overlaps a protected path: {other_label}."
                )
        for target_label, target in targets:
            if _paths_overlap(staging_parent, target):
                raise RestoreActivationRejectedError(
                    f"The staging parent overlaps a target: {target_label}."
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
            rollback_dir=rollback_dir,
            safety_destination=safety_destination,
        )

    def activate(self, request: RestoreActivationRequest) -> RestoreActivationResult:
        operation_id = str(uuid.uuid4())
        correlation_id = (
            request.correlation_id or get_correlation_id() or str(uuid.uuid4())
        )
        state = _RunState()
        journal: _RecoveryJournal | None = None
        safety_backup_id: str | None = None
        safety_status = "not_checked"
        pre_checks: list[VerificationCheck] = []
        post_checks: list[VerificationCheck] = []
        rollback_status = "not_required"
        database_status = "not_started"
        upload_status = "not_started"
        export_status = "not_started"
        recovery_state = "not_applicable"
        next_safe_step: str | None = None
        warnings = [
            "Activation is not cross-resource atomic.",
            "Operator maintenance confirmation is an assertion, not proof of quiescence.",
            (
                "There is no application write gate; a new connection may be opened "
                "after the checked-out check and before replacement completes."
            ),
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
                    state,
                    warnings,
                    _safe_error_code(exc),
                    correlation_id,
                    recovery_state,
                    next_safe_step,
                )

            manifest = preflight.manifest
            rollback_dir = preflight.rollback_dir
            safety_destination = preflight.safety_destination
            completed: list[_FileMove] = []
            try:
                journal = _RecoveryJournal(
                    Path(os.path.abspath(request.journal_path.expanduser())),
                    operation_id,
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
                    state,
                    warnings,
                    _safe_error_code(exc),
                    correlation_id,
                    recovery_state,
                    next_safe_step,
                )

            try:
                _safe_record(
                    journal,
                    state,
                    "activation_started",
                    "activation",
                    operation_id=operation_id,
                    backup_set_id=manifest.backup_set_id,
                    operator_id=preflight.user_context.user_id,
                    correlation_id=correlation_id,
                )

                try:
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
                        raise RestoreActivationFailedError(
                            "Safety Backup Set is invalid."
                        )
                    _safe_record(
                        journal,
                        state,
                        "safety_backup_verified",
                        "activation",
                        operation_id=operation_id,
                        safety_backup_set_id=safety_backup_id,
                        safety_status=safety_status,
                    )
                except Exception as exc:  # noqa: BLE001 - activation returns safe results
                    _safe_record(
                        journal,
                        state,
                        "safety_backup_failed",
                        "activation",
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
                        state,
                        warnings,
                        _safe_error_code(exc),
                        correlation_id,
                        recovery_state,
                        next_safe_step,
                    )

                if rollback_dir.exists():
                    _safe_record(
                        journal,
                        state,
                        "activation_failed",
                        "activation",
                        operation_id=operation_id,
                        error_code="RollbackPathExists",
                    )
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
                        state,
                        warnings,
                        "RollbackPathExists",
                        correlation_id,
                        recovery_state,
                        next_safe_step,
                    )
                rollback_dir.mkdir()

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
                _safe_record(
                    journal,
                    state,
                    "staging_ready",
                    "activation",
                    operation_id=operation_id,
                )

                live_db = Path(os.path.abspath(request.database_target.expanduser()))
                live_uploads = Path(os.path.abspath(request.upload_target.expanduser()))
                live_exports = Path(os.path.abspath(request.export_target.expanduser()))
                if self.engine is not None:
                    self.engine.dispose()

                staged_sidecars = tuple(
                    suffix
                    for suffix in _SIDECAR_SUFFIXES
                    if Path(str(staged_db) + suffix).exists()
                )

                database_status = self._activate_database(
                    staged_db,
                    live_db,
                    rollback_dir,
                    journal,
                    state,
                    operation_id,
                    completed,
                )
                upload_status = self._activate_directory(
                    staged / FILES_DIR_NAME / UPLOADS_DIR_NAME,
                    live_uploads,
                    rollback_dir / UPLOADS_DIR_NAME,
                    journal,
                    state,
                    operation_id,
                    "upload",
                    completed,
                )
                export_status = self._activate_directory(
                    staged / FILES_DIR_NAME / EXPORTS_DIR_NAME,
                    live_exports,
                    rollback_dir / EXPORTS_DIR_NAME,
                    journal,
                    state,
                    operation_id,
                    "export",
                    completed,
                )

                post_checks = self._post_verify(
                    live_db,
                    live_uploads,
                    live_exports,
                    manifest,
                    expected_sidecars=staged_sidecars,
                )
                if any(check.status == "FAIL" for check in post_checks):
                    raise RestoreActivationFailedError(
                        "Post-activation verification failed."
                    )
                _safe_record(
                    journal,
                    state,
                    "activation_completed",
                    "activation",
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
                    state,
                    warnings,
                    None,
                    correlation_id,
                    recovery_state,
                    next_safe_step,
                )
            except Exception as exc:  # noqa: BLE001 - activation returns safe results
                _safe_record(
                    journal,
                    state,
                    "activation_failed",
                    "activation",
                    operation_id=operation_id,
                    failed_phase=self._phase(
                        database_status, upload_status, export_status
                    ),
                    error_code=_safe_error_code(exc),
                )
                rollback_status = self._rollback(
                    request,
                    rollback_dir,
                    safety_destination,
                    journal,
                    state,
                    operation_id,
                    completed,
                )
                status = (
                    RESTORE_ROLLBACK_COMPLETED
                    if rollback_status == "verified"
                    else RESTORE_ROLLBACK_FAILED
                )
                inspection = inspect_recovery(
                    Path(os.path.abspath(request.journal_path.expanduser())),
                    operation_id,
                    rollback_dir,
                    safety_destination,
                )
                recovery_state = inspection.state
                next_safe_step = inspection.next_safe_step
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
                    state,
                    warnings,
                    _safe_error_code(exc),
                    correlation_id,
                    recovery_state,
                    next_safe_step,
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
        state: _RunState,
        warnings: list[str],
        error_code: str | None,
        correlation_id: str | None,
        recovery_state: str = "not_applicable",
        next_safe_step: str | None = None,
    ) -> RestoreActivationResult:
        merged = list(warnings)
        for warning in state.warnings:
            if warning not in merged:
                merged.append(warning)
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
            journal_status="degraded" if state.journal_degraded else "ok",
            warnings=merged,
            error_code=error_code,
            correlation_id=correlation_id,
            recovery_state=recovery_state,
            next_safe_step=next_safe_step,
        )

    @staticmethod
    def _activate_database(
        staged_db: Path,
        live_db: Path,
        rollback_dir: Path,
        journal: _RecoveryJournal | None,
        state: _RunState,
        operation_id: str,
        completed: list[_FileMove],
    ) -> str:
        rollback_db = rollback_dir / SNAPSHOT_ARTIFACT_NAME
        _move_set(
            journal,
            state,
            "activation",
            "database_park",
            "database",
            live_db,
            rollback_db,
            _DB_SUFFIXES,
            completed,
            raise_on_journal_failure=True,
        )
        _move_set(
            journal,
            state,
            "activation",
            "database_install",
            "database",
            staged_db,
            live_db,
            _DB_SUFFIXES,
            completed,
            raise_on_journal_failure=True,
        )
        _safe_record(
            journal,
            state,
            "resource_activated",
            "activation",
            operation_id=operation_id,
            resource="database",
        )
        return "activated"

    @staticmethod
    def _activate_directory(
        staged_dir: Path,
        live_dir: Path,
        rollback_dir: Path,
        journal: _RecoveryJournal | None,
        state: _RunState,
        operation_id: str,
        label: str,
        completed: list[_FileMove],
    ) -> str:
        _move_set(
            journal,
            state,
            "activation",
            f"{label}_park",
            label,
            live_dir,
            rollback_dir,
            ("",),
            completed,
            raise_on_journal_failure=True,
        )
        _move_set(
            journal,
            state,
            "activation",
            f"{label}_install",
            label,
            staged_dir,
            live_dir,
            ("",),
            completed,
            raise_on_journal_failure=True,
        )
        _safe_record(
            journal,
            state,
            "resource_activated",
            "activation",
            operation_id=operation_id,
            resource=label,
        )
        return "activated"

    @staticmethod
    def _post_verify(
        live_db: Path,
        live_uploads: Path,
        live_exports: Path,
        manifest: BackupSetManifest,
        expected_sidecars: tuple[str, ...] = (),
    ) -> list[VerificationCheck]:
        checks = _verify_live_database(live_db, manifest, expected_sidecars)
        checks.extend(_verify_live_files(live_uploads, live_exports, manifest))
        checks.extend(
            _verify_live_references(live_db, live_uploads, live_exports, manifest)
        )
        try:
            connection = sqlite3.connect(
                f"file:{live_db}?mode=ro", uri=True, timeout=30
            )
            try:
                connection.execute("SELECT 1 FROM projects LIMIT 1").fetchall()
                checks.append(
                    _status_check(
                        "service_smoke",
                        True,
                        "A minimal read-only service query succeeded.",
                    )
                )
            finally:
                connection.close()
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
        state: _RunState,
        operation_id: str,
        completed: list[_FileMove],
    ) -> str:
        _safe_record(
            journal,
            state,
            "rollback_started",
            "rollback",
            operation_id=operation_id,
            completed_renames=len(completed),
        )
        try:
            _reverse_moves(journal, state, completed)
            safety_manifest = _read_manifest(safety_destination)
            live_db = Path(os.path.abspath(request.database_target.expanduser()))
            live_uploads = Path(os.path.abspath(request.upload_target.expanduser()))
            live_exports = Path(os.path.abspath(request.export_target.expanduser()))
            checks = _verify_live_database(live_db, safety_manifest)
            checks.extend(
                _verify_live_files(live_uploads, live_exports, safety_manifest)
            )
            checks.extend(
                _verify_live_references(
                    live_db, live_uploads, live_exports, safety_manifest
                )
            )
            if any(check.status == "FAIL" for check in checks):
                raise RestoreRollbackFailedError("Rollback verification failed.")
            _safe_record(
                journal,
                state,
                "rollback_verified",
                "rollback",
                operation_id=operation_id,
            )
            return "verified"
        except Exception as exc:  # noqa: BLE001 - activation returns safe results
            _safe_record(
                journal,
                state,
                "rollback_failed",
                "rollback",
                operation_id=operation_id,
                error_code=_safe_error_code(exc),
            )
            return "failed"
```
