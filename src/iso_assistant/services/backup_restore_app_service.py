"""Application-service adapter for the Backup & Restore web workspace.

This is the only entry point the Streamlit UI uses. It is fail-closed: every
method requires a trusted administrator ``UserContext`` and delegates all
business rules, path-safety, verification, RBAC, and journaling to the existing
Backup Set, Restore Staging, and Restore Activation services. The UI never
touches SQLite or the filesystem directly.
"""

from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from iso_assistant.config import settings
from iso_assistant.constants import Permission, UserRole
from iso_assistant.domain_config import UserContext
from iso_assistant.services.backup_set_service import (
    BACKUP_SET_VERIFIED,
    MANIFEST_NAME,
    BackupSetManifest,
    BackupSetService,
    BackupSetVerificationService,
)
from iso_assistant.services.restore_activation_service import (
    RestoreActivationRequest,
    RestoreActivationService,
    inspect_recovery,
)
from iso_assistant.services.restore_staging_service import (
    RestoreRequest,
    RestoreStagingService,
)
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

_ACTIVATION_LOCKS: dict[str, threading.Lock] = {}
_ACTIVATION_LOCKS_GUARD = threading.Lock()


class BackupRestoreAccessError(PermissionError):
    """Raised when the caller is not a trusted administrator."""


@dataclass(frozen=True)
class BackupSummary:
    backup_set_id: str
    created_at: str
    status: str
    file_count: int
    total_size_bytes: int
    path: str


def require_admin(context: UserContext | None) -> UserContext:
    """Fail-closed administrator guard for every web operation."""

    if context is None:
        raise BackupRestoreAccessError("Authentication required.")
    if not context.is_trusted():
        raise BackupRestoreAccessError("A trusted session is required.")
    if context.role != UserRole.ADMINISTRATOR:
        raise BackupRestoreAccessError("Administrator role is required.")
    try:
        context.require_permission(Permission.RESTORE_EXECUTE)
    except PermissionError as exc:
        raise BackupRestoreAccessError(
            "The RESTORE_EXECUTE permission is required."
        ) from exc
    return context


def _safe_path(path: Path) -> Path:
    return Path(os.path.abspath(path.expanduser()))


def create_backup(
    context: UserContext | None,
    engine: Any,
    destination: Path,
    *,
    offline_confirmed: bool,
    upload_dir: Path | None = None,
    export_dir: Path | None = None,
) -> Any:
    require_admin(context)
    if not offline_confirmed:
        raise BackupRestoreAccessError("Offline/maintenance confirmation is required.")
    destination = _safe_path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    return BackupSetService().create(
        engine=engine,
        destination=destination,
        offline_confirmed=True,
        upload_dir=upload_dir,
        export_dir=export_dir,
        user_context=context,
    )


def verify_backup(context: UserContext | None, backup_set: Path) -> Any:
    require_admin(context)
    return BackupSetVerificationService().verify(
        _safe_path(backup_set), user_context=context
    )


def list_backups(context: UserContext | None, root: Path) -> list[BackupSummary]:
    """Read-only inventory of Backup Sets under an allowed root."""

    require_admin(context)
    root = _safe_path(root)
    summaries: list[BackupSummary] = []
    if not root.is_dir():
        return summaries
    for child in sorted(root.iterdir()):
        manifest_path = child / MANIFEST_NAME
        if not child.is_dir() or not manifest_path.is_file():
            continue
        try:
            manifest = BackupSetManifest.model_validate_json(manifest_path.read_bytes())
        except Exception:  # noqa: BLE001 - listing must not fail on a bad set
            logger.warning("Skipping unreadable Backup Set manifest under %s", child)
            continue
        summaries.append(
            BackupSummary(
                backup_set_id=manifest.backup_set_id,
                created_at=manifest.created_at.isoformat(),
                status=manifest.status,
                file_count=manifest.file_count,
                total_size_bytes=manifest.total_size_bytes,
                path=str(child),
            )
        )
    return summaries


def stage_restore(context: UserContext | None, request: RestoreRequest) -> Any:
    require_admin(context)
    request.staging_parent.mkdir(parents=True, exist_ok=True)
    return RestoreStagingService().stage(request, user_context=context)


def _activation_lock(backup_set_id: str) -> threading.Lock:
    with _ACTIVATION_LOCKS_GUARD:
        return _ACTIVATION_LOCKS.setdefault(backup_set_id, threading.Lock())


def activate_restore(
    context: UserContext | None,
    request: RestoreActivationRequest,
    engine: Any,
) -> Any:
    """Activate with a per-Backup-Set guard against double/concurrent runs."""

    require_admin(context)
    lock = _activation_lock(request.backup_set_id)
    if not lock.acquire(blocking=False):
        raise BackupRestoreAccessError(
            "Another activation for this Backup Set is already running."
        )
    service = RestoreActivationService(engine=engine)
    request.staging_parent.mkdir(parents=True, exist_ok=True)
    request.safety_backup_parent.mkdir(parents=True, exist_ok=True)
    request.journal_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        return service.activate(request)
    finally:
        service.engine.dispose()
        lock.release()


def inspect_recovery_state(
    context: UserContext | None,
    journal_path: Path,
    operation_id: str,
    rollback_dir: Path,
    safety_destination: Path,
) -> Any:
    require_admin(context)
    return inspect_recovery(
        _safe_path(journal_path), operation_id, rollback_dir, safety_destination
    )


def confirmation_phrase(backup_set_id: str) -> str:
    return f"RESTORE {backup_set_id}"


def is_valid_confirmation(backup_set_id: str, confirmation: str) -> bool:
    return confirmation == confirmation_phrase(backup_set_id)


def read_manifest(backup_set: Path) -> BackupSetManifest:
    return BackupSetManifest.model_validate_json(
        (_safe_path(backup_set) / MANIFEST_NAME).read_bytes()
    )


def is_verified(result: Any) -> bool:
    return getattr(result, "status", None) == BACKUP_SET_VERIFIED


def journal_operation_id(journal_path: Path) -> str | None:
    path = _safe_path(journal_path)
    if not path.is_file():
        return None
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if record.get("event") == "activation_started":
            return record.get("operation_id")
    return None


# ---------------------------------------------------------------------------
# Stage 5.3 operational readiness wrappers (fail-closed, service-layer only)
# ---------------------------------------------------------------------------


def operational_snapshot(context: UserContext | None) -> Any:
    from iso_assistant.services.backup_operations_service import MonitoringService

    require_admin(context)
    return MonitoringService().snapshot()


def retention_preview(context: UserContext | None) -> Any:
    from iso_assistant.services.backup_operations_service import (
        RetentionPolicy,
        RetentionService,
    )

    require_admin(context)
    return RetentionService().plan(settings.backup_root, RetentionPolicy.from_settings())


def retention_execute(
    context: UserContext | None, plan: Any, confirmation: str
) -> Any:
    from iso_assistant.services.backup_operations_service import RetentionService

    require_admin(context)
    return RetentionService().execute(
        plan, context, confirmation, root=settings.backup_root
    )


def run_restore_drill(
    context: UserContext | None, backup_set: Path | None = None
) -> Any:
    from iso_assistant.services.backup_operations_service import RestoreDrillService

    require_admin(context)
    return RestoreDrillService().run(context, backup_set=backup_set, system=False)


def scheduler_tick(context: UserContext | None, now: Any = None) -> Any:
    from iso_assistant.services.backup_operations_service import (
        BackupSchedulerService,
    )

    require_admin(context)
    return BackupSchedulerService().tick(now)


def list_notifications(context: UserContext | None) -> list[dict[str, Any]]:
    from iso_assistant.services.backup_operations_service import NotificationStore

    require_admin(context)
    return NotificationStore(
        settings.backup_operations_dir / "notifications.jsonl",
        settings.operational_notification_dedup_seconds,
    ).read_all()


def retention_confirmation_phrase(count: int) -> str:
    from iso_assistant.services.backup_operations_service import (
        confirmation_phrase_for_retention,
    )

    return confirmation_phrase_for_retention(count)


def is_valid_retention_confirmation(count: int, confirmation: str) -> bool:
    from iso_assistant.services.backup_operations_service import (
        is_valid_retention_confirmation as _valid,
    )

    return _valid(count, confirmation)
