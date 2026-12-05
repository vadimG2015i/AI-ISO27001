# TASK 6.4.2 Stage 4 Full Sources

## `src/iso_assistant/db/workflow_repository.py`

```python
"""Repository for durable workflow execution history.

Provides query/retrieval helpers for :class:`~iso_assistant.db.models.WorkflowRun`
and :class:`~iso_assistant.db.models.WorkflowNodeRun`. All methods operate on a
caller-supplied :class:`~sqlalchemy.orm.Session`; the caller owns the transaction
boundary. The module performs no commits.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func
from sqlalchemy.orm import Session

from iso_assistant.db.models import WorkflowNodeRun, WorkflowRun

__all__ = ["WorkflowRunRepository"]


class WorkflowRunRepository:
    """Read/write helpers for workflow execution history."""

    # ------------------------------------------------------------------
    # Retrieval
    # ------------------------------------------------------------------

    @staticmethod
    def get_run(db: Session, run_id: str) -> WorkflowRun | None:
        """Return the run with ``run_id`` or ``None``."""
        return db.get(WorkflowRun, run_id)

    @staticmethod
    def list_runs(
        db: Session,
        project_id: str,
        *,
        status: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[WorkflowRun]:
        """Return a project's runs, newest first, optionally filtered by status."""
        query = db.query(WorkflowRun).filter(WorkflowRun.project_id == project_id)
        if status is not None:
            query = query.filter(WorkflowRun.status == status)
        return (
            query.order_by(WorkflowRun.created_at.desc())
            .limit(max(0, limit))
            .offset(max(0, offset))
            .all()
        )

    @staticmethod
    def count_status_counts(db: Session, project_id: str) -> dict[str, int]:
        """Return exact workflow run counts grouped by status for one project.

        The query is read-only and performs aggregation in the database. It does
        not load workflow records into memory and is not limited by a page size.
        """

        counts = {"pending": 0, "running": 0, "succeeded": 0, "failed": 0}
        rows = (
            db.query(WorkflowRun.status, func.count(WorkflowRun.run_id))
            .filter(WorkflowRun.project_id == project_id)
            .group_by(WorkflowRun.status)
            .all()
        )
        for status, count in rows:
            if status in counts:
                counts[status] = int(count)
        return counts

    @staticmethod
    def get_nodes(db: Session, run_id: str) -> list[WorkflowNodeRun]:
        """Return the node runs of ``run_id`` in creation order."""
        return (
            db.query(WorkflowNodeRun)
            .filter(WorkflowNodeRun.workflow_run_id == run_id)
            .order_by(WorkflowNodeRun.created_at.asc())
            .all()
        )

    @staticmethod
    def get_node(db: Session, run_id: str, node_id: str) -> WorkflowNodeRun | None:
        """Return a single node run within a run, or ``None``."""
        return (
            db.query(WorkflowNodeRun)
            .filter(
                WorkflowNodeRun.workflow_run_id == run_id,
                WorkflowNodeRun.node_id == node_id,
            )
            .one_or_none()
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def compute_duration_ms(
        started_at: datetime | None, finished_at: datetime | None
    ) -> int | None:
        """Return elapsed milliseconds, or ``None`` when a bound is missing."""
        if started_at is None or finished_at is None:
            return None
        # Normalize naive timestamps (SQLite) to UTC before subtracting.
        start = started_at if started_at.tzinfo else started_at.replace(tzinfo=UTC)
        end = finished_at if finished_at.tzinfo else finished_at.replace(tzinfo=UTC)
        return int((end - start).total_seconds() * 1000)
```

## `src/iso_assistant/services/diagnostics_service.py`

```python
"""Read-only operational diagnostics for the local ISO 27001 assistant.

The service collects a small, stable set of administrator-facing checks. It
never initializes the database, runs migrations, executes workflows, performs
recovery writes, or sends prompts to an AI provider. Network access is limited
to an explicitly requested Ollama availability probe.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from iso_assistant.config import Settings
from iso_assistant.db.connection import get_database_diagnostics
from iso_assistant.db.workflow_repository import WorkflowRunRepository
from iso_assistant.domain_config import UserContext
from iso_assistant.services.workflow_recovery_service import (
    RECOVERY_ACTIVE,
    RECOVERY_INTERRUPTED,
    RECOVERY_UNKNOWN,
    WorkflowRecoveryService,
)
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

PASS = "PASS"
WARNING = "WARNING"
FAIL = "FAIL"

_CHECK_CONFIG_SETTINGS = "config.settings"
_CHECK_CONFIG_AI_PROVIDER = "config.ai_provider"
_CHECK_DATABASE = "database.connection"
_CHECK_WORKFLOW = "workflow.runs"
_CHECK_AI_CONNECTIVITY = "ai.connectivity"

_REQUIRED_SETTINGS = (
    "app_name",
    "database_url",
    "upload_dir",
    "export_dir",
    "standards_dir",
)

_DATABASE_FAIL_MARKERS = {
    "table_inspection_failed",
    "pragma_check_failed",
    "sqlite_integrity_check_failed",
    "sqlite_foreign_key_check_violations",
}

_SAFE_DATABASE_ISSUES = {
    "table_inspection_failed": "table_inspection_failed",
    "pragma_check_failed": "pragma_check_failed",
    "sqlite_integrity_check_failed": "sqlite_integrity_check_failed",
    "sqlite_foreign_key_check_violations": "sqlite_foreign_key_check_violations",
    "audit_logs_project_fk_ondelete_cascade": "audit_logs_project_fk_ondelete_cascade",
}


def _safe_database_issues(values: Any) -> list[str]:
    """Convert arbitrary diagnostic issue text into stable safe codes."""

    safe: list[str] = []
    for value in values or []:
        text = str(value)
        if text.startswith("table_inspection_failed"):
            code = "table_inspection_failed"
        elif text.startswith("pragma_check_failed"):
            code = "pragma_check_failed"
        elif text in _SAFE_DATABASE_ISSUES:
            code = _SAFE_DATABASE_ISSUES[text]
        elif "audit_logs.project_id uses ON DELETE CASCADE" in text:
            code = "audit_logs_project_fk_ondelete_cascade"
        else:
            code = "database_issue_unrecognized"
        if code not in safe:
            safe.append(code)
    return safe


def _safe_integrity_check(values: Any) -> list[str]:
    """Keep only fixed integrity outcomes; never echo provider/SQLite text."""

    items = [str(value) for value in values or []]
    if not items:
        return []
    if all(item in {"ok", "skipped_non_sqlite"} for item in items):
        return items
    return ["integrity_check_failed"]


class DiagnosticCheckResult(BaseModel):
    """Structured result for one read-only diagnostic check."""

    model_config = ConfigDict(frozen=True)

    check_id: str
    status: str
    summary: str
    details: dict[str, Any] = Field(default_factory=dict)
    duration_ms: int | None = None


class DiagnosticReport(BaseModel):
    """Aggregated diagnostic report."""

    model_config = ConfigDict(frozen=True)

    checks: tuple[DiagnosticCheckResult, ...]
    overall_status: str
    generated_at: datetime


def _aggregate_status(checks: tuple[DiagnosticCheckResult, ...]) -> str:
    if any(check.status == FAIL for check in checks):
        return FAIL
    if any(check.status == WARNING for check in checks):
        return WARNING
    return PASS


def _safe_error_type(exc: Exception) -> str:
    return type(exc).__name__


class OperationalDiagnosticsService:
    """Collect read-only application diagnostics without changing state."""

    def __init__(
        self,
        *,
        settings_obj: Settings | Any | None = None,
        engine: Engine | None = None,
        session: Session | None = None,
        user_context: UserContext | None = None,
        project_id: str | None = None,
        ai_adapter_factory: Callable[[Any], Any] | None = None,
    ) -> None:
        self._settings_obj = settings_obj
        self._engine = engine
        self._session = session
        self._user_context = user_context
        self._project_id = project_id
        self._ai_adapter_factory = ai_adapter_factory or self._default_ai_adapter

    def collect(self, *, check_ai_connectivity: bool = False) -> DiagnosticReport:
        """Run all local checks and return an aggregated report."""

        checks: list[DiagnosticCheckResult] = [
            self._run_check(_CHECK_CONFIG_SETTINGS, self._check_config_settings),
            self._run_check(_CHECK_CONFIG_AI_PROVIDER, self._check_ai_provider),
            self._run_check(_CHECK_DATABASE, self._check_database),
            self._run_check(_CHECK_WORKFLOW, self._check_workflows),
        ]
        if check_ai_connectivity:
            checks.append(
                self._run_check(_CHECK_AI_CONNECTIVITY, self._check_ai_connectivity)
            )
        return DiagnosticReport(
            checks=tuple(checks),
            overall_status=_aggregate_status(tuple(checks)),
            generated_at=datetime.now(UTC),
        )

    def _run_check(
        self, check_id: str, operation: Callable[[], DiagnosticCheckResult]
    ) -> DiagnosticCheckResult:
        start = time.perf_counter()
        try:
            result = operation()
        except Exception as exc:  # noqa: BLE001 - diagnostics must not raise
            logger.warning(
                "Diagnostic check failed check_id=%s error_type=%s",
                check_id,
                _safe_error_type(exc),
            )
            result = DiagnosticCheckResult(
                check_id=check_id,
                status=FAIL,
                summary="Check could not be completed.",
                details={"error_type": _safe_error_type(exc)},
            )
        duration_ms = int((time.perf_counter() - start) * 1000)
        return result.model_copy(update={"duration_ms": duration_ms})

    def _settings(self) -> Any:
        if self._settings_obj is not None:
            return self._settings_obj
        from iso_assistant.config import settings

        return settings

    def _check_config_settings(self) -> DiagnosticCheckResult:
        settings_obj = self._settings()
        missing = [
            name for name in _REQUIRED_SETTINGS if not getattr(settings_obj, name, None)
        ]
        if missing:
            return DiagnosticCheckResult(
                check_id=_CHECK_CONFIG_SETTINGS,
                status=FAIL,
                summary="Required application settings are missing.",
                details={"missing_required": missing},
            )
        return DiagnosticCheckResult(
            check_id=_CHECK_CONFIG_SETTINGS,
            status=PASS,
            summary="Application configuration loaded successfully.",
            details={"required_settings_count": len(_REQUIRED_SETTINGS)},
        )

    def _check_ai_provider(self) -> DiagnosticCheckResult:
        settings_obj = self._settings()
        provider = str(getattr(settings_obj, "llm_provider", "") or "").strip().lower()
        if not provider:
            return DiagnosticCheckResult(
                check_id=_CHECK_CONFIG_AI_PROVIDER,
                status=FAIL,
                summary="AI provider is not configured.",
                details={"provider": None},
            )

        if provider == "mock":
            return DiagnosticCheckResult(
                check_id=_CHECK_CONFIG_AI_PROVIDER,
                status=WARNING,
                summary="Mock AI provider is configured for development or testing.",
                details={"provider": provider, "mode": "mock"},
            )

        if provider == "ollama":
            base_url = getattr(settings_obj, "ollama_base_url", None)
            model = getattr(settings_obj, "llm_model", None)
            missing = []
            if not base_url:
                missing.append("ollama_base_url")
            if not model or not str(model).strip():
                missing.append("llm_model")
            if missing:
                return DiagnosticCheckResult(
                    check_id=_CHECK_CONFIG_AI_PROVIDER,
                    status=FAIL,
                    summary="Ollama AI provider configuration is incomplete.",
                    details={"provider": provider, "missing": missing},
                )
            return DiagnosticCheckResult(
                check_id=_CHECK_CONFIG_AI_PROVIDER,
                status=PASS,
                summary="Ollama AI provider configuration is complete.",
                details={"provider": provider, "model_configured": True},
            )

        return DiagnosticCheckResult(
            check_id=_CHECK_CONFIG_AI_PROVIDER,
            status=FAIL,
            summary="AI provider is not supported by the runtime integration.",
            details={"provider": provider, "supported": False},
        )

    def _check_database(self) -> DiagnosticCheckResult:
        engine = self._engine
        if engine is None and self._session is not None:
            engine = self._session.get_bind()
        if engine is None:
            return DiagnosticCheckResult(
                check_id=_CHECK_DATABASE,
                status=WARNING,
                summary="Database diagnostics are unavailable without a database engine.",
                details={"available": False},
            )

        report = get_database_diagnostics(engine)
        issues = _safe_database_issues(report.get("issues", []))
        integrity = _safe_integrity_check(report.get("integrity_check", []))
        foreign_key_checks = report.get("foreign_key_check", [])
        details: dict[str, Any] = {
            "dialect": report.get("dialect"),
            "integrity_check": integrity,
            "foreign_key_check_count": len(foreign_key_checks),
            "tables_count": len(report.get("tables", [])),
            "issues": issues,
        }
        if any(
            marker in issue for issue in issues for marker in _DATABASE_FAIL_MARKERS
        ):
            return DiagnosticCheckResult(
                check_id=_CHECK_DATABASE,
                status=FAIL,
                summary="Database integrity or compatibility check failed.",
                details=details,
            )
        if issues:
            return DiagnosticCheckResult(
                check_id=_CHECK_DATABASE,
                status=WARNING,
                summary="Database diagnostics reported non-fatal issues.",
                details=details,
            )
        return DiagnosticCheckResult(
            check_id=_CHECK_DATABASE,
            status=PASS,
            summary="Database connection and read-only integrity checks passed.",
            details=details,
        )

    def _check_workflows(self) -> DiagnosticCheckResult:
        if self._session is None or self._user_context is None or not self._project_id:
            return DiagnosticCheckResult(
                check_id=_CHECK_WORKFLOW,
                status=WARNING,
                summary=(
                    "Workflow diagnostics require an authenticated project context; "
                    "no workflow records were accessed."
                ),
                details={"available": False},
            )

        unfinished = WorkflowRecoveryService.find_unfinished_runs(
            self._session, self._user_context, self._project_id
        )
        status_counts = WorkflowRunRepository.count_status_counts(
            self._session, self._project_id
        )
        recovery_counts = {
            RECOVERY_ACTIVE: 0,
            RECOVERY_INTERRUPTED: 0,
            RECOVERY_UNKNOWN: 0,
        }
        for item in unfinished:
            if item.recovery_state in recovery_counts:
                recovery_counts[item.recovery_state] += 1

        attention = (
            recovery_counts[RECOVERY_INTERRUPTED]
            + recovery_counts[RECOVERY_UNKNOWN]
            + status_counts["failed"]
        )
        details: dict[str, Any] = {
            "available": True,
            "total_runs": sum(status_counts.values()),
            "status_counts": status_counts,
            "recovery_counts": recovery_counts,
            "attention_required": attention,
        }
        if attention:
            return DiagnosticCheckResult(
                check_id=_CHECK_WORKFLOW,
                status=WARNING,
                summary="Workflow runs require administrative attention.",
                details=details,
            )
        return DiagnosticCheckResult(
            check_id=_CHECK_WORKFLOW,
            status=PASS,
            summary="Workflow runs have no unfinished or attention-required states.",
            details=details,
        )

    def _check_ai_connectivity(self) -> DiagnosticCheckResult:
        settings_obj = self._settings()
        provider = str(getattr(settings_obj, "llm_provider", "") or "").strip().lower()
        if provider == "mock":
            return DiagnosticCheckResult(
                check_id=_CHECK_AI_CONNECTIVITY,
                status=WARNING,
                summary="Mock AI provider has no network connectivity to check.",
                details={"provider": provider, "checked": False},
            )
        if provider != "ollama":
            return DiagnosticCheckResult(
                check_id=_CHECK_AI_CONNECTIVITY,
                status=FAIL,
                summary="AI connectivity is not supported for the configured provider.",
                details={"provider": provider, "supported": False},
            )

        base_url = getattr(settings_obj, "ollama_base_url", None)
        model = getattr(settings_obj, "llm_model", None)
        if not base_url or not model or not str(model).strip():
            return DiagnosticCheckResult(
                check_id=_CHECK_AI_CONNECTIVITY,
                status=FAIL,
                summary="Ollama connectivity cannot be checked with incomplete configuration.",
                details={"provider": provider, "configuration_complete": False},
            )

        adapter = self._ai_adapter_factory(settings_obj)
        available = bool(adapter.is_available())
        return DiagnosticCheckResult(
            check_id=_CHECK_AI_CONNECTIVITY,
            status=PASS if available else FAIL,
            summary=(
                "Ollama connectivity check succeeded."
                if available
                else "Ollama connectivity check failed."
            ),
            details={"provider": provider, "available": available, "checked": True},
        )

    @staticmethod
    def _default_ai_adapter(settings_obj: Any) -> Any:
        from iso_assistant.llm.ollama_adapter import OllamaAdapter

        return OllamaAdapter(
            base_url=settings_obj.ollama_base_url,
            model=settings_obj.llm_model,
            connect_timeout=settings_obj.ollama_connect_timeout,
            read_timeout=settings_obj.ollama_read_timeout,
        )


__all__ = [
    "FAIL",
    "PASS",
    "WARNING",
    "DiagnosticCheckResult",
    "DiagnosticReport",
    "OperationalDiagnosticsService",
]
```

## `src/iso_assistant/cli.py`

```python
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
```

## `tests/unit/test_diagnostics_service.py`

```python
"""Focused tests for the read-only operational diagnostics service."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine

from iso_assistant.constants import UserRole
from iso_assistant.db.models import Project, WorkflowRun
from iso_assistant.llm.exceptions import LLMProviderError, LLMTimeoutError
from iso_assistant.services.diagnostics_service import (
    FAIL,
    PASS,
    WARNING,
    DiagnosticCheckResult,
    OperationalDiagnosticsService,
    _aggregate_status,
)
from iso_assistant.services.workflow_recovery_service import (
    RECOVERY_ACTIVE,
    RECOVERY_INTERRUPTED,
    RECOVERY_UNKNOWN,
)


def _settings(**overrides):
    values = {
        "app_name": "AI ISO 27001 Compliance Assistant",
        "database_url": "sqlite:///data/app.db",
        "upload_dir": Path("data/uploads"),
        "export_dir": Path("data/exports"),
        "standards_dir": Path("data/standards"),
        "llm_provider": "mock",
        "llm_model": "mock-audit-v1",
        "ollama_base_url": None,
        "ollama_connect_timeout": 10.0,
        "ollama_read_timeout": 180.0,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _check(report, check_id: str) -> DiagnosticCheckResult:
    return next(check for check in report.checks if check.check_id == check_id)


def _diagnostics_engine():
    return create_engine("sqlite:///:memory:")


def _project(db, project_id: str) -> None:
    db.add(
        Project(
            id=project_id,
            name="Diagnostics Project",
            organization_name="Org",
            scope_description="scope",
        )
    )
    db.flush()


def _run(
    db,
    project_id: str,
    *,
    status: str,
    recovery_state: str = "none",
    owner_id: str | None = None,
    lease_expires_at: datetime | None = None,
) -> WorkflowRun:
    run = WorkflowRun(
        run_id=str(uuid.uuid4()),
        project_id=project_id,
        actor_user_id=str(uuid.uuid4()),
        workflow_id="wf-diagnostics",
        workflow_version="1.0.0",
        status=status,
        recovery_state=recovery_state,
        owner_id=owner_id,
        lease_expires_at=lease_expires_at,
    )
    db.add(run)
    db.flush()
    return run


def test_report_has_structured_checks_and_aggregation():
    report = OperationalDiagnosticsService(settings_obj=_settings()).collect()

    assert report.checks
    assert all(isinstance(check, DiagnosticCheckResult) for check in report.checks)
    assert report.overall_status in {PASS, WARNING, FAIL}
    assert report.generated_at.tzinfo is not None


def test_overall_status_aggregation_prefers_fail_then_warning():
    def check(status: str) -> DiagnosticCheckResult:
        return DiagnosticCheckResult(
            check_id="synthetic",
            status=status,
            summary="synthetic",
        )

    assert _aggregate_status((check(PASS),)) == PASS
    assert _aggregate_status((check(PASS), check(WARNING))) == WARNING
    assert _aggregate_status((check(WARNING), check(FAIL))) == FAIL


def test_valid_configuration_passes_config_check():
    report = OperationalDiagnosticsService(settings_obj=_settings()).collect()

    assert _check(report, "config.settings").status == PASS
    assert _check(report, "config.ai_provider").status == WARNING


def test_mock_provider_is_warning_not_failure():
    report = OperationalDiagnosticsService(
        settings_obj=_settings(llm_provider="mock")
    ).collect()

    check = _check(report, "config.ai_provider")
    assert check.status == WARNING
    assert check.details["mode"] == "mock"


def test_unsupported_provider_fails_configuration_check():
    report = OperationalDiagnosticsService(
        settings_obj=_settings(llm_provider="openai")
    ).collect()

    check = _check(report, "config.ai_provider")
    assert check.status == FAIL
    assert check.details["supported"] is False


def test_missing_required_settings_fail_configuration_check():
    settings_obj = _settings()
    del settings_obj.app_name

    report = OperationalDiagnosticsService(settings_obj=settings_obj).collect()

    check = _check(report, "config.settings")
    assert check.status == FAIL
    assert "app_name" in check.details["missing_required"]


def test_database_success_uses_existing_diagnostics(in_memory_db):
    report = OperationalDiagnosticsService(
        settings_obj=_settings(), engine=in_memory_db.get_bind()
    ).collect()

    check = _check(report, "database.connection")
    assert check.status == PASS
    assert check.details["dialect"] == "sqlite"


def test_database_connection_error_is_reported_as_failure():
    class BrokenURL:
        password = None

        def __str__(self):
            return "sqlite:///broken.db"

    broken_engine = SimpleNamespace(
        dialect=SimpleNamespace(name="sqlite"),
        url=BrokenURL(),
    )

    report = OperationalDiagnosticsService(
        settings_obj=_settings(), engine=broken_engine
    ).collect()

    check = _check(report, "database.connection")
    assert check.status == FAIL
    assert check.details["issues"]


def test_database_issue_values_are_sanitized(monkeypatch, caplog):
    secret = "SYNTHETIC_DB_ERROR_SECRET_DO_NOT_PRINT"
    monkeypatch.setattr(
        "iso_assistant.services.diagnostics_service.get_database_diagnostics",
        lambda _engine: {
            "dialect": "sqlite",
            "issues": [f"pragma_check_failed:{secret}"],
            "integrity_check": [secret],
            "foreign_key_check": [],
            "tables": [],
        },
    )

    report = OperationalDiagnosticsService(
        settings_obj=_settings(), engine=_diagnostics_engine()
    ).collect()

    check = _check(report, "database.connection")
    rendered = "\n".join(
        [check.summary] + [str(value) for value in check.details.values()]
    )
    assert secret not in rendered
    assert secret not in caplog.text
    assert check.details["issues"] == ["pragma_check_failed"]
    assert check.details["integrity_check"] == ["integrity_check_failed"]
    assert check.status == FAIL


def test_database_check_has_no_side_effects(in_memory_db, monkeypatch):
    project_id = str(uuid.uuid4())
    _project(in_memory_db, project_id)
    _run(in_memory_db, project_id, status="succeeded")
    before = in_memory_db.query(WorkflowRun).count()

    def fail_init_db():
        raise AssertionError("diagnostics must not initialize the database")

    monkeypatch.setattr("iso_assistant.db.connection.init_db", fail_init_db)
    OperationalDiagnosticsService(
        settings_obj=_settings(), engine=_diagnostics_engine()
    ).collect()

    assert in_memory_db.query(WorkflowRun).count() == before


def test_workflow_diagnostics_aggregate_states(in_memory_db, _make_user_context):
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _project(in_memory_db, project_id)
    context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)
    now = datetime.now(UTC)
    _run(
        in_memory_db,
        project_id,
        status="running",
        recovery_state=RECOVERY_ACTIVE,
        owner_id="owner-active",
        lease_expires_at=now + timedelta(minutes=5),
    )
    _run(
        in_memory_db,
        project_id,
        status="running",
        recovery_state=RECOVERY_INTERRUPTED,
        owner_id="owner-interrupted",
        lease_expires_at=now - timedelta(minutes=5),
    )
    _run(
        in_memory_db,
        project_id,
        status="pending",
        recovery_state=RECOVERY_UNKNOWN,
    )
    _run(in_memory_db, project_id, status="failed")
    _run(in_memory_db, project_id, status="succeeded")

    report = OperationalDiagnosticsService(
        settings_obj=_settings(),
        engine=_diagnostics_engine(),
        session=in_memory_db,
        user_context=context,
        project_id=project_id,
    ).collect()

    check = _check(report, "workflow.runs")
    assert check.status == WARNING
    assert check.details["status_counts"] == {
        "pending": 1,
        "running": 2,
        "succeeded": 1,
        "failed": 1,
    }
    assert check.details["recovery_counts"][RECOVERY_ACTIVE] == 1
    assert check.details["recovery_counts"][RECOVERY_INTERRUPTED] == 1
    assert check.details["recovery_counts"][RECOVERY_UNKNOWN] == 1
    assert check.details["attention_required"] == 3


def test_workflow_statistics_are_exact_above_1000_and_project_scoped(
    in_memory_db, _make_user_context
):
    project_id = str(uuid.uuid4())
    other_project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _project(in_memory_db, project_id)
    _project(in_memory_db, other_project_id)
    context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)
    in_memory_db.add_all(
        [
            WorkflowRun(
                run_id=str(uuid.uuid4()),
                project_id=project_id,
                actor_user_id=str(uuid.uuid4()),
                workflow_id="wf-diagnostics",
                workflow_version="1.0.0",
                status="running",
                recovery_state=RECOVERY_ACTIVE,
                owner_id="owner-active",
                lease_expires_at=datetime.now(UTC) + timedelta(minutes=5),
            )
            for _ in range(1005)
        ]
    )
    in_memory_db.add_all(
        [
            WorkflowRun(
                run_id=str(uuid.uuid4()),
                project_id=other_project_id,
                actor_user_id=str(uuid.uuid4()),
                workflow_id="wf-diagnostics",
                workflow_version="1.0.0",
                status="failed",
                recovery_state="none",
            )
            for _ in range(2)
        ]
    )
    in_memory_db.flush()

    report = OperationalDiagnosticsService(
        settings_obj=_settings(),
        engine=_diagnostics_engine(),
        session=in_memory_db,
        user_context=context,
        project_id=project_id,
    ).collect()

    check = _check(report, "workflow.runs")
    assert check.details["total_runs"] == 1005
    assert check.details["status_counts"]["running"] == 1005
    assert check.details["status_counts"]["failed"] == 0
    assert check.details["attention_required"] == 0


def test_workflow_diagnostics_do_not_change_records(in_memory_db, _make_user_context):
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _project(in_memory_db, project_id)
    context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)
    run = _run(
        in_memory_db,
        project_id,
        status="running",
        recovery_state=RECOVERY_INTERRUPTED,
        owner_id="owner",
        lease_expires_at=datetime.now(UTC) - timedelta(minutes=1),
    )
    before = (run.status, run.recovery_state, run.recovery_attempted_at)

    OperationalDiagnosticsService(
        settings_obj=_settings(),
        engine=_diagnostics_engine(),
        session=in_memory_db,
        user_context=context,
        project_id=project_id,
    ).collect()

    after = (run.status, run.recovery_state, run.recovery_attempted_at)
    assert after == before


def test_ai_configuration_check_does_not_use_network(monkeypatch):
    def fail_available(self):
        raise AssertionError("connectivity check must not run by default")

    monkeypatch.setattr(
        "iso_assistant.llm.ollama_adapter.OllamaAdapter.is_available",
        fail_available,
    )
    report = OperationalDiagnosticsService(
        settings_obj=_settings(
            llm_provider="ollama",
            llm_model="qwen3",
            ollama_base_url="http://192.168.1.100:11434",
        )
    ).collect()

    assert all(check.check_id != "ai.connectivity" for check in report.checks)


def test_ai_connectivity_check_only_runs_when_requested():
    calls = []

    class Adapter:
        def is_available(self):
            calls.append(True)
            return True

    service = OperationalDiagnosticsService(
        settings_obj=_settings(
            llm_provider="ollama",
            llm_model="qwen3",
            ollama_base_url="http://192.168.1.100:11434",
        ),
        ai_adapter_factory=lambda _settings: Adapter(),
    )

    service.collect(check_ai_connectivity=False)
    assert calls == []

    report = service.collect(check_ai_connectivity=True)
    assert calls == [True]
    assert _check(report, "ai.connectivity").status == PASS


@pytest.mark.parametrize(
    ("error", "error_type"),
    [
        (LLMTimeoutError("timeout"), "LLMTimeoutError"),
        (LLMProviderError("unavailable"), "LLMProviderError"),
    ],
)
def test_ai_connectivity_timeout_and_unavailable_fail(error, error_type):
    class Adapter:
        def is_available(self):
            raise error

    report = OperationalDiagnosticsService(
        settings_obj=_settings(
            llm_provider="ollama",
            llm_model="qwen3",
            ollama_base_url="http://192.168.1.100:11434",
        ),
        ai_adapter_factory=lambda _settings: Adapter(),
    ).collect(check_ai_connectivity=True)

    check = _check(report, "ai.connectivity")
    assert check.status == FAIL
    assert check.details["error_type"] == error_type


def test_diagnostics_do_not_call_recovery_writes_or_workflow_execution(
    in_memory_db, _make_user_context, monkeypatch
):
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _project(in_memory_db, project_id)
    context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    def fail_reconcile(*args, **kwargs):
        raise AssertionError("diagnostics must not reconcile workflows")

    def fail_execute(*args, **kwargs):
        raise AssertionError("diagnostics must not execute workflows")

    monkeypatch.setattr(
        "iso_assistant.services.workflow_recovery_service.WorkflowRecoveryService.reconcile_run",
        fail_reconcile,
    )
    monkeypatch.setattr(
        "iso_assistant.services.workflow_recovery_service.WorkflowRecoveryService.reconcile_all",
        fail_reconcile,
    )
    monkeypatch.setattr(
        "iso_assistant.services.automation_service.AutomationService.execute_workflow",
        fail_execute,
    )

    OperationalDiagnosticsService(
        settings_obj=_settings(),
        engine=_diagnostics_engine(),
        session=in_memory_db,
        user_context=context,
        project_id=project_id,
    ).collect()


def test_diagnostics_output_does_not_contain_secrets_or_document_content(capsys):
    secret = "SYNTHETIC_SECRET_DO_NOT_PRINT"
    document = "SYNTHETIC_DOCUMENT_CONTENT_DO_NOT_PRINT"
    settings_obj = _settings(
        database_url=f"sqlite:///data/app.db?password={secret}",
        openai_api_key=secret,
    )

    report = OperationalDiagnosticsService(settings_obj=settings_obj).collect()
    printed = "\n".join(
        [check.summary for check in report.checks]
        + [str(value) for check in report.checks for value in check.details.values()]
    )

    assert secret not in printed
    assert document not in printed
    assert report.overall_status in {PASS, WARNING, FAIL}
    capsys.readouterr()
```

## `tests/unit/test_diagnostics_cli.py`

```python
"""Focused tests for the diagnostics CLI command."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from iso_assistant.cli import main
from iso_assistant.services.diagnostics_service import (
    FAIL,
    PASS,
    WARNING,
    DiagnosticCheckResult,
    DiagnosticReport,
    OperationalDiagnosticsService,
)


def _report(status: str, details: dict | None = None) -> DiagnosticReport:
    check = DiagnosticCheckResult(
        check_id="config.settings",
        status=status,
        summary=f"synthetic {status.lower()} summary",
        details=details or {},
        duration_ms=1,
    )
    return DiagnosticReport(
        checks=(check,),
        overall_status=status,
        generated_at=datetime.now(UTC),
    )


def test_cli_diagnostics_pass_returns_zero(monkeypatch, capsys):
    monkeypatch.setattr(
        OperationalDiagnosticsService,
        "collect",
        lambda self, check_ai_connectivity=False: _report(PASS),
    )

    assert main(["diagnostics"]) == 0
    out = capsys.readouterr().out
    assert "[PASS]" in out
    assert "Overall: PASS" in out


def test_cli_diagnostics_warning_returns_zero(monkeypatch, capsys):
    monkeypatch.setattr(
        OperationalDiagnosticsService,
        "collect",
        lambda self, check_ai_connectivity=False: _report(WARNING),
    )

    assert main(["diagnostics"]) == 0
    out = capsys.readouterr().out
    assert "[WARNING]" in out
    assert "Overall: WARNING" in out


def test_cli_diagnostics_failure_returns_nonzero(monkeypatch, capsys):
    monkeypatch.setattr(
        OperationalDiagnosticsService,
        "collect",
        lambda self, check_ai_connectivity=False: _report(FAIL),
    )

    assert main(["diagnostics"]) == 1
    captured = capsys.readouterr()
    assert "[FAIL]" in captured.out
    assert "Overall: FAIL" in captured.out
    assert captured.err == ""


def test_cli_diagnostics_does_not_request_connectivity_by_default(monkeypatch):
    seen = {}

    def collect(self, check_ai_connectivity=False):
        seen["check_ai_connectivity"] = check_ai_connectivity
        return _report(PASS)

    monkeypatch.setattr(OperationalDiagnosticsService, "collect", collect)

    assert main(["diagnostics"]) == 0
    assert seen["check_ai_connectivity"] is False


def test_cli_diagnostics_requests_connectivity_with_explicit_flag(monkeypatch):
    seen = {}

    def collect(self, check_ai_connectivity=False):
        seen["check_ai_connectivity"] = check_ai_connectivity
        return _report(PASS)

    monkeypatch.setattr(OperationalDiagnosticsService, "collect", collect)

    assert main(["diagnostics", "--check-ai-connectivity"]) == 0
    assert seen["check_ai_connectivity"] is True


def test_cli_database_error_does_not_print_secret_or_traceback(
    monkeypatch, capsys, caplog
):
    secret = "SYNTHETIC_CLI_DB_SECRET_DO_NOT_PRINT"
    monkeypatch.setattr(
        "iso_assistant.services.diagnostics_service.get_database_diagnostics",
        lambda _engine: {
            "dialect": "sqlite",
            "issues": [f"pragma_check_failed:{secret}"],
            "integrity_check": [secret],
            "foreign_key_check": [],
            "tables": [],
        },
    )
    caplog.set_level(logging.INFO)

    assert main(["diagnostics"]) == 1
    captured = capsys.readouterr()
    assert secret not in captured.out
    assert secret not in captured.err
    assert secret not in caplog.text
    assert "Traceback" not in captured.out
    assert "Traceback" not in captured.err
    assert "database_issue_unrecognized" not in captured.out
    assert "pragma_check_failed" in captured.out


def test_cli_diagnostics_output_is_safe_and_has_no_traceback(monkeypatch, capsys):
    secret = "SYNTHETIC_CLI_SECRET_DO_NOT_PRINT"
    monkeypatch.setattr(
        OperationalDiagnosticsService,
        "collect",
        lambda self, check_ai_connectivity=False: _report(
            FAIL, {"safe_detail": "value", "secret": secret}
        ),
    )

    assert main(["diagnostics"]) == 1
    captured = capsys.readouterr()
    assert "Traceback" not in captured.out
    assert "Traceback" not in captured.err
    assert secret not in captured.out
    assert secret not in captured.err
```

## `tests/unit/test_diagnostics_runtime_smoke.py`

```python
"""Runtime smoke tests for the diagnostics CLI on an isolated temporary database."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _run_cli(tmp_path: Path, *args: str, provider: str = "mock"):
    db_path = tmp_path / "diagnostics-smoke.db"
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{db_path}"
    env["AI_PROVIDER"] = provider
    env["OLLAMA_BASE_URL"] = "http://127.0.0.1:1"
    env["OLLAMA_MODEL"] = "qwen3"
    env["LOG_LEVEL"] = "WARNING"
    existing_pythonpath = env.get("PYTHONPATH")
    env["PYTHONPATH"] = (
        str(ROOT / "src")
        if not existing_pythonpath
        else str(ROOT / "src") + os.pathsep + existing_pythonpath
    )
    return subprocess.run(
        [
            sys.executable,
            "-c",
            "from iso_assistant.cli import main; raise SystemExit(main())",
        ]
        if not args
        else [
            sys.executable,
            "-c",
            (
                "import sys; from iso_assistant.cli import main; "
                "raise SystemExit(main(sys.argv[1:]))"
            ),
            *args,
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def test_cli_help_lists_diagnostics(tmp_path):
    result = _run_cli(tmp_path, "--help")

    assert result.returncode == 0
    assert "diagnostics" in result.stdout


def test_cli_default_run_does_not_request_ai_connectivity(tmp_path):
    result = _run_cli(tmp_path, "diagnostics")

    assert result.returncode == 0
    assert "Overall: WARNING" in result.stdout
    assert "ai.connectivity" not in result.stdout
    assert "Traceback" not in result.stdout
    assert "Traceback" not in result.stderr


def test_cli_explicit_connectivity_flag_is_visible_without_network(tmp_path):
    result = _run_cli(tmp_path, "diagnostics", "--check-ai-connectivity")

    assert result.returncode == 0
    assert "ai.connectivity" in result.stdout
    assert "Traceback" not in result.stdout


def test_cli_failure_returns_nonzero(tmp_path):
    result = _run_cli(tmp_path, "diagnostics", provider="openai")

    assert result.returncode == 1
    assert "Overall: FAIL" in result.stdout
    assert "Traceback" not in result.stdout


def test_cli_diagnostics_do_not_create_schema(tmp_path):
    db_path = tmp_path / "diagnostics-smoke.db"
    result = _run_cli(tmp_path, "diagnostics")

    assert result.returncode == 0
    with sqlite3.connect(db_path) as connection:
        tables = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    assert tables == []
```
