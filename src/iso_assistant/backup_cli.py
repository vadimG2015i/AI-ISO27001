"""Administrative backup and restore CLI commands.

This module is a thin adapter over the existing Backup Set, Restore Staging, and
Restore Activation services. It performs no business validation of its own: all
path-safety, verification, RBAC, and journaling rules live in the services. The
trusted ``UserContext`` is produced by the CLI authentication wrapper and passed
to every service so RBAC is enforced at the service boundary.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from iso_assistant.constants import UserRole
from iso_assistant.domain_config import UserContext
from iso_assistant.services.backup_set_service import (
    BACKUP_SET_VERIFIED,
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


class BackupCLIError(Exception):
    """Safe CLI-facing backup/restore failure with an exit code."""

    def __init__(self, message: str, exit_code: int = 1) -> None:
        super().__init__(message)
        self.exit_code = exit_code


def _require_admin(context: UserContext) -> None:
    if context.role != UserRole.ADMINISTRATOR:
        raise BackupCLIError("Administrator role is required.")


def _print_checks(checks: list[Any]) -> None:
    for check in checks:
        print(f"  [{check.status}] {check.name}: {check.summary}")


def _engine() -> Any:
    from iso_assistant.db.connection import engine

    return engine


def create_backup(db: Session, context: UserContext, args: argparse.Namespace) -> int:
    """Create a verified Backup Set in an explicit destination directory."""

    _require_admin(context)
    if not args.offline_confirmed:
        raise BackupCLIError(
            "Offline operation must be confirmed with --offline-confirmed."
        )
    destination = Path(args.destination)
    result = BackupSetService().create(
        engine=_engine(),
        destination=destination,
        offline_confirmed=True,
        upload_dir=Path(args.upload_dir) if args.upload_dir else None,
        export_dir=Path(args.export_dir) if args.export_dir else None,
        user_context=context,
    )
    print(f"Backup Set created: {result.backup_set_id}")
    print(f"Status: {result.status}")
    print(f"Files: {result.file_count} ({result.total_size_bytes} bytes)")
    for check in result.checks:
        print(f"  {check}")
    for warning in result.warnings:
        print(f"Warning: {warning}")
    return 0


def verify_backup(db: Session, context: UserContext, args: argparse.Namespace) -> int:
    """Verify a Backup Set and print a safe summary."""

    _require_admin(context)
    result = BackupSetVerificationService().verify(
        Path(args.backup_set), user_context=context
    )
    print(f"Backup Set verification: {result.status}")
    _print_checks(result.checks)
    for warning in result.warnings:
        print(f"Warning: {warning}")
    return 0 if result.status == BACKUP_SET_VERIFIED else 1


def stage_restore(db: Session, context: UserContext, args: argparse.Namespace) -> int:
    """Run preflight and stage a restore candidate without touching live data."""

    _require_admin(context)
    if not args.operator_confirmed:
        raise BackupCLIError(
            "Operator confirmation is required with --operator-confirmed."
        )
    request = RestoreRequest(
        source_backup_set=Path(args.backup_set),
        database_target=Path(args.database_target),
        upload_target=Path(args.upload_target),
        export_target=Path(args.export_target),
        staging_parent=Path(args.staging_parent),
        operator_confirmed=True,
    )
    result = RestoreStagingService().stage(request, user_context=context)
    print(f"Restore staging: {result.status}")
    print(f"Operation ID: {result.operation_id}")
    print(f"Backup Set ID: {result.backup_set_id}")
    print(
        f"Files: {result.file_count} ({result.total_bytes} bytes) "
        f"db={result.database_status} files={result.file_status} "
        f"refs={result.reference_status}"
    )
    _print_checks(result.checks)
    for warning in result.warnings:
        print(f"Warning: {warning}")
    if result.staging_path:
        print(f"Staging path: {result.staging_path}")
    return 0 if result.status == "restore_staged_verified" else 1


def activate_restore(
    db: Session, context: UserContext, args: argparse.Namespace
) -> int:
    """Activate a staged restore after explicit operator confirmation."""

    _require_admin(context)
    if not args.maintenance_confirmed:
        raise BackupCLIError(
            "Maintenance/offline confirmation is required with --maintenance-confirmed."
        )
    backup_set_id = args.backup_set_id
    expected = f"RESTORE {backup_set_id}"
    if args.confirmation != expected:
        raise BackupCLIError(f"Confirmation must be exactly: {expected}")
    request = RestoreActivationRequest(
        source_backup_set=Path(args.backup_set),
        staged_restore_path=Path(args.staged_restore_path),
        database_target=Path(args.database_target),
        upload_target=Path(args.upload_target),
        export_target=Path(args.export_target),
        staging_parent=Path(args.staging_parent),
        safety_backup_parent=Path(args.safety_backup_parent),
        journal_path=Path(args.journal_path),
        user_context=context,
        maintenance_confirmed=True,
        confirmation_text=args.confirmation,
        backup_set_id=backup_set_id,
        correlation_id=args.correlation_id,
    )
    service = RestoreActivationService(engine=_engine())
    try:
        result = service.activate(request)
    finally:
        service.engine.dispose()
    print(f"Restore activation: {result.status}")
    print(f"Operation ID: {result.operation_id}")
    print(f"Rollback: {result.rollback_status} Journal: {result.journal_status}")
    if result.safety_backup_set_id:
        print(f"Safety Backup Set: {result.safety_backup_set_id}")
    if result.next_safe_step:
        print(f"Next safe step: {result.next_safe_step}")
    for warning in result.warnings:
        print(f"Warning: {warning}")
    return 0 if result.status == "restore_completed" else 1


def inspect_restore(db: Session, context: UserContext, args: argparse.Namespace) -> int:
    """Read-only analysis of an external recovery journal."""

    _require_admin(context)
    rollback_dir = Path(args.staging_parent) / f"rollback-{args.operation_id}"
    safety_destination = (
        Path(args.safety_backup_parent)
        / f"safety-backup-{args.backup_set_id}-{args.operation_id}"
    )
    inspection = inspect_recovery(
        Path(args.journal_path), args.operation_id, rollback_dir, safety_destination
    )
    print(f"Recovery state: {inspection.state}")
    print(f"Journal status: {inspection.journal_status}")
    print(f"Last event: {inspection.last_event}")
    print(f"Completed renames: {inspection.completed_renames}")
    for item in inspection.unresolved_renames:
        print(f"  Unresolved: {item}")
    if inspection.next_safe_step:
        print(f"Next safe step: {inspection.next_safe_step}")
    # Inspection is read-only and never authorizes recovery.
    return 0
