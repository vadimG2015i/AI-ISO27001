# TASK 6.4.7 — Full Sources Part 1 (Source)

## CLI (modified)
`C:/projects/backup/1511/AI-ISO27001/src/iso_assistant/cli.py`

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
from pathlib import Path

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


def _readiness(_args: argparse.Namespace) -> int:
    """Run read-only startup readiness checks (local administrative context)."""

    from iso_assistant.services.readiness_service import (
        READY,
        READY_WITH_WARNINGS,
        ReadinessService,
    )

    report = ReadinessService(engine=engine).check()
    print("Startup readiness")
    for check in report.checks:
        print(f"[{check.status}] {check.name}: {check.detail}")
    print(f"Overall: {report.status}")
    return 0 if report.status in (READY, READY_WITH_WARNINGS) else 2


def _migrate(args: argparse.Namespace) -> int:
    """Apply (or preview) versioned database migrations."""

    from iso_assistant.db.migrations import (
        IncompatibleSchemaError,
        MigrationError,
        apply_migrations,
    )

    try:
        result = apply_migrations(engine, dry_run=bool(args.dry_run))
    except IncompatibleSchemaError as exc:
        _print_error(str(exc))
        return 2
    except MigrationError as exc:
        _print_error(str(exc))
        return 1

    mode = "dry-run" if result.dry_run else "applied"
    print(
        f"Migrations ({mode}): from={result.from_version} to={result.to_version} "
        f"applied={list(result.applied)} pending={list(result.pending)}"
    )
    if not result.integrity.get("ok", True):
        _print_error("Post-migration integrity check failed.")
        return 1
    return 0


def _upgrade(args: argparse.Namespace) -> int:
    """Run the controlled upgrade procedure (local administrative context)."""

    from iso_assistant.services.upgrade_service import (
        UPGRADE_COMPLETED,
        UPGRADE_COMPLETED_WITH_WARNINGS,
        UPGRADE_READY,
        UpgradeService,
    )

    if args.backup_set:
        candidate = Path(args.backup_set).expanduser()
        if not candidate.is_dir():
            raise CLIInputError(f"Backup set directory not found: {candidate}")

    report = UpgradeService(engine=engine).run(
        backup_verified=bool(args.backup_verified),
        backup_set_dir=Path(args.backup_set) if args.backup_set else None,
        dry_run=bool(args.dry_run),
    )
    print(f"Upgrade status: {report.status}")
    print(f"Schema: {report.from_version} -> {report.to_version}")
    if report.backup_set_id:
        print(f"Backup Set: {report.backup_set_id}")
    for check in report.checks:
        print(f"[{check.status}] {check.name}: {check.detail}")
    if report.report_path:
        print(f"Report: {report.report_path}")
    if report.status in (UPGRADE_READY, UPGRADE_COMPLETED, UPGRADE_COMPLETED_WITH_WARNINGS):
        return 0
    return 2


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

    readiness = subparsers.add_parser(
        "readiness",
        help="Run read-only startup readiness checks.",
    )
    readiness.set_defaults(func=_readiness)

    migrate = subparsers.add_parser(
        "migrate",
        help="Apply or preview versioned database migrations.",
    )
    migrate.add_argument(
        "--dry-run",
        action="store_true",
        help="Report pending migrations without applying them.",
    )
    migrate.set_defaults(func=_migrate)

    upgrade = subparsers.add_parser(
        "upgrade",
        help="Run the controlled upgrade procedure.",
    )
    upgrade.add_argument(
        "--backup-set",
        help="Verified Backup Set directory (validated to exist).",
    )
    upgrade.add_argument(
        "--backup-verified",
        action="store_true",
        help="Confirm a verified backup exists (required when migrations are pending).",
    )
    upgrade.add_argument(
        "--dry-run",
        action="store_true",
        help="Run preflight only; do not apply migrations.",
    )
    upgrade.set_defaults(func=_upgrade)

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

## Backup CLI
`C:/projects/backup/1511/AI-ISO27001/src/iso_assistant/backup_cli.py`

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

## Database backup service
`C:/projects/backup/1511/AI-ISO27001/src/iso_assistant/services/database_backup_service.py`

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
            "WHERE type='table' AND name NOT LIKE 'sqlite_%' "
            "AND name != 'schema_migrations' ORDER BY name"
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

## Upgrade service
`C:/projects/backup/1511/AI-ISO27001/src/iso_assistant/services/upgrade_service.py`

```text
"""Controlled upgrade manager (Milestone 6.4.6).

Orchestrates the deployment upgrade contract with explicit statuses:

``upgrade_ready``, ``upgrade_blocked``, ``upgrade_started``,
``upgrade_completed``, ``upgrade_completed_with_warnings``, ``upgrade_failed``,
``upgrade_recovery_required``.

The manager never deletes data, never performs an automatic rollback and never
runs a destructive migration. It requires a verified backup before applying
migrations when migrations are pending, verifies integrity afterwards and writes
a structured upgrade report for auditability.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

from iso_assistant.config import Settings, settings
from iso_assistant.db.migrations import (
    SCHEMA_VERSION,
    MigrationError,
    apply_migrations,
    get_schema_version,
    pending_migrations,
    verify_integrity,
)
from iso_assistant.services.readiness_service import ReadinessService
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

__all__ = [
    "UPGRADE_BLOCKED",
    "UPGRADE_COMPLETED",
    "UPGRADE_COMPLETED_WITH_WARNINGS",
    "UPGRADE_FAILED",
    "UPGRADE_READY",
    "UPGRADE_RECOVERY_REQUIRED",
    "UPGRADE_STARTED",
    "UpgradeCheck",
    "UpgradeReport",
    "UpgradeService",
    "UpgradeStatus",
]

UPGRADE_READY = "upgrade_ready"
UPGRADE_BLOCKED = "upgrade_blocked"
UPGRADE_STARTED = "upgrade_started"
UPGRADE_COMPLETED = "upgrade_completed"
UPGRADE_COMPLETED_WITH_WARNINGS = "upgrade_completed_with_warnings"
UPGRADE_FAILED = "upgrade_failed"
UPGRADE_RECOVERY_REQUIRED = "upgrade_recovery_required"

PASS = "PASS"
WARN = "WARN"
FAIL = "FAIL"


class UpgradeStatus(str, Enum):
    READY = UPGRADE_READY
    BLOCKED = UPGRADE_BLOCKED
    STARTED = UPGRADE_STARTED
    COMPLETED = UPGRADE_COMPLETED
    COMPLETED_WITH_WARNINGS = UPGRADE_COMPLETED_WITH_WARNINGS
    FAILED = UPGRADE_FAILED
    RECOVERY_REQUIRED = UPGRADE_RECOVERY_REQUIRED


@dataclass(frozen=True)
class UpgradeCheck:
    name: str
    status: str
    detail: str


@dataclass(frozen=True)
class UpgradeReport:
    status: str
    from_version: int
    to_version: int
    checks: tuple[UpgradeCheck, ...]
    warnings: tuple[str, ...] = ()
    started_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    finished_at: str | None = None
    report_path: str | None = None
    backup_set_id: str | None = None

    @property
    def ok(self) -> bool:
        return self.status in (UPGRADE_READY, UPGRADE_COMPLETED, UPGRADE_COMPLETED_WITH_WARNINGS)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _aggregate(checks: list[UpgradeCheck]) -> str:
    statuses = {check.status for check in checks}
    if FAIL in statuses:
        return UPGRADE_BLOCKED
    if WARN in statuses:
        return UPGRADE_READY
    return UPGRADE_READY


class UpgradeService:
    """Preflight, execute and record a controlled application upgrade."""

    def __init__(
        self,
        engine: Engine | None = None,
        settings_obj: Settings | Any | None = None,
    ) -> None:
        self._engine = engine
        self._settings = settings_obj
        self._last_backup_set_id: str | None = None

    def _engine_obj(self) -> Engine:
        if self._engine is not None:
            return self._engine
        from iso_assistant.db.connection import engine as global_engine

        return global_engine

    def _settings_obj(self) -> Any:
        return self._settings if self._settings is not None else settings

    # -- preflight ----------------------------------------------------------

    def preflight(
        self, *, backup_verified: bool, backup_set_dir: Path | None = None
    ) -> UpgradeReport:
        engine = self._engine_obj()
        checks: list[UpgradeCheck] = []
        warnings: list[str] = []

        checks.append(self._check_config())
        checks.append(self._check_database(engine))

        current = self._safe_version(engine)
        target = SCHEMA_VERSION
        if current > target:
            checks.append(
                UpgradeCheck(
                    "schema_downgrade",
                    FAIL,
                    f"Database schema {current} is newer than supported {target}; "
                    "downgrade is not supported.",
                )
            )
        else:
            checks.append(
                UpgradeCheck(
                    "schema_version",
                    PASS,
                    f"Database schema {current}; supported {target}.",
                )
            )

        pending = self._safe_pending(engine)
        if pending:
            checks.append(
                UpgradeCheck(
                    "pending_migrations",
                    WARN,
                    f"{len(pending)} migration(s) pending: {list(pending)}.",
                )
            )
            checks.append(
                self._check_backup(
                    engine, backup_set_dir, backup_verified, warnings
                )
            )
        else:
            checks.append(
                UpgradeCheck("pending_migrations", PASS, "No migrations pending.")
            )
            checks.append(UpgradeCheck("backup", PASS, "No backup required."))

        checks.append(self._check_active_operations(engine, warnings))
        checks.append(self._check_backup_readiness(warnings))

        status = _aggregate(checks)
        return UpgradeReport(
            status=status,
            from_version=current,
            to_version=target,
            checks=tuple(checks),
            warnings=tuple(warnings),
        )

    @staticmethod
    def _check_config() -> UpgradeCheck:
        obj = settings
        required = ("app_name", "database_url", "upload_dir", "export_dir")
        missing = [name for name in required if not getattr(obj, name, None)]
        if missing:
            return UpgradeCheck("config", FAIL, "Required configuration is missing.")
        return UpgradeCheck("config", PASS, "Configuration loaded.")

    @staticmethod
    def _check_database(engine: Engine) -> UpgradeCheck:
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            integrity = verify_integrity(engine)
        except Exception as exc:  # noqa: BLE001
            return UpgradeCheck(
                "database", FAIL, f"Database unreachable ({type(exc).__name__})."
            )
        if not integrity.get("ok", False):
            return UpgradeCheck("database", FAIL, "Database integrity check failed.")
        return UpgradeCheck("database", PASS, "Database reachable and consistent.")

    @staticmethod
    def _safe_version(engine: Engine) -> int:
        try:
            return get_schema_version(engine)
        except Exception:  # noqa: BLE001
            return 0

    @staticmethod
    def _safe_pending(engine: Engine) -> list[int]:
        try:
            return [m.version for m in pending_migrations(engine)]
        except Exception:  # noqa: BLE001
            return []

    def _check_backup(
        self,
        engine: Engine,
        backup_set_dir: Path | None,
        backup_verified: bool,
        warnings: list[str],
    ) -> UpgradeCheck:
        """Require a *verified* Backup Set, not just an operator boolean.

        The link is established by running the existing read-only
        ``BackupSetVerificationService`` against the concrete directory and by
        comparing the Backup Set's schema fingerprint with the current database.
        """

        if not backup_verified:
            return UpgradeCheck(
                "backup",
                FAIL,
                "Migrations are pending; operator backup confirmation is required.",
            )
        if backup_set_dir is None:
            return UpgradeCheck(
                "backup",
                FAIL,
                "Migrations are pending; a concrete Backup Set directory is required.",
            )
        ok, backup_set_id, problem = self._verify_backup_set(backup_set_dir)
        if not ok:
            self._last_backup_set_id = backup_set_id
            return UpgradeCheck(
                "backup",
                FAIL,
                f"Backup Set verification failed: {problem or 'unknown reason'}.",
            )
        self._last_backup_set_id = backup_set_id
        return UpgradeCheck(
            "backup",
            PASS,
            f"Backup Set {backup_set_id} verified and matches the current database.",
        )

    def _verify_backup_set(
        self, backup_set_dir: Path
    ) -> tuple[bool, str | None, str | None]:
        from iso_assistant.services.backup_set_service import (
            BACKUP_SET_VERIFIED,
            MANIFEST_NAME,
            BackupSetManifest,
            BackupSetVerificationService,
        )

        try:
            result = BackupSetVerificationService().verify(backup_set_dir)
        except Exception as exc:  # noqa: BLE001
            return False, None, f"verification error ({type(exc).__name__})"
        if result.status != BACKUP_SET_VERIFIED:
            return False, result.backup_set_id, f"status {result.status}"

        manifest_path = Path(backup_set_dir) / MANIFEST_NAME
        try:
            manifest = BackupSetManifest.model_validate_json(
                manifest_path.read_bytes()
            )
        except Exception:  # noqa: BLE001
            return False, result.backup_set_id, "manifest unreadable"

        try:
            from iso_assistant.services.database_backup_service import (
                _snapshot_schema_fingerprint,
            )

            database = self._engine_obj().url.database
            if database and database != ":memory:":
                current = _snapshot_schema_fingerprint(Path(database))
                if current != manifest.schema_fingerprint:
                    return (
                        False,
                        manifest.backup_set_id,
                        "backup schema does not match the current database",
                    )
        except Exception:  # noqa: BLE001
            return False, manifest.backup_set_id, "schema comparison failed"

        return True, manifest.backup_set_id, None

    @staticmethod
    def _check_active_operations(engine: Engine, warnings: list[str]) -> UpgradeCheck:
        try:
            with engine.connect() as conn:
                running = conn.execute(
                    text("SELECT COUNT(*) FROM workflow_runs WHERE status = 'running'")
                ).scalar()
        except Exception:  # noqa: BLE001 - table may not exist on a fresh DB
            return UpgradeCheck(
                "active_operations", WARN, "Active operations could not be determined."
            )
        if running:
            warnings.append("running_workflow_runs")
            return UpgradeCheck(
                "active_operations",
                WARN,
                f"{running} workflow run(s) are marked running.",
            )
        return UpgradeCheck("active_operations", PASS, "No running workflow runs.")

    @staticmethod
    def _check_backup_readiness(warnings: list[str]) -> UpgradeCheck:
        obj = settings
        directory = getattr(obj, "backup_operations_dir", None)
        if not directory:
            warnings.append("backup_operations_dir_missing")
            return UpgradeCheck(
                "backup_readiness", WARN, "Backup operations directory is not configured."
            )
        return UpgradeCheck(
            "backup_readiness", PASS, "Backup operations directory is configured."
        )

    # -- execution ----------------------------------------------------------

    def run(
        self,
        *,
        backup_verified: bool,
        backup_set_dir: Path | None = None,
        dry_run: bool = False,
    ) -> UpgradeReport:
        pre = self.preflight(
            backup_verified=backup_verified, backup_set_dir=backup_set_dir
        )
        backup_set_id = self._last_backup_set_id
        if pre.status == UPGRADE_BLOCKED:
            return self._record(pre, backup_set_id)
        if dry_run:
            report = UpgradeReport(
                status=UPGRADE_READY,
                from_version=pre.from_version,
                to_version=pre.to_version,
                checks=pre.checks,
                warnings=pre.warnings,
                finished_at=_now(),
                backup_set_id=backup_set_id,
            )
            return self._record(report, backup_set_id)

        engine = self._engine_obj()
        started = UpgradeReport(
            status=UPGRADE_STARTED,
            from_version=pre.from_version,
            to_version=pre.to_version,
            checks=pre.checks,
            warnings=pre.warnings,
            backup_set_id=backup_set_id,
        )
        try:
            result = apply_migrations(engine)
        except MigrationError as exc:
            logger.error("Upgrade failed: %s", type(exc).__name__)
            failed = UpgradeReport(
                status=UPGRADE_FAILED,
                from_version=pre.from_version,
                to_version=pre.to_version,
                checks=(*pre.checks, UpgradeCheck("migrations", FAIL, type(exc).__name__)),
                warnings=pre.warnings,
                finished_at=_now(),
                backup_set_id=backup_set_id,
            )
            return self._record(failed, backup_set_id)

        integrity = verify_integrity(engine)
        postflight = ReadinessService(engine, self._settings_obj()).check()
        warnings = list(pre.warnings)
        if result.applied:
            warnings.append("migrations_applied")
        if not integrity.get("ok", False):
            recovery = UpgradeReport(
                status=UPGRADE_RECOVERY_REQUIRED,
                from_version=pre.from_version,
                to_version=result.to_version,
                checks=(
                    *pre.checks,
                    UpgradeCheck("migrations", PASS, f"applied={list(result.applied)}"),
                    UpgradeCheck("integrity", FAIL, "Post-migration integrity check failed."),
                ),
                warnings=tuple(warnings),
                finished_at=_now(),
                backup_set_id=backup_set_id,
            )
            return self._record(recovery, backup_set_id)

        status = (
            UPGRADE_COMPLETED_WITH_WARNINGS
            if (warnings or postflight.status != "READY")
            else UPGRADE_COMPLETED
        )
        if postflight.status != "READY":
            warnings.append(f"readiness_{postflight.status.lower()}")
        completed = UpgradeReport(
            status=status,
            from_version=pre.from_version,
            to_version=result.to_version,
            checks=(
                *pre.checks,
                UpgradeCheck("migrations", PASS, f"applied={list(result.applied)}"),
                UpgradeCheck("integrity", PASS, "Post-migration integrity check passed."),
                UpgradeCheck("readiness", PASS, f"Readiness: {postflight.status}."),
            ),
            warnings=tuple(warnings),
            started_at=started.started_at,
            finished_at=_now(),
            backup_set_id=backup_set_id,
        )
        return self._record(completed, backup_set_id)

    def _record(
        self, report: UpgradeReport, backup_set_id: str | None = None
    ) -> UpgradeReport:
        """Persist a structured upgrade report (never contains secrets)."""

        try:
            directory = Path(
                getattr(self._settings_obj(), "backup_operations_dir", "data/backups")
            ) / "upgrades"
            directory.mkdir(parents=True, exist_ok=True)
            path = directory / f"upgrade-{uuid.uuid4().hex}.json"
            payload = {
                "status": report.status,
                "from_version": report.from_version,
                "to_version": report.to_version,
                "backup_set_id": backup_set_id if backup_set_id is not None else report.backup_set_id,
                "checks": [
                    {"name": c.name, "status": c.status, "detail": c.detail}
                    for c in report.checks
                ],
                "warnings": list(report.warnings),
                "started_at": report.started_at,
                "finished_at": report.finished_at,
            }
            path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            return UpgradeReport(
                status=report.status,
                from_version=report.from_version,
                to_version=report.to_version,
                checks=report.checks,
                warnings=report.warnings,
                started_at=report.started_at,
                finished_at=report.finished_at,
                report_path=str(path),
                backup_set_id=backup_set_id
                if backup_set_id is not None
                else report.backup_set_id,
            )
        except OSError:
            return report
```
