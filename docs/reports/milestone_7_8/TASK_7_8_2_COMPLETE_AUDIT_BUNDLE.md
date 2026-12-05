# TASK 7.8.2 - Complete Audit Bundle

Self-contained audit bundle for TASK 7.8.2 (UI Runtime Reliability & Context Isolation).

- Repository: `C:\projects\backup\1511\AI-ISO27001`
- Branch: `feature/document-ingestion`
- HEAD: `6616788c5d4cd59bc9c989ad10a8fcd5c7157354`
- Generated read-only from the actual repository files; no source was modified.

## Contents

| Part | # | Artifact | Repository path | Appendix file |
|------|---|----------|-----------------|---------------|
| A | 1 | `runtime.py` | `ui/runtime.py` | `task_7_8_2_appendices/A1_ui_runtime.py` |
| A | 2 | `context.py` | `ui/context.py` | `task_7_8_2_appendices/A2_ui_context.py` |
| A | 3 | `auth.py` | `ui/auth.py` | `task_7_8_2_appendices/A3_ui_auth.py` |
| B | 4 | `test_runtime.py` | `tests/unit/ui/test_runtime.py` | `task_7_8_2_appendices/A4_test_runtime.py` |
| B | 5 | `test_context.py` | `tests/unit/ui/test_context.py` | `task_7_8_2_appendices/A5_test_context.py` |
| C | 6 | `C1_full_regression.txt` | `docs/reports/milestone_7_8/task_7_8_2_appendices/C1_full_regression.txt` | `task_7_8_2_appendices/C1_full_regression.txt` |
| C | 7 | `B1_git_status_final.txt` | `docs/reports/milestone_7_8/task_7_8_2_appendices/B1_git_status_final.txt` | `task_7_8_2_appendices/B1_git_status_final.txt` |
| C | 8 | `B2_git_diffstat.txt` | `docs/reports/milestone_7_8/task_7_8_2_appendices/B2_git_diffstat.txt` | `task_7_8_2_appendices/B2_git_diffstat.txt` |

## Part A - Source files

### 1. `runtime.py`

- Repository path: `ui/runtime.py`
- Appendix file: `task_7_8_2_appendices/A1_ui_runtime.py`
- SHA-256 (repository): `B13804851C3174F306B2883824FE801CBB661C3115A99958CB330DE5BA694CAF`
- SHA-256 (appendix): `B13804851C3174F306B2883824FE801CBB661C3115A99958CB330DE5BA694CAF`
- Comparison: MATCH

```python
"""UI runtime error boundaries (TASK 7.8.2 Work Package A).

The pure helpers in this module are deliberately free of Streamlit imports so the
classification and message-safety rules can be unit-tested without a UI runtime.
The thin ``execute_*`` wrappers accept injected ``report``/``stop`` callables and
only log; ``ui/auth.py`` supplies the Streamlit-specific reporter.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from enum import Enum
from typing import TypeVar

from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError

from iso_assistant.domain_config import (
    DomainValidationError,
    UnauthorizedActionError,
)
from ui.navigation import NavigationTargetError

logger = logging.getLogger(__name__)

T = TypeVar("T")


class ErrorSeverity(str, Enum):
    """Recovery boundary for an exception raised during rendering."""

    COMPONENT = "component"
    PAGE = "page"
    CRITICAL = "critical"


# Failures that must never be presented as a recoverable component error: they
# indicate a data-integrity or persistence problem that the caller must roll back
# and that must not be silently swallowed.
_CRITICAL_TYPES: tuple[type[BaseException], ...] = (
    IntegrityError,
    OperationalError,
    SQLAlchemyError,
)

# Failures that are safe to present as a controlled page-level message.
_PAGE_TYPES: tuple[type[BaseException], ...] = (
    DomainValidationError,
    UnauthorizedActionError,
    NavigationTargetError,
)

_FALLBACK_MESSAGE = "This information is not available right now."
_ACCESS_MESSAGE = "You do not have access to the requested project or action."
_SESSION_MESSAGE = "Your session is no longer valid. Please sign in again."


def classify_exception(exc: BaseException) -> ErrorSeverity:
    """Classify ``exc`` into a recovery boundary.

    * CRITICAL — persistence/integrity failure; never swallowed.
    * PAGE — validation, authorization or navigation failure; safe to report.
    * COMPONENT — any other unexpected failure in a single component.
    """

    if isinstance(exc, _CRITICAL_TYPES):
        return ErrorSeverity.CRITICAL
    if isinstance(exc, _PAGE_TYPES):
        return ErrorSeverity.PAGE
    return ErrorSeverity.COMPONENT


def safe_user_message(exc: BaseException, fallback: str = _FALLBACK_MESSAGE) -> str:
    """Return a user-facing message that never leaks internal details.

    Only authored validation messages are surfaced verbatim. Authorization,
    navigation and unexpected failures are mapped to fixed, non-sensitive text.
    """

    if isinstance(exc, DomainValidationError):
        return str(exc)
    if isinstance(exc, UnauthorizedActionError):
        return _ACCESS_MESSAGE
    if isinstance(exc, NavigationTargetError):
        return _FALLBACK_MESSAGE
    if isinstance(exc, (IntegrityError, OperationalError, SQLAlchemyError)):
        return fallback
    return fallback


def diagnostic_summary(exc: BaseException) -> str:
    """Internal diagnostic string (never shown to end users)."""

    return f"{type(exc).__name__}: {exc}"


def execute_component(
    name: str,
    func: Callable[[], T],
    *,
    report: Callable[[str, ErrorSeverity, str], None] | None = None,
    fallback: T | None = None,
) -> T | None:
    """Run a non-critical component, containing recoverable failures.

    CRITICAL failures are logged and re-raised so they are not swallowed.
    """

    try:
        return func()
    except Exception as exc:  # noqa: BLE001 - boundary is the point
        severity = classify_exception(exc)
        logger.exception("UI component %s failed", name)
        if report is not None:
            report(name, severity, safe_user_message(exc))
        if severity is ErrorSeverity.CRITICAL:
            raise
        return fallback


def execute_page(
    name: str,
    func: Callable[[], T],
    *,
    report: Callable[[str, ErrorSeverity, str], None] | None = None,
    stop: Callable[[], None] | None = None,
) -> T | None:
    """Run a page renderer, containing recoverable page failures.

    COMPONENT and PAGE failures are reported and the page is stopped (when a
    ``stop`` callable is supplied). CRITICAL failures are logged and re-raised.
    """

    try:
        return func()
    except Exception as exc:  # noqa: BLE001 - boundary is the point
        severity = classify_exception(exc)
        if severity is ErrorSeverity.COMPONENT:
            severity = ErrorSeverity.PAGE
        logger.exception("UI page %s failed", name)
        if report is not None:
            report(name, severity, safe_user_message(exc))
        if severity is ErrorSeverity.CRITICAL:
            raise
        if stop is not None:
            stop()
        return None
```

### 2. `context.py`

- Repository path: `ui/context.py`
- Appendix file: `task_7_8_2_appendices/A2_ui_context.py`
- SHA-256 (repository): `AED6EBA9FAB20A93298B8F9562CB11D4481E23AE9E2B7A5476A79C22D86163A4`
- SHA-256 (appendix): `AED6EBA9FAB20A93298B8F9562CB11D4481E23AE9E2B7A5476A79C22D86163A4`
- Comparison: MATCH

```python
"""Session-state ownership and context transitions (TASK 7.8.2 Work Package E).

Pure helpers over a mutable mapping (normally ``st.session_state``) so the
lifecycle rules are unit-testable without Streamlit. No business data is stored
here and no authorization decision is made here; callers revalidate access via
the service layer before transitioning.
"""

from __future__ import annotations

from collections.abc import MutableMapping
from typing import TypeVar

from ui.navigation import PROJECT_SCOPED_STATE_KEYS

K = TypeVar("K")
V = TypeVar("V")

State = MutableMapping[str, object]

# Prefixes owned by a project. Any key with one of these prefixes is derived from
# the active project and must be dropped when the project changes. Global UI keys
# (``nav_selection``, ``__project_selector``) are intentionally excluded.
PROJECT_SCOPED_KEY_PREFIXES: tuple[str, ...] = (
    "ws_",
    "ar_",
    "fr_",
    "risk_",
    "asset_",
    "automation_",
    "hist_",
    "dep_",
    "del_",
    "recon_",
    "ext_",
    "view_run",
)

# Document-scoped keys are a subset of project-scoped state: they must also be
# dropped when the active document changes, without touching global preferences.
DOCUMENT_SCOPED_STATE_KEYS: tuple[str, ...] = (
    "workspace_document_id",
    "evidence_selected_id",
)

DOCUMENT_SCOPED_KEY_PREFIXES: tuple[str, ...] = (
    "ws_evidence_",
    "ws_passage_",
    "ws_open_",
    "ws_assessment_",
    "ws_classification_",
    "ws_source_",
    "ws_set_",
    "ext_",
)


def is_project_scoped(key: str) -> bool:
    """Return True when ``key`` belongs to the active project."""

    if key in PROJECT_SCOPED_STATE_KEYS:
        return True
    return key.startswith(PROJECT_SCOPED_KEY_PREFIXES)


def is_document_scoped(key: str) -> bool:
    """Return True when ``key`` belongs to the active document."""

    if key in DOCUMENT_SCOPED_STATE_KEYS:
        return True
    return key.startswith(DOCUMENT_SCOPED_KEY_PREFIXES)


def clear_project_context(state: State) -> list[str]:
    """Drop every project-scoped key and return the keys removed."""

    removed = [key for key in list(state) if is_project_scoped(key)]
    for key in removed:
        state.pop(key, None)
    return removed


def clear_document_context(state: State) -> list[str]:
    """Drop every document-scoped key and return the keys removed."""

    removed = [key for key in list(state) if is_document_scoped(key)]
    for key in removed:
        state.pop(key, None)
    return removed


def transition_project(state: State, previous_id: str | None, new_id: str | None) -> bool:
    """Invalidate project context when the active project changes.

    Returns True when the context was cleared. The caller is responsible for
    authorizing ``new_id`` before calling this function.
    """

    if previous_id == new_id:
        return False
    clear_project_context(state)
    return True


def widget_key(*parts: object) -> str:
    """Build a deterministic, collision-resistant widget key.

    Empty parts are ignored. Display names must not be used as the only identity
    for persistent entities; callers pass stable database identifiers.
    """

    rendered = [str(part) for part in parts if part is not None and str(part) != ""]
    if not rendered:
        raise ValueError("widget_key requires at least one non-empty part")
    return "|".join(rendered)
```

### 3. `auth.py`

- Repository path: `ui/auth.py`
- Appendix file: `task_7_8_2_appendices/A3_ui_auth.py`
- SHA-256 (repository): `3707C7A6E4FAEAD74EF4517B1B460B5C91C01D866B680B171420F0BA92EB3D47`
- SHA-256 (appendix): `3707C7A6E4FAEAD74EF4517B1B460B5C91C01D866B680B171420F0BA92EB3D47`
- Comparison: MATCH

```python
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

import logging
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
from iso_assistant.domain_config import (
    DomainValidationError,
    UnauthorizedActionError,
    UserContext,
)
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
from ui.context import clear_document_context, transition_project
from ui.navigation import (
    NAV_PAGE_TARGETS,
    NavigationTargetError,
    resolve_renderer,
)
from ui.runtime import ErrorSeverity, execute_page

SESSION_TOKEN_KEY = "auth_session_token"
SELECTED_PROJECT_ID_KEY = "selected_project_id"

logger = logging.getLogger(__name__)

GENERIC_AUTH_ERROR = (
    "Authentication failed. Please check your credentials and try again."
)
GENERIC_SESSION_EXPIRED = "Your session is no longer valid. Please sign in again."
GENERIC_ACCESS_ERROR = "You do not have access to the requested project or action."
GENERIC_UNAVAILABLE = "This information is not available right now."
GENERIC_BOOTSTRAP_ERROR = (
    "Initial setup could not be completed. Please review the input and try again."
)
GENERIC_CREATE_PROJECT_ERROR = "The project could not be created. Please try again."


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


def _report_render_error(name: str, severity: ErrorSeverity, message: str) -> None:
    """User-facing sink for the page/component error boundary (A1/A2)."""

    logger.error("UI render failure in %s (severity=%s)", name, severity.value)
    st.error(message)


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


def _clear_document_context() -> None:
    """Drop document-scoped UI context that belongs to the previous document.

    Delegates to :mod:`ui.context`, which owns the key inventory. Authentication
    and unrelated preferences are preserved.
    """

    clear_document_context(st.session_state)


def get_valid_selected_project(trusted: TrustedSession) -> AccessibleProject | None:
    projects = list_accessible_projects(trusted.context)
    if not projects:
        st.session_state[SELECTED_PROJECT_ID_KEY] = None
        _clear_document_context()
        return None
    previous = st.session_state.get(SELECTED_PROJECT_ID_KEY)
    selected = previous
    allowed_ids = {p.id for p in projects}
    if selected not in allowed_ids:
        selected = projects[0].id
    # Project changed (or was invalid): drop the previous project's document
    # context so a stale document is never reused with the new project.
    transition_project(st.session_state, previous, selected)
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
    previous = st.session_state.get(SELECTED_PROJECT_ID_KEY)
    new_id = options[selected_label]
    st.session_state[SELECTED_PROJECT_ID_KEY] = new_id
    transition_project(st.session_state, previous, new_id)
    return get_valid_selected_project(trusted)


def render_create_project_form(trusted: TrustedSession) -> None:
    """Inline create-project form (TASK 7.7.2).

    Uses the existing :class:`ProjectService`; the UI owns the transaction
    (commit/rollback) and never writes to the ORM directly.
    """

    from iso_assistant.services.project_service import ProjectService

    st.subheader("Create project")
    with st.form("create_project_form"):
        name = st.text_input("Project name")
        organization_name = st.text_input("Organization name")
        scope_description = st.text_area("Scope description")
        submitted = st.form_submit_button("Create project", type="primary")
    if not submitted:
        return
    db = _open_db()
    try:
        view = ProjectService.create_project(
            db,
            trusted.context,
            name=name,
            organization_name=organization_name,
            scope_description=scope_description,
        )
        db.commit()
    except DomainValidationError as exc:
        db.rollback()
        st.error(str(exc))
        return
    except Exception:  # noqa: BLE001 - never leak internals
        db.rollback()
        st.error(GENERIC_CREATE_PROJECT_ERROR)
        return
    finally:
        db.close()
    st.session_state[SELECTED_PROJECT_ID_KEY] = view.id
    _clear_document_context()
    st.session_state.pop("show_create_project", None)
    st.success(f"Project '{view.name}' created.")
    st.rerun()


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
                    "Compliance Workspace",
                    "Evidence",
                    "Document Workspace",
                    "Control Monitoring",
                    "Asset Inventory",
                    "Automation Center",
                    "ISO Controls",
                    "Gap Analysis",
                    "Risk Register",
                    "Reports",
                ]
            )
        pages.append("Settings")
        if trusted.context.role == UserRole.ADMINISTRATOR:
            pages.insert(len(pages) - 1, "Backup & Restore")
            pages.insert(len(pages) - 1, "Data Integrity")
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
        if trusted.context.has_permission(Permission.ADMIN_CONFIG):
            if st.button("Create project"):
                st.session_state["show_create_project"] = True
                st.rerun()

    if st.session_state.get("show_create_project") and trusted.context.has_permission(
        Permission.ADMIN_CONFIG
    ):
        render_create_project_form(trusted)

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
    elif selection == "Compliance Workspace":
        from ui.compliance_workspace import render_compliance_workspace

        render_compliance_workspace(trusted, project)
    elif selection == "Evidence":
        from ui.evidence import render_evidence_page

        render_evidence_page(trusted, project)
    elif selection == "Document Workspace":
        from ui.document_workspace import render_document_workspace

        render_document_workspace(trusted, project)
    elif selection == "Control Monitoring":
        from ui.control_monitoring import render_control_monitoring

        render_control_monitoring(trusted, project)
    elif selection == "Asset Inventory":
        from ui.asset_inventory import render_asset_inventory

        render_asset_inventory(trusted, project)
    elif selection == "Automation Center":
        from ui.automation_center import render_automation_center

        render_automation_center(trusted, project)
    elif selection == "Backup & Restore":
        from ui.backup_restore import render_backup_restore

        render_backup_restore(trusted, project)
    elif selection == "Data Integrity":
        from ui.data_integrity import render_data_integrity

        render_data_integrity(trusted, project)
    elif selection in NAV_PAGE_TARGETS:
        try:
            renderer = resolve_renderer(selection)
        except NavigationTargetError:
            logger.warning("Navigation target unavailable: %s", selection)
            st.error(GENERIC_UNAVAILABLE)
        else:
            execute_page(
                selection,
                lambda: renderer(trusted, project),
                report=_report_render_error,
                stop=st.stop,
            )
    elif selection == "Settings":
        render_settings(trusted, project)
    else:
        render_dashboard(trusted, project)
```

## Part B - Test files

### 4. `test_runtime.py`

- Repository path: `tests/unit/ui/test_runtime.py`
- Appendix file: `task_7_8_2_appendices/A4_test_runtime.py`
- SHA-256 (repository): `0183D65437B587996D947B1DFDC5E105DE734B4488143C91CD633AA2C5BC922E`
- SHA-256 (appendix): `0183D65437B587996D947B1DFDC5E105DE734B4488143C91CD633AA2C5BC922E`
- Comparison: MATCH

```python
"""Tests for UI runtime error boundaries (TASK 7.8.2 Work Package A)."""

from __future__ import annotations

import pytest
from sqlalchemy.exc import IntegrityError, OperationalError

from iso_assistant.domain_config import DomainValidationError, UnauthorizedActionError
from ui.navigation import NavigationTargetError
from ui.runtime import (
    ErrorSeverity,
    classify_exception,
    diagnostic_summary,
    execute_component,
    execute_page,
    safe_user_message,
)


def _integrity() -> IntegrityError:
    return IntegrityError("INSERT", None, Exception("duplicate"))


def test_classify_validation_is_page() -> None:
    assert classify_exception(DomainValidationError("bad")) is ErrorSeverity.PAGE


def test_classify_authorization_is_page() -> None:
    assert classify_exception(UnauthorizedActionError("no")) is ErrorSeverity.PAGE


def test_classify_navigation_is_page() -> None:
    assert classify_exception(NavigationTargetError("missing")) is ErrorSeverity.PAGE


def test_classify_integrity_is_critical() -> None:
    assert classify_exception(_integrity()) is ErrorSeverity.CRITICAL


def test_classify_operational_is_critical() -> None:
    assert classify_exception(OperationalError("stmt", None, Exception("db"))) is (
        ErrorSeverity.CRITICAL
    )


def test_classify_unexpected_is_component() -> None:
    assert classify_exception(ValueError("boom")) is ErrorSeverity.COMPONENT


def test_safe_message_validation_is_preserved() -> None:
    assert safe_user_message(DomainValidationError("Name is required.")) == (
        "Name is required."
    )


def test_safe_message_authorization_does_not_leak() -> None:
    message = safe_user_message(UnauthorizedActionError("secret project X"))
    assert "secret" not in message.lower()
    assert message == "You do not have access to the requested project or action."


def test_safe_message_integrity_uses_fallback() -> None:
    assert safe_user_message(_integrity(), "fallback") == "fallback"


def test_diagnostic_summary_is_internal() -> None:
    assert diagnostic_summary(ValueError("boom")) == "ValueError: boom"


def test_execute_component_success() -> None:
    assert execute_component("c", lambda: 7) == 7


def test_execute_component_recovers_and_reports() -> None:
    seen: list[tuple[str, ErrorSeverity, str]] = []

    def boom() -> int:
        raise ValueError("boom")

    result = execute_component(
        "c", boom, report=lambda *a: seen.append(a), fallback=0
    )
    assert result == 0
    assert seen[0][0] == "c"
    assert seen[0][1] is ErrorSeverity.COMPONENT


def test_execute_component_reraises_critical() -> None:
    seen: list[tuple[str, ErrorSeverity, str]] = []

    def boom() -> int:
        raise _integrity()

    with pytest.raises(IntegrityError):
        execute_component("c", boom, report=lambda *a: seen.append(a))
    assert seen[0][1] is ErrorSeverity.CRITICAL


def test_execute_page_reports_and_stops() -> None:
    seen: list[tuple[str, ErrorSeverity, str]] = []
    stopped: list[bool] = []

    def boom() -> int:
        raise ValueError("boom")

    execute_page(
        "p",
        boom,
        report=lambda *a: seen.append(a),
        stop=lambda: stopped.append(True),
    )
    assert seen[0][1] is ErrorSeverity.PAGE
    assert stopped == [True]


def test_execute_page_reraises_critical_without_stop() -> None:
    stopped: list[bool] = []

    def boom() -> int:
        raise _integrity()

    with pytest.raises(IntegrityError):
        execute_page("p", boom, stop=lambda: stopped.append(True))
    assert stopped == []
```

### 5. `test_context.py`

- Repository path: `tests/unit/ui/test_context.py`
- Appendix file: `task_7_8_2_appendices/A5_test_context.py`
- SHA-256 (repository): `668D8F11D4C4E463033D93A3849A6AA3A0B3852030C36E1744BCDBACB8B67EB8`
- SHA-256 (appendix): `668D8F11D4C4E463033D93A3849A6AA3A0B3852030C36E1744BCDBACB8B67EB8`
- Comparison: MATCH

```python
"""Tests for session-state ownership and context transitions (TASK 7.8.2)."""

from __future__ import annotations

import pytest

from ui.context import (
    clear_document_context,
    clear_project_context,
    is_document_scoped,
    is_project_scoped,
    transition_project,
    widget_key,
)


def test_project_scoped_detection() -> None:
    assert is_project_scoped("ws_open_run")
    assert is_project_scoped("ar_open")
    assert is_project_scoped("risk_selected_id")
    assert not is_project_scoped("nav_selection")
    assert not is_project_scoped("__project_selector")
    assert not is_project_scoped("auth_session_token")


def test_document_scoped_detection() -> None:
    assert is_document_scoped("workspace_document_id")
    assert is_document_scoped("ws_evidence_passage")
    assert not is_document_scoped("risk_selected_id")
    assert not is_document_scoped("nav_selection")


def test_clear_project_context_preserves_global_preferences() -> None:
    state = {
        "nav_selection": "Reports",
        "auth_session_token": "opaque",
        "ws_open_run": "run-1",
        "ar_open": "report-1",
        "risk_selected_id": "risk-1",
    }
    removed = clear_project_context(state)
    assert set(removed) == {"ws_open_run", "ar_open", "risk_selected_id"}
    assert state == {"nav_selection": "Reports", "auth_session_token": "opaque"}


def test_clear_document_context_keeps_project_selection() -> None:
    state = {
        "workspace_document_id": "doc-a",
        "evidence_selected_id": "ev-1",
        "ws_evidence_passage": "p-1",
        "risk_selected_id": "risk-1",
        "nav_selection": "Gap Analysis",
    }
    removed = clear_document_context(state)
    assert set(removed) == {
        "workspace_document_id",
        "evidence_selected_id",
        "ws_evidence_passage",
    }
    assert state == {"risk_selected_id": "risk-1", "nav_selection": "Gap Analysis"}


def test_transition_project_clears_previous_context() -> None:
    state = {
        "selected_project_id": "A",
        "workspace_document_id": "doc-a",
        "ws_open_run": "run-a",
        "nav_selection": "Reports",
    }
    changed = transition_project(state, "A", "B")
    assert changed is True
    assert "workspace_document_id" not in state
    assert "ws_open_run" not in state
    assert state["nav_selection"] == "Reports"


def test_transition_project_same_id_is_noop() -> None:
    state = {"workspace_document_id": "doc-a", "nav_selection": "Reports"}
    assert transition_project(state, "A", "A") is False
    assert state["workspace_document_id"] == "doc-a"


def test_repeated_switching_does_not_accumulate_state() -> None:
    state: dict[str, object] = {"nav_selection": "Reports"}
    for project in ("A", "B", "C", "B"):
        state["selected_project_id"] = project
        state["ws_open_run"] = f"run-{project}"
        transition_project(state, None, project)
    assert "ws_open_run" not in state
    assert state == {"selected_project_id": "B", "nav_selection": "Reports"}


def test_widget_key_is_deterministic_and_distinct() -> None:
    assert widget_key("project", "A", "doc", "1") == "project|A|doc|1"
    assert widget_key("project", "A", "doc", "1") == widget_key(
        "project", "A", "doc", "1"
    )
    assert widget_key("project", "A") != widget_key("project", "B")
    assert widget_key("doc", "1") != widget_key("doc", "2")


def test_widget_key_ignores_empty_parts() -> None:
    assert widget_key("project", None, "", "A") == "project|A"


def test_widget_key_requires_a_part() -> None:
    with pytest.raises(ValueError):
        widget_key(None, "")
```

## Part C - Raw verification artifacts

### 6. `C1_full_regression.txt`

- Repository path: `docs/reports/milestone_7_8/task_7_8_2_appendices/C1_full_regression.txt`
- Appendix file: `task_7_8_2_appendices/C1_full_regression.txt`
- Bytes (repository): 11386
- Bytes (appendix): 11386
- Copied completely: YES

```text
........................................................................ [  3%]
........................................................................ [  7%]
........................................................................ [ 10%]
........................................................................ [ 14%]
........................................................................ [ 17%]
........................................................................ [ 21%]
........................................................................ [ 25%]
........................................................................ [ 28%]
........................................................................ [ 32%]
........................................................................ [ 35%]
.....................................................................FFF [ 39%]
FFF..................................................................... [ 43%]
........................................................................ [ 46%]
.....................................s..............sss......s.......... [ 50%]
.................................F...................................... [ 53%]
.........................................s................sss........... [ 57%]
.....................F.................................................. [ 60%]
...................................................................ss... [ 64%]
........................................................................ [ 68%]
........................................................................ [ 71%]
........................................................................ [ 75%]
........................................................................ [ 78%]
.........................................EEEEEEEEs...................... [ 82%]
.............................ssss....................................... [ 86%]
........................................................................ [ 89%]
........................................................................ [ 93%]
..................................................s..................... [ 96%]
......s.........................................................         [100%]
============================== warnings summary ===============================
tests/integration/automation/test_iso_workflow.py::test_full_iso_workflow_invalid_chunk_overlap
  C:\projects\backup\1511\AI-ISO27001\tests\integration\automation\test_iso_workflow.py:224: PydanticDeprecatedSince20: The `copy` method is deprecated; use `model_copy` instead. See the docstring of `BaseModel.copy` for details about how to handle `include` and `exclude`. Deprecated in Pydantic V2.0 to be removed in V3.0. See Pydantic V2 Migration Guide at https://errors.pydantic.dev/2.14/migration/
    definition = definition.copy(update={"nodes": tuple(nodes)})

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
=========================== short test summary info ===========================
FAILED tests/unit/runtime/test_default_analyzer.py::test_mock_provider_fails_closed
FAILED tests/unit/runtime/test_default_analyzer.py::test_unsupported_provider_fails_closed
FAILED tests/unit/runtime/test_default_analyzer.py::test_ollama_provider_builds_analyzer
FAILED tests/unit/runtime/test_default_analyzer.py::test_ollama_requires_base_url
FAILED tests/unit/runtime/test_default_analyzer.py::test_ollama_requires_model
FAILED tests/unit/runtime/test_default_analyzer.py::test_invalid_provider_value_fails_closed
FAILED tests/unit/test_config_safety.py::test_invalid_ollama_url_is_rejected_without_leaking_secret
FAILED tests/unit/test_diagnostics_service.py::test_ai_configuration_check_does_not_use_network
ERROR tests/unit/llm/test_ollama_adapter.py
ERROR tests/unit/test_ai_provider_selection.py
ERROR tests/unit/test_config.py
ERROR tests/unit/test_e2e08_cleanup_helpers.py
ERROR tests/unit/test_e2e08_runtime_context.py
ERROR tests/unit/test_e2e08_smoke.py
ERROR tests/unit/test_e2e_harness_integrity.py
ERROR tests/unit/test_ollama_provider.py
ERROR tests/unit/test_task_05_4_ai_integrity.py
ERROR tests/unit/test_workflow_correlation.py
ERROR tests/integration/test_assessment_reports_ui.py
ERROR tests/integration/test_backup_restore_ui.py
ERROR tests/integration/test_data_integrity_ui.py
ERROR tests/integration/test_findings_review_ui.py
ERROR tests/integration/test_risk_register_ui.py
ERROR tests/integration/test_task_05_6a_streamlit_shell.py
ERROR tests/integration/test_task_05_6b_e2e_08c2_valid_pdf.py - FileNotFoundE...
ERROR tests/integration/test_task_05_6b_evidence_ui.py
ERROR tests/integration/test_ui_rbac.py
ERROR tests/integration/browser/test_backup_restore_browser_journeys.py::test_admin_backup_restore_journey
ERROR tests/integration/browser/test_backup_restore_browser_journeys.py::test_auditor_cannot_access_admin_controls
ERROR tests/integration/browser/test_streamlit_browser_smoke.py::test_browser_smoke_all_modules
ERROR tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_admin_full_browser_journey
ERROR tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_persisted_document_browser_journey
ERROR tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_document_workspace_browser_journey
ERROR tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_document_workspace_read_only_browser_scenario
ERROR tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_rbac_and_negative_browser_scenarios
8 failed, 1974 passed, 21 skipped, 1 warning, 27 errors in 589.79s (0:09:49)
```

### 7. `B1_git_status_final.txt`

- Repository path: `docs/reports/milestone_7_8/task_7_8_2_appendices/B1_git_status_final.txt`
- Appendix file: `task_7_8_2_appendices/B1_git_status_final.txt`
- Bytes (repository): 69791
- Bytes (appendix): 69791
- Copied completely: YES

```text
 M .env.example
 M README.md
 D docs/AI_PIPELINE.md
 D docs/ARCHITECTURE.md
 D docs/AUTOMATION_ENGINE_SPECIFICATION.md
 D docs/DATABASE.md
 D docs/PHASE1_SPECIFICATION.md
 D docs/PHASE2_SPECIFICATION.md
 D docs/PHASE3_SPECIFICATION.md
 D docs/SECURITY.md
 D docs/TESTING.md
 M pyproject.toml
 M src/iso_assistant/cli.py
 M src/iso_assistant/config.py
 M src/iso_assistant/constants.py
 M src/iso_assistant/db/__init__.py
 M src/iso_assistant/db/connection.py
 M src/iso_assistant/db/models.py
 M src/iso_assistant/db/repository.py
 M src/iso_assistant/domain_config.py
 M src/iso_assistant/extractors/base.py
 M src/iso_assistant/extractors/docx_extractor.py
 M src/iso_assistant/extractors/pdf_extractor.py
 M src/iso_assistant/extractors/xlsx_extractor.py
 M src/iso_assistant/security/authentication.py
 M src/iso_assistant/services/__init__.py
 M src/iso_assistant/services/document_service.py
 M src/iso_assistant/services/gap_analysis.py
 M src/iso_assistant/soa/models.py
 M src/iso_assistant/soa/service.py
 M src/iso_assistant/utils/logger.py
 M tests/conftest.py
 M tests/unit/test_document_pipeline.py
 M tests/unit/test_migration_and_safety.py
 M tests/unit/test_risk_service.py
 M tests/unit/test_security.py
 M ui/app.py
 M ui/auth.py
 M ui/evidence.py
 M "ui/pages/4_\360\237\223\213_Statement_of_Applicability.py"
?? .kilo/kilo.jsonc
?? TASK_6.1.7.3_EXECUTION_STATE_OBSERVER_DESIGN.md
?? TASK_6.6.1_SOURCE_DELIVERY.md
?? TASK_6.6.3_SOURCE_PRODUCTION.md
?? _evidence_05_6a_final/A1_bootstrap_initial.png
?? _evidence_05_6a_final/A1_direct_Document_Upload_unauth.png
?? _evidence_05_6a_final/A1_initial.png
?? _evidence_05_6a_final/A1b_direct_protected.png
?? _evidence_05_6a_final/A2_after_bootstrap.png
?? _evidence_05_6a_final/A3_restart.png
?? _evidence_05_6a_final/A3_restart_no_bootstrap.png
?? _evidence_05_6a_final/A_bootstrap_restart_streamlit.log
?? _evidence_05_6a_final/A_bootstrap_streamlit.log
?? _evidence_05_6a_final/A_full.streamlit.log
?? _evidence_05_6a_final/A_restart.streamlit.log
?? _evidence_05_6a_final/B1.png
?? _evidence_05_6a_final/B2.png
?? _evidence_05_6a_final/B3.png
?? _evidence_05_6a_final/B4.png
?? _evidence_05_6a_final/B5_streamlit.log
?? _evidence_05_6a_final/B5_success.png
?? _evidence_05_6a_final/B5_success_login.png
?? _evidence_05_6a_final/BC_full.streamlit.log
?? _evidence_05_6a_final/BC_streamlit.log
?? _evidence_05_6a_final/B_inactive.png
?? _evidence_05_6a_final/B_invalid_password.png
?? _evidence_05_6a_final/B_locked.png
?? _evidence_05_6a_final/B_nonexistent.png
?? _evidence_05_6a_final/C3_final.png
?? _evidence_05_6a_final/C3_tail.txt
?? _evidence_05_6a_final/C3_wrong_current_fix.png
?? _evidence_05_6a_final/C4_check.json
?? _evidence_05_6a_final/C4_check.png
?? _evidence_05_6a_final/C4_debug_after_mismatch.png
?? _evidence_05_6a_final/C4_mismatch_fix.png
?? _evidence_05_6a_final/C4_tail.txt
?? _evidence_05_6a_final/C4chk.log
?? _evidence_05_6a_final/C5_final.png
?? _evidence_05_6a_final/C5_tail.txt
?? _evidence_05_6a_final/C6_tail.txt
?? _evidence_05_6a_final/C_after_login_must_change.png
?? _evidence_05_6a_final/C_debug_streamlit.log
?? _evidence_05_6a_final/C_direct_Document_Upload.png
?? _evidence_05_6a_final/C_direct_Gap_Analysis.png
?? _evidence_05_6a_final/C_direct_Settings.png
?? _evidence_05_6a_final/C_finish2_streamlit.log
?? _evidence_05_6a_final/C_fix_streamlit.log
?? _evidence_05_6a_final/C_remain.streamlit.log
?? _evidence_05_6a_final/D0_baseline.png
?? _evidence_05_6a_final/D0_baseline_fix.png
?? _evidence_05_6a_final/D1_logout.png
?? _evidence_05_6a_final/D1_logout_direct.png
?? _evidence_05_6a_final/D1_logout_direct_fix.png
?? _evidence_05_6a_final/D1_logout_fix.png
?? _evidence_05_6a_final/D1_logout_refresh.png
?? _evidence_05_6a_final/D1_logout_refresh_fix.png
?? _evidence_05_6a_final/D2_revoked.png
?? _evidence_05_6a_final/D2_revoked_fix.png
?? _evidence_05_6a_final/D3_expired.png
?? _evidence_05_6a_final/D_fix_streamlit.log
?? _evidence_05_6a_final/D_session2_streamlit.log
?? _evidence_05_6a_final/closure/C3_attempt.png
?? _evidence_05_6a_final/closure/C4b_attempt.png
?? _evidence_05_6a_final/closure/C5b_attempt.png
?? _evidence_05_6a_final/closure/C_3.log
?? _evidence_05_6a_final/closure/C_4b.log
?? _evidence_05_6a_final/closure/C_5b.log
?? _evidence_05_6a_final/closure/D.log
?? _evidence_05_6a_final/closure/D0.png
?? _evidence_05_6a_final/closure/D1_direct.png
?? _evidence_05_6a_final/closure/D1_logout.png
?? _evidence_05_6a_final/closure/D1_refresh.png
?? _evidence_05_6a_final/closure/D2.png
?? _evidence_05_6a_final/closure/closure_results.json
?? _evidence_05_6a_final/e2e_final_results.json
?? _evidence_05_6a_final/e2e_full_results.json
?? _evidence_05_6a_final/e2e_results.json
?? _evidence_05_6a_final/full_run/A.log
?? _evidence_05_6a_final/full_run/A1.png
?? _evidence_05_6a_final/full_run/A1_direct.png
?? _evidence_05_6a_final/full_run/A2_post.png
?? _evidence_05_6a_final/full_run/A2r.log
?? _evidence_05_6a_final/full_run/A3_restart.png
?? _evidence_05_6a_final/full_run/B1.png
?? _evidence_05_6a_final/full_run/B2.png
?? _evidence_05_6a_final/full_run/B3.png
?? _evidence_05_6a_final/full_run/B4.png
?? _evidence_05_6a_final/full_run/B5.png
?? _evidence_05_6a_final/full_run/BC.log
?? _evidence_05_6a_final/full_run/C1.png
?? _evidence_05_6a_final/full_run/C2a.png
?? _evidence_05_6a_final/full_run/C2b.png
?? _evidence_05_6a_final/full_run/C2c.png
?? _evidence_05_6a_final/full_run/C2d.png
?? _evidence_05_6a_final/full_run/C2e.png
?? _evidence_05_6a_final/full_run/C2f.png
?? _evidence_05_6a_final/full_run/C3.png
?? _evidence_05_6a_final/full_run/C4.png
?? _evidence_05_6a_final/full_run/C5.png
?? _evidence_05_6a_final/full_run/C6.png
?? _evidence_05_6a_final/full_run/C7_direct.png
?? _evidence_05_6a_final/full_run/C7_gate.png
?? _evidence_05_6a_final/full_run/results.json
?? _evidence_05_6a_final/full_run/results_efg.json
?? _evidence_05_6a_final/partial_A.json
?? _evidence_05_6a_final/run_abc.err.log
?? _evidence_05_6a_final/run_abc.out.log
?? _evidence_05_6a_final/run_d.err.log
?? _evidence_05_6a_final/run_d.out.log
?? _evidence_05_6a_final/run_efg.err.log
?? _evidence_05_6a_final/run_efg.out.log
?? _evidence_06_2_7/sample_report.docx
?? _evidence_06_2_7/sample_report.pdf
?? _evidence_06_2_7/sample_report.xlsx
?? _evidence_06_2_7/sha256.json
?? data.zip
?? data/exports/002fde9b-31d5-41c6-9ee2-ced5b4d1a652.pdf
?? data/exports/026dc439-a1ee-4d2b-ad3b-6e58f9a87ae3.pdf
?? data/exports/03d885fe-fee4-4708-9dd5-b62ec10ce22e.pdf
?? data/exports/03ec24bd-eba5-47ed-b062-c7fdc18ec3c6.pdf
?? data/exports/093c87d1-0a4f-4412-bf50-ca390fb87f3b.pdf
?? data/exports/0b0c33e5-559d-4020-b54c-8b2b0bcb591f.pdf
?? data/exports/0b20c9be-9927-4610-a28c-f9796bcaa07d.pdf
?? data/exports/0c860336-ab19-43fb-8c3d-afa739847d1a.pdf
?? data/exports/0c9fb33a-69f6-440d-9bb0-497c759ebd59.pdf
?? data/exports/0f70d1a5-93ea-40a4-ad76-c198347a1116.pdf
?? data/exports/10e4aed3-c3a6-4e61-b052-63db6ccc57ba.pdf
?? data/exports/119a9707-0131-4dea-9e34-5912b29f8584.pdf
?? data/exports/12c4fcc7-4522-4a6b-b466-865718fb740d.pdf
?? data/exports/134788d0-43b8-4f06-8f9b-f9bcab00a9f5.pdf
?? data/exports/13da3867-efd5-4f7c-a6e9-a5296f523133.pdf
?? data/exports/183569ee-0f35-483a-b4af-e2653609678d.pdf
?? data/exports/195c19b0-ed24-49ef-b77c-e26188ae9f51.pdf
?? data/exports/21dd8de8-0863-447b-8ff5-821feec4ad84.pdf
?? data/exports/26300489-ef35-4cae-8b4a-c8130e8f12b3.pdf
?? data/exports/2704dc3a-9863-4bda-8d53-bf68e83d7090.pdf
?? data/exports/2f05171b-2219-422a-9cb1-06d7bda919af.pdf
?? data/exports/32fd91d3-db0f-4db1-b3f4-677391a16ca9.pdf
?? data/exports/340c2c8d-6465-4665-ad98-29c1bb4df141.pdf
?? data/exports/374cb74e-0d5c-48e0-a5d1-46e4a5420609.pdf
?? data/exports/37e81dd2-b4b9-4c2f-bdfc-7dff08a9eb53.pdf
?? data/exports/3c476ddc-1ecb-42ba-aabc-ad01477ac723.pdf
?? data/exports/41878581-e67b-4789-b24b-5a2fc504e3e1.pdf
?? data/exports/4192fce9-73fe-4cb2-9150-d8b3539c172b.pdf
?? data/exports/43e72d0e-2ea8-4689-bc51-ddf046021727.pdf
?? data/exports/445a3f2e-91d7-4b18-838b-629b7652aef4.pdf
?? data/exports/47a30a7c-b86a-4c79-bdab-4ef8aa36c565.pdf
?? data/exports/4ae25c84-b0b9-4f6b-80ef-32982b3e307e.pdf
?? data/exports/4f428cb6-8933-44f2-9f2d-0a7de231ad2b.pdf
?? data/exports/521ab758-4c02-41aa-8ebb-a035d0c95d9f.pdf
?? data/exports/566681eb-2c77-4319-b7c0-a9b256a96ad9.pdf
?? data/exports/575ec5cc-7993-4798-a0f3-cb07c4b063a0.pdf
?? data/exports/593c9b1a-1728-473e-8e89-08c8a878122b.pdf
?? data/exports/5a47d44b-9523-4b7f-9de6-3322b062268f.pdf
?? data/exports/5b6b7aca-32b6-4fb6-ae49-6a5e9cd907d4.pdf
?? data/exports/5e106503-a365-4306-b2b3-de4add96597e.pdf
?? data/exports/63b47aa2-9dea-403f-88ca-b7c85624caa1.pdf
?? data/exports/67f58043-be7d-4c72-b69d-4230ad624c7d.pdf
?? data/exports/69ce10c4-ce34-4378-8e64-821320b254cd.pdf
?? data/exports/6adbe997-6ee6-4e1f-b7b2-caf6d431a763.pdf
?? data/exports/6adca8ba-5dc8-4191-b88d-a42e1686fe46.pdf
?? data/exports/6bcec538-0f1b-41ad-9e66-7d232dfbcefc.pdf
?? data/exports/6d66046d-a7fd-4cf1-8e75-4a6d37ac15c3.pdf
?? data/exports/6def902a-fa27-4d9c-9817-82a9d51c6940.pdf
?? data/exports/6f891bd7-b1e3-4d96-9ffd-6ebe0856d2d5.pdf
?? data/exports/70758fa7-2965-469a-a6b6-2018f67ab795.pdf
?? data/exports/70e790c4-7190-4863-a09d-22d5e542f97d.pdf
?? data/exports/71bb5a97-ff47-44c9-b3d2-ec3aec14ff20.pdf
?? data/exports/75ebaf40-7459-41d8-beae-901d0b362aeb.pdf
?? data/exports/775cfbe3-641c-435d-9216-7ed891802498.pdf
?? data/exports/7850e61a-bf5a-43ff-bec9-56e858074be6.pdf
?? data/exports/7bd94d60-d103-48b6-9db7-fe6ddf0e9214.pdf
?? data/exports/7daa47b6-efda-4a38-8274-f74892187a27.pdf
?? data/exports/7e329f21-b86e-4ad6-948a-e545443daeb4.pdf
?? data/exports/8218e08b-3611-41c3-b084-7126a95de518.pdf
?? data/exports/8347929a-257f-4ecf-9588-5047a2209569.pdf
?? data/exports/8431f73b-b5f3-482f-8046-709683aabdb4.pdf
?? data/exports/8489990e-d10a-4300-97a4-7c09f90d4912.pdf
?? data/exports/85add5d0-50a2-45f2-9a77-3d41e59ff898.pdf
?? data/exports/87bf811e-34be-4ce6-bac0-a86693c574c8.pdf
?? data/exports/88a35518-bd15-435a-82e8-9487844c2e52.pdf
?? data/exports/8b7d95ac-7e44-4765-9b7b-f1abd0dcd5e6.pdf
?? data/exports/8d2ecff5-736c-4710-a308-cc7dd16c4209.pdf
?? data/exports/8e05396f-afe5-478c-9dc4-9c835e3bf9e2.pdf
?? data/exports/8f634c6f-3735-4d85-b9b0-dc2bccf46ac0.pdf
?? data/exports/908b5e0d-4443-43d9-8d35-c1d5b1f688d5.pdf
?? data/exports/95f30f10-de78-4c7b-bb12-b56e158ddaf3.pdf
?? data/exports/99000162-93c1-4abe-b20f-53371e2fabfd.pdf
?? data/exports/9982ed3a-9bcc-41ad-a00b-c5082d4b0f7f.pdf
?? data/exports/99f1a52f-fbd0-47e6-8333-c0088ca99eaa.pdf
?? data/exports/9a46ab8d-0878-418f-8c71-01306870ac84.pdf
?? data/exports/9a5ac948-b0f0-4ed8-b32b-90c0340267d3.pdf
?? data/exports/a05b82db-0e4f-4f3d-b285-146c6c8bcc79.pdf
?? data/exports/a2b69c65-000d-462d-9a94-bbfda5602c47.pdf
?? data/exports/a2e90c2b-7f2b-498c-be7a-eafb5597fe86.pdf
?? data/exports/a41ca988-08c2-4d24-a2cb-92e5291f7385.pdf
?? data/exports/a46bf3c9-5730-4265-8967-f672990b19e7.pdf
?? data/exports/a4fc55fb-8664-42a1-8f8d-53f4f29487ac.pdf
?? data/exports/a6c65f7e-f5af-41b4-9002-c363236c05af.pdf
?? data/exports/a9cff384-d840-4dbe-8d25-006f63d6a6ef.pdf
?? data/exports/acd21bc6-3a6e-4876-a7ae-792017a493da.pdf
?? data/exports/ad77aae8-db6c-4cea-94df-af6efe2ce6bc.pdf
?? data/exports/aeae8945-4f16-4c11-b513-23790ea957ca.pdf
?? data/exports/af3b98f3-9e3a-43bb-9520-978d71636692.pdf
?? data/exports/b1c7cb06-691f-4870-a958-a75150933e3b.pdf
?? data/exports/b2738423-8b1b-46b9-9569-9d7de228b5cf.pdf
?? data/exports/b5d41cda-56ba-46b8-970f-c33f3d846ea1.pdf
?? data/exports/b647a08d-21ac-4cc7-b5d0-980c82324b0d.pdf
?? data/exports/b67afe9b-5622-4b7e-a980-198b12c6030a.pdf
?? data/exports/b82b2e35-23a0-472d-8c08-f50f45df95a1.pdf
?? data/exports/b85f8628-ab6f-4294-8880-7bfb136271bd.pdf
?? data/exports/b8c4717d-cc11-4c6f-a07e-ad0ff6cbf398.pdf
?? data/exports/bab67a00-979a-483f-90b3-7f3d65d8f862.pdf
?? data/exports/bc7038f1-0ffe-4b11-ac75-4a61c42fce23.pdf
?? data/exports/beecd88f-d0a2-486d-997d-bd77e289e821.pdf
?? data/exports/c0d678a3-5623-410f-8e86-bccf576852f8.pdf
?? data/exports/c2b0e796-d027-4b06-b0b5-da1966ec3812.pdf
?? data/exports/c4eb651d-070e-4f3c-9da2-079616b7be03.pdf
?? data/exports/c545f43e-1226-4636-906c-3b074ea8e69d.pdf
?? data/exports/c574277d-9834-4dbd-9f7e-69daaa3e9f15.pdf
?? data/exports/c8e54ac5-f8a3-4cae-98e0-cfc1718d2494.pdf
?? data/exports/c957f3f2-854c-42f0-9eca-3fef5542e94a.pdf
?? data/exports/ca0fbedf-82c6-4b34-99ce-54e84eea1787.pdf
?? data/exports/cabc90ab-b85f-474e-a022-6d905895c868.pdf
?? data/exports/cc4943b6-a288-4ccc-8718-963b98121013.pdf
?? data/exports/cd7ca4cb-8223-4750-b094-10f9d20cd1c4.pdf
?? data/exports/cef6a5d5-4f39-48b6-b4f9-482efdf5a676.pdf
?? data/exports/d02056d9-e88c-4ced-8a02-4cbfdac928ce.pdf
?? data/exports/d0fcb660-cca8-4117-be55-697f058de1ea.pdf
?? data/exports/d7b724aa-a3bd-450d-b77d-3f51c298e662.pdf
?? data/exports/d837e4ed-5f94-4a03-843d-a78d916b24e8.pdf
?? data/exports/d95034d7-8214-4dc6-942a-be753ed3fd52.pdf
?? data/exports/db841000-4b3d-44b3-a989-add4086205a8.pdf
?? data/exports/dfdaf202-bbb2-41b1-b71d-7f29913b68a9.pdf
?? data/exports/e082eea1-78b6-449a-a3c5-94496deb72b4.pdf
?? data/exports/e2039995-e794-44e2-8940-b29748375b96.pdf
?? data/exports/e2f15b51-23c8-42cb-b44c-79151af0fba9.pdf
?? data/exports/e3e4ef49-53a3-4bd8-ad09-109dc2961ca5.pdf
?? data/exports/e55b0581-fc1d-47bc-ae88-8a8daa9735c6.pdf
?? data/exports/e5775a0c-a0de-45b4-ae4c-f086b6c59e57.pdf
?? data/exports/e5d036f3-55c6-433e-99d6-ebea0d7c23e5.pdf
?? data/exports/e5f5d7e8-f7ab-4200-a1fa-076107cf5bc1.pdf
?? data/exports/e943365e-91df-4c51-95fc-834dd706a83d.pdf
?? data/exports/eaef7710-1a3c-4d79-b270-2ad0db76cfcb.pdf
?? data/exports/eb8caccd-00ba-4f8f-a98f-ade087e113e4.pdf
?? data/exports/ebc3bd59-5f21-4be6-bbd3-cd2d7f56f82a.pdf
?? data/exports/ed96abce-2bfe-4242-aabc-c0d1e30386e8.pdf
?? data/exports/eda6b310-e9b3-46e7-9923-f692de1f48c2.pdf
?? data/exports/edb2f5ac-4926-45e5-975e-03f39d39c94f.pdf
?? data/exports/ede78d6e-c80e-4fa4-8575-6baf9ae15e2d.pdf
?? data/exports/f0ddb925-bd2f-4ebe-8f92-5b094165e7e5.pdf
?? data/exports/f105bb24-fb93-47e4-a794-337a3485071e.pdf
?? data/exports/f2316ca5-b8be-425a-83b2-8cdebf7f9296.pdf
?? data/exports/f7521f42-d16c-4a42-84f4-4916120f5e66.pdf
?? data/exports/f813998b-ca71-4528-8800-c0ef7dcfa225.pdf
?? data/exports/f940c9bd-2a49-40df-8308-7acba2308a36.pdf
?? data/exports/fa52183a-ccbd-4eb4-af48-b377527a545e.pdf
?? data/exports/fbeeb46d-e2e3-4426-bc8d-a0155aaf17c6.pdf
?? data/exports/ffb3c0dc-ff5d-4380-8df2-fd62b42537aa.pdf
?? docs/ACCEPTANCE_MATRIX.md
?? docs/CLI_BACKUP_RESTORE.md
?? docs/DATABASE_MIGRATIONS.md
?? docs/DEPLOYMENT.md
?? docs/DOCUMENTATION_INDEX.md
?? docs/IMPLEMENTATION_STATUS.md
?? docs/INSTALLATION.md
?? docs/MASTER_ROADMAP.md
?? docs/MILESTONE_7_PRODUCT_ROADMAP.md
?? docs/OPERATIONS_RUNBOOK.md
?? docs/RECOVERY.md
?? docs/REQUIREMENTS_TRACEABILITY.md
?? docs/SUPPORTED_ENVIRONMENTS.md
?? docs/UPGRADE.md
?? docs/USER_GUIDE_BACKUP_RESTORE.md
?? docs/architecture/AI-ISO27001_System_Architecture_Milestone_6.md
?? docs/architecture/AI_PIPELINE.md
?? docs/architecture/ARCHITECTURE.md
?? docs/architecture/ASSESSMENT_SNAPSHOT_EXPORT_ARCHITECTURE.md
?? docs/architecture/AUTOMATION_ENGINE_SPECIFICATION.md
?? docs/architecture/BACKUP_RESTORE_ARCHITECTURE.md
?? docs/architecture/DATABASE.md
?? docs/architecture/DOCUMENT_CLASSIFICATION.md
?? docs/architecture/MILESTONE_7_AI_PIPELINE.md
?? docs/architecture/MILESTONE_7_DATA_AND_TRACEABILITY_MODEL.md
?? docs/architecture/MILESTONE_7_TARGET_ARCHITECTURE.md
?? docs/architecture/PASSAGE_EVIDENCE_SNAPSHOT_PROVENANCE_DESIGN.md
?? docs/architecture/PASSAGE_EVIDENCE_TRACEABILITY.md
?? docs/architecture/PASSAGE_RETRIEVAL.md
?? docs/architecture/PHASE1_SPECIFICATION.md
?? docs/architecture/PHASE2_SPECIFICATION.md
?? docs/architecture/PHASE3_SPECIFICATION.md
?? docs/architecture/PHASE6_OVERVIEW.md
?? docs/architecture/PHASE6_OVERVIEW_R2_VALIDATION_REPORT.md
?? docs/architecture/SECURITY.md
?? docs/architecture/TASK_6.6.2_EXTERNAL_INPUT_DESIGN.md
?? docs/architecture/TASK_6.6.2_R1_CORRECTION_REPORT.md
?? docs/architecture/TASK_7_2_IMPLEMENTATION_PLAN.md
?? docs/architecture/TESTING.md
?? docs/architecture/WORKSPACE_JOURNEY_ARCHITECTURE.md
?? docs/architecture/WORKSPACE_JOURNEY_CONTRACTS.md
?? docs/architecture/decisions/0001-python-native-automation-core.md
?? docs/architecture/decisions/0002-core-service-layer-separation.md
?? docs/architecture/decisions/0003-rbac-outside-generic-core.md
?? docs/architecture/decisions/0004-sequential-execution.md
?? docs/architecture/decisions/0005-persistence-observer.md
?? docs/architecture/decisions/0006-executor-per-run.md
?? docs/architecture/decisions/0007-transactional-persistence-observer.md
?? docs/architecture/decisions/0008-observer-error-isolation.md
?? docs/architecture/decisions/0009-recovery-without-reexecution.md
?? docs/architecture/decisions/README.md
?? docs/deployment/BACKUP_RESTORE_POLICY.md
?? docs/deployment/CONFIGURATION.md
?? docs/deployment/OPERATIONAL_DIAGNOSTICS.md
?? docs/guides/AUTOMATION_CENTER_GUIDE.md
?? docs/guides/WORKFLOW_EXECUTION.md
?? docs/guides/WORKFLOW_HISTORY_AND_RECOVERY.md
?? docs/operations/BACKUP_RESTORE_RUNBOOK.md
?? docs/reports/MILESTONE_7_7_ACCEPTANCE_SIGN_OFF.md
?? docs/reports/TASK_6.2.1_SEMANTIC_ANALYSIS_ENGINE_REPORT.md
?? docs/reports/TASK_6.2.2_FINDINGS_EVIDENCE_ENGINE_REPORT.md
?? docs/reports/TASK_6.2.3_HUMAN_REVIEW_REPORT.md
?? docs/reports/TASK_6.2.4_DOCUMENT_PROVENANCE_REPORT.md
?? docs/reports/TASK_6.2.5_ASSESSMENT_REPORT_ENGINE_REPORT.md
?? docs/reports/TASK_6.2.6_ASSESSMENT_REPORT_EXPORT_ENGINE_REPORT.md
?? docs/reports/TASK_6.2.7_END_TO_END_ASSESSMENT_PIPELINE_VALIDATION_REPORT.md
?? docs/reports/TASK_6.3.1_RISK_ASSESSMENT_TREATMENT_ENGINE_REPORT.md
?? docs/reports/TASK_6.3.2_RISK_TREATMENT_MONITORING_REPORT.md
?? docs/reports/TASK_6.3.3_TEST_INFRASTRUCTURE_STABILIZATION_REPORT.md
?? docs/reports/TASK_6.3.4_PRODUCT_UI_BROWSER_E2E_EXPORT_REPORT.md
?? docs/reports/TASK_6_3_8_STAGE_3_FINAL_E2E_VERIFICATION_AND_CLOSURE.md
?? docs/reports/TASK_6_4_1_STAGE_1_CONFIGURATION_RECONCILIATION.md
?? docs/reports/TASK_6_4_1_STAGE_2_CONFIGURATION_SAFETY_VALIDATION.md
?? docs/reports/TASK_6_4_1_STAGE_3_RUNTIME_CONFIGURATION_STARTUP_VERIFICATION.md
?? docs/reports/TASK_6_4_1_STAGE_4_FINAL_CONFIGURATION_CLOSURE.md
?? docs/reports/TASK_6_4_2_STAGE_0_OPERATIONAL_DIAGNOSTICS_OBSERVABILITY_DISCOVERY.md
?? docs/reports/TASK_6_4_2_STAGE_1_OPERATIONAL_LOGGING_BASELINE.md
?? docs/reports/TASK_6_4_2_STAGE_2_END_TO_END_CORRELATION.md
?? docs/reports/TASK_6_4_2_STAGE_3_OPERATIONAL_DIAGNOSTICS.md
?? docs/reports/TASK_6_4_2_STAGE_4_FINAL_VERIFICATION_AND_CLOSURE.md
?? docs/reports/TASK_6_4_3_STAGE_0_BACKUP_RESTORE_RECOVERY_DISCOVERY.md
?? docs/reports/TASK_6_4_3_STAGE_1_BACKUP_RESTORE_DESIGN.md
?? docs/reports/TASK_6_4_3_STAGE_2_1_ATOMIC_PUBLICATION_HARDENING.md
?? docs/reports/TASK_6_4_3_STAGE_2_2_ATOMIC_PUBLICATION_HARDENING.md
?? docs/reports/TASK_6_4_3_STAGE_2_SQLITE_DATABASE_BACKUP.md
?? docs/reports/TASK_6_4_3_STAGE_3_1_BACKUP_SET_HARDENING.md
?? docs/reports/TASK_6_4_3_STAGE_3_COMPLETE_BACKUP_SET.md
?? docs/reports/TASK_6_4_3_STAGE_4_1_RESTORE_STAGING.md
?? docs/reports/TASK_6_4_3_STAGE_4_2_1_JOURNAL_ROLLBACK_RELIABILITY.md
?? docs/reports/TASK_6_4_3_STAGE_4_2_2_FAIL_CLOSED_RENAME_INTENT.md
?? docs/reports/TASK_6_4_3_STAGE_4_2_CONTROLLED_ACTIVATION.md
?? docs/reports/TASK_6_4_3_STAGE_4_2_HARDENING.md
?? docs/reports/TASK_6_4_3_STAGE_5_1_ADMIN_BACKUP_RESTORE_CLI.md
?? docs/reports/TASK_6_4_3_STAGE_5_2_BACKUP_RESTORE_WEB_WORKSPACE.md
?? docs/reports/TASK_6_4_3_STAGE_5_3_BACKUP_RESTORE_OPERATIONAL_READINESS.md
?? docs/reports/TASK_6_4_4_DATA_INTEGRITY_LIFECYCLE.md
?? docs/reports/TASK_6_4_5_SECURITY_HARDENING_ACCESS_REVIEW.md
?? docs/reports/TASK_6_4_6_DEPLOYMENT_UPGRADE_READINESS.md
?? docs/reports/TASK_6_4_7_OPERATIONAL_RUNBOOKS_ACCEPTANCE.md
?? docs/reports/TASK_7_0_0_ARCHITECTURE_ROADMAP.md
?? docs/reports/TASK_7_1_2_DOCUMENT_CLASSIFICATION_RETRIEVAL.md
?? docs/reports/TASK_7_2_1_7_2_2_PASSAGE_EVIDENCE_SNAPSHOT_PROVENANCE.md
?? docs/reports/TASK_7_2_1_EVIDENCE_TO_CONTROL_TRACEABILITY.md
?? docs/reports/TASK_7_2_2_D_DISCOVERY_REPORT.md
?? docs/reports/TASK_7_3_1_COMPLIANCE_ASSESSMENT_ENGINE.md
?? docs/reports/TASK_7_3_2_ASSESSMENT_DECISION_LOGIC.md
?? docs/reports/TASK_7_3_3_CRITERION_PROVENANCE_AND_COVERAGE.md
?? docs/reports/TASK_7_4_1_SOA_LIFECYCLE.md
?? docs/reports/TASK_7_6_1_1_PRE_IMPLEMENTATION_ANALYSIS.md
?? docs/reports/TASK_7_6_1_2_APPENDICES/A1_src_iso_assistant_services_asset_inventory_service.py
?? docs/reports/TASK_7_6_1_2_APPENDICES/A2_src_iso_assistant_db_models.py
?? docs/reports/TASK_7_6_1_2_APPENDICES/A3_ui_asset_inventory.py
?? docs/reports/TASK_7_6_1_2_APPENDICES/T1_tests_integration_services_test_asset_transaction_integrity.py
?? docs/reports/TASK_7_6_1_2_APPENDICES/T2_tests_unit_reports_test_report_snapshot_7_6_1.py
?? docs/reports/TASK_7_6_1_2_COMPLETION_REPORT.md
?? docs/reports/TASK_7_6_1_2_PRE_IMPLEMENTATION_ANALYSIS.md
?? docs/reports/TASK_7_6_2_1_COMPLETION_REPORT.md
?? docs/reports/TASK_7_6_2_1_IMPLEMENTATION_PLAN.md
?? docs/reports/TASK_7_6_2_1_WORKSPACE_DISCOVERY_REPORT.md
?? docs/reports/TASK_7_6_2_2_A_COMPLETION_REPORT.md
?? docs/reports/TASK_7_6_2_2_A_PRE_IMPLEMENTATION_AUDIT.md
?? docs/reports/TASK_7_6_2_2_B_COMPLETION_REPORT.md
?? docs/reports/TASK_7_6_2_2_B_PRE_IMPLEMENTATION_AUDIT.md
?? docs/reports/TASK_7_6_2_2_COMPLETION_REPORT.md
?? docs/reports/TASK_7_6_2_2_PRE_IMPLEMENTATION_AUDIT.md
?? docs/reports/TASK_7_6_2_3_COMPLETION_REPORT.md
?? docs/reports/TASK_7_6_2_3_PRE_IMPLEMENTATION_AUDIT.md
?? docs/reports/TASK_7_6_2_4_COMPLETION_REPORT.md
?? docs/reports/TASK_7_6_2_4_PRE_IMPLEMENTATION_AUDIT.md
?? docs/reports/TASK_7_6_2_5_COMPLETION_REPORT.md
?? docs/reports/TASK_7_6_2_5_PRE_IMPLEMENTATION_AUDIT.md
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES.zip
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A10_ui_auth.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A1_src_iso_assistant_asset___init__.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A2_src_iso_assistant_asset_contracts.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A3_src_iso_assistant_services_asset_inventory_service.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A4_ui_asset_inventory.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A5_src_iso_assistant_constants.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A6_src_iso_assistant_db_models.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A7_src_iso_assistant_reports_contracts.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A8_src_iso_assistant_reports_export_renderers.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/A9_src_iso_assistant_services_assessment_report_service.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/M1_src_iso_assistant_db_migrations.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/T1_tests_integration_services_test_asset_inventory_service.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/T2_tests_integration_services_test_asset_remediation_service.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/T3_tests_unit_reports_test_report_snapshot_7_6_1.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/T4_tests_unit_test_migrations.py
?? docs/reports/TASK_7_6_CONSOLIDATED_APPENDICES/T5_tests_unit_test_migration_and_safety.py
?? docs/reports/TASK_7_6_CONSOLIDATED_AUDIT_REPORT.md
?? docs/reports/TASK_7_7_1_COMPLETION_REPORT.md
?? docs/reports/TASK_7_7_1_PRE_IMPLEMENTATION_AUDIT.md
?? docs/reports/TASK_7_7_2_COMPLETION_REPORT.md
?? docs/reports/TASK_7_7_3_AUDIT_REPORT.md
?? docs/reports/TASK_7_7_4/APPENDICES/git_verification.md
?? docs/reports/TASK_7_7_4/APPENDICES/session_state_inventory.md
?? docs/reports/TASK_7_7_4/AUDIT/TASK_7_7_2_COMPLETION_REPORT.md
?? docs/reports/TASK_7_7_4/AUDIT/TASK_7_7_3_AUDIT_REPORT.md
?? docs/reports/TASK_7_7_4/SOURCE_CODE/project_service.py
?? docs/reports/TASK_7_7_4/SOURCE_CODE/ui_auth.py
?? docs/reports/TASK_7_7_4/SOURCE_CODE/ui_navigation.py
?? docs/reports/TASK_7_7_4/TASK_7_7_4_COMPLETION_REPORT.md
?? docs/reports/TASK_7_7_4/TESTS/test_navigation_targets.py
?? docs/reports/TASK_7_7_4/TESTS/test_project_service.py
?? docs/reports/TASK_7_7_4/TEST_RESULTS/test_run.md
?? docs/reports/TASK_7_7_4_COMPLETION_REPORT.md
?? docs/reports/TASK_7_7_4_SOURCE_CODE_AND_AUDIT_PACKAGE.md
?? docs/reports/TASK_7_7_5_FINAL_ACCEPTANCE_AUDIT.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/APPENDICES/DOCUMENT_SOURCE_INDEX.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/APPENDICES/GIT_WORKING_TREE_VERIFICATION.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/APPENDICES/SOURCE_AND_TEST_INVENTORY.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/AUDIT_PACKAGE_COMPLETENESS.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/D1_D4_FINAL_RECONCILIATION.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/D2_B_RESIDUAL_RISK.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/D3_B_RESIDUAL_RISK.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/ENVIRONMENT_LIMITATIONS.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/H_FINAL_EVIDENCE_CLASSIFICATION.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/MASTER_ACCEPTANCE_MATRIX.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/EVIDENCE/TEST_EVIDENCE_RECONCILIATION.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_B_COMPLETION_REPORT.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_COMPLETION_REPORT.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_C_COMPLETION_REPORT.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_D_COMPLETION_REPORT.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_E_COMPLETION_REPORT.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_F_COMPLETION_REPORT.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_G_COMPLETION_REPORT.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_H_COMPLETION_REPORT.md
?? docs/reports/TASK_7_7_6_FINAL_EVIDENCE_CLOSURE/TASK_7_7_6_I_COMPLETION_REPORT.md
?? docs/reports/milestone_7_8/MILESTONE_7_8_ARCHITECTURE_PLAN.md
?? docs/reports/milestone_7_8/MILESTONE_7_8_RISK_REGISTER.md
?? docs/reports/milestone_7_8/MILESTONE_7_8_TASK_ROADMAP.md
?? docs/reports/milestone_7_8/MILESTONE_7_8_VERIFICATION_STRATEGY.md
?? docs/reports/milestone_7_8/MILESTONE_7_8_WORKSTREAMS.md
?? docs/reports/milestone_7_8/TASK_7_8_0_COMPLETION_REPORT.md
?? docs/reports/milestone_7_8/TASK_7_8_1_ARCHITECTURE_DECISIONS.md
?? docs/reports/milestone_7_8/TASK_7_8_1_AUDIT_EVIDENCE.md
?? docs/reports/milestone_7_8/TASK_7_8_1_COMPLETION_REPORT.md
?? docs/reports/milestone_7_8/TASK_7_8_1_R1_ARCHITECTURE_DECISIONS.md
?? docs/reports/milestone_7_8/TASK_7_8_1_R1_COMPLETION_REPORT.md
?? docs/reports/milestone_7_8/TASK_7_8_1_R1_MIGRATION_APPENDIX.md
?? docs/reports/milestone_7_8/TASK_7_8_1_R1_RECONCILIATION_MIGRATION_APPENDIX.md
?? docs/reports/milestone_7_8/TASK_7_8_1_R1_RECONCILIATION_REPORT.md
?? docs/reports/milestone_7_8/TASK_7_8_1_R1_RECONCILIATION_SOURCE_APPENDIX.md
?? docs/reports/milestone_7_8/TASK_7_8_1_R1_RECONCILIATION_TEST_APPENDIX.md
?? docs/reports/milestone_7_8/TASK_7_8_1_R1_RECONCILIATION_VERIFICATION_APPENDIX.md
?? docs/reports/milestone_7_8/TASK_7_8_1_R1_SOURCE_APPENDIX.md
?? docs/reports/milestone_7_8/TASK_7_8_1_R1_TEST_APPENDIX.md
?? docs/reports/milestone_7_8/TASK_7_8_1_R1_VERIFICATION_APPENDIX.md
?? docs/reports/milestone_7_8/audit_appendices/A10_test_workflow_persistence.py
?? docs/reports/milestone_7_8/audit_appendices/A11_test_workflow_recovery_service.py
?? docs/reports/milestone_7_8/audit_appendices/A12_test_diagnostics_service.py
?? docs/reports/milestone_7_8/audit_appendices/A13_test_automation_service.py
?? docs/reports/milestone_7_8/audit_appendices/A14_test_iso_document_processing_workflow.py
?? docs/reports/milestone_7_8/audit_appendices/A15_test_database_backup_service.py
?? docs/reports/milestone_7_8/audit_appendices/A1_db_models.py
?? docs/reports/milestone_7_8/audit_appendices/A2_db_migrations.py
?? docs/reports/milestone_7_8/audit_appendices/A3_project_service.py
?? docs/reports/milestone_7_8/audit_appendices/A4_test_project_integrity.py
?? docs/reports/milestone_7_8/audit_appendices/A5_test_project_service.py
?? docs/reports/milestone_7_8/audit_appendices/A6_test_automation_center_service.py
?? docs/reports/milestone_7_8/audit_appendices/A7_test_document_intelligence_service.py
?? docs/reports/milestone_7_8/audit_appendices/A8_test_passage_evidence_service.py
?? docs/reports/milestone_7_8/audit_appendices/A9_test_workflow_history_and_concurrency.py
?? docs/reports/milestone_7_8/audit_appendices/B1_git_status.txt
?? docs/reports/milestone_7_8/audit_appendices/B2_git_diffstat.txt
?? docs/reports/milestone_7_8/audit_appendices/C1_targeted_tests.txt
?? docs/reports/milestone_7_8/audit_appendices/C2_full_regression.txt
?? docs/reports/milestone_7_8/audit_appendices/C3_env_failures.txt
?? docs/reports/milestone_7_8/audit_appendices/D1_inspection.txt
?? docs/reports/milestone_7_8/audit_appendices/D2_classification.txt
?? docs/reports/milestone_7_8/r1_appendices/B1_git_status.txt
?? docs/reports/milestone_7_8/r1_appendices/B2_git_diffstat.txt
?? docs/reports/milestone_7_8/r1_appendices/C1_targeted.txt
?? docs/reports/milestone_7_8/r1_appendices/C2_full.txt
?? docs/reports/milestone_7_8/r1_appendices/D1_migration_index.txt
?? docs/reports/milestone_7_8/r1_appendices/D2_classification.txt
?? docs/reports/milestone_7_8/r1_appendices/D3_baseline.txt
?? docs/reports/milestone_7_8/r1_appendices/R1_A1_project_service.py
?? docs/reports/milestone_7_8/r1_appendices/R1_A2_db_migrations.py
?? docs/reports/milestone_7_8/r1_appendices/R1_A3_test_project_service.py
?? docs/reports/milestone_7_8/r1_appendices/R1_A4_test_project_integrity.py
?? docs/reports/milestone_7_8/r1_appendices/R1_A5_verification_strategy.md
?? docs/reports/milestone_7_8/r1_appendices/R1_A6_r1_architecture_decisions.md
?? docs/reports/milestone_7_8/r1_appendices/R1_A7_r1_completion_report.md
?? docs/reports/milestone_7_8/reconciliation_appendices/REC_A1_db_models.py
?? docs/reports/milestone_7_8/reconciliation_appendices/REC_A2_db_migrations.py
?? docs/reports/milestone_7_8/reconciliation_appendices/REC_A3_project_service.py
?? docs/reports/milestone_7_8/reconciliation_appendices/REC_A4_test_project_service.py
?? docs/reports/milestone_7_8/reconciliation_appendices/REC_A5_test_project_integrity.py
?? docs/reports/milestone_7_8/reconciliation_appendices/REC_B1_git_status_before.txt
?? docs/reports/milestone_7_8/reconciliation_appendices/REC_B2_git_status_after.txt
?? docs/reports/milestone_7_8/reconciliation_appendices/REC_B3_git_status_final.txt
?? docs/reports/milestone_7_8/reconciliation_appendices/REC_C1_targeted_rerun.txt
?? docs/reports/milestone_7_8/reconciliation_appendices/REC_D1_archive_inventory.txt
?? docs/reports/milestone_7_8/reconciliation_appendices/REC_D2_archive_hashes.txt
?? docs/reports/milestone_7_8/reconciliation_appendices/REC_D3_migration_index.txt
?? docs/reports/milestone_7_8/reconciliation_appendices/REC_D4_classification.txt
?? docs/reports/milestone_7_8/task_7_8_2_appendices/A1_ui_runtime.py
?? docs/reports/milestone_7_8/task_7_8_2_appendices/A2_ui_context.py
?? docs/reports/milestone_7_8/task_7_8_2_appendices/A3_ui_auth.py
?? docs/reports/milestone_7_8/task_7_8_2_appendices/A4_test_runtime.py
?? docs/reports/milestone_7_8/task_7_8_2_appendices/A5_test_context.py
?? docs/reports/milestone_7_8/task_7_8_2_appendices/B1_git_status_final.txt
?? docs/reports/milestone_7_8/task_7_8_2_appendices/C1_full_regression.txt
?? docs/reports/task_05_6b_evidence_ui_root_cause_report.md
?? docs/reports/task_05_6b_stabilization_report.md
?? docs/reports/task_6_3_3/01_python_version.txt
?? docs/reports/task_6_3_3/02_pytest_version.txt
?? docs/reports/task_6_3_3/03_pip_list.txt
?? docs/reports/task_6_3_3/04_collect_exit.txt
?? docs/reports/task_6_3_3/04_collect_only.txt
?? docs/reports/task_6_3_3/05_full_exit.txt
?? docs/reports/task_6_3_3/05_full_run.txt
?? docs/reports/task_6_3_3/06_failed_tests.txt
?? docs/reports/task_6_3_3/07_test_files.txt
?? docs/reports/task_6_3_3/08_test_counts_by_file.txt
?? docs/reports/task_6_3_3/09_targeted_after_fixes.txt
?? docs/reports/task_6_3_3/09_targeted_exit.txt
?? docs/reports/task_6_3_3/10_targeted_after_fixes_2.txt
?? docs/reports/task_6_3_3/10_targeted_exit.txt
?? docs/reports/task_6_3_3/11_iso_exit.txt
?? docs/reports/task_6_3_3/11_iso_workflow.txt
?? docs/reports/task_6_3_3/12_iso_exit.txt
?? docs/reports/task_6_3_3/12_iso_workflow_2.txt
?? docs/reports/task_6_3_3/13_ruff_after_fixes.txt
?? docs/reports/task_6_3_3/13_ruff_exit.txt
?? docs/reports/task_6_3_3/14_full_after_fixes.txt
?? docs/reports/task_6_3_3/14_full_exit.txt
?? docs/reports/task_6_3_3/15_isolation_forward.txt
?? docs/reports/task_6_3_3/15_isolation_forward_exit.txt
?? docs/reports/task_6_3_3/16_isolation_reverse.txt
?? docs/reports/task_6_3_3/16_isolation_reverse_exit.txt
?? docs/reports/task_6_3_3/17_isolation_individual.txt
?? docs/reports/task_6_3_3/17_isolation_individual_exit.txt
?? docs/reports/task_6_3_3/18_isolation_repeat.txt
?? docs/reports/task_6_3_3/18_isolation_repeat_exit.txt
?? docs/reports/task_6_3_3/19_git_status.txt
?? docs/reports/task_6_3_3/20_gate1_exit.txt
?? docs/reports/task_6_3_3/20_gate1_unit.txt
?? docs/reports/task_6_3_3/21_gate2_exit.txt
?? docs/reports/task_6_3_3/21_gate2_services.txt
?? docs/reports/task_6_3_3/22_gate3_analysis_automation.txt
?? docs/reports/task_6_3_3/22_gate3_exit.txt
?? docs/reports/task_6_3_3/23_gate4_exit.txt
?? docs/reports/task_6_3_3/23_gate4_reports_risk.txt
?? docs/reports/task_6_3_3/24_gate5_e2e.txt
?? docs/reports/task_6_3_3/24_gate5_exit.txt
?? docs/reports/task_6_3_3/25_full_skip_exit.txt
?? docs/reports/task_6_3_3/25_full_with_skip_reasons.txt
?? docs/reports/task_6_3_3/26_failures_by_file.txt
?? docs/reports/task_6_3_3/27_coverage_exit.txt
?? docs/reports/task_6_3_3/27_full_coverage.txt
?? docs/reports/task_6_3_3/28_failure_classification.csv
?? docs/reports/task_6_3_3/29_ui_rbac.txt
?? docs/reports/task_6_3_3/29_ui_rbac_exit.txt
?? docs/reports/task_6_3_3/30_browser_exit.txt
?? docs/reports/task_6_3_3/30_browser_smoke.txt
?? docs/reports/task_6_3_3/31_e2e_ui_browser.txt
?? docs/reports/task_6_3_3/31_e2e_ui_browser_exit.txt
?? docs/reports/task_6_3_3/32_risk_journey.txt
?? docs/reports/task_6_3_3/32_risk_journey_exit.txt
?? docs/reports/task_6_3_3/33_full_after_6_3_4.txt
?? docs/reports/task_6_3_3/33_full_exit.txt
?? docs/reports/task_6_3_3/34_gate5_e2e_ui.txt
?? docs/reports/task_6_3_3/34_gate5_exit.txt
?? docs/reports/task_6_3_3/35_git_status_6_3_5_baseline.txt
?? docs/reports/task_6_3_3/36_browser_smoke_baseline_6_3_5.txt
?? docs/reports/task_6_3_3/36_browser_smoke_exit.txt
?? docs/reports/task_6_3_5/TASK_6_3_5_BROWSER_USER_JOURNEYS_RBAC_VISUAL_QA_REPORT.md
?? docs/reports/task_6_3_5/screenshots/01_dashboard.png
?? docs/reports/task_6_3_5/screenshots/02_evidence_upload.png
?? docs/reports/task_6_3_5/screenshots/03_workflow_success.png
?? docs/reports/task_6_3_5/screenshots/04_run_detail.png
?? docs/reports/task_6_3_5/screenshots/05_finding_review.png
?? docs/reports/task_6_3_5/screenshots/06_report_detail.png
?? docs/reports/task_6_3_5/screenshots/07_report_exports.png
?? docs/reports/task_6_3_5/screenshots/08_risk_created.png
?? docs/reports/task_6_3_5/screenshots/09_risk_accepted.png
?? docs/reports/task_6_3_5/screenshots/10_invalid_login.png
?? docs/reports/task_6_3_5/screenshots/11_auditor_no_upload.png
?? docs/reports/task_6_3_5/screenshots/12_auditor_risk_denied.png
?? docs/reports/task_6_3_5/screenshots/13_invalid_workflow_input.png
?? docs/reports/task_6_3_5/screenshots/20_persisted_document_selected.png
?? docs/reports/task_6_3_5/screenshots/21_persisted_document_success.png
?? docs/reports/task_6_3_5/screenshots/22_persisted_document_run_detail.png
?? docs/reports/task_6_3_5/screenshots/23_persisted_document_finding.png
?? docs/reports/task_6_3_5/screenshots/24_persisted_document_report.png
?? docs/reports/task_6_3_5/screenshots/30_document_workspace.png
?? docs/reports/task_6_3_5/screenshots/31_workspace_to_finding.png
?? docs/reports/task_6_3_5/screenshots/32_workspace_to_report.png
?? docs/reports/task_6_3_5/screenshots/33_workspace_to_run.png
?? docs/reports/task_6_3_5/screenshots/40_read_only_workspace.png
?? docs/reports/task_6_3_5/streamlit_debug.log
?? docs/reports/task_6_3_6/TASK_6_3_6_STAGE_0_TRACEABILITY_ARCHITECTURE_DISCOVERY.md
?? docs/reports/task_6_3_6/TASK_6_3_6_STAGE_1_TRUSTED_DOCUMENT_CONTEXT_IMPLEMENTATION.md
?? docs/reports/task_6_3_6/TASK_6_3_6_STAGE_2_END_TO_END_VERIFICATION_AND_DATA_INTEGRITY_AUDIT.md
?? docs/reports/task_6_3_7/TASK_6_3_7_DOCUMENT_CENTRIC_WORKSPACE_AND_NAVIGATION_REPORT.md
?? docs/reports/task_6_3_7/TASK_6_3_7_STAGE_1_ARCHITECTURE_DISCOVERY_AND_RELATIONSHIP_MAP.md
?? docs/reports/task_6_3_8/TASK_6_3_8_STAGE_0_OPERATOR_WORKFLOW_DISCOVERY.md
?? docs/reports/task_6_3_8/TASK_6_3_8_STAGE_1_WORKFLOW_STATE_AND_PROGRESS_READ_MODEL.md
?? docs/reports/task_6_3_8/TASK_6_3_8_STAGE_2_WORKSPACE_PROGRESS_UI_INTEGRATION.md
?? docs/reports/task_6_4_1/TASK_6_4_1_STAGE_0_CONFIGURATION_ENVIRONMENT_DEPLOYMENT_DISCOVERY.md
?? docs/reports/task_6_4_2/TASK_6_4_2_STAGE_1_LOGGING_FULL_SOURCES.md
?? docs/reports/task_6_4_2/TASK_6_4_2_STAGE_2_CORRELATION_FULL_SOURCES.md
?? docs/reports/task_6_4_2/TASK_6_4_2_STAGE_3_DIAGNOSTICS_FULL_SOURCES.md
?? docs/reports/task_6_4_2/TASK_6_4_2_STAGE_4_FULL_SOURCES.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_0_BACKUP_RESTORE_FULL_SOURCES.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_2_1_FULL_SOURCES.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_2_2_FULL_SOURCES.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_2_FULL_SOURCES.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_3_1_FULL_SOURCES.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_3_FULL_SOURCES.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_1_FULL_SOURCES.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_1_FULL_SOURCES_PART_1_SOURCE.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_1_FULL_SOURCES_PART_2_TESTS.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_1_FULL_SOURCES_PART_3_DOCS.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_2_FULL_SOURCES_PART_1_SOURCE.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_2_FULL_SOURCES_PART_2_TESTS.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_FULL_SOURCES.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_HARDENING_FULL_SOURCES_PART_1_SOURCE.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_HARDENING_FULL_SOURCES_PART_2_TESTS.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_4_2_HARDENING_FULL_SOURCES_PART_3_DOCS.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_1_FULL_SOURCES_PART_1_SOURCE.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_1_FULL_SOURCES_PART_2_TESTS.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_1_FULL_SOURCES_PART_3_DOCS.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_2_FULL_SOURCES_PART_1_SOURCE.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_2_FULL_SOURCES_PART_2_TESTS.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_2_FULL_SOURCES_PART_3_DOCS.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_3_FULL_SOURCES_PART_1_SOURCE.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_3_FULL_SOURCES_PART_2_TESTS.md
?? docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_3_FULL_SOURCES_PART_3_DOCS.md
?? docs/reports/task_6_4_4/TASK_6_4_4_FULL_SOURCES_PART_1_SOURCE.md
?? docs/reports/task_6_4_4/TASK_6_4_4_FULL_SOURCES_PART_2_UI.md
?? docs/reports/task_6_4_4/TASK_6_4_4_FULL_SOURCES_PART_3_TESTS.md
?? docs/reports/task_6_4_5/TASK_6_4_5_FULL_SOURCES_PART_1_SOURCE.md
?? docs/reports/task_6_4_5/TASK_6_4_5_FULL_SOURCES_PART_2_TESTS.md
?? docs/reports/task_6_4_6/TASK_6_4_6_FULL_SOURCES_PART_1_SOURCE.md
?? docs/reports/task_6_4_6/TASK_6_4_6_FULL_SOURCES_PART_2_TESTS.md
?? docs/reports/task_6_4_6/TASK_6_4_6_FULL_SOURCES_PART_3_DOCS.md
?? docs/reports/task_6_4_7/TASK_6_4_7_FULL_SOURCES_PART_1_SOURCE.md
?? docs/reports/task_6_4_7/TASK_6_4_7_FULL_SOURCES_PART_2_TESTS.md
?? docs/reports/task_6_4_7/TASK_6_4_7_FULL_SOURCES_PART_3_DOCS.md
?? docs/reports/task_7_1_2/01_CHANGED_FILES.md
?? docs/reports/task_7_1_2/02_TEST_EVIDENCE.md
?? docs/reports/task_7_1_2/03_MIGRATION_CHECK.md
?? docs/reports/task_7_2_1/DOC_01_ARCHITECTURE.md
?? docs/reports/task_7_2_1/SOURCE_01_MODELS.py
?? docs/reports/task_7_2_1/SOURCE_02_MIGRATIONS.py
?? docs/reports/task_7_2_1/SOURCE_03_REPOSITORY.py
?? docs/reports/task_7_2_1/SOURCE_04_CONSTANTS.py
?? docs/reports/task_7_2_1/SOURCE_05_DB_INIT.py
?? docs/reports/task_7_2_1/SOURCE_06_PASSAGE_EVIDENCE_SERVICE.py
?? docs/reports/task_7_2_1/SOURCE_07_DOCUMENT_WORKSPACE_UI.py
?? docs/reports/task_7_2_1/TEST_01_PASSAGE_EVIDENCE_UNIT.py
?? docs/reports/task_7_2_1/TEST_02_PASSAGE_EVIDENCE_INTEGRATION.py
?? docs/reports/task_7_2_1_7_2_2/01_contracts.py
?? docs/reports/task_7_2_1_7_2_2/02_assessment_report_service.py
?? docs/reports/task_7_2_1_7_2_2/03_passage_evidence_service.py
?? docs/reports/task_7_2_1_7_2_2/04_repository.py
?? docs/reports/task_7_2_1_7_2_2/05_export_renderers.py
?? docs/reports/task_7_2_1_7_2_2/06_assessment_reports.py
?? docs/reports/task_7_2_1_7_2_2/07_document_workspace.py
?? docs/reports/task_7_2_1_7_2_2/08_test_snapshot_provenance.py
?? docs/reports/task_7_2_1_7_2_2/09_test_snapshot_provenance_integration.py
?? docs/reports/task_7_2_1_7_2_2/10_test_passage_evidence_service.py
?? docs/reports/task_7_2_1_7_2_2/11_test_export_renderers.py
?? docs/reports/task_7_2_1_7_2_2/12_test_e2e_assessment_pipeline.py
?? docs/reports/task_7_3_1/ASSESSMENT_REPORT_SERVICE_SOURCE.md
?? docs/reports/task_7_3_1/COMPLIANCE_ASSESSMENT_SERVICE_SOURCE.md
?? docs/reports/task_7_3_1/DB_MIGRATIONS_SOURCE.md
?? docs/reports/task_7_3_1/DB_MODELS_SOURCE.md
?? docs/reports/task_7_3_1/EXPORT_RENDERERS_SOURCE.md
?? docs/reports/task_7_3_1/GAP_ANALYSIS_SERVICE_SOURCE.md
?? docs/reports/task_7_3_1/PASSAGE_EVIDENCE_SERVICE_SOURCE.md
?? docs/reports/task_7_3_1/REPORT_CONTRACTS_SOURCE.md
?? docs/reports/task_7_3_1/TEST_COMPLIANCE_ASSESSMENT_E2E.md
?? docs/reports/task_7_3_1/TEST_COMPLIANCE_ASSESSMENT_REPORT_INTEGRATION.md
?? docs/reports/task_7_3_1/TEST_COMPLIANCE_ASSESSMENT_UNIT.md
?? docs/reports/task_7_3_1/TEST_GAP_ANALYSIS_UNIT.md
?? docs/reports/task_7_3_1/TEST_PASSAGE_EVIDENCE_UNIT.md
?? docs/reports/task_7_3_1/UI_ASSESSMENT_REPORTS_SOURCE.md
?? docs/reports/task_7_3_1/UI_DOCUMENT_WORKSPACE_SOURCE.md
?? docs/reports/task_7_3_2/DECISION_MATRIX.md
?? docs/reports/task_7_3_2/MIGRATION_5.md
?? docs/reports/task_7_3_2/TEST_OUTPUT.md
?? docs/reports/task_7_3_3/ASSESSMENT_REPORT_SERVICE_SOURCE.md
?? docs/reports/task_7_3_3/COMPLIANCE_ASSESSMENT_SERVICE_SOURCE.md
?? docs/reports/task_7_3_3/DB_MIGRATIONS_SOURCE.md
?? docs/reports/task_7_3_3/DB_MODELS_SOURCE.md
?? docs/reports/task_7_3_3/EXPORT_RENDERERS_SOURCE.md
?? docs/reports/task_7_3_3/REPORT_CONTRACTS_SOURCE.md
?? docs/reports/task_7_3_3/TEST_COMPLIANCE_ASSESSMENT_E2E.md
?? docs/reports/task_7_3_3/TEST_COMPLIANCE_ASSESSMENT_REPORT_INTEGRATION.md
?? docs/reports/task_7_3_3/TEST_COMPLIANCE_ASSESSMENT_UNIT.md
?? docs/reports/task_7_3_3/TEST_CRITERION_PROVENANCE_E2E.md
?? docs/reports/task_7_3_3/TEST_CRITERION_PROVENANCE_UNIT.md
?? docs/reports/task_7_3_3/UI_ASSESSMENT_REPORTS_SOURCE.md
?? docs/reports/task_7_3_3/UI_DOCUMENT_WORKSPACE_SOURCE.md
?? docs/reports/task_7_4_1/ASSESSMENT_REPORT_SERVICE_SOURCE.md
?? docs/reports/task_7_4_1/COMPLIANCE_ASSESSMENT_SERVICE_SOURCE.md
?? docs/reports/task_7_4_1/DB_MIGRATIONS_SOURCE.md
?? docs/reports/task_7_4_1/DB_MODELS_SOURCE.md
?? docs/reports/task_7_4_1/REPORT_CONTRACTS_SOURCE.md
?? docs/reports/task_7_4_1/SOA_SERVICE_SOURCE.md
?? docs/reports/task_7_4_1/TEST_COMPLIANCE_ASSESSMENT_UNIT.md
?? docs/reports/task_7_4_1/TEST_SOA_ASSESSMENT_INTEGRATION.md
?? docs/reports/task_7_4_1/TEST_SOA_LIFECYCLE_UNIT.md
?? docs/reports/task_7_4_1/UI_SOA_PAGE_SOURCE.md
?? docs/reports/task_7_4_2/TASK_7_4_2_COMPLETION_REPORT.md
?? docs/reports/task_7_4_2/source_appendices/A10_db_migrations.py
?? docs/reports/task_7_4_2/source_appendices/A1_soa_implementation_service.py
?? docs/reports/task_7_4_2/source_appendices/A2_soa_service.py
?? docs/reports/task_7_4_2/source_appendices/A3_soa_models.py
?? docs/reports/task_7_4_2/source_appendices/A4_compliance_assessment_service.py
?? docs/reports/task_7_4_2/source_appendices/A5_assessment_report_service.py
?? docs/reports/task_7_4_2/source_appendices/A6_document_workspace_service.py
?? docs/reports/task_7_4_2/source_appendices/A7_report_contracts.py
?? docs/reports/task_7_4_2/source_appendices/A8_export_renderers.py
?? docs/reports/task_7_4_2/source_appendices/A9_db_models.py
?? docs/reports/task_7_4_2/source_appendices/T1_unit_control_implementation_service.py
?? docs/reports/task_7_4_2/source_appendices/T2_integration_control_implementation_chain.py
?? docs/reports/task_7_4_2/source_appendices/T3_unit_report_snapshot_7_4_2.py
?? docs/reports/task_7_4_2/source_appendices/T4_unit_control_implementation_migration.py
?? docs/reports/task_7_4_3/TASK_7_4_3_COMPLETION_REPORT.md
?? docs/reports/task_7_4_3/source_appendices/A1_soa_implementation_service.py
?? docs/reports/task_7_4_3/source_appendices/A2_ui_control_monitoring.py
?? docs/reports/task_7_4_3/source_appendices/A3_ui_control_monitoring_contracts.py
?? docs/reports/task_7_4_3/source_appendices/A4_ui_auth.py
?? docs/reports/task_7_4_3/source_appendices/T1_unit_control_monitoring_service.py
?? docs/reports/task_7_5_1/TASK_7_5_1_COMPLETION_REPORT.md
?? docs/reports/task_7_5_1/source_appendices/A1_risk_contracts.py
?? docs/reports/task_7_5_1/source_appendices/A2_db_models.py
?? docs/reports/task_7_5_1/source_appendices/A3_db_migrations.py
?? docs/reports/task_7_5_1/source_appendices/A4_risk_assessment_service.py
?? docs/reports/task_7_5_1/source_appendices/A5_soa_implementation_service.py
?? docs/reports/task_7_5_1/source_appendices/A6_assessment_report_service.py
?? docs/reports/task_7_5_1/source_appendices/A7_report_contracts.py
?? docs/reports/task_7_5_1/source_appendices/A8_export_renderers.py
?? docs/reports/task_7_5_1/source_appendices/A9_ui_risk_register.py
?? docs/reports/task_7_5_1/source_appendices/T1_integration_risk_treatment_effectiveness.py
?? docs/reports/task_7_5_1/source_appendices/T2_unit_risk_treatment_migration.py
?? docs/reports/task_7_5_1/source_appendices/T3_unit_report_snapshot_7_5_1.py
?? docs/reports/task_7_5_1/source_appendices/T4_unit_export_renderers.py
?? docs/reports/task_7_5_1/source_appendices/T5_integration_e2e_assessment_pipeline.py
?? docs/reports/task_7_5_2/TASK_7_5_2_COMPLETION_REPORT.md
?? docs/reports/task_7_5_2/source_appendices/A10_ui_risk_register.py
?? docs/reports/task_7_5_2/source_appendices/A1_risk_contracts.py
?? docs/reports/task_7_5_2/source_appendices/A2_db_models.py
?? docs/reports/task_7_5_2/source_appendices/A3_db_migrations.py
?? docs/reports/task_7_5_2/source_appendices/A4_risk_assessment_service.py
?? docs/reports/task_7_5_2/source_appendices/A5_soa_implementation_service.py
?? docs/reports/task_7_5_2/source_appendices/A6_soa_service.py
?? docs/reports/task_7_5_2/source_appendices/A7_report_contracts.py
?? docs/reports/task_7_5_2/source_appendices/A8_assessment_report_service.py
?? docs/reports/task_7_5_2/source_appendices/A9_export_renderers.py
?? docs/reports/task_7_5_2/source_appendices/T1_integration_risk_review_workflow_service.py
?? docs/reports/task_7_5_2/source_appendices/T2_unit_risk_treatment_migration.py
?? docs/reports/task_7_5_3/TASK_7_5_3_COMPLETION_REPORT.md
?? docs/reports/task_7_5_3/source_appendices/A1_risk_contracts.py
?? docs/reports/task_7_5_3/source_appendices/A2_db_models.py
?? docs/reports/task_7_5_3/source_appendices/A3_db_migrations.py
?? docs/reports/task_7_5_3/source_appendices/A4_risk_assessment_service.py
?? docs/reports/task_7_5_3/source_appendices/A5_risk_governance_service.py
?? docs/reports/task_7_5_3/source_appendices/A6_report_contracts.py
?? docs/reports/task_7_5_3/source_appendices/A7_assessment_report_service.py
?? docs/reports/task_7_5_3/source_appendices/A8_export_renderers.py
?? docs/reports/task_7_5_3/source_appendices/A9_ui_risk_register.py
?? docs/reports/task_7_5_3/source_appendices/T1_integration_risk_governance_service.py
?? docs/reports/task_7_5_3/source_appendices/T2_unit_risk_treatment_migration.py
?? docs/reports/task_7_5_3/source_appendices/T3_unit_report_snapshot_7_5_3.py
?? docs/reports/task_7_6_1/TASK_7_6_1_COMPLETION_REPORT.md
?? docs/reports/task_7_6_1/source_appendices.zip
?? docs/reports/task_7_6_1/source_appendices/A1_src_iso_assistant_asset_contracts.py
?? docs/reports/task_7_6_1/source_appendices/A2_src_iso_assistant_asset___init__.py
?? docs/reports/task_7_6_1/source_appendices/A3_src_iso_assistant_services_asset_inventory_service.py
?? docs/reports/task_7_6_1/source_appendices/A4_ui_asset_inventory.py
?? docs/reports/task_7_6_1/source_appendices/A5_constants_asset_enums.py
?? docs/reports/task_7_6_1/source_appendices/A6_models_asset_tables.py
?? docs/reports/task_7_6_1/source_appendices/A7_migrations_asset_inventory.py
?? docs/reports/task_7_6_1/source_appendices/T1_tests_integration_services_test_asset_inventory_service.py
?? docs/reports/task_7_6_1/source_appendices/T2_tests_unit_reports_test_report_snapshot_7_6_1.py
?? docs/reports/task_7_6_1_1/TASK_7_6_1_1_COMPLETION_REPORT.md
?? docs/reports/task_7_6_1_1/source_appendices/A1_src_iso_assistant_services_asset_inventory_service.py
?? docs/reports/task_7_6_1_1/source_appendices/A2_src_iso_assistant_asset_contracts.py
?? docs/reports/task_7_6_1_1/source_appendices/A3_ui_asset_inventory.py
?? docs/reports/task_7_6_1_1/source_appendices/T1_tests_integration_services_test_asset_remediation_service.py
?? docs/reports/task_7_6_2_2_a_appendices/A1_journey_contracts.py
?? docs/reports/task_7_6_2_2_a_appendices/A2_journey_errors.py
?? docs/reports/task_7_6_2_2_a_appendices/A3_journey_orchestrator_service.py
?? docs/reports/task_7_6_2_2_a_appendices/A4_db_models.py
?? docs/reports/task_7_6_2_2_a_appendices/A5_db_migrations.py
?? docs/reports/task_7_6_2_2_a_appendices/A6_constants.py
?? docs/reports/task_7_6_2_2_a_appendices/T1_test_journey_contracts.py
?? docs/reports/task_7_6_2_2_a_appendices/T2_test_journey_transitions.py
?? docs/reports/task_7_6_2_2_a_appendices/T3_test_journey_orchestrator_service.py
?? docs/reports/task_7_6_2_2_a_appendices/T4_test_journey_orchestrator_hardening.py
?? docs/reports/task_7_6_2_2_appendices/A1_journey__init__.py
?? docs/reports/task_7_6_2_2_appendices/A2_journey_contracts.py
?? docs/reports/task_7_6_2_2_appendices/A3_journey_errors.py
?? docs/reports/task_7_6_2_2_appendices/A4_journey_orchestrator_service.py
?? docs/reports/task_7_6_2_2_appendices/T1_test_journey_contracts.py
?? docs/reports/task_7_6_2_2_appendices/T2_test_journey_transitions.py
?? docs/reports/task_7_6_2_2_appendices/T3_test_journey_orchestrator_service.py
?? docs/reports/task_7_6_2_2_b_appendices/D1_stage_sequence.diff.md
?? docs/reports/task_7_6_2_2_b_appendices/D2_j9_risk_gate.diff.md
?? docs/reports/task_7_6_2_2_b_appendices/D3_j6_evidence_gate.diff.md
?? docs/reports/task_7_6_2_2_b_appendices/D4_j8_human_review.diff.md
?? docs/reports/task_7_6_2_2_b_appendices/T1_regression_tests.diff.md
?? docs/reports/task_7_6_2_3_appendices/D1_sidebar.diff.md
?? docs/reports/task_7_6_2_3_appendices/D2_dispatch.diff.md
?? docs/reports/task_7_6_2_3_appendices/D3_helpers.diff.md
?? docs/reports/task_7_6_2_3_appendices/D4_workspace.diff.md
?? docs/reports/task_7_6_2_3_appendices/T1_tests.diff.md
?? docs/reports/task_7_6_2_4_appendices/D1_project_context.diff.md
?? docs/reports/task_7_6_2_4_appendices/D2_start_preselect.diff.md
?? docs/reports/task_7_6_2_4_appendices/D3_open_page_context.diff.md
?? docs/reports/task_7_6_2_4_appendices/D4_helpers.diff.md
?? docs/reports/task_7_6_2_4_appendices/T1_tests.diff.md
?? docs/reports/task_7_6_2_5_appendices/D1_orchestrator_fix.md
?? docs/reports/task_7_6_2_5_appendices/T1_acceptance_run.txt
?? isolation_test.py
?? src.zip
?? src/iso_assistant/analysis/__init__.py
?? src/iso_assistant/analysis/analyzer_adapter.py
?? src/iso_assistant/analysis/collector.py
?? src/iso_assistant/analysis/context.py
?? src/iso_assistant/analysis/contracts.py
?? src/iso_assistant/analysis/engine.py
?? src/iso_assistant/analysis/errors.py
?? src/iso_assistant/analysis/findings.py
?? src/iso_assistant/analysis/persistence.py
?? src/iso_assistant/analysis/profile.py
?? src/iso_assistant/asset/__init__.py
?? src/iso_assistant/asset/contracts.py
?? src/iso_assistant/automation/bootstrap.py
?? src/iso_assistant/automation/contracts.py
?? src/iso_assistant/automation/errors.py
?? src/iso_assistant/automation/execution/__init__.py
?? src/iso_assistant/automation/execution/errors.py
?? src/iso_assistant/automation/execution/input_resolver.py
?? src/iso_assistant/automation/execution/observer.py
?? src/iso_assistant/automation/execution/sequential_executor.py
?? src/iso_assistant/automation/execution/state.py
?? src/iso_assistant/automation/registry/__init__.py
?? src/iso_assistant/automation/registry/task_registry.py
?? src/iso_assistant/automation/src.zip
?? src/iso_assistant/automation/tasks/__init__.py
?? src/iso_assistant/automation/tasks/iso27001/__init__.py
?? src/iso_assistant/automation/tasks/iso27001/backup.py
?? src/iso_assistant/automation/tasks/iso27001/document_analysis.py
?? src/iso_assistant/automation/tasks/iso27001/document_chunk.py
?? src/iso_assistant/automation/tasks/iso27001/document_extraction.py
?? src/iso_assistant/automation/tasks/iso27001/document_text_chunking.py
?? src/iso_assistant/automation/tasks/iso27001/document_text_preparation.py
?? src/iso_assistant/automation/tasks/iso27001/llm_document_analyzer.py
?? src/iso_assistant/automation/workflow/__init__.py
?? src/iso_assistant/automation/workflow/compiler.py
?? src/iso_assistant/automation/workflow/errors.py
?? src/iso_assistant/automation/workflow/models.py
?? src/iso_assistant/automation/workflow/validation.py
?? src/iso_assistant/automation/workflows/__init__.py
?? src/iso_assistant/automation/workflows/iso27001.py
?? src/iso_assistant/backup_cli.py
?? src/iso_assistant/db/migrations.py
?? src/iso_assistant/db/workflow_repository.py
?? src/iso_assistant/journey/__init__.py
?? src/iso_assistant/journey/contracts.py
?? src/iso_assistant/journey/errors.py
?? src/iso_assistant/llm/__init__.py
?? src/iso_assistant/llm/contracts.py
?? src/iso_assistant/llm/exceptions.py
?? src/iso_assistant/llm/fake.py
?? src/iso_assistant/llm/ollama_adapter.py
?? src/iso_assistant/llm/openai_adapter.py
?? src/iso_assistant/reports/__init__.py
?? src/iso_assistant/reports/contracts.py
?? src/iso_assistant/reports/export_contracts.py
?? src/iso_assistant/reports/export_renderers.py
?? src/iso_assistant/risk/__init__.py
?? src/iso_assistant/risk/contracts.py
?? src/iso_assistant/risk/profiles.py
?? src/iso_assistant/runtime/__init__.py
?? src/iso_assistant/runtime/composition.py
?? src/iso_assistant/services/assessment_report_export_service.py
?? src/iso_assistant/services/assessment_report_service.py
?? src/iso_assistant/services/asset_inventory_service.py
?? src/iso_assistant/services/automation_center_service.py
?? src/iso_assistant/services/automation_service.py
?? src/iso_assistant/services/backup_operations_service.py
?? src/iso_assistant/services/backup_restore_app_service.py
?? src/iso_assistant/services/backup_set_service.py
?? src/iso_assistant/services/compliance_assessment_service.py
?? src/iso_assistant/services/data_integrity_app_service.py
?? src/iso_assistant/services/data_integrity_service.py
?? src/iso_assistant/services/data_lifecycle_service.py
?? src/iso_assistant/services/database_backup_service.py
?? src/iso_assistant/services/diagnostics_service.py
?? src/iso_assistant/services/document_intelligence_service.py
?? src/iso_assistant/services/document_taxonomy.py
?? src/iso_assistant/services/document_workspace_service.py
?? src/iso_assistant/services/findings_service.py
?? src/iso_assistant/services/journey_orchestrator_service.py
?? src/iso_assistant/services/passage_evidence_service.py
?? src/iso_assistant/services/project_service.py
?? src/iso_assistant/services/readiness_service.py
?? src/iso_assistant/services/restore_activation_service.py
?? src/iso_assistant/services/restore_staging_service.py
?? src/iso_assistant/services/risk_assessment_service.py
?? src/iso_assistant/services/risk_governance_service.py
?? src/iso_assistant/services/upgrade_service.py
?? src/iso_assistant/services/workflow_history_service.py
?? src/iso_assistant/services/workflow_persistence_observer.py
?? src/iso_assistant/services/workflow_recovery_service.py
?? src/iso_assistant/soa/implementation_service.py
?? src/iso_assistant/utils/correlation.py
?? tasks/TASK_6.1.1_REPORT.md
?? tasks/TASK_6.2.1_REPORT.md
?? tasks/TASK_6.2.5_R1_AUDIT_FIX_REPORT.md
?? tasks/TASK_6.2.5_R1_REPORT.md
?? tasks/TASK_6.2.5_R1_SERIALIZER_FIX_REPORT.md
?? tasks/TASK_6.2.5_REPORT.md
?? tasks/TASK_6.3.1-R1-FINAL_REPORT.md
?? tasks/TASK_6.3.1-R1_REPORT.md
?? tasks/TASK_6.3.1_REPORT.md
?? tasks/TASK_6.3.2_REPORT.md
?? tasks/TASK_6.3.3-R1-AUDIT-FIX_REPORT.md
?? tasks/TASK_6.3.3-R1_REPORT.md
?? tasks/TASK_6.3.3_REPORT.md
?? tasks/TASK_6.3.4_REPORT.md
?? tasks/TASK_6.3.5_REPORT.md
?? tasks/TASK_6.4.1_R2_AUDIT.md
?? tasks/TASK_6.4.1_R3_REPORT.md
?? tasks/TASK_6.4.1_R4_REPORT.md
?? tasks/TASK_6.4.1_REPORT.md
?? tasks/TASK_6.4.2_REPORT.md
?? tasks/TASK_6.4.3_AUDIT_PACKAGE.md
?? tasks/TASK_6.4.3_R1_REPORT.md
?? tasks/TASK_6.4.3_R2_REPORT.md
?? tasks/TASK_6.4.3_REPORT.md
?? tasks/TASK_6.4.4_R1_REPORT.md
?? tasks/TASK_6.4.4_R2_REPORT.md
?? tasks/TASK_6.4.4_R3_REPORT.md
?? tasks/TASK_6.4.4_R3_SOURCE_AUDIT.md
?? tasks/TASK_6.4.4_R4_REPORT.md
?? tasks/TASK_6.4.4_REPORT.md
?? tasks/TASK_6.5.1_REPORT.md
?? tasks/TASK_6.5.2_R1_REPORT.md
?? tasks/TASK_6.5.2_REPORT.md
?? tasks/TASK_6.5.3_R1_REPORT.md
?? tasks/TASK_6.5.3_R2_REPORT.md
?? tasks/TASK_6.5.3_REPORT.md
?? tasks/TASK_6.5.4_R1_REPORT.md
?? tasks/TASK_6.5.4_R1_VERIFY_REPORT.md
?? tasks/TASK_6.5.4_REPORT.md
?? tasks/TASK_6.5.5_R1_REPORT.md
?? tasks/TASK_6.5.5_R2_REPORT.md
?? tasks/TASK_6.5.5_REPORT.md
?? tasks/TASK_6.5.6_R1_REPORT.md
?? tasks/TASK_6.5.6_R1_SOURCE_AUDIT_REPORT.md
?? tasks/TASK_6.5.6_R1_TEST_SOURCES.md
?? tasks/TASK_6.5.6_R1_VERIFY_REPORT.md
?? tasks/TASK_6.5.6_R2_FIX_REPORT.md
?? tasks/TASK_6.5.6_R2_REPORT.md
?? tasks/TASK_6.5.6_REPORT.md
?? tests/fixtures/llm_evaluation/README.md
?? tests/fixtures/llm_evaluation/__init__.py
?? tests/fixtures/llm_evaluation/iso_access_control_sample.json
?? tests/fixtures/llm_evaluation/iso_incident_management_sample.json
?? tests/fixtures/llm_evaluation/iso_policy_sample.json
?? tests/fixtures/llm_evaluation/metrics.py
?? tests/integration/analysis/test_semantic_workflow.py
?? tests/integration/automation/__init__.py
?? tests/integration/automation/sample_iso_doc.txt
?? tests/integration/automation/tasks/__init__.py
?? tests/integration/automation/tasks/test_document_analysis_workflow.py
?? tests/integration/automation/tasks/test_document_extraction_workflow.py
?? tests/integration/automation/tasks/test_document_text_chunking_workflow.py
?? tests/integration/automation/tasks/test_document_text_preparation_workflow.py
?? tests/integration/automation/test_iso_document_processing_workflow.py
?? tests/integration/automation/test_iso_workflow.py
?? tests/integration/browser/__init__.py
?? tests/integration/browser/test_backup_restore_browser_journeys.py
?? tests/integration/browser/test_streamlit_browser_smoke.py
?? tests/integration/browser/test_task_6_3_5_browser_journeys.py
?? tests/integration/compliance_workspace/_journey_fixtures.py
?? tests/integration/compliance_workspace/test_compliance_workspace_ui_acceptance.py
?? tests/integration/compliance_workspace/test_full_journey.py
?? tests/integration/compliance_workspace/test_journey_human_gates.py
?? tests/integration/compliance_workspace/test_journey_project_isolation.py
?? tests/integration/compliance_workspace/test_journey_recovery.py
?? tests/integration/compliance_workspace/test_journey_transaction_integrity.py
?? tests/integration/llm/__init__.py
?? tests/integration/llm/test_llm_evaluation_regression.py
?? tests/integration/llm/test_openai_adapter_integration.py
?? tests/integration/llm_live/__init__.py
?? tests/integration/llm_live/conftest.py
?? tests/integration/llm_live/test_openai_live_integration.py
?? tests/integration/services/test_assessment_report_export_service.py
?? tests/integration/services/test_assessment_report_service.py
?? tests/integration/services/test_asset_inventory_service.py
?? tests/integration/services/test_asset_remediation_service.py
?? tests/integration/services/test_asset_transaction_integrity.py
?? tests/integration/services/test_compliance_assessment_report_integration.py
?? tests/integration/services/test_document_intelligence_service.py
?? tests/integration/services/test_document_workspace_service.py
?? tests/integration/services/test_findings_persistence.py
?? tests/integration/services/test_journey_orchestrator_hardening.py
?? tests/integration/services/test_journey_orchestrator_service.py
?? tests/integration/services/test_journey_stage_integrity.py
?? tests/integration/services/test_passage_evidence_service.py
?? tests/integration/services/test_project_integrity.py
?? tests/integration/services/test_risk_assessment_service.py
?? tests/integration/services/test_risk_governance_service.py
?? tests/integration/services/test_risk_monitoring_service.py
?? tests/integration/services/test_risk_review_workflow_service.py
?? tests/integration/services/test_risk_treatment_effectiveness_service.py
?? tests/integration/services/test_snapshot_provenance_integration.py
?? tests/integration/services/test_source_locations.py
?? tests/integration/services/test_stage2_document_traceability.py
?? tests/integration/test_assessment_reports_ui.py
?? tests/integration/test_backup_cli.py
?? tests/integration/test_backup_operations_service.py
?? tests/integration/test_backup_restore_ui.py
?? tests/integration/test_backup_restore_workspace.py
?? tests/integration/test_backup_set_service.py
?? tests/integration/test_compliance_assessment_e2e.py
?? tests/integration/test_control_implementation_chain.py
?? tests/integration/test_criterion_provenance_e2e.py
?? tests/integration/test_data_integrity_ui.py
?? tests/integration/test_data_integrity_workspace.py
?? tests/integration/test_deployment_upgrade.py
?? tests/integration/test_e2e_assessment_pipeline.py
?? tests/integration/test_findings_review_ui.py
?? tests/integration/test_operational_acceptance.py
?? tests/integration/test_restore_activation_service.py
?? tests/integration/test_restore_staging_service.py
?? tests/integration/test_risk_e2e_journey.py
?? tests/integration/test_risk_register_ui.py
?? tests/integration/test_soa_assessment_integration.py
?? tests/integration/test_task_05_6a_streamlit_shell.py
?? tests/integration/test_task_05_6b_e2e_08c2_valid_pdf.py
?? tests/integration/test_task_05_6b_evidence_ui.py
?? tests/integration/test_task_6_3_8_operator_journey.py
?? tests/integration/test_ui_rbac.py
?? tests/integration/ui/test_compliance_workspace.py
?? tests/integration/ui/test_create_project_ui.py
?? tests/integration/ui/test_navigation_ui.py
?? tests/unit/analysis/test_analyzer_adapter.py
?? tests/unit/analysis/test_contracts.py
?? tests/unit/analysis/test_engine.py
?? tests/unit/analysis/test_persistence.py
?? tests/unit/analysis/test_profile.py
?? tests/unit/automation/__init__.py
?? tests/unit/automation/bootstrap/test_bootstrap.py
?? tests/unit/automation/execution/test_input_resolver.py
?? tests/unit/automation/execution/test_observer_contracts.py
?? tests/unit/automation/execution/test_observer_integration.py
?? tests/unit/automation/execution/test_sequential_executor.py
?? tests/unit/automation/execution/test_state.py
?? tests/unit/automation/tasks/__init__.py
?? tests/unit/automation/tasks/test_document_analysis_handler.py
?? tests/unit/automation/tasks/test_document_extraction_handler.py
?? tests/unit/automation/tasks/test_document_text_chunking_handler.py
?? tests/unit/automation/tasks/test_document_text_preparation_handler.py
?? tests/unit/automation/tasks/test_llm_document_analyzer.py
?? tests/unit/automation/test_task_registry.py
?? tests/unit/automation/workflow/test_compiler.py
?? tests/unit/automation/workflow/test_dag_validation.py
?? tests/unit/automation/workflow/test_input_mapping.py
?? tests/unit/automation/workflow/test_workflow_errors.py
?? tests/unit/automation/workflow/test_workflow_models.py
?? tests/unit/journey/test_journey_contracts.py
?? tests/unit/journey/test_journey_transitions.py
?? tests/unit/llm/__init__.py
?? tests/unit/llm/test_contracts.py
?? tests/unit/llm/test_evaluation_dataset.py
?? tests/unit/llm/test_exceptions.py
?? tests/unit/llm/test_fake.py
?? tests/unit/llm/test_ollama_adapter.py
?? tests/unit/llm/test_openai_adapter.py
?? tests/unit/reports/test_export_renderers.py
?? tests/unit/reports/test_report_snapshot_7_4_2.py
?? tests/unit/reports/test_report_snapshot_7_5_1.py
?? tests/unit/reports/test_report_snapshot_7_5_3.py
?? tests/unit/reports/test_report_snapshot_7_6_1.py
?? tests/unit/reports/test_report_snapshot_builder.py
?? tests/unit/reports/test_snapshot_provenance.py
?? tests/unit/risk/test_risk_profiles.py
?? tests/unit/runtime/__init__.py
?? tests/unit/runtime/test_composition.py
?? tests/unit/runtime/test_default_analyzer.py
?? tests/unit/services/test_compliance_assessment_service.py
?? tests/unit/services/test_criterion_provenance.py
?? tests/unit/services/test_findings_service.py
?? tests/unit/services/test_project_service.py
?? tests/unit/test_ai_provider_selection.py
?? tests/unit/test_ai_schema_migration.py
?? tests/unit/test_authentication.py
?? tests/unit/test_automation_center_service.py
?? tests/unit/test_automation_service.py
?? tests/unit/test_backup_cli.py
?? tests/unit/test_backup_operations_service.py
?? tests/unit/test_backup_restore_app_service.py
?? tests/unit/test_backup_set_service.py
?? tests/unit/test_bootstrap.py
?? tests/unit/test_cli_startup.py
?? tests/unit/test_config.py
?? tests/unit/test_config_safety.py
?? tests/unit/test_control_implementation_migration.py
?? tests/unit/test_control_implementation_service.py
?? tests/unit/test_control_mapping.py
?? tests/unit/test_control_monitoring_service.py
?? tests/unit/test_correlation.py
?? tests/unit/test_data_integrity_app_service.py
?? tests/unit/test_data_integrity_service.py
?? tests/unit/test_data_lifecycle_service.py
?? tests/unit/test_database_backup_service.py
?? tests/unit/test_diagnostics_cli.py
?? tests/unit/test_diagnostics_runtime_smoke.py
?? tests/unit/test_diagnostics_service.py
?? tests/unit/test_document_intelligence_service.py
?? tests/unit/test_domain_config.py
?? tests/unit/test_e2e08_cleanup_helpers.py
?? tests/unit/test_e2e08_runtime_context.py
?? tests/unit/test_e2e08_smoke.py
?? tests/unit/test_e2e_harness_integrity.py
?? tests/unit/test_export_download_path.py
?? tests/unit/test_gap_analysis_service.py
?? tests/unit/test_helpers.py
?? tests/unit/test_identity_models.py
?? tests/unit/test_logging.py
?? tests/unit/test_migrations.py
?? tests/unit/test_ollama_provider.py
?? tests/unit/test_passage_evidence_service.py
?? tests/unit/test_provenance_extraction.py
?? tests/unit/test_readiness_service.py
?? tests/unit/test_restore_activation_service.py
?? tests/unit/test_restore_staging_service.py
?? tests/unit/test_risk_treatment_migration.py
?? tests/unit/test_security_regression.py
?? tests/unit/test_soa_lifecycle.py
?? tests/unit/test_task_05_4_ai_integrity.py
?? tests/unit/test_task_05_5_db_integrity.py
?? tests/unit/test_task_05_6b_e2e_34_session_revocation.py
?? tests/unit/test_upgrade_service.py
?? tests/unit/test_user_context_factory.py
?? tests/unit/test_user_management.py
?? tests/unit/test_user_management_cli.py
?? tests/unit/test_workflow_correlation.py
?? tests/unit/test_workflow_history_and_concurrency.py
?? tests/unit/test_workflow_persistence.py
?? tests/unit/test_workflow_recovery_service.py
?? tests/unit/ui/test_compliance_workspace_helpers.py
?? tests/unit/ui/test_context.py
?? tests/unit/ui/test_navigation_targets.py
?? tests/unit/ui/test_runtime.py
?? ui/assessment_reports.py
?? ui/asset_inventory.py
?? ui/automation_center.py
?? ui/backup_restore.py
?? ui/compliance_workspace.py
?? ui/compliance_workspace_helpers.py
?? ui/context.py
?? ui/control_monitoring.py
?? ui/control_monitoring_contracts.py
?? ui/data_integrity.py
?? ui/document_workspace.py
?? ui/findings_review.py
?? ui/navigation.py
?? ui/risk_register.py
?? ui/runtime.py
```

### 8. `B2_git_diffstat.txt`

- Repository path: `docs/reports/milestone_7_8/task_7_8_2_appendices/B2_git_diffstat.txt`
- Appendix file: `task_7_8_2_appendices/B2_git_diffstat.txt`
- Bytes (repository): 2630
- Bytes (appendix): 2630
- Copied completely: YES

```text
 .env.example                                       |   74 +-
 README.md                                          |   78 +-
 docs/AI_PIPELINE.md                                |  402 ----
 docs/ARCHITECTURE.md                               |  192 --
 docs/AUTOMATION_ENGINE_SPECIFICATION.md            | 1055 ---------
 docs/DATABASE.md                                   |  267 ---
 docs/PHASE1_SPECIFICATION.md                       |  392 ----
 docs/PHASE2_SPECIFICATION.md                       |  378 ----
 docs/PHASE3_SPECIFICATION.md                       |  332 ---
 docs/SECURITY.md                                   |  126 --
 docs/TESTING.md                                    |  192 --
 pyproject.toml                                     |    5 +-
 src/iso_assistant/cli.py                           |  334 ++-
 src/iso_assistant/config.py                        |  238 +-
 src/iso_assistant/constants.py                     |  177 +-
 src/iso_assistant/db/__init__.py                   |   10 +
 src/iso_assistant/db/connection.py                 |  119 +-
 src/iso_assistant/db/models.py                     | 2352 ++++++++++++++++++--
 src/iso_assistant/db/repository.py                 |  322 +++
 src/iso_assistant/domain_config.py                 |   91 +-
 src/iso_assistant/extractors/base.py               |   26 +
 src/iso_assistant/extractors/docx_extractor.py     |   69 +-
 src/iso_assistant/extractors/pdf_extractor.py      |   38 +-
 src/iso_assistant/extractors/xlsx_extractor.py     |   73 +-
 src/iso_assistant/security/authentication.py       |   28 +-
 src/iso_assistant/services/__init__.py             |   80 +-
 src/iso_assistant/services/document_service.py     |   42 +
 src/iso_assistant/services/gap_analysis.py         |  115 +-
 src/iso_assistant/soa/models.py                    |   18 +-
 src/iso_assistant/soa/service.py                   | 1008 ++++++++-
 src/iso_assistant/utils/logger.py                  |  176 +-
 tests/conftest.py                                  |  141 +-
 tests/unit/test_document_pipeline.py               |  439 +++-
 tests/unit/test_migration_and_safety.py            |   64 +-
 tests/unit/test_risk_service.py                    | 1012 ++++++++-
 tests/unit/test_security.py                        |    7 +-
 ui/app.py                                          |   13 +-
 ui/auth.py                                         |  329 ++-
 ui/evidence.py                                     |  146 +-
 ...\360\237\223\213_Statement_of_Applicability.py" |  176 +-
 40 files changed, 7333 insertions(+), 3803 deletions(-)
```

