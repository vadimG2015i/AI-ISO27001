# TASK 6.4.3 Stage 5.2 Full Sources — PART_1_SOURCE

Date: 2026-11-28  
Repository: `C:\projects\backup\1511\AI-ISO27001`

Complete source contents for Stage 5.2. No abbreviations or ellipses.

## Source 1: `src/iso_assistant/services/backup_restore_app_service.py`

```text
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
```

## Source 2: `ui/backup_restore.py`

```text
"""Administrative Backup & Restore web workspace (Stage 5.2).

Presentation only. Every operation is delegated to
``backup_restore_app_service`` (fail-closed RBAC) and the existing Backup Set,
Restore Staging, and Restore Activation services. The UI never opens SQLite,
copies files, computes hashes, or interprets the recovery journal itself.
"""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from iso_assistant.config import settings
from iso_assistant.services import backup_restore_app_service as app
from iso_assistant.services.restore_activation_service import RestoreActivationRequest
from iso_assistant.services.restore_staging_service import RestoreRequest
from ui.auth import TrustedSession

_MAINTENANCE_WARNING = (
    "Подтверждение является заявлением оператора. Приложение не обнаруживает "
    "автоматически все процессы, которые могут изменять базу данных или файлы. "
    "Технический write gate отсутствует."
)
_ATOMICITY_WARNING = (
    "Активация восстановления изменяет рабочую базу данных и файловые ресурсы. "
    "Операция не является глобально атомарной между SQLite и файловой системой. "
    "В случае сбоя может потребоваться ручное восстановление по журналу."
)
_AMBIGUOUS_WARNING = (
    "Автоматическое продолжение запрещено. Не выполняйте destructive операции "
    "до ручного анализа состояния файловой системы и журнала."
)


def _engine():
    from iso_assistant.db.connection import engine

    return engine


def _render_backup_management(context) -> None:
    st.subheader("Backup Management")
    st.warning(_MAINTENANCE_WARNING)
    with st.form("backup_create_form"):
        destination = st.text_input(
            "Backup Set destination", value=str(settings.backup_root)
        )
        offline = st.checkbox("I confirm the application is offline/quiescent")
        submitted = st.form_submit_button("Create Backup Set", type="primary")
    if submitted:
        if not offline:
            st.error("Offline/maintenance confirmation is required.")
        else:
            try:
                result = app.create_backup(
                    context,
                    _engine(),
                    Path(destination),
                    offline_confirmed=True,
                    upload_dir=settings.upload_dir,
                    export_dir=settings.export_dir,
                )
            except Exception:  # noqa: BLE001 - safe UI error
                st.error("Backup creation failed. See the service log for details.")
            else:
                st.success(f"Backup Set created: {result.backup_set_id}")
                st.write(f"Status: {result.status}")
                st.write(
                    f"Files: {result.file_count} ({result.total_size_bytes} bytes)"
                )

    st.divider()
    st.subheader("Available Backup Sets")
    try:
        summaries = app.list_backups(context, settings.backup_root)
    except Exception:  # noqa: BLE001
        summaries = []
    if not summaries:
        st.info("No Backup Sets found under the configured backup root.")
        return
    options = [s.backup_set_id for s in summaries]
    selected = st.selectbox("Select a Backup Set", options)
    summary = next(s for s in summaries if s.backup_set_id == selected)
    st.write(
        f"Created: {summary.created_at} | Status: {summary.status} | "
        f"Files: {summary.file_count} ({summary.total_size_bytes} bytes)"
    )
    if st.button("Verify selected Backup Set"):
        try:
            result = app.verify_backup(context, Path(summary.path))
        except Exception:  # noqa: BLE001
            st.error("Verification failed. See the service log for details.")
        else:
            st.write(f"Verification status: {result.status}")
            for check in result.checks:
                st.write(f"[{check.status}] {check.name}: {check.summary}")
            for warning in result.warnings:
                st.warning(warning)


def _render_restore_workspace(context) -> None:
    st.subheader("Restore Workspace")
    try:
        summaries = app.list_backups(context, settings.backup_root)
    except Exception:  # noqa: BLE001
        summaries = []
    if not summaries:
        st.info("No Backup Sets available to restore.")
        return
    options = [s.backup_set_id for s in summaries]
    selected = st.selectbox("Backup Set to restore", options, key="restore_backup")
    summary = next(s for s in summaries if s.backup_set_id == selected)

    with st.form("restore_stage_form"):
        database_target = st.text_input("Target database", value="")
        upload_target = st.text_input("Target uploads", value=str(settings.upload_dir))
        export_target = st.text_input("Target exports", value=str(settings.export_dir))
        operator_confirmed = st.checkbox("I have reviewed the restore intent")
        stage_submitted = st.form_submit_button("Preflight and stage")
    if stage_submitted:
        if not operator_confirmed:
            st.error("Operator confirmation is required.")
        else:
            try:
                result = app.stage_restore(
                    context,
                    RestoreRequest(
                        source_backup_set=Path(summary.path),
                        database_target=Path(database_target),
                        upload_target=Path(upload_target),
                        export_target=Path(export_target),
                        staging_parent=settings.restore_staging_parent,
                        operator_confirmed=True,
                    ),
                )
            except Exception:  # noqa: BLE001
                st.error("Restore staging failed. See the service log for details.")
            else:
                st.session_state["restore_stage_result"] = result
                st.write(f"Staging status: {result.status}")
                st.write(f"Operation ID: {result.operation_id}")
                for check in result.checks:
                    st.write(f"[{check.status}] {check.name}: {check.summary}")

    result = st.session_state.get("restore_stage_result")
    if result is None or result.status != "restore_staged_verified":
        return

    st.divider()
    st.subheader("Restore Preview")
    st.warning(_ATOMICITY_WARNING)
    st.write(f"Backup Set ID: {result.backup_set_id}")
    st.write(f"Staging operation ID: {result.operation_id}")
    st.write(f"Staging path: {result.staging_path}")
    st.write(f"Target database: {database_target}")
    st.write(f"Target uploads: {upload_target}")
    st.write(f"Target exports: {export_target}")

    with st.form("restore_activate_form"):
        maintenance = st.checkbox("I confirm maintenance/offline state")
        confirmation = st.text_input(
            "Type confirmation", value="", key="restore_confirmation"
        )
        activate = st.form_submit_button("Activate restore", type="primary")
    if activate:
        phrase = app.confirmation_phrase(result.backup_set_id or "")
        if not maintenance:
            st.error("Maintenance/offline confirmation is required.")
        elif not app.is_valid_confirmation(result.backup_set_id or "", confirmation):
            st.error(f"Confirmation must be exactly: {phrase}")
        else:
            try:
                activation = app.activate_restore(
                    context,
                    RestoreActivationRequest(
                        source_backup_set=Path(summary.path),
                        staged_restore_path=Path(result.staging_path),
                        database_target=Path(database_target),
                        upload_target=Path(upload_target),
                        export_target=Path(export_target),
                        staging_parent=settings.restore_staging_parent,
                        safety_backup_parent=settings.restore_safety_backup_parent,
                        journal_path=settings.restore_recovery_journal,
                        user_context=context,
                        maintenance_confirmed=True,
                        confirmation_text=confirmation,
                        backup_set_id=result.backup_set_id or "",
                    ),
                    _engine(),
                )
            except Exception:  # noqa: BLE001
                st.error("Activation could not be started. See the service log.")
            else:
                st.session_state["restore_activation_result"] = activation
                st.write(f"Activation status: {activation.status}")
                st.write(f"Rollback status: {activation.rollback_status}")
                st.write(f"Journal status: {activation.journal_status}")
                if activation.next_safe_step:
                    st.warning(activation.next_safe_step)


def _render_recovery_status(context) -> None:
    st.subheader("Recovery Status")
    st.caption("Read-only analysis. Inspection never performs recovery.")
    operation_id = st.text_input("Operation ID", value="", key="inspect_operation")
    if not operation_id:
        return
    if st.button("Inspect recovery journal"):
        rollback_dir = settings.restore_staging_parent / f"rollback-{operation_id}"
        safety = (
            settings.restore_safety_backup_parent
            / f"safety-backup-{st.session_state.get('inspect_backup_set_id', '')}-{operation_id}"
        )
        try:
            inspection = app.inspect_recovery_state(
                context,
                settings.restore_recovery_journal,
                operation_id,
                rollback_dir,
                safety,
            )
        except Exception:  # noqa: BLE001
            st.error("Recovery inspection failed.")
        else:
            st.write(f"State: {inspection.state}")
            st.write(f"Journal status: {inspection.journal_status}")
            for item in inspection.unresolved_renames:
                st.warning(f"Unresolved rename: {item}")
            if inspection.state in ("incomplete_activation", "incomplete_rollback"):
                st.warning(_AMBIGUOUS_WARNING)
            if inspection.next_safe_step:
                st.info(inspection.next_safe_step)


def render_backup_restore(trusted: TrustedSession, project) -> None:
    """Entry point for the Administration → Backup & Restore page."""

    context = trusted.context
    if context.role.value != "ADMINISTRATOR":
        st.error("Administrator role is required.")
        return
    st.title("Backup & Restore")
    backup_tab, restore_tab, recovery_tab = st.tabs(
        ["Backup Management", "Restore Workspace", "Recovery Status"]
    )
    with backup_tab:
        _render_backup_management(context)
    with restore_tab:
        _render_restore_workspace(context)
    with recovery_tab:
        _render_recovery_status(context)
```

## Source 3: `ui/auth.py`

```text
"""Trusted Streamlit integration helpers for TASK 05.6A.

This module is presentation-layer wiring only:
- it calls existing backend services/repositories for auth, bootstrap, and metrics
- it keeps session tokens server-side in Streamlit session_state only
- it revalidates sessions and project access on every protected render/action
- it never constructs trusted UserContext from UI state
- it never verifies passwords, assigns roles, or mutates domain data directly

UI pages must treat this as the single gate for protected access.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import streamlit as st
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from iso_assistant.config import settings
from iso_assistant.constants import MembershipStatus, Permission, UserRole
from iso_assistant.db.connection import SessionLocal, init_db
from iso_assistant.db.models import LocalUser, Project, ProjectMembership
from iso_assistant.db.repository import ControlRepository, DocumentRepository
from iso_assistant.db.standards_loader import seed_database_standards
from iso_assistant.domain_config import UnauthorizedActionError, UserContext
from iso_assistant.security.authentication import (
    AuthenticationError,
    AuthenticationService,
    InvalidSessionError,
)
from iso_assistant.security.bootstrap import (
    BootstrapConflictError,
    BootstrapInputError,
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
from iso_assistant.services.document_service import DocumentService
from iso_assistant.services.gap_analysis import GapAnalysisService
from iso_assistant.services.risk_service import RiskService

SESSION_TOKEN_KEY = "auth_session_token"
SELECTED_PROJECT_ID_KEY = "selected_project_id"

GENERIC_AUTH_ERROR = (
    "Authentication failed. Please check your credentials and try again."
)
GENERIC_SESSION_EXPIRED = "Your session is no longer valid. Please sign in again."
GENERIC_ACCESS_ERROR = "You do not have access to the requested project or action."
GENERIC_UNAVAILABLE = "This information is not available right now."
GENERIC_BOOTSTRAP_ERROR = (
    "Initial setup could not be completed. Please review the input and try again."
)


@dataclass(frozen=True)
class TrustedSession:
    token: str
    context: UserContext
    username: str
    display_name: str
    must_change_password: bool


@dataclass(frozen=True)
class AccessibleProject:
    id: str
    name: str
    organization_name: str
    scope_description: str | None


class UIFlowError(Exception):
    """Safe, user-displayable UI flow error."""


def _init_state() -> None:
    st.session_state.setdefault(SESSION_TOKEN_KEY, None)
    st.session_state.setdefault(SELECTED_PROJECT_ID_KEY, None)
    st.session_state.setdefault("ui_init_error", None)


def _open_db() -> Session:
    return SessionLocal()


def _safe_user_message(exc: Exception, fallback: str) -> str:
    # Never expose raw exception details, SQL, stack traces, tokens, or hashes.
    if isinstance(exc, UIFlowError):
        return str(exc) or fallback
    if isinstance(exc, (InvalidSessionError,)):
        return GENERIC_SESSION_EXPIRED
    if isinstance(exc, (AuthenticationError,)):
        return GENERIC_AUTH_ERROR
    if isinstance(exc, (UnauthorizedActionError, UserManagementAuthorizationError)):
        return GENERIC_ACCESS_ERROR
    if isinstance(
        exc, (UserManagementInputError, BootstrapInputError, PasswordPolicyError)
    ):
        msg = str(exc).strip()
        return msg if msg else fallback
    if isinstance(exc, (UserManagementConflictError, BootstrapConflictError)):
        msg = str(exc).strip()
        return msg if msg else fallback
    if isinstance(exc, (UserManagementNotFoundError,)):
        return "The requested account or project could not be found."
    return fallback


def _ensure_app_initialized() -> tuple[bool, str | None]:
    """Idempotent startup: schema checks/init and baseline standards seed if needed.

    Does not create users/projects/memberships automatically.
    """
    _init_state()
    if st.session_state.get("ui_init_error"):
        return False, st.session_state["ui_init_error"]
    try:
        init_db()
        db = _open_db()
        try:
            # Seed only when baseline catalog is missing/incomplete; idempotent.
            if ControlRepository.count_controls(db) == 0:
                seed_database_standards(db)
                db.commit()
        finally:
            db.close()
        return True, None
    except Exception:  # noqa: BLE001 - fail safe with generic UI message
        msg = "Application initialization failed. Please contact an administrator."
        st.session_state["ui_init_error"] = msg
        return False, msg


def clear_auth_state(*, keep_init_error: bool = True) -> None:
    init_error = st.session_state.get("ui_init_error") if keep_init_error else None
    for key in list(st.session_state.keys()):
        if key in {"ui_init_error"}:
            continue
        del st.session_state[key]
    _init_state()
    if keep_init_error:
        st.session_state["ui_init_error"] = init_error


def get_token() -> str | None:
    token = st.session_state.get(SESSION_TOKEN_KEY)
    return token if isinstance(token, str) and token else None


def set_token(token: str) -> None:
    st.session_state[SESSION_TOKEN_KEY] = token


def logout_current_session() -> None:
    token = get_token()
    if token:
        try:
            db = _open_db()
            try:
                AuthenticationService(db).logout(token)
            finally:
                db.close()
        except Exception:  # noqa: BLE001,S110 - best-effort logout; local state must clear
            pass
    clear_auth_state()


def _username_for_context(db: Session, context: UserContext) -> tuple[str, str]:
    user = db.get(LocalUser, context.user_id)
    if user is None or not user.is_active:
        raise InvalidSessionError("Invalid or expired session.")
    return user.username, (user.display_name or user.username)


def resolve_trusted_session() -> TrustedSession | None:
    """Revalidates current token and returns trusted session details or None."""
    token = get_token()
    if not token:
        return None
    db = _open_db()
    try:
        context = AuthenticationService(db).validate_session(token)
        username, display_name = _username_for_context(db, context)
        # Trusted self-service read; requires authenticated context.
        details = UserManagementService(db).get_user(context, username)
        must_change = bool(details.get("must_change_password", False))
        return TrustedSession(
            token=token,
            context=context,
            username=username,
            display_name=display_name,
            must_change_password=must_change,
        )
    except (
        InvalidSessionError,
        AuthenticationError,
        UserManagementError,
        UnauthorizedActionError,
        SQLAlchemyError,
    ):
        clear_auth_state()
        return None
    finally:
        db.close()


def authenticate_user(username: str, password: str) -> tuple[bool, str | None]:
    try:
        db = _open_db()
        try:
            token = AuthenticationService(db).authenticate(username, password)
            set_token(token)
            st.session_state[SELECTED_PROJECT_ID_KEY] = None
            return True, None
        finally:
            db.close()
    except Exception as exc:  # noqa: BLE001 - generic auth failure
        clear_auth_state()
        return False, _safe_user_message(exc, GENERIC_AUTH_ERROR)


def change_own_password(
    current_password: str, new_password: str, confirm_password: str
) -> tuple[bool, str | None]:
    trusted = resolve_trusted_session()
    if trusted is None:
        return False, GENERIC_SESSION_EXPIRED
    try:
        validate_password_confirmation(new_password, confirm_password)
    except Exception as exc:  # noqa: BLE001 - safe validation message
        return False, _safe_user_message(exc, "Password confirmation does not match.")
    db = _open_db()
    try:
        UserManagementService(db).change_own_password(
            trusted.context,
            current_password=current_password,
            new_password=new_password,
            session_token=trusted.token,
        )
        return True, None
    except Exception as exc:  # noqa: BLE001 - safe password-change failure
        # Session may have been revoked/invalidated; force revalidation path.
        if isinstance(exc, (UserManagementAuthorizationError, InvalidSessionError)):
            clear_auth_state()
            return False, GENERIC_SESSION_EXPIRED
        return False, _safe_user_message(exc, "Unable to change password.")
    finally:
        db.close()


def has_active_admin() -> bool:
    db = _open_db()
    try:
        from iso_assistant.constants import UserRole

        return (
            db.query(LocalUser)
            .filter(
                LocalUser.is_active.is_(True),
                LocalUser.global_role == UserRole.ADMINISTRATOR.value,
            )
            .first()
            is not None
        )
    except Exception:  # noqa: BLE001 - fail closed
        return True  # fail closed: do not expose bootstrap when uncertain
    finally:
        db.close()


def bootstrap_first_admin(
    username: str, password: str, confirm_password: str
) -> tuple[bool, str | None]:
    try:
        validate_password_confirmation(password, confirm_password)
        db = _open_db()
        try:
            BootstrapService(db).bootstrap_admin(username=username, password=password)
            return True, None
        finally:
            db.close()
    except Exception as exc:  # noqa: BLE001 - safe bootstrap failure
        return False, _safe_user_message(exc, GENERIC_BOOTSTRAP_ERROR)


def list_accessible_projects(context: UserContext) -> list[AccessibleProject]:
    if not context.project_ids:
        return []
    db = _open_db()
    try:
        rows = (
            db.query(Project)
            .join(ProjectMembership, ProjectMembership.project_id == Project.id)
            .filter(
                Project.id.in_(set(context.project_ids)),
                ProjectMembership.user_id == context.user_id,
                ProjectMembership.status == MembershipStatus.ACTIVE.value,
            )
            .order_by(Project.name.asc())
            .all()
        )
        return [
            AccessibleProject(
                id=p.id,
                name=p.name,
                organization_name=p.organization_name,
                scope_description=p.scope_description,
            )
            for p in rows
        ]
    except Exception:  # noqa: BLE001 - fail closed to no accessible projects
        return []
    finally:
        db.close()


def get_valid_selected_project(trusted: TrustedSession) -> AccessibleProject | None:
    projects = list_accessible_projects(trusted.context)
    if not projects:
        st.session_state[SELECTED_PROJECT_ID_KEY] = None
        return None
    selected = st.session_state.get(SELECTED_PROJECT_ID_KEY)
    allowed_ids = {p.id for p in projects}
    if selected not in allowed_ids:
        selected = projects[0].id
        st.session_state[SELECTED_PROJECT_ID_KEY] = selected
    for p in projects:
        if p.id == selected:
            return p
    st.session_state[SELECTED_PROJECT_ID_KEY] = projects[0].id
    return projects[0]


def require_trusted_session(
    *, allow_password_change: bool = False
) -> TrustedSession | None:
    """Gate for protected pages. Reruns to login/required flow when needed."""
    ok, init_error = _ensure_app_initialized()
    if not ok:
        st.error(init_error or GENERIC_UNAVAILABLE)
        st.stop()

    trusted = resolve_trusted_session()
    if trusted is None:
        st.session_state[SELECTED_PROJECT_ID_KEY] = None
        st.warning(GENERIC_SESSION_EXPIRED)
        render_login_screen()
        st.stop()

    if trusted.must_change_password and not allow_password_change:
        render_password_change_screen(trusted, mandatory=True)
        st.stop()
    return trusted


def render_login_screen() -> None:
    st.title("AI ISO 27001 Compliance Assistant")
    st.caption("Sign in with your local account.")

    if not has_active_admin():
        st.info(
            "No active administrator account was found. Complete initial administrator setup."
        )
        with st.form("bootstrap_admin_form", clear_on_submit=False):
            username = st.text_input("Administrator username")
            password = st.text_input("Password", type="password")
            confirm = st.text_input("Confirm password", type="password")
            submitted = st.form_submit_button("Create administrator", type="primary")
        if submitted:
            success, error = bootstrap_first_admin(username, password, confirm)
            if success:
                st.success("Administrator account created. Sign in to continue.")
                st.rerun()
            else:
                st.error(error or GENERIC_BOOTSTRAP_ERROR)
        st.caption("Passwords and setup details are never displayed after submission.")
        return

    with st.form("login_form", clear_on_submit=False):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Sign in", type="primary")
    if submitted:
        success, error = authenticate_user(username, password)
        if success:
            st.rerun()
        else:
            st.error(error or GENERIC_AUTH_ERROR)


def render_password_change_screen(trusted: TrustedSession, *, mandatory: bool) -> None:
    st.title("Password change required" if mandatory else "Change password")
    if mandatory:
        st.warning("You must change your password before accessing the application.")
    with st.form("password_change_form", clear_on_submit=False):
        current_password = st.text_input("Current password", type="password")
        new_password = st.text_input("New password", type="password")
        confirm_password = st.text_input("Confirm new password", type="password")
        submitted = st.form_submit_button("Update password", type="primary")
    if submitted:
        success, error = change_own_password(
            current_password, new_password, confirm_password
        )
        if success:
            st.success("Password updated. Please continue.")
            st.rerun()
        else:
            st.error(error or "Unable to change password.")
    if not mandatory and st.button("Back"):
        st.rerun()


def render_project_selector(trusted: TrustedSession) -> AccessibleProject | None:
    projects = list_accessible_projects(trusted.context)
    if not projects:
        st.session_state[SELECTED_PROJECT_ID_KEY] = None
        st.warning("No accessible projects are assigned to your account.")
        return None
    options = {f"{p.name} ({p.organization_name})": p.id for p in projects}
    labels = list(options.keys())
    current = get_valid_selected_project(trusted)
    current_id = current.id if current else projects[0].id
    current_label = next(
        (l for l, pid in options.items() if pid == current_id), labels[0]
    )
    selected_label = st.selectbox(
        "Active project",
        labels,
        index=labels.index(current_label),
        key="__project_selector",
    )
    st.session_state[SELECTED_PROJECT_ID_KEY] = options[selected_label]
    return get_valid_selected_project(trusted)


def _count_documents(
    db: Session, project_id: str, context: UserContext
) -> tuple[int | str, str | None]:
    try:
        docs = DocumentService.list_documents(db, project_id, user_context=context)
        return len(docs), None
    except Exception:  # noqa: BLE001 - degrade safely to fallback/not available
        try:
            # Fallback read path only if service path fails unexpectedly; still scoped.
            context.require_permission(Permission.VIEW_PROJECT)
            context.require_project_access(project_id)
            return len(DocumentRepository.list_project_documents(db, project_id)), None
        except Exception:  # noqa: BLE001 - metrics must degrade safely
            return "Not available", "Unavailable"


def load_project_dashboard(
    trusted: TrustedSession, project: AccessibleProject
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "project": project,
        "iso_total_controls": len(
            __import__(
                "iso_assistant.db.standards_loader", fromlist=["ISO_27001_2022_DATA"]
            ).ISO_27001_2022_DATA
        ),
        "documents": "Not available",
        "gap": None,
        "risk": None,
        "errors": [],
    }
    db = _open_db()
    try:
        # Revalidate project access in trusted context before reads.
        trusted.context.require_project_access(project.id)
        data["documents"], doc_err = _count_documents(db, project.id, trusted.context)
        if doc_err:
            data["errors"].append("Document metrics unavailable.")
        try:
            data["gap"] = GapAnalysisService.get_compliance_metrics(
                db, project.id, user_context=trusted.context
            )
        except Exception:  # noqa: BLE001 - dashboard must not expose service internals
            data["errors"].append("Gap analysis metrics unavailable.")
        try:
            data["risk"] = RiskService.get_risk_metrics(
                db, project.id, user_context=trusted.context
            )
        except Exception:  # noqa: BLE001 - dashboard must not expose service internals
            data["errors"].append("Risk metrics unavailable.")
        try:
            db_count = ControlRepository.count_controls(db)
            if db_count:
                data["iso_total_controls"] = db_count
        except Exception:  # noqa: BLE001,S110 - optional count fallback
            pass
        return data
    finally:
        db.close()


def render_sidebar(trusted: TrustedSession, project: AccessibleProject | None) -> str:
    with st.sidebar:
        st.markdown(f"**Signed in:** {trusted.display_name}")
        st.caption(f"Role: {trusted.context.role.value}")
        if project:
            st.caption(f"Project: {project.name}")
        st.divider()
        pages = ["Dashboard"]
        # Visibility hints only; pages must enforce permissions.
        if trusted.context.has_permission(Permission.VIEW_PROJECT):
            pages.extend(
                [
                    "Evidence",
                    "Document Workspace",
                    "Automation Center",
                    "ISO Controls (Placeholder)",
                    "Gap Analysis (Placeholder)",
                    "Risk Register (Placeholder)",
                    "Reports (Placeholder)",
                ]
            )
        pages.append("Settings")
        if trusted.context.role == UserRole.ADMINISTRATOR:
            pages.insert(len(pages) - 1, "Backup & Restore")
        requested_nav = st.session_state.pop("nav_requested", None)
        if requested_nav:
            st.session_state["nav_selection"] = requested_nav
        selection = st.radio("Navigation", pages, index=0, key="nav_selection")
        st.divider()
        if st.button("Change password", use_container_width=True):
            st.session_state["show_password_change"] = True
            st.rerun()
        if st.button("Log out", use_container_width=True):
            logout_current_session()
            st.rerun()
    return selection


def render_placeholder(
    title: str,
    description: str,
    trusted: TrustedSession,
    project: AccessibleProject | None,
) -> None:
    st.header(title)
    st.info("Not implemented yet.")
    st.write(description)
    if project is None:
        st.warning("Select an accessible project to continue.")
    elif not trusted.context.has_permission(Permission.VIEW_PROJECT):
        st.error(GENERIC_ACCESS_ERROR)


def render_settings(trusted: TrustedSession, project: AccessibleProject | None) -> None:
    st.header("Settings")
    st.subheader("Account")
    st.write(f"Display name: {trusted.display_name}")
    st.write(f"Role: {trusted.context.role.value}")
    st.write(f"Accessible projects: {len(trusted.context.project_ids)}")
    if st.button("Change my password"):
        st.session_state["show_password_change"] = True
        st.rerun()
    st.subheader("Application")
    # Avoid exposing sensitive runtime details (DB URI, secrets, tokens, provider internals).
    st.write(f"Application: {settings.app_name}")
    st.write(
        "AI/provider and advanced configuration are managed by administrators outside this screen."
    )
    st.subheader("Modules")
    st.caption(
        "ISO Controls, Gap Analysis, Risk Register, and Reports remain placeholders in this release. Evidence management is available with backend-enforced RBAC and project isolation."
    )


def render_dashboard(
    trusted: TrustedSession, project: AccessibleProject | None
) -> None:
    st.header("Project dashboard")
    if project is None:
        st.warning("No accessible projects are assigned to your account.")
        st.info("Contact an administrator to grant project access.")
        return
    if not trusted.context.has_permission(Permission.VIEW_PROJECT):
        st.error(GENERIC_ACCESS_ERROR)
        return

    st.subheader("Project context")
    st.write(f"**Name:** {project.name}")
    st.write(f"**Organization:** {project.organization_name}")
    st.write(f"**Scope:** {project.scope_description or 'Not specified'}")

    try:
        data = load_project_dashboard(trusted, project)
    except UnauthorizedActionError:
        st.error(GENERIC_ACCESS_ERROR)
        return
    except Exception:  # noqa: BLE001 - safe dashboard failure
        st.error("Dashboard metrics could not be loaded.")
        return

    for err in data.get("errors", []):
        st.warning(err)

    gap = data.get("gap") or {}
    risk = data.get("risk") or {}

    c1, c2, c3, c4 = st.columns(4)
    c1.metric(
        "ISO controls (baseline)", data.get("iso_total_controls", "Not available")
    )
    c2.metric("Documents", data.get("documents", "Not available"))
    c3.metric("Assessed controls", gap.get("assessed_controls_count", "Not available"))
    c4.metric(
        "Pending review (AI draft)", gap.get("pending_review_count", "Not available")
    )

    c5, c6, c7, c8 = st.columns(4)
    c5.metric(
        "Applicable controls", gap.get("total_applicable_controls", "Not available")
    )
    c6.metric(
        "Approved assessments",
        gap.get(
            "approved_applicable_controls_count",
            gap.get("approved_assessments_count", "Not available"),
        ),
    )
    c7.metric("Open risks", risk.get("open_risks", "Not available"))
    c8.metric(
        "Overdue treatments", risk.get("overdue_treatment_plans", "Not available")
    )

    st.subheader("Compliance and risk summary")
    left, right = st.columns(2)
    with left:
        st.markdown("**Gap analysis (project-scoped)**")
        if gap:
            st.write(
                f"Assessment coverage: {gap.get('assessment_coverage_pct', 'Not available')}%"
            )
            st.write(
                f"Evidence-mapped controls: {gap.get('controls_with_accepted_evidence', gap.get('controls_with_evidence_count', 'Not available'))}"
            )
            st.write(
                f"Compliance rate (approved): {gap.get('compliance_rate_pct', 'Not available')}%"
            )
            dist = gap.get("status_distribution") or {}
            st.caption(
                "Status distribution: "
                + (
                    ", ".join(f"{k}: {v}" for k, v in sorted(dist.items()))
                    if dist
                    else "Not available"
                )
            )
        else:
            st.caption("Not available.")
    with right:
        st.markdown("**Risk register (project-scoped)**")
        if risk:
            st.write(f"Total risks: {risk.get('total_risks', 'Not available')}")
            st.write(f"In progress: {risk.get('in_progress_risks', 'Not available')}")
            st.write(f"Treated: {risk.get('treated_risks', 'Not available')}")
            st.write(f"Accepted: {risk.get('accepted_risks', 'Not available')}")
        else:
            st.caption("Not available.")

    st.subheader("Other status")
    st.write("Evidence verification breakdown: Not available")
    st.write("Recent audit events: Not available")
    st.caption(
        "Metrics are project-scoped and sourced from authorized backend services where available. AI drafts are not counted as approved."
    )


def run_app() -> None:
    st.set_page_config(page_title="AI ISO 27001 Compliance Assistant", layout="wide")
    ok, init_error = _ensure_app_initialized()
    if not ok:
        st.error(init_error or GENERIC_UNAVAILABLE)
        return

    trusted = resolve_trusted_session()
    if trusted is None:
        render_login_screen()
        return

    if trusted.must_change_password or st.session_state.get("show_password_change"):
        render_password_change_screen(trusted, mandatory=trusted.must_change_password)
        if not trusted.must_change_password and st.session_state.get(
            "show_password_change"
        ):
            # allow cancel by clearing flag when user navigates away via rerun button logic above
            pass
        if st.session_state.get("show_password_change") and st.button(
            "Cancel password change"
        ):
            st.session_state["show_password_change"] = False
            st.rerun()
        return

    # Project selection is required context for project-scoped areas.
    st.sidebar.empty()  # avoid stale sidebar fragments before render
    # Render project selector in main area for visibility and trusted validation.
    with st.container():
        project = None
        # Precompute trusted project in sidebar flow: render selector first in sidebar-like section? easier: top area
    # We'll render selector and then sidebar + content.
    # Temporary layout: selector above content.
    top_left, top_right = st.columns([3, 1])
    with top_left:
        project = render_project_selector(trusted)
    with top_right:
        st.write("")
        st.write("")
        if st.button("Refresh access"):
            st.rerun()

    selection = render_sidebar(trusted, project)

    # Revalidate after any rerun-triggering action/navigation context.
    trusted = resolve_trusted_session()
    if trusted is None:
        st.warning(GENERIC_SESSION_EXPIRED)
        render_login_screen()
        return
    if trusted.must_change_password:
        render_password_change_screen(trusted, mandatory=True)
        return
    project = get_valid_selected_project(trusted)

    if selection == "Dashboard":
        render_dashboard(trusted, project)
    elif selection == "Evidence":
        from ui.evidence import render_evidence_page

        render_evidence_page(trusted, project)
    elif selection == "Document Workspace":
        from ui.document_workspace import render_document_workspace

        render_document_workspace(trusted, project)
    elif selection == "Automation Center":
        from ui.automation_center import render_automation_center

        render_automation_center(trusted, project)
    elif selection == "Backup & Restore":
        from ui.backup_restore import render_backup_restore

        render_backup_restore(trusted, project)
    elif selection == "ISO Controls (Placeholder)":
        render_placeholder(
            "ISO 27001 controls",
            "Control catalog browsing and mapping will be available in a future phase.",
            trusted,
            project,
        )
    elif selection == "Gap Analysis (Placeholder)":
        render_placeholder(
            "Gap analysis",
            "AI-assisted and human-approved gap analysis workflows will be available in a future phase.",
            trusted,
            project,
        )
    elif selection == "Risk Register (Placeholder)":
        render_placeholder(
            "Risk register",
            "Risk creation, treatment, and review workflows will be available in a future phase.",
            trusted,
            project,
        )
    elif selection == "Reports (Placeholder)":
        render_placeholder(
            "Reports",
            "Audit-ready report generation and exports will be available in a future phase.",
            trusted,
            project,
        )
    elif selection == "Settings":
        render_settings(trusted, project)
    else:
        render_dashboard(trusted, project)
```

## Source 4: `src/iso_assistant/config.py`

```text
"""Application configuration module.

Defines strongly-typed configuration settings using Pydantic Settings,
supporting loading from environment variables, .env files, and runtime overrides.
"""

from pathlib import Path

from pydantic import AliasChoices, Field, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent


class DatabaseConfigurationError(RuntimeError):
    """Raised when database configuration cannot initialize the SQLAlchemy engine."""


class Settings(BaseSettings):
    """Global application settings and security thresholds."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    # General
    app_name: str = Field(
        default="AI ISO 27001 Compliance Assistant",
        description="Application display name",
    )
    debug: bool = Field(
        default=False, description="Enable debug mode and verbose logging"
    )
    log_level: str = Field(
        default="INFO",
        description="Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)",
    )
    log_format: str = Field(
        default="text", description="Operational logging format (text or json)"
    )

    # Storage & Persistence (SQLite initial database)
    database_url: str = Field(
        default=f"sqlite:///{BASE_DIR}/data/app.db",
        min_length=1,
        description="SQLAlchemy database connection URI (SQLite default)",
    )
    upload_dir: Path = Field(
        default=BASE_DIR / "data" / "uploads",
        description="Local directory for temporary or persistent storage of uploaded files",
    )
    export_dir: Path = Field(
        default=BASE_DIR / "data" / "exports",
        description="Local directory for generated assessment report export artifacts",
    )
    standards_dir: Path = Field(
        default=BASE_DIR / "data" / "standards",
        description="Directory containing non-copyrighted structural standard references",
    )
    backup_root: Path = Field(
        default=BASE_DIR / "data" / "backups",
        description="Root directory that contains Backup Sets",
    )
    restore_staging_parent: Path = Field(
        default=BASE_DIR / "data" / "restore-staging",
        description="Parent directory for isolated restore staging candidates",
    )
    restore_safety_backup_parent: Path = Field(
        default=BASE_DIR / "data" / "restore-safety",
        description="Parent directory for pre-activation safety Backup Sets",
    )
    restore_recovery_journal: Path = Field(
        default=BASE_DIR / "data" / "restore-journal.jsonl",
        description="External append-only recovery journal path",
    )

    # File Upload Security Settings
    max_file_size_bytes: int = Field(
        default=25 * 1024 * 1024,  # 25 MB
        gt=0,
        description="Maximum allowed upload file size in bytes",
    )
    allowed_extensions: tuple[str, ...] = Field(
        default=(".pdf", ".docx", ".xlsx"),
        description="Permitted document file extensions",
    )
    allowed_mime_types: tuple[str, ...] = Field(
        default=(
            "application/pdf",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ),
        description="Permitted MIME types verified against file headers",
    )

    # AI / LLM Configuration (Optional & Configurable)
    llm_provider: str = Field(
        default="mock",
        validation_alias=AliasChoices("AI_PROVIDER", "LLM_PROVIDER", "llm_provider"),
        description=(
            "Active AI provider backend. Supported: 'mock' (explicit test/local mode) and 'ollama'. "
            "Unsupported providers fail closed."
        ),
    )
    llm_model: str = Field(
        default="mock-audit-v1",
        validation_alias=AliasChoices("OLLAMA_MODEL", "LLM_MODEL", "llm_model"),
        description="Model identifier to invoke for the configured provider",
    )
    llm_temperature: float = Field(
        default=0.1,
        ge=0.0,
        description="Sampling temperature for deterministic audit output",
    )
    llm_request_timeout: int = Field(
        default=60,
        gt=0,
        description="Legacy LLM request timeout (seconds); retained for compatibility",
    )

    # Local Authentication & Session Policy
    auth_password_min_length: int = Field(
        default=12,
        ge=8,
        description="Minimum accepted password length for local accounts",
    )
    auth_password_max_length: int = Field(
        default=128,
        ge=1,
        description="Maximum accepted password length; bounds input processing cost",
    )
    auth_max_failed_logins: int = Field(
        default=5,
        ge=1,
        description="Consecutive failed local logins before the account is locked",
    )
    auth_lockout_minutes: int = Field(
        default=15,
        ge=1,
        description="Duration of the local login lockout window",
    )
    auth_session_ttl_minutes: int = Field(
        default=720,
        ge=1,
        description="Lifetime of a newly issued server-side auth session",
    )
    auth_argon2_time_cost: int = Field(
        default=3, ge=1, description="Argon2id time cost"
    )
    auth_argon2_memory_cost_kib: int = Field(
        default=64 * 1024,
        ge=8,
        description="Argon2id memory cost in KiB",
    )
    auth_argon2_parallelism: int = Field(
        default=2, ge=1, description="Argon2id parallelism lanes"
    )
    auth_argon2_hash_len: int = Field(
        default=32, ge=16, description="Argon2id output length in bytes"
    )
    auth_argon2_salt_len: int = Field(
        default=16, ge=8, description="Argon2id salt length in bytes"
    )

    # Provider Credentials / Endpoints (Optional unless required by selected provider)
    openai_api_key: str | None = Field(
        default=None, description="OpenAI API Key (unsupported provider in this build)"
    )
    gemini_api_key: str | None = Field(
        default=None,
        description="Google Gemini API Key (unsupported provider in this build)",
    )
    anthropic_api_key: str | None = Field(
        default=None,
        description="Anthropic API Key (unsupported provider in this build)",
    )
    ollama_base_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("OLLAMA_BASE_URL", "ollama_base_url"),
        description="Ollama server base URL, e.g. http://192.168.1.100:11434",
    )
    ollama_connect_timeout: float = Field(
        default=10.0,
        gt=0,
        validation_alias=AliasChoices(
            "OLLAMA_CONNECT_TIMEOUT", "ollama_connect_timeout"
        ),
        description="Ollama HTTP connect timeout in seconds",
    )
    ollama_read_timeout: float = Field(
        default=180.0,
        gt=0,
        validation_alias=AliasChoices("OLLAMA_READ_TIMEOUT", "ollama_read_timeout"),
        description="Ollama HTTP read/write timeout in seconds",
    )
    azure_openai_endpoint: str | None = Field(
        default=None,
        description="Azure OpenAI Endpoint (unsupported provider in this build)",
    )
    azure_openai_api_key: str | None = Field(
        default=None,
        description="Azure OpenAI Key (unsupported provider in this build)",
    )

    @field_validator("auth_password_max_length")
    @classmethod
    def _validate_password_length_order(cls, value: int, info: ValidationInfo) -> int:
        min_length = info.data.get("auth_password_min_length")
        if min_length is not None and value < min_length:
            raise ValueError(
                "AUTH_PASSWORD_MAX_LENGTH must be greater than or equal to "
                "AUTH_PASSWORD_MIN_LENGTH."
            )
        return value


settings = Settings()
```

## Source 5: `src/iso_assistant/domain_config.py`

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
