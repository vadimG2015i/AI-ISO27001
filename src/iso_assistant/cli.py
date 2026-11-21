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

from iso_assistant.constants import UserRole
from iso_assistant.db.connection import DatabaseSchemaError, SessionLocal, init_db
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
    revoke_project.add_argument("--project-id", required=True, help="Target project ID.")
    revoke_project.set_defaults(func=_revoke_project)

    list_memberships = subparsers.add_parser(
        "list-memberships", help="List memberships for a user."
    )
    list_memberships.add_argument("--username", required=True, help="Target username.")
    list_memberships.set_defaults(func=_list_memberships)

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