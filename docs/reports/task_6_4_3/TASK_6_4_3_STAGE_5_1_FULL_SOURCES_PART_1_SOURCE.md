# TASK 6.4.3 Stage 5.1 Full Sources — PART_1_SOURCE

Date: 2026-11-28  
Repository: `C:\projects\backup\1511\AI-ISO27001`

Complete source contents for the Stage 5.1 admin CLI. No abbreviations or ellipses.

## Source 1: `src/iso_assistant/backup_cli.py`

```text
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
```

## Source 2: `src/iso_assistant/cli.py`

```text
"""Command-line administration for the local ISO 27001 assistant.

Only local-filesystem operator commands are exposed here. Passwords and session
tokens are never accepted as command-line arguments or environment variables.
Passwords are read with ``getpass`` so terminal echo is disabled.

Administrative commands authenticate through ``AuthenticationService`` to obtain a
trusted, DB-derived ``UserContext``. Temporary administrative sessions are
revoked after the command completes; the ``change-password`` command preserves
its verified session because the service revokes all other sessions.
"""

from __future__ import annotations

import argparse
import getpass
import sys
from collections.abc import Callable, Sequence

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from iso_assistant import backup_cli
from iso_assistant.config import DatabaseConfigurationError

try:
    from iso_assistant.db.connection import (
        DatabaseSchemaError,
        SessionLocal,
        engine,
        init_db,
    )
except DatabaseConfigurationError as exc:
    print(f"Error: {exc}", file=sys.stderr)
    raise SystemExit(1) from exc

from iso_assistant.constants import UserRole
from iso_assistant.domain_config import UserContext
from iso_assistant.security.authentication import (
    AuthenticationError,
    AuthenticationService,
    InvalidSessionError,
)
from iso_assistant.security.bootstrap import (
    BootstrapError,
    BootstrapService,
    validate_password_confirmation,
)
from iso_assistant.security.password_hasher import PasswordPolicyError
from iso_assistant.security.user_management import (
    UserManagementAuthorizationError,
    UserManagementConflictError,
    UserManagementError,
    UserManagementInputError,
    UserManagementNotFoundError,
    UserManagementService,
)


class CLIError(Exception):
    """Safe CLI-facing failure with an exit code."""


class CLIInputError(CLIError):
    """Raised for invalid or incomplete operator input."""


class CLIAuthorizationError(CLIError):
    """Raised when interactive authentication or authorization fails."""


def _print_error(message: str) -> None:
    print(f"Error: {message}", file=sys.stderr)


def _prompt_required(label: str) -> str:
    value = input(label).strip()
    if not value:
        raise CLIInputError(f"{label.rstrip(': ')} is required.")
    return value


def _prompt_optional(label: str) -> str | None:
    value = input(label).strip()
    return value or None


def _prompt_password(label: str) -> str:
    value = getpass.getpass(label)
    if not value:
        raise CLIInputError(f"{label.rstrip(': ')} is required.")
    return value


def _prompt_password_with_confirmation(label: str = "Password: ") -> str:
    password = _prompt_password(label)
    confirmation = _prompt_password("Confirm password: ")
    try:
        validate_password_confirmation(password, confirmation)
    except BootstrapError as exc:
        raise CLIInputError(str(exc)) from exc
    return password


def _prompt_yes_no(label: str) -> bool:
    answer = input(f"{label} [y/N]: ").strip().lower()
    return answer in {"y", "yes"}


def _prompt_credentials() -> tuple[str, str, str]:
    """Prompts for bootstrap username and password twice, without echoing the password."""

    username = input("Administrator username: ")
    password = getpass.getpass("Administrator password: ")
    confirmation = getpass.getpass("Confirm password: ")
    return username, password, confirmation


def _prompt_bootstrap_credentials() -> tuple[str, str, str]:
    """Compatibility alias for bootstrap credential prompting."""

    return _prompt_credentials()


def _prompt_admin_auth() -> tuple[str, str]:
    print("Administrator authentication required.")
    username = _prompt_required("Username: ")
    password = _prompt_password("Password: ")
    return username, password


def _prompt_user_auth() -> tuple[str, str]:
    print("Authentication required.")
    username = _prompt_required("Username: ")
    password = _prompt_password("Password: ")
    return username, password


def _open_session() -> Session:
    init_db()
    return SessionLocal()


def _with_temp_admin_session(
    operation: Callable[[Session, UserContext], int],
) -> int:
    """Authenticates an administrator and revokes the temporary CLI session."""

    username, password = _prompt_admin_auth()
    token: str | None = None
    db = _open_session()
    try:
        auth = AuthenticationService(db)
        try:
            token = auth.authenticate(username, password)
        except AuthenticationError:
            raise CLIAuthorizationError("Invalid username or password.") from None

        try:
            context = auth.validate_session(token)
        except InvalidSessionError:
            raise CLIAuthorizationError("Invalid username or password.") from None

        if context.role != UserRole.ADMINISTRATOR:
            raise CLIAuthorizationError(
                "Administrator role is required for this operation."
            )

        return operation(db, context)
    finally:
        try:
            if token is not None:
                AuthenticationService(db).logout(token)
        except Exception:  # noqa: BLE001
            db.rollback()
        db.close()


def _bootstrap_admin(_args: argparse.Namespace) -> int:
    """Runs the interactive first-administrator bootstrap command."""

    try:
        username, password, confirmation = _prompt_credentials()
        validate_password_confirmation(password, confirmation)

        init_db()
        db = SessionLocal()
        try:
            user = BootstrapService(db).bootstrap_admin(username, password)
            created_username = user.username
        finally:
            db.close()

        print(f"Administrator '{created_username}' created.")
        print("The password must be changed on first login.")
        return 0
    except (BootstrapError, PasswordPolicyError, DatabaseSchemaError) as exc:
        _print_error(str(exc))
        return 1
    except SQLAlchemyError:
        _print_error("Bootstrap failed due to a database error.")
        return 1
    except KeyboardInterrupt:
        print("Bootstrap cancelled.", file=sys.stderr)
        return 130


def _create_user(args: argparse.Namespace) -> int:
    def operation(db: Session, context: UserContext) -> int:
        username = _prompt_required("New username: ")
        display_name = _prompt_required("Display name: ")
        email = _prompt_optional("Email (optional): ")
        role = _prompt_required("Global role: ")
        password = _prompt_password_with_confirmation("New user password: ")

        project_ids = list(args.project_id or [])
        user = UserManagementService(db).create_user(
            context,
            username=username,
            display_name=display_name,
            email=email,
            global_role=role,
            password=password,
            project_ids=project_ids,
        )
        print(f"User '{user.username}' created.")
        return 0

    return _with_temp_admin_session(operation)


def _list_users(_args: argparse.Namespace) -> int:
    def operation(db: Session, context: UserContext) -> int:
        users = UserManagementService(db).list_users(context)
        if not users:
            print("No users found.")
            return 0
        print("username\tdisplay_name\tglobal_role\tis_active\tmust_change_password")
        for user in users:
            print(
                f"{user['username']}\t{user['display_name']}\t{user['global_role']}\t"
                f"{str(user['is_active']).lower()}\t{str(user['must_change_password']).lower()}"
            )
        return 0

    return _with_temp_admin_session(operation)


def _show_user(args: argparse.Namespace) -> int:
    def operation(db: Session, context: UserContext) -> int:
        details = UserManagementService(db).get_user(context, args.username)
        for key in (
            "username",
            "display_name",
            "email",
            "global_role",
            "is_active",
            "must_change_password",
            "created_at",
            "updated_at",
            "deactivated_at",
            "last_login_at",
        ):
            print(f"{key}: {details.get(key)}")

        memberships = details.get("memberships", [])
        if not memberships:
            print("memberships: none")
            return 0

        print("memberships:")
        print("project_id\tproject_name\tstatus\tcreated_at\tupdated_at")
        for membership in memberships:
            print(
                f"{membership['project_id']}\t{membership.get('project_name')}\t"
                f"{membership['status']}\t{membership.get('created_at')}\t"
                f"{membership.get('updated_at')}"
            )
        return 0

    return _with_temp_admin_session(operation)


def _deactivate_user(args: argparse.Namespace) -> int:
    def operation(db: Session, context: UserContext) -> int:
        if not _prompt_yes_no(f"Deactivate user '{args.username}'?"):
            raise CLIInputError("Operation cancelled.")
        user = UserManagementService(db).deactivate_user(context, args.username)
        print(f"User '{user.username}' deactivated.")
        return 0

    return _with_temp_admin_session(operation)


def _activate_user(args: argparse.Namespace) -> int:
    def operation(db: Session, context: UserContext) -> int:
        user = UserManagementService(db).activate_user(context, args.username)
        print(f"User '{user.username}' activated.")
        return 0

    return _with_temp_admin_session(operation)


def _change_password(_args: argparse.Namespace) -> int:
    username, login_password = _prompt_user_auth()
    token: str | None = None
    keep_session = False
    db = _open_session()
    try:
        auth = AuthenticationService(db)
        try:
            token = auth.authenticate(username, login_password)
        except AuthenticationError:
            raise CLIAuthorizationError("Invalid username or password.") from None

        try:
            context = auth.validate_session(token)
        except InvalidSessionError:
            raise CLIAuthorizationError("Invalid username or password.") from None

        current_password = _prompt_password("Current password: ")
        new_password = _prompt_password("New password: ")
        confirmation = _prompt_password("Confirm new password: ")
        try:
            validate_password_confirmation(new_password, confirmation)
        except BootstrapError as exc:
            raise CLIInputError(str(exc)) from exc

        UserManagementService(db).change_own_password(
            context,
            current_password,
            new_password,
            session_token=token,
        )
        keep_session = True
        print("Password changed.")
        return 0
    finally:
        try:
            if token is not None and not keep_session:
                AuthenticationService(db).logout(token)
        except Exception:  # noqa: BLE001
            db.rollback()
        db.close()


def _reset_user_password(args: argparse.Namespace) -> int:
    def operation(db: Session, context: UserContext) -> int:
        temporary_password = _prompt_password_with_confirmation("Temporary password: ")
        user = UserManagementService(db).admin_reset_password(
            context,
            args.username,
            temporary_password,
        )
        print(f"Password reset for '{user.username}'.")
        return 0

    return _with_temp_admin_session(operation)


def _grant_project(args: argparse.Namespace) -> int:
    def operation(db: Session, context: UserContext) -> int:
        membership = UserManagementService(db).grant_project_membership(
            context, args.username, args.project_id
        )
        if membership is None:
            print("Membership already active.")
            return 0
        print(f"Granted project access to '{args.username}'.")
        return 0

    return _with_temp_admin_session(operation)


def _revoke_project(args: argparse.Namespace) -> int:
    def operation(db: Session, context: UserContext) -> int:
        membership = UserManagementService(db).revoke_project_membership(
            context, args.username, args.project_id
        )
        if membership is None:
            print("Membership already revoked.")
            return 0
        print(f"Revoked project access from '{args.username}'.")
        return 0

    return _with_temp_admin_session(operation)


def _list_memberships(args: argparse.Namespace) -> int:
    def operation(db: Session, context: UserContext) -> int:
        memberships = UserManagementService(db).list_user_memberships(
            context, args.username
        )
        if not memberships:
            print("No memberships found.")
            return 0
        print("project_id\tproject_name\tstatus\tcreated_at\tupdated_at")
        for membership in memberships:
            print(
                f"{membership['project_id']}\t{membership.get('project_name')}\t"
                f"{membership['status']}\t{membership.get('created_at')}\t"
                f"{membership.get('updated_at')}"
            )
        return 0

    return _with_temp_admin_session(operation)


def _diagnostics(args: argparse.Namespace) -> int:
    """Run read-only operational diagnostics without changing application state."""

    from iso_assistant.services.diagnostics_service import (
        FAIL,
        OperationalDiagnosticsService,
    )

    report = OperationalDiagnosticsService(engine=engine).collect(
        check_ai_connectivity=bool(args.check_ai_connectivity)
    )
    print("Operational diagnostics")
    for check in report.checks:
        duration = f" ({check.duration_ms} ms)" if check.duration_ms is not None else ""
        print(f"[{check.status}] {check.check_id}: {check.summary}{duration}")
        for key, value in check.details.items():
            lowered = key.lower()
            if any(
                marker in lowered
                for marker in (
                    "secret",
                    "token",
                    "password",
                    "api_key",
                    "dsn",
                    "prompt",
                    "content",
                )
            ):
                value = "***"
            print(f"  {key}: {value}")
    print(f"Overall: {report.overall_status}")
    return 1 if report.overall_status == FAIL else 0


def _backup_create(args: argparse.Namespace) -> int:
    return _with_temp_admin_session(
        lambda db, context: backup_cli.create_backup(db, context, args)
    )


def _backup_verify(args: argparse.Namespace) -> int:
    return _with_temp_admin_session(
        lambda db, context: backup_cli.verify_backup(db, context, args)
    )


def _restore_stage(args: argparse.Namespace) -> int:
    return _with_temp_admin_session(
        lambda db, context: backup_cli.stage_restore(db, context, args)
    )


def _restore_activate(args: argparse.Namespace) -> int:
    return _with_temp_admin_session(
        lambda db, context: backup_cli.activate_restore(db, context, args)
    )


def _restore_inspect(args: argparse.Namespace) -> int:
    return _with_temp_admin_session(
        lambda db, context: backup_cli.inspect_restore(db, context, args)
    )


def build_parser() -> argparse.ArgumentParser:
    """Builds the CLI parser with the local administration subcommands."""

    parser = argparse.ArgumentParser(
        prog="iso-assistant",
        description="Local administration commands for the ISO 27001 assistant.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    bootstrap = subparsers.add_parser(
        "bootstrap-admin",
        help="Create the first local administrator interactively.",
    )
    bootstrap.set_defaults(func=_bootstrap_admin)

    create_user = subparsers.add_parser(
        "create-user",
        help="Create a local user interactively as an administrator.",
    )
    create_user.add_argument(
        "--project-id",
        action="append",
        dest="project_id",
        help="Project ID to grant as initial ACTIVE membership (repeatable).",
    )
    create_user.set_defaults(func=_create_user)

    list_users = subparsers.add_parser("list-users", help="List local users.")
    list_users.set_defaults(func=_list_users)

    show_user = subparsers.add_parser(
        "show-user", help="Show safe account and membership information for a user."
    )
    show_user.add_argument("--username", required=True, help="Target username.")
    show_user.set_defaults(func=_show_user)

    deactivate = subparsers.add_parser(
        "deactivate-user", help="Deactivate a local user."
    )
    deactivate.add_argument("--username", required=True, help="Target username.")
    deactivate.set_defaults(func=_deactivate_user)

    activate = subparsers.add_parser("activate-user", help="Activate a local user.")
    activate.add_argument("--username", required=True, help="Target username.")
    activate.set_defaults(func=_activate_user)

    change_password = subparsers.add_parser(
        "change-password", help="Change your own password interactively."
    )
    change_password.set_defaults(func=_change_password)

    reset_password = subparsers.add_parser(
        "reset-user-password",
        help="Set a temporary password for another user as an administrator.",
    )
    reset_password.add_argument("--username", required=True, help="Target username.")
    reset_password.set_defaults(func=_reset_user_password)

    grant_project = subparsers.add_parser(
        "grant-project", help="Grant ACTIVE project membership to a user."
    )
    grant_project.add_argument("--username", required=True, help="Target username.")
    grant_project.add_argument("--project-id", required=True, help="Target project ID.")
    grant_project.set_defaults(func=_grant_project)

    revoke_project = subparsers.add_parser(
        "revoke-project", help="Revoke project membership from a user."
    )
    revoke_project.add_argument("--username", required=True, help="Target username.")
    revoke_project.add_argument(
        "--project-id", required=True, help="Target project ID."
    )
    revoke_project.set_defaults(func=_revoke_project)

    list_memberships = subparsers.add_parser(
        "list-memberships", help="List memberships for a user."
    )
    list_memberships.add_argument("--username", required=True, help="Target username.")
    list_memberships.set_defaults(func=_list_memberships)

    diagnostics = subparsers.add_parser(
        "diagnostics",
        help="Run read-only operational diagnostics.",
    )
    diagnostics.add_argument(
        "--check-ai-connectivity",
        action="store_true",
        help="Explicitly probe the configured Ollama server.",
    )
    diagnostics.set_defaults(func=_diagnostics)

    backup = subparsers.add_parser("backup", help="Create and verify Backup Sets.")
    backup_sub = backup.add_subparsers(dest="backup_command", required=True)

    backup_create = backup_sub.add_parser(
        "create", help="Create a verified Backup Set in an explicit directory."
    )
    backup_create.add_argument(
        "--destination", required=True, help="Backup Set directory."
    )
    backup_create.add_argument("--upload-dir", help="Upload directory override.")
    backup_create.add_argument("--export-dir", help="Export directory override.")
    backup_create.add_argument(
        "--offline-confirmed",
        action="store_true",
        help="Confirm the application is offline/quiescent for the snapshot.",
    )
    backup_create.set_defaults(func=_backup_create)

    backup_verify = backup_sub.add_parser(
        "verify", help="Verify a Backup Set and print a safe summary."
    )
    backup_verify.add_argument(
        "--backup-set", required=True, help="Backup Set directory."
    )
    backup_verify.set_defaults(func=_backup_verify)

    restore = subparsers.add_parser(
        "restore", help="Stage, activate, and inspect restores."
    )
    restore_sub = restore.add_subparsers(dest="restore_command", required=True)

    restore_stage = restore_sub.add_parser(
        "stage", help="Run preflight and stage a restore candidate."
    )
    restore_stage.add_argument("--backup-set", required=True, help="Source Backup Set.")
    restore_stage.add_argument(
        "--database-target", required=True, help="Live database path."
    )
    restore_stage.add_argument(
        "--upload-target", required=True, help="Live upload directory."
    )
    restore_stage.add_argument(
        "--export-target", required=True, help="Live export directory."
    )
    restore_stage.add_argument(
        "--staging-parent", required=True, help="Staging parent directory."
    )
    restore_stage.add_argument(
        "--operator-confirmed",
        action="store_true",
        help="Confirm the operator has reviewed the restore intent.",
    )
    restore_stage.set_defaults(func=_restore_stage)

    restore_activate = restore_sub.add_parser(
        "activate", help="Activate a verified staged restore (destructive)."
    )
    restore_activate.add_argument(
        "--backup-set", required=True, help="Source Backup Set."
    )
    restore_activate.add_argument(
        "--backup-set-id", required=True, help="Backup Set ID."
    )
    restore_activate.add_argument(
        "--staged-restore-path", required=True, help="Staged candidate."
    )
    restore_activate.add_argument(
        "--database-target", required=True, help="Live database path."
    )
    restore_activate.add_argument(
        "--upload-target", required=True, help="Live upload directory."
    )
    restore_activate.add_argument(
        "--export-target", required=True, help="Live export directory."
    )
    restore_activate.add_argument(
        "--staging-parent", required=True, help="Staging parent directory."
    )
    restore_activate.add_argument(
        "--safety-backup-parent", required=True, help="Safety Backup Set parent."
    )
    restore_activate.add_argument(
        "--journal-path", required=True, help="Recovery journal path."
    )
    restore_activate.add_argument(
        "--correlation-id", help="Correlation ID for tracing."
    )
    restore_activate.add_argument(
        "--maintenance-confirmed",
        action="store_true",
        help="Confirm maintenance/offline quiescence.",
    )
    restore_activate.add_argument(
        "--confirmation",
        required=True,
        help="Typed confirmation, exactly: RESTORE <backup-set-id>.",
    )
    restore_activate.set_defaults(func=_restore_activate)

    restore_inspect = restore_sub.add_parser(
        "inspect", help="Read-only analysis of a recovery journal."
    )
    restore_inspect.add_argument(
        "--journal-path", required=True, help="Recovery journal path."
    )
    restore_inspect.add_argument("--operation-id", required=True, help="Operation ID.")
    restore_inspect.add_argument(
        "--backup-set-id", required=True, help="Backup Set ID."
    )
    restore_inspect.add_argument(
        "--staging-parent", required=True, help="Staging parent directory."
    )
    restore_inspect.add_argument(
        "--safety-backup-parent", required=True, help="Safety Backup Set parent."
    )
    restore_inspect.set_defaults(func=_restore_inspect)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point."""

    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print("Operation cancelled.", file=sys.stderr)
        return 130
    except CLIInputError as exc:
        _print_error(str(exc))
        return 1
    except CLIAuthorizationError as exc:
        _print_error(str(exc))
        return 1
    except backup_cli.BackupCLIError as exc:
        _print_error(str(exc))
        return exc.exit_code
    except PasswordPolicyError as exc:
        _print_error(str(exc))
        return 1
    except UserManagementAuthorizationError as exc:
        _print_error(str(exc))
        return 1
    except (
        UserManagementConflictError,
        UserManagementInputError,
        UserManagementNotFoundError,
        UserManagementError,
    ) as exc:
        _print_error(str(exc))
        return 1
    except DatabaseSchemaError as exc:
        _print_error(str(exc))
        return 1
    except SQLAlchemyError:
        _print_error("Operation failed due to a database error.")
        return 1
    except Exception:  # noqa: BLE001
        _print_error("Operation failed.")
        return 1
```

## Source 3: `src/iso_assistant/domain_config.py`

```text
"""Domain models and exceptions for Phase 3 Domain Configuration (Milestone 3.1).

Defines:
- RiskAssessmentModel: Likelihood, Impact, 5x5 scoring, inherent/residual calculation.
- Exceptions for domain boundary validation.
- User/RBAC domain context for authorization checks.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from iso_assistant.constants import (
    IMPACT_DESCRIPTIONS,
    LIKELIHOOD_DESCRIPTIONS,
    ROLE_PERMISSIONS,
    ComplianceStatus,
    GapAssessmentWorkflowStatus,
    Permission,
    RiskLevel,
    RiskStatus,
    RiskTreatmentStrategy,
    SoAWorkflowStatus,
    UserRole,
    calculate_risk_level,
)


class DomainValidationError(ValueError):
    """Raised when domain constraints or scales are violated."""


class UnauthorizedActionError(PermissionError):
    """Raised when an actor lacks the required permission for a domain action."""


@dataclass(frozen=True)
class UserContext:
    """Security/Identity context of the actor performing an operation.

    ``project_ids`` is the set of projects the authenticated principal is
    authorized to access. It defaults to an empty set so that a context
    constructed without an explicit scope is denied by default (fail-closed).
    A real deployment must populate this from the identity provider / project
    membership table; callers must never widen it from request data.
    """

    user_id: str
    role: UserRole
    email: str | None = None
    project_ids: frozenset[str] = frozenset()
    session_id: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.user_id, str) or not self.user_id.strip():
            raise DomainValidationError("user_id must be a non-empty string.")

        if not isinstance(self.role, UserRole):
            try:
                role = UserRole(self.role)
            except (TypeError, ValueError):
                raise DomainValidationError(
                    f"Unknown user role: {self.role!r}"
                ) from None
            object.__setattr__(self, "role", role)

        if self.project_ids is None:
            object.__setattr__(self, "project_ids", frozenset())
        elif isinstance(self.project_ids, str):
            raise DomainValidationError(
                "project_ids must be a collection of project IDs, not a single string."
            )
        else:
            try:
                scopes = frozenset(self.project_ids)
            except TypeError:
                raise DomainValidationError(
                    "project_ids must be an iterable of strings."
                ) from None
            if not all(isinstance(pid, str) and pid for pid in scopes):
                raise DomainValidationError(
                    "project_ids must contain only non-empty strings."
                )
            object.__setattr__(self, "project_ids", scopes)

        if self.session_id is not None:
            if not isinstance(self.session_id, str) or not self.session_id.strip():
                raise DomainValidationError(
                    "session_id must be a non-empty string when provided."
                )
            object.__setattr__(self, "session_id", self.session_id.strip())

    def is_trusted(self) -> bool:
        """Returns True when this context is bound to an internal session id."""
        return isinstance(self.session_id, str) and bool(self.session_id.strip())

    def require_trusted(self) -> None:
        """Raises UnauthorizedActionError when the context is not session-bound."""
        if not self.is_trusted():
            raise UnauthorizedActionError(
                "Session revalidation required: UserContext is not bound to a live session."
            )

    def has_permission(self, permission: Permission) -> bool:
        """Checks if user's role grants the requested permission."""
        granted = ROLE_PERMISSIONS.get(self.role, set())
        return permission in granted

    def require_permission(self, permission: Permission) -> None:
        """Enforces permission check, raising UnauthorizedActionError if missing."""
        if not isinstance(permission, Permission):
            raise DomainValidationError(f"Invalid permission: {permission!r}")
        if not self.has_permission(permission):
            raise UnauthorizedActionError(
                f"User '{self.user_id}' with role '{self.role.value}' lacks required permission '{permission.value}'."
            )

    def has_project_access(self, project_id: str) -> bool:
        """Returns True only if this principal is a member of ``project_id``."""
        return isinstance(project_id, str) and project_id in self.project_ids

    def require_project_access(self, project_id: str) -> None:
        """Enforces project membership, raising UnauthorizedActionError if absent."""
        if not isinstance(project_id, str) or not project_id:
            raise DomainValidationError("project_id must be a non-empty string.")
        if not self.has_project_access(project_id):
            raise UnauthorizedActionError(
                f"User '{self.user_id}' is not authorized to access project '{project_id}'."
            )


def require_user_context(user_context: UserContext | None) -> UserContext:
    """Validates that an authenticated context was supplied.

    Security-critical entry points call this before any authorization check so
    that omitting ``user_context`` fails closed instead of silently skipping
    RBAC and project-isolation checks.
    """
    if user_context is None:
        raise UnauthorizedActionError(
            "Authentication required: a valid UserContext must be supplied for this operation."
        )
    if not isinstance(user_context, UserContext):
        raise UnauthorizedActionError("Invalid authentication context supplied.")
    return user_context


def require_trusted_context(
    user_context: UserContext | None,
    db: Session | None = None,
) -> UserContext:
    """Validates that a session-bound context was supplied and revalidates it.

    Fail-closed service-boundary guard:
    - ``user_context`` must be a non-null ``UserContext``.
    - ``session_id`` must be present (no legacy fallback).
    - ``db`` must be provided (revalidation requires a live session).
    - The session is revalidated against the database (existence, user_id
      match, revoked_at, expires_at, user active, ACTIVE memberships).
    - Returns a *fresh* ``UserContext`` derived from the database so that
      stale roles/project memberships cannot be carried forward.
    """
    context = require_user_context(user_context)
    if not context.is_trusted():
        raise UnauthorizedActionError(
            "Session revalidation required: UserContext is not bound to a live session."
        )
    if db is None:
        raise UnauthorizedActionError(
            "Session revalidation required: a database session is required."
        )
    try:
        sc = SessionContext.revalidate(
            db, context.session_id, expected_user_id=context.user_id
        )
    except UnauthorizedActionError:
        raise
    except Exception:  # noqa: BLE001 - revalidation must fail closed on any DB error
        raise UnauthorizedActionError(
            "Authentication required: could not verify the supplied session."
        ) from None
    return sc.user_context


def require_admin_permission(
    user_context: UserContext | None,
    permission: Permission,
    db: Session | None = None,
) -> UserContext:
    """Fail-closed administrator permission guard for service boundaries.

    Requires a session-bound context, an administrator role, and the given
    permission. When ``db`` is supplied the session is revalidated against the
    database first. Returns the (possibly refreshed) trusted context.
    """

    context = require_user_context(user_context)
    if db is not None:
        context = require_trusted_context(context, db=db)
    elif not context.is_trusted():
        raise UnauthorizedActionError(
            "Session revalidation required: UserContext is not bound to a live session."
        )
    if context.role != UserRole.ADMINISTRATOR:
        raise UnauthorizedActionError("Administrator role is required.")
    context.require_permission(permission)
    return context


@dataclass
class SessionContext:
    """Wraps a freshly revalidated session together with its UserContext.

    Service methods receive a SessionContext (or a trusted UserContext) and
    can assert that the underlying session row is still active. This makes
    session revocation observable at the service boundary without leaking
    session internals into the domain model.
    """

    session: Any
    user_context: UserContext

    @property
    def is_trusted(self) -> bool:
        """True when the wrapped session is still active at revalidation time."""
        return bool(self.session is not None and self.session.is_active())

    def require_trusted(self) -> UserContext:
        """Returns the trusted UserContext or raises if the session is gone."""
        if not self.is_trusted:
            raise UnauthorizedActionError(
                "Session revalidation failed: session is no longer active."
            )
        return self.user_context

    @classmethod
    def revalidate(
        cls,
        db: Session,
        session_id: str | None,
        *,
        expected_user_id: str | None = None,
        now: datetime | None = None,
    ) -> "SessionContext":
        """Revalidates an internal session id and returns a fresh SessionContext.

        Queries AuthSession by id (internal UUID, not bearer token), checks
        revoked_at, expires_at, user_id match, user active, ACTIVE memberships,
        and derives a fresh UserContext.
        """
        from iso_assistant.constants import MembershipStatus
        from iso_assistant.db.models import AuthSession, ProjectMembership

        if not isinstance(session_id, str) or not session_id.strip():
            raise UnauthorizedActionError(
                "Authentication required: a session id is required."
            )

        current_time = now if now is not None else datetime.now(UTC)
        session = (
            db.query(AuthSession).filter(AuthSession.id == session_id.strip()).first()
        )
        if session is None:
            raise UnauthorizedActionError(
                "Authentication required: invalid session id."
            )

        if session.revoked_at is not None:
            raise UnauthorizedActionError(
                "Authentication required: session is expired or revoked."
            )

        expires_at = session.expires_at
        if expires_at is None:
            raise UnauthorizedActionError(
                "Authentication required: session is expired or revoked."
            )
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if expires_at <= current_time:
            raise UnauthorizedActionError(
                "Authentication required: session is expired or revoked."
            )

        if expected_user_id is not None and session.user_id != expected_user_id:
            raise UnauthorizedActionError(
                "Authentication required: session does not belong to the supplied user."
            )

        user = session.user
        if user is None or not user.is_active:
            raise UnauthorizedActionError(
                "Authentication required: user account is inactive."
            )

        project_ids = frozenset(
            membership.project_id
            for membership in db.query(ProjectMembership)
            .filter(
                ProjectMembership.user_id == user.id,
                ProjectMembership.status == MembershipStatus.ACTIVE.value,
            )
            .all()
        )

        context = UserContext(
            user_id=user.id,
            role=UserRole(user.global_role),
            project_ids=project_ids,
            session_id=session.id,
        )
        return cls(session=session, user_context=context)


class RiskAssessmentModel(BaseModel):
    """Encapsulates 5x5 risk assessment calculations and validation.

    Ensures that likelihood and impact strictly lie within [1, 5] and that
    risk score and qualitative bands are derived deterministically.
    """

    likelihood: int = Field(
        ...,
        ge=1,
        le=5,
        description="Likelihood score from 1 (Rare) to 5 (Almost Certain)",
    )
    impact: int = Field(
        ...,
        ge=1,
        le=5,
        description="Impact score from 1 (Insignificant) to 5 (Catastrophic)",
    )
    score: int | None = Field(
        default=None, description="Calculated score = likelihood * impact (1-25)"
    )
    level: RiskLevel | None = Field(default=None, description="Qualitative risk band")

    @model_validator(mode="after")
    def compute_score_and_level(self) -> "RiskAssessmentModel":
        calculated_score = self.likelihood * self.impact
        if self.score is not None and self.score != calculated_score:
            raise DomainValidationError(
                f"Provided risk score {self.score} does not match likelihood * impact ({calculated_score})"
            )
        self.score = calculated_score
        self.level = calculate_risk_level(calculated_score)
        return self

    @property
    def likelihood_description(self) -> str:
        return LIKELIHOOD_DESCRIPTIONS.get(self.likelihood, "")

    @property
    def impact_description(self) -> str:
        return IMPACT_DESCRIPTIONS.get(self.impact, "")


class InherentResidualRiskEvaluation(BaseModel):
    """Evaluates inherent risk vs residual risk, enforcing Phase 3 invariants."""

    inherent: RiskAssessmentModel
    residual: RiskAssessmentModel | None = None
    treatment_strategy: RiskTreatmentStrategy = RiskTreatmentStrategy.MITIGATE
    treatment_details: str | None = None
    treatment_verified: bool = False

    @model_validator(mode="after")
    def validate_residual_risk_invariants(self) -> "InherentResidualRiskEvaluation":
        """In Phase 3, residual risk cannot be lower than inherent risk purely due to

        the presence of a treatment plan without verification or explicit assessment.
        """
        if (
            self.residual is not None
            and not self.treatment_verified
            and self.residual.score < self.inherent.score
        ):
            raise DomainValidationError(
                f"Unverified risk reduction prohibited: residual risk score ({self.residual.score}) "
                f"cannot be lower than inherent risk score ({self.inherent.score}) without verified treatment (treatment_verified=True)."
            )
        return self


class DomainConfigSummary(BaseModel):
    """Overview of configured domain thresholds, statuses, and permissions."""

    supported_compliance_statuses: list[str] = [s.value for s in ComplianceStatus]
    supported_gap_workflow_statuses: list[str] = [
        s.value for s in GapAssessmentWorkflowStatus
    ]
    supported_risk_statuses: list[str] = [s.value for s in RiskStatus]
    supported_soa_workflow_statuses: list[str] = [s.value for s in SoAWorkflowStatus]
    supported_roles: list[str] = [r.value for r in UserRole]
    risk_matrix_scale: str = "5x5"
    max_risk_score: int = 25
    min_risk_score: int = 1
```

## Source 4: `src/iso_assistant/services/backup_set_service.py`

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
from iso_assistant.constants import Permission
from iso_assistant.domain_config import require_admin_permission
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
        user_context: Any | None = None,
    ) -> BackupSetResult:
        """Create a verified Backup Set without modifying source data."""

        if user_context is not None:
            require_admin_permission(user_context, Permission.RESTORE_EXECUTE)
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

    def verify(
        self, backup_set_dir: Path, user_context: Any | None = None
    ) -> BackupSetVerificationResult:
        """Verify a Backup Set directory without writing to it."""

        if user_context is not None:
            require_admin_permission(user_context, Permission.RESTORE_EXECUTE)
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

## Source 5: `src/iso_assistant/services/restore_staging_service.py`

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
```
